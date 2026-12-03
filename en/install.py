#!/usr/bin/env python3
# Installer for the cells CLI/GUI utility
# Licensed under the GNU General Public License v3.0 (GPL-3.0)

import argparse
import os
import platform
import shutil
import stat
import sys
from pathlib import Path

BASE_PATH = Path(__file__).parent.resolve()
SOURCE_FILE = BASE_PATH / "cells.py"


def get_install_dir() -> Path:
    system = platform.system()
    if system == "Windows":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return Path(local_app_data) / "Programs" / "cells"
        return Path.home() / "AppData" / "Local" / "Programs" / "cells"
    else:
        if os.geteuid() == 0:
            return Path("/usr/local/bin")
        return Path.home() / ".local" / "bin"


def ensure_windows_path(install_dir: Path):
    """Add the installation directory to the user's PATH on Windows."""
    import winreg

    dir_str = str(install_dir)
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment", 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
        try:
            current_path, reg_type = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            current_path, reg_type = "", winreg.REG_EXPAND_SZ

        paths = [p.strip() for p in current_path.split(";") if p.strip()]
        if any(p.lower() == dir_str.lower() for p in paths):
            return

        new_path = f"{current_path};{dir_str}" if current_path else dir_str
        winreg.SetValueEx(key, "Path", 0, reg_type, new_path)
        print(f"[+] Added to PATH: {dir_str}")
        print("[!] Please restart your terminal for the 'cells' command to take effect.")


def install():
    if sys.version_info < (3, 9):
        print("Error: Python 3.9 or newer is required.", file=sys.stderr)
        sys.exit(1)

    if not SOURCE_FILE.exists():
        print(f"Error: '{SOURCE_FILE.name}' not found next to {Path(__file__).name}.", file=sys.stderr)
        sys.exit(1)

    install_dir = get_install_dir()
    install_dir.mkdir(parents=True, exist_ok=True)
    system = platform.system()

    code = SOURCE_FILE.read_bytes().replace(b"\r\n", b"\n")

    if system == "Windows":
        target_py = install_dir / "cells.py"
        target_bat = install_dir / "cells.bat"

        target_py.write_bytes(code)
        bat_content = f'@echo off\r\n"{sys.executable}" "%~dp0cells.py" %*\r\n'
        target_bat.write_text(bat_content, encoding="utf-8")

        ensure_windows_path(install_dir)
        print(f"[✓] Successfully installed cells from '{SOURCE_FILE.name}' to: {install_dir}")
    else:
        target_bin = install_dir / "cells"
        target_bin.write_bytes(code)

        st = target_bin.stat()
        target_bin.chmod(st.st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        print(f"[✓] Successfully installed cells from '{SOURCE_FILE.name}' to: {target_bin}")

        path_dirs = [Path(p).resolve() for p in os.environ.get("PATH", "").split(":") if p]
        if install_dir.resolve() not in path_dirs:
            print(f"\n[!] Warning: {install_dir} is not in your PATH.")
            print("    Add the following line to your ~/.bashrc or ~/.zshrc:")
            print('    export PATH="$HOME/.local/bin:$PATH"')

    print("\nVerify installation by running: cells list")


def uninstall():
    install_dir = get_install_dir()
    system = platform.system()

    if system == "Windows":
        if install_dir.exists():
            shutil.rmtree(install_dir, ignore_errors=True)
            print(f"[✓] Removed cells from: {install_dir}")
        else:
            print("cells installation not found.")
    else:
        target_bin = install_dir / "cells"
        if target_bin.exists():
            target_bin.unlink()
            print(f"[✓] Removed {target_bin}.")
        else:
            print(f"{target_bin} not found.")


def main():
    parser = argparse.ArgumentParser(description="Installer for the cells CLI/GUI utility")
    parser.add_argument("--uninstall", action="store_true", help="Uninstall cells")
    args = parser.parse_args()

    if args.uninstall:
        uninstall()
    else:
        install()


if __name__ == "__main__":
    main()
