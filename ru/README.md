<!--
  cells — Временные именованные ячейки для файлов и папок в терминале
  Copyright (C) 2026
  Распространяется под лицензией GNU General Public License v3.0 (GPL-3.0)
-->

<p align="center">
  <img src="../assets/logo.png" alt="cells logo" width="120" />
</p>

<h1 align="center">cells (Русская версия)</h1>

<p align="center">
  <a href="../README.md">English</a> | <strong>Русский</strong>
</p>

<p align="center">
  <img src="../assets/badge-python.svg" alt="Python 3.9+" />
  <img src="../assets/badge-python.svg" alt="License: GPL v3" />
  <img src="../assets/badge-python.svg" alt="Zero Dependencies" />
</p>

---

## Установка

```bash
python3 install.py        # Установка для текущего пользователя
sudo python3 install.py   # Глобальная установка (Linux / macOS)
python3 install.py --uninstall
```

---

## Быстрый старт

```bash
# Положить файл или папку в клетку
cells put slot1 ./report.pdf
cells put backup ./my_project

# Создать новый файл сразу внутри клетки
cells create notes todo.md "Купить молоко"

# Посмотреть список всех клеток и содержимое
cells list
cells peek slot1

# Вернуть файл на диск (клетка очистится; с --keep копия останется)
cells return slot1 ./restored_report.pdf
cells return slot1 . --keep

# Экспорт и импорт контейнеров
cells export slot1 cell
cells export backup cf
cells export -m slot1 backup ct
cells import cells_tissue.ct

# Конвертация форматов
cells convert slot1.cell zip
cells convert cells_tissue.ct cg

# Настройка таймера автоудаления (в секундах)
cells config timer True
cells config ttl 600

# Запуск графического интерфейса
cells gui
```

---

## Документация

Полная документация со всеми командами и описанием бинарных форматов находится в [`index.html`](index.html).

---

## Лицензия

Это свободное программное обеспечение, распространяемое под лицензией **GNU General Public License v3.0 (GPL-3.0)**. Подробнее см. в файле [`LICENSE`](../LICENSE).
