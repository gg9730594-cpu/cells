<!--
  cells — Temporary named slots for files and folders
  Copyright (C) 2026
  Licensed under the GNU General Public License v3.0 (GPL-3.0)
-->

<p align="center">
  <img src="assets/logo.png" alt="cells logo" width="120" />
</p>

<h1 align="center">cells</h1>

<p align="center">
  A zero-dependency Python CLI and GUI utility for temporarily storing files and directories in named "cells".
</p>

<p align="center">
  <strong>English</strong> | <a href="ru/README.md">Русский</a>
</p>

<p align="center">
  <img src="assets/badge-python.svg" alt="Python 3.9+" />
  <img src="assets/badge-python.svg" alt="License: GPL v3" />
  <img src="assets/badge-python.svg" alt="Zero Dependencies" />
</p>

---

## Project Structure

* [`en/`](en/) — English version ([`cells.py`](en/cells.py), [`install.py`](en/install.py), [`index.html`](en/index.html))
* [`ru/`](ru/) — Russian version ([`cells.py`](ru/cells.py), [`install.py`](ru/install.py), [`index.html`](ru/index.html))
* [`assets/`](assets/) — Logo and visual assets

---

## Features

* **Named Temporary Cells:** Stash files and entire directories into named slots without cluttering your working directory.
* **Create on the Fly:** Create new text files directly inside a cell (`cells create`).
* **Inspect Without Extracting (`peek`):** View metadata, text file previews, directory trees, and remaining TTL.
* **Dedicated Binary Containers:**
  * `.cell` — single cell containing a file
  * `.cf` / `.cellfolder` — folder cell containing an entire directory
  * `.ct` / `.celltissue` / `.cg` / `.cellgrid` — multi-cell cluster (tissue / grid)
  * `.zip` — standard universal archive
* **Format Converter (`convert`):** Convert seamlessly between `.zip`, `.cell`, `.cf`, and `.ct`/`.cg`.
* **Auto-Cleanup Timer (TTL):** Automatically delete expired cells after a configurable lifetime.
* **Built-in GUI (`cells gui`):** Clean `tkinter` graphical interface for point-and-click file management.
* **Zero External Dependencies:** Built purely on the Python 3.9+ standard library.

---

## Installation

```bash
cd en

# Install for the current user (Linux / macOS / Windows)
python3 install.py

# Global installation to /usr/local/bin (Linux / macOS)
sudo python3 install.py

# Uninstall
python3 install.py --uninstall
```

---

## Quick Start

```bash
# Store a file or folder in a cell
cells put slot1 ./report.pdf
cells put backup ./my_project

# Create a new file directly inside a cell
cells create notes todo.md "Buy milk"

# List active cells and inspect contents
cells list
cells peek slot1

# Restore back to disk (removes cell by default; use --keep to retain a copy)
cells return slot1 ./restored_report.pdf
cells return slot1 . --keep

# Export and import containers
cells export slot1 cell
cells export backup cf
cells export -m slot1 backup ct
cells import cells_tissue.ct

# Convert between formats
cells convert slot1.cell zip
cells convert cells_tissue.ct cg

# Configure auto-cleanup timer (in seconds)
cells config timer True
cells config ttl 600

# Launch the graphical interface
cells gui
```

---

## Documentation

Full documentation is available in [`en/index.html`](en/index.html) (English) and [`ru/index.html`](ru/index.html) (Russian).

---

## License

This project is licensed under the **GNU General Public License v3.0 (GPL-3.0)**. See the [`LICENSE`](LICENSE) file for details.
