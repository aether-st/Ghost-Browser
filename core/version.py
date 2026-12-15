"""Версия и статус готовности проекта.

Единственный источник правды о версии. Проект сознательно помечен как
**pre-release**: он рабочий, но баги ожидаемы, и об этом должно быть сказано
во всех местах, где пользователь видит версию (``--version``, окно «О программе»,
сплэш, диагностика, README).
"""

from __future__ import annotations

#: Базовая версия.
VERSION = "0.9.0"

#: Pre-release: функциональность есть, стабильность не гарантируется.
PRE_RELEASE = True

#: Человекочитаемая метка статуса.
PRE_RELEASE_LABEL = "pre-release"

#: Короткое предупреждение для интерфейса и консоли.
PRE_RELEASE_NOTICE = (
    "PRE-RELEASE: проект в активной разработке. Баги ожидаемы, поведение и "
    "настройки могут меняться без предупреждения. Не полагайтесь на него как "
    "на средство защиты."
)


def version_string() -> str:
    """Версия для отображения: ``0.9.0-pre-release`` или ``0.9.0``."""
    if PRE_RELEASE:
        return f"{VERSION}-{PRE_RELEASE_LABEL}"
    return VERSION


def about_line() -> str:
    """Строка о версии для окна «О программе»."""
    return f"Ghost Browser {version_string()}"


__all__ = [
    "VERSION",
    "PRE_RELEASE",
    "PRE_RELEASE_LABEL",
    "PRE_RELEASE_NOTICE",
    "version_string",
    "about_line",
]
