import functools
import html
import logging
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import textwrap
import threading
from collections.abc import Callable
from configparser import ConfigParser, SectionProxy
from contextlib import suppress
from dataclasses import dataclass
from json.decoder import JSONDecodeError
from logging import LogRecord, handlers
from queue import Queue
from types import FrameType
from typing import Protocol

import certifi
import requests
from PySide6.QtCore import QEvent, QPoint, QRectF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QColor,
    QCursor,
    QHideEvent,
    QIcon,
    QIntValidator,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPalette,
    QPixmap,
    QResizeEvent,
    QShowEvent,
    QTextCursor,
)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QMenu,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QSystemTrayIcon,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)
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

rpc_logger = logging.getLogger('RPC')
gui_logger = logging.getLogger('GUI')
logging.addLevelName(15, 'VERBOSE')


TOOLTIPS = {
    'JELLYFIN_HOST': 'Jellyfin server address (e.g., https://jellyfin.example.com or http://localhost:8096).',
    'JELLYFIN_API_KEY': 'Generated automatically when authenticating with Quick Connect.',
    'JELLYFIN_USERNAME': 'Jellyfin username whose playback sessions are displayed in Discord.',
    'LIBRARY_FILTER_MODE': 'Filter behavior for selected libraries. Controls whether these libraries are allowed or blocked.',
    'TAG_FILTER_MODE': 'Filter behavior for selected tags. Controls whether these tags are allowed or blocked.',
    'TMDB_API_KEY': 'Required for posters if your Jellyfin server is hosted locally.',
    'TMDB_LANGUAGES': "Comma-separated list of languages for posters. Uses TMDB's default image order when unset.",
    'ALWAYS_USE_TMDB': 'Uses TMDB as the primary source for posters over local Jellyfin artwork.',
    'SEASON_OVER_SERIES': 'Prioritizes season posters over series posters for TV shows.',
    'TEXTLESS_POSTERS': 'Prioritizes textless TMDB posters over language-specific posters.',
    'SEARCH_MUSICBRAINZ': 'Searches MusicBrainz by artist and album title when IDs are missing in Jellyfin.',
    'ALWAYS_USE_COVERART': 'Uses the Cover Art Archive as the primary source for album covers over local Jellyfin artwork.',
    'RELEASE_OVER_GROUP': 'Prioritizes release artwork over release group artwork for music.',
    'SHOW_JELLYFIN_LOGO': 'Shows a small Jellyfin logo in the bottom right of the poster or album cover.',
    'SHOW_SERVER_NAME': 'Shows your Jellyfin server name as the activity name instead of "Jellyfin".',
    'HIDE_MEDIA_TITLE': 'Hides the media title from your Discord status using your server name or "Jellyfin".',
    'ARTIST_IN_STATUS': 'Prioritizes the artist (and album) in your Discord status instead of the track name.',
    'IMDB_EXTERNAL_LINKS': 'Prioritizes IMDb for external links over other metadata providers.',
    'POLLING_RATE': 'Interval in seconds to poll Jellyfin sessions, or the minimum delay between WebSocket events.',
    'SEEK_THRESHOLD': "Playback jump in seconds required to resync Discord's elapsed timer when seeking.",
    'PAUSED_TIMEOUT': 'Delay in seconds before clearing the activity when paused. Set to 0 to clear immediately.',
    'SHOW_CLIENT_NAME': 'Shows the Jellyfin client you are using (e.g., "Watching on Jellyfin with Odin").',
    'SHOW_CLIENT_LOGO': 'Replaces the small Jellyfin logo with the logo of your client (e.g., Odin, Infuse, Swiftfin) when it is recognized.',
    'CUSTOM_POSTER_URL': 'Uses posters from a custom URL based on the IMDb ID of movies and shows. Falls back to the default poster if the image is not found.',
    'START_MINIMIZED': 'Starts hidden in the system tray when the connection starts automatically.',
    'MINIMIZE_ON_CLOSE': 'Keeps JusticeRPC running in the system tray when the window is closed.',
}

WRAPPED_TOOLTIPS = {key: '\n'.join(textwrap.wrap(desc, width=48)) for key, desc in TOOLTIPS.items()}


THEME = {
    'bg': '#14100c',
    'sidebar': '#1b150f',
    'card': '#1d1711',
    'console': '#110d0a',
    'input': '#2a2119',
    'hover': '#261e16',
    'selected': '#2f2519',
    'disabled': '#1f1913',
    'line': '#2e241a',
    'border': '#3d3023',
    'text': '#efe6d6',
    'nav': '#cbbba3',
    'muted': '#a8977f',
    'dim': '#6f6252',
    'gold': '#e8b04a',
    'gold_light': '#f3c66a',
    'gold_dark': '#b9771f',
    'on_gold': '#1a120a',
    'green': '#6fcf7f',
}

DEFAULT_POSTER_URL = 'https://btttr.cc/poster-n/imdb/poster-default/{imdb_id}.jpg?tag=none'

REVIEW_SITES = {
    'imdb': ('IMDb', 'Movies and shows.'),
    'tmdb': ('TMDB', 'Movies and shows.'),
    'letterboxd': ('Letterboxd', 'Movies only.'),
    'rottentomatoes': ('Rotten Tomatoes', 'Movies and shows.'),
    'metacritic': ('Metacritic', 'Movies and shows.'),
    'trakt': ('Trakt', 'Movies and shows.'),
}


@dataclass
class LabeledEntry:
    widget: QLineEdit
    obfuscate: bool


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


class UpdateChecker(QThread):
    update_signal = Signal(str)

    @staticmethod
    def parse_version(version_tag: str) -> tuple[int, ...]:
        return tuple(int(part) for part in version_tag.lstrip('v').split('.'))

    def run(self) -> None:
        try:
            response = requests.get(
                'https://api.github.com/repos/mozak7726/JusticeRPC/releases/latest',
                timeout=5,
                verify=certifi.where(),
            )
            response.raise_for_status()
            version_tag = response.json()['tag_name'].lstrip('v')
            if self.parse_version(__version__) < self.parse_version(version_tag):
                self.update_signal.emit(version_tag)
        except (RequestException, JSONDecodeError, KeyError) as e:
            gui_logger.warning(f'GitHub Version Check Failed ({type(e).__name__})')
            gui_logger.debug(e)


class SegmentedButton(QWidget):
    def __init__(self, options: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.button_group = QButtonGroup(self)
        self.button_group.setExclusive(True)
        self.buttons: dict[str, QPushButton] = {}

        for i, text in enumerate(options):
            button = QPushButton(text)
            button.setFixedHeight(28)
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            if i == 0:
                button.setStyleSheet('border-top-right-radius: 0; border-bottom-right-radius: 0;')
            else:
                button.setStyleSheet('border-top-left-radius: 0; border-bottom-left-radius: 0;')

            self.button_group.addButton(button, i)
            layout.addWidget(button)
            self.buttons[text] = button

    def set_value(self, value: str) -> None:
        if value in self.buttons:
            self.buttons[value].setChecked(True)

    def get_value(self) -> str:
        button = self.button_group.checkedButton()
        return button.text() if button else ''


class ToggleSwitch(QCheckBox):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(40, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def hitButton(self, pos: QPoint) -> bool:
        return self.rect().contains(pos)

    def paintEvent(self, event: QPaintEvent) -> None:
        checked, enabled = self.isChecked(), self.isEnabled()
        if enabled:
            track = QColor(THEME['gold'] if checked else '#3a3029')
            knob = QColor('#fff6e0' if checked else '#b8a990')
        else:
            track = QColor('#5a4a33' if checked else '#261f18')
            knob = QColor('#8a7b66')
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(QRectF(self.rect()), 11, 11)
        painter.setBrush(knob)
        knob_x = self.width() - 20 if checked else 2
        painter.drawEllipse(QRectF(knob_x, 2, 18, 18))
        painter.end()


class BannerImage(QWidget):
    def __init__(self, image_path: str) -> None:
        super().__init__()
        self.pixmap = QPixmap(image_path)
        if self.pixmap.isNull():
            self.hide()

    def resizeEvent(self, event: QResizeEvent) -> None:
        if not self.pixmap.isNull():
            ratio = self.pixmap.height() / self.pixmap.width()
            self.setFixedHeight(round(self.width() * ratio))
        super().resizeEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(self.rect(), self.pixmap)
        painter.end()


class SettingRow(QFrame):
    def __init__(self, title: str, description: str = '', badge: str = '') -> None:
        super().__init__()
        self.setObjectName('setting_row')
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.switch = ToggleSwitch()

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(12)

        text_layout = QVBoxLayout()
        text_layout.setSpacing(2)
        title_layout = QHBoxLayout()
        title_layout.setSpacing(8)
        label_title = QLabel(title)
        label_title.setObjectName('row_title')
        title_layout.addWidget(label_title)
        if badge:
            label_badge = QLabel(badge)
            label_badge.setObjectName('badge')
            title_layout.addWidget(label_badge)
        title_layout.addStretch()
        text_layout.addLayout(title_layout)
        if description:
            label_desc = QLabel(description)
            label_desc.setObjectName('row_desc')
            label_desc.setWordWrap(True)
            text_layout.addWidget(label_desc)

        layout.addLayout(text_layout, stretch=1)
        layout.addWidget(self.switch, alignment=Qt.AlignmentFlag.AlignVCenter)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.switch.isEnabled():
            self.switch.click()
        super().mouseReleaseEvent(event)


class LibrarySelectorWindow(QDialog):
    def __init__(
        self,
        parent: QWidget,
        config: SectionProxy,
        jf_host: str,
        jf_api_key: str,
        jf_username: str,
        library_filter_mode: str,
        selected_libraries: str,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle('Library Selector')
        self.resize(210, 300)
        self.setModal(True)

        self.jf_host = jf_host
        self.jf_api_key = jf_api_key
        self.jf_username = jf_username
        self.selected_libraries = selected_libraries
        self.checkbox_map: dict[str, QCheckBox] = {}

        layout = QVBoxLayout(self)
        title = QLabel(library_filter_mode)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet('font-weight: bold; font-size: 14px; margin-bottom: 8px;')
        layout.addWidget(title)

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_content = QWidget()
        self.scroll_layout = QVBoxLayout(self.scroll_content)
        self.scroll_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll_area.setWidget(self.scroll_content)
        layout.addWidget(self.scroll_area)

        self.button_save = QPushButton('Save Selection')
        self.button_save.setFixedHeight(28)
        self.button_save.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button_save.clicked.connect(self.save_selection)
        layout.addWidget(self.button_save)

        self.retrieve_libraries(config)

    def retrieve_libraries(self, config: SectionProxy) -> None:
        device_id = get_device_id(config)
        headers = {
            'Accept': 'application/json',
            'Authorization': build_auth_header(device_id, self.jf_api_key),
        }
        try:
            response = requests.get(
                f'{self.jf_host}/Users', headers=headers, timeout=5, verify=certifi.where()
            )
            response.raise_for_status()
            users_data = response.json()

            user_id = None
            for user in users_data:
                if self.jf_username == user.get('Name', ''):
                    user_id = user.get('Id')
            if user_id is None:
                self.scroll_layout.addWidget(QLabel(f'User Not Found: {self.jf_username}'))
                return

            response = requests.get(
                f'{self.jf_host}/Users/{user_id}/Views',
                headers=headers,
                timeout=5,
                verify=certifi.where(),
            )
            response.raise_for_status()
            if not (libraries := response.json().get('Items', [])):
                self.scroll_layout.addWidget(QLabel('No Libraries Found'))
                return

            selected_list = [x.strip() for x in self.selected_libraries.split(',') if x.strip()]
            for library in libraries:
                library_id = library.get('Id')
                checkbox = QCheckBox(library.get('Name'))
                checkbox.setCursor(Qt.CursorShape.PointingHandCursor)
                checkbox.setChecked(library_id in selected_list)
                self.scroll_layout.addWidget(checkbox)
                self.checkbox_map[library_id] = checkbox

        except RequestException as e:
            gui_logger.error(f'Failed to Retrieve Libraries: {e}')
            self.scroll_layout.addWidget(QLabel('Error Retrieving Libraries'))

    def save_selection(self) -> None:
        self.selected_libraries = ','.join(
            [
                library_id
                for library_id, checkbox in self.checkbox_map.items()
                if checkbox.isChecked()
            ]
        )
        self.accept()


class TagSelectorWindow(QDialog):
    def __init__(self, parent: QWidget, tag_filter_mode: str, selected_tags: str) -> None:
        super().__init__(parent)
        self.setWindowTitle('Tag Selector')
        self.resize(210, 300)
        self.setModal(True)

        self.selected_tags = selected_tags
        self.checkbox_map: dict[str, QCheckBox] = {}

        layout = QVBoxLayout(self)
        title = QLabel(tag_filter_mode)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet('font-weight: bold; font-size: 14px; margin-bottom: 4px;')
        layout.addWidget(title)

        self.tag_input = QLineEdit()
        self.tag_input.setFixedHeight(28)
        self.tag_input.setPlaceholderText('Type Tag and Press Enter...')
        self.tag_input.returnPressed.connect(self.add_entry_tag)
        layout.addWidget(self.tag_input)

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_content = QWidget()
        self.scroll_layout = QVBoxLayout(self.scroll_content)
        self.scroll_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll_layout.setSpacing(4)
        self.scroll_area.setWidget(self.scroll_content)
        layout.addWidget(self.scroll_area)

        self.button_save = QPushButton('Save Selection')
        self.button_save.setFixedHeight(28)
        self.button_save.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button_save.setAutoDefault(False)
        self.button_save.setDefault(False)
        self.button_save.clicked.connect(self.save_selection)
        layout.addWidget(self.button_save)

        self.populate_existing_tags()

    def populate_existing_tags(self) -> None:
        existing_tags = [x.strip() for x in self.selected_tags.split(',') if x.strip()]
        for tag_name in existing_tags:
            self.create_checkbox(tag_name)

    def add_entry_tag(self) -> None:
        if not (tag_text := self.tag_input.text().strip()):
            return

        existing_tags = {name.lower(): name for name in self.checkbox_map}
        if tag_text.lower() in existing_tags:
            checkbox = self.checkbox_map[existing_tags[tag_text.lower()]]
            checkbox.setChecked(True)
            self.tag_input.clear()
            return

        self.create_checkbox(tag_text)
        self.tag_input.clear()

    def create_checkbox(self, tag_name: str) -> None:
        checkbox = QCheckBox(tag_name)
        checkbox.setCursor(Qt.CursorShape.PointingHandCursor)
        checkbox.setChecked(True)

        def handle_toggle(is_checked: bool) -> None:
            if not is_checked:
                self.scroll_layout.removeWidget(checkbox)
                checkbox.deleteLater()
                self.checkbox_map.pop(tag_name, None)

        checkbox.toggled.connect(handle_toggle)
        self.scroll_layout.addWidget(checkbox)
        self.checkbox_map[tag_name] = checkbox

    def save_selection(self) -> None:
        self.selected_tags = ','.join(self.checkbox_map.keys())
        self.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.tag_input.hasFocus():
                self.add_entry_tag()
            event.accept()
            return
        super().keyPressEvent(event)


class RPCWindow(QWidget):
    def __init__(
        self,
        ini_path: str,
        log_path: str,
        config: SectionProxy,
        gui_queue: Queue[str],
        log_queue: Queue[LogRecord],
        png_bundle_path: str,
        png_active_path: str,
    ) -> None:
        super().__init__()
        self.ipc_server: QLocalServer | None = None
        self.tray_icon: QSystemTrayIcon | None = None
        self.tray_menu: QMenu | None = None
        self.action_connect: QAction | None = None
        self.action_window: QAction | None = None

        self.ini_path = ini_path
        self.log_path = log_path
        self.config = config
        self.gui_queue = gui_queue
        self.log_queue = log_queue
        self.png_bundle_path = png_bundle_path
        self.png_active_path = png_active_path
        images_dir = os.path.dirname(os.path.dirname(png_bundle_path))
        self.banner_path = os.path.join(images_dir, 'assets', 'justice_rpc_banner_wide.png')

        self.icon_bundle = QIcon(self.png_bundle_path)
        self.icon_active = QIcon(self.png_active_path)
        if sys.platform == 'darwin':
            self.icon_bundle.setIsMask(True)
            self.icon_active.setIsMask(True)

        self.rpc_worker = RPCWorker(
            functools.partial(start_discord_rpc, ini_path, log_path), log_queue
        )
        self.is_connected = False
        self.is_quitting = False

        self.entries: dict[str, LabeledEntry] = {}
        self.checkboxes: dict[str, QCheckBox] = {}
        self.advanced_vars: dict[str, QLineEdit] = {}

        self.create_window()
        self.load_config()

        self.gui_timer = QTimer(self)
        self.gui_timer.timeout.connect(self.poll_gui_queue)
        self.gui_timer.start(100)

        self.log_timer = QTimer(self)
        self.log_timer.timeout.connect(self.poll_log_queue)
        self.log_timer.start(100)

        self.status_timer = QTimer(self)
        self.status_timer.timeout.connect(self.poll_process_status)
        self.status_timer.start(1000)

        self.update_checker = UpdateChecker(self)
        self.update_checker.update_signal.connect(self.show_update_banner)
        self.update_checker.start()

        if self.entries['JELLYFIN_HOST'].widget.text():
            self.toggle_connection()
            if not self.checkboxes['START_MINIMIZED'].isChecked():
                self.show()
        else:
            self.show()
            gui_logger.info('Enter Host and Click Connect')

        self.setup_tray()

    def create_window(self) -> None:
        self.setWindowTitle(f'Justice RPC v{__version__}')
        if sys.platform != 'darwin':
            self.setWindowIcon(self.icon_bundle)
        self.setMinimumSize(900, 640)
        self.resize(980, 700)

        root_layout = QHBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName('sidebar')
        sidebar.setFixedWidth(220)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(16, 24, 16, 18)
        side_layout.setSpacing(4)

        label_title = QLabel('Justice RPC')
        label_title.setObjectName('app_title')
        label_title.setContentsMargins(6, 0, 0, 0)
        side_layout.addWidget(label_title)

        label_subtitle = QLabel('Discord Rich Presence for Jellyfin')
        label_subtitle.setObjectName('app_subtitle')
        label_subtitle.setWordWrap(True)
        label_subtitle.setContentsMargins(6, 0, 0, 0)
        side_layout.addWidget(label_subtitle)
        side_layout.addSpacing(22)

        self.stack = QStackedWidget()
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        pages: list[tuple[str, str, Callable[[QVBoxLayout], None], bool]] = [
            ('Home', '', self.build_home_page, False),
            ('Discord', 'Choose what your Discord status shows.', self.build_discord_page, True),
            ('Artwork', 'Posters and album covers.', self.build_artwork_page, True),
            ('Filters', 'Hide some libraries or tags from Discord.', self.build_filter_page, True),
            ('Settings', 'System and advanced options.', self.build_settings_page, True),
        ]
        for index, (name, subtitle, builder, scrollable) in enumerate(pages):
            button_nav = QPushButton(name)
            button_nav.setObjectName('nav')
            button_nav.setCheckable(True)
            button_nav.setFixedHeight(38)
            button_nav.setCursor(Qt.CursorShape.PointingHandCursor)
            self.nav_group.addButton(button_nav, index)
            side_layout.addWidget(button_nav)
            self.stack.addWidget(self.create_page(name, subtitle, builder, scrollable))
        self.nav_group.idClicked.connect(self.show_page)

        side_layout.addStretch()

        self.label_update = QLabel('')
        self.label_update.setObjectName('update')
        self.label_update.setOpenExternalLinks(True)
        self.label_update.setWordWrap(True)
        self.label_update.hide()
        side_layout.addWidget(self.label_update)

        self.label_status = QLabel()
        self.label_status.setObjectName('status')
        side_layout.addWidget(self.label_status)
        side_layout.addSpacing(6)

        self.button_connect = QPushButton('Connect')
        self.button_connect.setObjectName('connect')
        self.button_connect.setFixedHeight(40)
        self.button_connect.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button_connect.clicked.connect(self.on_connect_clicked)
        side_layout.addWidget(self.button_connect)

        root_layout.addWidget(sidebar)
        root_layout.addWidget(self.stack, stretch=1)
        self.show_page(0)
        self.update_status()

        if not QSystemTrayIcon.isSystemTrayAvailable():
            checkbox_minimize = self.checkboxes.get('MINIMIZE_ON_CLOSE')
            if checkbox_minimize:
                checkbox_minimize.setChecked(False)
                checkbox_minimize.setEnabled(False)
                checkbox_minimize.setCursor(Qt.CursorShape.ForbiddenCursor)
                checkbox_minimize.setToolTip(
                    'This desktop environment does not have a system tray.'
                )

        if sys.platform == 'darwin':
            macos_quit_action = QAction('Quit JusticeRPC', self)
            macos_quit_action.setMenuRole(QAction.MenuRole.QuitRole)
            macos_quit_action.triggered.connect(self.quit_window)
            self.addAction(macos_quit_action)

    def create_page(
        self,
        title: str,
        subtitle: str,
        builder: Callable[[QVBoxLayout], None],
        scrollable: bool,
    ) -> QWidget:
        content = QWidget()
        content.setObjectName('page')
        layout = QVBoxLayout(content)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(14)

        if subtitle:
            label_title = QLabel(title)
            label_title.setObjectName('page_title')
            layout.addWidget(label_title)
            label_subtitle = QLabel(subtitle)
            label_subtitle.setObjectName('page_subtitle')
            layout.addWidget(label_subtitle)
            layout.addSpacing(4)

        builder(layout)
        if not scrollable:
            return content

        layout.addStretch()
        scroll_area = QScrollArea()
        scroll_area.setObjectName('page_scroll')
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setWidget(content)
        return scroll_area

    def create_card(
        self,
        layout: QVBoxLayout,
        title: str,
        description: str = '',
        stretch: int = 0,
        badge: str = '',
    ) -> QVBoxLayout:
        card = QFrame()
        card.setObjectName('card')
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(18, 16, 18, 16)
        card_layout.setSpacing(4)

        title_layout = QHBoxLayout()
        title_layout.setSpacing(8)
        label_title = QLabel(title)
        label_title.setObjectName('card_title')
        title_layout.addWidget(label_title)
        if badge:
            label_badge = QLabel(badge)
            label_badge.setObjectName('badge')
            title_layout.addWidget(label_badge)
        title_layout.addStretch()
        card_layout.addLayout(title_layout)
        if description:
            label_desc = QLabel(description)
            label_desc.setObjectName('card_desc')
            label_desc.setWordWrap(True)
            card_layout.addWidget(label_desc)
        card_layout.addSpacing(6)

        layout.addWidget(card, stretch=stretch)
        return card_layout

    def build_home_page(self, layout: QVBoxLayout) -> None:
        layout.addWidget(BannerImage(self.banner_path))
        card = self.create_card(
            layout,
            'Jellyfin Server',
            'Leave the API key and username blank to sign in with Quick Connect.',
        )
        self.entries['JELLYFIN_HOST'] = self.create_labeled_entry(
            card,
            'Jellyfin Host',
            placeholder='https://jellyfin.example.com',
            tooltip=WRAPPED_TOOLTIPS['JELLYFIN_HOST'],
        )
        row = QHBoxLayout()
        row.setSpacing(12)
        self.entries['JELLYFIN_API_KEY'] = self.create_labeled_entry(
            row,
            'API Key',
            placeholder='Leave Blank for Quick Connect',
            tooltip=WRAPPED_TOOLTIPS['JELLYFIN_API_KEY'],
            obfuscate=True,
        )
        self.entries['JELLYFIN_USERNAME'] = self.create_labeled_entry(
            row,
            'Username',
            placeholder='Leave Blank for Quick Connect',
            tooltip=WRAPPED_TOOLTIPS['JELLYFIN_USERNAME'],
        )
        card.addSpacing(6)
        card.addLayout(row)

        console = self.create_card(layout, 'Console', stretch=1)
        self.text_log = QTextBrowser()
        self.text_log.setOpenExternalLinks(True)
        console.addWidget(self.text_log, stretch=1)

    def build_discord_page(self, layout: QVBoxLayout) -> None:
        card = self.create_card(layout, 'Activity')
        self.create_checkbox(card, 'SHOW_CLIENT_NAME', 'Show Client Name', badge='NEW')
        self.create_checkbox(card, 'SHOW_SERVER_NAME', 'Show Server Name')
        self.create_checkbox(card, 'HIDE_MEDIA_TITLE', 'Hide Media Title')
        self.create_checkbox(card, 'ARTIST_IN_STATUS', 'Prefer Artist in Music Status')
        self.create_checkbox(card, 'SHOW_JELLYFIN_LOGO', 'Show Small Jellyfin Logo')
        self.create_checkbox(card, 'SHOW_CLIENT_LOGO', 'Use Client Logo Instead', badge='NEW')
        self.create_checkbox(card, 'IMDB_EXTERNAL_LINKS', 'Prefer IMDb External Links')

        card = self.create_card(
            layout,
            'Review Buttons',
            badge='NEW',
            description='Pick up to 2 sites. Each button opens the page of the movie or show '
            'you are watching (found via Wikidata), or a search if the page is unknown. '
            "Discord doesn't show you your own buttons: only other users can see them.",
        )
        self.review_switches: dict[str, ToggleSwitch] = {}
        for site, (name, description) in REVIEW_SITES.items():
            row_review = SettingRow(name, description)
            row_review.switch.clicked.connect(self.on_review_changed)
            card.addWidget(row_review)
            self.review_switches[site] = row_review.switch

        card = self.create_card(
            layout, 'Media Types', 'Choose which media types are shown on Discord.'
        )
        media_layout = QGridLayout()
        media_layout.setContentsMargins(0, 0, 0, 0)
        media_layout.setHorizontalSpacing(8)
        media_layout.setVerticalSpacing(0)
        media_layout.addWidget(self.create_checkbox(None, 'MOVIES', 'Movies'), 0, 0)
        media_layout.addWidget(self.create_checkbox(None, 'SHOWS', 'Shows'), 0, 1)
        media_layout.addWidget(self.create_checkbox(None, 'MUSIC', 'Music'), 1, 0)
        media_layout.addWidget(self.create_checkbox(None, 'LIVETV', 'Live TV'), 1, 1)
        card.addLayout(media_layout)

    def build_artwork_page(self, layout: QVBoxLayout) -> None:
        card = self.create_card(layout, 'Custom Posters')
        row_custom = SettingRow('Use Custom Posters', TOOLTIPS['CUSTOM_POSTER_URL'], badge='NEW')
        row_custom.switch.clicked.connect(self.on_custom_poster_toggled)
        self.switch_custom_poster = row_custom.switch
        card.addWidget(row_custom)

        self.entry_custom_poster = QLineEdit()
        self.entry_custom_poster.setFixedHeight(34)
        self.entry_custom_poster.setPlaceholderText(DEFAULT_POSTER_URL)
        self.entry_custom_poster.setToolTip('URL template. {imdb_id} is replaced by the IMDb ID.')
        self.entry_custom_poster.editingFinished.connect(self.on_custom_poster_edited)
        wrapper = QHBoxLayout()
        wrapper.setContentsMargins(12, 0, 12, 4)
        wrapper.addWidget(self.entry_custom_poster)
        card.addLayout(wrapper)

        card = self.create_card(
            layout, 'TMDB', 'Optional. Used for posters when Jellyfin artwork is not reachable.'
        )
        row = QHBoxLayout()
        row.setSpacing(12)
        self.entries['TMDB_API_KEY'] = self.create_labeled_entry(
            row,
            'TMDB API Key',
            placeholder='Leave Blank to Disable',
            tooltip=WRAPPED_TOOLTIPS['TMDB_API_KEY'],
            obfuscate=True,
        )
        self.entries['TMDB_LANGUAGES'] = self.create_labeled_entry(
            row,
            'TMDB Language(s)',
            placeholder='e.g., en, fr',
            tooltip=WRAPPED_TOOLTIPS['TMDB_LANGUAGES'],
        )
        card.addLayout(row)

        card = self.create_card(layout, 'Posters')
        self.create_checkbox(card, 'ALWAYS_USE_TMDB', 'Always Use TMDB')
        self.create_checkbox(card, 'SEASON_OVER_SERIES', 'Prefer Season Posters')
        self.create_checkbox(card, 'TEXTLESS_POSTERS', 'Prefer Textless Posters')

        card = self.create_card(layout, 'Album Covers')
        self.create_checkbox(card, 'SEARCH_MUSICBRAINZ', 'Search MusicBrainz')
        self.create_checkbox(card, 'ALWAYS_USE_COVERART', 'Always Use Cover Art Archive')
        self.create_checkbox(card, 'RELEASE_OVER_GROUP', 'Prefer Release Covers')

    def build_filter_page(self, layout: QVBoxLayout) -> None:
        card = self.create_card(layout, 'Libraries', TOOLTIPS['LIBRARY_FILTER_MODE'])
        self.segmented_filter_mode = SegmentedButton(['Denylist', 'Allowlist'])
        self.segmented_filter_mode.button_group.buttonClicked.connect(self.on_setting_changed)
        button_select_libraries = QPushButton('Select Libraries')
        button_select_libraries.setObjectName('secondary')
        button_select_libraries.setFixedHeight(32)
        button_select_libraries.setCursor(Qt.CursorShape.PointingHandCursor)
        button_select_libraries.clicked.connect(self.select_libraries)
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(self.segmented_filter_mode, stretch=1)
        row.addWidget(button_select_libraries, stretch=1)
        card.addLayout(row)

        card = self.create_card(layout, 'Tags', TOOLTIPS['TAG_FILTER_MODE'])
        self.segmented_tag_filter_mode = SegmentedButton(['Denylist', 'Allowlist'])
        self.segmented_tag_filter_mode.button_group.buttonClicked.connect(self.on_setting_changed)
        button_select_tags = QPushButton('Select Tags')
        button_select_tags.setObjectName('secondary')
        button_select_tags.setFixedHeight(32)
        button_select_tags.setCursor(Qt.CursorShape.PointingHandCursor)
        button_select_tags.clicked.connect(self.select_tags)
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(self.segmented_tag_filter_mode, stretch=1)
        row.addWidget(button_select_tags, stretch=1)
        card.addLayout(row)

    def build_settings_page(self, layout: QVBoxLayout) -> None:
        card = self.create_card(layout, 'System')
        row_startup = SettingRow('Open on Startup', 'Launches JusticeRPC when you log in.')
        row_startup.switch.setChecked(get_startup_status())
        row_startup.switch.toggled.connect(set_startup_status)
        card.addWidget(row_startup)
        self.create_checkbox(card, 'START_MINIMIZED', 'Start Minimized')
        self.create_checkbox(card, 'MINIMIZE_ON_CLOSE', 'Close Button Minimizes to Tray')

        card = self.create_card(layout, 'Advanced')
        advanced_layout = QGridLayout()
        advanced_layout.setHorizontalSpacing(8)
        advanced_layout.setVerticalSpacing(10)
        advanced_layout.setColumnStretch(4, 1)
        card.addLayout(advanced_layout)

        self.advanced_vars['POLLING_RATE'] = self.create_spinbox_row(
            advanced_layout, 0, 'Polling Rate', default_value=5
        )
        self.advanced_vars['POLLING_RATE'].setToolTip(WRAPPED_TOOLTIPS['POLLING_RATE'])
        self.advanced_vars['SEEK_THRESHOLD'] = self.create_spinbox_row(
            advanced_layout, 1, 'Seek Threshold', default_value=10
        )
        self.advanced_vars['SEEK_THRESHOLD'].setToolTip(WRAPPED_TOOLTIPS['SEEK_THRESHOLD'])
        self.advanced_vars['PAUSED_TIMEOUT'] = self.create_spinbox_row(
            advanced_layout, 2, 'Paused Timeout', default_value=300, min_value=0
        )
        self.advanced_vars['PAUSED_TIMEOUT'].setToolTip(WRAPPED_TOOLTIPS['PAUSED_TIMEOUT'])

        label_log_level = QLabel('Console Log Level')
        advanced_layout.addWidget(label_log_level, 3, 0, Qt.AlignmentFlag.AlignRight)
        self.checkbox_log_level = QComboBox()
        self.checkbox_log_level.setView(QListView())
        self.checkbox_log_level.setFixedHeight(32)
        self.checkbox_log_level.setCursor(Qt.CursorShape.PointingHandCursor)
        self.checkbox_log_level.addItems(
            ['DEBUG', 'VERBOSE', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']
        )
        self.checkbox_log_level.currentTextChanged.connect(self.on_setting_changed)
        advanced_layout.addWidget(self.checkbox_log_level, 3, 1, 1, 3)

        card = self.create_card(layout, 'Files', 'Open the configuration or log file.')
        row = QHBoxLayout()
        row.setSpacing(12)
        for text, path in (('Open INI', self.ini_path), ('Open Log', self.log_path)):
            button_open = QPushButton(text)
            button_open.setObjectName('secondary')
            button_open.setFixedSize(120, 32)
            button_open.setCursor(Qt.CursorShape.PointingHandCursor)
            button_open.clicked.connect(lambda _=False, p=path: open_file(p))
            row.addWidget(button_open)
        row.addStretch()
        card.addLayout(row)

    def on_connect_clicked(self) -> None:
        self.toggle_connection()
        if self.is_connected:
            self.show_page(0)

    def show_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        button_nav = self.nav_group.button(index)
        if button_nav is not None:
            button_nav.setChecked(True)

    def update_status(self) -> None:
        if self.is_connected:
            self.label_status.setText('●  Connected')
            self.label_status.setStyleSheet(f'color: {THEME["green"]};')
            self.button_connect.setText('Disconnect')
        else:
            self.label_status.setText('●  Disconnected')
            self.label_status.setStyleSheet(f'color: {THEME["muted"]};')
            self.button_connect.setText('Connect')

    def on_review_changed(self) -> None:
        self.limit_review_buttons()
        self.on_setting_changed()

    def limit_review_buttons(self) -> None:
        is_full = sum(switch.isChecked() for switch in self.review_switches.values()) >= 2
        for switch in self.review_switches.values():
            switch.setEnabled(switch.isChecked() or not is_full)

    def on_custom_poster_toggled(self) -> None:
        is_enabled = self.switch_custom_poster.isChecked()
        if is_enabled and not self.entry_custom_poster.text().strip():
            self.entry_custom_poster.setText(DEFAULT_POSTER_URL)
        self.entry_custom_poster.setEnabled(is_enabled)
        self.on_setting_changed()

    def on_custom_poster_edited(self) -> None:
        if self.entry_custom_poster.isModified():
            self.entry_custom_poster.setModified(False)
            self.on_setting_changed()

    def create_labeled_entry(
        self,
        layout: QBoxLayout,
        label_text: str,
        placeholder: str = '',
        tooltip: str = '',
        obfuscate: bool = False,
    ) -> LabeledEntry:
        container = QVBoxLayout()
        container.setSpacing(4)
        container.setContentsMargins(0, 0, 0, 0)

        label = QLabel(label_text)
        label.setObjectName('field_label')
        if tooltip:
            label.setToolTip(tooltip)
        container.addWidget(label)

        entry = QLineEdit()
        entry.setFixedHeight(34)
        entry.setPlaceholderText(placeholder)
        if obfuscate:
            entry.setEchoMode(QLineEdit.EchoMode.Password)
        if tooltip:
            entry.setToolTip(tooltip)
        container.addWidget(entry)

        layout.addLayout(container)
        return LabeledEntry(entry, obfuscate)

    def create_checkbox(
        self, layout: QVBoxLayout | None, key: str, text: str, badge: str = ''
    ) -> SettingRow:
        row = SettingRow(text, TOOLTIPS.get(key, ''), badge)
        row.switch.clicked.connect(self.on_setting_changed)
        if layout is not None:
            layout.addWidget(row)
        self.checkboxes[key] = row.switch
        return row

    def create_spinbox_row(
        self,
        layout: QGridLayout,
        row: int,
        text: str,
        default_value: int,
        min_value: int = 1,
        max_value: int = 9999,
    ) -> QLineEdit:
        layout.addWidget(QLabel(text), row, 0, Qt.AlignmentFlag.AlignRight)

        button_dec = QPushButton('-')
        button_dec.setObjectName('spin_button')
        button_dec.setFixedSize(28, 28)
        button_dec.setCursor(Qt.CursorShape.PointingHandCursor)

        entry = QLineEdit()
        entry.setFixedSize(50, 28)
        entry.setAlignment(Qt.AlignmentFlag.AlignCenter)
        entry.setValidator(QIntValidator(min_value, max_value, self))

        button_inc = QPushButton('+')
        button_inc.setObjectName('spin_button')
        button_inc.setFixedSize(28, 28)
        button_inc.setCursor(Qt.CursorShape.PointingHandCursor)

        def parse_value() -> int:
            stripped_text = entry.text().rstrip('s').strip()
            try:
                return max(min_value, min(max_value, int(stripped_text)))
            except ValueError:
                return default_value

        def adjust_value(offset: int) -> None:
            new_value = max(min_value, min(max_value, parse_value() + offset))
            entry.setText(f'{new_value}s')
            self.on_setting_changed()

        def on_editing_finished() -> None:
            value = parse_value()
            entry.setText(f'{value}s')
            self.on_setting_changed()

        entry.editingFinished.connect(on_editing_finished)
        button_dec.clicked.connect(lambda: adjust_value(-1))
        button_inc.clicked.connect(lambda: adjust_value(1))

        layout.addWidget(button_dec, row, 1)
        layout.addWidget(entry, row, 2)
        layout.addWidget(button_inc, row, 3)
        return entry

    def load_config(self) -> None:
        self.entries['JELLYFIN_HOST'].widget.setText(self.config.get('JELLYFIN_HOST', ''))
        self.entries['JELLYFIN_API_KEY'].widget.setText(self.config.get('JELLYFIN_API_KEY', ''))
        self.entries['JELLYFIN_USERNAME'].widget.setText(self.config.get('JELLYFIN_USERNAME', ''))
        self.entries['TMDB_API_KEY'].widget.setText(self.config.get('TMDB_API_KEY', ''))
        self.entries['TMDB_LANGUAGES'].widget.setText(self.config.get('TMDB_LANGUAGES', ''))

        library_filter_mode = self.config.get('LIBRARY_FILTER_MODE', 'DENYLIST').capitalize()
        library_filter_mode = {'Blacklist': 'Denylist', 'Whitelist': 'Allowlist'}.get(
            library_filter_mode, library_filter_mode
        )
        self.segmented_filter_mode.set_value(str(library_filter_mode))
        self.selected_libraries = self.config.get('SELECTED_LIBRARIES', '')

        tag_filter_mode = self.config.get('TAG_FILTER_MODE', 'DENYLIST').capitalize()
        tag_filter_mode = {'Blacklist': 'Denylist', 'Whitelist': 'Allowlist'}.get(
            tag_filter_mode, tag_filter_mode
        )
        self.segmented_tag_filter_mode.set_value(str(tag_filter_mode))
        self.selected_tags = self.config.get('SELECTED_TAGS', '')

        media_types = parse_delimited_list(self.config, 'MEDIA_TYPES')
        self.checkboxes['MOVIES'].setChecked('Movies' in media_types)
        self.checkboxes['SHOWS'].setChecked('Shows' in media_types)
        self.checkboxes['MUSIC'].setChecked('Music' in media_types)
        self.checkboxes['LIVETV'].setChecked('LiveTV' in media_types)

        checkbox_vars = [
            ('SHOW_CLIENT_NAME', False),
            ('SHOW_SERVER_NAME', False),
            ('SHOW_JELLYFIN_LOGO', True),
            ('SHOW_CLIENT_LOGO', False),
            ('HIDE_MEDIA_TITLE', False),
            ('ARTIST_IN_STATUS', False),
            ('IMDB_EXTERNAL_LINKS', False),
            ('ALWAYS_USE_TMDB', False),
            ('TEXTLESS_POSTERS', False),
            ('SEASON_OVER_SERIES', False),
            ('SEARCH_MUSICBRAINZ', True),
            ('ALWAYS_USE_COVERART', False),
            ('RELEASE_OVER_GROUP', False),
            ('START_MINIMIZED', True),
            ('MINIMIZE_ON_CLOSE', True),
        ]
        for key, default in checkbox_vars:
            self.checkboxes[key].setChecked(self.config.getboolean(key, default))

        if not QSystemTrayIcon.isSystemTrayAvailable():
            checkbox_minimize = self.checkboxes.get('MINIMIZE_ON_CLOSE')
            if checkbox_minimize:
                checkbox_minimize.setChecked(False)
                checkbox_minimize.setEnabled(False)

        self.advanced_vars['POLLING_RATE'].setText(
            f'{max(1, self.config.getint("POLLING_RATE", 5))}s'
        )
        self.advanced_vars['SEEK_THRESHOLD'].setText(
            f'{max(1, self.config.getint("SEEK_THRESHOLD", 10))}s'
        )
        self.advanced_vars['PAUSED_TIMEOUT'].setText(
            f'{max(0, self.config.getint("PAUSED_TIMEOUT", 300))}s'
        )

        log_level = self.config.get('LOG_LEVEL', 'INFO').upper()
        self.checkbox_log_level.setCurrentText(log_level)

        custom_poster_url = self.config.get('CUSTOM_POSTER_URL', '').strip()
        self.switch_custom_poster.setChecked(bool(custom_poster_url))
        self.entry_custom_poster.setText(custom_poster_url or DEFAULT_POSTER_URL)
        self.entry_custom_poster.setEnabled(bool(custom_poster_url))

        review_sites = {
            site.lower().replace(' ', '')
            for site in parse_delimited_list(self.config, 'REVIEW_BUTTONS')
        }
        for site, switch in self.review_switches.items():
            switch.setChecked(site in review_sites)
        self.limit_review_buttons()

    def save_config(self) -> None:
        config_parser = ConfigParser()
        config_parser.read(self.ini_path, encoding='utf-8')

        for key in [
            'JELLYFIN_HOST',
            'JELLYFIN_API_KEY',
            'JELLYFIN_USERNAME',
            'TMDB_API_KEY',
            'TMDB_LANGUAGES',
        ]:
            config_parser.set('DEFAULT', key, self.entries[key].widget.text())

        config_parser.set('DEFAULT', 'LIBRARY_FILTER_MODE', self.segmented_filter_mode.get_value())
        config_parser.set('DEFAULT', 'SELECTED_LIBRARIES', self.selected_libraries)
        config_parser.set('DEFAULT', 'TAG_FILTER_MODE', self.segmented_tag_filter_mode.get_value())
        config_parser.set('DEFAULT', 'SELECTED_TAGS', self.selected_tags)
        config_parser.set(
            'DEFAULT', 'POLLING_RATE', self.advanced_vars['POLLING_RATE'].text().rstrip('s')
        )
        config_parser.set(
            'DEFAULT', 'SEEK_THRESHOLD', self.advanced_vars['SEEK_THRESHOLD'].text().rstrip('s')
        )
        config_parser.set(
            'DEFAULT', 'PAUSED_TIMEOUT', self.advanced_vars['PAUSED_TIMEOUT'].text().rstrip('s')
        )
        config_parser.set('DEFAULT', 'LOG_LEVEL', self.checkbox_log_level.currentText())

        custom_poster_url = ''
        if self.switch_custom_poster.isChecked():
            custom_poster_url = self.entry_custom_poster.text().strip()
        config_parser.set('DEFAULT', 'CUSTOM_POSTER_URL', custom_poster_url)
        review_sites = [site for site, switch in self.review_switches.items() if switch.isChecked()]
        config_parser.set('DEFAULT', 'REVIEW_BUTTONS', ', '.join(review_sites))

        type_mapping = {'MOVIES': 'Movies', 'SHOWS': 'Shows', 'MUSIC': 'Music', 'LIVETV': 'LiveTV'}
        media_types = [
            type_mapping[key]
            for key in ['MOVIES', 'SHOWS', 'MUSIC', 'LIVETV']
            if self.checkboxes[key].isChecked()
        ]
        config_parser.set('DEFAULT', 'MEDIA_TYPES', ','.join(media_types))

        for key in self.checkboxes:
            if key not in ('MOVIES', 'SHOWS', 'MUSIC', 'LIVETV'):
                config_parser.set('DEFAULT', key, str(self.checkboxes[key].isChecked()).lower())

        with open(self.ini_path, 'w', encoding='utf-8') as f:
            config_parser.write(f)

    def select_libraries(self) -> None:
        jf_host = self.entries['JELLYFIN_HOST'].widget.text().rstrip('/')
        if not jf_host:
            gui_logger.error('Missing Jellyfin Host')
            return

        jf_api = self.entries['JELLYFIN_API_KEY'].widget.text()
        if not jf_api:
            gui_logger.error('Missing Jellyfin API Key')
            return

        selector = LibrarySelectorWindow(
            self,
            self.config,
            jf_host,
            jf_api,
            self.entries['JELLYFIN_USERNAME'].widget.text(),
            self.segmented_filter_mode.get_value(),
            self.selected_libraries,
        )
        if selector.exec():
            self.selected_libraries = selector.selected_libraries
            self.on_setting_changed()

    def select_tags(self) -> None:
        jf_host = self.entries['JELLYFIN_HOST'].widget.text().rstrip('/')
        if not jf_host:
            gui_logger.error('Missing Jellyfin Host')
            return

        jf_api_key = self.entries['JELLYFIN_API_KEY'].widget.text()
        if not jf_api_key:
            gui_logger.error('Missing Jellyfin API Key')
            return

        jf_username = self.entries['JELLYFIN_USERNAME'].widget.text()
        if not jf_username:
            gui_logger.error('Missing Jellyfin Username')
            return

        selector = TagSelectorWindow(
            self, self.segmented_tag_filter_mode.get_value(), self.selected_tags
        )
        if selector.exec():
            self.selected_tags = selector.selected_tags
            self.on_setting_changed()

    def on_setting_changed(self) -> None:
        if self.sender() in (
            self.checkboxes['START_MINIMIZED'],
            self.checkboxes.get('MINIMIZE_ON_CLOSE'),
        ):
            self.save_config()
            return

        self.save_config()
        if self.is_connected:
            self.toggle_connection()
            self.toggle_connection()

        if self.sender() == self.checkbox_log_level:
            gui_logger.setLevel(
                get_valid_level(self.checkbox_log_level.currentText(), logging.INFO)
            )

    def toggle_connection(self) -> None:
        self.save_config()
        if not self.is_connected:
            self.rpc_worker.start()
            for entry_data in self.entries.values():
                entry_data.widget.setReadOnly(True)
                entry_data.widget.setEnabled(False)
                if entry_data.obfuscate:
                    entry_data.widget.setEchoMode(QLineEdit.EchoMode.Password)
            if self.tray_icon is not None and self.action_connect is not None:
                self.action_connect.setText('Disconnect')
                self.tray_icon.setIcon(self.icon_active)
            self.is_connected = True
        else:
            self.rpc_worker.stop()
            for entry_data in self.entries.values():
                entry_data.widget.setReadOnly(False)
                entry_data.widget.setEnabled(True)
                if entry_data.obfuscate:
                    entry_data.widget.setEchoMode(QLineEdit.EchoMode.Normal)
            if self.tray_icon is not None and self.action_connect is not None:
                self.action_connect.setText('Connect')
                self.tray_icon.setIcon(self.icon_bundle)
            self.is_connected = False
        self.update_status()

    def setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return

        tray_icon = self.icon_active if self.is_connected else self.icon_bundle
        if tray_icon.isNull():
            tray_icon = self.style().standardIcon(self.style().StandardPixmap.SP_TitleBarMenuButton)
            if sys.platform == 'darwin':
                tray_icon.setIsMask(True)

        self.tray_menu = QMenu(self)
        self.tray_icon = QSystemTrayIcon(tray_icon, self)
        self.tray_icon.setToolTip('JusticeRPC')

        action_text = 'Disconnect' if self.is_connected else 'Connect'
        self.action_connect = self.tray_menu.addAction(action_text)
        font = self.action_connect.font()
        font.setBold(True)
        self.action_connect.setFont(font)
        self.action_connect.triggered.connect(self.toggle_connection)

        self.action_window = self.tray_menu.addAction('Toggle Window')
        self.action_window.triggered.connect(self.toggle_window)
        self.sync_tray_text()

        self.tray_menu.addSeparator()
        action_quit = self.tray_menu.addAction('Quit JusticeRPC')
        action_quit.triggered.connect(self.quit_window)

        if sys.platform != 'darwin':
            self.tray_icon.setContextMenu(self.tray_menu)

        self.tray_icon.activated.connect(self.activate_tray)
        self.tray_icon.show()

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

    def show_update_banner(self, version_tag: str) -> None:
        releases_url = 'https://github.com/mozak7726/JusticeRPC/releases'
        html_content = f'Update Available ({__version__} &rarr; {version_tag})'
        html_link = f'<a href="{releases_url}" style="color: #E8B04A; text-decoration: none;">{html_content}</a>'
        self.label_update.setText(html_link)
        self.label_update.show()

    def poll_log_queue(self) -> None:
        color_map = {
            'DEBUG': '#95A5A6',
            'VERBOSE': '#9B59B6',
            'INFO': '#E8B04A',
            'WARNING': '#F67400',
            'ERROR': '#DA4453',
            'CRITICAL': '#DA4453',
        }
        while not self.log_queue.empty():
            try:
                record = self.log_queue.get_nowait()
                message = html.escape(record.getMessage())
                message = re.sub(
                    r'(https?://\S+)',
                    r'<a href="\1" style="color:#F3C66A; text-decoration:none;">\1</a>',
                    message,
                )
                html_str = f'<font color="{color_map.get(record.levelname, "#ffffff")}">{record.levelname}</font>: {message}'

                self.text_log.moveCursor(QTextCursor.MoveOperation.End)
                self.text_log.insertHtml(html_str + '<br>')
                self.text_log.moveCursor(QTextCursor.MoveOperation.End)
            except (queue.Empty, RuntimeError):
                pass

    def poll_process_status(self) -> None:
        status_text = self.text_log.toPlainText()
        if (
            not self.entries['JELLYFIN_API_KEY'].widget.text()
            and 'via Quick Connect' in status_text
        ):
            config_parser = load_config(self.ini_path)
            jf_api = config_parser.get('JELLYFIN_API_KEY', '')
            jf_user = config_parser.get('JELLYFIN_USERNAME', '')
            if jf_api and jf_user:
                self.entries['JELLYFIN_API_KEY'].widget.setText(jf_api)
                self.entries['JELLYFIN_USERNAME'].widget.setText(jf_user)

        if self.rpc_worker.has_failed():
            self.toggle_connection()

    def poll_gui_queue(self) -> None:
        try:
            message = self.gui_queue.get_nowait()
            if message == 'CONNECT':
                self.toggle_connection()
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

    def showEvent(self, event: QShowEvent) -> None:
        self.sync_tray_text()
        super().showEvent(event)

    def hideEvent(self, event: QHideEvent) -> None:
        self.sync_tray_text()
        super().hideEvent(event)

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.WindowStateChange:
            self.sync_tray_text()
        super().changeEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        if (
            self.tray_icon is not None
            and self.checkboxes['MINIMIZE_ON_CLOSE'].isChecked()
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
        self.save_config()
        self.rpc_worker.stop()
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


def apply_theme(app: QApplication, bundle_dir: str) -> None:
    app.setStyle('Fusion')
    palette = QPalette()
    background_color = QColor(THEME['bg'])
    text_color = QColor(THEME['text'])

    palette.setColor(QPalette.ColorRole.Window, background_color)
    palette.setColor(QPalette.ColorRole.WindowText, text_color)
    palette.setColor(QPalette.ColorRole.Base, QColor(THEME['input']))
    palette.setColor(QPalette.ColorRole.AlternateBase, background_color)
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(THEME['card']))
    palette.setColor(QPalette.ColorRole.ToolTipText, text_color)
    palette.setColor(QPalette.ColorRole.Text, text_color)
    palette.setColor(QPalette.ColorRole.Button, QColor(THEME['input']))
    palette.setColor(QPalette.ColorRole.ButtonText, text_color)
    palette.setColor(QPalette.ColorRole.Link, QColor(THEME['gold']))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(THEME['gold']))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(THEME['on_gold']))
    app.setPalette(palette)

    assets_dir = os.path.join(bundle_dir, 'images', 'assets')
    checkmark = os.path.join(assets_dir, 'checkmark.svg').replace('\\', '/')
    checkmark_disabled = os.path.join(assets_dir, 'checkmark_disabled.svg').replace('\\', '/')
    chevron = os.path.join(assets_dir, 'chevron.svg').replace('\\', '/')
    chevron_disabled = os.path.join(assets_dir, 'chevron_disabled.svg').replace('\\', '/')

    css = """
        QWidget {
            font-size: 13px;
            color: @text;
        }
        QToolTip {
            background-color: @card;
            color: @text;
            border: 1px solid @border;
            padding: 6px;
        }
        QFrame#sidebar {
            background-color: @sidebar;
            border-right: 1px solid @line;
        }
        QLabel#app_title {
            color: @gold;
            font-family: 'Perpetua Titling MT', Georgia, serif;
            font-size: 25px;
            font-weight: bold;
        }
        QLabel#app_subtitle,
        QLabel#page_subtitle,
        QLabel#card_desc {
            color: @muted;
        }
        QLabel#update {
            font-weight: bold;
        }
        QLabel#status {
            font-weight: bold;
            padding-left: 6px;
        }
        QPushButton#nav {
            background-color: transparent;
            color: @nav;
            text-align: left;
            padding: 0px 14px;
            border-radius: 8px;
            font-size: 14px;
            font-weight: 600;
        }
        QPushButton#nav:hover {
            background-color: @hover;
            color: @text;
        }
        QPushButton#nav:checked {
            background-color: @selected;
            color: @gold;
        }
        QWidget#page,
        QScrollArea#page_scroll {
            background-color: @bg;
            border: none;
        }
        QLabel#page_title {
            font-size: 24px;
            font-weight: bold;
        }
        QFrame#card {
            background-color: @card;
            border: 1px solid @line;
            border-radius: 12px;
        }
        QLabel#card_title {
            font-size: 15px;
            font-weight: bold;
        }
        QLabel#field_label {
            color: @muted;
            font-weight: 600;
        }
        QFrame#setting_row {
            background-color: transparent;
            border-radius: 8px;
        }
        QFrame#setting_row:hover {
            background-color: @hover;
        }
        QLabel#row_title {
            font-weight: 600;
        }
        QLabel#row_desc {
            color: @muted;
            font-size: 12px;
        }
        QLabel#badge {
            background-color: @gold;
            color: @on_gold;
            border-radius: 6px;
            padding: 1px 6px;
            font-size: 10px;
            font-weight: bold;
        }
        QLineEdit,
        QComboBox {
            background-color: @input;
            border: 1px solid @border;
            border-radius: 8px;
            padding: 4px 10px;
            color: @text;
            selection-background-color: @gold;
            selection-color: @on_gold;
        }
        QLineEdit:focus,
        QComboBox:hover {
            border-color: @gold;
        }
        QLineEdit:disabled,
        QComboBox:disabled {
            background-color: @disabled;
            color: @dim;
            border-color: @line;
        }
        QComboBox {
            padding-right: 24px;
        }
        QComboBox::drop-down {
            subcontrol-origin: padding;
            subcontrol-position: top right;
            width: 20px;
            border-left: none;
            background: transparent;
        }
        QComboBoxPrivateContainer {
            background-color: @input;
            border: 1px solid @border;
        }
        QComboBox QAbstractItemView {
            background-color: transparent;
            border: none;
            color: @text;
            outline: 0px;
        }
        QComboBox QAbstractItemView::item {
            min-height: 26px;
            padding-left: 8px;
            padding-right: 8px;
        }
        QComboBox QAbstractItemView::item:hover,
        QComboBox QAbstractItemView::item:selected {
            background-color: @gold;
            color: @on_gold;
        }
        QPushButton {
            background-color: @gold;
            color: @on_gold;
            border: none;
            border-radius: 8px;
            padding: 6px 14px;
            font-weight: bold;
        }
        QPushButton:hover {
            background-color: @gold_light;
        }
        QPushButton:pressed {
            background-color: @gold_dark;
        }
        QPushButton:disabled {
            background-color: @disabled;
            color: @dim;
        }
        QPushButton#connect {
            font-size: 14px;
        }
        QPushButton#secondary,
        QPushButton#spin_button {
            background-color: @input;
            color: @text;
            border: 1px solid @border;
        }
        QPushButton#secondary:hover,
        QPushButton#spin_button:hover {
            background-color: @hover;
            border-color: @gold;
        }
        QPushButton#spin_button {
            padding: 0px;
            font-size: 15px;
        }
        SegmentedButton QPushButton {
            background-color: @input;
            border: 1px solid @border;
            color: @muted;
            font-weight: normal;
            padding: 4px 0px;
        }
        SegmentedButton QPushButton:hover:!checked {
            background-color: @hover;
            color: @text;
        }
        SegmentedButton QPushButton:checked {
            background-color: @gold;
            border: 1px solid @gold;
            color: @on_gold;
            font-weight: bold;
        }
        QCheckBox {
            spacing: 8px;
        }
        QCheckBox::indicator {
            width: 18px;
            height: 18px;
            border-radius: 5px;
            border: 2px solid @border;
            background-color: @input;
        }
        QCheckBox::indicator:hover {
            border-color: @gold;
        }
        QTextBrowser {
            background-color: @console;
            border: 1px solid @line;
            border-radius: 8px;
            padding: 8px;
            font-family: Consolas, 'Cascadia Mono', monospace;
            font-size: 12px;
        }
        QScrollArea {
            border: none;
        }
        QScrollBar:vertical {
            background: transparent;
            width: 10px;
            margin: 0px;
        }
        QScrollBar::handle:vertical {
            background: @border;
            min-height: 24px;
            border-radius: 5px;
            margin: 2px;
        }
        QScrollBar::handle:vertical:hover {
            background: @gold_dark;
        }
        QScrollBar::add-line:vertical,
        QScrollBar::sub-line:vertical,
        QScrollBar::add-page:vertical,
        QScrollBar::sub-page:vertical {
            height: 0px;
            background: transparent;
        }
    """
    for name in sorted(THEME, key=len, reverse=True):
        css = css.replace(f'@{name}', THEME[name])

    dynamic_css = f"""
        QCheckBox::indicator:checked {{
            background-color: {THEME['gold']};
            border-color: {THEME['gold']};
            image: url("{checkmark}");
        }}
        QCheckBox::indicator:checked:disabled {{
            background-color: {THEME['disabled']};
            border-color: {THEME['disabled']};
            image: url("{checkmark_disabled}");
        }}
        QComboBox::down-arrow {{
            image: url("{chevron}");
            width: 12px;
            height: 12px;
            margin-right: 8px;
        }}
        QComboBox::down-arrow:disabled {{
            image: url("{chevron_disabled}");
            width: 12px;
            height: 12px;
            margin-right: 8px;
        }}
    """

    app.setStyleSheet(css + dynamic_css)


def main() -> None:
    gui_queue: Queue[str] = Queue()

    app = RPCApplication(sys.argv, gui_queue)
    app.setQuitOnLastWindowClosed(False)
    script_dir = os.path.abspath(os.path.dirname(__file__))
    if getattr(sys, 'frozen', False):
        bundle_dir = getattr(sys, '_MEIPASS', script_dir)
    else:
        bundle_dir = os.path.abspath(os.path.join(script_dir, '..', '..'))
    apply_theme(app, bundle_dir)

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

    data_dir = ''
    if sys.platform == 'win32':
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
        ini_path, log_path, config, gui_queue, log_queue, png_bundle_path, png_active_path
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
