"""Настройки, шифрование и история: права доступа и честность заявлений."""

from __future__ import annotations

import json
import os
import stat
import tempfile
import unittest
from pathlib import Path

from core import paths
from core.encryption import EncryptionManager
from core.ghost_mode import GhostMode
from core.history import HistoryStore
from core.settings import DEFAULTS, SettingsManager
from tests.support import IsolatedHome


class IsolatedCase(unittest.TestCase):
    """Базовый класс: временный HOME, ничего не трогаем в реальной системе."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self._home = IsolatedHome(self.tmp)
        self._home.__enter__()
        paths.ensure_app_dirs()

    def tearDown(self) -> None:
        self._home.__exit__(None, None, None)
        self._tmp.cleanup()

    @staticmethod
    def mode_of(path: Path) -> int:
        return stat.S_IMODE(path.stat().st_mode)


class TestEncryption(IsolatedCase):
    def test_key_file_is_owner_only(self) -> None:
        EncryptionManager()
        self.assertEqual(self.mode_of(paths.key_file()), 0o600)

    def test_key_file_is_inside_config_dir(self) -> None:
        manager = EncryptionManager()
        self.assertEqual(manager.key_file, paths.key_file())
        self.assertIn(paths.config_dir(), manager.key_file.parents)

    def test_roundtrip(self) -> None:
        manager = EncryptionManager()
        token = manager.encrypt("секрет")
        self.assertNotIn(b"\xd1\x81\xd0\xb5\xd0\xba\xd1\x80\xd0\xb5\xd1\x82", token)
        self.assertEqual(manager.decrypt(token), "секрет")

    def test_key_persists_between_instances(self) -> None:
        first = EncryptionManager()
        token = first.encrypt("данные")
        second = EncryptionManager()
        self.assertEqual(second.decrypt(token), "данные")


class TestHistory(IsolatedCase):
    def test_history_is_encrypted_on_disk(self) -> None:
        store = HistoryStore()
        store.add("https://example.com/secret-page?token=abc", "Заголовок")
        self.assertTrue(store.exists())
        self.assertTrue(
            store.is_encrypted_on_disk(),
            "в файле истории виден открытый URL",
        )
        raw = store.file.read_bytes()
        self.assertNotIn(b"example.com", raw)
        self.assertNotIn(b"token=abc", raw)

    def test_history_file_mode(self) -> None:
        store = HistoryStore()
        store.add("https://example.com", "t")
        self.assertEqual(self.mode_of(store.file), 0o600)

    def test_roundtrip_and_count(self) -> None:
        store = HistoryStore()
        store.add("https://a.example", "A")
        store.add("https://b.example", "B")
        records = store.all()
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0]["url"], "https://a.example")
        self.assertEqual(store.count(), 2)

    def test_clear_removes_file(self) -> None:
        store = HistoryStore()
        store.add("https://a.example", "A")
        self.assertTrue(store.clear())
        self.assertFalse(store.exists())

    def test_corrupted_line_is_skipped(self) -> None:
        store = HistoryStore()
        store.add("https://a.example", "A")
        with open(store.file, "ab") as handle:
            handle.write("это не токен Fernet\n".encode())
        self.assertEqual(len(store.all()), 1)


class TestGhostMode(IsolatedCase):
    def test_ghost_does_not_record(self) -> None:
        history = HistoryStore()
        ghost = GhostMode(history, active=True)
        self.assertFalse(ghost.record_visit("https://secret.example", "S"))
        self.assertEqual(history.count(), 0)

    def test_disabled_mode_records(self) -> None:
        history = HistoryStore()
        ghost = GhostMode(history, active=False)
        self.assertTrue(ghost.record_visit("https://visible.example", "V"))
        self.assertEqual(history.count(), 1)

    def test_enable_wipes_existing_history(self) -> None:
        history = HistoryStore()
        ghost = GhostMode(history, active=False)
        ghost.record_visit("https://a.example", "A")
        self.assertEqual(history.count(), 1)
        ghost.enable()
        self.assertEqual(history.count(), 0)
        self.assertTrue(ghost.is_active())

    def test_toggle_returns_new_state(self) -> None:
        ghost = GhostMode(HistoryStore(), active=True)
        self.assertFalse(ghost.toggle())
        self.assertTrue(ghost.toggle())

    def test_status_text_mentions_history(self) -> None:
        ghost = GhostMode(HistoryStore(), active=False)
        self.assertIn("история", ghost.status_text())


class TestSettings(IsolatedCase):
    def test_defaults_are_safe(self) -> None:
        """Работа без Tor по умолчанию запрещена (fail-closed)."""
        self.assertFalse(DEFAULTS["allow_clearnet"])
        self.assertTrue(DEFAULTS["auto_clear"])
        self.assertTrue(DEFAULTS["ghost_mode"])
        self.assertFalse(DEFAULTS["canvas_disabled"])

    def test_roundtrip(self) -> None:
        settings = SettingsManager()
        settings.set("allow_clearnet", True)
        reloaded = SettingsManager()
        self.assertTrue(reloaded.get("allow_clearnet"))

    def test_file_is_owner_only(self) -> None:
        settings = SettingsManager()
        settings.set("ghost_mode", False)
        self.assertEqual(self.mode_of(settings.file), 0o600)

    def test_corrupted_file_falls_back_to_defaults(self) -> None:
        settings = SettingsManager()
        settings.file.parent.mkdir(parents=True, exist_ok=True)
        settings.file.write_text("{ это не JSON", encoding="utf-8")
        recovered = SettingsManager()
        self.assertEqual(recovered.get("allow_clearnet"), False)
        self.assertEqual(recovered.get("ghost_mode"), True)

    def test_unknown_keys_are_preserved(self) -> None:
        settings = SettingsManager()
        settings.file.parent.mkdir(parents=True, exist_ok=True)
        settings.file.write_text(json.dumps({"custom": 42}), encoding="utf-8")
        self.assertEqual(SettingsManager().get("custom"), 42)

    def test_save_is_atomic(self) -> None:
        """После сохранения в каталоге не остаётся временных файлов."""
        settings = SettingsManager()
        settings.set("ghost_mode", False)
        leftovers = [
            item.name
            for item in paths.config_dir().iterdir()
            if item.name.startswith(".settings-")
        ]
        self.assertEqual(leftovers, [])


if __name__ == "__main__":
    unittest.main()
