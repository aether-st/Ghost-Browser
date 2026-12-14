"""Логотип и арт проекта.

Файлы лежат в ``assets/``:

* ``logo.png`` — логотип проекта (используется как иконка окна и в панели);
* ``logo-art.png`` — арт для окна «О программе»;
* ``icons/ghost-*.png`` — нарезка, создаётся ``scripts/make_icons.py``.

Модуль не импортирует Qt на уровне модуля: иначе тесты, которым нужна
только проверка путей, требовали бы графической библиотеки.
"""

from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

from core import paths


def logo_file() -> Path | None:
    """Путь к логотипу проекта, если он есть в репозитории."""
    candidate = paths.assets_dir() / "logo.png"
    return candidate if candidate.exists() else None


def logo_art_file() -> Path | None:
    """Путь к арту проекта."""
    candidate = paths.assets_dir() / "logo-art.png"
    return candidate if candidate.exists() else None


def icon_file() -> Path | None:
    """Иконка окна (нарезанная). При отсутствии — сам логотип."""
    candidate = paths.icon_path()
    if candidate.exists():
        return candidate
    return logo_file()


def logo_pixmap(height: int = 26):
    """Логотип как QPixmap нужной высоты (или None, если файла нет)."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QPixmap

    source = icon_file() or logo_file()
    if source is None:
        return None
    pixmap = QPixmap(str(source))
    if pixmap.isNull():
        return None
    return pixmap.scaledToHeight(height, Qt.TransformationMode.SmoothTransformation)


@lru_cache(maxsize=4)
def logo_data_uri(height: int = 128) -> str:
    """Логотип в виде data-URI для встраивания в HTML.

    Нужен потому, что страницы вида ``about:blocked`` не имеют права читать
    локальные файлы — картинку приходится вшивать в разметку.
    """
    candidate = paths.assets_dir() / "icons" / f"ghost-{height}.png"
    if not candidate.exists():
        candidate = icon_file() or logo_file()
    if candidate is None or not candidate.exists():
        return ""
    encoded = base64.b64encode(candidate.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def art_source_file() -> Path | None:
    """Оригинал арта (тяжёлый, ~1 МБ). Для страниц не используется."""
    return logo_art_file()


def _art_candidate(width: int) -> Path | None:
    """Готовая уменьшенная версия арта из ``assets/icons``."""
    scaled = paths.assets_dir() / "icons" / f"art-{width}.png"
    if scaled.exists():
        return scaled
    return logo_art_file()


def art_pixmap(width: int = 320):
    """Арт как QPixmap нужной ширины (или None, если файла нет)."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QPixmap

    source = _art_candidate(width)
    if source is None:
        return None
    pixmap = QPixmap(str(source))
    if pixmap.isNull():
        return None
    if pixmap.width() > width:
        return pixmap.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation)
    return pixmap


def scaled_art_pixmap(max_height: int = 180):
    """Уменьшенный арт для диалогов — всегда из готовой маленькой копии.

    Раньше «О программе» грузило исходный ``logo-art.png`` (~1 МБ) и
    масштабировало его на месте; на слабых машинах это подвешивало диалог
    целиком («вкладка не работает»). Здесь берётся ``assets/icons/art-320``
    и никогда — оригинал.
    """
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QPixmap

    for width in (320, 640):
        candidate = paths.assets_dir() / "icons" / f"art-{width}.png"
        if candidate.exists():
            pixmap = QPixmap(str(candidate))
            if not pixmap.isNull():
                if pixmap.height() > max_height:
                    return pixmap.scaledToHeight(
                        max_height, Qt.TransformationMode.SmoothTransformation
                    )
                return pixmap
    return None


@lru_cache(maxsize=4)
def art_data_uri(width: int = 320) -> str:
    """Арт как data-URI — для водяного знака и сплэша внутри страниц.

    Берётся уменьшенная копия: вшивать 1 МБ в каждую страницу нельзя.
    """
    source = _art_candidate(width)
    if source is None or not source.exists():
        return ""
    encoded = base64.b64encode(source.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"

