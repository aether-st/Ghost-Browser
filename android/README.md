# Ghost Browser для Android

Отдельный нативный проект (Kotlin + Gradle). Полная документация:
[../docs/ANDROID.md](../docs/ANDROID.md).

## Коротко

* Tor на Android даёт **[Orbot](https://orbot.app/)**; без него браузер
  блокирует трафик (fail-closed), как и десктопная версия.
* `WebView` не умеет SOCKS, поэтому используется HTTP-прокси Orbot (порт 8118)
  через `androidx.webkit.ProxyController`.
* Отдельный проект, потому что **в Qt WebEngine нет поддержки Android** —
  десктопный браузер построен именно на нём.

## Сборка

```bash
# из этой папки
./gradlew assembleDebug        # → app/build/outputs/apk/debug/app-debug.apk
./gradlew bundleRelease        # → app/build/outputs/bundle/release/ (нужен ключ)

# ключ подписи (из корня проекта)
./scripts/make_upload_key.sh
```

Требуется JDK 17, Android SDK с платформой 36 и build-tools 36.
Путь к SDK задаётся в `local.properties` (`sdk.dir=...`) — файл не в репозитории.

## Проверка в эмуляторе

```bash
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb shell am start -n dev.aetherst.ghostbrowser/.MainActivity
adb exec-out screencap -p > /tmp/android.png
```

## Статус

`0.9.0-pre-release`, `targetSdk 36`, `minSdk 29`.
Публикация: [../docs/PLAY_STORE.md](../docs/PLAY_STORE.md).
