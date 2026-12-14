"""Очистка следов — без права удалять чужие данные.

Здесь была самая опасная часть проекта. Старый код делал так::

    for d in [os.path.expanduser("~/.cache"), os.path.expanduser("~/AppData/Local/Temp")]:
        shutil.rmtree(d)

Это удаляло кэш **всей системы** (браузеры, flatpak, AmneziaVPN, pip и т.д.),
причём вызывалось и по кнопке «Очистить», и в ``closeEvent`` — то есть при
каждом закрытии окна. Путь ``~/AppData/Local/Temp`` ещё и от Windows.

Теперь у приложения есть жёсткий инвариант: удалять можно только то, что
лежит внутри его собственных каталогов (:mod:`core.paths`).
Проверка вынесена в :func:`is_safe_to_delete` и покрыта тестами.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from core import paths


class UnsafeDeleteError(RuntimeError):
    """Попытка удалить каталог, который приложению не принадлежит."""


def _forbidden_paths() -> set[Path]:
    """Пути, которые нельзя удалять никогда."""
    forbidden: set[Path] = {Path("/")}
    try:
        forbidden.add(paths.home_dir().resolve())
    except OSError:
        pass
    for root in paths.xdg_roots():
        try:
            forbidden.add(root.resolve())
        except OSError:
            continue
    return forbidden


def is_safe_to_delete(path: os.PathLike[str] | str) -> bool:
    """Можно ли безопасно удалить этот путь.

    True только если путь:

    * не символическая ссылка (иначе ``rmtree`` уйдёт по ссылке наружу);
    * находится внутри одного из каталогов приложения;
    * не является корнем ФС, домашним каталогом или базовым каталогом XDG.

    >>> is_safe_to_delete(paths.cache_dir())          # наш кэш
    True
    >>> is_safe_to_delete("~/.cache")                 # кэш всей системы
    False
    """
    candidate = Path(path)
    if candidate.is_symlink():
        return False
    try:
        resolved = candidate.resolve()
    except OSError:
        return False

    if resolved in _forbidden_paths():
        return False
    # Корень файловой системы или что-то очень высоко в дереве.
    if len(resolved.parts) <= 2:
        return False

    for owned in paths.app_owned_dirs():
        try:
            owned_resolved = owned.resolve()
        except OSError:
            continue
        # Сам каталог приложения или что-то внутри него.
        if resolved == owned_resolved or owned_resolved in resolved.parents:
            # Дополнительная страховка: каталог приложения сам не должен
            # быть корнем или базовым каталогом XDG (например, если
            # ~/.cache/ghost-browser оказался симлинком на ~/.cache).
            if owned_resolved in _forbidden_paths():
                return False
            if len(owned_resolved.parts) < 3:
                return False
            return True
    return False


def remove_tree(path: os.PathLike[str] | str, *, missing_ok: bool = True) -> bool:
    """Удалить каталог, только если это безопасно.

    Возвращает True, если каталог был удалён.

    :raises UnsafeDeleteError: если путь не принадлежит приложению.
    """
    target = Path(path)
    if not target.exists() and not target.is_symlink():
        if missing_ok:
            return False
        raise FileNotFoundError(target)
    if not is_safe_to_delete(target):
        raise UnsafeDeleteError(
            f"Отказ от удаления {target}: путь не принадлежит Ghost Browser. "
            f"Разрешены только: {', '.join(str(d) for d in paths.app_owned_dirs())}"
        )
    shutil.rmtree(target, ignore_errors=True)
    return True


class PrivacyManager:
    """Очистка следов внутри собственных каталогов приложения."""

    def __init__(self, profile=None) -> None:
        #: QWebEngineProfile, если он есть. Может быть None (например, в тестах).
        self.profile = profile
        self.last_report: list[str] = []

    # ------------------------------------------------------------------
    # Что именно считается «следами»
    # ------------------------------------------------------------------
    def disk_targets(self) -> list[Path]:
        """Каталоги на диске, которые можно снести целиком."""
        return [
            paths.cache_dir(),
            paths.profiles_dir(),
            paths.state_dir() / "QtWebEngine",
        ]

    # ------------------------------------------------------------------
    # Очистка
    # ------------------------------------------------------------------
    def clear_disk(self) -> list[str]:
        """Удалить содержимое собственных каталогов кэша и профилей."""
        removed: list[str] = []
        for target in self.disk_targets():
            try:
                if remove_tree(target):
                    removed.append(str(target))
            except UnsafeDeleteError as exc:
                # Не должно случаться, но лучше пропустить, чем снести лишнее.
                removed.append(f"ПРОПУЩЕНО: {exc}")
        return removed

    def clear_browser_data(self) -> None:
        """Очистить данные внутри текущего профиля Qt WebEngine.

        Если профиль не передан, берём профиль по умолчанию — но только когда
        уже существует ``QApplication``. Создавать объекты Qt WebEngine без
        приложения нельзя: процесс падает с фатальной ошибкой, а не с
        исключением (проверено: ``QWebEngineProfile()`` без ``QApplication``
        приводит к SIGABRT).
        """
        profile = self.profile
        if profile is None:
            try:
                from PySide6.QtWidgets import QApplication

                if QApplication.instance() is None:
                    return  # графического приложения нет — чистить нечего
                from PySide6.QtWebEngineCore import QWebEngineProfile
            except ImportError:
                return
            profile = QWebEngineProfile.defaultProfile()

        # Разные версии Qt: набор методов немного отличается, поэтому
        # вызываем только то, что реально существует.
        for name in (
            "clearAllVisitedLinks",
            "clearHttpCache",
            "clearAllUrlSchemeHandlers",
        ):
            method = getattr(profile, name, None)
            if callable(method):
                try:
                    method()
                except Exception:  # noqa: BLE001 - Qt бросает разные типы
                    pass

        cookie_store = getattr(profile, "cookieStore", None)
        if callable(cookie_store):
            try:
                cookie_store().deleteAllCookies()
            except Exception:  # noqa: BLE001
                pass

    def clear_all(self) -> list[str]:
        """Полная очистка: данные профиля + собственные каталоги на диске."""
        self.clear_browser_data()
        report = self.clear_disk()
        self.last_report = report
        return report

    # ------------------------------------------------------------------
    # Диагностика
    # ------------------------------------------------------------------
    def summary(self) -> str:
        """Короткая сводка о том, что считается следами."""
        lines = ["Очищаются только каталоги Ghost Browser:"]
        for target in self.disk_targets():
            marker = "ok" if is_safe_to_delete(target) else "отказ"
            lines.append(f"  [{marker}] {target}")
        lines.append("Не трогаются: " + ", ".join(str(p) for p in paths.xdg_roots()))
        return "\n".join(lines)
