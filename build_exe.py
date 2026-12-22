"""
Build script for Fluid Cursor Windows executable.
Produces a lean, RAM/CPU-efficient --onedir build in dist/FluidCursor-v<version>/
(and supports --onefile for a single portable executable).
"""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys

from fluid_cursor import __version__


def _generate_ico(out_ico: Path) -> None:
    """Renders a crisp multi-resolution .ico directly from the rounded dart vector."""
    from PyQt6.QtCore import QRectF, Qt
    from PyQt6.QtGui import QColor, QImage, QPainter, QPen
    from PyQt6.QtWidgets import QApplication

    from fluid_cursor.geometry import closed_catmull_rom_path
    from fluid_cursor.states import build_state_cache

    _app = QApplication.instance() or QApplication([])
    sizes = [16, 24, 32, 48, 64, 128, 256]
    images = []

    for sz in sizes:
        img = QImage(sz, sz, QImage.Format.Format_ARGB32)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Rounded dark squircle badge behind the dart
        pad = max(1.0, sz * 0.06)
        rad = sz * 0.24
        p.setPen(QPen(QColor(255, 255, 255, 45), max(1.0, sz * 0.03)))
        p.setBrush(QColor(16, 18, 24, 245))
        p.drawRoundedRect(QRectF(pad, pad, sz - pad * 2, sz - pad * 2), rad, rad)

        pts = build_state_cache(sz / 29.0)["arrow"]
        min_x = min(pt.x() for pt in pts)
        max_x = max(pt.x() for pt in pts)
        min_y = min(pt.y() for pt in pts)
        max_y = max(pt.y() for pt in pts)
        cx = (min_x + max_x) * 0.5
        cy = (min_y + max_y) * 0.5

        p.translate(sz * 0.5 - cx, sz * 0.5 - cy)
        path = closed_catmull_rom_path(pts)
        p.setPen(
            QPen(
                QColor(255, 255, 255, 255),
                max(1.2, sz * 0.075),
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        p.setBrush(QColor(10, 10, 12, 255))
        p.drawPath(path)
        p.end()
        images.append(img)

    out_ico.parent.mkdir(parents=True, exist_ok=True)
    try:
        from PIL import Image

        pil_imgs = []
        for qi in images:
            ptr = qi.bits()
            ptr.setsize(qi.sizeInBytes())
            pil_imgs.append(
                Image.frombuffer(
                    "RGBA", (qi.width(), qi.height()), bytes(ptr), "raw", "BGRA", 0, 1
                )
            )
        pil_imgs[-1].save(
            out_ico,
            format="ICO",
            sizes=[(im.width, im.height) for im in pil_imgs],
            append_images=pil_imgs[:-1],
        )
    except ImportError:
        images[-1].save(str(out_ico), "ICO")


def _write_version_info(out_path: Path) -> None:
    parts = [int(x) for x in __version__.split(".")[:3]]
    while len(parts) < 4:
        parts.append(0)
    ver_tuple = tuple(parts[:4])
    text = f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={ver_tuple},
    prodvers={ver_tuple},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo(
      [
      StringTable(
        '040904B0',
        [StringStruct('CompanyName', 'FluidCursor'),
        StringStruct('FileDescription', 'Fluid Cursor — Liquid Windows Cursor'),
        StringStruct('FileVersion', '{__version__}'),
        StringStruct('InternalName', 'FluidCursor'),
        StringStruct('OriginalFilename', 'FluidCursor.exe'),
        StringStruct('ProductName', 'Fluid Cursor'),
        StringStruct('ProductVersion', '{__version__}')])
      ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text, encoding="utf-8")


def _write_spec(
    root: Path, spec_path: Path, ico_path: Path, ver_path: Path, onefile: bool
) -> None:
    dist_name = f"FluidCursor-v{__version__}" if not onefile else f"FluidCursor-v{__version__}-portable"
    excludes = [
        "rich",
        "tkinter",
        "unittest",
        "pydoc",
        "doctest",
        "sqlite3",
        "xmlrpc",
        "pdb",
        "PIL",
        "numpy",
        "scipy",
        "pandas",
        "matplotlib",
        "torch",
        "torchvision",
        "torchaudio",
        "transformers",
        "cv2",
        "sklearn",
        "PyQt6.QtWebEngineCore",
        "PyQt6.QtWebEngineWidgets",
        "PyQt6.QtQuick",
        "PyQt6.QtQml",
        "PyQt6.QtMultimedia",
        "PyQt6.QtMultimediaWidgets",
        "PyQt6.QtCharts",
        "PyQt6.QtPdf",
        "PyQt6.QtSql",
        "PyQt6.QtNetwork",
        "PyQt6.QtSvg",
        "PyQt6.QtOpenGL",
        "PyQt6.QtOpenGLWidgets",
        "PyQt6.Qt3DCore",
        "PyQt6.QtTest",
        "PyQt6.QtXml",
        "PyQt6.QtBluetooth",
        "PyQt6.QtPositioning",
        "PyQt6.QtSensors",
        "PyQt6.QtSerialPort",
        "PyQt6.QtNfc",
        "PyQt6.QtRemoteObjects",
        "PyQt6.QtWebChannel",
        "PyQt6.QtWebSockets",
        "PyQt6.QtDBus",
        "PyQt6.QtDesigner",
        "PyQt6.QtHelp",
    ]

    drop_prefixes = (
        "PyQt6\\Qt6\\translations\\",
        "PyQt6/Qt6/translations/",
        "PyQt6\\Qt6\\qml\\",
        "PyQt6/Qt6/qml/",
    )
    drop_dlls = {
        "qt6qml.dll",
        "qt6quick.dll",
        "qt6network.dll",
        "qt6svg.dll",
        "qt6pdf.dll",
        "qt6charts.dll",
        "qt6opengl.dll",
        "qt6virtualkeyboard.dll",
        "opengl32sw.dll",
        "d3dcompiler_47.dll",
        "qwebp.dll",
        "qtiff.dll",
        "qsvg.dll",
        "qtga.dll",
        "qwbmp.dll",
        "qicns.dll",
        "qsvgicon.dll",
    }

    collect_block = (
        """
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=ICON_PATH,
    version=VERSION_PATH,
)
"""
        if onefile
        else """
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FluidCursor",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=ICON_PATH,
    version=VERSION_PATH,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name=APP_NAME,
)
"""
    )

    web_ui_dir = str(root / "fluid_cursor" / "web_ui")
    spec_text = f"""# -*- mode: python ; coding: utf-8 -*-
APP_NAME = {dist_name!r}
ROOT_DIR = {str(root)!r}
ENTRY_SCRIPT = {str(root / "run.py")!r}
ICON_PATH = {str(ico_path)!r}
VERSION_PATH = {str(ver_path)!r}
DROP_PREFIXES = {drop_prefixes!r}
DROP_DLLS = {sorted(drop_dlls)!r}
WEB_UI_DATAS = [({web_ui_dir!r}, "fluid_cursor/web_ui")]

a = Analysis(
    [ENTRY_SCRIPT],
    pathex=[ROOT_DIR],
    binaries=[],
    datas=WEB_UI_DATAS,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={{}},
    runtime_hooks=[],
    excludes={excludes!r},
    noarchive=False,
    optimize=2,
)

def _keep_entry(dest_name: str) -> bool:
    norm = dest_name.replace("/", "\\\\").lower()
    for pref in DROP_PREFIXES:
        if norm.startswith(pref.replace("/", "\\\\").lower()):
            return False
    base = norm.rsplit("\\\\", 1)[-1]
    return base not in DROP_DLLS

a.binaries = [b for b in a.binaries if _keep_entry(b[0])]
a.datas = [d for d in a.datas if _keep_entry(d[0])]

pyz = PYZ(a.pure)
{collect_block}
"""
    spec_path.write_text(spec_text, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build lean FluidCursor Windows executable")
    parser.add_argument("--onefile", action="store_true", help="Build single-file portable .exe")
    args = parser.parse_args()

    root = Path(__file__).resolve().parent
    build_dir = root / "build"
    ico_path = build_dir / "fluid_cursor.ico"
    ver_path = build_dir / "version_info.txt"
    spec_path = build_dir / "FluidCursor.spec"

    print(f"[1/3] Generating multi-res icon & version metadata for v{__version__}...")
    _generate_ico(ico_path)
    _write_version_info(ver_path)
    _write_spec(root, spec_path, ico_path, ver_path, onefile=args.onefile)

    print("[2/3] Running PyInstaller (optimize=2, unused Qt6 modules pruned)...")
    res = subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", str(spec_path)],
        cwd=str(root),
    )
    if res.returncode != 0:
        sys.exit(res.returncode)

    if not args.onefile:
        out_dir = root / "dist" / f"FluidCursor-v{__version__}"
        default_cfg = root / "config.json"
        if default_cfg.exists() and not (out_dir / "config.json").exists():
            shutil.copy2(default_cfg, out_dir / "config.json")
        restore_cmd = out_dir / "Restore-Cursor.cmd"
        restore_cmd.write_text(
            '@echo off\r\n"%~dp0FluidCursor.exe" --restore\r\necho Windows cursor restored.\r\npause\r\n',
            encoding="utf-8",
        )
        print(f"[3/3] Built lean executable: {out_dir / 'FluidCursor.exe'}")
    else:
        print(f"[3/3] Built portable executable: {root / 'dist' / f'FluidCursor-v{__version__}-portable.exe'}")


if __name__ == "__main__":
    main()
