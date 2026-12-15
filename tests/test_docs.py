"""Документация: наличие файлов и работающие внутренние ссылки.

Документация без проверки ссылок гниёт первой: файл переименовали — и половина
ссылок ведёт в никуда. Этот тест ловит такое сразу.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from core import paths

PROJECT_ROOT = paths.project_root()

#: Документы, которые обязаны существовать: на них ссылается README и Play.
REQUIRED_DOCS = (
    "README.md",
    "CHANGELOG.md",
    "docs/README.md",
    "docs/ARCHITECTURE.md",
    "docs/SECURITY.md",
    "docs/LIMITATIONS.md",
    "docs/KNOWN_ISSUES.md",
    "docs/USAGE.md",
    "docs/TESTING.md",
    "docs/RELEASE.md",
    "docs/ANDROID.md",
    "docs/PLAY_STORE.md",
    "docs/PRIVACY.md",
    "android/README.md",
    "tor/README.md",
)

#: Ссылки на внешние адреса и якоря не проверяем.
_EXTERNAL = ("http://", "https://", "mailto:", "#")
_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")


def markdown_files() -> list[Path]:
    """Все markdown-файлы проекта, кроме служебных каталогов."""
    skipped = {".venv", "legacy", "__pycache__", ".git", "node_modules", "build"}
    found: list[Path] = []
    for path in PROJECT_ROOT.rglob("*.md"):
        if skipped.intersection(path.parts):
            continue
        found.append(path)
    return sorted(found)


def broken_links(path: Path) -> list[str]:
    """Относительные ссылки, которые никуда не ведут."""
    text = path.read_text(encoding="utf-8")
    problems: list[str] = []
    for raw_target in _LINK_RE.findall(text):
        target = raw_target.strip()
        if not target or target.startswith(_EXTERNAL):
            continue
        target = target.split("#", 1)[0]  # отбрасываем якорь
        if not target:
            continue
        resolved = (path.parent / target).resolve()
        if not resolved.exists():
            problems.append(f"{path.relative_to(PROJECT_ROOT)} → {raw_target}")
    return problems


class TestDocsPresent(unittest.TestCase):
    def test_required_documents_exist(self) -> None:
        missing = [
            name for name in REQUIRED_DOCS if not (PROJECT_ROOT / name).is_file()
        ]
        self.assertEqual(missing, [], f"нет документов: {missing}")

    def test_docs_are_not_empty(self) -> None:
        """Пустой файл формально существует, но бесполезен."""
        for name in REQUIRED_DOCS:
            with self.subTest(doc=name):
                text = (PROJECT_ROOT / name).read_text(encoding="utf-8")
                self.assertGreater(len(text.strip()), 500, f"{name} подозрительно пуст")

    def test_every_doc_has_title(self) -> None:
        """Заголовок должен быть в начале файла.

        README начинается с картинки-логотипа, поэтому проверяем первые
        строки, а не буквально первую.
        """
        for name in REQUIRED_DOCS:
            with self.subTest(doc=name):
                lines = [
                    line.strip()
                    for line in (PROJECT_ROOT / name).read_text(encoding="utf-8").splitlines()
                    if line.strip()
                ]
                self.assertTrue(lines, f"{name} пуст")
                self.assertTrue(
                    any(line.startswith("#") for line in lines[:10]),
                    f"{name}: заголовка нет в первых строках",
                )


class TestDocLinks(unittest.TestCase):
    def test_internal_links_resolve(self) -> None:
        problems: list[str] = []
        for path in markdown_files():
            problems.extend(broken_links(path))
        self.assertEqual(problems, [], "битые ссылки в документации:\n" + "\n".join(problems))


class TestKeyStatements(unittest.TestCase):
    """Ключевые честные формулировки не должны исчезнуть из документации."""

    def read(self, name: str) -> str:
        return (PROJECT_ROOT / name).read_text(encoding="utf-8")

    def test_limitations_says_not_90_percent(self) -> None:
        text = self.read("docs/LIMITATIONS.md")
        self.assertIn("90%", text)
        self.assertIn("Tor Browser", text)

    def test_readme_warns_about_fingerprinting(self) -> None:
        text = self.read("README.md").lower()
        self.assertIn("fingerprint", text)
        self.assertIn("tor browser", text)

    def test_known_issues_lists_unverified_android_tor(self) -> None:
        text = self.read("docs/KNOWN_ISSUES.md")
        self.assertIn("Orbot", text)
        self.assertIn("эмулятор", text)

    def test_privacy_policy_mentions_no_data_collection(self) -> None:
        text = self.read("docs/PRIVACY.md")
        self.assertIn("не собирает", text)

    def test_play_store_doc_covers_required_items(self) -> None:
        text = self.read("docs/PLAY_STORE.md")
        for marker in ("Data safety", "target", "AAB", "подпис", "политик"):
            with self.subTest(marker=marker):
                self.assertIn(marker.lower(), text.lower())


if __name__ == "__main__":
    unittest.main()
