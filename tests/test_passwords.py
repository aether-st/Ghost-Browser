"""Хранилище паролей: шифрование, права, протокол «панического» удаления.

До этого тестов на ``core/passwords.py`` не было вообще, хотя это самая
чувствительная часть проекта: утечка или потеря паролей здесь дороже всего.
"""

from __future__ import annotations

import json
import stat
import tempfile
import time
import unittest
from pathlib import Path

from core import paths
from core.encryption import EncryptionError, EncryptionManager
from core.passwords import PasswordStore, _wipe_file
from tests.support import IsolatedHome


class PasswordCase(unittest.TestCase):
    """Изолированный HOME: тесты не трогают настоящие пароли."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self._home = IsolatedHome(self.tmp)
        self._home.__enter__()
        paths.ensure_app_dirs()
        self.encryption = EncryptionManager()

    def tearDown(self) -> None:
        self._home.__exit__(None, None, None)
        self._tmp.cleanup()

    def store(self) -> PasswordStore:
        return PasswordStore(encryption=self.encryption)

    @staticmethod
    def mode_of(path: Path) -> int:
        return stat.S_IMODE(path.stat().st_mode)


class TestStorage(PasswordCase):
    def test_file_is_owner_only(self) -> None:
        store = self.store()
        store.add("example.com", "user@example.com", "s3cret")
        self.assertEqual(self.mode_of(store.file), 0o600)

    def test_secrets_are_not_on_disk_in_clear(self) -> None:
        store = self.store()
        store.add("bank.example", "ivan", "SuperSecret123")
        raw = store.file.read_bytes()
        self.assertNotIn(b"bank.example", raw)
        self.assertNotIn(b"ivan", raw)
        self.assertNotIn(b"SuperSecret123", raw)
        self.assertTrue(store.is_encrypted_on_disk())

    def test_roundtrip_and_case_insensitive_site(self) -> None:
        store = self.store()
        store.add("Example.COM", "user", "pass1")
        self.assertEqual(store.get_password("example.com"), "pass1")
        self.assertEqual(store.get_password("EXAMPLE.com"), "pass1")

    def test_add_replaces_same_site(self) -> None:
        store = self.store()
        store.add("site.example", "user", "old")
        store.add("SITE.example", "user", "new")
        self.assertEqual(store.get_password("site.example"), "new")
        self.assertEqual(len(store.entries()), 1)

    def test_entries_do_not_expose_passwords(self) -> None:
        store = self.store()
        store.add("site.example", "user", "pass")
        entry = store.entries()[0]
        self.assertNotIn("password", entry)
        self.assertEqual(entry["site"], "site.example")
        self.assertEqual(entry["login"], "user")

    def test_delete(self) -> None:
        store = self.store()
        store.add("a.example", "u", "p")
        self.assertTrue(store.delete("A.example"))
        self.assertFalse(store.delete("a.example"))
        self.assertIsNone(store.get_password("a.example"))

    def test_load_skips_corrupted_lines(self) -> None:
        store = self.store()
        store.add("a.example", "u", "p")
        with open(store.file, "ab") as handle:
            handle.write(b"\xd0\xbc\xd1\x83\xd1\x81\xd0\xbe\xd1\x80\n")
        reloaded = PasswordStore(encryption=self.encryption)
        self.assertEqual(len(reloaded.load()), 1)

    def test_does_not_break_without_file(self) -> None:
        store = self.store()
        self.assertEqual(store.load(), [])
        self.assertEqual(store.count(), 0)

    def test_marker_is_owner_only(self) -> None:
        store = self.store()
        store.touch()
        self.assertEqual(self.mode_of(store.marker), 0o600)
        self.assertIsNotNone(store.last_active_ts())


class TestPanicErase(PasswordCase):
    def test_erase_removes_file_and_records(self) -> None:
        store = self.store()
        store.add("a.example", "u", "p")
        self.assertTrue(store.panic_erase())
        self.assertFalse(store.file.exists())
        self.assertEqual(store.load(), [])

    def test_erase_is_idempotent(self) -> None:
        store = self.store()
        store.add("a.example", "u", "p")
        store.panic_erase()
        self.assertFalse(store.panic_erase())

    def test_key_rotation_makes_old_tokens_unreadable(self) -> None:
        """Даже если файл восстановят из бэкапа, новый ключ его не прочитает."""
        store = self.store()
        store.add("a.example", "u", "p")
        backup = store.file.read_bytes()
        key_before_erase = self.encryption.key

        store.panic_erase()
        self.assertNotEqual(
            key_before_erase,
            self.encryption.key,
            "после панического стирания ключ обязан смениться",
        )
        self.assertEqual(
            self.encryption.key,
            EncryptionManager().key,
            "новый ключ должен быть записан на диск",
        )

        # Восстанавливаем файл из «бэкапа» — токены уже нечитаемы.
        store.file.write_bytes(backup)
        self.assertEqual(store.load(), [], "старые токены не должны читаться")

    def test_wipe_file_zeroes_then_removes(self) -> None:
        target = self.tmp / "secret.bin"
        target.write_bytes(b"x" * 64)
        self.assertTrue(_wipe_file(target))
        self.assertFalse(target.exists())
        self.assertFalse(_wipe_file(target))


class TestIdleProtocol(PasswordCase):
    def test_disabled_protocol_does_nothing(self) -> None:
        store = self.store()
        store.add("a.example", "u", "p")
        self.assertEqual(store.enforce_idle_protocol(0, wipe_on_unclean=False), "")
        self.assertTrue(store.file.exists())

    def test_fresh_activity_keeps_data(self) -> None:
        store = self.store()
        store.add("a.example", "u", "p")
        store.touch()
        self.assertEqual(store.enforce_idle_protocol(3, wipe_on_unclean=False), "")
        self.assertTrue(store.file.exists())

    def test_stale_activity_wipes(self) -> None:
        store = self.store()
        store.add("a.example", "u", "p")
        # Метка активности — 10 дней назад.
        old = time.time() - 10 * 86400
        store.marker.write_text(json.dumps({"last_active": old}), encoding="utf-8")
        reason = store.enforce_idle_protocol(3, wipe_on_unclean=False)
        self.assertIn("нет активности", reason)
        self.assertFalse(store.file.exists())

    def test_unclean_shutdown_wipes(self) -> None:
        store = self.store()
        store.add("a.example", "u", "p")
        store.touch()
        store.mark_unclean()
        self.assertTrue(store.was_unclean_shutdown())
        reason = store.enforce_idle_protocol(0, wipe_on_unclean=True)
        self.assertIn("некорректное завершение", reason)
        self.assertFalse(store.file.exists())

    def test_clean_shutdown_keeps_data(self) -> None:
        store = self.store()
        store.add("a.example", "u", "p")
        store.touch()
        store.mark_unclean()
        store.mark_clean()
        self.assertFalse(store.was_unclean_shutdown())
        self.assertEqual(store.enforce_idle_protocol(0, wipe_on_unclean=True), "")
        self.assertTrue(store.file.exists())

    def test_no_file_means_nothing_to_wipe(self) -> None:
        store = self.store()
        store.mark_unclean()
        self.assertEqual(store.enforce_idle_protocol(3), "")


class TestEncryptionErrors(PasswordCase):
    def test_foreign_key_cannot_read_records(self) -> None:
        store = self.store()
        store.add("a.example", "u", "p")
        other = PasswordStore(encryption=EncryptionManager(self.tmp / "other.key"))
        self.assertEqual(other.load(), [])

    def test_decrypt_raises_on_garbage(self) -> None:
        with self.assertRaises(EncryptionError):
            self.encryption.decrypt(b"not-a-token")


if __name__ == "__main__":
    unittest.main()
