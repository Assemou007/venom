# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec : bundle autonome de l'app desktop Venom."""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).resolve().parent
SRC = ROOT / "src"

datas = [
    (str(SRC / "venom" / "prompts"), "venom/prompts"),
    (str(SRC / "venom" / "server" / "static"), "venom/server/static"),
]
binaries = []
hiddenimports = []

for package in (
    "vosk",
    "faster_whisper",
    "ctranslate2",
    "piper_tts",
    "onnxruntime",
    "sounddevice",
    "keyring",
    "secretstorage",
    "jeepney",
    "fastapi",
    "uvicorn",
    "starlette",
):
    try:
        package_datas, package_binaries, package_hidden = collect_all(package)
    except Exception:
        continue
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hidden

hiddenimports += [
    "keyring.backends.SecretService",
    "keyring.backends.libsecret",
    "keyring.backends.chainer",
    "venom.voice.features",
    "venom.voice.intents",
    "venom.desktop.app",
    "venom.desktop.window",
    "venom.desktop.settings",
]
try:
    hiddenimports += collect_submodules("uvicorn")
except Exception:
    pass

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(SRC)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "matplotlib",
        "IPython",
        "pytest",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.Qt3DCore",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="venom-app",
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
    name="venom",
)
