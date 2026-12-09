# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_all

datas = [('ui', 'ui')]
binaries = []

xray_dir = Path('vendor/xray')
if (xray_dir / 'xray').exists():
    binaries.append(('vendor/xray/xray', 'vendor/xray'))
for dat_name in ('geoip.dat', 'geosite.dat'):
    if (xray_dir / dat_name).exists():
        datas.append((f'vendor/xray/{dat_name}', 'vendor/xray'))

hiddenimports = [
    'AppKit',
    'Foundation',
    'WebKit',
    'PyObjCTools',
    'PyObjCTools.AppHelper',
]

tmp_ret = collect_all('webview')
datas += tmp_ret[0]
binaries += tmp_ret[1]
hiddenimports += tmp_ret[2]

a = Analysis(
    ['main.py'],
    pathex=['src'],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='ClaudeCompanion',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='ClaudeCompanion',
)

app = BUNDLE(
    coll,
    name='ClaudeCompanion.app',
    icon='assets/icon.icns',
    bundle_identifier='com.claudecompanion.mac',
    info_plist={
        'CFBundleName': 'Claude Companion',
        'CFBundleDisplayName': 'Claude Companion',
        'CFBundleShortVersionString': '2.0.0',
        'CFBundleVersion': '2.0.0',
        'NSHighResolutionCapable': True,
        'LSMinimumSystemVersion': '12.0',
    },
)
