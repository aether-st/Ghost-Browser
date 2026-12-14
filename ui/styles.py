"""Тёмная «хакерская» тема оформления.

Дополнено относительно исходной версии: индикатор состояния Tor, неактивные
кнопки и чекбокс, чтобы «режим без Tor» нельзя было включить незаметно.
"""

#: Цвета индикатора состояния.
SEVERITY_COLORS = {
    "ok": "#00ff41",     # всё подтверждено
    "warn": "#ffb000",   # запущено, но не подтверждено
    "error": "#ff0040",  # не работает / заблокировано
}

HACKER_STYLE = """
    QMainWindow {
        background-color: #0a0a0f;
        color: #00ff41;
    }
    QWidget {
        color: #00ff41;
    }
    QLineEdit {
        background-color: #1a1a2e;
        color: #00ff41;
        border: 1px solid #00ff41;
        padding: 8px;
        font-size: 14px;
        border-radius: 4px;
    }
    QLineEdit:focus {
        border: 2px solid #00ff41;
    }
    QPushButton {
        background-color: #1a1a2e;
        color: #00ff41;
        border: 1px solid #00ff41;
        padding: 8px 14px;
        border-radius: 4px;
        font-weight: bold;
    }
    QPushButton:hover {
        background-color: #00ff41;
        color: #0a0a0f;
    }
    QPushButton:disabled {
        background-color: #12121c;
        color: #3a5a44;
        border: 1px solid #3a5a44;
    }
    QCheckBox {
        color: #ffb000;
        padding: 4px;
    }
    QCheckBox::indicator {
        width: 14px;
        height: 14px;
        border: 1px solid #ffb000;
        background-color: #1a1a2e;
    }
    QCheckBox::indicator:checked {
        background-color: #ffb000;
    }
    QTabWidget::pane {
        border: 1px solid #00ff41;
        background-color: #0a0a0f;
    }
    QTabBar::tab {
        background-color: #1a1a2e;
        color: #00ff41;
        padding: 8px 16px;
        border: 1px solid #00ff41;
        border-bottom: none;
        border-top-left-radius: 4px;
        border-top-right-radius: 4px;
    }
    QTabBar::tab:selected {
        background-color: #00ff41;
        color: #0a0a0f;
    }
    QTabBar::tab:hover:!selected {
        background-color: #2a2a3e;
    }
    QProgressBar {
        background-color: #1a1a2e;
        border: 1px solid #00ff41;
        border-radius: 4px;
        height: 4px;
    }
    QProgressBar::chunk {
        background-color: #00ff41;
        border-radius: 4px;
    }
    QMenuBar {
        background-color: #0a0a0f;
        color: #00ff41;
    }
    QMenuBar::item:selected {
        background-color: #1a1a2e;
    }
    QMenu {
        background-color: #0a0a0f;
        color: #00ff41;
        border: 1px solid #00ff41;
    }
    QMenu::item:selected {
        background-color: #1a1a2e;
    }
    QTextEdit, QPlainTextEdit {
        background-color: #12121c;
        color: #00ff41;
        border: 1px solid #00ff41;
    }
    QScrollBar:vertical {
        background: #0a0a0f;
        width: 10px;
    }
    QScrollBar::handle:vertical {
        background: #1a1a2e;
        border: 1px solid #00ff41;
    }
"""

#: Страница, которой подменяется любой адрес, когда трафик заблокирован
#: (fail-closed: Tor недоступен и работа без него не разрешена).
_BLOCKED_TEMPLATE = """
<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>Трафик заблокирован</title>
<style>
  body { background:#0a0a0f; color:#ff0040; font-family: monospace; padding:40px; }
  .wrap { max-width: 620px; margin: 0 auto; text-align: center; }
  .logo { width: 128px; height: auto; opacity: .95; margin-bottom: 12px; }
  h1 { font-size: 22px; }
  p { color:#c8ffd8; line-height: 1.5; text-align: left; }
  code { color:#00ff41; background:#1a1a2e; padding:2px 6px; border-radius:3px; }
  .warn { color:#ffb000; }
</style>
</head>
<body>
<div class="wrap">
  __LOGO__
  <h1>🧅 Соединение заблокировано</h1>
  <p>Tor не запущен или его работа не подтверждена, поэтому Ghost Browser
  не выпускает трафик напрямую — иначе ваш реальный IP оказался бы в сети.</p>
  <p>Что делать: установите и запустите Tor (см. <code>README.md</code>),
  затем нажмите <code>🔄 Проверить Tor</code>.</p>
  <p class="warn">Осознанно продолжить без Tor можно чекбоксом
  <code>«Разрешить без Tor»</code> — это небезопасно и раскрывает ваш IP.</p>
</div>
</body>
</html>
"""


def blocked_page_html(logo_data_uri: str = "") -> str:
    """HTML страницы-заглушки, при желании с логотипом проекта."""
    if logo_data_uri:
        logo_tag = f'<img class="logo" src="{logo_data_uri}" alt="Ghost Browser">'
    else:
        logo_tag = '<div style="font-size:56px">👻</div>'
    return _BLOCKED_TEMPLATE.replace("__LOGO__", logo_tag)


#: Заглушка без логотипа — на случай, если файл не найден.
BLOCKED_PAGE_HTML = blocked_page_html()



#: Шаблон стартовой страницы новой вкладки.
_START_TEMPLATE = """
<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>Новая вкладка</title>
<style>
  body { background:#0a0a0f; color:#00ff41; font-family: monospace;
         margin:0; padding:0; }
  .wrap { max-width: 700px; margin: 6vh auto 0; text-align: center; }
  .logo { width: 150px; height:auto; }
  h1 { font-size: 20px; letter-spacing: 2px; margin: 10px 0 4px; }
  .tor { color:#9fd8b0; font-size: 13px; margin-bottom: 26px; }
  .tor.bad { color:#ffb000; }
  .links { display:flex; flex-wrap:wrap; gap:10px; justify-content:center; }
  a { display:inline-block; padding:10px 16px; border:1px solid #00ff41;
      border-radius:5px; color:#00ff41; text-decoration:none; font-size:13px; }
  a:hover { background:#00ff41; color:#0a0a0f; }
  .hint { margin-top:30px; color:#5f8f70; font-size:12px; line-height:1.6; }
  code { color:#00ff41; }
</style>
</head>
<body>
<div class="wrap">
  __LOGO__
  <h1>GHOST BROWSER</h1>
  <div class="tor __TORCLASS__">__TORLINE__</div>
  <div class="links">
    <a href="https://duckduckgo.com/">DuckDuckGo</a>
    <a href="https://check.torproject.org/">Проверить Tor</a>
    <a href="https://en.wikipedia.org/">Wikipedia</a>
    <a href="https://github.com/aether-st">Aether Studio</a>
  </div>
  <div class="hint">
    Введите адрес или поисковый запрос в строке сверху.<br>
    <code>Ctrl+T</code> — новая вкладка, <code>Ctrl+L</code> — адресная строка,
    <code>Ctrl+W</code> — закрыть вкладку.
  </div>
</div>
</body>
</html>
"""


def start_page_html(logo_data_uri: str = "", tor_line: str = "", tor_ok: bool = False) -> str:
    """HTML стартовой страницы новой вкладки."""
    if logo_data_uri:
        logo_tag = f'<img class="logo" src="{logo_data_uri}" alt="Ghost Browser">'
    else:
        logo_tag = '<div style="font-size:64px">👻</div>'
    html = _START_TEMPLATE.replace("__LOGO__", logo_tag)
    html = html.replace("__TORLINE__", tor_line or "состояние Tor неизвестно")
    html = html.replace("__TORCLASS__", "" if tor_ok else "bad")
    return html


#: Шаблон страницы ошибки загрузки.
_ERROR_TEMPLATE = """
<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>Не удалось открыть страницу</title>
<style>
  body { background:#0a0a0f; color:#ffb000; font-family: monospace; padding:40px; }
  .wrap { max-width: 640px; margin: 0 auto; }
  .logo { width: 96px; height:auto; margin-bottom: 10px; }
  h1 { font-size: 20px; }
  p { color:#c8ffd8; line-height:1.5; }
  code { color:#00ff41; background:#1a1a2e; padding:2px 6px; border-radius:3px;
         word-break: break-all; }
</style>
</head>
<body>
<div class="wrap">
  __LOGO__
  <h1>⚠️ Не удалось открыть страницу</h1>
  <p>Адрес: <code>__URL__</code></p>
  <p>Причина: __REASON__</p>
  <p>Если Tor ещё подключается, подождите и нажмите <code>Ctrl+R</code>.
  Состояние Tor видно в строке внизу окна.</p>
</div>
</body>
</html>
"""


def error_page_html(url: str, reason: str, logo_data_uri: str = "") -> str:
    """HTML страницы ошибки загрузки."""
    if logo_data_uri:
        logo_tag = f'<img class="logo" src="{logo_data_uri}" alt="Ghost Browser">'
    else:
        logo_tag = '<div style="font-size:48px">👻</div>'
    html = _ERROR_TEMPLATE.replace("__LOGO__", logo_tag)
    html = html.replace("__URL__", url)
    html = html.replace("__REASON__", reason)
    return html
