"""Защита от повторения истории с удалением ``~/.cache``.

Это самый важный набор тестов в проекте: раньше ``clear_all()`` вызывал
``shutil.rmtree(os.path.expanduser("~/.cache"))`` и удалял кэш всей системы
при каждом закрытии окна.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from core import paths
from core.privacy import PrivacyManager, UnsafeDeleteError, is_safe_to_delete, remove_tree
from tests.support import IsolatedHome


class TestSafeToDelete(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self._home = IsolatedHome(self.tmp)
        self._home.__enter__()

    def tearDown(self) -> None:
        self._home.__exit__(None, None, None)
        self._tmp.cleanup()

    def test_rejects_xdg_roots_and_home(self) -> None:
        """Базовые каталоги XDG, домашний каталог и корень — запрещены."""
        forbidden = [
            Path("/"),
            self.tmp,
            self.tmp / ".cache",
            self.tmp / ".config",
            self.tmp / ".local",
            self.tmp / ".local" / "share",
            self.tmp / ".local" / "state",
        ]
        for candidate in forbidden:
            with self.subTest(candidate=str(candidate)):
                self.assertFalse(
                    is_safe_to_delete(candidate),
                    f"{candidate} НЕ должен считаться безопасным для удаления",
                )

    def test_rejects_dotted_and_relative_shortcuts(self) -> None:
        """``~/.cache`` в любом написании тоже запрещён."""
        self.assertFalse(is_safe_to_delete(self.tmp / ".cache" / ".." / ".cache"))
        self.assertFalse(is_safe_to_delete(str(self.tmp / ".cache" / "..")))

    def test_accepts_own_dirs(self) -> None:
        paths.ensure_app_dirs()
        for owned in paths.app_owned_dirs():
            with self.subTest(owned=str(owned)):
                self.assertTrue(is_safe_to_delete(owned))

    def test_accepts_files_inside_own_cache(self) -> None:
        paths.ensure_app_dirs()
        nested = paths.cache_dir() / "QtWebEngine" / "Cache"
        nested.mkdir(parents=True, exist_ok=True)
        self.assertTrue(is_safe_to_delete(nested))

    def test_rejects_symlink_pointing_outside(self) -> None:
        """Симлинк из своего каталога наружу не должен давать право на удаление."""
        paths.ensure_app_dirs()
        victim = self.tmp / "victim"
        victim.mkdir()
        link = paths.cache_dir() / "sneaky"
        link.symlink_to(victim)
        self.assertFalse(is_safe_to_delete(link))
        self.assertTrue(victim.exists())


class TestRemoveTree(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self._home = IsolatedHome(self.tmp)
        self._home.__enter__()
        paths.ensure_app_dirs()

    def tearDown(self) -> None:
        self._home.__exit__(None, None, None)
        self._tmp.cleanup()

    def test_removes_own_cache(self) -> None:
        marker = paths.cache_dir() / "junk.txt"
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("x", encoding="utf-8")
        self.assertTrue(remove_tree(paths.cache_dir()))
        self.assertFalse(paths.cache_dir().exists())
        self.assertTrue(self.tmp.exists())

    def test_raises_on_foreign_path(self) -> None:
        with self.assertRaises(UnsafeDeleteError):
            remove_tree(self.tmp / ".cache")

    def test_foreign_path_is_untouched(self) -> None:
        """Ключевой регресс-тест: системный кэш обязан остаться на месте."""
        system_cache = self.tmp / ".cache"
        sentinel = system_cache / "важные-данные.txt"
        sentinel.parent.mkdir(parents=True, exist_ok=True)
        sentinel.write_text("не удалять", encoding="utf-8")

        with self.assertRaises(UnsafeDeleteError):
            remove_tree(system_cache)

        self.assertTrue(sentinel.exists(), "системный кэш был удалён!")


class TestPrivacyManager(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self._home = IsolatedHome(self.tmp)
        self._home.__enter__()
        paths.ensure_app_dirs()

    def tearDown(self) -> None:
        self._home.__exit__(None, None, None)
        self._tmp.cleanup()

    def test_disk_targets_are_all_safe(self) -> None:
        for target in PrivacyManager().disk_targets():
            with self.subTest(target=str(target)):
                self.assertTrue(is_safe_to_delete(target))

    def test_disk_targets_never_include_foreign_dirs(self) -> None:
        targets = {str(t) for t in PrivacyManager().disk_targets()}
        for foreign in (self.tmp / ".cache", self.tmp, self.tmp / ".config"):
            self.assertNotIn(str(foreign), targets)

    def test_clear_all_keeps_foreign_data(self) -> None:
        """Полная очистка не должна трогать чужие данные рядом."""
        foreign_file = self.tmp / ".cache" / "Google" / "cache.bin"
        foreign_file.parent.mkdir(parents=True, exist_ok=True)
        foreign_file.write_bytes("чужой кэш".encode())

        own_file = paths.cache_dir() / "own.bin"
        own_file.parent.mkdir(parents=True, exist_ok=True)
        own_file.write_bytes("наш кэш".encode())

        PrivacyManager().clear_all()

        self.assertTrue(foreign_file.exists(), "чужой кэш удалён!")
        self.assertFalse(own_file.exists(), "свой кэш не был удалён")

    def test_summary_lists_own_dirs_only(self) -> None:
        summary = PrivacyManager().summary()
        self.assertIn(str(paths.cache_dir()), summary)
        self.assertIn("Не трогаются", summary)


if __name__ == "__main__":
    unittest.main()
