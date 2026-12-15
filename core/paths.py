"""Пути приложения по стандарту XDG Base Directory.

Главная идея: у Ghost Browser есть свои собственные каталоги
(``~/.cache/ghost-browser`` и т.д.), и он имеет право удалять **только их**.
Функция :func:`app_owned_dirs` возвращает исчерпывающий список того, что
приложение считает своим. Всё, что в этот список не входит, неприкосновенно.

Это исправляет старый баг, когда ``PrivacyManager.clear_all`` вызывал
``shutil.rmtree(os.path.expanduser("~/.cache"))`` и удалял кэш всей системы.
"""

from __future__ import annotations

import os
from pathlib import Path

APP_DIRNAME = "ghost-browser"

#: Переменная XDG и каталог по умолчанию относительно домашнего.
_XDG_DIRS: tuple[tuple[str, str], ...] = (
    ("XDG_DATA_HOME", ".local/share"),
    ("XDG_CONFIG_HOME", ".config"),
    ("XDG_CACHE_HOME", ".cache"),
    ("XDG_STATE_HOME", ".local/state"),
)


def home_dir() -> Path:
    """Домашний каталог (учитывает HOME, а не только passwd)."""
    return Path(os.environ.get("HOME") or Path.home())


def _app_subdir(env_var: str, default: str) -> Path:
    raw = os.environ.get(env_var)
    base = Path(raw).expanduser() if raw else home_dir() / default
    return base / APP_DIRNAME


def data_dir() -> Path:
    """Постоянные данные: зашифрованная история, профили WebEngine."""
    return _app_subdir("XDG_DATA_HOME", ".local/share")


def config_dir() -> Path:
    """Настройки и ключ шифрования."""
    return _app_subdir("XDG_CONFIG_HOME", ".config")


def cache_dir() -> Path:
    """Кэш. Единственный каталог, который безопасно сносить целиком."""
    return _app_subdir("XDG_CACHE_HOME", ".cache")


def state_dir() -> Path:
    """Логи и состояние: логи Tor, отчёты о запуске."""
    return _app_subdir("XDG_STATE_HOME", ".local/state")


def profiles_dir() -> Path:
    """Каталог профилей Qt WebEngine."""
    return data_dir() / "profiles"


def tor_state_dir() -> Path:
    """DataDirectory для запущенного нами Tor."""
    return state_dir() / "tor"


def history_file() -> Path:
    """Файл зашифрованной истории."""
    return data_dir() / "history.enc"


def passwords_file() -> Path:
    """Файл зашифрованных паролей. Хранится ОТДЕЛЬНО от истории и настроек."""
    return data_dir() / "passwords.enc"


def settings_file() -> Path:
    """Файл настроек."""
    return config_dir() / "settings.json"


def key_file() -> Path:
    """Файл ключа Fernet."""
    return config_dir() / "key.key"


def tor_log_file() -> Path:
    """Лог Tor (notce-уровень, без чувствительных данных)."""
    return state_dir() / "tor-notice.log"


def tor_pid_file() -> Path:
    """PID запущенного нами Tor.

    Нужен, чтобы после падения приложения (или его принудительного закрытия)
    следующий запуск узнал «свой» процесс и смог его остановить, а не принял
    за чужой Tor Browser и не оставил висеть навсегда.
    """
    return state_dir() / "tor.pid"


def app_owned_dirs() -> list[Path]:
    """Полный список каталогов, которые принадлежат приложению.

    Всё, что находится вне этих каталогов, приложение удалять не имеет права.
    """
    return [data_dir(), config_dir(), cache_dir(), state_dir()]


def project_root() -> Path:
    """Корень репозитория (каталог, содержащий ``core/``)."""
    return Path(__file__).resolve().parent.parent


def assets_dir() -> Path:
    """Каталог с логотипом и иконками."""
    return project_root() / "assets"


def icon_path() -> Path:
    """Иконка окна. Существует после ``python scripts/make_icons.py``."""
    return assets_dir() / "icons" / "ghost-256.png"


def xdg_roots() -> list[Path]:
    """Базовые каталоги XDG (``~/.cache``, ``~/.config`` и т.п.).

    Их удалять нельзя ни при каких условиях — там данные других программ.
    """
    roots: list[Path] = []
    for env_var, default in _XDG_DIRS:
        raw = os.environ.get(env_var)
        roots.append(Path(raw).expanduser() if raw else home_dir() / default)
    return roots


def ensure_private_dir(path: Path) -> Path:
    """Создать каталог с правами 0700 (только владелец)."""
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        # Файловая система может не поддерживать chmod (например, часть
        # сетевых монтирований). Работать это не мешает.
        pass
    return path


def ensure_app_dirs() -> None:
    """Создать все каталоги приложения с приватными правами."""
    for directory in app_owned_dirs():
        ensure_private_dir(directory)


def describe() -> str:
    """Человекочитаемая сводка путей — для логов и диагностики."""
    lines = [f"{name}: {func()}" for name, func in (
        ("data", data_dir),
        ("config", config_dir),
        ("cache", cache_dir),
        ("state", state_dir),
        ("history", history_file),
        ("passwords", passwords_file),
    )]
    return "\n".join(lines)
