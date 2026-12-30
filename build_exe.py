#!/usr/bin/env python3
"""Build SSH Exploiter as a one-file windowed PyInstaller EXE.

Run:
    python -m pip install -r requirements-build.txt
    python build_exe.py

Output:
    dist/SSH_Exploiter.exe
    dist/Run_SSH_Exploiter.cmd
    dist/entrynav1.example.ini

The example INI is a template only. A real entrynav1.ini, L3/L4 keys and stock
SWFL files remain external and are never bundled.
"""
from __future__ import annotations

import argparse
import importlib.util
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
NAME = "SSH_Exploiter"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--name", default=None, help="override EXE base name")
    ap.add_argument("--console", action="store_true",
                    help="build with a console window (for debugging; default is windowed)")
    args = ap.parse_args(argv)

    if importlib.util.find_spec("PyInstaller") is None:
        print("PyInstaller is not installed. Run:", file=sys.stderr)
        print("  python -m pip install -r requirements-build.txt", file=sys.stderr)
        return 2

    name = args.name or NAME
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile",
           "--name", name]
    if not args.console:
        cmd.append("--windowed")
    cmd += ["--hidden-import", "lzo", "--collect-submodules", "passlib",
            str(HERE / "ssh_exploiter.py")]
    print("Running:", " ".join(cmd))
    rc = subprocess.call(cmd, cwd=str(HERE))
    if rc != 0:
        print("PyInstaller failed with exit code %d" % rc, file=sys.stderr)
        return rc

    exe = HERE / "dist" / (name + (".exe" if sys.platform == "win32" else ""))
    example = HERE / "dist" / "entrynav1.example.ini"
    try:
        shutil.copy2(HERE / "entrynav1.example.ini", example)
    except OSError:
        pass
    launcher = HERE / "dist" / ("Run_" + name + ".cmd")
    launcher.write_text(
        "\r\n".join([
            "@echo off",
            "setlocal",
            "set \"APP=%~dp0\"",
            "if not exist \"%APP%_temp\" mkdir \"%APP%_temp\"",
            "set \"TEMP=%APP%_temp\"",
            "set \"TMP=%APP%_temp\"",
            "start \"\" \"%APP%" + name + (".exe" if sys.platform == "win32" else "") + "\" %*",
            "endlocal",
            "",
        ]),
        encoding="ascii",
    )
    print("Built:", exe)
    print("Launcher (sets a local TEMP for PyInstaller one-file):", launcher)
    print("Example INI copied next to the EXE:", example)
    print("An INI is optional: choose it in SSH Exploiter to override L3/L4 keys and SSH password.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
