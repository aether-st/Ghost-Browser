"""Протокол автосмёртки следов (``core/autowipe.py``).

Тестов на этот модуль не было, хотя он стирает данные пользователя —
ошибка здесь означает либо потерю паролей, либо несостоявшуюся очистку.
"""

from __future__ import annotations

import os
import stat
import tempfile
import time
import unittest
from pathlib import Path

from core import autowipe, paths
from core.encryption import EncryptionManager
from tests.support import IsolatedHome


class AutowipeCase(unittest.TestCase):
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

    @staticmethod
    def mode_of(path: Path) -> int:
        return stat.S_IMODE(path.stat().st_mode)

    def make_traces(self) -> dict[str, Path]:
        """Создать все виды следов, которые должен убрать протокол."""
        traces: dict[str, Path] = {}

        traces["passwords"] = Path(paths.passwords_file())
        traces["passwords"].parent.mkdir(parents=True, exist_ok=True)
        traces["passwords"].write_bytes(b"encrypted-passwords")

        traces["history"] = Path(paths.history_file())
        traces["history"].write_bytes(b"encrypted-history")

        traces["cache"] = Path(paths.cache_dir()) / "junk.bin"
        traces["cache"].parent.mkdir(parents=True, exist_ok=True)
        traces["cache"].write_bytes(b"cache")

        return traces

    def age_heartbeat(self, seconds: float) -> None:
        autowipe.heartbeat()
        stamp = time.time() - seconds
        os.utime(paths.state_dir() / "heartbeat", (stamp, stamp))


class TestHeartbeat(AutowipeCase):
    def test_heartbeat_creates_owner_only_file(self) -> None:
        autowipe.heartbeat()
        beat = paths.state_dir() / "heartbeat"
        self.assertTrue(beat.exists())
        self.assertEqual(self.mode_of(beat), 0o600)

    def test_last_launch_none_without_heartbeat(self) -> None:
        self.assertIsNone(autowipe.last_launch_ts())

    def test_last_launch_is_recent_after_heartbeat(self) -> None:
        autowipe.heartbeat()
        gap = autowipe.last_launch_ts()
        self.assertIsNotNone(gap)
        self.assertLess(gap, 5)

    def test_old_heartbeat_reports_big_gap(self) -> None:
        self.age_heartbeat(10 * 86400)
        gap = autowipe.last_launch_ts()
        self.assertGreater(gap, 9 * 86400)


class TestScrubEverything(AutowipeCase):
    def test_removes_passwords_and_history(self) -> None:
        traces = self.make_traces()
        removed = autowipe.scrub_everything(encryption=self.encryption)
        self.assertFalse(traces["passwords"].exists())
        self.assertFalse(traces["history"].exists())
        self.assertTrue(any("passwords" in item for item in removed))
        self.assertTrue(any("history" in item for item in removed))

    def test_removes_cache_directory(self) -> None:
        traces = self.make_traces()
        autowipe.scrub_everything(encryption=self.encryption)
        self.assertFalse(traces["cache"].exists())
        self.assertFalse(paths.cache_dir().exists())

    def test_rotates_key(self) -> None:
        self.make_traces()
        before = self.encryption.key
        removed = autowipe.scrub_everything(encryption=self.encryption)
        self.assertIn("key(rotated)", removed)
        self.assertNotEqual(before, self.encryption.key)

    def test_updates_heartbeat(self) -> None:
        self.make_traces()
        autowipe.scrub_everything(encryption=self.encryption)
        self.assertTrue((paths.state_dir() / "heartbeat").exists())

    def test_never_touches_foreign_files(self) -> None:
        """Главная проверка безопасности: чужое остаётся на месте."""
        foreign = self.tmp / ".cache" / "OtherApp" / "data.bin"
        foreign.parent.mkdir(parents=True, exist_ok=True)
        foreign.write_bytes("чужие данные".encode())
        also_foreign = self.tmp / "Documents" / "важное.txt"
        also_foreign.parent.mkdir(parents=True, exist_ok=True)
        also_foreign.write_text("не удалять", encoding="utf-8")

        self.make_traces()
        autowipe.scrub_everything(encryption=self.encryption)

        self.assertTrue(foreign.exists(), "чужой кэш удалён")
        self.assertTrue(also_foreign.exists(), "чужой документ удалён")

    def test_works_without_encryption_and_without_files(self) -> None:
        removed = autowipe.scrub_everything(encryption=None)
        self.assertIsInstance(removed, list)
        self.assertNotIn("key(rotated)", removed)

    def test_is_idempotent(self) -> None:
        self.make_traces()
        autowipe.scrub_everything(encryption=self.encryption)
        autowipe.scrub_everything(encryption=self.encryption)  # не должно падать


class TestIdleScrub(AutowipeCase):
    def test_disabled_leaves_everything(self) -> None:
        traces = self.make_traces()
        self.age_heartbeat(30 * 86400)
        self.assertEqual(autowipe.enforce_idle_scrub(0, wipe_on_unclean=False), "")
        self.assertTrue(traces["passwords"].exists())

    def test_recent_launch_keeps_data(self) -> None:
        traces = self.make_traces()
        autowipe.heartbeat()
        self.assertEqual(autowipe.enforce_idle_scrub(3, wipe_on_unclean=False), "")
        self.assertTrue(traces["passwords"].exists())

    def test_stale_launch_wipes(self) -> None:
        traces = self.make_traces()
        self.age_heartbeat(10 * 86400)
        reason = autowipe.enforce_idle_scrub(
            3, wipe_on_unclean=False, encryption=self.encryption
        )
        self.assertIn("нет запусков", reason)
        self.assertFalse(traces["passwords"].exists())

    def test_unclean_session_wipes(self) -> None:
        traces = self.make_traces()
        autowipe.heartbeat()
        autowipe.mark_session_open()
        reason = autowipe.enforce_idle_scrub(
            0, wipe_on_unclean=True, encryption=self.encryption
        )
        self.assertIn("некорректное завершение", reason)
        self.assertFalse(traces["passwords"].exists())

    def test_session_flag_lifecycle(self) -> None:
        flag = autowipe._unclean_flag()
        autowipe.mark_session_open()
        self.assertTrue(flag.exists())
        self.assertEqual(self.mode_of(flag), 0o600)
        autowipe.mark_session_closed()
        self.assertFalse(flag.exists())
        # Повторное снятие не должно падать.
        autowipe.mark_session_closed()

    def test_clean_session_keeps_data(self) -> None:
        traces = self.make_traces()
        autowipe.heartbeat()
        autowipe.mark_session_open()
        autowipe.mark_session_closed()
        reason = autowipe.enforce_idle_scrub(
            0, wipe_on_unclean=True, encryption=self.encryption
        )
        self.assertEqual(reason, "")
        self.assertTrue(traces["passwords"].exists())


if __name__ == "__main__":
    unittest.main()
