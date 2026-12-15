package dev.aetherst.ghostbrowser

import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.util.TypedValue
import android.view.Gravity
import android.widget.TextView

/**
 * Палитра — те же цвета, что и в десктопной версии (`ui/styles.py`).
 * Так визуальная айдентика совпадает на обеих платформах.
 */
object Palette {
    val BG = Color.parseColor("#07070C")
    val PANEL = Color.parseColor("#0F1018")
    val SURFACE = Color.parseColor("#14161F")
    val SURFACE_HOVER = Color.parseColor("#1C1F2B")
    val BORDER = Color.parseColor("#1F3A2A")
    val ACCENT = Color.parseColor("#00FF41")
    val ACCENT_DIM = Color.parseColor("#1F7A3A")
    val TEXT = Color.parseColor("#C8FFD8")
    val TEXT_DIM = Color.parseColor("#5F8F70")
    val WARN = Color.parseColor("#FFB000")
    val DANGER = Color.parseColor("#FF0040")
}

/** Значок состояния маршрута — как индикатор у адресной строки на десктопе. */
object RouteMark {
    const val TOR = "🧅"
    const val WARN = "◍"
    const val BLOCKED = "⛔"
}

const val MONO = "monospace"

/** Тег для logcat: по нему видно поведение приложения на устройстве. */
const val TAG = "GhostBrowser"

fun Context.dp(value: Int): Int = TypedValue.applyDimension(
    TypedValue.COMPLEX_UNIT_DIP,
    value.toFloat(),
    resources.displayMetrics,
).toInt()

/** Скруглённый фон с рамкой — базовый элемент здешнего оформления. */
fun rounded(
    fill: Int,
    stroke: Int,
    radiusDp: Int,
    strokeWidthDp: Int = 1,
    context: Context,
): GradientDrawable = GradientDrawable().apply {
    setColor(fill)
    cornerRadius = context.dp(radiusDp).toFloat()
    setStroke(context.dp(strokeWidthDp), stroke)
}

/** Кнопка-иконка в верхней панели. */
fun Context.navButton(label: String, onClick: () -> Unit): TextView =
    TextView(this).apply {
        text = label
        textSize = 15f
        gravity = Gravity.CENTER
        typeface = Typeface.MONOSPACE
        setTextColor(Palette.ACCENT)
        background = rounded(Palette.SURFACE, Palette.ACCENT_DIM, 6, context = this@navButton)
        setPadding(dp(10), dp(6), dp(10), dp(6))
        isClickable = true
        isFocusable = true
        setOnClickListener { onClick() }
    }

/**
 * «Таблетка» состояния в нижней строке.
 *
 * Обязательно одна строка: чипы делят строку со статусом, и если разрешить
 * перенос, статус сжимается до пикселя, а его текст разворачивается по буквам —
 * нижняя панель вырастает на две трети экрана (реальный баг на телефоне).
 */
fun Context.chip(label: String, color: Int): TextView =
    TextView(this).apply {
        text = label
        textSize = 10.5f
        typeface = Typeface.MONOSPACE
        setTextColor(color)
        background = rounded(Palette.SURFACE, Palette.BORDER, 8, context = this@chip)
        setPadding(dp(8), dp(2), dp(8), dp(2))
        maxLines = 1
        ellipsize = android.text.TextUtils.TruncateAt.END
        maxWidth = (resources.displayMetrics.widthPixels * 0.5f).toInt()
    }
