# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

root = Path(SPECPATH)

a = Analysis(
    [str(root / "main.py")],
    pathex=[str(root)],
    binaries=collect_dynamic_libs("mediapipe") + collect_dynamic_libs("pygame"),
    datas=[(str(root / "assets"), "assets"), (str(root / "licenses"), "licenses")]
          + collect_data_files("_soundfile_data"),
    hiddenimports=["glcontext.wgl", "win32com.client.dynamic", "pythoncom"],
    excludes=["IPython", "jupyter", "pandas", "scipy", "pytest", "tensorflow"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="Noel-Atelier",
    icon=str(root / "assets" / "icon.ico"),
    version=str(root / "windows-version.txt"),
    console=False,
    upx=False,
)
