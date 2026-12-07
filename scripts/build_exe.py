import hashlib
import os
import shutil
import sys
import time
from pathlib import Path

import PyInstaller.__main__

APP_NAME = 'RoadCraft PakEditor'
ROOT = Path(__file__).resolve().parent.parent
MAIN_SCRIPT = ROOT / 'main.py'
ICON_PATH = ROOT / 'assets' / 'app.ico'
DIST_DIR = ROOT / 'dist'
BUILD_DIR = ROOT / 'build'
STAGING_DIST_DIR = DIST_DIR / '_build_staging'
STAGING_WORK_DIR = BUILD_DIR / '_pyinstaller_staging'
FINAL_EXE = DIST_DIR / f'{APP_NAME}.exe'
STAGED_EXE = STAGING_DIST_DIR / f'{APP_NAME}.exe'

REQUIRED_PATHS = [
    ROOT / 'main.py',
    ROOT / 'assets' / 'app.ico',
    ROOT / 'assets' / 'logo.png',
    ROOT / 'data' / 'trucks.json',
]

HIDDEN_IMPORTS = [
    'PIL',
    'PIL.Image',
    'PIL.ImageOps',
    'PIL.PngImagePlugin',
    'PIL.JpegImagePlugin',
    'PyQt6.QtSvg',
    'PyQt6.QtMultimedia',
    'numpy',
    'texture2ddecoder',
    'ispc_texcomp',
    'svg.path',
]

EXCLUDED_MODULES = [
    'tkinter',
    '_tkinter',
    'unittest',
    'pytest',
    'PyQt6.QtWebEngine',
    'PyQt6.QtWebEngineCore',
    'PyQt6.QtWebEngineWidgets',
    'PyQt6.QtQml',
    'PyQt6.QtQuick',
]


def _preflight_check():
    missing = [p for p in REQUIRED_PATHS if not p.exists()]
    if missing:
        lines = '\n'.join(f'  - {p.relative_to(ROOT)}' for p in missing)
        raise FileNotFoundError(f'Missing required files before build:\n{lines}')


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    t0 = time.perf_counter()
    _preflight_check()

    DIST_DIR.mkdir(parents=True, exist_ok=True)
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    for d in (STAGING_DIST_DIR, STAGING_WORK_DIR):
        if d.exists():
            shutil.rmtree(d)

    args = [
        str(MAIN_SCRIPT),
        f'--name={APP_NAME}',
        '--onefile',
        '--windowed',
        '--noupx',
        '--clean',
        '--noconfirm',
        f'--add-data={ROOT / "assets"}{os.pathsep}assets',
        f'--add-data={ROOT / "data"}{os.pathsep}data',
        f'--distpath={STAGING_DIST_DIR}',
        f'--workpath={STAGING_WORK_DIR}',
        f'--specpath={BUILD_DIR}',
        f'--icon={ICON_PATH}',
    ]
    for mod in HIDDEN_IMPORTS:
        args.append(f'--hidden-import={mod}')
    for mod in EXCLUDED_MODULES:
        args.append(f'--exclude-module={mod}')

    print(f'Building {APP_NAME}.exe ...')
    os.chdir(ROOT)
    PyInstaller.__main__.run(args)

    if not STAGED_EXE.exists():
        raise FileNotFoundError(f'Expected executable was not produced: {STAGED_EXE}')

    out_exe = FINAL_EXE
    try:
        os.replace(STAGED_EXE, FINAL_EXE)
        shutil.rmtree(STAGING_DIST_DIR, ignore_errors=True)
    except PermissionError:
        out_exe = STAGED_EXE
        print(f'WARNING: Existing EXE is locked: {FINAL_EXE}')

    size_mb = out_exe.stat().st_size / (1024 * 1024)
    elapsed = time.perf_counter() - t0
    print(f'\nBuild complete in {elapsed:.1f}s')
    print(f'  Output : {out_exe}')
    print(f'  Size   : {size_mb:.2f} MB')
    print(f'  SHA256 : {_sha256(out_exe)}')


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(f'BUILD FAILED: {exc}', file=sys.stderr)
        sys.exit(1)
