package dev.aetherst.ghostbrowser

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.util.Log
import androidx.webkit.ProxyConfig
import androidx.webkit.ProxyController
import androidx.webkit.WebViewFeature
import java.net.InetSocketAddress
import java.net.Socket
import java.util.concurrent.Executor

/** Как именно трафик уходит в сеть. */
enum class TorRoute {
    /** Orbot отдаёт HTTP-прокси — WebView можно направить в Tor. */
    ORBOT_HTTP,

    /** Orbot в режиме VPN: системный трафик идёт в Tor, наш прокси не нужен. */
    SYSTEM_VPN,

    /** Orbot работает в режиме VPN, но подтвердить Tor не удалось. */
    ORBOT_SOCKS_ONLY,

    /** Порт HTTP-прокси открыт, но прокси не отвечает (частая причина сбоев). */
    PROXY_DEAD,

    /** Проксирование WebView не поддерживается этой версией системного WebView. */
    UNSUPPORTED,

    /** Orbot не найден или не запущен. */
    NONE,
}

/** Результат проверки Orbot. */
data class TorState(
    val route: TorRoute,
    val port: Int,
    val detail: String,
    /** Подтверждённый выходной IP (если проверка удалась). */
    val exitIp: String? = null,
) {
    val available: Boolean get() = route != TorRoute.NONE

    /** Можно ли выпускать трафик: только когда маршрут через Tor подтверждён. */
    val routable: Boolean
        get() = route == TorRoute.ORBOT_HTTP || route == TorRoute.SYSTEM_VPN
}

/**
 * Взаимодействие с Orbot — единственным способом получить Tor на Android.
 *
 * Почему так:
 *
 * * Android WebView не умеет SOCKS, поэтому используется HTTP-прокси Orbot
 *   (по умолчанию `127.0.0.1:8118`), который сам пересылает запросы в Tor;
 * * переключение прокси делается через ``androidx.webkit.ProxyController``
 *   (платформенного класса нет — API живёт в библиотеке androidx.webkit),
 *   и только если системный WebView поддерживает функцию ``PROXY_OVERRIDE``;
 * * SOCKS-порт (9050) используется как признак «Orbot запущен»: в режиме VPN
 *   запросы уходят в Tor на уровне системы, но проверить это из приложения
 *   нельзя, поэтому такой режим не считается подтверждённым.
 */
object Orbot {
    const val PACKAGE = "org.torproject.android"
    const val HTTP_PROXY_PORT = 8118
    const val SOCKS_PORT = 9050

    private val DIRECT: Executor = Executor { it.run() }

    /** Установлен ли Orbot (Android 11+ требует <queries> в манифесте). */
    fun isInstalled(context: Context): Boolean = try {
        context.packageManager.getPackageInfo(PACKAGE, 0)
        true
    } catch (_: Exception) {
        false
    }

    /** Слушает ли кто-нибудь локальный порт. */
    fun portOpen(port: Int, timeoutMs: Int = 400): Boolean = try {
        Socket().use { socket ->
            socket.connect(InetSocketAddress("127.0.0.1", port), timeoutMs)
            true
        }
    } catch (_: Exception) {
        false
    }

    /** Поддерживает ли системный WebView подмену прокси. */
    fun proxySupported(): Boolean = try {
        WebViewFeature.isFeatureSupported(WebViewFeature.PROXY_OVERRIDE)
    } catch (_: Exception) {
        false
    }

    private const val CHECK_URL = "https://check.torproject.org/api/ip"

    /**
     * Проверить, что через прокси действительно есть выход и это выходной узел Tor.
     *
     * Именно этого не хватало: раньше приложение считало признаком Orbot просто
     * открытый порт 8118. Если прокси не работает (Tor ещё подключается или в
     * Orbot выключен HTTP Proxy), весь трафик WebView уходил в никуда и сайты
     * не открывались — «браузер не работает».
     */
    private fun verifyThroughProxy(port: Int, timeoutMs: Int = 8000): Pair<Boolean, String?> {
        return try {
            val proxy = java.net.Proxy(java.net.Proxy.Type.HTTP, java.net.InetSocketAddress("127.0.0.1", port))
            val connection = (java.net.URL(CHECK_URL).openConnection(proxy) as java.net.HttpURLConnection)
            connection.connectTimeout = timeoutMs
            connection.readTimeout = timeoutMs
            val body = connection.inputStream.bufferedReader().use { it.readText() }
            connection.disconnect()
            val isTor = body.contains("\"IsTor\":true")
            val ip = Regex("\"IP\":\"([^\"]+)\"").find(body)?.groupValues?.get(1)
            isTor to ip
        } catch (e: Exception) {
            Log.w(TAG, "проверка прокси $port не удалась: ${e.javaClass.simpleName}: ${e.message}")
            false to null
        }
    }

    /** Проверить, идёт ли трафик приложения через Tor без прокси (режим VPN Orbot). */
    private fun verifyDirect(timeoutMs: Int = 6000): Pair<Boolean, String?> {
        return try {
            val connection = (java.net.URL(CHECK_URL).openConnection() as java.net.HttpURLConnection)
            connection.connectTimeout = timeoutMs
            connection.readTimeout = timeoutMs
            val body = connection.inputStream.bufferedReader().use { it.readText() }
            connection.disconnect()
            val isTor = body.contains("\"IsTor\":true")
            val ip = Regex("\"IP\":\"([^\"]+)\"").find(body)?.groupValues?.get(1)
            isTor to ip
        } catch (e: Exception) {
            Log.w(TAG, "прямая проверка Tor не удалась: ${e.javaClass.simpleName}: ${e.message}")
            false to null
        }
    }

    /** Проверка состояния. Вызывать в фоновом потоке: здесь сеть и таймауты. */
    fun detect(context: Context): TorState {
        val httpOpen = portOpen(HTTP_PROXY_PORT)
        val socksOpen = portOpen(SOCKS_PORT)

        if (httpOpen && !proxySupported()) {
            return TorState(
                TorRoute.UNSUPPORTED,
                HTTP_PROXY_PORT,
                "Orbot отдаёт HTTP-прокси, но системный WebView не поддерживает " +
                    "подмену прокси. Обновите «Android System WebView» из магазина " +
                    "или включите в Orbot режим VPN.",
            )
        }

        // Порт открыт — это ещё не доказательство, что прокси работает.
        if (httpOpen) {
            val (ok, ip) = verifyThroughProxy(HTTP_PROXY_PORT)
            if (ok) {
                return TorState(
                    TorRoute.ORBOT_HTTP,
                    HTTP_PROXY_PORT,
                    "Выход через Tor подтверждён (HTTP-прокси Orbot, IP $ip)",
                    exitIp = ip,
                )
            }
            Log.w(TAG, "порт 8118 открыт, но прокси не подтвердился — проверяю VPN")
        }

        // Режим VPN Orbot: прокси не нужен, трафик идёт через Tor на уровне системы.
        val (directTor, directIp) = verifyDirect()
        if (directTor) {
            return TorState(
                TorRoute.SYSTEM_VPN,
                if (socksOpen) SOCKS_PORT else 0,
                "Выход через Tor подтверждён (режим VPN Orbot, IP $directIp)",
                exitIp = directIp,
            )
        }

        if (httpOpen) {
            return TorState(
                TorRoute.PROXY_DEAD,
                HTTP_PROXY_PORT,
                "Orbot отвечает на порту 8118, но его HTTP-прокси не работает " +
                    "(Tor ещё подключается или HTTP Proxy выключен в настройках Orbot). " +
                    "Проверьте Orbot: должен быть зелёный статус «Connected».",
            )
        }

        if (socksOpen) {
            return TorState(
                TorRoute.ORBOT_SOCKS_ONLY,
                SOCKS_PORT,
                "SOCKS-порт Orbot открыт, но подтвердить Tor не удалось. Включите в " +
                    "Orbot HTTP-прокси (8118) или режим VPN.",
            )
        }

        return TorState(
            TorRoute.NONE,
            0,
            if (isInstalled(context)) {
                "Orbot установлен, но не запущен. Запустите его и включите HTTP-прокси (8118)."
            } else {
                "Orbot не установлен. Без него Tor на Android недоступен."
            },
        )
    }

    /** Направить WebView через HTTP-прокси Orbot. Возвращает признак успеха. */
    fun applyHttpProxy(): Boolean = try {
        if (!proxySupported()) {
            false
        } else {
            val config = ProxyConfig.Builder()
                .addProxyRule("127.0.0.1:$HTTP_PROXY_PORT")
                .build()
            ProxyController.getInstance().setProxyOverride(config, DIRECT) { }
            true
        }
    } catch (_: Exception) {
        false
    }

    /** Убрать прокси: трафик идёт напрямую (только при явном разрешении). */
    fun clearProxy() {
        try {
            if (proxySupported()) {
                ProxyController.getInstance().clearProxyOverride(DIRECT) { }
            }
        } catch (_: Exception) {
            // Нечего чистить — это не ошибка.
        }
    }

    /** Открыть Orbot, а если его нет — страницу установки. */
    fun launch(context: Context) {
        val intent = if (isInstalled(context)) {
            Intent().setClassName(PACKAGE, "$PACKAGE.MainActivity")
        } else {
            Intent(Intent.ACTION_VIEW, Uri.parse("market://details?id=$PACKAGE"))
        }
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        try {
            context.startActivity(intent)
        } catch (_: Exception) {
            // Магазина может не быть (например, эмулятор без Play).
            try {
                context.startActivity(
                    Intent(Intent.ACTION_VIEW, Uri.parse("https://orbot.app/"))
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                )
            } catch (_: Exception) {
                // Ничего не поделать — сообщение уже показано в интерфейсе.
            }
        }
    }
}
