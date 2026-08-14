# Stack Attack Ultra

Казуальная игра-стеккер с прыжками и толканием ящиков.  копия
Готова к публикации в Google Play (после сборки через Buildozer).

## Что улучшено по сравнению с исходником

- **Адаптивный интерфейс** — размеры в `dp`/`sp`, сетка центрируется и масштабируется под любой экран.
- **Главное меню** — Play / How to Play / Shop / Achievements / Settings.
- **Настройки** — звук, громкость, вибрация, язык (RU/EN).
- **Ежедневная награда** монетами.
- **Больше скинов и достижений**.
- **Чистая state-машина** прыжков и движения (исправлены краевые случаи).
- **Ограничение частиц**, перерисовка только при необходимости.
- **Надёжное сохранение** (versioned JSON).
- **Android Back** корректно обрабатывается.
- **Вибрация** через `plyer` (если доступна).
- **Процедурный звук** с fallback на временные WAV-файлы (лучше работает на Android).
- **Полировка UX**: тосты достижений, понятные зоны касания, пауза с выходом в меню.

## Запуск на ПК

```bash
pip install kivy
python main.py
```

## Сборка под Android (Google Play)

1. Установите [Buildozer](https://buildozer.readthedocs.io/).
2. Создайте `buildozer.spec` (пример ниже) в той же папке, что и `main.py`.
3. Соберите:

```bash
buildozer -v android release
```

Или для отладки:

```bash
buildozer -v android debug
```

### Пример `buildozer.spec` (ключевые строки)

```ini
[app]
title = Stack Attack Ultra
package.name = stackattackultra
package.domain = org.yourname
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json
version = 1.1.0
requirements = python3,kivy==2.3.0,plyer
orientation = portrait
fullscreen = 0
android.permissions = VIBRATE
android.api = 33
android.minapi = 21
android.ndk = 25b
android.accept_sdk_license = True
android.archs = arm64-v8a, armeabi-v7a
```

После сборки получите `.aab` или `.apk`.  
Для Google Play нужен **AAB** (Android App Bundle) и подпись (keystore).

## Что ещё нужно для стора (не код)

- Иконка 512×512 и feature graphic 1024×500.
- Скриншоты (минимум 2, лучше 4–8) на разных разрешениях.
- Краткое и полное описание + ключевые слова.
- Политика конфиденциальности (даже если данных почти нет — можно указать «локальное сохранение прогресса»).
- Возрастной рейтинг (обычно Everyone / PEGI 3).
- Тестирование на реальных устройствах (разные DPI, Android 8–14).

## Управление

- **Сенсор**: левая / правая зона — движение, центральная — прыжок (двойной).
- **Клавиатура**: ← →, Space / ↑ — прыжок, P / Esc — пауза.

Удачи с публикацией! 🚀
