# -*- mode: python ; coding: utf-8 -*-
import os
import platform

from PyInstaller.utils.hooks import collect_data_files

match platform.system():
    case 'Windows':
        exe_name, coll_name = 'Justice RPC', 'Justice RPC'
    case 'Darwin':
        exe_name, coll_name = 'jellyfin-rpc', 'jellyfin-rpc'
    case _:
        exe_name, coll_name = 'jellyfin-rpc', 'Jellyfin RPC'

a = Analysis(
    ['src/jellyfin_rpc/__main__.py'],
    pathex=['src'],
    binaries=[],
    datas=[
        ('jellyfin_rpc.ini', '.'),
        ('images/assets', 'images/assets'),
        ('images/icons', 'images/icons'),
        ('images/clients', 'images/clients'),
        ('src/jellyfin_rpc/qml', 'jellyfin_rpc/qml'),
        *collect_data_files('certifi'),
        *collect_data_files('language_data'),
    ],
    hiddenimports=['PySide6.QtQuick', 'PySide6.QtQuickWidgets', 'PySide6.QtQuickControls2'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
# direct_url.json only records the local build folder: keep it out of the release
a.datas = [entry for entry in a.datas if not entry[0].endswith('direct_url.json')]

# The interface only uses Qt Quick (Basic style and effects): leave out the rest of Qt
UNUSED_QT = (
    'WebEngine', 'WebChannel', 'WebView', 'Quick3D', 'Qt3D', 'Qt63D', 'Pdf', 'Charts',
    'DataVisualization', 'Graphs', 'Multimedia', 'Location', 'Positioning', 'Sensors', 'Scxml',
    'StateMachine', 'RemoteObjects', 'TextToSpeech', 'VirtualKeyboard', 'SpatialAudio',
    'Bluetooth', 'Nfc', 'SerialPort', 'SerialBus', 'ShaderTools', 'Designer', 'Help', 'Test',
    'Sql', 'Qt5Compat', 'Lottie', 'Scene2D', 'Scene3D',
)
UNUSED_STYLES = ('Material', 'Universal', 'Fusion', 'Imagine', 'FluentWinUI3', 'Windows', 'macOS', 'iOS')


def is_needed(dest):
    parts = dest.replace(os.sep, '/').split('/')
    if parts[0] != 'PySide6':
        return True
    if parts[1] == 'qml':
        if len(parts) > 3 and parts[2] not in ('QtQuick', 'QtQml'):
            return False
        if len(parts) > 4 and parts[3] == 'Controls' and parts[4] in UNUSED_STYLES:
            return False
        return not any(name in part for part in parts[3:4] for name in UNUSED_QT)
    if parts[1] == 'translations':
        return 'webengine' not in parts[-1].lower()
    return parts[-1] != 'opengl32sw.dll' and not any(name in parts[-1] for name in UNUSED_QT)


a.binaries = [entry for entry in a.binaries if is_needed(entry[0])]
a.datas = [entry for entry in a.datas if is_needed(entry[0])]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=exe_name,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=os.getenv('MACOS_ARCH'),
    codesign_identity=None,
    entitlements_file=None,
    icon=['images/icons/icon.ico'],
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name=coll_name,
)

if platform.system() == 'Darwin':
    app = BUNDLE(
        coll,
        name='Jellyfin RPC.app',
        icon='images/icons/icon.icns',
        bundle_identifier='com.kennethsible.jellyfin-rpc',
        info_plist={
            'CFBundleName': 'Jellyfin RPC',
            'CFBundleDisplayName': 'Jellyfin RPC',
            'NSAppleEventsUsageDescription': 'Jellyfin RPC requires permission for "System Events" to run at startup.',
        },
    )
