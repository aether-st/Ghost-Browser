#!/usr/bin/env bash
# Создать upload-ключ для публикации в Google Play.
#
# Ключ подписи — самое ценное в проекте: его потеря означает, что обновлять
# приложение в Play больше нельзя. Поэтому:
#   * ключ создаётся ЛОКАЛЬНО и никогда не попадает в репозиторий;
#   * пароли вводятся вручную и не печатаются в терминал;
#   * сделайте резервную копию .jks и паролей в надёжном месте.
#
# Использование:
#     ./scripts/make_upload_key.sh [путь-к-ключу.jks]

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ANDROID_DIR="$PROJECT_ROOT/android"
KEY_PATH="${1:-$ANDROID_DIR/ghost-upload.jks}"
ALIAS="ghost"

if ! command -v keytool >/dev/null 2>&1; then
    echo "Не найден keytool. Установите JDK 17 и повторите." >&2
    exit 1
fi

if [ -f "$KEY_PATH" ]; then
    echo "Файл уже существует: $KEY_PATH" >&2
    echo "Если хотите пересоздать — удалите его вручную (это необратимо для Play)." >&2
    exit 1
fi

echo "==> Создаю ключ подписи: $KEY_PATH"
echo "    Введите пароль (запомните его — восстановления нет)."
keytool -genkeypair \
    -v \
    -keystore "$KEY_PATH" \
    -alias "$ALIAS" \
    -keyalg RSA \
    -keysize 4096 \
    -validity 10000

cat > "$ANDROID_DIR/keystore.properties" <<EOF
# Файл создан автоматически $(date +%Y-%m-%d). В репозиторий не попадает.
storeFile=$KEY_PATH
storePassword=ВПИШИТЕ_ПАРОЛЬ
keyAlias=$ALIAS
keyPassword=ВПИШИТЕ_ПАРОЛЬ
EOF

cat <<EOF

==> Готово.

Осталось вписать пароли в $ANDROID_DIR/keystore.properties
(файл уже в .gitignore и не будет закоммичен).

Затем:
    cd android && ./gradlew bundleRelease
    # результат: app/build/outputs/bundle/release/app-release.aab

ВАЖНО:
  1. Сделайте резервную копию "$KEY_PATH" и паролей.
  2. Потеря ключа = невозможность обновлять приложение в Google Play.
  3. После первой публикации сменить пакет приложения нельзя.
EOF
