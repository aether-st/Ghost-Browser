#!/usr/bin/env bash
# Полная проверка Ghost Browser.
#
# Запуск:
#     ./verify.sh
#
# Что делает:
#   1) проверяет синтаксис всех модулей;
#   2) гоняет тесты (пути, приватность, Tor, проверка анонимности, история,
#      статические запреты на старые баги);
#   3) запускает диагностику окружения;
#   4) собирает интерфейс в offscreen-режиме и проверяет fail-closed.
#
# Ничего не коммитит и не публикует: только проверяет.

set -uo pipefail

cd "$(dirname "$0")" || exit 1

# Интерпретатор: venv проекта, если он есть.
if [ -x ".venv/bin/python" ]; then
    PY=".venv/bin/python"
else
    PY="${PYTHON:-python3}"
fi
echo "Интерпретатор: $PY ($($PY -V 2>&1))"

FAILED=0
step() { printf '\n=== %s ===\n' "$1"; }
fail() { echo "ПРОВАЛ: $1"; FAILED=1; }

# ---------------------------------------------------------------------------
step "1/5 Синтаксис"
if $PY -m compileall -q core ui main.py scripts tests; then
    echo "Все модули компилируются."
else
    fail "ошибка компиляции"
fi

# ---------------------------------------------------------------------------
step "2/5 Тесты"
if $PY -m unittest discover -s tests -t . 2>&1 | tail -8; then
    echo "Тесты завершены."
else
    fail "тесты не прошли"
fi

# ---------------------------------------------------------------------------
step "3/5 Диагностика окружения"
# Код возврата 1 здесь ожидаем, если Tor не установлен: это не ошибка сборки.
$PY main.py --doctor | head -30
echo "(если Tor не найден — браузер обязан блокировать трафик)"

# ---------------------------------------------------------------------------
step "4/5 Интерфейс (изолированный HOME, реальный дисплей)"
SMOKE_HOME="$(mktemp -d)"
QT_QPA_PLATFORM="${GHOST_SMOKE_PLATFORM:-xcb}" HOME="$SMOKE_HOME" timeout 90 \
    $PY scripts/smoke_gui.py 2>&1 | grep -v -E "webengine-|propagateSizeHints|Vulkan|GLX|atspi"
SMOKE_RC="${PIPESTATUS[0]}"
rm -rf "$SMOKE_HOME"
case "$SMOKE_RC" in
    0) echo "Интерфейс собирается." ;;
    3) echo "Интерфейс не проверен: нет дисплея (это не ошибка сборки)." ;;
    *) fail "дымовой тест интерфейса (код $SMOKE_RC)" ;;
esac

# ---------------------------------------------------------------------------
step "5/5 Android-сборка (если есть JDK и Android SDK)"
# Проверяем, что мобильная версия всё ещё компилируется. Шаг можно отключить:
#     SKIP_ANDROID=1 ./verify.sh
JDK=""
for candidate in "${JAVA_HOME:-}" "$HOME"/jdks/*; do
    if [ -n "$candidate" ] && [ -x "$candidate/bin/javac" ]; then
        JDK="$candidate"
        break
    fi
done

if [ "${SKIP_ANDROID:-0}" = "1" ]; then
    echo "Пропущено: SKIP_ANDROID=1."
elif [ -z "$JDK" ]; then
    echo "Пропущено: не найден JDK 17 (Android-сборка требует его)."
elif [ ! -x "android/gradlew" ]; then
    echo "Пропущено: нет android/gradlew."
elif [ ! -f "android/local.properties" ] && [ -z "${ANDROID_HOME:-}" ]; then
    echo "Пропущено: не найден Android SDK (android/local.properties или ANDROID_HOME)."
else
    if (cd android && JAVA_HOME="$JDK" ANDROID_HOME="${ANDROID_HOME:-}" \
            ./gradlew assembleDebug --no-daemon --console=plain -q); then
        APK="android/app/build/outputs/apk/debug/app-debug.apk"
        if [ -f "$APK" ]; then
            echo "APK собран: $APK ($(du -h "$APK" | cut -f1))"
        else
            fail "сборка Android прошла, но APK не найден"
        fi
    else
        fail "сборка Android (см. вывод gradle выше)"
    fi
fi

# ---------------------------------------------------------------------------
echo
if [ "$FAILED" -eq 0 ]; then
    echo "ИТОГ: все проверки пройдены."
else
    echo "ИТОГ: есть провалы (см. выше)."
fi
exit "$FAILED"
