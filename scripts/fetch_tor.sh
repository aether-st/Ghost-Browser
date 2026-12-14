#!/usr/bin/env bash
# Установить Tor и клиент Snowflake БЕЗ прав root.
#
# Пакеты берутся из подписанного репозитория дистрибутива через
# `apt-get download` (apt сам проверяет подпись и контрольные суммы),
# затем распаковываются в каталог tor/ рядом с проектом.
#
# Так сделано намеренно: скачивать бинарник Tor со стороннего зеркала
# без проверки подписи — значит получить готовый канал для подмены трафика.
#
# Использование:
#     ./scripts/fetch_tor.sh
#
# После этого браузер найдёт tor/tor и tor/snowflake-client автоматически.

set -euo pipefail

cd "$(dirname "$0")/.." || exit 1
DEST="tor"

PACKAGES=(tor snowflake-client obfs4proxy)
#: Какие файлы из пакетов нужно достать.
EXECUTABLES=(tor snowflake-client obfs4proxy)

if ! command -v apt-get >/dev/null 2>&1; then
    cat >&2 <<'EOF'
Этот скрипт рассчитан на дистрибутивы с apt (Debian/Ubuntu).
Для Fedora/Arch установите Tor системно:
    sudo dnf install tor obfs4
    sudo pacman -S tor obfs4proxy
EOF
    exit 1
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "==> Скачиваю пакеты: ${PACKAGES[*]}"
mkdir -p "$DEST"
if ! (cd "$TMP" && apt-get download "${PACKAGES[@]}"); then
    echo "Не удалось скачать пакеты. Проверьте доступ к репозиторию." >&2
    exit 1
fi

echo "==> Распаковываю"
mkdir -p "$TMP/root"
for deb in "$TMP"/*.deb; do
    dpkg-deb -x "$deb" "$TMP/root"
done

installed=0
for name in "${EXECUTABLES[@]}"; do
    source_path="$(find "$TMP/root" -type f -name "$name" -print -quit 2>/dev/null || true)"
    if [ -z "$source_path" ]; then
        echo "    $name: не найден в пакетах (пропускаю)"
        continue
    fi
    cp "$source_path" "$DEST/$name"
    chmod +x "$DEST/$name"
    echo "    $DEST/$name"
    installed=$((installed + 1))
done

if [ "$installed" -eq 0 ]; then
    echo "Ничего не установлено." >&2
    exit 1
fi

echo
echo "==> Проверка"
[ -x "$DEST/tor" ] && "$DEST/tor" --version | head -1
[ -x "$DEST/snowflake-client" ] && echo "snowflake-client: на месте"

cat <<EOF

Готово. Запуск:
    python main.py

Браузер попробует подключиться напрямую, а если сеть блокирует Tor —
автоматически перейдёт на мост Snowflake (он лежит в $DEST/).
Проверить состояние:  python main.py --doctor
EOF
