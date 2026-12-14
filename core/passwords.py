"""Менеджер паролей (протокол «ПСИБП»).

Хранение: только зашифрованные записи (Fernet) в отдельном файле
(``core.paths.passwords_file()``), права 0600. В открытом виде на диске нет
ни логинов, ни паролей — даже имён сайтов.

Протокол безопасности и самозащиты («защита от компромата»):

* ``panic_erase`` — мгновенное затирание всего хранилища паролей (нулями +
  unlink) и ротация ключа. Идемпотентен.
* ``idle_wipe_days`` — если с момента последней активности прошло больше
  настроенного числа дней, при следующем запуске хранилище стирается до
  того, как кто-либо успеет его открыть: «не заходил N дней — паролей нет».
* ``wipe_on_unclean_shutdown`` — флаг некорректного завершения (выключение
  или крах ПК) также является сигналом к очистке при следующем запуске.
* ``passwords_enabled = False`` — режим одной сессии: пароли живут только
  в памяти процесса и исчезают при закрытии окна.

Границы применимости (честно): ключ лежит рядом с данными, поэтому защита
рассчитана на изъятие файла/диска без доступа к вашей учётной записи в ОС.
От пользователя с root-доступом это не спасает.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from core import paths
from core.encryption import EncryptionError, EncryptionManager


def _wipe_file(file: Path) -> bool:
    """Затереть содержимое нулями и удалить файл. True, если файл был."""
    try:
        size = file.stat().st_size
    except FileNotFoundError:
        return False
    try:
        with open(file, "r+b") as handle:
            handle.write(b"\x00" * max(size, 1))
            handle.flush()
            os.fsync(handle.fileno())
    except OSError:
        pass  # всё равно пробуем удалить
    try:
        file.unlink()
    except FileNotFoundError:
        return False
    return True


class PasswordStore:
    """Зашифрованное хранилище паролей с протоколом автоудаления."""

    def __init__(
        self,
        file: os.PathLike[str] | str | None = None,
        marker_file: os.PathLike[str] | str | None = None,
        encryption: EncryptionManager | None = None,
    ) -> None:
        self.file = Path(file) if file is not None else paths.passwords_file()
        self.marker = (
            Path(marker_file)
            if marker_file is not None
            else paths.state_dir() / "passwords.json"
        )
        self.encryption = encryption or EncryptionManager()
        #: Записи, загруженные в память этой сессии.
        self._records: list[dict[str, Any]] = []
        #: Итог последней проверки idle-протокола (для статуса в UI).
        self.last_wipe_reason: str = ""

    # ------------------------------------------------------------------
    # Активность (маркер «живой сессии»)
    # ------------------------------------------------------------------
    def touch(self) -> None:
        """Отметить активность: обновить метку времени последнего использования."""
        paths.ensure_private_dir(self.marker.parent)
        fd = os.open(self.marker, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"last_active": time.time()}, handle)

    def last_active_ts(self) -> float | None:
        try:
            data = json.loads(self.marker.read_text(encoding="utf-8"))
            value = float(data.get("last_active", 0))
            return value if value > 0 else None
        except (FileNotFoundError, ValueError, TypeError, json.JSONDecodeError, OSError):
            return None

    def _unclean_flag(self) -> Path:
        return self.marker.with_name(self.marker.name + ".unclean")

    def mark_unclean(self) -> None:
        """Пометить сессию как «не закрыта корректно» (ставится при старте).

        Снимается в :meth:`mark_clean` при штатном выходе. Если процесс умер
        (выключение ПК), флаг остаётся — и протокол считает это сигналом
        к очистке при следующем запуске.
        """
        paths.ensure_private_dir(self.marker.parent)
        fd = os.open(self._unclean_flag(), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        os.close(fd)

    def mark_clean(self) -> None:
        """Штатный выход: снять флаг некорректного завершения."""
        try:
            self._unclean_flag().unlink()
        except FileNotFoundError:
            pass

    def was_unclean_shutdown(self) -> bool:
        return self._unclean_flag().exists()

    # ------------------------------------------------------------------
    # Чтение / запись
    # ------------------------------------------------------------------
    def load(self) -> list[dict[str, Any]]:
        """Расшифровать все записи. Битый файл не роняет приложение."""
        try:
            raw_lines = self.file.read_bytes().splitlines()
        except FileNotFoundError:
            self._records = []
            return self._records
        records: list[dict[str, Any]] = []
        for line in raw_lines:
            if not line.strip():
                continue
            try:
                record = json.loads(self.encryption.decrypt(line))
                if isinstance(record, dict):
                    records.append(record)
            except (EncryptionError, json.JSONDecodeError):
                continue
        self._records = records
        return records

    def _flush(self) -> None:
        """Переписать файл целиком (после изменений). Права 0600."""
        paths.ensure_private_dir(self.file.parent)
        payload = b"".join(
            self.encryption.encrypt(json.dumps(r, ensure_ascii=False)) + b"\n"
            for r in self._records
        )
        tmp = self.file.with_suffix("").with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
        os.replace(tmp, self.file)

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------
    def add(self, site: str, login: str, password: str) -> None:
        """Добавить или заменить запись для сайта."""
        site_key = site.strip().lower()
        self._records = [r for r in self._records if r.get("site") != site_key]
        self._records.append(
            {"site": site_key, "login": login, "password": password, "ts": time.time()}
        )
        self._flush()
        self.touch()

    def entries(self) -> list[dict[str, Any]]:
        """Список записей (без паролей) — для отображения в UI."""
        return [
            {"site": r.get("site", ""), "login": r.get("login", ""), "ts": r.get("ts")}
            for r in self._records
        ]

    def get_password(self, site: str) -> str | None:
        site_key = site.strip().lower()
        for record in self._records:
            if record.get("site") == site_key:
                return record.get("password")
        return None

    def delete(self, site: str) -> bool:
        """Удалить одну запись. Возвращает True, если она была."""
        site_key = site.strip().lower()
        before = len(self._records)
        self._records = [r for r in self._records if r.get("site") != site_key]
        if len(self._records) == before:
            return False
        self._flush()
        return True

    def count(self) -> int:
        try:
            return len([ln for ln in self.file.read_bytes().splitlines() if ln.strip()])
        except FileNotFoundError:
            return 0

    # ------------------------------------------------------------------
    # Протокол удаления
    # ------------------------------------------------------------------
    def panic_erase(self) -> bool:
        """Паническое стирание: затирает файл паролей нулями и удаляет его.

        Также ротирует ключ шифрования — старые токены становятся
        нечитаемыми даже из резервных копий. Идемпотентно.
        """
        wiped = _wipe_file(self.file)
        _wipe_file(self.file.with_suffix("").with_suffix(".tmp"))
        try:
            self.encryption.rotate_key()
        except OSError:
            pass
        self._records = []
        self.touch()
        return wiped

    def enforce_idle_protocol(self, days: int, *, wipe_on_unclean: bool = True) -> str:
        """Проверить idle-протокол при запуске. Возвращает причину очистки или "".

        * ``days <= 0`` — дневной лимит выключен;
        * некорректное завершение (выключение/крах ПК) → очистка, если включено;
        * с последней активности прошло больше ``days`` дней → очистка.
        """
        if days <= 0 and not wipe_on_unclean:
            return ""
        if not self.file.exists():
            return ""
        unclean = wipe_on_unclean and self.was_unclean_shutdown()
        last = self.last_active_ts()
        stale = (
            days > 0
            and last is not None
            and (time.time() - last) > days * 86400
        )
        if not (unclean or stale):
            return ""
        reason = (
            "некорректное завершение работы"
            if unclean
            else f"нет активности более {days} дн."
        )
        self.panic_erase()
        self.last_wipe_reason = reason
        return reason

    # ------------------------------------------------------------------
    def is_encrypted_on_disk(self) -> bool:
        """Для тестов: в файле нет открытых логинов/паролей."""
        try:
            head = self.file.read_bytes()[:2048]
        except FileNotFoundError:
            return True
        return b"password" not in head and b"login" not in head
