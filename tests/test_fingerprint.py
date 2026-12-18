"""User-Agent: согласованность с движком и запрет на «уникальные» строки.

Эти тесты появились после разбора отчёта об отпечатке: браузер на движке
Chromium представлялся то Chrome/130, то Firefox 132 — при том что две строки
из четырёх были от Firefox. Для сайта это самый заметный признак из всех:
`navigator.userAgentData`, `window.chrome` и Client Hints выдают Chromium,
а строка говорит обратное.
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

from core import paths
from core.fingerprint import (
    FALLBACK_USER_AGENT,
    FingerprintManager,
    sanitize_user_agent,
)

PROJECT_ROOT = paths.project_root()
MODULE_PATH = PROJECT_ROOT / "core" / "fingerprint.py"

#: Так выглядит настоящий User-Agent Qt WebEngine на актуальной сборке.
ENGINE_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "QtWebEngine/6.140.0 Chrome/140.0.0.0 Safari/537.36"
)


class FakeProfile:
    """Минимальная замена QWebEngineProfile: только User-Agent."""

    def __init__(self, user_agent: str) -> None:
        self._user_agent = user_agent

    def httpUserAgent(self) -> str:  # noqa: N802 - имя из Qt
        return self._user_agent

    def setHttpUserAgent(self, user_agent: str) -> None:  # noqa: N802 - имя из Qt
        self._user_agent = user_agent


class TestSanitizeUserAgent(unittest.TestCase):
    def test_removes_qt_marker_and_keeps_chrome_version(self) -> None:
        """Маркер QtWebEngine убирается, версия Chrome остаётся настоящей."""
        result = sanitize_user_agent(ENGINE_UA)
        self.assertNotIn("QtWebEngine", result)
        self.assertIn("Chrome/140.0.0.0", result)
        self.assertIn("X11; Linux x86_64", result)

    def test_is_idempotent(self) -> None:
        """Повторная обработка ничего не меняет."""
        once = sanitize_user_agent(ENGINE_UA)
        self.assertEqual(sanitize_user_agent(once), once)

    def test_empty_input_gives_fallback(self) -> None:
        """Пустая строка не превращается в пустой User-Agent."""
        self.assertEqual(sanitize_user_agent(""), FALLBACK_USER_AGENT)
        self.assertEqual(sanitize_user_agent(None), FALLBACK_USER_AGENT)
        self.assertNotIn("QtWebEngine", FALLBACK_USER_AGENT)

    def test_keeps_firefox_out(self) -> None:
        """Функция не превращает строку в Firefox-подобную."""
        result = sanitize_user_agent(ENGINE_UA)
        self.assertNotIn("Firefox", result)
        self.assertNotIn("Gecko/20100101", result)


class TestFingerprintManager(unittest.TestCase):
    def test_apply_sets_sanitized_engine_user_agent(self) -> None:
        """apply() берёт строку движка и убирает из неё маркер."""
        profile = FakeProfile(ENGINE_UA)
        result = FingerprintManager().apply(profile)
        self.assertEqual(result, sanitize_user_agent(ENGINE_UA))
        self.assertEqual(profile.httpUserAgent(), result)

    def test_apply_honours_explicit_user_agent(self) -> None:
        """Явно переданную строку метод не переписывает."""
        profile = FakeProfile(ENGINE_UA)
        explicit = "Mozilla/5.0 (X11; Linux x86_64) Chrome/140.0.0.0 Safari/537.36"
        self.assertEqual(FingerprintManager().apply(profile, explicit), explicit)
        self.assertEqual(profile.httpUserAgent(), explicit)

    def test_same_user_agent_for_everyone(self) -> None:
        """Два разных профиля с одним движком получают одинаковую строку.

        Раньше строка выбиралась случайно, и каждый пользователь был уникален
        сам по себе — это противоположность цели.
        """
        first = FingerprintManager().apply(FakeProfile(ENGINE_UA))
        second = FingerprintManager().apply(FakeProfile(ENGINE_UA))
        self.assertEqual(first, second)


class TestNoFirefoxUserAgents(unittest.TestCase):
    """Страж: в модуле не должно быть строк, выдающих себя за Firefox."""

    def _string_constants(self) -> list[str]:
        tree = ast.parse(MODULE_PATH.read_text(encoding="utf-8"))
        return [
            node.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        ]

    def test_no_firefox_user_agent_strings(self) -> None:
        ua_like = [text for text in self._string_constants() if "Mozilla/5.0" in text]
        offenders = [
            text
            for text in ua_like
            if "Firefox" in text or "Gecko/20100101" in text
        ]
        self.assertEqual(
            offenders,
            [],
            "движок — Chromium: строка Firefox делает нас заметнее, а не скрытнее",
        )

    def test_no_random_user_agent(self) -> None:
        """Случайный выбор User-Agent не должен вернуться."""
        source = MODULE_PATH.read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = {
            alias.name.split(".")[0]
            for node in ast.walk(tree)
            if isinstance(node, (ast.Import, ast.ImportFrom))
            for alias in node.names
        }
        self.assertNotIn("random", imported, "UA не должен выбираться случайно")
        self.assertNotIn("random_user_agent", source)


if __name__ == "__main__":
    unittest.main()
