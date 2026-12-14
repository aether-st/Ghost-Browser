"""Маскировка отпечатка браузера — с честными границами возможностей.

Что было не так
---------------
``FingerprintManager.randomize()`` менял **только User-Agent** и применял его
к ``defaultProfile``, который к тому моменту уже был создан. Про canvas,
WebGL, шрифты, таймзону, разрешение экрана и ``navigator`` речи не шло.

Честно о результате: Qt WebEngine (Chromium без патчей Tor Browser) остаётся
хорошо различимым. Подмена одного User-Agent не делает вас «как все» — она
скорее выделяет вас среди настоящих Chrome/Firefox. Настоящую защиту от
fingerprinting даёт Tor Browser, а не этот модуль.

Что модуль делает полезного
---------------------------
* Выдаёт профилю согласованный User-Agent (и не трогает уже созданный).
* Даёт JS-скрипты для принудительного отключения WebRTC (реальная утечка
  локального IP) и для отказа от части API, используемых для слежки.
"""

from __future__ import annotations

import random

#: Актуальные на момент написания связки «ОС + движок».
#: Важно: UA должен соответствовать платформе, иначе он сам становится
#: уникальным маркером (Linux-браузер с UA от macOS — красный флаг).
USER_AGENTS: tuple[str, ...] = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0",
    "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:132.0) Gecko/20100101 Firefox/132.0",
)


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
    """Подбор User-Agent для профиля.

    В отличие от прежней версии, метод :meth:`apply` принимает профиль явно:
    менять UA у уже созданного ``defaultProfile`` бессмысленно, потому что
    страницы к этому моменту могли уже отправить запросы.
    """

    def __init__(self, user_agents: tuple[str, ...] = USER_AGENTS) -> None:
        self.user_agents = user_agents

    def random_user_agent(self) -> str:
        return random.choice(self.user_agents)

    def apply(self, profile, user_agent: str | None = None) -> str:
        """Выставить User-Agent на **новом** профиле. Возвращает выбранный UA."""
        chosen = user_agent or self.random_user_agent()
        profile.setHttpUserAgent(chosen)
        return chosen

    @staticmethod
    def limitations() -> str:
        """Честный список того, что НЕ маскируется."""
        return (
            "Не маскируется: canvas, WebGL, аудио-отпечаток, список шрифтов,\n"
            "таймзона и язык, разрешение экрана и глубина цвета, поведение\n"
            "мыши и клавиатуры. Даже с подменённым User-Agent вы остаётесь\n"
            "отличимы. Для реальной защиты нужен Tor Browser."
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
        "      'background-size:min(46vw, 520px) auto'\n"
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
