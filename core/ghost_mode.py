"""«Призрачный режим».

Прежде это был класс-заглушка: ``toggle()`` переключал булево поле, которое
ни на что не влияло — статус-бар менял текст, и только.

Теперь режим имеет проверяемые последствия:

* пока режим включён, история не пишется вообще;
* включение режима немедленно стирает уже записанную историю;
* при выходе приложение чистит следы (при ``auto_clear``).
"""

from __future__ import annotations

from core.history import HistoryStore


class GhostMode:
    """Управляет тем, оставляем ли мы следы."""

    def __init__(self, history: HistoryStore | None = None, active: bool = True) -> None:
        self.history = history or HistoryStore()
        self.active = bool(active)

    # ------------------------------------------------------------------
    def is_active(self) -> bool:
        return self.active

    def enable(self) -> None:
        """Включить режим и стереть уже накопленную историю."""
        self.active = True
        self.history.clear()

    def disable(self) -> None:
        """Выключить режим. История начнёт записываться с этого момента."""
        self.active = False

    def toggle(self) -> bool:
        """Переключить режим. Возвращает новое состояние."""
        if self.active:
            self.disable()
        else:
            self.enable()
        return self.active

    # ------------------------------------------------------------------
    def record_visit(self, url: str, title: str = "") -> bool:
        """Записать визит, если режим выключен.

        Возвращает True, если запись действительно сделана.
        """
        if self.active:
            return False
        self.history.add(url, title)
        return True

    def status_text(self) -> str:
        return "👻 Призрак: вкл (следов нет)" if self.active else "👻 Призрак: выкл (пишется история)"
