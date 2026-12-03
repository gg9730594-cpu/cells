#!/usr/bin/env python3
import re
from pathlib import Path

BASE = Path(__file__).parent.resolve()
ASSETS = BASE / "assets"
ASSETS.mkdir(exist_ok=True)


def make_badge_svg(label: str, value: str, color: str) -> str:
    lw = len(label) * 7 + 14
    vw = len(value) * 7 + 14
    total_w = lw + vw
    return f'''<svg xmlns="http://w3.org" width="{total_w}" height="20" role="img" aria-label="{label}: {value}">
  <clipPath id="r"><rect width="{total_w}" height="20" rx="3" fill="#fff"/></clipPath>
  <g clip-path="url(#r)">
    <rect width="{lw}" height="20" fill="#555"/>
    <rect x="{lw}" width="{vw}" height="20" fill="{color}"/>
  </g>
  <g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" font-size="11">
    <text x="{lw / 2}" y="14">{label}</text>
    <text x="{lw + vw / 2}" y="14">{value}</text>
  </g>
</svg>'''


(ASSETS / "badge-python.svg").write_text(make_badge_svg("Python", "3.9+", "#0969da"), encoding="utf-8")
(ASSETS / "badge-license.svg").write_text(make_badge_svg("License", "GPLv3", "#2da44e"), encoding="utf-8")
(ASSETS / "badge-deps.svg").write_text(make_badge_svg("Dependencies", "None", "#2da44e"), encoding="utf-8")

configs = {
    "README.md": "assets/",
    "en/README.md": "../assets/",
    "ru/README.md": "../assets/",
}

for rel_path, prefix in configs.items():
    md_file = BASE / rel_path
    if not md_file.exists():
        continue

    text = md_file.read_text(encoding="utf-8")

    # Удаляем старый блок бейджей (если был с shields.io или локальный)
    text = re.sub(r'<p align="center">\s*<img[^>]*(shields\.io|badge-)[\s\S]*?</p>\s*', "", text)

    badges_block = (
        f'<p align="center">\n'
        f'  <img src="{prefix}badge-python.svg" alt="Python 3.9+" />\n'
        f'  <img src="{prefix}badge-license.svg" alt="License: GPL v3" />\n'
        f'  <img src="{prefix}badge-deps.svg" alt="Zero Dependencies" />\n'
        f'</p>\n\n'
    )

    # Вставляем бейджи сразу перед первым разделителем ---
    if "---" in text:
        text = text.replace("---", badges_block + "---", 1)
    else:
        text = badges_block + text

    md_file.write_text(text, encoding="utf-8")
    print(f"[✓] Бейджи добавлены в {rel_path}")
