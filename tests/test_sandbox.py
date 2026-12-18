"""Песочница Chromium: проверка возможностей системы и подсказки.

Тесты не запускают Qt и не требуют прав root: они подменяют subprocess и файл
sysctl. Поводом стал разбор падения с SIGTRAP на Ubuntu 26.04, где AppArmor
запрещает CAP_SYS_ADMIN внутри user-неймспейса — песочница не поднимается,
а Qt WebEngine падает без внятного сообщения.
"""

from __future__ import annotations

import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from core import sandbox


def _completed(returncode: int) -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(args=["python"], returncode=returncode, stdout=b"", stderr=b"")


class TestUsernsAvailable(unittest.TestCase):
    def test_true_when_probe_succeeds(self) -> None:
        with mock.patch.object(sandbox.subprocess, "run", return_value=_completed(0)):
            self.assertIs(sandbox.userns_available(), True)

    def test_false_when_probe_fails(self) -> None:
        with mock.patch.object(sandbox.subprocess, "run", return_value=_completed(1)):
            self.assertIs(sandbox.userns_available(), False)

    def test_none_when_probe_cannot_run(self) -> None:
        with mock.patch.object(sandbox.subprocess, "run", side_effect=OSError("нет интерпретатора")):
            self.assertIsNone(sandbox.userns_available())

    def test_non_linux_is_not_checked(self) -> None:
        with mock.patch.object(sandbox.sys, "platform", "win32"), mock.patch.object(
            sandbox.subprocess, "run", side_effect=AssertionError("не должны запускать")
        ):
            self.assertIs(sandbox.userns_available(), True)

    def test_probe_checks_capability_not_only_namespace(self) -> None:
        """Проба обязана проверять оба шага: NEWUSER и NEWNS.

        Одного CLONE_NEWUSER мало: AppArmor разрешает создать неймспейс и
        запрещает CAP_SYS_ADMIN внутри него, а Chromium нужен именно он.
        """
        self.assertIn("CLONE_NEWUSER", sandbox._PROBE.replace(str(sandbox.CLONE_NEWUSER), "CLONE_NEWUSER"))
        self.assertIn(str(sandbox.CLONE_NEWNS), sandbox._PROBE)
        self.assertIn("mount_ok", sandbox._PROBE)


class TestRestrictionDetection(unittest.TestCase):
    def test_reads_enabled_flag(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "apparmor_restrict_unprivileged_userns"
            path.write_text("1\n", encoding="utf-8")
            with mock.patch.object(sandbox, "RESTRICTION_FILE", path):
                self.assertTrue(sandbox.restriction_enabled())

    def test_disabled_flag(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "apparmor_restrict_unprivileged_userns"
            path.write_text("0\n", encoding="utf-8")
            with mock.patch.object(sandbox, "RESTRICTION_FILE", path):
                self.assertFalse(sandbox.restriction_enabled())

    def test_missing_file_is_not_restricted(self) -> None:
        with mock.patch.object(sandbox, "RESTRICTION_FILE", Path("/нет/такого/файла")):
            self.assertFalse(sandbox.restriction_enabled())


class TestDescribe(unittest.TestCase):
    def test_available_message(self) -> None:
        with mock.patch.object(sandbox, "userns_available", return_value=True):
            self.assertIn("доступны", sandbox.describe())

    def test_unavailable_message_names_apparmor(self) -> None:
        with mock.patch.object(sandbox, "userns_available", return_value=False), mock.patch.object(
            sandbox, "restriction_enabled", return_value=True
        ):
            text = sandbox.describe()
            self.assertIn("НЕДОСТУПНА", text)
            self.assertIn("AppArmor", text)


class TestAdvice(unittest.TestCase):
    def test_advice_offers_both_ways(self) -> None:
        text = sandbox.advice()
        self.assertIn("apparmor_parser", text)
        self.assertIn("--no-sandbox", text)

    def test_profile_mentions_userns_and_interpreter(self) -> None:
        profile = sandbox.apparmor_profile("/usr/bin/python3.12")
        self.assertIn("userns,", profile)
        self.assertIn("/usr/bin/python3.12", profile)
        self.assertIn("flags=(unconfined)", profile)

    def test_profile_uses_resolved_path(self) -> None:
        """AppArmor применяет профиль к реальному файлу, а не к симлинку.

        Pyenv подставляет ``bin/python3``, ядро запускает ``bin/python3.12`` —
        с неразрешённым путём профиль не подхватится и падение останется.
        """
        with TemporaryDirectory() as tmp:
            real = Path(tmp) / "python3.12"
            real.write_text("", encoding="utf-8")
            link = Path(tmp) / "python3"
            link.symlink_to(real)
            profile = sandbox.apparmor_profile(str(link))
            self.assertIn(str(real), profile)
            self.assertNotIn(f"profile ghost-browser {link} ", profile)

    def test_advice_explains_the_symptom(self) -> None:
        """Пользователь ищет по тексту ошибки — она должна быть в подсказке."""
        self.assertIn("SIGTRAP", sandbox.advice())
        self.assertIn("Ловушка трассировки", sandbox.advice())


if __name__ == "__main__":
    unittest.main()
