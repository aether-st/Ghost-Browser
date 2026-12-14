"""Шифрование данных на диске (Fernet).

Честно о границах применимости: ключ лежит рядом с данными в файле с правами
0600. Это защищает от «заглянуть в файл истории глазами» и от передачи файла
истории третьим лицам, но **не** защищает от того, кто уже имеет доступ к
вашему пользователю в системе: он прочитает и ключ, и данные.

Прежняя версия хранила ключ в ``data/key.key`` рядом с данными и не выставляла
права — то есть «шифрование» не давало ничего.
"""

from __future__ import annotations

import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from core import paths


class EncryptionManager:
    """Обёртка над Fernet: ключ в приватном каталоге, права 0600."""

    def __init__(self, key_file: os.PathLike[str] | str | None = None) -> None:
        self.key_file = Path(key_file) if key_file is not None else paths.key_file()
        self.key = self._load_or_create_key()
        self.cipher = Fernet(self.key)

    # ------------------------------------------------------------------
    def _load_or_create_key(self) -> bytes:
        try:
            key = self.key_file.read_bytes().strip()
            if key:
                return key
        except FileNotFoundError:
            pass
        except OSError as exc:
            raise RuntimeError(f"Не удалось прочитать ключ {self.key_file}: {exc}") from exc

        paths.ensure_private_dir(self.key_file.parent)
        key = Fernet.generate_key()
        # Создаём файл сразу с правами 0600, без окна «доступно всем».
        fd = os.open(self.key_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(key)
        return key

    # ------------------------------------------------------------------
    def encrypt(self, data: str | bytes) -> bytes:
        raw = data.encode("utf-8") if isinstance(data, str) else data
        return self.cipher.encrypt(raw)

    def decrypt(self, token: bytes) -> str:
        """Расшифровать. Бросает :class:`EncryptionError` при повреждении."""
        try:
            return self.cipher.decrypt(token).decode("utf-8")
        except InvalidToken as exc:
            raise EncryptionError("Данные повреждены или ключ не подходит") from exc

    def rotate_key(self) -> bytes:
        """Сгенерировать новый ключ (старые данные станут нечитаемыми)."""
        paths.ensure_private_dir(self.key_file.parent)
        self.key = Fernet.generate_key()
        fd = os.open(self.key_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(self.key)
        self.cipher = Fernet(self.key)
        return self.key


class EncryptionError(RuntimeError):
    """Данные не удалось расшифровать."""
