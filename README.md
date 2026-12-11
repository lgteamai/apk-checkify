# APK-Checkify

# English

APK-Checkify checks an Android APK before it is installed and explains why the app fails to install or crashes before it opens. It is made for AI coding agents (Claude Code, Google Antigravity CLI, OpenCode and others) and for people.

Made by lgteamai (lgteamai.xyz). Open source.

## Why

An agent builds an APK, you install it, and the app crashes before the first screen. APK-Checkify finds the usual causes automatically, and the agent gets a report with the exact place to fix.

## Features

- **Static checks** (no device needed): ZIP, manifest and dex validity, signature, `minSdkVersion` against Android 11 or 12, the launcher activity, manifest classes that are missing from dex, and `android:exported` required on Android 12.
- **Launch check** (emulator or device with Android 11 (API 30) or Android 12 (API 31)): installs the APK, starts the launcher activity and reads logcat for crashes, ANRs and native crashes.
- **Agent mode** `--llm`: plain text, exit codes, and a `--changes` report with the errors and what to change.
- **Interactive menu** with a logo, colours and an animated download of the `rich` library.

## Quick start

For agents and scripts:

```bash
python3 checkify.py --llm --android 12 --changes changes.md path/to/app-debug.apk
```

For people:

```bash
python3 checkify.py
```

On Windows use `python` or `py -3` instead of `python3`.

## Requirements

- Python 3.10 or newer.
- For the launch check: Android SDK `platform-tools` (`adb`) and an emulator (AVD) with Android 11 or 12, or a connected device. Without them the result contains `WARNING runtime-skipped`.
- Interactive mode needs `rich`; the script offers to install it. Agent mode (`--llm`) needs nothing extra.
- On Ubuntu, if `pip` is not available for the system Python, install `python3-venv` and `python3-pip`, or run the interactive mode from a virtual environment with `rich` installed. Agent mode was checked on Ubuntu 26.04 (WSL).

## Output

- `Success 0 Errors`: no errors found.
- `N Errors`: each error has a code, a location (class, activity or stack frame), a description and a fix.
- `WARNING runtime-skipped`: the static checks passed, but the app was not launched. The launch is not verified.

Exit codes: `0` no errors, `1` errors found, `2` bad arguments or missing file.

## Samples

`samples/` contains test APKs with their sources:

- `valid.apk` — a working app, expect `Success 0 Errors`.
- `crash.apk` — crashes in `onCreate` with `NullPointerException`; it passes static checks and fails only on launch.
- `broken.apk` — the manifest names activities that do not exist (and lacks `android:exported` for Android 12).

## Limitations

- The script sees the APK and logcat, not the source code, so locations are class names and stack frames.
- The launch is checked for about 6 seconds after the activity starts.
- Only one emulator or device of one Android version is checked per run.
- The script does not install the Android SDK or emulators.

## Project layout

```
apk-checkify/
├── README.md
├── SKILL.md        # instructions for AI agents
├── checkify.py     # the checker
└── samples/        # test APKs and their sources
```

---

# Русский

APK-Checkify проверяет Android APK до установки и объясняет, почему приложение не ставится или падает до открытия. Он сделан для ИИ-агентов для программирования (Claude Code, Google Antigravity CLI, OpenCode и др.) и для людей.

Автор: lgteamai (lgteamai.xyz). Открытый код.

## Зачем

Агент собрал APK, вы его установили, а приложение падает ещё до первого экрана. APK-Checkify сам находит типичные причины и выдаёт агенту отчёт с точным местом исправления.

## Возможности

- **Статические проверки** (устройство не нужно): корректность ZIP, манифеста и dex, подпись, `minSdkVersion` относительно Android 11 или 12, activity запуска, классы из манифеста, которых нет в dex, и обязательный `android:exported` на Android 12.
- **Проверка запуска** (эмулятор или устройство с Android 11 (API 30) или Android 12 (API 31)): устанавливает APK, запускает activity и читает logcat на падения, ANR и нативные сбои.
- **Режим для агентов** `--llm`: простой текст, коды возврата и отчёт `--changes` с ошибками и тем, что поменять.
- **Интерактивное меню** с логотипом, цветами и анимированной загрузкой библиотеки `rich`.

## Быстрый старт

Для агентов и скриптов:

```bash
python3 checkify.py --llm --android 12 --changes changes.md path/to/app-debug.apk
```

Для людей:

```bash
python3 checkify.py
```

На Windows вместо `python3` используйте `python` или `py -3`.

## Требования

- Python 3.10 или новее.
- Для проверки запуска: Android SDK `platform-tools` (`adb`) и эмулятор (AVD) Android 11 или 12, либо подключённое устройство. Без них в результате будет `WARNING runtime-skipped`.
- Интерактивному режиму нужна `rich`; скрипт предложит её установить. Режиму `--llm` ничего дополнительно не нужно.
- На Ubuntu, если для системного Python нет `pip`, установите `python3-venv` и `python3-pip` или запускайте интерактивный режим из виртуального окружения с установленной `rich`. Режим `--llm` проверен на Ubuntu 26.04 (WSL).

## Вывод

- `Success 0 Errors`: ошибок нет.
- `N Errors`: у каждой ошибки есть код, место (класс, activity или строка стека), описание и способ исправления.
- `WARNING runtime-skipped`: статические проверки прошли, но приложение не запускалось. Запуск не проверен.

Коды возврата: `0` ошибок нет, `1` найдены ошибки, `2` неверные аргументы или файл не найден.

## Примеры

В `samples/` лежат тестовые APK и их исходники:

- `valid.apk` — рабочее приложение, ожидается `Success 0 Errors`.
- `crash.apk` — падает в `onCreate` с `NullPointerException`; проходит статические проверки и падает только при запуске.
- `broken.apk` — манифест ссылается на несуществующие activity (и не содержит `android:exported` для Android 12).

## Ограничения

- Скрипт видит APK и logcat, но не исходный код, поэтому места ошибок — это имена классов и строки стека.
- Запуск проверяется около 6 секунд после старта activity.
- За один запуск проверяется один эмулятор или устройство одной версии Android.
- Скрипт не ставит Android SDK и эмуляторы.

## Структура проекта

```
apk-checkify/
├── README.md
├── SKILL.md        # инструкция для ИИ-агентов
├── checkify.py     # сам проверяющий скрипт
└── samples/        # тестовые APK и их исходники
```
