# Документация

Всё, что нужно знать о проекте, разложено по темам. Начните с README в корне,
если хотите просто запустить.

| Документ | О чём |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | как устроен проект, слои, потоки данных, журнал решений |
| [SECURITY.md](SECURITY.md) | модель угроз, инварианты безопасности и как они проверяются |
| [LIMITATIONS.md](LIMITATIONS.md) | **почему это не «90% анонимности»** — читать обязательно |
| [KNOWN_ISSUES.md](KNOWN_ISSUES.md) | известные проблемы и непроверенные места |
| [USAGE.md](USAGE.md) | установка, горячие клавиши, настройки, FAQ |
| [TESTING.md](TESTING.md) | как устроены тесты и что ими не покрыто |
| [RELEASE.md](RELEASE.md) | политика версий, чек-лист выпуска, откат |
| [ANDROID.md](ANDROID.md) | Android-версия: почему отдельный проект, сборка, проверка |
| [PLAY_STORE.md](PLAY_STORE.md) | публикация в Google Play: требования и риски |
| [PRIVACY.md](PRIVACY.md) | политика конфиденциальности (нужна для Play) |

## Порядок чтения по ролям

**Пользователь.** [README](../README.md) → [USAGE.md](USAGE.md) →
[LIMITATIONS.md](LIMITATIONS.md) → [KNOWN_ISSUES.md](KNOWN_ISSUES.md).

**Разработчик.** [ARCHITECTURE.md](ARCHITECTURE.md) → [TESTING.md](TESTING.md) →
[SECURITY.md](SECURITY.md) → [RELEASE.md](RELEASE.md).

**Публикация в Play.** [ANDROID.md](ANDROID.md) → [PLAY_STORE.md](PLAY_STORE.md) →
[PRIVACY.md](PRIVACY.md) → [RELEASE.md](RELEASE.md).

## Графика

* `docs/screenshot-start.png` — окно десктопной версии;
* `docs/screenshot-android.png` — Android-версия в эмуляторе;
* `docs/preview-splash.png`, `docs/preview-loading.png` — сплэш и экран загрузки
  (пересобрать: `python scripts/render_previews.py`);
* `docs/play/` — иконка 512, feature graphic и скриншоты для карточки в Play
  (пересобрать: `python scripts/make_play_assets.py`).

## Статус проекта

**0.9.0-pre-release.** Проект рабочий, но баги ожидаемы: см.
[KNOWN_ISSUES.md](KNOWN_ISSUES.md). Он **не заменяет Tor Browser** и не является
средством защиты — см. [LIMITATIONS.md](LIMITATIONS.md).
