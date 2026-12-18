"""Статические проверки исходников.

Эти тесты не запускают код, а читают его: они не дают вернуться к трём
конкретным проблемам исходной версии — удалению системного кэша,
запуску Windows-бинарника Tor и захардкоженному «Tor включён».
"""

from __future__ import annotations

import ast
import re
import unittest
from pathlib import Path

from core import paths
from tests.support import strip_docstrings

PROJECT_ROOT = paths.project_root()

#: Каталоги, которые не анализируем.
SKIPPED_PARTS = {".venv", "legacy", "__pycache__", ".git", "assets"}


def project_sources(*subdirs: str) -> list[Path]:
    """Все .py файлы проекта внутри указанных подкаталогов."""
    found: list[Path] = []
    targets = [PROJECT_ROOT / sub for sub in subdirs] if subdirs else [PROJECT_ROOT]
    for target in targets:
        if target.is_file() and target.suffix == ".py":
            found.append(target)
            continue
        for path in target.rglob("*.py"):
            if SKIPPED_PARTS.intersection(path.parts):
                continue
            found.append(path)
    return sorted(set(found))


def strip_docstrings(text: str) -> str:
    """Убрать тройные кавычки, чтобы комментарии-описания не считались кодом."""
    return re.sub(r'""".*?"""', "", text, flags=re.S)


class TestNoDangerousDeletion(unittest.TestCase):
    def test_rmtree_only_in_privacy_module(self) -> None:
        """``shutil.rmtree`` разрешён только в core/privacy.py."""
        offenders: list[str] = []
        for path in project_sources("core", "ui", "main.py"):
            text = strip_docstrings(path.read_text(encoding="utf-8"))
            if "rmtree(" in text and path.name != "privacy.py":
                offenders.append(str(path.relative_to(PROJECT_ROOT)))
        self.assertEqual(offenders, [], f"rmtree найден вне privacy.py: {offenders}")

    def test_rmtree_is_guarded(self) -> None:
        """Единственный вызов rmtree должен идти после проверки безопасности."""
        text = strip_docstrings(
            (PROJECT_ROOT / "core" / "privacy.py").read_text(encoding="utf-8")
        )
        calls = [m.start() for m in re.finditer(r"shutil\.rmtree\(", text)]
        self.assertEqual(len(calls), 1, "ожидался ровно один вызов shutil.rmtree")
        guard = text.find("if not is_safe_to_delete(target)")
        self.assertGreater(guard, -1, "проверка is_safe_to_delete не найдена")
        self.assertLess(guard, calls[0], "rmtree вызывается до проверки безопасности")

    def test_no_home_cache_tilde_expansion_target(self) -> None:
        """Запрещённый шаблон ``expanduser('~/.cache')`` не должен вернуться."""
        pattern = re.compile(r"expanduser\(\s*[\"']~(?:/\.(?:cache|config))?[\"']\s*\)")
        for path in project_sources("core", "ui", "main.py"):
            code = strip_docstrings(path.read_text(encoding="utf-8"))
            match = pattern.search(code)
            self.assertIsNone(
                match,
                f"{path.relative_to(PROJECT_ROOT)}: опасный путь в коде: "
                f"{match.group(0) if match else ''}",
            )


class TestNoWindowsTor(unittest.TestCase):
    def test_no_windows_tor_download(self) -> None:
        """Никаких tor-win32, tor.exe и автоскачивания архивов Tor."""
        for path in project_sources("core", "ui", "main.py"):
            text = path.read_text(encoding="utf-8")
            for marker in ("tor-win32", "archive.torproject.org"):
                self.assertNotIn(
                    marker,
                    text,
                    f"{path.relative_to(PROJECT_ROOT)}: найден Windows-след {marker}",
                )
            # tor.exe упоминается в докстроке как описание старого бага —
            # в исполняемом коде его быть не должно.
            self.assertNotIn(
                "tor.exe",
                strip_docstrings(text),
                f"{path.relative_to(PROJECT_ROOT)}: tor.exe в исполняемом коде",
            )

    def test_tor_exe_is_explicitly_rejected(self) -> None:
        text = (PROJECT_ROOT / "core" / "tor_manager.py").read_text(encoding="utf-8")
        self.assertIn('.exe', text)

    def test_no_win32com_or_TEMP_env(self) -> None:
        """``os.environ['TEMP']`` — тоже Windows-наследие (KeyError на Linux)."""
        for path in project_sources("core", "ui", "main.py"):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("['TEMP']", text)
            self.assertNotIn('["TEMP"]', text)


class TestHonestStatus(unittest.TestCase):
    def test_no_hardcoded_tor_enabled(self) -> None:
        """Строка «Tor включён» больше не должна быть захардкожена."""
        for path in project_sources("core", "ui"):
            text = strip_docstrings(path.read_text(encoding="utf-8"))
            self.assertNotIn(
                "Tor включён",
                text,
                f"{path.relative_to(PROJECT_ROOT)}: статус Tor снова захардкожен",
            )

    def test_status_comes_from_tor_status(self) -> None:
        """Статус должен строиться из TorStatus, а не из строковой константы."""
        text = (PROJECT_ROOT / "core" / "browser.py").read_text(encoding="utf-8")
        self.assertIn("self.tor_status", text)
        self.assertIn(".label()", text)
        self.assertIn("status_panel.set_text", text)

    def test_webrtc_is_hardened(self) -> None:
        fingerprint = (PROJECT_ROOT / "core" / "fingerprint.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("RTCPeerConnection", fingerprint)
        browser = (PROJECT_ROOT / "core" / "browser.py").read_text(encoding="utf-8")
        self.assertIn("webrtc_hardening_script", browser)

    def test_fake_webrtc_check_is_gone(self) -> None:
        """Прежняя «проверка WebRTC» всегда возвращала leak=False — это фикция."""
        for path in project_sources("core"):
            text = strip_docstrings(path.read_text(encoding="utf-8"))
            self.assertNotIn("check_webrtc", text)
            self.assertNotIn('"leak": False', text)


class TestSandboxKeptOn(unittest.TestCase):
    def test_sandbox_is_not_disabled_by_code(self) -> None:
        """Qt считает наличие переменной и гасит песочницу даже при значении «0».

        Этот тест появился после реальной ошибки: строка
        ``os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "0")`` выключала
        песочницу Chromium (в логе — «Sandboxing disabled by user»).
        """
        pattern = re.compile(
            r"""os\.environ(?:\.setdefault\(|\[)\s*["']QTWEBENGINE_DISABLE_SANDBOX"""
        )
        for path in project_sources("core", "ui", "main.py", "scripts"):
            text = path.read_text(encoding="utf-8")
            match = pattern.search(text)
            self.assertIsNone(
                match,
                f"{path.relative_to(PROJECT_ROOT)}: песочница Chromium отключается кодом",
            )


class TestSingleEntryPoint(unittest.TestCase):
    def test_only_main_entry_point(self) -> None:
        """В корне остался один запускаемый файл."""
        root_py = sorted(
            path.name
            for path in PROJECT_ROOT.glob("*.py")
            if not path.name.startswith("_")
        )
        self.assertEqual(root_py, ["main.py"], f"лишние точки входа: {root_py}")

    def test_legacy_files_are_parked(self) -> None:
        legacy = PROJECT_ROOT / "legacy"
        if not legacy.is_dir():
            self.skipTest("legacy/ отсутствует")
        names = {path.name for path in legacy.glob("*.py")}
        self.assertTrue(names <= {"real_browser.py", "my_browser.py", "ghost_browser_webview.py"})

    def test_requirements_match_stack(self) -> None:
        """requirements.txt должен ставить PySide6, а не PyQt5."""
        text = (PROJECT_ROOT / "requirements.txt").read_text(encoding="utf-8")
        requirements = [
            line.strip()
            for line in text.splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        joined = " ".join(requirements)
        self.assertIn("PySide6", joined)
        self.assertNotIn("PyQt5", joined)
        self.assertNotIn("PyQtWebEngine", joined)

    def test_ui_init_is_not_broken_fragment(self) -> None:
        """В ui/__init__.py раньше лежал обрывок конструктора."""
        text = strip_docstrings(
            (PROJECT_ROOT / "ui" / "__init__.py").read_text(encoding="utf-8")
        )
        self.assertNotIn("def __init__(self)", text)


if __name__ == "__main__":
    unittest.main()

class Qt6PageViewGuard(unittest.TestCase):
    """В Qt6 у ``QWebEnginePage`` нет метода ``view()`` — он был только в Qt5.

    Хук ``acceptNavigationRequest`` вызывал ``self.view()`` и падал с
    ``AttributeError`` прямо в обработчике навигации: ссылка не открывалась,
    а в консоль летел traceback Qt. Тест читает исходник и не даёт вернуться
    к вызову метода, которого у класса нет.
    """

    def test_ghost_web_page_defines_view(self):
        source = (PROJECT_ROOT / "core" / "browser.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        page = next(
            (
                node
                for node in tree.body
                if isinstance(node, ast.ClassDef) and node.name == "GhostWebPage"
            ),
            None,
        )
        self.assertIsNotNone(page, "класс GhostWebPage не найден в core/browser.py")
        assert page is not None

        methods = {node.name for node in page.body if isinstance(node, ast.FunctionDef)}
        calls_self_view = [
            node
            for node in ast.walk(page)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "view"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "self"
        ]

        if calls_self_view:
            self.assertIn(
                "view",
                methods,
                "GhostWebPage вызывает self.view(), но не определяет его: "
                "в Qt6 у QWebEnginePage такого метода нет",
            )
        self.assertIn(
            "_view",
            source,
            "страница должна сама хранить ссылку на представление",
        )
