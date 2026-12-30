#!/usr/bin/env python3
"""Build an EntryNav1 GUI (unlock or exploiter) as a one-file windowed PyInstaller EXE.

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
APPS = {
    "unlock": ("entrynav1_ssh_unlock_gui.py", "EntryNav1_SSH_Unlock"),
    "exploiter": ("ssh_exploiter.py", "SSH_Exploiter"),
}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--app", choices=sorted(APPS), default="unlock",
                    help="which GUI to build (default unlock = EntryNav1_SSH_Unlock GUI)")
    ap.add_argument("--name", default=None,
                    help="override EXE base name")
    ap.add_argument("--console", action="store_true",
                    help="build with a console window (for debugging; default is windowed)")
    args = ap.parse_args(argv)

    if importlib.util.find_spec("PyInstaller") is None:
        print("PyInstaller is not installed. Run:", file=sys.stderr)
        print("  python -m pip install -r requirements-build.txt", file=sys.stderr)
        return 2

    script, default_name = APPS[args.app]
    name = args.name or default_name
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile",
           "--name", name]
    if not args.console:
        cmd.append("--windowed")
    cmd += ["--hidden-import", "lzo"]
    if args.app == "exploiter":
        cmd += ["--collect-submodules", "passlib"]
    cmd.append(str(HERE / script))
    print("Running:", " ".join(cmd))
    rc = subprocess.call(cmd, cwd=str(HERE))
    if rc != 0:
        print("PyInstaller failed with exit code %d" % rc, file=sys.stderr)
        return rc

    exe = HERE / "dist" / (name + (".exe" if sys.platform == "win32" else ""))
    example = HERE / "dist" / "entrynav1.example.ini"
    if args.app == "unlock":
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
    if args.app == "unlock":
        print("Template INI copied next to the EXE:", example)
        print("Copy your real entrynav1.ini next to the EXE (it is not bundled).")
    else:
        print("SSH Exploiter needs no entrynav1.ini; only the PSdZData folder and root password.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
