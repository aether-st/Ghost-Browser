"""Версия проекта: единый источник правды и согласованность с Android."""

from __future__ import annotations

import re
import unittest

from core import version
from core import paths

PROJECT_ROOT = paths.project_root()


class TestVersionModule(unittest.TestCase):
    def test_version_format(self) -> None:
        self.assertRegex(version.VERSION, r"^\d+\.\d+\.\d+$")

    def test_project_is_pre_release(self) -> None:
        """Проект сознательно помечен как pre-release (см. README)."""
        self.assertTrue(version.PRE_RELEASE)

    def test_version_string_has_label(self) -> None:
        self.assertEqual(
            version.version_string(),
            f"{version.VERSION}-{version.PRE_RELEASE_LABEL}",
        )

    def test_about_line_contains_version(self) -> None:
        self.assertIn(version.version_string(), version.about_line())
        self.assertIn("Ghost Browser", version.about_line())

    def test_package_version_matches(self) -> None:
        import core

        self.assertEqual(core.__version__, version.version_string())

    def test_notice_mentions_pre_release(self) -> None:
        self.assertIn("PRE-RELEASE", version.PRE_RELEASE_NOTICE)


class TestSingleSourceOfTruth(unittest.TestCase):
    def test_main_does_not_redefine_version(self) -> None:
        """Версия должна браться из core.version, а не дублироваться."""
        text = (PROJECT_ROOT / "main.py").read_text(encoding="utf-8")
        self.assertNotRegex(text, r"^VERSION\s*=", "версия снова задана в main.py")
        self.assertIn("core.version", text)

    def test_readme_shows_pre_release_and_version(self) -> None:
        text = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn(version.VERSION, text)
        self.assertIn("PRE-RELEASE", text)

    def test_changelog_has_current_version(self) -> None:
        text = (PROJECT_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn(version.version_string(), text)

    def test_docs_mention_pre_release(self) -> None:
        docs_dir = PROJECT_ROOT / "docs"
        for name in ("README.md", "KNOWN_ISSUES.md", "RELEASE.md", "ANDROID.md"):
            with self.subTest(doc=name):
                text = (docs_dir / name).read_text(encoding="utf-8")
                self.assertIn("pre-release", text.lower())


class TestAndroidVersionConsistency(unittest.TestCase):
    """Версия Android не должна разъезжаться с десктопной."""

    def setUp(self) -> None:
        self.gradle = (
            PROJECT_ROOT / "android" / "app" / "build.gradle.kts"
        ).read_text(encoding="utf-8")

    def test_version_name_matches(self) -> None:
        match = re.search(r'versionName\s*=\s*"([^"]+)"', self.gradle)
        self.assertIsNotNone(match, "versionName не найден")
        self.assertEqual(match.group(1), version.version_string())

    def test_version_code_matches_semver(self) -> None:
        """versionCode = major*10000 + minor*100 + patch (900 для 0.9.0)."""
        match = re.search(r"versionCode\s*=\s*(\d+)", self.gradle)
        self.assertIsNotNone(match, "versionCode не найден")
        major, minor, patch = (int(part) for part in version.VERSION.split("."))
        expected = major * 10000 + minor * 100 + patch
        self.assertEqual(int(match.group(1)), expected)


if __name__ == "__main__":
    unittest.main()
