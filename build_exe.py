#!/usr/bin/env python3
"""Build the EntryNav1 SSH Unlock GUI as a one-file windowed PyInstaller EXE.

Run:
    python -m pip install -r requirements-build.txt
    python build_exe.py

Output:
    dist/EntryNav1_SSH_Unlock.exe
    dist/entrynav1.example.ini

The real entrynav1.ini and the stock SWFL are NOT bundled: place your real
entrynav1.ini next to the EXE (or use the GUI's Choose INI... button).
"""
from __future__ import annotations

import argparse
import importlib.util
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--name", default="EntryNav1_SSH_Unlock",
                    help="EXE base name (default EntryNav1_SSH_Unlock)")
    ap.add_argument("--console", action="store_true",
                    help="build with a console window (for debugging; default is windowed)")
    args = ap.parse_args(argv)

    if importlib.util.find_spec("PyInstaller") is None:
        print("PyInstaller is not installed. Run:", file=sys.stderr)
        print("  python -m pip install -r requirements-build.txt", file=sys.stderr)
        return 2

    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile",
           "--name", args.name]
    if not args.console:
        cmd.append("--windowed")
    cmd += ["--hidden-import", "lzo", str(HERE / "entrynav1_ssh_unlock_gui.py")]
    print("Running:", " ".join(cmd))
    rc = subprocess.call(cmd, cwd=str(HERE))
    if rc != 0:
        print("PyInstaller failed with exit code %d" % rc, file=sys.stderr)
        return rc

    exe = HERE / "dist" / (args.name + (".exe" if sys.platform == "win32" else ""))
    example = HERE / "dist" / "entrynav1.example.ini"
    try:
        shutil.copy2(HERE / "entrynav1.example.ini", example)
    except OSError:
        pass
    launcher = HERE / "dist" / ("Run_" + args.name + ".cmd")
    launcher.write_text(
        "\r\n".join([
            "@echo off",
            "setlocal",
            "set \"APP=%~dp0\"",
            "if not exist \"%APP%_temp\" mkdir \"%APP%_temp\"",
            "set \"TEMP=%APP%_temp\"",
            "set \"TMP=%APP%_temp\"",
            "start \"\" \"%APP%" + args.name + (".exe" if sys.platform == "win32" else "") + "\" %*",
            "endlocal",
            "",
        ]),
        encoding="ascii",
    )
    print("Built:", exe)
    print("Template INI copied next to the EXE:", example)
    print("Launcher (sets a local TEMP for PyInstaller one-file):", launcher)
    print("Copy your real entrynav1.ini next to the EXE (it is not bundled).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
