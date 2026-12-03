#!/usr/bin/env python3
# Установщик CLI/GUI-утилиты cells
# Распространяется под лицензией GNU General Public License v3.0 (GPL-3.0)

import argparse
import os
import platform
import shutil
import stat
import sys
from pathlib import Path

SOURCE_FILE = Path(__file__).parent.resolve() / "cells.py"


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
    """Добавляет папку установки в пользовательский PATH на Windows."""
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
        print(f"[+] Папка добавлена в PATH: {dir_str}")
        print("[!] Перезапустите терминал, чтобы команда 'cells' стала доступна.")


def install():
    if sys.version_info < (3, 9):
        print("Ошибка: требуется Python 3.9 или новее.", file=sys.stderr)
        sys.exit(1)

    if not SOURCE_FILE.exists():
        print(f"Ошибка: рядом с install.py не найден файл '{SOURCE_FILE.name}'.", file=sys.stderr)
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
        print(f"[✓] Утилита cells успешно установлена в: {install_dir}")
    else:
        target_bin = install_dir / "cells"
        target_bin.write_bytes(code)

        st = target_bin.stat()
        target_bin.chmod(st.st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        print(f"[✓] Утилита cells успешно установлена в: {target_bin}")

        path_dirs = [Path(p).resolve() for p in os.environ.get("PATH", "").split(":") if p]
        if install_dir.resolve() not in path_dirs:
            print(f"\n[!] Внимание: директория {install_dir} отсутствует в вашем PATH.")
            print("    Добавьте в ~/.bashrc или ~/.zshrc строку:")
            print('    export PATH="$HOME/.local/bin:$PATH"')

    print("\nПроверка установки: выполните 'cells list'")


def uninstall():
    install_dir = get_install_dir()
    system = platform.system()

    if system == "Windows":
        if install_dir.exists():
            shutil.rmtree(install_dir, ignore_errors=True)
            print(f"[✓] Утилита cells удалена из: {install_dir}")
        else:
            print("Утилита cells не найдена.")
    else:
        target_bin = install_dir / "cells"
        if target_bin.exists():
            target_bin.unlink()
            print(f"[✓] Файл {target_bin} удалён.")
        else:
            print(f"Файл {target_bin} не найден.")


def main():
    parser = argparse.ArgumentParser(description="Установщик CLI/GUI-утилиты cells")
    parser.add_argument("--uninstall", action="store_true", help="Удалить установленную утилиту cells")
    args = parser.parse_args()

    if args.uninstall:
        uninstall()
    else:
        install()


if __name__ == "__main__":
    main()
