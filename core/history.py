"""Зашифрованная история посещений.

Прежняя версия объявляла «🔐 Шифрование — история шифруется (Fernet)», но
история нигде не сохранялась: класс ``EncryptionManager`` существовал сам по
себе, а ``data/history`` оставался пустым каталогом. То есть заявление было
ложным.

Формат: JSONL, где каждая строка — отдельный Fernet-токен. В открытом виде
на диске нет ни URL, ни заголовков.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from core import paths
from core.encryption import EncryptionError, EncryptionManager


class HistoryStore:
    """История в зашифрованном виде."""

    def __init__(
        self,
        file: os.PathLike[str] | str | None = None,
        encryption: EncryptionManager | None = None,
    ) -> None:
        self.file = Path(file) if file is not None else paths.history_file()
        self.encryption = encryption or EncryptionManager()

    # ------------------------------------------------------------------
    def add(self, url: str, title: str = "") -> None:
        """Дописать запись. Файл создаётся с правами 0600."""
        record: dict[str, Any] = {
            "ts": time.time(),
            "url": url,
            "title": title,
        }
        token = self.encryption.encrypt(json.dumps(record, ensure_ascii=False))
        paths.ensure_private_dir(self.file.parent)
        fd = os.open(self.file, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "ab") as handle:
            handle.write(token + b"\n")

    # ------------------------------------------------------------------
    def all(self) -> list[dict[str, Any]]:
        """Прочитать все записи. Повреждённые строки пропускаются."""
        records: list[dict[str, Any]] = []
        try:
            raw_lines = self.file.read_bytes().splitlines()
        except FileNotFoundError:
            return records

        for line in raw_lines:
            if not line.strip():
                continue
            try:
                records.append(json.loads(self.encryption.decrypt(line)))
            except (EncryptionError, json.JSONDecodeError):
                # Одна битая строка не должна ломать всю историю.
                continue
        return records

    def count(self) -> int:
        try:
            return len([ln for ln in self.file.read_bytes().splitlines() if ln.strip()])
        except FileNotFoundError:
            return 0

    # ------------------------------------------------------------------
    def clear(self) -> bool:
        """Удалить файл истории. Возвращает True, если что-то было удалено."""
        try:
            self.file.unlink()
            return True
        except FileNotFoundError:
            return False

    def exists(self) -> bool:
        return self.file.exists()

    def is_encrypted_on_disk(self) -> bool:
        """Проверка для тестов: в файле нет открытого URL."""
        try:
            head = self.file.read_bytes()[:2048]
        except FileNotFoundError:
            return True
        return b"http" not in head
