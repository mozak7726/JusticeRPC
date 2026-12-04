import functools
import hashlib
import html
import logging
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import zipfile
from collections.abc import Callable
from configparser import ConfigParser, SectionProxy
from contextlib import suppress
from json.decoder import JSONDecodeError
from logging import LogRecord, handlers
from queue import Queue
from types import FrameType
from typing import Any, Protocol

import certifi
import requests
from PySide6.QtCore import (
    Property,
    QEvent,
    QObject,
    Qt,
    QThread,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QColor,
    QCursor,
    QDesktopServices,
    QFont,
    QHideEvent,
    QIcon,
    QPalette,
    QShowEvent,
)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtQuickWidgets import QQuickWidget
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QVBoxLayout, QWidget
from requests.exceptions import RequestException

from jellyfin_rpc import __version__

from .main import (
    RPCError,
    build_auth_header,
    get_device_id,
    get_valid_level,
    load_config,
    parse_delimited_list,
    start_discord_rpc,
)
from .preview import DEFAULT_POSTER_URL, PreviewBridge

rpc_logger = logging.getLogger('RPC')
gui_logger = logging.getLogger('GUI')
logging.addLevelName(15, 'VERBOSE')

RELEASES_URL = 'https://github.com/mozak7726/VibeRPC/releases'

THEME = {
    'bg': '#14100c',
    'card': '#1d1711',
    'input': '#2a2119',
    'border': '#3d3023',
    'text': '#efe6d6',
    'gold': '#e8b04a',
    'on_gold': '#1a120a',
}

LOG_COLORS = {
    'DEBUG': '#95A5A6',
    'VERBOSE': '#9B59B6',
    'INFO': '#E8B04A',
    'WARNING': '#F67400',
    'ERROR': '#DA4453',
    'CRITICAL': '#DA4453',
}
MAX_LOG_LINES = 300

BOOL_SETTINGS = {
    'SHOW_CLIENT_NAME': False,
    'SHOW_SERVER_NAME': False,
    'SHOW_JELLYFIN_LOGO': True,
    'SHOW_CLIENT_LOGO': False,
    'HIDE_MEDIA_TITLE': False,
    'ARTIST_IN_STATUS': False,
    'IMDB_EXTERNAL_LINKS': False,
    'ALWAYS_USE_TMDB': False,
    'TEXTLESS_POSTERS': False,
    'SEASON_OVER_SERIES': False,
    'SEARCH_MUSICBRAINZ': True,
    'ALWAYS_USE_COVERART': False,
    'RELEASE_OVER_GROUP': False,
    'START_MINIMIZED': True,
    'MINIMIZE_ON_CLOSE': True,
}
TEXT_SETTINGS = [
    'JELLYFIN_HOST',
    'JELLYFIN_API_KEY',
    'JELLYFIN_USERNAME',
    'TMDB_API_KEY',
    'TMDB_LANGUAGES',
    'CUSTOM_POSTER_URL',
]
INT_SETTINGS = {'POLLING_RATE': (5, 1), 'SEEK_THRESHOLD': (10, 1), 'PAUSED_TIMEOUT': (300, 0)}
LIST_SETTINGS = {
    'REVIEW_BUTTONS': ', ',
    'MEDIA_TYPES': ',',
    'SELECTED_LIBRARIES': ',',
    'SELECTED_TAGS': ',',
}
MEDIA_TYPES = ['Movies', 'Shows', 'Music', 'LiveTV']
LOG_LEVELS = ['DEBUG', 'VERBOSE', 'INFO', 'WARNING', 'ERROR']
# These change how the window behaves, not what Discord shows: no need to reconnect
NO_RESTART_SETTINGS = {'START_MINIMIZED', 'MINIMIZE_ON_CLOSE', 'OPEN_ON_STARTUP'}
SERVICE_MESSAGES = {
    'Connected to Discord Client': 'discord',
    'Connected to Jellyfin Server': 'jellyfin',
    'Connected to TMDB API': 'tmdb',
}


def get_executable_path() -> str:
    if getattr(sys, 'frozen', False):
        exe = os.path.abspath(sys.executable)
        if sys.platform == 'darwin' and '.app/Contents/MacOS' in exe:
            return exe.split('.app/Contents/MacOS')[0] + '.app'
        return exe
    return os.path.abspath(__file__)


def set_startup_status(enabled: bool) -> None:
    exe_path = get_executable_path()
    app_name = 'Jellyfin RPC'

    if sys.platform == 'win32':
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r'Software\Microsoft\Windows\CurrentVersion\Run',
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            if enabled:
                winreg.SetValueEx(key, app_name, 0, winreg.REG_SZ, f'"{exe_path}"')
            else:
                try:
                    winreg.DeleteValue(key, app_name)
                except FileNotFoundError:
                    pass

    elif sys.platform == 'darwin':
        if enabled:
            applescript = f'''
            tell application "System Events"
                set itemProperties to {{name:"{app_name}", path:"{exe_path}", hidden:false}}
                if exists login item "{app_name}" then
                    delete login item "{app_name}"
                end if
                make new login item at end with properties itemProperties
            end tell
            '''
        else:
            applescript = f'''
            tell application "System Events"
                if exists login item "{app_name}" then
                    delete login item "{app_name}"
                end if
            end tell
            '''
        try:
            subprocess.run(['osascript', '-e', applescript], capture_output=True, check=True)
        except subprocess.SubprocessError:
            pass

    elif sys.platform == 'linux':
        config_dir = os.getenv('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')
        autostart_dir = os.path.join(config_dir, 'autostart')
        desktop_file = os.path.join(autostart_dir, 'jellyfin-rpc.desktop')
        if enabled:
            os.makedirs(autostart_dir, exist_ok=True)
            target_exec = os.getenv('APPIMAGE') or exe_path
            exe_dir = os.path.dirname(target_exec)
            icon_path = os.path.join(exe_dir, 'jellyfin-rpc.png')
            if not os.path.exists(icon_path):
                icon_path = 'jellyfin-rpc'
            desktop_entry = (
                '[Desktop Entry]\n'
                'Type=Application\n'
                f'Name={app_name}\n'
                'Comment=Discord Rich Presence for Jellyfin\n'
                f'Exec="{target_exec}"\n'
                f'Icon={icon_path}\n'
                'Terminal=false\n'
                'StartupNotify=false\n'
            )
            with open(desktop_file, 'w', encoding='utf-8') as f:
                f.write(desktop_entry)
        else:
            if os.path.exists(desktop_file):
                os.remove(desktop_file)


def get_startup_status() -> bool:
    exe_path = get_executable_path()
    app_name = 'Jellyfin RPC'

    if sys.platform == 'win32':
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r'Software\Microsoft\Windows\CurrentVersion\Run',
                0,
                winreg.KEY_READ,
            ) as key:
                stored_path, _ = winreg.QueryValueEx(key, app_name)
            if os.path.normcase(exe_path) != os.path.normcase(stored_path.strip('"')):
                set_startup_status(True)
            return True
        except FileNotFoundError:
            return False

    elif sys.platform == 'darwin':
        applescript = f'''
            tell application "System Events"
                if exists login item "{app_name}" then
                    return path of login item "{app_name}"
                end if
            end tell
        '''
        try:
            result = subprocess.run(
                ['osascript', '-e', applescript], capture_output=True, check=True, text=True
            )
            stored_path = result.stdout.strip()
            if not stored_path:
                return False
            if stored_path != exe_path:
                set_startup_status(True)
            return True
        except subprocess.SubprocessError:
            return False

    elif sys.platform == 'linux':
        config_dir = os.getenv('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')
        desktop_file = os.path.join(config_dir, 'autostart', 'jellyfin-rpc.desktop')
        if not os.path.exists(desktop_file):
            return False
        target_exec = os.getenv('APPIMAGE') or exe_path
        try:
            with open(desktop_file, encoding='utf-8') as f:
                content = f.read()
            if f'Exec="{target_exec}"' not in content:
                set_startup_status(True)
            return True
        except OSError:
            return False

    return False


def open_file(filepath: str) -> None:
    if sys.platform == 'win32':
        os.startfile(filepath)  # noqa: S606
    elif sys.platform == 'darwin':
        subprocess.call(('open', filepath))
    elif sys.platform == 'linux':
        subprocess.call(('xdg-open', filepath))


def setup_logging(log_level: int | str, log_path: str | None = None) -> Queue[LogRecord]:
    gui_logger.setLevel(log_level)
    formatter = logging.Formatter('%(asctime)s %(levelname)s %(name)s %(message)s')

    if log_path:
        file_hdlr = logging.FileHandler(log_path, encoding='utf-8')
        file_hdlr.setFormatter(formatter)
        gui_logger.addHandler(file_hdlr)

    stream_hdlr = logging.StreamHandler(sys.stdout)
    stream_hdlr.setFormatter(formatter)
    gui_logger.addHandler(stream_hdlr)

    log_queue: Queue[LogRecord] = Queue()
    queue_hdlr = handlers.QueueHandler(log_queue)
    gui_logger.addHandler(queue_hdlr)
    return log_queue


class RPCTarget(Protocol):
    def __call__(
        self,
        *,
        log_queue: Queue[LogRecord] | None = None,
        stop_event: threading.Event | None = None,
    ) -> None: ...


class RPCWorker:
    def __init__(self, target: RPCTarget, log_queue: Queue[LogRecord]) -> None:
        self.target = target
        self.log_queue = log_queue
        self.thread: threading.Thread | None = None
        self.stop_event = threading.Event()

    def _run_target(self) -> None:
        with suppress(RPCError):
            self.target(log_queue=self.log_queue, stop_event=self.stop_event)

    def start(self) -> None:
        self.stop_event.clear()
        self.thread = threading.Thread(target=self._run_target, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        if self.thread is None:
            return
        if self.thread.is_alive():
            self.stop_event.set()
            self.thread.join(timeout=3.0)
            gui_logger.info('RPC Stopped')
        rpc_logger.handlers.clear()
        self.thread = None

    def has_failed(self) -> bool:
        if self.thread is None:
            return False
        if not self.thread.is_alive():
            if not self.stop_event.is_set():
                gui_logger.error('RPC Crashed')
                self.thread = None
                return True
            self.thread = None
        return False


UPDATE_ASSET_NAME = 'VibeRPC-Windows.zip'
UPDATE_ASSET_SUFFIX = '-Windows.zip'


def can_self_update() -> bool:
    """Only the Windows app (exe) can replace its own files."""
    return sys.platform == 'win32' and bool(getattr(sys, 'frozen', False))


def is_writable(folder: str) -> bool:
    try:
        with tempfile.TemporaryFile(dir=folder):
            return True
    except OSError:
        return False


def download_update(url: str, path: str, digest: str, progress: Callable[[float], None]) -> None:
    sha256 = hashlib.sha256()
    with requests.get(url, stream=True, timeout=30, verify=certifi.where()) as response:
        response.raise_for_status()
        total = int(response.headers.get('Content-Length', 0))
        done, last = 0, 0.0
        with open(path, 'wb') as f:
            for chunk in response.iter_content(256 * 1024):
                f.write(chunk)
                sha256.update(chunk)
                done += len(chunk)
                if total and done / total - last >= 0.01:
                    last = done / total
                    progress(last)
    # GitHub gives the SHA-256 of each release file: the download must match it
    if digest.startswith('sha256:') and sha256.hexdigest() != digest.split(':', 1)[1].lower():
        raise ValueError('Checksum Mismatch')


def extract_update(zip_path: str, work_dir: str) -> tuple[str, str]:
    """Returns the folder of the new app and the name of its exe (it may have been renamed)."""
    target = os.path.join(work_dir, 'new')
    with zipfile.ZipFile(zip_path) as archive:
        archive.extractall(target)
    for root, _, files in os.walk(target):
        exes = [name for name in files if name.lower().endswith('.exe')]
        if len(exes) == 1 and os.path.isdir(os.path.join(root, '_internal')):
            return root, exes[0]
    raise ValueError('App Not Found in Update')


def launch_updater(
    new_dir: str, new_exe: str, install_dir: str, old_exe: str, work_dir: str
) -> None:
    """Starts a small script that waits for the app to close, copies the new files and reopens it."""
    pid = os.getpid()
    exe_path = os.path.join(install_dir, new_exe)
    old_exe_path = os.path.join(install_dir, old_exe)
    script = os.path.join(tempfile.gettempdir(), f'VibeRPC-update-{pid}.cmd')
    lines = [
        '@echo off',
        'chcp 65001 >nul',
        ':wait',
        f'tasklist /FI "PID eq {pid}" /NH | find "{pid}" >nul && (ping -n 2 127.0.0.1 >nul & goto wait)',
        'ping -n 2 127.0.0.1 >nul',
        # only the app's own files are replaced: the exe and its _internal folder
        f'robocopy "{new_dir}\\_internal" "{install_dir}\\_internal" /MIR /R:10 /W:1 /NFL /NDL /NJH /NJS /NP >nul',
        f'copy /y "{os.path.join(new_dir, new_exe)}" "{exe_path}" >nul',
        # if the app was renamed, the old exe is removed
        *([f'del /f /q "{old_exe_path}"'] if new_exe.lower() != old_exe.lower() else []),
        f'start "" "{exe_path}" --updated',
        f'rmdir /s /q "{work_dir}"',
        '(goto) 2>nul & del "%~f0"',
    ]
    with open(script, 'w', encoding='utf-8') as f:
        f.write('\r\n'.join(lines) + '\r\n')
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0) | getattr(
        subprocess, 'CREATE_NEW_PROCESS_GROUP', 0
    )
    subprocess.Popen(['cmd.exe', '/c', script], creationflags=flags, close_fds=True)


class UpdateChecker(QThread):
    update_signal = Signal(str)
    latest_signal = Signal()
    failed_signal = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.asset_url = ''
        self.asset_digest = ''

    @staticmethod
    def parse_version(version_tag: str) -> tuple[int, ...]:
        return tuple(int(part) for part in version_tag.lstrip('v').split('.'))

    def run(self) -> None:
        try:
            response = requests.get(
                'https://api.github.com/repos/mozak7726/VibeRPC/releases/latest',
                timeout=5,
                verify=certifi.where(),
            )
            response.raise_for_status()
            release = response.json()
            version_tag = release['tag_name'].lstrip('v')
            asset: dict[str, Any] = next(
                (
                    a
                    for a in release.get('assets', [])
                    if str(a.get('name', '')).endswith(UPDATE_ASSET_SUFFIX)
                ),
                {},
            )
            self.asset_url = str(asset.get('browser_download_url', ''))
            self.asset_digest = str(asset.get('digest') or '')
            if self.parse_version(__version__) < self.parse_version(version_tag):
                self.update_signal.emit(version_tag)
            else:
                self.latest_signal.emit()
        except (RequestException, JSONDecodeError, KeyError, ValueError) as e:
            gui_logger.warning(f'GitHub Version Check Failed ({type(e).__name__})')
            gui_logger.debug(e)
            self.failed_signal.emit()


def normalize_filter_mode(value: str) -> str:
    mode = value.strip().capitalize() or 'Denylist'
    mode = {'Blacklist': 'Denylist', 'Whitelist': 'Allowlist'}.get(mode, mode)
    return mode if mode in ('Denylist', 'Allowlist') else 'Denylist'


class Backend(QObject):
    """Everything the QML window reads and changes: settings, connection, log and updates."""

    settingsChanged = Signal()
    stateChanged = Signal()
    logChanged = Signal()
    librariesChanged = Signal()
    updateChanged = Signal()
    connectionToggled = Signal(bool)
    quitRequested = Signal()
    _update_progress = Signal(float)
    _update_ready = Signal(object)
    _libraries_loaded = Signal(object)

    def __init__(
        self, ini_path: str, log_path: str, log_queue: Queue[LogRecord], parent: QObject
    ) -> None:
        super().__init__(parent)
        self.ini_path = ini_path
        self.log_path = log_path
        self.log_queue = log_queue
        self.rpc_worker = RPCWorker(
            functools.partial(start_discord_rpc, ini_path, log_path), log_queue
        )
        self.tray_available = QSystemTrayIcon.isSystemTrayAvailable()
        self._settings: dict[str, Any] = {}
        self._connected = False
        self._services = {'discord': False, 'jellyfin': False, 'tmdb': False}
        self._quick_connect_code = ''
        self._quick_connect_url = ''
        self._log_lines: list[str] = []
        self._libraries: list[dict[str, str]] = []
        self._libraries_state = ''
        self._update_state = ''
        self._update_version = ''
        self._update_progress_value = 0.0

        config = load_config(ini_path)
        self._read_settings(config)
        self.preview = PreviewBridge(config)

        self._restart_timer = QTimer(self)
        self._restart_timer.setSingleShot(True)
        self._restart_timer.setInterval(700)
        self._restart_timer.timeout.connect(self._restart)

        self.update_checker = UpdateChecker(self)
        self.update_checker.update_signal.connect(self._on_update)
        self.update_checker.latest_signal.connect(lambda: self._set_update_state('latest'))
        self.update_checker.failed_signal.connect(lambda: self._set_update_state('failed'))
        self._libraries_loaded.connect(self._on_libraries)
        self._update_progress.connect(self._on_update_progress)
        self._update_ready.connect(self._on_update_ready)

    # ---------- Settings ----------

    def _read_settings(self, config: SectionProxy) -> None:
        settings: dict[str, Any] = {}
        for key, default in BOOL_SETTINGS.items():
            try:
                settings[key] = config.getboolean(key, default)
            except ValueError:
                settings[key] = default
        for key in TEXT_SETTINGS:
            settings[key] = config.get(key, '').strip()
        for key, (fallback, minimum) in INT_SETTINGS.items():
            try:
                settings[key] = max(minimum, config.getint(key, fallback))
            except ValueError:
                settings[key] = fallback
        for key in LIST_SETTINGS:
            settings[key] = parse_delimited_list(config, key)
        settings['REVIEW_BUTTONS'] = [
            site.lower().replace(' ', '') for site in settings['REVIEW_BUTTONS']
        ][:2]
        settings['MEDIA_TYPES'] = [m for m in MEDIA_TYPES if m in settings['MEDIA_TYPES']]
        settings['LIBRARY_FILTER_MODE'] = normalize_filter_mode(
            config.get('LIBRARY_FILTER_MODE', '')
        )
        settings['TAG_FILTER_MODE'] = normalize_filter_mode(config.get('TAG_FILTER_MODE', ''))
        log_level = config.get('LOG_LEVEL', 'INFO').strip().upper()
        settings['LOG_LEVEL'] = log_level if log_level in LOG_LEVELS else 'INFO'
        settings['OPEN_ON_STARTUP'] = get_startup_status()
        if not self.tray_available:
            settings['MINIMIZE_ON_CLOSE'] = False
        self._settings = settings

    def _to_ini(self, key: str, value: Any) -> str:
        if isinstance(value, bool):
            return str(value).lower()
        if isinstance(value, list):
            return LIST_SETTINGS.get(key, ',').join(str(v) for v in value)
        return str(value)

    def _write_ini(self, values: dict[str, Any]) -> None:
        config_parser = ConfigParser()
        config_parser.read(self.ini_path, encoding='utf-8')
        for key, value in values.items():
            config_parser.set('DEFAULT', key, self._to_ini(key, value))
        with open(self.ini_path, 'w', encoding='utf-8') as f:
            config_parser.write(f)

    def setting(self, key: str) -> Any:
        return self._settings.get(key)

    @Property('QVariantMap', notify=settingsChanged)  # type: ignore[arg-type]
    def settings(self) -> dict[str, Any]:
        return self._settings

    @Slot(str, 'QVariant')
    def set(self, key: str, value: Any) -> None:
        if key in INT_SETTINGS:
            default, minimum = INT_SETTINGS[key]
            try:
                value = max(minimum, int(value))
            except (TypeError, ValueError):
                value = default
        elif key in LIST_SETTINGS:
            value = [str(v).strip() for v in (value or []) if str(v).strip()]
        elif key in BOOL_SETTINGS or key == 'OPEN_ON_STARTUP':
            value = bool(value)
        else:
            value = str(value or '').strip()
        if key == 'JELLYFIN_HOST':
            value = value.rstrip('/')
        if self._settings.get(key) == value:
            return

        self._settings = {**self._settings, key: value}
        self.settingsChanged.emit()

        if key == 'OPEN_ON_STARTUP':
            try:
                set_startup_status(value)
            except OSError as e:
                gui_logger.error(f'Failed to Change Startup Setting ({type(e).__name__})')
            return
        self._write_ini({key: value})
        if key == 'LOG_LEVEL':
            gui_logger.setLevel(get_valid_level(value, logging.INFO))
        if key in ('JELLYFIN_HOST', 'JELLYFIN_API_KEY', 'JELLYFIN_USERNAME'):
            self._libraries = []
            self._libraries_state = ''
            self.librariesChanged.emit()
        self.preview.reload(load_config(self.ini_path))
        if key not in NO_RESTART_SETTINGS and self._connected:
            self._restart_timer.start()

    @Property(str, constant=True)
    def defaultPosterUrl(self) -> str:
        return DEFAULT_POSTER_URL

    # ---------- Connection ----------

    def is_connected(self) -> bool:
        return self._connected

    @Property(bool, notify=stateChanged)
    def connected(self) -> bool:
        return self._connected

    @Property('QVariantMap', notify=stateChanged)  # type: ignore[arg-type]
    def services(self) -> dict[str, bool]:
        return self._services

    @Property(str, notify=stateChanged)
    def quickConnectCode(self) -> str:
        return self._quick_connect_code

    @Property(str, notify=stateChanged)
    def quickConnectUrl(self) -> str:
        return self._quick_connect_url

    @Property(bool, constant=True)
    def trayAvailable(self) -> bool:
        return self.tray_available

    @Property(str, constant=True)
    def version(self) -> str:
        return __version__

    def _reset_services(self) -> None:
        self._services = {'discord': False, 'jellyfin': False, 'tmdb': False}
        self._quick_connect_code = ''
        self._quick_connect_url = ''

    @Slot()
    def toggleConnection(self) -> None:
        self._restart_timer.stop()
        if not self._connected:
            if not self._settings.get('JELLYFIN_HOST'):
                gui_logger.error('Enter Your Jellyfin Server Address First')
                return
            self._reset_services()
            self.rpc_worker.start()
            self._connected = True
        else:
            self.rpc_worker.stop()
            self._reset_services()
            self._connected = False
        self.stateChanged.emit()
        self.connectionToggled.emit(self._connected)

    def _restart(self) -> None:
        if self._connected:
            self.toggleConnection()
            self.toggleConnection()

    @Slot()
    def quickConnect(self) -> None:
        if not self._settings.get('JELLYFIN_HOST'):
            gui_logger.error('Enter Your Jellyfin Server Address First')
            return
        if self._connected:
            self.toggleConnection()
        self._settings = {**self._settings, 'JELLYFIN_API_KEY': '', 'JELLYFIN_USERNAME': ''}
        self._write_ini({'JELLYFIN_API_KEY': '', 'JELLYFIN_USERNAME': ''})
        self.settingsChanged.emit()
        self.toggleConnection()

    def _reload_credentials(self) -> None:
        config = load_config(self.ini_path)
        self._settings = {
            **self._settings,
            'JELLYFIN_API_KEY': config.get('JELLYFIN_API_KEY', '').strip(),
            'JELLYFIN_USERNAME': config.get('JELLYFIN_USERNAME', '').strip(),
        }
        self.settingsChanged.emit()
        self.preview.reload(config)

    def poll(self) -> None:
        state_changed = False
        while True:
            try:
                record = self.log_queue.get_nowait()
            except queue.Empty:
                break
            message = record.getMessage()
            if service := SERVICE_MESSAGES.get(message):
                self._services = {**self._services, service: True}
                state_changed = True
            elif message.startswith('Quick Connect Code:'):
                self._quick_connect_code = message.split(':', 1)[1].strip()
                state_changed = True
            elif self._quick_connect_code and message.endswith('/web/#/quickconnect'):
                self._quick_connect_url = message
                state_changed = True
            elif 'via Quick Connect' in message:
                self._quick_connect_code = ''
                self._quick_connect_url = ''
                self._reload_credentials()
                state_changed = True
            self._append_log(record)

        if self.rpc_worker.has_failed():
            self._connected = False
            self._reset_services()
            state_changed = True
            self.connectionToggled.emit(False)
        if state_changed:
            self.stateChanged.emit()

    # ---------- Log ----------

    def _append_log(self, record: LogRecord) -> None:
        message = html.escape(record.getMessage())
        message = re.sub(
            r'(https?://\S+)',
            r'<a href="\1" style="color:#F3C66A; text-decoration:none;">\1</a>',
            message,
        )
        color = LOG_COLORS.get(record.levelname, '#ffffff')
        self._log_lines.append(f'<font color="{color}">{record.levelname}</font>: {message}')
        del self._log_lines[:-MAX_LOG_LINES]
        self.logChanged.emit()

    @Property(str, notify=logChanged)
    def logHtml(self) -> str:
        return '<br>'.join(self._log_lines)

    @Slot()
    def clearLog(self) -> None:
        self._log_lines = []
        self.logChanged.emit()

    # ---------- Libraries ----------

    @Property('QVariantList', notify=librariesChanged)  # type: ignore[arg-type]
    def libraries(self) -> list[dict[str, str]]:
        return self._libraries

    @Property(str, notify=librariesChanged)
    def librariesState(self) -> str:
        return self._libraries_state

    @Slot()
    def loadLibraries(self) -> None:
        if self._libraries_state == 'loading':
            return
        host = self._settings.get('JELLYFIN_HOST', '')
        api_key = self._settings.get('JELLYFIN_API_KEY', '')
        username = self._settings.get('JELLYFIN_USERNAME', '')
        if not (host and api_key and username):
            self._libraries_state = 'missing'
            self.librariesChanged.emit()
            return
        if not host.startswith(('http://', 'https://')):
            host = f'https://{host}'
        self._libraries_state = 'loading'
        self.librariesChanged.emit()
        device_id = get_device_id(load_config(self.ini_path))
        threading.Thread(
            target=self._fetch_libraries, args=(host, api_key, username, device_id), daemon=True
        ).start()

    def _fetch_libraries(self, host: str, api_key: str, username: str, device_id: str) -> None:
        headers = {
            'Accept': 'application/json',
            'Authorization': build_auth_header(device_id, api_key),
        }
        try:
            response = requests.get(
                f'{host}/Users', headers=headers, timeout=5, verify=certifi.where()
            )
            response.raise_for_status()
            user_id = next(
                (u.get('Id') for u in response.json() if u.get('Name') == username), None
            )
            if user_id is None:
                self._libraries_loaded.emit(('nouser', []))
                return
            response = requests.get(
                f'{host}/Users/{user_id}/Views',
                headers=headers,
                timeout=5,
                verify=certifi.where(),
            )
            response.raise_for_status()
            libraries = [
                {'id': str(item.get('Id', '')), 'name': str(item.get('Name', ''))}
                for item in response.json().get('Items', [])
            ]
            self._libraries_loaded.emit(('ok' if libraries else 'empty', libraries))
        except (RequestException, JSONDecodeError, ValueError, AttributeError) as e:
            gui_logger.error(f'Failed to Retrieve Libraries ({type(e).__name__})')
            self._libraries_loaded.emit(('error', []))

    def _on_libraries(self, result: tuple[str, list[dict[str, str]]]) -> None:
        self._libraries_state, self._libraries = result
        self.librariesChanged.emit()

    # ---------- Files and updates ----------

    @Slot()
    def openConfig(self) -> None:
        open_file(self.ini_path)

    @Slot()
    def openLog(self) -> None:
        if os.path.isfile(self.log_path):
            open_file(self.log_path)

    @Slot()
    def openReleases(self) -> None:
        QDesktopServices.openUrl(QUrl(RELEASES_URL))

    @Slot(str)
    def openUrl(self, url: str) -> None:
        if url.startswith(('http://', 'https://')):
            QDesktopServices.openUrl(QUrl(url))

    @Property(str, notify=updateChanged)
    def updateState(self) -> str:
        return self._update_state

    @Property(str, notify=updateChanged)
    def updateVersion(self) -> str:
        return self._update_version

    @Slot()
    def checkUpdates(self) -> None:
        if self.update_checker.isRunning():
            return
        if self._update_state != 'available':
            self._set_update_state('checking')
        self.update_checker.start()

    def _set_update_state(self, state: str) -> None:
        if self._update_state == 'available':
            return
        self._update_state = state
        self.updateChanged.emit()

    def _on_update(self, version_tag: str) -> None:
        if self._update_state in ('downloading', 'installing'):
            return
        self._update_version = version_tag
        self._update_state = 'available'
        self.updateChanged.emit()

    # ---------- Installing an update from the app ----------

    @Property(bool, constant=True)
    def canSelfUpdate(self) -> bool:
        return can_self_update()

    @Property(float, notify=updateChanged)
    def updateProgress(self) -> float:
        return self._update_progress_value

    @Slot()
    def installUpdate(self) -> None:
        if self._update_state not in ('available', 'install_failed'):
            return
        url = self.update_checker.asset_url
        if not can_self_update() or not url.startswith('https://github.com/'):
            self.openReleases()
            return
        if not is_writable(os.path.dirname(sys.executable)):
            gui_logger.error('Cannot Update in This Folder: Download the Update Manually')
            self.openReleases()
            return
        gui_logger.info(f'Downloading Update {self._update_version}')
        self._update_state = 'downloading'
        self._update_progress_value = 0.0
        self.updateChanged.emit()
        threading.Thread(
            target=self._download_update, args=(url, self.update_checker.asset_digest), daemon=True
        ).start()

    def _download_update(self, url: str, digest: str) -> None:
        try:
            work_dir = tempfile.mkdtemp(prefix='VibeRPC-update-')
            zip_path = os.path.join(work_dir, UPDATE_ASSET_NAME)
            download_update(url, zip_path, digest, self._update_progress.emit)
            new_dir, new_exe = extract_update(zip_path, work_dir)
            self._update_ready.emit((new_dir, new_exe, work_dir))
        except (RequestException, OSError, zipfile.BadZipFile, ValueError) as e:
            gui_logger.error(f'Update Failed ({type(e).__name__}: {e})')
            self._update_ready.emit(None)

    def _on_update_progress(self, value: float) -> None:
        self._update_progress_value = value
        self.updateChanged.emit()

    def _on_update_ready(self, result: tuple[str, str, str] | None) -> None:
        if result is None:
            self._update_state = 'install_failed'
            self.updateChanged.emit()
            return
        new_dir, new_exe, work_dir = result
        try:
            old_exe = os.path.basename(sys.executable)
            launch_updater(new_dir, new_exe, os.path.dirname(sys.executable), old_exe, work_dir)
        except OSError as e:
            gui_logger.error(f'Update Failed ({type(e).__name__})')
            self._update_state = 'install_failed'
            self.updateChanged.emit()
            return
        gui_logger.info('Installing Update and Restarting')
        self._update_state = 'installing'
        self._update_progress_value = 1.0
        self.updateChanged.emit()
        QTimer.singleShot(800, self.quitRequested.emit)


class RPCWindow(QWidget):
    def __init__(
        self,
        ini_path: str,
        log_path: str,
        gui_queue: Queue[str],
        log_queue: Queue[LogRecord],
        bundle_dir: str,
        png_bundle_path: str,
        png_active_path: str,
    ) -> None:
        super().__init__()
        self.ipc_server: QLocalServer | None = None
        self.tray_icon: QSystemTrayIcon | None = None
        self.tray_menu: QMenu | None = None
        self.action_connect: QAction | None = None
        self.action_window: QAction | None = None
        self.gui_queue = gui_queue
        self.is_quitting = False

        self.icon_bundle = QIcon(png_bundle_path)
        self.icon_active = QIcon(png_active_path)
        if sys.platform == 'darwin':
            self.icon_bundle.setIsMask(True)
            self.icon_active.setIsMask(True)

        self.backend = Backend(ini_path, log_path, log_queue, self)
        self.backend.connectionToggled.connect(self.sync_tray)
        self.backend.quitRequested.connect(self.quit_window)

        self.setWindowTitle(f'VibeRPC v{__version__}')
        if sys.platform != 'darwin':
            self.setWindowIcon(self.icon_bundle)
        self.setMinimumSize(1000, 660)
        self.resize(1140, 760)

        self.view = QQuickWidget(self)
        self.view.setResizeMode(QQuickWidget.ResizeMode.SizeRootObjectToView)
        self.view.setClearColor(QColor(THEME['bg']))
        context = self.view.rootContext()
        images_dir = os.path.join(bundle_dir, 'images')
        context.setContextProperty('imagesDir', QUrl.fromLocalFile(images_dir).toString())
        context.setContextProperty('backend', self.backend)
        context.setContextProperty('bridge', self.backend.preview)
        qml_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'qml', 'Main.qml')
        self.view.setSource(QUrl.fromLocalFile(qml_path))
        for error in self.view.errors():
            gui_logger.error(f'Interface Error: {error.toString()}')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view)

        if sys.platform == 'darwin':
            macos_quit_action = QAction('Quit VibeRPC', self)
            macos_quit_action.setMenuRole(QAction.MenuRole.QuitRole)
            macos_quit_action.triggered.connect(self.quit_window)
            self.addAction(macos_quit_action)

        self.gui_timer = QTimer(self)
        self.gui_timer.timeout.connect(self.poll_gui_queue)
        self.gui_timer.start(100)

        self.log_timer = QTimer(self)
        self.log_timer.timeout.connect(self.backend.poll)
        self.log_timer.start(100)

        self.backend.checkUpdates()

        just_updated = '--updated' in sys.argv
        if just_updated:
            gui_logger.info(f'Updated to Version {__version__}')
        if self.backend.setting('JELLYFIN_HOST'):
            self.backend.toggleConnection()
            if just_updated or not self.backend.setting('START_MINIMIZED'):
                self.show()
        else:
            self.show()
            gui_logger.info('Enter Your Server Address in Settings, Then Click Connect')

        self.setup_tray()

    def setup_tray(self) -> None:
        if not self.backend.tray_available:
            return

        tray_icon = self.icon_active if self.backend.is_connected() else self.icon_bundle
        if tray_icon.isNull():
            tray_icon = self.style().standardIcon(self.style().StandardPixmap.SP_TitleBarMenuButton)
            if sys.platform == 'darwin':
                tray_icon.setIsMask(True)

        self.tray_menu = QMenu(self)
        self.tray_icon = QSystemTrayIcon(tray_icon, self)
        self.tray_icon.setToolTip('VibeRPC')

        self.action_connect = self.tray_menu.addAction('Connect')
        font = self.action_connect.font()
        font.setBold(True)
        self.action_connect.setFont(font)
        self.action_connect.triggered.connect(self.backend.toggleConnection)

        self.action_window = self.tray_menu.addAction('Toggle Window')
        self.action_window.triggered.connect(self.toggle_window)
        self.sync_tray(self.backend.is_connected())

        self.tray_menu.addSeparator()
        action_quit = self.tray_menu.addAction('Quit VibeRPC')
        action_quit.triggered.connect(self.quit_window)

        if sys.platform != 'darwin':
            self.tray_icon.setContextMenu(self.tray_menu)

        self.tray_icon.activated.connect(self.activate_tray)
        self.tray_icon.show()

    def sync_tray(self, connected: bool) -> None:
        if self.tray_icon is None or self.action_connect is None:
            return
        self.action_connect.setText('Disconnect' if connected else 'Connect')
        self.tray_icon.setIcon(self.icon_active if connected else self.icon_bundle)
        self.sync_tray_text()

    def activate_tray(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.maximize_window()
        elif (
            reason == QSystemTrayIcon.ActivationReason.Context
            and sys.platform == 'darwin'
            and self.tray_menu is not None
        ):
            self.tray_menu.exec(QCursor.pos())

    def poll_gui_queue(self) -> None:
        try:
            message = self.gui_queue.get_nowait()
            if message == 'CONNECT':
                self.backend.toggleConnection()
            elif message in ('MAXIMIZE', 'FOCUS'):
                self.maximize_window()
            elif message == 'QUIT':
                self.quit_window()
        except queue.Empty:
            pass

    def sync_tray_text(self) -> None:
        if self.action_window is not None:
            if self.isVisible() and not self.isMinimized():
                self.action_window.setText('Hide Window')
            else:
                self.action_window.setText('Show Window')

    def sync_activity(self) -> None:
        # The live preview only polls Jellyfin while the window can be seen
        self.backend.preview.set_active(self.isVisible() and not self.isMinimized())
        self.sync_tray_text()

    def showEvent(self, event: QShowEvent) -> None:
        self.sync_activity()
        super().showEvent(event)

    def hideEvent(self, event: QHideEvent) -> None:
        self.sync_activity()
        super().hideEvent(event)

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.WindowStateChange:
            self.sync_activity()
        super().changeEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        if (
            self.tray_icon is not None
            and self.backend.setting('MINIMIZE_ON_CLOSE')
            and event.spontaneous()
        ):
            event.ignore()
            self.hide()
        else:
            event.accept()
            self.quit_window()

    def maximize_window(self) -> None:
        self.showNormal()
        self.activateWindow()
        self.raise_()

    def toggle_window(self) -> None:
        if self.isVisible() and not self.isMinimized():
            self.hide()
        else:
            self.maximize_window()

    def quit_window(self) -> None:
        if self.is_quitting:
            return
        self.is_quitting = True
        self.backend.rpc_worker.stop()
        if self.tray_icon is not None:
            self.tray_icon.hide()
        os._exit(0)


class RPCApplication(QApplication):
    def __init__(self, argv: list[str], gui_queue: Queue[str]) -> None:
        super().__init__(argv)
        self.gui_queue = gui_queue
        self._prev_state = self.applicationState()

    def event(self, event: QEvent) -> bool:
        if sys.platform == 'darwin' and event.type() == QEvent.Type.ApplicationStateChange:
            state = self.applicationState()
            if (
                self._prev_state == Qt.ApplicationState.ApplicationActive
                and state == Qt.ApplicationState.ApplicationActive
            ):
                self.gui_queue.put('MAXIMIZE')

            self._prev_state = state
        return super().event(event)


def apply_theme(app: QApplication) -> None:
    app.setStyle('Fusion')
    if sys.platform == 'win32':
        app.setFont(QFont('Segoe UI', 10))
    palette = QPalette()
    background_color = QColor(THEME['bg'])
    text_color = QColor(THEME['text'])
    palette.setColor(QPalette.ColorRole.Window, background_color)
    palette.setColor(QPalette.ColorRole.WindowText, text_color)
    palette.setColor(QPalette.ColorRole.Base, QColor(THEME['input']))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(THEME['card']))
    palette.setColor(QPalette.ColorRole.ToolTipText, text_color)
    palette.setColor(QPalette.ColorRole.Text, text_color)
    palette.setColor(QPalette.ColorRole.Button, QColor(THEME['input']))
    palette.setColor(QPalette.ColorRole.ButtonText, text_color)
    palette.setColor(QPalette.ColorRole.Highlight, QColor(THEME['gold']))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(THEME['on_gold']))
    app.setPalette(palette)
    app.setStyleSheet(
        f'QToolTip {{ background-color: {THEME["card"]}; color: {THEME["text"]};'
        f' border: 1px solid {THEME["border"]}; padding: 6px; }}'
        f'QMenu {{ background-color: {THEME["card"]}; color: {THEME["text"]};'
        f' border: 1px solid {THEME["border"]}; padding: 4px; }}'
        f'QMenu::item {{ padding: 6px 20px; border-radius: 4px; }}'
        f'QMenu::item:selected {{ background-color: {THEME["gold"]}; color: {THEME["on_gold"]}; }}'
    )


def main() -> None:
    gui_queue: Queue[str] = Queue()

    QQuickStyle.setStyle('Basic')
    app = RPCApplication(sys.argv, gui_queue)
    app.setQuitOnLastWindowClosed(False)
    script_dir = os.path.abspath(os.path.dirname(__file__))
    if getattr(sys, 'frozen', False):
        bundle_dir = getattr(sys, '_MEIPASS', script_dir)
    else:
        bundle_dir = os.path.abspath(os.path.join(script_dir, '..', '..'))
    apply_theme(app)

    client = QLocalSocket()
    ipc_server_name = 'jellyfin_rpc'
    client.connectToServer(ipc_server_name)
    if client.waitForConnected(500):
        client.write(b'FOCUS')
        client.waitForBytesWritten(500)
        sys.exit(0)

    QLocalServer.removeServer(ipc_server_name)
    ipc_server = QLocalServer()
    ipc_server.listen(ipc_server_name)

    def handle_ipc() -> None:
        conn = ipc_server.nextPendingConnection()
        if conn.waitForReadyRead(500) and conn.readAll().data() == b'FOCUS':
            gui_queue.put('FOCUS')
        conn.disconnectFromServer()
        conn.deleteLater()

    ipc_server.newConnection.connect(handle_ipc)

    ini_name, log_name = 'jellyfin_rpc.ini', 'jellyfin_rpc.log'
    png_bundle_name = 'menubar_dimmed.png' if sys.platform == 'darwin' else 'icon.png'
    png_active_name = 'menubar_active.png' if sys.platform == 'darwin' else 'tray_active.png'
    ini_bundle_path = os.path.abspath(os.path.join(bundle_dir, ini_name))
    png_bundle_path = os.path.abspath(os.path.join(bundle_dir, 'images', 'icons', png_bundle_name))
    png_active_path = os.path.abspath(os.path.join(bundle_dir, 'images', 'icons', png_active_name))

    data_dir = os.getenv('VIBE_RPC_DATA_DIR', '')
    if data_dir:
        data_dir = os.path.abspath(data_dir)
    elif sys.platform == 'win32':
        root_dir = os.getenv('APPDATA') or os.path.expanduser('~\\AppData\\Roaming')
        data_dir = os.path.join(root_dir, 'Jellyfin RPC')
    elif sys.platform == 'darwin':
        root_dir = os.path.expanduser('~/Library/Application Support')
        data_dir = os.path.join(root_dir, 'Jellyfin RPC')
    else:
        root_dir = os.getenv('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')
        data_dir = os.path.join(root_dir, 'jellyfin-rpc')

    if data_dir:
        os.makedirs(data_dir, exist_ok=True)
        ini_path = os.path.join(data_dir, ini_name)
        log_path = os.path.join(data_dir, log_name)
    else:
        ini_path, log_path = ini_name, log_name

    if not os.path.isfile(ini_path):
        shutil.copyfile(ini_bundle_path, ini_path)

    config = load_config(ini_path)
    log_level = config.get('LOG_LEVEL', 'INFO').upper()
    log_queue = setup_logging(log_level, log_path)

    rpc_window = RPCWindow(
        ini_path, log_path, gui_queue, log_queue, bundle_dir, png_bundle_path, png_active_path
    )
    rpc_window.ipc_server = ipc_server

    def signal_handler(signum: int, frame: FrameType | None) -> None:
        if rpc_window.is_quitting:
            os._exit(0)
        QTimer.singleShot(0, QApplication.quit)

    signal.signal(signal.SIGINT, signal_handler)
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
