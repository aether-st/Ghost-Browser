"""Маскировка отпечатка браузера — с честными границами возможностей.

Что было не так
---------------
``FingerprintManager.randomize()`` менял **только User-Agent** и применял его
к ``defaultProfile``, который к тому моменту уже был создан. Про canvas,
WebGL, шрифты, таймзону, разрешение экрана и ``navigator`` речи не шло.

Честно о результате: Qt WebEngine (Chromium без патчей Tor Browser) остаётся
хорошо различимым. Никакая правка одной строки User-Agent этого не меняет —
настоящую защиту от fingerprinting даёт Tor Browser, а не этот модуль.

Почему User-Agent больше не выбирается случайно
-----------------------------------------------
В прежнем списке было две строки Firefox, а движок — Chromium (Qt WebEngine).
Браузер, который *представляется* Firefox, но ведёт себя как Chromium,
отличается от всех сразу: его выдают ``navigator.userAgentData``, объект
``window.chrome``, Client Hints и поведение движка. Случайный выбор из четырёх
строк делал каждого пользователя уникальным — то есть ровно наоборот цели.

Теперь User-Agent **один для всех** и совпадает с движком: берём строку самого
Qt WebEngine и убираем из неё маркер ``QtWebEngine/<версия>``, по которому нас
видно как «не обычный Chrome». Версия Chromium остаётся настоящей, поэтому она
сходится с Client Hints и с возможностями движка.

Что модуль делает полезного
---------------------------
* Выдаёт профилю согласованный User-Agent (и не трогает уже созданный).
* Даёт JS-скрипты для принудительного отключения WebRTC (реальная утечка
  локального IP) и для отказа от части API, используемых для слежки.
"""

from __future__ import annotations

import re

#: Маркер движка, по которому нас отличают от обычного Chrome.
QT_ENGINE_MARKER = re.compile(r"\s*QtWebEngine/[\d.]+")

#: Запасная строка, если движок не отдал User-Agent: обычный Linux Chrome.
FALLBACK_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/140.0.0.0 Safari/537.36"
)


def sanitize_user_agent(engine_user_agent: str | None) -> str:
    """Убрать из User-Agent движка маркер QtWebEngine.

    Версию Chrome не подменяем: она должна совпадать с движком, иначе строка
    начнёт противоречить Client Hints и возможностям браузера.

    >>> sanitize_user_agent("Mozilla/5.0 QtWebEngine/6.140.0 Chrome/140.0.0.0")
    'Mozilla/5.0 Chrome/140.0.0.0'
    """
    cleaned = QT_ENGINE_MARKER.sub("", str(engine_user_agent or ""))
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned or FALLBACK_USER_AGENT


def webrtc_hardening_script() -> str:
    """JS, полностью убирающий WebRTC из страницы.

    WebRTC умеет узнавать локальный и публичный IP в обход прокси — это
    классическая утечка в «анонимных» браузерах. Настроек Qt недостаточно
    (``WebRTCPublicInterfacesOnly`` только ограничивает интерфейсы), поэтому
    объекты удаляются на уровне страницы до выполнения её кода.
    """
    return """
(() => {
  const kill = (name) => {
    try {
      Object.defineProperty(window, name, {
        value: undefined,
        configurable: false,
        writable: false,
      });
    } catch (e) { /* некоторые движки не дают переопределить — не критично */ }
  };
  kill('RTCPeerConnection');
  kill('webkitRTCPeerConnection');
  kill('RTCDataChannel');
  try {
    if (navigator.mediaDevices) {
      Object.defineProperty(navigator, 'mediaDevices', {
        value: undefined,
        configurable: false,
      });
    }
  } catch (e) {}
})();
"""


def permission_deny_script() -> str:
    """JS, отклоняющий запросы геолокации и прочих «уточняющих» API."""
    return """
(() => {
  const deny = () => Promise.reject(new Error('denied by Ghost Browser'));
  try {
    Object.defineProperty(navigator, 'geolocation', {
      value: { getCurrentPosition: deny, watchPosition: deny, clearWatch() {} },
      configurable: false,
    });
  } catch (e) {}
  try {
    if (navigator.permissions && navigator.permissions.query) {
      const original = navigator.permissions.query.bind(navigator.permissions);
      navigator.permissions.query = (params) => {
        if (params && ['geolocation', 'camera', 'microphone', 'notifications']
            .includes(params.name)) {
          return Promise.resolve({ state: 'denied', onchange: null });
        }
        return original(params);
      };
    }
  } catch (e) {}
})();
"""


class FingerprintManager:
    """Согласованный User-Agent вместо случайных подмен.

    В отличие от прежней версии, метод :meth:`apply` принимает профиль явно:
    менять UA у уже созданного ``defaultProfile`` бессмысленно, потому что
    страницы к этому моменту могли уже отправить запросы.
    """

    def apply(self, profile, user_agent: str | None = None) -> str:
        """Выставить User-Agent на **новом** профиле. Возвращает итоговую строку.

        По умолчанию берём строку самого движка и убираем маркер QtWebEngine.
        Мы намеренно **не** выдаём каждому пользователю свою строку: уникальный
        User-Agent — это ещё один признак, по которому нас отличают.
        """
        chosen = user_agent or sanitize_user_agent(profile.httpUserAgent())
        profile.setHttpUserAgent(chosen)
        return chosen

    @staticmethod
    def limitations() -> str:
        """Честный список того, что НЕ маскируется."""
        return (
            "Не маскируется: canvas, WebGL, аудио-отпечаток, список шрифтов,\n"
            "таймзона и язык, разрешение экрана и глубина цвета, поведение\n"
            "мыши и клавиатуры. User-Agent у нас теперь одинаковый у всех и\n"
            "совпадает с движком, но это лишь убирает лишний признак — сам\n"
            "отпечаток остаётся. Для реальной защиты нужен Tor Browser."
        )


def watermark_script(data_uri: str, opacity: float = 0.06) -> str:
    """JS-скрипт, рисующий логотип-арт фоном на каждой странице.

    Знак добавляется отдельным слоем ``position: fixed`` с
    ``pointer-events: none``, поэтому он не перехватывает клики. Слой
    возвращается на место, если сайт перерисовал документ (SPA).

    Важно понимать: это меняет отрисовку страниц и добавляет заметную
    особенность — сайт может обнаружить такой слой. Для анонимности это
    скорее минус, поэтому знак включается настройкой ``watermark``.
    """
    if not data_uri:
        return "/* водяной знак отключён: арт не найден */"
    return (
        "(() => {\n"
        f"  const SRC = '{data_uri}';\n"
        "  const ID = '__ghost_watermark__';\n"
        "  const apply = () => {\n"
        "    const root = document.body || document.documentElement;\n"
        "    if (!root || document.getElementById(ID)) return;\n"
        "    const div = document.createElement('div');\n"
        "    div.id = ID;\n"
        "    div.setAttribute('aria-hidden', 'true');\n"
        "    div.style.cssText = [\n"
        "      'position:fixed', 'inset:0', 'pointer-events:none',\n"
        "      'z-index:2147483000',\n"
        f"      'opacity:{opacity}',\n"
        "      \"background-image:url('\" + SRC + \"')\",\n"
        "      'background-repeat:no-repeat',\n"
        "      'background-position:center center',\n"
        "      'background-size:min(40vw, 460px) auto'\n"
        "    ].join(';');\n"
        "    root.appendChild(div);\n"
        "  };\n"
        "  const start = () => {\n"
        "    apply();\n"
        "    window.addEventListener('load', apply);\n"
        "    try {\n"
        "      new MutationObserver(() => {\n"
        "        if (!document.getElementById(ID)) apply();\n"
        "      }).observe(document.documentElement, {childList: true});\n"
        "    } catch (e) {}\n"
        "  };\n"
        "  if (document.readyState === 'loading') {\n"
        "    document.addEventListener('DOMContentLoaded', start);\n"
        "  } else { start(); }\n"
        "})();\n"
    )
