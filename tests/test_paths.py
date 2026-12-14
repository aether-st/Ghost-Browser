"""Пути приложения: XDG, права, наличие ресурсов."""

from __future__ import annotations

import os
import stat
import tempfile
import unittest
from pathlib import Path

from core import paths
from tests.support import IsolatedHome


class TestPaths(unittest.TestCase):
    def test_dirs_follow_home(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, IsolatedHome(Path(tmp)):
            home = Path(tmp)
            self.assertEqual(paths.data_dir(), home / ".local/share" / paths.APP_DIRNAME)
            self.assertEqual(paths.config_dir(), home / ".config" / paths.APP_DIRNAME)
            self.assertEqual(paths.cache_dir(), home / ".cache" / paths.APP_DIRNAME)
            self.assertEqual(paths.state_dir(), home / ".local/state" / paths.APP_DIRNAME)

    def test_xdg_env_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, IsolatedHome(Path(tmp)):
            custom = Path(tmp) / "custom-cache"
            os.environ["XDG_CACHE_HOME"] = str(custom)
            self.assertEqual(paths.cache_dir(), custom / paths.APP_DIRNAME)

    def test_ensure_private_dir_sets_mode_0700(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, IsolatedHome(Path(tmp)):
            created = paths.ensure_private_dir(paths.cache_dir())
            mode = stat.S_IMODE(created.stat().st_mode)
            self.assertEqual(mode, 0o700, f"права {oct(mode)} вместо 0o700")

    def test_ensure_app_dirs_creates_all(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, IsolatedHome(Path(tmp)):
            paths.ensure_app_dirs()
            for directory in paths.app_owned_dirs():
                self.assertTrue(directory.is_dir(), f"{directory} не создан")

    def test_app_owned_dirs_are_inside_xdg_roots(self) -> None:
        """Каждый «свой» каталог лежит внутри соответствующего корня XDG."""
        with tempfile.TemporaryDirectory() as tmp, IsolatedHome(Path(tmp)):
            roots = paths.xdg_roots()
            for owned in paths.app_owned_dirs():
                self.assertTrue(
                    any(root in owned.parents for root in roots),
                    f"{owned} не внутри ни одного XDG-корня {roots}",
                )


class TestProjectLayout(unittest.TestCase):
    def test_project_root_contains_core(self) -> None:
        self.assertTrue((paths.project_root() / "core" / "browser.py").is_file())

    def test_logo_present(self) -> None:
        """Логотип проекта лежит в assets/ (он подставляется в интерфейс)."""
        from ui import assets

        self.assertIsNotNone(assets.logo_file(), "assets/logo.png не найден")

    def test_logo_art_present(self) -> None:
        from ui import assets

        self.assertIsNotNone(assets.logo_art_file(), "assets/logo-art.png не найден")

    def test_icons_generated(self) -> None:
        from ui import assets

        self.assertIsNotNone(
            assets.icon_file(),
            "иконки нет — запустите python scripts/make_icons.py",
        )


if __name__ == "__main__":
    unittest.main()
