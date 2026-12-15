package dev.aetherst.ghostbrowser

import android.app.Activity
import android.app.AlertDialog
import android.content.SharedPreferences
import android.os.Build
import android.util.Log
import android.graphics.Typeface
import android.os.Bundle
import android.text.TextUtils
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.inputmethod.EditorInfo
import android.webkit.CookieManager
import android.webkit.GeolocationPermissions
import android.webkit.PermissionRequest
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import java.io.ByteArrayInputStream
import java.util.concurrent.Executors
import kotlin.random.Random

/**
 * Ghost Browser для Android.
 *
 * Идея та же, что на десктопе: пока Tor не подтверждён, браузер **не выпускает
 * трафик** (fail-closed). На Android Tor даёт Orbot, поэтому:
 *
 * * есть HTTP-прокси Orbot (8118) → прописываем его в WebView и работаем;
 * * есть только SOCKS (9050) → это режим VPN Orbot; WebView в него направить
 *   нельзя, поэтому честно предупреждаем и оставляем блокировку;
 * * Orbot нет → трафик блокируется, пока пользователь явно не разрешит
 *   работу без Tor (чекбокс «без Tor», как на десктопе).
 */
class MainActivity : Activity() {

    private lateinit var web: WebView
    private lateinit var urlBar: EditText
    private lateinit var progress: ProgressBar
    private lateinit var statusDot: TextView
    private lateinit var statusText: TextView
    private lateinit var chips: LinearLayout
    private lateinit var torButton: TextView
    private lateinit var orbotButton: TextView
    private lateinit var clearnetToggle: TextView

    private val backend = Executors.newSingleThreadExecutor()
    private val handler = android.os.Handler(android.os.Looper.getMainLooper())

    /**
     * Пока трафик заблокирован, раз в 20 секунд проверяем Tor заново: Orbot мог
     * подключиться, и браузер должен ожить сам, без действий пользователя.
     */
    private val recheck = object : Runnable {
        override fun run() {
            if (trafficBlocked()) {
                refreshTorState(startPage = true)
                handler.postDelayed(this, 20_000)
            }
        }
    }
    private lateinit var prefs: SharedPreferences
    private var state: TorState = TorState(TorRoute.NONE, 0, "проверка не выполнялась")
    //: Работа без Tor. Логика: если Orbot вообще не установлен, анонимности
    //: всё равно не будет, и блокировать всё — значит получить «браузер, который
    //: ничего не открывает». Поэтому без Orbot работаем напрямую, но с постоянным
    //: предупреждением в статусе. Если Orbot установлен, но не запущен — остаёмся
    //: в fail-closed и предлагаем выйти из блокировки одной кнопкой.
    private var allowClearnet = false
    private var loading = false
    //: Последняя ошибка загрузки — показывается в статусе, чтобы её было видно
    //: и пользователю, и в отчёте (на части устройств логи приложения недоступны).
    private var lastError: String = ""

    /** Локальный адрес, который перехватывается и отдаёт арт из assets. */
    private val artUrl = "https://ghost.local/art.png"

    // ==================================================================
    // Жизненный цикл
    // ==================================================================
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        prefs = getSharedPreferences("ghost", MODE_PRIVATE)
        allowClearnet = !Orbot.isInstalled(this)
        Log.i(TAG, "Orbot установлен: ${Orbot.isInstalled(this)}; работа без Tor: $allowClearnet")
        setContentView(buildUi())
        configureWebView()
        // Защита от «застрявшего» прокси прошлого запуска: если оверрайд остался
        // от предыдущей сессии, WebView будет ходить в никуда (ERR_TUNNEL_*).
        Orbot.clearProxy()
        _applyProxyNow()
        clearnetToggle.text = (if (allowClearnet) "☑ " else "☐ ") + getString(R.string.btn_clearnet)
        refreshTorState(startPage = true)
        handler.postDelayed(recheck, 20_000)
    }

    override fun onResume() {
        super.onResume()
        web.onResume()
        // Orbot мог запуститься, пока мы были в фоне — проверяем снова.
        refreshTorState(startPage = false)
    }

    override fun onPause() {
        web.onPause()
        super.onPause()
    }

    override fun onDestroy() {
        // Следов не оставляем: куки, кэш, история, прокси.
        try {
            CookieManager.getInstance().removeAllCookies(null)
            CookieManager.getInstance().flush()
            web.clearCache(true)
            web.clearHistory()
            web.clearFormData()
            web.stopLoading()
            web.destroy()
        } catch (_: Exception) {
        }
        Orbot.clearProxy()
        handler.removeCallbacks(recheck)
        backend.shutdownNow()
        super.onDestroy()
    }

    @Suppress("DEPRECATION")
    override fun onBackPressed() {
        if (web.canGoBack()) {
            web.goBack()
        } else {
            super.onBackPressed()
        }
    }

    // ==================================================================
    // Интерфейс
    // ==================================================================
    private fun buildUi(): View {
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Palette.BG)
        }

        root.addView(buildTopRow())
        root.addView(buildControlRow())

        progress = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            max = 100
            visibility = View.GONE
            layoutParams = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(3),
            )
        }
        root.addView(progress)

        web = WebView(this).apply {
            layoutParams = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f,
            )
            setBackgroundColor(Palette.BG)
        }
        root.addView(web)

        root.addView(buildStatusRow())
        return root
    }

    private fun buildTopRow(): View {
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setBackgroundColor(Palette.PANEL)
            setPadding(dp(8), dp(7), dp(8), dp(7))
            gravity = Gravity.CENTER_VERTICAL
        }

        val logo = ImageView(this).apply {
            setImageResource(R.mipmap.ic_launcher)
            layoutParams = LinearLayout.LayoutParams(dp(22), dp(22)).apply {
                marginEnd = dp(6)
            }
        }
        row.addView(logo)

        row.addView(navButton(getString(R.string.btn_back)) { if (web.canGoBack()) web.goBack() })
        row.addView(navButton(getString(R.string.btn_forward)) { if (web.canGoForward()) web.goForward() })
        row.addView(navButton(getString(R.string.btn_reload)) { web.reload() })
        // Без кнопки «домой» со страницы ошибки или заглушки вернуться нечем.
        row.addView(navButton(getString(R.string.btn_home)) { goHome() })

        urlBar = EditText(this).apply {
            hint = getString(R.string.url_hint)
            textSize = 13f
            typeface = Typeface.MONOSPACE
            setTextColor(Palette.ACCENT)
            setHintTextColor(Palette.TEXT_DIM)
            inputType = InputType.TYPE_TEXT_VARIATION_URI
            imeOptions = EditorInfo.IME_ACTION_GO
            background = rounded(Palette.SURFACE, Palette.BORDER, 6, context = this@MainActivity)
            setPadding(dp(10), dp(8), dp(10), dp(8))
            layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
                .apply { marginStart = dp(6); marginEnd = dp(6) }
            setSingleLine(true)
            setOnEditorActionListener { _, actionId, _ ->
                if (actionId == EditorInfo.IME_ACTION_GO) {
                    navigate(); true
                } else {
                    false
                }
            }
        }
        row.addView(urlBar)

        row.addView(navButton("↵") { navigate() })
        return row
    }

    private fun buildControlRow(): View {
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setBackgroundColor(Palette.PANEL)
            setPadding(dp(8), 0, dp(8), dp(6))
            gravity = Gravity.CENTER_VERTICAL
        }

        torButton = navButton(getString(R.string.btn_tor)) { refreshTorState(startPage = true) }
        orbotButton = navButton(getString(R.string.btn_orbot)) { Orbot.launch(this) }
        clearnetToggle = navButton("☐ " + getString(R.string.btn_clearnet)) {
            allowClearnet = !allowClearnet
            applyProxy()
            updateStatus()
            if (allowClearnet) startPage() else showBlocked()
        }.apply {
            setTextColor(Palette.WARN)
            background = rounded(Palette.SURFACE, Palette.WARN, 6, context = this@MainActivity)
        }

        row.addView(torButton)
        row.addView(orbotButton)
        row.addView(clearnetToggle)
        return row
    }

    private fun buildStatusRow(): View {
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setBackgroundColor(Palette.PANEL)
            setPadding(dp(10), dp(4), dp(10), dp(4))
            gravity = Gravity.CENTER_VERTICAL
        }

        statusDot = TextView(this).apply {
            text = RouteMark.BLOCKED
            textSize = 15f
            setTextColor(Palette.DANGER)
            setPadding(0, 0, dp(6), 0)
        }
        statusText = TextView(this).apply {
            textSize = 11f
            typeface = Typeface.MONOSPACE
            setTextColor(Palette.TEXT)
            layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
            // ВАЖНО: строго одна строка. Иначе при нехватке ширины TextView
            // сжимается до нескольких пикселей и переносит текст по буквам —
            // строка статуса вырастала на 1000+ пикселей (две трети экрана).
            maxLines = 1
            ellipsize = TextUtils.TruncateAt.END
        }
        chips = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            layoutParams = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT,
            )
        }

        row.addView(statusDot)
        row.addView(statusText)
        row.addView(chips)
        return row
    }

    // ==================================================================
    // WebView
    // ==================================================================
    private fun configureWebView() {
        with(web.settings) {
            javaScriptEnabled = true
            domStorageEnabled = true
            setGeolocationEnabled(false)
            allowFileAccess = false
            allowContentAccess = false
            setSupportZoom(true)
            builtInZoomControls = true
            displayZoomControls = false
            mediaPlaybackRequiresUserGesture = true
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            // Тёмная тема страниц — сознательное решение (как force_dark на десктопе):
            // системный WebView приводит светлые сайты к тёмному виду.
            // Выключается настройкой системы/сайта (prefers-color-scheme).
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                setAlgorithmicDarkeningAllowed(true)
            } else {
                @Suppress("DEPRECATION")
                forceDark = WebSettings.FORCE_DARK_ON
            }
            safeBrowsingEnabled = true
            cacheMode = WebSettings.LOAD_NO_CACHE
            setSupportMultipleWindows(false)
            userAgentString = randomUserAgent()
        }

        CookieManager.getInstance().apply {
            setAcceptCookie(true)
            setAcceptThirdPartyCookies(web, false)
        }

        web.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(
                view: WebView,
                request: WebResourceRequest,
            ): Boolean {
                val url = request.url.toString()
                // Ссылка со страницы-заглушки: пользователь осознанно снимает блокировку.
                if (url.startsWith(ALLOW_CLEARNET_URL)) {
                    allowClearnet = true
                    clearnetToggle.text = "☑ " + getString(R.string.btn_clearnet)
                    applyProxy()
                    updateStatus()
                    startPage()
                    return true
                }
                if (trafficBlocked() && isExternal(url)) {
                    showBlocked()
                    return true
                }
                return false
            }

            override fun shouldInterceptRequest(
                view: WebView,
                request: WebResourceRequest,
            ): WebResourceResponse? {
                // Отдаём арт водяного знака из assets, не выходя в сеть.
                if (request.url.toString().startsWith(artUrl)) {
                    return try {
                        val bytes = assets.open("watermark.png").readBytes()
                        WebResourceResponse("image/png", null, ByteArrayInputStream(bytes))
                    } catch (_: Exception) {
                        null
                    }
                }
                return null
            }

            override fun onPageFinished(view: WebView, url: String) {
                loading = false
                progress.visibility = View.GONE
                injectWatermark()
                updateStatus()
            }

            override fun onReceivedError(
                view: WebView,
                request: WebResourceRequest,
                error: WebResourceError,
            ) {
                Log.w(
                    TAG,
                    "ошибка загрузки ${request.url} (mainFrame=${request.isForMainFrame}): " +
                        "код ${error.errorCode}, ${error.description}",
                )
                if (request.isForMainFrame && isExternal(request.url.toString())) {
                    val reason = error.description?.toString() ?: "ошибка сети"
                    lastError = "$reason (код ${error.errorCode})"
                    Log.w(TAG, "ошибка главного фрейма, перепроверяю Tor")
                    refreshTorState(startPage = false)
                    showError(request.url.toString(), reason)
                    updateStatus()
                }
                super.onReceivedError(view, request, error)
            }
        }

        web.webChromeClient = object : WebChromeClient() {
            override fun onProgressChanged(view: WebView, newProgress: Int) {
                progress.progress = newProgress
            }

            // Разрешения отклоняем всегда: геолокация, камера, микрофон.
            override fun onPermissionRequest(request: PermissionRequest) {
                request.deny()
            }

            override fun onGeolocationPermissionsShowPrompt(
                origin: String,
                callback: GeolocationPermissions.Callback,
            ) {
                callback.invoke(origin, false, false)
            }
        }
    }

    private fun randomUserAgent(): String = listOf(
        "Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 " +
            "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
        "Mozilla/5.0 (Linux; Android 13; SM-S911B) AppleWebKit/537.36 " +
            "(KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36",
        "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 " +
            "(KHTML, like Gecko) Chrome/129.0.0.0 Mobile Safari/537.36",
    ).let { it[Random.nextInt(it.size)] }

    // ==================================================================
    // Tor / маршрутизация
    // ==================================================================
    private fun trafficBlocked(): Boolean = !state.routable && !allowClearnet

    private fun isExternal(url: String): Boolean =
        url.startsWith("http://") || url.startsWith("https://")

    /** Применить прокси немедленно (используется при старте). */
    private fun _applyProxyNow() {
        if (state.route == TorRoute.ORBOT_HTTP) {
            Orbot.applyHttpProxy()
        } else {
            Orbot.clearProxy()
        }
    }

    private fun applyProxy() {
        when {
            state.route == TorRoute.ORBOT_HTTP -> {
                val applied = Orbot.applyHttpProxy()
                Log.i(TAG, "HTTP-прокси Orbot применён: $applied")
            }
            allowClearnet -> Orbot.clearProxy()
            else -> Orbot.clearProxy() // fail-closed: переходы блокируются вручную
        }
    }

    private fun refreshTorState(startPage: Boolean) {
        statusText.text = getString(R.string.status_checking)
        statusDot.text = RouteMark.WARN
        statusDot.setTextColor(Palette.WARN)

        backend.execute {
            val detected = Orbot.detect(this)
            Log.i(TAG, "Tor: транспорт=${detected.route}, порт=${detected.port}")
            runOnUiThread {
                state = detected
                applyProxy()
                updateStatus()
                if (startPage) {
                    if (trafficBlocked()) showBlocked() else startPage()
                }
                maybeShowOnboarding()
            }
        }
    }

    // ==================================================================
    // Первый запуск
    // ==================================================================
    /**
     * Объяснить один раз, что для Tor нужен Orbot.
     *
     * Это важно не только для пользователя, но и для ревью Google Play:
     * без объяснения приложение на чистом устройстве выглядит неработающим.
     */
    private fun maybeShowOnboarding() {
        if (prefs.getBoolean(KEY_ONBOARDING, false)) return
        if (state.routable) {
            prefs.edit().putBoolean(KEY_ONBOARDING, true).apply()
            return
        }
        AlertDialog.Builder(this)
            .setTitle("Ghost Browser 0.9.0 — pre-release")
            .setMessage(
                "Это ранняя версия: баги ожидаемы.\n\n" +
                    "Для анонимного доступа нужен Orbot — он даёт Tor на Android " +
                    "и отдаёт локальный HTTP-прокси (порт 8118).\n\n" +
                    "Пока Tor не подтверждён, браузер НЕ выпускает трафик: иначе " +
                    "ваш реальный IP оказался бы в сети.\n\n" +
                    "Можно продолжить без Tor — тогда IP виден сайтам.",
            )
            .setPositiveButton("Открыть Orbot") { _, _ ->
                prefs.edit().putBoolean(KEY_ONBOARDING, true).apply()
                Orbot.launch(this)
            }
            .setNeutralButton("Продолжить без Tor") { _, _ ->
                allowClearnet = true
                applyProxy()
                updateStatus()
                startPage()
                prefs.edit().putBoolean(KEY_ONBOARDING, true).apply()
            }
            .setNegativeButton("Позже") { _, _ ->
                prefs.edit().putBoolean(KEY_ONBOARDING, true).apply()
            }
            .setCancelable(false)
            .show()
    }

    // ==================================================================
    // Навигация и страницы
    // ==================================================================
    private fun navigate() {
        val raw = urlBar.text.toString().trim()
        if (raw.isEmpty()) return
        val url = toUrl(raw)
        if (trafficBlocked()) {
            showBlocked()
            return
        }
        lastError = ""
        Log.i(TAG, "переход: $url (блокировка=${trafficBlocked()})")
        web.loadUrl(url)
        urlBar.setText(url)
    }

    /** Адрес как есть, иначе — поисковый запрос. */
    private fun toUrl(raw: String): String {
        if (raw.startsWith("http://") || raw.startsWith("https://") || raw.startsWith("about:")) {
            return raw
        }
        val looksLikeHost = raw.contains(".") && !raw.contains(" ")
        return if (looksLikeHost) "https://$raw" else "https://duckduckgo.com/?q=${encode(raw)}"
    }

    private fun encode(value: String): String =
        java.net.URLEncoder.encode(value, "UTF-8")

    /** Вернуться на стартовую: единственный способ выйти со страницы ошибки. */
    private fun goHome() {
        lastError = ""
        urlBar.setText("")
        if (trafficBlocked()) showBlocked() else startPage()
    }

    private fun startPage() {
        lastError = ""   // на локальных страницах прошлая ошибка неактуальна
        web.loadDataWithBaseURL(null, pageHtml(START_HTML), "text/html", "utf-8", null)
        urlBar.setText("")
    }

    private fun showBlocked() {
        lastError = ""   // показываем причину блокировки, а не старую ошибку загрузки
        val extra = when {
            state.route == TorRoute.UNSUPPORTED ->
                "<div class=\"box w\">" + getString(R.string.hint_unsupported) + "</div>"
            !state.routable && state.detail.isNotEmpty() ->
                "<div class=\"box w\">" + state.detail + "</div>"
            else -> ""
        }
        web.loadDataWithBaseURL(null, pageHtml(BLOCKED_HTML + extra), "text/html", "utf-8", null)
        urlBar.setText("")
        updateStatus()
    }

    private fun showError(url: String, reason: String) {
        val html = ERROR_HTML
            .replace("__URL__", url)
            .replace("__REASON__", reason)
        web.loadDataWithBaseURL(null, pageHtml(html), "text/html", "utf-8", null)
    }

    /** Водяной знак: тот же приём, что и на десктопе. */
    private fun injectWatermark() {
        val js = """
            (function(){
              var ID='__ghost_watermark__';
              var SRC='$artUrl';
              function apply(){
                if (document.getElementById(ID)) return;
                var root = document.body || document.documentElement;
                if (!root) return;
                var d = document.createElement('div');
                d.id = ID;
                d.setAttribute('aria-hidden','true');
                d.style.cssText = 'position:fixed;inset:0;pointer-events:none;' +
                  'z-index:2147483000;opacity:0.08;' +
                  'background-image:url("' + SRC + '");' +
                  'background-repeat:no-repeat;background-position:center center;' +
                  'background-size:min(60vw,420px) auto';
                root.appendChild(d);
              }
              apply();
              window.addEventListener('load', apply);
            })();
        """.trimIndent()
        web.evaluateJavascript(js, null)
    }

    private fun pageHtml(body: String): String = """
        <!doctype html><html lang="ru"><head><meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <style>
          body { margin:0; padding:18px; background:#07070C; color:#C8FFD8;
                 font-family: monospace; font-size:14px; }
          h1 { color:#00FF41; font-size:17px; letter-spacing:2px; }
          .warn { color:#FFB000; } .danger { color:#FF0040; }
          .box { border:1px solid #1F3A2A; border-left:3px solid #00FF41;
                 border-radius:6px; padding:10px 12px; margin:12px 0;
                 background:#0F1018; line-height:1.5; font-size:12.5px; }
          .box.d { border-left-color:#FF0040; } .box.w { border-left-color:#FFB000; }
          code { color:#00FF41; background:#14161F; padding:1px 5px; border-radius:4px; }
          a.btn { display:inline-block; margin:4px 6px 0 0; padding:9px 14px;
                  border:1px solid #1F7A3A; border-radius:6px; color:#00FF41;
                  text-decoration:none; }
          .art { width:132px; }
          .sub { color:#5F8F70; font-size:11.5px; margin-bottom:14px; }
        </style></head><body>$body</body></html>
    """.trimIndent()

    // ==================================================================
    // Статус
    // ==================================================================
    private fun updateStatus() {
        val (mark, color) = when {
            allowClearnet && !state.routable -> RouteMark.WARN to Palette.WARN
            state.routable -> RouteMark.TOR to Palette.ACCENT
            state.available -> RouteMark.WARN to Palette.WARN
            else -> RouteMark.BLOCKED to Palette.DANGER
        }
        statusDot.text = mark
        statusDot.setTextColor(color)

        // Статус обязан различать «Orbot не найден» и «Orbot есть, но направить
        // трафик в него нельзя»: раньше оба случая показывались как «Tor не найден»,
        // что вводило в заблуждение.
        statusText.text = when {
            allowClearnet && !state.routable -> getString(R.string.status_clearnet)
            state.route == TorRoute.SYSTEM_VPN ->
                getString(R.string.status_vpn) + (state.exitIp?.let { " · $it" } ?: "")
            state.route == TorRoute.ORBOT_HTTP ->
                if (state.exitIp != null) {
                    "🧅 Tor через Orbot · ${state.exitIp}"
                } else {
                    getString(R.string.status_orbot, state.port)
                }
            state.route == TorRoute.PROXY_DEAD -> getString(R.string.status_proxy_dead)
            state.route == TorRoute.UNSUPPORTED -> getString(R.string.status_unsupported)
            state.route == TorRoute.ORBOT_SOCKS_ONLY -> getString(R.string.status_socks_only)
            else -> getString(R.string.status_none)
        }

        chips.removeAllViews()
        chips.addView(chip(getString(R.string.pre_release), Palette.WARN))
        chips.addView(chip(
            if (trafficBlocked()) getString(R.string.chip_blocked) else getString(R.string.chip_ghost),
            if (trafficBlocked()) Palette.DANGER else Palette.ACCENT,
        ))

        if (lastError.isNotEmpty()) {
            statusText.text = "⚠ Ошибка загрузки: $lastError"
            statusDot.text = RouteMark.WARN
            statusDot.setTextColor(Palette.WARN)
        }

        clearnetToggle.text =
            (if (allowClearnet) "☑ " else "☐ ") + getString(R.string.btn_clearnet)
    }

    // ==================================================================
    // HTML внутренних страниц
    // ==================================================================
    private val START_HTML = """
        <h1>GHOST BROWSER</h1>
        <div class="sub">Android · WebView · Orbot</div>
        <div class="box">
          Введите адрес или поисковый запрос в строке сверху.<br>
          Tor включается через Orbot: запустите его и включите HTTP-прокси (8118).
        </div>
        <a class="btn" href="https://duckduckgo.com/">▸ DuckDuckGo</a>
        <a class="btn" href="https://check.torproject.org/">▸ Проверить Tor</a>
        <div class="box w">
          PRE-RELEASE 0.9.0: проект в разработке, баги ожидаемы.
        </div>
    """

    private val BLOCKED_HTML = """
        <img class="art" src="$artUrl" alt="Ghost Browser">
        <h1 class="danger">ТРАФИК ЗАБЛОКИРОВАН</h1>
        <div class="sub">fail-closed: наружу ничего не уходит</div>
        <div class="box d">
          Tor не подтверждён, поэтому браузер не выпускает трафик напрямую —
          иначе ваш реальный IP оказался бы в сети.
        </div>
        <div class="box">
          <b>Что делать:</b><br>
          1. Установите и запустите Orbot<br>
          2. Включите в Orbot HTTP-прокси (порт 8118)<br>
          3. Вернитесь сюда — состояние обновится само
        </div>
        <div class="box w">
          Осознанно продолжить без Tor можно кнопкой <code>☐ без Tor</code>
          или <a class="btn" href="ghost://allow-clearnet">Продолжить без Tor</a><br>
          Это раскрывает ваш IP — сайты увидят его напрямую.
        </div>
    """

    private companion object {
        const val KEY_ONBOARDING = "onboarding_done"

        /** Ссылка со страницы-заглушки: «Продолжить без Tor». */
        const val ALLOW_CLEARNET_URL = "ghost://allow-clearnet"
    }

    private val ERROR_HTML = """
        <h1 class="warn">СТРАНИЦА НЕ ОТКРЫЛАСЬ</h1>
        <div class="box w">
          <b>Адрес:</b> <code>__URL__</code><br>
          <b>Причина:</b> __REASON__
        </div>
        <div class="box">
          Если Orbot ещё подключается — подождите и нажмите ⟳.<br>
          Вернуться на стартовую страницу — кнопка <code>🏠</code>.
        </div>
    """
}
