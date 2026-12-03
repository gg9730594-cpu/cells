#!/usr/bin/env python3
# cells — Временные именованные ячейки для файлов и папок в терминале
# Copyright (C) 2026
# Распространяется под лицензией GNU General Public License v3.0 (GPL-3.0)

import argparse
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
import zlib
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(tempfile.gettempdir()) / "cells_storage"
STORAGE_DIR = BASE_DIR / "cells"
CONFIG_FILE = BASE_DIR / "config.json"

DEFAULT_CONFIG = {
    "timer": False,
    "ttl": 3600  # Время жизни клетки в секундах (по умолчанию 1 час)
}

CELL_MAGIC = b"CELLv1\x00\x00"        # Одиночный файл (.cell)
CELLFOLDER_MAGIC = b"CELLF1\x00\x00"  # Целая папка (.cf / .cellfolder)
TISSUE_MAGIC = b"CELLT1\x00\x00"      # Скопление клеток (.ct / .celltissue / .cg / .cellgrid)
LEGACY_BUNDLE_MAGIC = b"CELLB1\x00\x00"

FOLDER_FORMATS = ("cf", "cellfolder")
TISSUE_FORMATS = ("ct", "celltissue", "cg", "cellgrid")
SUPPORTED_FORMATS = ("zip", "cell") + FOLDER_FORMATS + TISSUE_FORMATS


def load_config() -> dict:
    if not CONFIG_FILE.exists():
        return DEFAULT_CONFIG.copy()
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return {**DEFAULT_CONFIG, **data}
    except (json.JSONDecodeError, OSError):
        return DEFAULT_CONFIG.copy()


def save_config(config: dict):
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)


def cleanup_expired_cells():
    config = load_config()
    if not config.get("timer", False) or not STORAGE_DIR.exists():
        return

    now = time.time()
    ttl = config.get("ttl", 3600)

    for cell in STORAGE_DIR.iterdir():
        if cell.is_dir():
            age = now - cell.stat().st_mtime
            if age > ttl:
                shutil.rmtree(cell, ignore_errors=True)


def get_cell_path(cell_name: str, exit_on_error: bool = True) -> Path:
    safe_name = Path(cell_name).name
    if not safe_name or safe_name != cell_name:
        if exit_on_error:
            print(f"Ошибка: недопустимое имя клетки '{cell_name}'.", file=sys.stderr)
            sys.exit(1)
        raise ValueError(f"Недопустимое имя клетки '{cell_name}'.")
    if safe_name.lower() == "all":
        if exit_on_error:
            print("Ошибка: имя 'all' зарезервировано для команды clear.", file=sys.stderr)
            sys.exit(1)
        raise ValueError("Имя 'all' зарезервировано для команды clear.")
    return STORAGE_DIR / safe_name


def format_size(size_bytes: int) -> str:
    for unit in ("Б", "КБ", "МБ", "ГБ"):
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}" if unit != "Б" else f"{size_bytes} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} ТБ"


def safe_extract_zip(zip_bytes: bytes, target_dir: Path):
    target_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        for member in zf.namelist():
            member_path = (target_dir / member).resolve()
            if not str(member_path).startswith(str(target_dir.resolve())):
                raise ValueError(f"Небезопасный путь в архиве: {member}")
        zf.extractall(target_dir)


def pack_single_binary(cell_name: str, item_name: str, is_dir: bool, zip_bytes: bytes) -> bytes:
    magic = CELLFOLDER_MAGIC if is_dir else CELL_MAGIC
    meta = json.dumps({
        "cell_name": cell_name,
        "item_name": item_name,
        "is_dir": is_dir,
        "exported_at": time.time()
    }).encode("utf-8")
    compressed_payload = zlib.compress(zip_bytes, level=6)
    return magic + struct.pack(">I", len(meta)) + meta + compressed_payload


def pack_tissue_binary(cell_names: list[str], zip_bytes: bytes) -> bytes:
    meta = json.dumps({
        "tissue": True,
        "cells": cell_names,
        "exported_at": time.time()
    }).encode("utf-8")
    compressed_payload = zlib.compress(zip_bytes, level=6)
    return TISSUE_MAGIC + struct.pack(">I", len(meta)) + meta + compressed_payload


def put_into_cell(cell_name: str, source_path: Path):
    cell_dir = get_cell_path(cell_name, exit_on_error=False)
    if cell_dir.exists():
        shutil.rmtree(cell_dir)
    cell_dir.mkdir(parents=True, exist_ok=True)

    dest = cell_dir / source_path.name
    if source_path.is_dir():
        shutil.copytree(source_path, dest)
    else:
        shutil.copy2(source_path, dest)


def return_from_cell(cell_name: str, destination: Path, keep: bool = False) -> Path:
    cell_dir = get_cell_path(cell_name, exit_on_error=False)
    if not cell_dir.exists():
        raise FileNotFoundError(f"Клетка '{cell_name}' не существует.")

    items = list(cell_dir.iterdir())
    if not items:
        raise FileNotFoundError(f"Клетка '{cell_name}' пуста.")

    stored_item = items[0]
    target = destination.resolve()

    if target.exists() and target.is_dir():
        final_dest = target / stored_item.name
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        final_dest = target

    if final_dest.exists():
        if final_dest.is_dir():
            shutil.rmtree(final_dest)
        else:
            final_dest.unlink()

    if stored_item.is_dir():
        shutil.copytree(stored_item, final_dest)
    else:
        shutil.copy2(stored_item, final_dest)

    if not keep:
        shutil.rmtree(cell_dir)

    return final_dest


def cmd_put(args):
    source = Path(args.source).resolve()
    if not source.exists():
        print(f"Ошибка: файл или папка '{source}' не найдены.", file=sys.stderr)
        sys.exit(1)

    get_cell_path(args.cell_name)
    put_into_cell(args.cell_name, source)
    print(f"Сохранено в клетку '{args.cell_name}': {source.name}")


def cmd_create(args):
    safe_filename = Path(args.filename).name
    if not safe_filename or safe_filename != args.filename:
        print(f"Ошибка: недопустимое имя файла '{args.filename}'.", file=sys.stderr)
        sys.exit(1)

    cell_dir = get_cell_path(args.cell_name)
    if cell_dir.exists():
        shutil.rmtree(cell_dir)
    cell_dir.mkdir(parents=True, exist_ok=True)

    target_file = cell_dir / safe_filename
    target_file.write_text(args.content, encoding="utf-8")

    print(f"Создан файл '{safe_filename}' в клетке '{args.cell_name}'")

    if args.edit:
        editor = os.environ.get("EDITOR") or ("notepad" if os.name == "nt" else "nano")
        subprocess.run([editor, str(target_file)])


def cmd_return(args):
    get_cell_path(args.cell_name)
    try:
        final_dest = return_from_cell(args.cell_name, Path(args.destination), keep=args.keep)
        print(f"Возвращено из клетки '{args.cell_name}' в: {final_dest}")
    except FileNotFoundError as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_peek(args):
    cell_dir = get_cell_path(args.cell_name)
    if not cell_dir.exists():
        print(f"Ошибка: клетка '{args.cell_name}' не существует или пуста.", file=sys.stderr)
        sys.exit(1)

    items = list(cell_dir.iterdir())
    if not items:
        print(f"Клетка '{args.cell_name}' пуста.")
        return

    stored_item = items[0]
    config = load_config()
    mtime = cell_dir.stat().st_mtime
    created_str = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M:%S")

    print(f"Клетка: {args.cell_name}")
    print(f"Объект: {stored_item.name} ({'Папка' if stored_item.is_dir() else 'Файл'})")
    print(f"Создана: {created_str}")

    if config["timer"]:
        left = max(0, int(config["ttl"] - (time.time() - mtime)))
        print(f"Осталось жить: {left} сек.")

    if stored_item.is_dir():
        all_files = [p for p in stored_item.rglob("*") if p.is_file()]
        total_size = sum(p.stat().st_size for p in all_files)
        print(f"Размер: {format_size(total_size)} (файлов: {len(all_files)})")
        print("\nСодержимое папки:")
        for p in sorted(stored_item.rglob("*"))[:30]:
            rel = p.relative_to(stored_item)
            prefix = "📁" if p.is_dir() else "📄"
            print(f"  {prefix} {rel}")
        if len(list(stored_item.rglob("*"))) > 30:
            print("  ... (показаны первые 30 элементов)")
    else:
        size = stored_item.stat().st_size
        print(f"Размер: {format_size(size)}")
        print("-" * 40)
        try:
            with open(stored_item, "r", encoding="utf-8") as f:
                lines = [f.readline() for _ in range(args.lines)]
                content = "".join(lines)
                if content:
                    print(content.rstrip())
                    if f.readline():
                        print(f"\n... (показаны первые {args.lines} строк)")
                else:
                    print("[Пустой файл]")
        except UnicodeDecodeError:
            print("[Бинарный файл — предпросмотр текста недоступен]")


def cmd_export(args):
    raw_items = list(args.items)
    fmt = "zip"

    if len(raw_items) > 1 and raw_items[-1].lower() in SUPPORTED_FORMATS:
        fmt = raw_items.pop().lower()

    if not args.multi and len(raw_items) > 1:
        print("Ошибка: для экспорта нескольких клеток укажите флаг -m (например: cells export -m slot1 slot2 ct).", file=sys.stderr)
        sys.exit(1)

    cell_dirs = []
    for name in raw_items:
        cdir = get_cell_path(name)
        if not cdir.exists() or not any(cdir.iterdir()):
            print(f"Ошибка: клетка '{name}' не существует или пуста.", file=sys.stderr)
            sys.exit(1)
        cell_dirs.append((name, cdir))

    if not args.multi:
        cell_name, cell_dir = cell_dirs[0]
        stored_item = next(cell_dir.iterdir())
        is_dir = stored_item.is_dir()

        if fmt == "zip":
            ext = "zip"
        elif fmt in FOLDER_FORMATS:
            if not is_dir:
                print(f"Ошибка: клетка '{cell_name}' содержит файл, а не папку. Используйте формат 'cell' или 'zip'.", file=sys.stderr)
                sys.exit(1)
            ext = fmt
        elif fmt in TISSUE_FORMATS:
            ext = fmt
        else:
            ext = "cf" if is_dir else "cell"

        if args.output:
            out_path = Path(args.output).resolve()
            if out_path.exists() and out_path.is_dir():
                out_path = out_path / f"{cell_name}.{ext}"
        else:
            out_path = Path.cwd() / f"{cell_name}.{ext}"

        out_path.parent.mkdir(parents=True, exist_ok=True)

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            if fmt in TISSUE_FORMATS:
                for p in cell_dir.rglob("*"):
                    zf.write(p, arcname=Path(cell_name) / p.relative_to(cell_dir))
            elif is_dir:
                for p in stored_item.rglob("*"):
                    zf.write(p, arcname=p.relative_to(cell_dir))
            else:
                zf.write(stored_item, arcname=stored_item.name)

        raw_archive = buf.getvalue()

        if ext == "zip":
            out_path.write_bytes(raw_archive)
        elif fmt in TISSUE_FORMATS:
            out_path.write_bytes(pack_tissue_binary([cell_name], raw_archive))
        else:
            out_path.write_bytes(pack_single_binary(cell_name, stored_item.name, is_dir, raw_archive))

        kind_label = "ПАПКА" if is_dir and ext not in ("zip",) + TISSUE_FORMATS else ext.upper()
        print(f"Клетка '{cell_name}' экспортирована ({kind_label} -> .{ext}) в: {out_path} ({format_size(out_path.stat().st_size)})")
        return

    if fmt == "zip":
        ext = "zip"
    elif fmt in TISSUE_FORMATS:
        ext = fmt
    else:
        ext = "ct"

    if args.output:
        out_path = Path(args.output).resolve()
        if out_path.exists() and out_path.is_dir():
            out_path = out_path / f"cells_tissue.{ext}"
    else:
        out_path = Path.cwd() / f"cells_tissue.{ext}"

    out_path.parent.mkdir(parents=True, exist_ok=True)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for cell_name, cell_dir in cell_dirs:
            for p in cell_dir.rglob("*"):
                zf.write(p, arcname=Path(cell_name) / p.relative_to(cell_dir))

    raw_archive = buf.getvalue()

    if ext == "zip":
        out_path.write_bytes(raw_archive)
    else:
        out_path.write_bytes(pack_tissue_binary([name for name, _ in cell_dirs], raw_archive))

    names_str = ", ".join(name for name, _ in cell_dirs)
    print(f"Скопление клеток [{names_str}] экспортировано ({ext.upper()}) в: {out_path} ({format_size(out_path.stat().st_size)})")


def import_single_file(src_path: Path, override_name: str = None) -> list[str]:
    if not src_path.exists() or not src_path.is_file():
        raise FileNotFoundError(f"Файл '{src_path}' не найден.")

    raw_data = src_path.read_bytes()

    if raw_data.startswith((TISSUE_MAGIC, LEGACY_BUNDLE_MAGIC)):
        meta_len = struct.unpack(">I", raw_data[8:12])[0]
        compressed_payload = raw_data[12 + meta_len:]
        zip_bytes = zlib.decompress(compressed_payload)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            safe_extract_zip(zip_bytes, tmp_path)
            imported = []
            for sub in sorted(tmp_path.iterdir()):
                if sub.is_dir():
                    cdir = get_cell_path(sub.name, exit_on_error=False)
                    if cdir.exists():
                        shutil.rmtree(cdir)
                    shutil.copytree(sub, cdir)
                    imported.append(sub.name)
            return imported

    if raw_data.startswith((CELL_MAGIC, CELLFOLDER_MAGIC)):
        meta_len = struct.unpack(">I", raw_data[8:12])[0]
        meta = json.loads(raw_data[12:12 + meta_len].decode("utf-8"))
        compressed_payload = raw_data[12 + meta_len:]
        zip_bytes = zlib.decompress(compressed_payload)
        cell_name = override_name or meta.get("cell_name") or src_path.stem

        cdir = get_cell_path(cell_name, exit_on_error=False)
        if cdir.exists():
            shutil.rmtree(cdir)
        safe_extract_zip(zip_bytes, cdir)
        return [cell_name]

    if zipfile.is_zipfile(io.BytesIO(raw_data)):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            safe_extract_zip(raw_data, tmp_path)
            entries = list(tmp_path.iterdir())

            if override_name is None and len(entries) > 1 and all(e.is_dir() for e in entries):
                imported = []
                for sub in sorted(entries):
                    cdir = get_cell_path(sub.name, exit_on_error=False)
                    if cdir.exists():
                        shutil.rmtree(cdir)
                    shutil.copytree(sub, cdir)
                    imported.append(sub.name)
                return imported

            cell_name = override_name or src_path.stem
            cdir = get_cell_path(cell_name, exit_on_error=False)
            if cdir.exists():
                shutil.rmtree(cdir)
            shutil.copytree(tmp_path, cdir)
            return [cell_name]

    raise ValueError(f"Неподдерживаемый формат файла '{src_path.name}' (ожидается .cell, .cf, .cellfolder, .ct, .celltissue, .cg, .cellgrid или .zip).")


def cmd_import(args):
    items = list(args.items)

    try:
        if not args.multi:
            if len(items) > 2:
                print("Ошибка: для импорта нескольких файлов используйте флаг -m.", file=sys.stderr)
                sys.exit(1)
            src_path = Path(items[0]).resolve()
            override_name = items[1] if len(items) == 2 else None
            imported = import_single_file(src_path, override_name=override_name)
            print(f"Импортированы клетки: {', '.join(imported)}")
            return

        all_imported = []
        for item in items:
            src_path = Path(item).resolve()
            all_imported.extend(import_single_file(src_path, override_name=None))

        print(f"Импортированы клетки ({len(all_imported)}): {', '.join(all_imported)}")
    except Exception as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_convert(args):
    src_path = Path(args.source).resolve()
    if not src_path.exists() or not src_path.is_file():
        print(f"Ошибка: файл '{src_path}' не найден.", file=sys.stderr)
        sys.exit(1)

    target_arg = args.target
    target_lower = target_arg.lower()

    if target_lower in SUPPORTED_FORMATS:
        target_fmt = target_lower
        out_path = src_path.with_suffix(f".{target_fmt}")
    else:
        out_path = Path(target_arg).resolve()
        ext = out_path.suffix.lstrip(".").lower()
        if ext not in SUPPORTED_FORMATS:
            print(f"Ошибка: целевой формат должен быть одним из: {', '.join(SUPPORTED_FORMATS)}.", file=sys.stderr)
            sys.exit(1)
        target_fmt = ext

    if out_path == src_path:
        print("Ошибка: исходный и целевой пути совпадают.", file=sys.stderr)
        sys.exit(1)

    raw_data = src_path.read_bytes()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if raw_data.startswith((TISSUE_MAGIC, LEGACY_BUNDLE_MAGIC)):
        meta_len = struct.unpack(">I", raw_data[8:12])[0]
        meta = json.loads(raw_data[12:12 + meta_len].decode("utf-8"))
        zip_bytes = zlib.decompress(raw_data[12 + meta_len:])
        is_tissue = True
        cell_names = meta.get("cells", [])
    elif raw_data.startswith((CELL_MAGIC, CELLFOLDER_MAGIC)):
        meta_len = struct.unpack(">I", raw_data[8:12])[0]
        meta = json.loads(raw_data[12:12 + meta_len].decode("utf-8"))
        zip_bytes = zlib.decompress(raw_data[12 + meta_len:])
        is_tissue = False
        cell_name = meta.get("cell_name") or src_path.stem
        item_name = meta.get("item_name") or cell_name
        is_dir = raw_data.startswith(CELLFOLDER_MAGIC) or meta.get("is_dir", False)
    elif zipfile.is_zipfile(io.BytesIO(raw_data)):
        zip_bytes = raw_data
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            top_levels = {name.split("/")[0] for name in zf.namelist() if name}
            is_dir = any("/" in name for name in zf.namelist()) or (target_fmt in FOLDER_FORMATS)
        is_tissue = (target_fmt in TISSUE_FORMATS) or (len(top_levels) > 1)
        cell_names = sorted(top_levels)
        cell_name = src_path.stem
        item_name = next(iter(top_levels), cell_name)
    else:
        print("Ошибка: неподдерживаемый исходный формат.", file=sys.stderr)
        sys.exit(1)

    if target_fmt == "zip":
        out_path.write_bytes(zip_bytes)
    elif target_fmt in TISSUE_FORMATS or is_tissue:
        if target_lower in ("cell",) + FOLDER_FORMATS and is_tissue:
            out_path = src_path.with_suffix(".ct")
        out_path.write_bytes(pack_tissue_binary(cell_names, zip_bytes))
    else:
        if target_lower == "cell" and is_dir:
            out_path = src_path.with_suffix(".cf")
        elif target_lower in FOLDER_FORMATS and not is_dir:
            print("Ошибка: исходный файл содержит одиночный файл, а не папку (используйте формат 'cell').", file=sys.stderr)
            sys.exit(1)
        out_path.write_bytes(pack_single_binary(cell_name, item_name, is_dir, zip_bytes))

    print(f"Сконвертировано: {src_path.name} -> {out_path} ({format_size(out_path.stat().st_size)})")


def cmd_clear(args):
    target = args.target

    if target.lower() == "all":
        if not STORAGE_DIR.exists():
            print("Активных клеток нет, очищать нечего.")
            return

        cells = [d for d in STORAGE_DIR.iterdir() if d.is_dir()]
        if not cells:
            print("Активных клеток нет, очищать нечего.")
            return

        for cell in cells:
            shutil.rmtree(cell, ignore_errors=True)
        print(f"Все клетки очищены (удалено: {len(cells)}).")
        return

    cell_dir = get_cell_path(target)
    if not cell_dir.exists():
        print(f"Ошибка: клетка '{target}' не найдена.", file=sys.stderr)
        sys.exit(1)

    shutil.rmtree(cell_dir)
    print(f"Клетка '{target}' очищена.")


def cmd_list(_args):
    config = load_config()
    timer_status = "ВКЛ" if config["timer"] else "ВЫКЛ"
    print(f"Таймер автоудаления: {timer_status} (TTL: {config['ttl']} сек.)\n")

    if not STORAGE_DIR.exists():
        print("Активных клеток нет.")
        return

    cells = [d for d in STORAGE_DIR.iterdir() if d.is_dir()]
    if not cells:
        print("Активных клеток нет.")
        return

    now = time.time()
    print("Активные клетки:")
    for cell in sorted(cells):
        contents = [item.name for item in cell.iterdir()]
        content_str = ", ".join(contents) if contents else "пусто"
        if config["timer"]:
            left = max(0, int(config["ttl"] - (now - cell.stat().st_mtime)))
            print(f"  • {cell.name} -> [{content_str}] (осталось {left} сек.)")
        else:
            print(f"  • {cell.name} -> [{content_str}]")


def cmd_config(args):
    config = load_config()
    key = args.key.lower()
    val = args.value

    if key == "timer":
        if val.lower() in ("true", "1", "yes", "on"):
            config["timer"] = True
        elif val.lower() in ("false", "0", "no", "off"):
            config["timer"] = False
        else:
            print("Ошибка: для timer укажите True или False.", file=sys.stderr)
            sys.exit(1)
        save_config(config)
        print(f"Настройка 'timer' установлена в: {config['timer']}")

    elif key == "ttl":
        if not val.isdigit() or int(val) <= 0:
            print("Ошибка: ttl должен быть положительным числом (в секундах).", file=sys.stderr)
            sys.exit(1)
        config["ttl"] = int(val)
        save_config(config)
        print(f"Время жизни клетки ('ttl') установлено в: {config['ttl']} сек.")

    else:
        print(f"Ошибка: неизвестный параметр '{args.key}'. Доступны: timer, ttl.", file=sys.stderr)
        sys.exit(1)


def cmd_gui(_args):
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, simpledialog, ttk
    except ImportError:
        print("Ошибка: модуль tkinter не установлен (на Linux установите пакет python3-tk).", file=sys.stderr)
        sys.exit(1)

    class CellsApp:
        def __init__(self, root: tk.Tk):
            self.root = root
            self.root.title("cells — Временные ячейки для файлов")
            self.root.geometry("760x500")
            self.root.minsize(660, 420)

            style = ttk.Style()
            if "clam" in style.theme_names():
                style.theme_use("clam")

            self._build_ui()
            self.refresh_list()
            self._schedule_tick()

        def _build_ui(self):
            cfg_frame = ttk.LabelFrame(self.root, text="Настройки хранилища", padding=10)
            cfg_frame.pack(fill="x", padx=12, pady=(10, 6))

            cfg = load_config()
            self.timer_var = tk.BooleanVar(value=cfg.get("timer", False))
            self.ttl_var = tk.StringVar(value=str(cfg.get("ttl", 3600)))
            self.keep_var = tk.BooleanVar(value=False)

            ttk.Checkbutton(
                cfg_frame,
                text="Автоудаление по таймеру",
                variable=self.timer_var,
                command=self.save_settings
            ).pack(side="left", padx=(0, 14))

            ttk.Label(cfg_frame, text="Время жизни (сек):").pack(side="left")
            ttl_entry = ttk.Entry(cfg_frame, textvariable=self.ttl_var, width=8)
            ttl_entry.pack(side="left", padx=6)
            ttk.Button(cfg_frame, text="Применить TTL", command=self.save_settings).pack(side="left", padx=(0, 14))

            ttk.Checkbutton(
                cfg_frame,
                text="Сохранять копию при возврате (--keep)",
                variable=self.keep_var
            ).pack(side="right")

            list_frame = ttk.Frame(self.root, padding=(12, 4))
            list_frame.pack(fill="both", expand=True)

            cols = ("cell", "item", "type", "size", "ttl")
            self.tree = ttk.Treeview(list_frame, columns=cols, show="headings", selectmode="browse")
            self.tree.heading("cell", text="Клетка")
            self.tree.heading("item", text="Объект внутри")
            self.tree.heading("type", text="Тип")
            self.tree.heading("size", text="Размер")
            self.tree.heading("ttl", text="Осталось")

            self.tree.column("cell", width=130)
            self.tree.column("item", width=260)
            self.tree.column("type", width=80, anchor="center")
            self.tree.column("size", width=95, anchor="e")
            self.tree.column("ttl", width=110, anchor="center")

            scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.tree.yview)
            self.tree.configure(yscrollcommand=scrollbar.set)

            self.tree.pack(side="left", fill="both", expand=True)
            scrollbar.pack(side="right", fill="y")
            self.tree.bind("<Double-1>", lambda _e: self.on_peek())

            btn_frame1 = ttk.Frame(self.root, padding=(12, 6, 12, 2))
            btn_frame1.pack(fill="x")

            ttk.Button(btn_frame1, text="+ Файл", command=self.on_put_file).pack(side="left", padx=(0, 6))
            ttk.Button(btn_frame1, text="+ Папка", command=self.on_put_dir).pack(side="left", padx=(0, 6))
            ttk.Button(btn_frame1, text="Создать файл", command=self.on_create).pack(side="left", padx=(0, 6))
            ttk.Button(btn_frame1, text="Вернуть на диск", command=self.on_return).pack(side="left", padx=(0, 6))
            ttk.Button(btn_frame1, text="Просмотр", command=self.on_peek).pack(side="left", padx=(0, 6))

            btn_frame2 = ttk.Frame(self.root, padding=(12, 2, 12, 10))
            btn_frame2.pack(fill="x")

            ttk.Button(btn_frame2, text="Экспорт (.cell / .cf / .zip)", command=self.on_export).pack(side="left", padx=(0, 6))
            ttk.Button(btn_frame2, text="Экспорт всех (.ct / .cg)", command=self.on_export_all).pack(side="left", padx=(0, 6))
            ttk.Button(btn_frame2, text="Импорт", command=self.on_import).pack(side="left", padx=(0, 6))

            ttk.Button(btn_frame2, text="Очистить всё", command=self.on_clear_all).pack(side="right")
            ttk.Button(btn_frame2, text="Удалить клетку", command=self.on_clear_one).pack(side="right", padx=(0, 6))

            self.status_var = tk.StringVar(value=f"Хранилище: {STORAGE_DIR}")
            status_bar = ttk.Label(self.root, textvariable=self.status_var, relief="sunken", anchor="w", padding=(8, 3))
            status_bar.pack(fill="x", side="bottom")

        def _get_selected_cell(self) -> tuple[str, str] | None:
            sel = self.tree.selection()
            if not sel:
                messagebox.showinfo("Выбор клетки", "Сначала выберите клетку в списке.")
                return None
            vals = self.tree.item(sel[0], "values")
            return vals[0], vals[2]

        def save_settings(self):
            val = self.ttl_var.get().strip()
            if not val.isdigit() or int(val) <= 0:
                messagebox.showerror("Ошибка", "TTL должен быть положительным целым числом (в секундах).")
                return
            cfg = load_config()
            cfg["timer"] = bool(self.timer_var.get())
            cfg["ttl"] = int(val)
            save_config(cfg)
            self.refresh_list()
            self.status_var.set(f"Настройки сохранены: таймер={'ВКЛ' if cfg['timer'] else 'ВЫКЛ'}, TTL={cfg['ttl']} сек.")

        def refresh_list(self):
            cleanup_expired_cells()
            selected = self.tree.selection()
            selected_name = self.tree.item(selected[0], "values")[0] if selected else None

            for row in self.tree.get_children():
                self.tree.delete(row)

            if not STORAGE_DIR.exists():
                return

            cfg = load_config()
            now = time.time()

            for cell in sorted(STORAGE_DIR.iterdir()):
                if not cell.is_dir():
                    continue
                items = list(cell.iterdir())
                if not items:
                    continue
                obj = items[0]
                if obj.is_dir():
                    files = [p for p in obj.rglob("*") if p.is_file()]
                    size_str = format_size(sum(p.stat().st_size for p in files))
                    type_str = "Папка"
                else:
                    size_str = format_size(obj.stat().st_size)
                    type_str = "Файл"

                if cfg.get("timer"):
                    left = max(0, int(cfg.get("ttl", 3600) - (now - cell.stat().st_mtime)))
                    ttl_str = f"{left} сек."
                else:
                    ttl_str = "∞"

                iid = self.tree.insert("", "end", values=(cell.name, obj.name, type_str, size_str, ttl_str))
                if cell.name == selected_name:
                    self.tree.selection_set(iid)

        def _schedule_tick(self):
            self.refresh_list()
            self.root.after(1000, self._schedule_tick)

        def on_put_file(self):
            path_str = filedialog.askopenfilename(title="Выберите файл для помещения в клетку")
            if not path_str:
                return
            src = Path(path_str)
            cell_name = simpledialog.askstring("Имя клетки", "Введите название клетки:", initialvalue=src.stem)
            if not cell_name:
                return
            try:
                put_into_cell(cell_name.strip(), src)
                self.refresh_list()
                self.status_var.set(f"Сохранено в '{cell_name}': {src.name}")
            except Exception as e:
                messagebox.showerror("Ошибка", str(e))

        def on_put_dir(self):
            path_str = filedialog.askdirectory(title="Выберите папку для помещения в клетку")
            if not path_str:
                return
            src = Path(path_str)
            cell_name = simpledialog.askstring("Имя клетки", "Введите название клетки:", initialvalue=src.name)
            if not cell_name:
                return
            try:
                put_into_cell(cell_name.strip(), src)
                self.refresh_list()
                self.status_var.set(f"Папка сохранена в '{cell_name}': {src.name}")
            except Exception as e:
                messagebox.showerror("Ошибка", str(e))

        def on_create(self):
            win = tk.Toplevel(self.root)
            win.title("Создать файл в клетке")
            win.geometry("420x320")
            win.transient(self.root)
            win.grab_set()

            frm = ttk.Frame(win, padding=12)
            frm.pack(fill="both", expand=True)

            ttk.Label(frm, text="Название клетки:").pack(anchor="w")
            cell_entry = ttk.Entry(frm)
            cell_entry.insert(0, "slot1")
            cell_entry.pack(fill="x", pady=(2, 8))

            ttk.Label(frm, text="Имя файла:").pack(anchor="w")
            file_entry = ttk.Entry(frm)
            file_entry.insert(0, "notes.txt")
            file_entry.pack(fill="x", pady=(2, 8))

            ttk.Label(frm, text="Содержимое:").pack(anchor="w")
            text_box = tk.Text(frm, height=8)
            text_box.pack(fill="both", expand=True, pady=(2, 10))

            def submit():
                cname = cell_entry.get().strip()
                fname = Path(file_entry.get().strip()).name
                if not cname or not fname:
                    messagebox.showerror("Ошибка", "Укажите имя клетки и имя файла.", parent=win)
                    return
                try:
                    cdir = get_cell_path(cname, exit_on_error=False)
                    if cdir.exists():
                        shutil.rmtree(cdir)
                    cdir.mkdir(parents=True, exist_ok=True)
                    (cdir / fname).write_text(text_box.get("1.0", "end-1c"), encoding="utf-8")
                    self.refresh_list()
                    self.status_var.set(f"Создан файл '{fname}' в клетке '{cname}'")
                    win.destroy()
                except Exception as e:
                    messagebox.showerror("Ошибка", str(e), parent=win)

            ttk.Button(frm, text="Создать", command=submit).pack(side="right")

        def on_return(self):
            sel = self._get_selected_cell()
            if not sel:
                return
            cell_name, _ = sel
            dest_dir = filedialog.askdirectory(title=f"Куда сохранить содержимое клетки '{cell_name}'?")
            if not dest_dir:
                return
            try:
                final_path = return_from_cell(cell_name, Path(dest_dir), keep=self.keep_var.get())
                self.refresh_list()
                self.status_var.set(f"Возвращено в: {final_path}")
            except Exception as e:
                messagebox.showerror("Ошибка", str(e))

        def on_peek(self):
            sel = self._get_selected_cell()
            if not sel:
                return
            cell_name, _ = sel
            cell_dir = get_cell_path(cell_name, exit_on_error=False)
            items = list(cell_dir.iterdir()) if cell_dir.exists() else []
            if not items:
                return
            obj = items[0]

            win = tk.Toplevel(self.root)
            win.title(f"Клетка: {cell_name} — {obj.name}")
            win.geometry("540x400")

            txt = tk.Text(win, wrap="word", padx=10, pady=10)
            txt.pack(fill="both", expand=True)

            if obj.is_dir():
                lines = [f"Папка: {obj.name}\nСодержимое:\n"]
                for p in sorted(obj.rglob("*"))[:200]:
                    rel = p.relative_to(obj)
                    lines.append(f"  {'[DIR] ' if p.is_dir() else '      '}{rel}")
                txt.insert("1.0", "\n".join(lines))
            else:
                try:
                    txt.insert("1.0", obj.read_text(encoding="utf-8"))
                except UnicodeDecodeError:
                    txt.insert("1.0", "[Бинарный файл — текстовый предпросмотр недоступен]")

            txt.configure(state="disabled")

        def on_export(self):
            sel = self._get_selected_cell()
            if not sel:
                return
            cell_name, item_type = sel
            is_folder = (item_type == "Папка")

            if is_folder:
                default_ext = ".cf"
                ftypes = [
                    ("Папочная клетка (.cf)", "*.cf"),
                    ("Папочная клетка (.cellfolder)", "*.cellfolder"),
                    ("ZIP-архив (.zip)", "*.zip")
                ]
            else:
                default_ext = ".cell"
                ftypes = [
                    ("Файловая клетка (.cell)", "*.cell"),
                    ("ZIP-архив (.zip)", "*.zip")
                ]

            save_path = filedialog.asksaveasfilename(
                title="Экспортировать клетку",
                initialfile=f"{cell_name}{default_ext}",
                defaultextension=default_ext,
                filetypes=ftypes
            )
            if not save_path:
                return
            out = Path(save_path)
            ext = out.suffix.lstrip(".").lower()
            fmt = ext if ext in SUPPORTED_FORMATS else ("cf" if is_folder else "cell")
            ns = argparse.Namespace(multi=False, items=[cell_name, fmt], output=str(out))
            cmd_export(ns)
            self.status_var.set(f"Экспортировано в: {out}")

        def on_export_all(self):
            if not STORAGE_DIR.exists():
                messagebox.showinfo("Экспорт", "Нет активных клеток для экспорта.")
                return
            names = sorted(d.name for d in STORAGE_DIR.iterdir() if d.is_dir() and any(d.iterdir()))
            if not names:
                messagebox.showinfo("Экспорт", "Нет активных клеток для экспорта.")
                return

            save_path = filedialog.asksaveasfilename(
                title="Экспортировать скопление клеток",
                initialfile="cells_tissue.ct",
                defaultextension=".ct",
                filetypes=[
                    ("Ткань клеток (.ct)", "*.ct"),
                    ("Ткань клеток (.celltissue)", "*.celltissue"),
                    ("Сетка клеток (.cg)", "*.cg"),
                    ("Сетка клеток (.cellgrid)", "*.cellgrid"),
                    ("ZIP-архив (.zip)", "*.zip")
                ]
            )
            if not save_path:
                return
            out = Path(save_path)
            ext = out.suffix.lstrip(".").lower()
            fmt = ext if ext in SUPPORTED_FORMATS else "ct"
            ns = argparse.Namespace(multi=True, items=names + [fmt], output=str(out))
            cmd_export(ns)
            self.status_var.set(f"Все клетки экспортированы в: {out}")

        def on_import(self):
            src = filedialog.askopenfilename(
                title="Выберите файл клетки, ткани или архив",
                filetypes=[
                    ("Все форматы клеток", "*.cell *.cf *.cellfolder *.ct *.celltissue *.cg *.cellgrid *.zip"),
                    ("Ткань / сетка клеток (.ct, .cg)", "*.ct *.celltissue *.cg *.cellgrid"),
                    ("Файловая клетка (.cell)", "*.cell"),
                    ("Папочная клетка (.cf, .cellfolder)", "*.cf *.cellfolder"),
                    ("ZIP-архив", "*.zip")
                ]
            )
            if not src:
                return
            try:
                imported = import_single_file(Path(src))
                self.refresh_list()
                self.status_var.set(f"Импортированы клетки: {', '.join(imported)}")
            except Exception as e:
                messagebox.showerror("Ошибка импорта", str(e))

        def on_clear_one(self):
            sel = self._get_selected_cell()
            if not sel:
                return
            cell_name, _ = sel
            if messagebox.askyesno("Подтверждение", f"Удалить клетку '{cell_name}'?"):
                shutil.rmtree(get_cell_path(cell_name, exit_on_error=False), ignore_errors=True)
                self.refresh_list()
                self.status_var.set(f"Клетка '{cell_name}' удалена.")

        def on_clear_all(self):
            if messagebox.askyesno("Очистить всё", "Удалить ВСЕ активные клетки?"):
                if STORAGE_DIR.exists():
                    for c in STORAGE_DIR.iterdir():
                        if c.is_dir():
                            shutil.rmtree(c, ignore_errors=True)
                self.refresh_list()
                self.status_var.set("Все клетки очищены.")

    root = tk.Tk()
    CellsApp(root)
    root.mainloop()


def main():
    parser = argparse.ArgumentParser(
        prog="cells",
        description="Временное хранилище файлов в именованных папках-клетках."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # put
    put_parser = subparsers.add_parser("put", help="Поместить файл или папку в клетку")
    put_parser.add_argument("cell_name", help="Название клетки")
    put_parser.add_argument("source", help="Путь к файлу или папке")
    put_parser.set_defaults(func=cmd_put)

    # create
    crt_parser = subparsers.add_parser("create", help="Создать новый файл сразу внутри клетки")
    crt_parser.add_argument("cell_name", help="Название клетки")
    crt_parser.add_argument("filename", help="Имя создаваемого файла")
    crt_parser.add_argument("content", nargs="?", default="", help="Необязательное содержимое файла")
    crt_parser.add_argument("-e", "--edit", action="store_true", help="Открыть созданный файл в редакторе")
    crt_parser.set_defaults(func=cmd_create)

    # return
    ret_parser = subparsers.add_parser("return", help="Вернуть содержимое клетки на диск")
    ret_parser.add_argument("cell_name", help="Название клетки")
    ret_parser.add_argument("destination", help="Путь, куда сохранить файл или папку")
    ret_parser.add_argument("-k", "--keep", action="store_true", help="Не удалять клетку после возврата")
    ret_parser.set_defaults(func=cmd_return)

    # peek
    peek_parser = subparsers.add_parser("peek", help="Посмотреть информацию и содержимое клетки")
    peek_parser.add_argument("cell_name", help="Название клетки")
    peek_parser.add_argument("-n", "--lines", type=int, default=20, help="Сколько строк показать для текстового файла")
    peek_parser.set_defaults(func=cmd_peek)

    # export
    exp_parser = subparsers.add_parser("export", help="Экспортировать клетку в .zip, .cell, .cf/.cellfolder или скопление в .ct/.celltissue/.cg/.cellgrid (-m)")
    exp_parser.add_argument("-m", "--multi", action="store_true", help="Экспортировать сразу несколько клеток в одно скопление (ткань/сетку)")
    exp_parser.add_argument("items", nargs="+", help="Название клетки (или клеток с -m) и опционально формат: zip | cell | cf | cellfolder | ct | celltissue | cg | cellgrid")
    exp_parser.add_argument("-o", "--output", help="Путь или имя выходного файла")
    exp_parser.set_defaults(func=cmd_export)

    # import
    imp_parser = subparsers.add_parser("import", help="Импортировать .cell/.cf/.ct/.cg/.zip обратно в клетки")
    imp_parser.add_argument("-m", "--multi", action="store_true", help="Импортировать скопление клеток или сразу несколько файлов")
    imp_parser.add_argument("items", nargs="+", help="Путь к файлу (и опционально новое имя клетки) или список файлов при -m")
    imp_parser.set_defaults(func=cmd_import)

    # convert
    conv_parser = subparsers.add_parser("convert", help="Конвертировать файл между форматами .zip, .cell, .cf/.cellfolder и .ct/.celltissue/.cg/.cellgrid")
    conv_parser.add_argument("source", help="Исходный файл")
    conv_parser.add_argument("target", help="Целевой формат (zip, cell, cf, cellfolder, ct, celltissue, cg, cellgrid) или путь к файлу")
    conv_parser.set_defaults(func=cmd_convert)

    # clear
    clr_parser = subparsers.add_parser("clear", help="Очистить конкретную клетку или все клетки (all)")
    clr_parser.add_argument("target", help="Название клетки или 'all'")
    clr_parser.set_defaults(func=cmd_clear)

    # list
    list_parser = subparsers.add_parser("list", help="Показать список всех клеток и статус таймера")
    list_parser.set_defaults(func=cmd_list)

    # config
    cfg_parser = subparsers.add_parser("config", help="Изменить настройки (timer, ttl)")
    cfg_parser.add_argument("key", help="Параметр конфигурации (timer или ttl)")
    cfg_parser.add_argument("value", help="Значение (например: True, False или секунды для ttl)")
    cfg_parser.set_defaults(func=cmd_config)

    # gui
    gui_parser = subparsers.add_parser("gui", help="Открыть графический интерфейс (GUI)")
    gui_parser.set_defaults(func=cmd_gui)

    args = parser.parse_args()

    if args.command != "config":
        cleanup_expired_cells()

    args.func(args)


if __name__ == "__main__":
    main()
