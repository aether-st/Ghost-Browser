<img src="assets/logo.png" alt="Ghost Browser" width="200">

# 👻 Ghost Browser

**Демонстрационный браузер с маршрутизацией трафика через Tor.**
Десктоп — Python + PySide6 (Qt WebEngine). Android — Kotlin + WebView.

> ## ⚠️ PRE-RELEASE 0.9.0 — баги ожидаемы
>
> Проект **в активной разработке**. Поведение и настройки могут меняться между
> версиями, возможны падения на отдельных сайтах.
>
> **Это не «90% анонимности» и не замена Tor Browser.** Браузер маршрутизирует
> трафик через Tor и честно показывает состояние, но **не защищает от
> fingerprinting** (canvas, WebGL, шрифты, таймзона) и не изолирует вкладки.
> Подробный разбор — [docs/LIMITATIONS.md](docs/LIMITATIONS.md).
>
> Если нужна настоящая анонимность — используйте
> [Tor Browser](https://www.torproject.org/).

[Документация](docs/README.md) · [Документация онлайн](https://aether-st.github.io/Ghost-Browser/) ·
[Ограничения](docs/LIMITATIONS.md) ·
[Известные проблемы](docs/KNOWN_ISSUES.md) · [Android](docs/ANDROID.md) ·
[Google Play](docs/PLAY_STORE.md) · [Changelog](CHANGELOG.md)

---

## Что это на самом деле

| | |
|---|---|
| **Что делает** | ведёт трафик через Tor, блокирует выход в сеть, когда Tor не подтверждён, чистит свои следы, шифрует историю и пароли |
| **Чего не делает** | не скрывает отпечаток браузера, не изолирует вкладки, не защищает от вредоносного кода, не заменяет Tor Browser |
| **Статус** | pre-release, личный проект студии [Aether Studio](https://github.com/aether-st) |

### Проверенные факты (не обещания)

* **175 автотестов** + 19 проверок интерфейса — `./verify.sh` возвращает 0;
* маршрут через Tor подтверждён на живой сети: `{"IsTor":true,"IP":"192.42.116.x"}`;
* обход DPI-блокировки проверен: bootstrap через мост Snowflake доходит до 100%;
* **Android-версия собрана и запущена в эмуляторе**: приложение работает,
  без Orbot блокирует трафик, страница в режиме «без Tor» реально загружается.

![Окно десктопной версии](docs/screenshot-start.png)

## Быстрый старт (Linux)

```bash
git clone https://github.com/aether-st/Ghost-Browser.git
cd ghost-browser

python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

./scripts/fetch_tor.sh     # Tor и мост Snowflake без прав root
python main.py
```

Если Tor уже установлен системно (`sudo apt install tor`), шаг со скриптом
не нужен. Без Tor браузер запустится, но **будет блокировать трафик** — так
задумано.

Проверка окружения без графики:

```bash
python main.py --doctor
./verify.sh
```

## Android

Отдельный проект в [`android/`](android/README.md): Kotlin + `WebView`.

```bash
cd android
./gradlew assembleDebug        # APK
./gradlew bundleRelease        # AAB для Google Play
```

Отдельным проектом — потому что **в Qt WebEngine нет поддержки Android**,
а десктопный браузер построен на нём. Tor на Android даёт
[Orbot](https://orbot.app/); пока его нет, приложение блокирует трафик.

![Android-версия](docs/screenshot-android.png)

Подробности: [docs/ANDROID.md](docs/ANDROID.md) ·
публикация: [docs/PLAY_STORE.md](docs/PLAY_STORE.md)

## Установка Tor

| Способ | Команда |
|---|---|
| Системный пакет | `sudo apt install tor && sudo systemctl enable --now tor` |
| Без прав root, из подписанного репозитория | `./scripts/fetch_tor.sh` |
| Tor Browser | запустить его — браузер подхватит SOCKS на 9050 |
| Свой бинарник | `GHOST_TOR_BINARY=/путь/к/tor python main.py` |

В сетях с DPI (когда TCP проходит, а TLS-рукопожатие «повисает») браузер сам
переключается на мост Snowflake, если рядом есть `tor/snowflake-client`.

## Что внутри

```
main.py                 точка входа (+ --doctor)
core/                   Tor, приватность, шифрование, история, пароли, версия
ui/                     панели, палитра, сплэш и экран загрузки, логотип
assets/                 logo.png, logo-art.png, нарезанные иконки
android/                отдельный проект для Android (Kotlin + Gradle)
scripts/                установка Tor, иконки, превью, графика для Play
tests/                  175 тестов, включая стражи против старых багов
legacy/                 прежние версии браузера (не используются)
docs/                   документация (см. docs/README.md)
```

## Документация

Полное оглавление — [docs/README.md](docs/README.md). Самое важное:

* [docs/LIMITATIONS.md](docs/LIMITATIONS.md) — почему это не 90% анонимности;
* [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) — что может пойти не так;
* [docs/SECURITY.md](docs/SECURITY.md) — модель угроз и проверяемые инварианты;
* [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — устройство и журнал решений;
* [docs/USAGE.md](docs/USAGE.md) — горячие клавиши, настройки, FAQ;
* [docs/PLAY_STORE.md](docs/PLAY_STORE.md) — требования Google Play;
* [CHANGELOG.md](CHANGELOG.md) — что изменилось и что было исправлено.

## Оформление

Тёмная «хакерская» тема: почти чёрный фон, неоново-зелёный акцент,
моноширинный шрифт, логотип-арт на сплэше, экране загрузки и фоном страниц.

![Сплэш](docs/preview-splash.png)

Отключить водяной знак: `"watermark": false` в
`~/.config/ghost-browser/settings.json`. Учтите: знак сам по себе делает вас
заметнее для сайта.

## Проверка

```bash
./verify.sh     # синтаксис, 175 тестов, диагностика, сборка интерфейса
```

Что именно проверяется и что не покрыто — [docs/TESTING.md](docs/TESTING.md).

## Лицензия и предупреждение

Проект создан в образовательных целях и для изучения технологий анонимности.
Он **не является средством защиты** и не даёт гарантий приватности.
Автор не несёт ответственности за использование программы.
Лицензия: см. [LICENSE](LICENSE).

Это pre-release: **не полагайтесь на него там, где важна безопасность.**
