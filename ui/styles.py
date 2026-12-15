"""Тёмная «хакерская» тема: палитра, стили окна и внутренние страницы.

Стиль проекта: почти чёрный фон, неоново-зелёный акцент, моноширинный шрифт,
тонкие рамки и «свечение» за счёт подсветки границ (в Qt Stylesheet нет
box-shadow, поэтому glow имитируется цветом рамки и фоном при наведении).

Здесь три слоя:

* :data:`HACKER_STYLE` — стиль всего окна (панели, вкладки, меню, диалоги);
* палитра (:data:`BG`, :data:`ACCENT`, …) — общие цвета для виджетов и оверлеев;
* шаблоны внутренних страниц: стартовая, «трафик заблокирован», ошибка загрузки.
"""

from __future__ import annotations

# ======================================================================
# Палитра
# ======================================================================
BG = "#07070c"           # фон окна
PANEL = "#0f1018"        # панели
SURFACE = "#14161f"      # поля ввода, элементы списков
SURFACE_HOVER = "#1c1f2b"
BORDER = "#1f3a2a"       # спокойная рамка
ACCENT = "#00ff41"       # неоново-зелёный
ACCENT_DIM = "#1f7a3a"
ACCENT_SOFT = "rgba(0, 255, 65, 0.12)"
TEXT = "#c8ffd8"         # основной текст
TEXT_DIM = "#5f8f70"     # второстепенный текст
WARN = "#ffb000"
DANGER = "#ff0040"

#: Цвета индикатора состояния (используются в виджетах и оверлеях).
SEVERITY_COLORS = {
    "ok": ACCENT,
    "warn": WARN,
    "error": DANGER,
}

#: Моноширинный стек: сначала код-шрифты, затем системные.
MONO = '"JetBrains Mono", "Fira Code", "Cascadia Code", "DejaVu Sans Mono", monospace'

HACKER_STYLE = f"""
/* ---------- Базовое ---------- */
QMainWindow, QDialog {{
    background-color: {BG};
    color: {TEXT};
}}
QWidget {{
    color: {TEXT};
    font-family: {MONO};
    font-size: 12px;
}}
QLabel {{
    background: transparent;
}}
QToolTip {{
    background-color: {SURFACE};
    color: {ACCENT};
    border: 1px solid {ACCENT_DIM};
    padding: 4px 6px;
}}

/* ---------- Верхняя панель ---------- */
#topPanel {{
    background-color: {PANEL};
    border-bottom: 1px solid {ACCENT_DIM};
}}
#topPanel QLabel {{
    color: {ACCENT};
}}

/* ---------- Строка состояния ---------- */
#statusPanel {{
    background-color: {PANEL};
    border-top: 1px solid {BORDER};
}}
#statusPanel QLabel {{
    color: {TEXT_DIM};
}}
#statusText {{
    color: {TEXT};
}}
#stateChip {{
    color: {ACCENT};
    font-size: 15px;
    padding: 0 2px;
}}
#severityDot {{
    font-size: 15px;
}}

/* ---------- Адресная строка ---------- */
QLineEdit {{
    background-color: {SURFACE};
    color: {ACCENT};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 7px 10px;
    selection-background-color: {ACCENT};
    selection-color: {BG};
}}
QLineEdit:hover {{
    border: 1px solid {ACCENT_DIM};
}}
QLineEdit:focus {{
    border: 1px solid {ACCENT};
    background-color: {SURFACE_HOVER};
}}
QLineEdit:disabled {{
    color: {TEXT_DIM};
    border: 1px solid {BORDER};
}}
QLineEdit[placeholderText] {{
    color: {TEXT_DIM};
}}

/* ---------- Кнопки ---------- */
QPushButton {{
    background-color: {SURFACE};
    color: {ACCENT};
    border: 1px solid {ACCENT_DIM};
    border-radius: 6px;
    padding: 7px 12px;
    font-weight: bold;
}}
QPushButton:hover {{
    background-color: {ACCENT_SOFT};
    border: 1px solid {ACCENT};
    color: {ACCENT};
}}
QPushButton:pressed {{
    background-color: {ACCENT};
    color: {BG};
}}
QPushButton:checked {{
    background-color: {ACCENT};
    color: {BG};
    border: 1px solid {ACCENT};
}}
QPushButton:disabled {{
    background-color: #0b0c12;
    color: {ACCENT_DIM};
    border: 1px solid {BORDER};
}}
#navButton {{
    padding: 5px 9px;
    min-width: 18px;
    font-size: 13px;
}}
#primaryButton {{
    border: 1px solid {ACCENT};
    background-color: {ACCENT_SOFT};
}}
#dangerButton {{
    background-color: #2a0b14;
    color: {DANGER};
    border: 1px solid {DANGER};
}}
#dangerButton:hover {{
    background-color: {DANGER};
    color: #ffffff;
}}

/* ---------- Вкладки ---------- */
QTabWidget::pane {{
    border: none;
    border-top: 1px solid {BORDER};
    background-color: {BG};
}}
QTabBar {{
    background-color: {PANEL};
    qproperty-drawBase: 0;
}}
QTabBar::tab {{
    background-color: {PANEL};
    color: {TEXT_DIM};
    border: 1px solid transparent;
    border-bottom: none;
    padding: 7px 14px;
    margin-right: 2px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    font-size: 11px;
}}
QTabBar::tab:hover:!selected {{
    background-color: {SURFACE_HOVER};
    color: {TEXT};
}}
QTabBar::tab:selected {{
    background-color: {SURFACE};
    color: {ACCENT};
    border: 1px solid {ACCENT_DIM};
    border-bottom: 2px solid {ACCENT};
}}
QTabBar::close-button {{
    subcontrol-position: right;
    padding: 1px;
}}
QTabBar::close-button:hover {{
    background-color: {DANGER};
    border-radius: 3px;
}}

/* ---------- Прогресс и разделители ---------- */
QProgressBar {{
    background-color: {PANEL};
    border: none;
    height: 3px;
    text-align: center;
}}
QProgressBar::chunk {{
    background-color: {ACCENT};
}}
QFrame[frameShape="4"], QFrame[frameShape="5"] {{
    color: {BORDER};
}}

/* ---------- Флажки ---------- */
QCheckBox {{
    color: {WARN};
    padding: 4px 2px;
    spacing: 6px;
}}
QCheckBox:hover {{
    color: {ACCENT};
}}
QCheckBox::indicator {{
    width: 13px;
    height: 13px;
    border: 1px solid {WARN};
    border-radius: 3px;
    background-color: {SURFACE};
}}
QCheckBox::indicator:hover {{
    border: 1px solid {ACCENT};
}}
QCheckBox::indicator:checked {{
    background-color: {WARN};
    border: 1px solid {WARN};
}}

/* ---------- Меню ---------- */
QMenuBar {{
    background-color: {BG};
    color: {ACCENT};
    padding: 2px;
}}
QMenuBar::item {{
    padding: 5px 10px;
    border-radius: 4px;
}}
QMenuBar::item:selected {{
    background-color: {ACCENT_SOFT};
    color: {ACCENT};
}}
QMenu {{
    background-color: {PANEL};
    color: {TEXT};
    border: 1px solid {ACCENT_DIM};
    border-radius: 6px;
    padding: 5px;
}}
QMenu::item {{
    padding: 6px 22px 6px 12px;
    border-radius: 4px;
}}
QMenu::item:selected {{
    background-color: {ACCENT_SOFT};
    color: {ACCENT};
}}
QMenu::separator {{
    height: 1px;
    background: {BORDER};
    margin: 4px 8px;
}}

/* ---------- Поля, списки, диалоги ---------- */
QTextEdit, QPlainTextEdit, QListWidget, QTreeWidget, QTableWidget {{
    background-color: {SURFACE};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 4px;
    selection-background-color: {ACCENT_SOFT};
    selection-color: {ACCENT};
}}
QListWidget::item {{
    padding: 5px 6px;
    border-radius: 4px;
}}
QListWidget::item:hover {{
    background-color: {SURFACE_HOVER};
}}
QListWidget::item:selected {{
    background-color: {ACCENT_SOFT};
    color: {ACCENT};
}}
QSpinBox, QDoubleSpinBox, QComboBox {{
    background-color: {SURFACE};
    color: {ACCENT};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 5px 8px;
    min-width: 60px;
}}
QSpinBox:focus, QComboBox:focus {{
    border: 1px solid {ACCENT};
}}
QSpinBox::up-button, QSpinBox::down-button {{
    background-color: {PANEL};
    border: none;
    width: 16px;
}}
QSpinBox::up-arrow {{
    image: none;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-bottom: 5px solid {ACCENT};
}}
QSpinBox::down-arrow {{
    image: none;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid {ACCENT};
}}
QComboBox QAbstractItemView {{
    background-color: {PANEL};
    color: {TEXT};
    border: 1px solid {ACCENT_DIM};
    selection-background-color: {ACCENT_SOFT};
    selection-color: {ACCENT};
}}
QDialog QLabel {{
    color: {TEXT};
}}
QDialogButtonBox QPushButton {{
    min-width: 84px;
}}
QGroupBox {{
    border: 1px solid {BORDER};
    border-radius: 6px;
    margin-top: 12px;
    padding-top: 8px;
    color: {ACCENT};
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
}}

/* ---------- Полосы прокрутки ---------- */
QScrollBar:vertical {{
    background: {BG};
    width: 10px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background: {SURFACE_HOVER};
    border: 1px solid {ACCENT_DIM};
    border-radius: 5px;
    min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{
    background: {ACCENT_SOFT};
    border: 1px solid {ACCENT};
}}
QScrollBar:horizontal {{
    background: {BG};
    height: 10px;
    margin: 0;
}}
QScrollBar::handle:horizontal {{
    background: {SURFACE_HOVER};
    border: 1px solid {ACCENT_DIM};
    border-radius: 5px;
    min-width: 24px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {ACCENT_SOFT};
    border: 1px solid {ACCENT};
}}
QScrollBar::add-line, QScrollBar::sub-line {{
    height: 0;
    width: 0;
}}
QScrollBar::add-page, QScrollBar::sub-page {{
    background: transparent;
}}
"""


# ======================================================================
# Внутренние страницы
# ======================================================================
#: Общий каркас страниц: тёмный фон, сетка, свечение по краям.
_PAGE_CSS = f"""
  * {{ box-sizing: border-box; }}
  html, body {{ height: 100%; }}
  body {{
    margin: 0; padding: 0;
    background-color: {BG};
    background-image:
      radial-gradient(circle at 50% 0%, rgba(0,255,65,.10), transparent 55%),
      linear-gradient(rgba(0,255,65,.045) 1px, transparent 1px),
      linear-gradient(90deg, rgba(0,255,65,.045) 1px, transparent 1px);
    background-size: 100% 100%, 42px 42px, 42px 42px;
    color: {TEXT};
    font-family: {MONO};
    font-size: 14px;
  }}
  .wrap {{
    max-width: 700px; margin: 0 auto; padding: 9vh 24px 40px;
    text-align: center;
  }}
  .art {{ width: 190px; height: auto; opacity: .9;
          filter: drop-shadow(0 0 18px rgba(0,255,65,.35)); }}
  .logo {{ width: 132px; height: auto;
           filter: drop-shadow(0 0 16px rgba(0,255,65,.4)); }}
  h1 {{ font-size: 19px; letter-spacing: 4px; margin: 14px 0 6px;
        color: {ACCENT}; text-shadow: 0 0 12px rgba(0,255,65,.55); }}
  .sub {{ color: {TEXT_DIM}; font-size: 12px; letter-spacing: 1px;
          margin-bottom: 28px; }}
  .status {{ font-size: 13px; margin-bottom: 26px; }}
  .status.ok {{ color: {ACCENT}; }}
  .status.bad {{ color: {WARN}; }}
  .links {{ display: flex; flex-wrap: wrap; gap: 10px; justify-content: center; }}
  a.btn {{
    display: inline-block; padding: 9px 15px; font-size: 12px;
    border: 1px solid {ACCENT_DIM}; border-radius: 6px;
    color: {ACCENT}; text-decoration: none; background: rgba(0,255,65,.05);
    transition: background .12s, border-color .12s, box-shadow .12s;
  }}
  a.btn:hover {{
    background: rgba(0,255,65,.16); border-color: {ACCENT};
    box-shadow: 0 0 14px rgba(0,255,65,.28);
  }}
  .hint {{ margin-top: 32px; color: {TEXT_DIM}; font-size: 11.5px; line-height: 1.9; }}
  code {{
    color: {ACCENT}; background: {SURFACE}; border: 1px solid {BORDER};
    padding: 1px 5px; border-radius: 4px; font-size: 11.5px;
  }}
  .box {{
    text-align: left; border: 1px solid {BORDER}; border-left: 3px solid {ACCENT};
    border-radius: 6px; background: rgba(20,22,31,.75);
    padding: 14px 16px; margin: 18px 0; line-height: 1.6; font-size: 12.5px;
  }}
  .box.warn {{ border-left-color: {WARN}; }}
  .box.danger {{ border-left-color: {DANGER}; }}
  p {{ line-height: 1.6; }}
"""


# ----------------------------------------------------------------------
# Стартовая страница
# ----------------------------------------------------------------------
_START_TEMPLATE = """
<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>Новая вкладка</title>
<style>
__PAGE_CSS__
  .art-bg {
    position: fixed; inset: 0; pointer-events: none; z-index: 0;
    background-repeat: no-repeat; background-position: center 18%;
    background-size: 38vw auto; opacity: .06;
  }
  .wrap { position: relative; z-index: 1; }
</style>
</head>
<body>
<div class="art-bg" style="background-image:url('__ART__')"></div>
<div class="wrap">
  __LOGO__
  <h1>GHOST BROWSER</h1>
  <div class="sub">анонимный браузер · PySide6 · Tor</div>
  <div class="status __TORCLASS__">__TORLINE__</div>
  <div class="links">
    <a class="btn" href="https://duckduckgo.com/">▸ DuckDuckGo</a>
    <a class="btn" href="https://check.torproject.org/">▸ Проверить Tor</a>
    <a class="btn" href="https://en.wikipedia.org/">▸ Wikipedia</a>
    <a class="btn" href="https://github.com/aether-st">▸ Aether Studio</a>
  </div>
  <div class="hint">
    Введите адрес или поисковый запрос в строке сверху<br>
    <code>Ctrl+T</code> новая вкладка &nbsp;·&nbsp; <code>Ctrl+L</code> адресная строка
    &nbsp;·&nbsp; <code>Ctrl+W</code> закрыть &nbsp;·&nbsp; <code>Ctrl+G</code> призрак
  </div>
</div>
</body>
</html>
"""


def start_page_html(
    logo_data_uri: str = "",
    tor_line: str = "",
    tor_ok: bool = False,
    art_data_uri: str = "",
) -> str:
    """HTML стартовой страницы новой вкладки."""
    logo_tag = (
        f'<img class="logo" src="{logo_data_uri}" alt="Ghost Browser">'
        if logo_data_uri
        else '<div style="font-size:64px">👻</div>'
    )
    html = _START_TEMPLATE.replace("__PAGE_CSS__", _PAGE_CSS)
    html = html.replace("__LOGO__", logo_tag)
    html = html.replace("__ART__", art_data_uri or logo_data_uri)
    html = html.replace("__TORLINE__", tor_line or "состояние Tor неизвестно")
    html = html.replace("__TORCLASS__", "ok" if tor_ok else "bad")
    return html


# ----------------------------------------------------------------------
# Заглушка fail-closed
# ----------------------------------------------------------------------
_BLOCKED_TEMPLATE = """
<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>Трафик заблокирован</title>
<style>
__PAGE_CSS__
  h1 { color: #ff0040; text-shadow: 0 0 12px rgba(255,0,64,.5); }
</style>
</head>
<body>
<div class="wrap">
  __LOGO__
  <h1>СОЕДИНЕНИЕ ЗАБЛОКИРОВАНО</h1>
  <div class="sub">fail-closed: трафик не выпускается наружу</div>
  <div class="box danger">
    Tor не запущен или его работа не подтверждена, поэтому Ghost Browser
    не выпускает трафик напрямую — иначе ваш реальный IP оказался бы в сети.
  </div>
  <div class="box">
    <b>Что делать:</b><br>
    1. Установите Tor: <code>./scripts/fetch_tor.sh</code><br>
    2. Нажмите <code>Ctrl+Shift+R</code> — «Проверить Tor»<br>
    3. В заблокированной сети браузер сам перейдёт на мост Snowflake
  </div>
  <div class="box warn">
    Осознанно продолжить без Tor можно чекбоксом
    <code>«Разрешить без Tor»</code> — это раскрывает ваш IP.
  </div>
</div>
</body>
</html>
"""


def blocked_page_html(logo_data_uri: str = "") -> str:
    """HTML страницы-заглушки, при желании с логотипом проекта."""
    logo_tag = (
        f'<img class="logo" src="{logo_data_uri}" alt="Ghost Browser">'
        if logo_data_uri
        else '<div style="font-size:56px">👻</div>'
    )
    return _BLOCKED_TEMPLATE.replace("__PAGE_CSS__", _PAGE_CSS).replace(
        "__LOGO__", logo_tag
    )


#: Заглушка без логотипа — на случай, если файл не найден.
BLOCKED_PAGE_HTML = blocked_page_html()


# ----------------------------------------------------------------------
# Ошибка загрузки
# ----------------------------------------------------------------------
_ERROR_TEMPLATE = """
<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>Не удалось открыть страницу</title>
<style>
__PAGE_CSS__
  h1 { color: #ffb000; text-shadow: 0 0 12px rgba(255,176,0,.45); }
</style>
</head>
<body>
<div class="wrap">
  __LOGO__
  <h1>СТРАНИЦА НЕ ОТКРЫЛАСЬ</h1>
  <div class="sub">запрос не дошёл или был отклонён</div>
  <div class="box warn">
    <b>Адрес:</b> <code>__URL__</code><br>
    <b>Причина:</b> __REASON__
  </div>
  <div class="box">
    Если Tor ещё подключается — подождите и нажмите <code>Ctrl+R</code>.
    Состояние Tor видно в строке внизу окна.
  </div>
</div>
</body>
</html>
"""


def error_page_html(url: str, reason: str, logo_data_uri: str = "") -> str:
    """HTML страницы ошибки загрузки."""
    logo_tag = (
        f'<img class="logo" src="{logo_data_uri}" alt="Ghost Browser">'
        if logo_data_uri
        else '<div style="font-size:48px">👻</div>'
    )
    html = _ERROR_TEMPLATE.replace("__PAGE_CSS__", _PAGE_CSS)
    html = html.replace("__LOGO__", logo_tag)
    html = html.replace("__URL__", url)
    html = html.replace("__REASON__", reason)
    return html
