package dev.aetherst.ghostbrowser

import android.content.Context
import android.content.Intent
import android.net.Uri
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

    /** Orbot работает в режиме VPN: SOCKS открыт, но WebView туда не направить. */
    ORBOT_SOCKS_ONLY,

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
) {
    val available: Boolean get() = route != TorRoute.NONE

    /** Можно ли выпускать трафик: только когда WebView реально идёт через Tor. */
    val routable: Boolean get() = route == TorRoute.ORBOT_HTTP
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

        if (httpOpen) {
            return TorState(
                TorRoute.ORBOT_HTTP,
                HTTP_PROXY_PORT,
                "Orbot отдаёт HTTP-прокси — трафик идёт через Tor",
            )
        }

        if (socksOpen) {
            return TorState(
                TorRoute.ORBOT_SOCKS_ONLY,
                SOCKS_PORT,
                "Orbot запущен, но HTTP-прокси (8118) выключен. Включите его в Orbot " +
                    "или режим VPN — иначе WebView не сможет направить трафик в Tor.",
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
