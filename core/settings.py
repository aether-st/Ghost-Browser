"""Настройки приложения.

Отличия от прежней версии: путь берётся из :mod:`core.paths` (XDG), а не
относительный ``data/settings.json``, который зависел от текущего каталога
запуска — при запуске из другого места настройки «терялись».
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from core import paths

DEFAULTS: dict[str, Any] = {
    # Пытаться поднять Tor при старте.
    "tor_enabled": True,
    # «Призрачный режим»: не писать историю и чистить следы при выходе.
    "ghost_mode": True,
    # Автоматически очищать следы при закрытии окна.
    "auto_clear": True,
    # Разрешить работу без Tor (небезопасно, по умолчанию выключено).
    "allow_clearnet": False,
    # Проверять выходной IP через SOCKS-прокси Tor при старте.
    "verify_tor_on_start": True,
    # Отключать чтение canvas (мешает canvas-фингерпринтингу, но ломает
    # часть сайтов: карты, графики, онлайн-редакторы).
    "canvas_disabled": False,
    # Поисковик для запросов из адресной строки. {query} подставляется.
    "search_engine": "https://duckduckgo.com/?q={query}",
    # Каталог загрузок. Пусто → системный каталог «Загрузки».
    "download_dir": "",
    # Тёмная тема для страниц: Chromium перекрашивает светлые сайты.
    "force_dark": True,
    # Логотип-арт фоном на каждой странице. Включает узнаваемость вёрстки,
    # поэтому при желании можно выключить.
    "watermark": True,
    # Насколько заметен знак: 0.02 — еле видно, 0.15 — навязчиво.
    "watermark_opacity": 0.08,
    # Как подключаться к Tor: auto | direct | snowflake | obfs4.
    # auto — сначала напрямую, затем через мост Snowflake (если клиент есть).
    "transport": "auto",
    # Строки мостов obfs4 (выдаются на https://bridges.torproject.org/).
    "bridges": [],
    # --- Протокол сохранения и безопасности паролей (ПСИБП) -------------
    # Хранить пароли вообще. Выключено = только текущая сессия.
    "passwords_enabled": True,
    # Автоудаление паролей, если не заходил N дней (0 = выключено).
    "idle_wipe_days": 3,
    # Стирать пароли при некорректном завершении (выключение/крах ПК).
    "wipe_on_unclean_shutdown": True,
}


class SettingsManager:
    """Простые настройки в JSON с атомарной записью."""

    def __init__(self, file: os.PathLike[str] | str | None = None) -> None:
        self.file = Path(file) if file is not None else paths.settings_file()
        self.settings: dict[str, Any] = self._load()

    def _load(self) -> dict[str, Any]:
        data = dict(DEFAULTS)
        try:
            with open(self.file, encoding="utf-8") as handle:
                loaded = json.load(handle)
            if isinstance(loaded, dict):
                data.update(loaded)
        except FileNotFoundError:
            pass
        except (json.JSONDecodeError, OSError):
            # Битый файл настроек не должен мешать запуску.
            pass
        return data

    def save(self) -> None:
        """Записать настройки атомарно (временный файл + rename)."""
        paths.ensure_private_dir(self.file.parent)
        fd, tmp_name = tempfile.mkstemp(
            dir=str(self.file.parent), prefix=".settings-", suffix=".json"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2, ensure_ascii=False)
            os.replace(tmp_name, self.file)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise
        try:
            os.chmod(self.file, 0o600)
        except OSError:
            pass

    def get(self, key: str, default: Any | None = None) -> Any:
        if key in self.settings:
            return self.settings[key]
        if default is not None:
            return default
        return DEFAULTS.get(key)

    def set(self, key: str, value: Any, *, save: bool = True) -> None:
        self.settings[key] = value
        if save:
            self.save()

    def update(self, values: dict[str, Any]) -> None:
        self.settings.update(values)
        self.save()

    def as_dict(self) -> dict[str, Any]:
        return dict(self.settings)
