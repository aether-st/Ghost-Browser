"""Настройки Android-сборки: требования Google Play и приватность.

Kotlin-код юнит-тестами здесь не покрыть (нужна среда Android), но конфигурацию
и текстовые инварианты проверить можно — а именно они чаще всего и ломаются:
забыли разрешение, включили cleartext, добавили аналитику.
"""

from __future__ import annotations

import re
import unittest

from core import paths

PROJECT_ROOT = paths.project_root()
ANDROID = PROJECT_ROOT / "android"
MANIFEST = ANDROID / "app" / "src" / "main" / "AndroidManifest.xml"
GRADLE = ANDROID / "app" / "build.gradle.kts"
ROOT_GRADLE = ANDROID / "build.gradle.kts"
MAIN_ACTIVITY = (
    ANDROID
    / "app"
    / "src"
    / "main"
    / "java"
    / "dev"
    / "aetherst"
    / "ghostbrowser"
    / "MainActivity.kt"
)
ORBOT_KT = MAIN_ACTIVITY.with_name("Orbot.kt")


def read(path) -> str:
    return path.read_text(encoding="utf-8")


class TestManifest(unittest.TestCase):
    def setUp(self) -> None:
        self.text = read(MANIFEST)

    def test_declares_internet_permission(self) -> None:
        self.assertIn("android.permission.INTERNET", self.text)

    def test_cleartext_disabled(self) -> None:
        self.assertIn('android:usesCleartextTraffic="false"', self.text)

    def test_backup_disabled(self) -> None:
        """Данные браузера не должны уезжать в облачные бэкапы."""
        self.assertIn('android:allowBackup="false"', self.text)

    def test_orbot_visibility_declared(self) -> None:
        """Android 11+ требует объявлять пакеты для проверки их наличия."""
        self.assertIn("org.torproject.android", self.text)
        self.assertIn("<queries>", self.text)

    def test_launcher_activity_exported(self) -> None:
        self.assertIn("android.intent.category.LAUNCHER", self.text)
        self.assertIn('android:exported="true"', self.text)

    def test_no_dangerous_permissions(self) -> None:
        for permission in (
            "READ_CONTACTS",
            "ACCESS_FINE_LOCATION",
            "CAMERA",
            "RECORD_AUDIO",
            "READ_EXTERNAL_STORAGE",
            "MANAGE_EXTERNAL_STORAGE",
            "QUERY_ALL_PACKAGES",
        ):
            with self.subTest(permission=permission):
                self.assertNotIn(permission, self.text)


class TestGradle(unittest.TestCase):
    def setUp(self) -> None:
        self.text = read(GRADLE)

    @staticmethod
    def number(pattern: str, text: str) -> int:
        match = re.search(pattern, text)
        assert match is not None, f"не найдено: {pattern}"
        return int(match.group(1))

    def test_min_sdk_supports_proxy_controller(self) -> None:
        """ProxyController для WebView появился в API 29."""
        self.assertGreaterEqual(self.number(r"minSdk\s*=\s*(\d+)", self.text), 29)

    def test_target_sdk_meets_play_requirement(self) -> None:
        """Play требует свежий target API для новых приложений."""
        self.assertGreaterEqual(self.number(r"targetSdk\s*=\s*(\d+)", self.text), 35)

    def test_compile_sdk_not_older_than_target(self) -> None:
        compile_sdk = self.number(r"compileSdk\s*=\s*(\d+)", self.text)
        target_sdk = self.number(r"targetSdk\s*=\s*(\d+)", self.text)
        self.assertGreaterEqual(compile_sdk, target_sdk)

    def test_only_expected_dependency(self) -> None:
        """Единственная зависимость — androidx.webkit; никакой аналитики."""
        deps = re.findall(r'implementation\("([^"]+)"\)', self.text)
        self.assertEqual(deps, ["androidx.webkit:webkit:1.11.0"], f"лишние зависимости: {deps}")

    def test_no_analytics_or_ads_anywhere(self) -> None:
        for path in (GRADLE, ROOT_GRADLE):
            text = read(path).lower()
            for marker in ("firebase", "crashlytics", "admob", "analytics", "appsflyer"):
                with self.subTest(file=path.name, marker=marker):
                    self.assertNotIn(marker, text)

    def test_signing_config_comes_from_outside_repo(self) -> None:
        self.assertIn("keystore.properties", self.text)
        gitignore = read(PROJECT_ROOT / ".gitignore")
        for entry in ("keystore.properties", "local.properties", "*.jks", "*.keystore"):
            with self.subTest(entry=entry):
                self.assertIn(entry, gitignore)


class TestPrivacyInKotlinCode(unittest.TestCase):
    def setUp(self) -> None:
        self.text = read(MAIN_ACTIVITY)

    def test_fail_closed_logic_present(self) -> None:
        self.assertIn("trafficBlocked()", self.text)
        self.assertIn("showBlocked()", self.text)

    def test_permissions_are_denied(self) -> None:
        self.assertIn("request.deny()", self.text)
        self.assertIn("onGeolocationPermissionsShowPrompt", self.text)

    def test_file_access_disabled(self) -> None:
        self.assertIn("allowFileAccess = false", self.text)
        self.assertIn("allowContentAccess = false", self.text)

    def test_mixed_content_blocked_and_safe_browsing_on(self) -> None:
        self.assertIn("MIXED_CONTENT_NEVER_ALLOW", self.text)
        self.assertIn("safeBrowsingEnabled = true", self.text)

    def test_geolocation_disabled_in_settings(self) -> None:
        self.assertIn("setGeolocationEnabled(false)", self.text)

    def test_clears_data_on_exit(self) -> None:
        self.assertIn("removeAllCookies", self.text)
        self.assertIn("clearCache(true)", self.text)
        self.assertIn("clearHistory()", self.text)

    def test_watermark_uses_local_asset(self) -> None:
        """Арт водяного знака отдаётся перехватом, а не загрузкой из сети."""
        self.assertIn("shouldInterceptRequest", self.text)
        self.assertIn("watermark.png", self.text)

    def test_no_hardcoded_tor_success(self) -> None:
        """Статус Tor не должен объявляться успешным строкой в коде."""
        text = read(ORBOT_KT)
        self.assertIn("portOpen", text)
        self.assertIn("ProxyController", text)
        self.assertIn("androidx.webkit", text)
        self.assertNotIn("android.webkit.ProxyController", text)


if __name__ == "__main__":
    unittest.main()


class TestHonestStatusOnAndroid(unittest.TestCase):
    """Страж против вранья в статусе — найдено при тесте на реальном телефоне.

    Раньше при запущенном Orbot, но без поддержки прокси в системном WebView,
    приложение показывало «Tor не найден». Пользователь шёл искать Orbot,
    которого уже запустил.
    """

    def setUp(self) -> None:
        self.activity = read(MAIN_ACTIVITY)
        self.strings = read(
            ANDROID / "app" / "src" / "main" / "res" / "values" / "strings.xml"
        )

    def test_unsupported_route_has_own_message(self) -> None:
        self.assertIn("status_unsupported", self.strings)
        self.assertIn("R.string.status_unsupported", self.activity)

    def test_socks_only_route_has_own_message(self) -> None:
        self.assertIn("status_socks_only", self.strings)
        self.assertIn("R.string.status_socks_only", self.activity)

    def test_load_errors_are_visible_in_ui(self) -> None:
        """Ошибка загрузки должна быть видна в интерфейсе, а не только в логе.

        На части устройств логи приложения недоступны, поэтому причина сбоя
        обязана попадать в строку состояния.
        """
        self.assertIn("lastError", self.activity)
        self.assertIn("Ошибка загрузки", self.activity)

    def test_navigation_and_errors_are_logged(self) -> None:
        self.assertIn("Log.w(", self.activity)
        self.assertIn("onReceivedError", self.activity)

    def test_tor_route_is_logged(self) -> None:
        self.assertIn("Log.i(TAG", self.activity)


class TestStatusRowCannotExplode(unittest.TestCase):
    """Страж от бага: нижняя панель вырастала на две трети экрана.

    Что происходило: чипы («PRE-RELEASE…», «следов нет») занимали всю ширину,
    текст статуса с весом 1 сжимался до 1 пикселя, длинная строка переносилась
    по одной букве — и нижняя панель вырастала до 1092 px из 1612 (68% экрана).
    Найдено на реальном телефоне TECNO BG6. Лечится тем, что и статус, и чипы
    строго однострочные, а чип ограничен по ширине.
    """

    def setUp(self) -> None:
        self.activity = read(MAIN_ACTIVITY)
        self.theme = read(MAIN_ACTIVITY.with_name("Theme.kt"))

    def test_status_text_is_single_line(self) -> None:
        self.assertIn("maxLines = 1", self.activity)
        self.assertIn("ellipsize = TextUtils.TruncateAt.END", self.activity)

    def test_chips_are_single_line(self) -> None:
        self.assertIn("maxLines = 1", self.theme)
        self.assertIn("TruncateAt.END", self.theme)

    def test_chip_width_is_limited(self) -> None:
        """Один чип не должен занимать всю строку целиком."""
        self.assertIn("maxWidth", self.theme)

    def test_pre_release_chip_is_short(self) -> None:
        """Длинная подпись в строке статуса — причина переноса."""
        strings = read(ANDROID / "app" / "src" / "main" / "res" / "values" / "strings.xml")
        match = re.search(r'<string name="pre_release">([^<]*)</string>', strings)
        self.assertIsNotNone(match, "нет строки pre_release")
        self.assertLess(len(match.group(1)), 24, "чип pre-release снова слишком длинный")


class TestAndroidNavigation(unittest.TestCase):
    """Навигация на Android: возможность вернуться и отсутствие костылей.

    На реальном устройстве выяснилось: со страницы ошибки или заглушки вернуться
    было **нечем** — кнопки «домой» не существовало, а адресная строка хранила
    неудачный адрес. Пользователь оставался на тёмном экране ошибки.
    """

    def setUp(self) -> None:
        self.activity = read(MAIN_ACTIVITY)
        self.strings = read(
            ANDROID / "app" / "src" / "main" / "res" / "values" / "strings.xml"
        )

    def test_home_button_exists(self) -> None:
        self.assertIn("btn_home", self.strings)
        self.assertIn("R.string.btn_home", self.activity)

    def test_home_action_returns_to_start_page(self) -> None:
        self.assertIn("fun goHome()", self.activity)
        self.assertIn("startPage()", self.activity)

    def test_error_page_mentions_home_button(self) -> None:
        self.assertIn("btn_home", self.strings)
        self.assertIn("goHome", self.activity)

    def test_no_software_rendering_hack(self) -> None:
        """Отладочный LAYER_TYPE_SOFTWARE убран: он менял рендеринг в отладке.

        Костыль добавлялся, чтобы screencap захватывал WebView, но задачу не
        решил и в проекте оставаться не должен.
        """
        self.assertNotIn("LAYER_TYPE_SOFTWARE", self.activity)

    def test_stale_error_is_cleared_on_local_pages(self) -> None:
        """Заслуженная мелочь с телефона: после блокировки в статусе висела
        ошибка прошлого перехода."""
        for method in ("startPage", "showBlocked"):
            body = self.activity.split(f"private fun {method}()", 1)
            self.assertEqual(len(body), 2, f"нет метода {method}")
            self.assertIn("lastError = \"\"", body[1][:400], f"{method} не сбрасывает ошибку")


class TestTorIsVerifiedOnAndroid(unittest.TestCase):
    """Страж главного принципа: открытый порт — ещё не доказательство Tor.

    Реальный случай с телефона: Orbot был установлен, порт 8118 слушал, но
    прокси не отвечал (Tor ещё подключался). Приложение считало это признаком
    Orbot, ставило прокси и уводило в него весь трафик WebView — **сайты
    вообще не открывались**. Теперь прокси обязан подтвердить выход.
    """

    def setUp(self) -> None:
        self.orbot = read(ORBOT_KT)
        self.activity = read(MAIN_ACTIVITY)

    def test_proxy_is_verified_not_trusted(self) -> None:
        self.assertIn("verifyThroughProxy", self.orbot)
        self.assertIn("IsTor", self.orbot, "проверка должна смотреть на признак Tor")

    def test_direct_check_for_vpn_mode(self) -> None:
        self.assertIn("verifyDirect", self.orbot)
        self.assertIn("SYSTEM_VPN", self.orbot)

    def test_dead_proxy_has_its_own_route(self) -> None:
        self.assertIn("PROXY_DEAD", self.orbot)
        self.assertIn("PROXY_DEAD", self.activity)

    def test_dead_proxy_is_not_routable(self) -> None:
        routable = self.orbot.split("val routable", 1)[1][:200]
        self.assertIn("ORBOT_HTTP", routable)
        self.assertIn("SYSTEM_VPN", routable)
        self.assertNotIn("PROXY_DEAD", routable)

    def test_browser_works_without_orbot(self) -> None:
        """Без установленного Orbot браузер должен работать, а не блокировать всё."""
        self.assertIn("!Orbot.isInstalled", self.activity)

    def test_tor_state_is_rechecked(self) -> None:
        """Если Tor подключится позже, браузер обязан ожить сам."""
        self.assertIn("recheck", self.activity)
        self.assertIn("postDelayed", self.activity)
