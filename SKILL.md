---
name: apk-checkify
description: Checks a built Android APK before it is installed and finds why it fails to install or crashes before opening (manifest classes missing from dex, android:exported on Android 12, unsigned APK, minSdk too high, crashes and ANRs at launch). Use right after building an APK, or when the user says the app crashes, closes or does not open. Agents must always pass --llm. / Проверяет собранный APK до установки и находит причины, по которым приложение не ставится или падает до открытия (классы из манифеста, которых нет в dex, android:exported на Android 12, неподписанный APK, minSdk выше версии, падения и ANR при запуске). Использовать сразу после сборки APK или когда пользователь пишет, что приложение крашится, вылетает или не открывается. Агентам всегда передавать --llm.
---

# APK-Checkify

# English

APK-Checkify checks a built APK before the user installs it. It finds why an app fails to install or crashes before it opens: wrong activity class names in the manifest, missing `android:exported` on Android 12, an unsigned APK, `minSdkVersion` above the target Android version, and crashes or ANRs at launch (read from logcat).

Author: lgteamai (lgteamai.xyz). Open source on GitHub.

## When to use

- After building an APK, before telling the user it is ready.
- When the user says the app crashes, closes or does not open.
- When you need to know whether an APK installs on Android 11 or Android 12.

Do not use it to test app logic, UI or network calls.

## Requirements

- Python 3.10 or newer. `--llm` mode uses only the standard library.
- Android SDK `platform-tools` (`adb`) for the launch check. The script looks for `ANDROID_HOME`, `ANDROID_SDK_ROOT`, `%LOCALAPPDATA%\Android\Sdk` (Windows) or `~/Android/Sdk` (Linux/macOS), and for `adb` on PATH.
- For the launch check: an Android 11 (API 30) or Android 12 (API 31) AVD in the SDK, or a connected device of that version. Without them the APK is checked statically and the result contains `runtime-skipped`.
- On Linux, emulator acceleration needs KVM (`/dev/kvm`).

## How to run (agents: always use `--llm`)

```bash
python3 <skill-dir>/checkify.py --llm --android 12 --changes changes.md path/to/app-debug.apk
```

On Windows use `python` or `py -3` instead of `python3`.

- `--llm` is required for agents. Output is plain text and there are no prompts. Without it the script opens an interactive menu and waits for input, so the agent would hang.
- `--android 11` or `--android 12`: the Android version to check against.
- `--changes FILE`: writes a report for the agent with the errors, where they are and what to change.
- `APK` (positional, required): path to the APK. Use `<skill-dir>` as the full path to the folder that contains this file.

Exit codes: `0` no errors, `1` errors found, `2` bad arguments or missing file.

## How to read the result

- `Success 0 Errors`: static checks passed, and the launch passed too if a device was available.
- `N Errors`: each error has a code, a location (class, activity or stack frame), a description and a fix.
- `WARNING runtime-skipped`: the APK passed static checks but was not launched (no emulator or device of that Android version). Do not tell the user the app works. Say that the launch is not verified.

## What the agent should do with `--changes`

1. Read the report and fix the errors in order. Each entry says what to change.
2. For `runtime-crash`, the "where" field is `class.method(File.java:line)` from the stack trace. Open that file at that line.
3. Rebuild the APK the same way as before.
4. Run the script again with the same arguments until the result is `Success 0 Errors`.
5. If `runtime-skipped` is still present, report that the launch was not checked.

## Error codes

| Code | Meaning | What to do |
|---|---|---|
| `not-zip` | file is not a ZIP/APK | rebuild the APK |
| `no-manifest` / `bad-manifest` | manifest is missing or broken | rebuild the APK |
| `no-package` | no `package` in the manifest | set `applicationId` in build.gradle |
| `no-dex` / `bad-dex` | `classes.dex` is missing or broken | fix compile errors, rebuild |
| `not-signed` | APK is unsigned, install is impossible | sign it (`apksigner sign`) or build the debug variant |
| `min-sdk` | `minSdkVersion` above the selected Android version | lower `minSdkVersion` |
| `no-launcher` | no activity with `MAIN` and `LAUNCHER` | add the intent-filter to the right activity |
| `missing-class` | class is in the manifest but not in dex; launch fails with `ClassNotFoundException` | fix the class name or add the class |
| `exported-required` | Android 12, `targetSdk` 31+, intent-filter without `android:exported` | add `android:exported="true"` or `"false"` |
| `install-failed` | adb could not install the APK | read the adb message in the error |
| `launch-failed` | activity did not start (`am start`) | check the activity declaration and its class |
| `runtime-crash` | the app crashed at launch (`FATAL EXCEPTION` in logcat) | fix the code at the stack-trace line |
| `anr` | the app froze at launch | move heavy work out of `onCreate` on the main thread |
| `native-crash` | native crash (`Fatal signal`) | check the `.so` files and ABI |
| `process-died` | process ended right after launch, no exception in logcat | check for `finish()` in `onCreate` and read logcat manually |

## Limits

- The script sees the APK and logcat, not the source code. Locations are class names and stack frames.
- The launch is checked for about 6 seconds after the activity starts. A crash later than that is not caught.
- One emulator or device of one Android version is checked. Other versions and ABIs are not covered.
- The script does not install the Android SDK or emulators. Install them first (Android Studio or `sdkmanager`).

## Samples

Test APKs are in `samples/`:

- `valid.apk`: a working app, expect `Success 0 Errors`.
- `crash.apk`: crashes in `onCreate` with `NullPointerException`. Static checks pass; the crash appears only at launch on an emulator.
- `broken.apk`: the manifest names activities that do not exist. Android 11: 2 `missing-class` errors. Android 12: also `exported-required`.

```bash
python3 <skill-dir>/checkify.py --llm --android 11 --changes changes.md samples/broken.apk
```

---

# Русский

APK-Checkify проверяет собранный APK до того, как пользователь его установит. Он находит, почему приложение не ставится или падает до открытия: неверные имена activity в манифесте, отсутствующий `android:exported` на Android 12, неподписанный APK, `minSdkVersion` выше целевой версии Android, падения и ANR при запуске (читаются из logcat).

Автор: lgteamai (lgteamai.xyz). Открытый код на GitHub.

## Когда использовать

- Сразу после сборки APK, до того как сообщить пользователю, что он готов.
- Когда пользователь пишет, что приложение крашится, вылетает или не открывается.
- Когда нужно понять, ставится ли APK на Android 11 или Android 12.

Не использовать для проверки логики приложения, интерфейса или сетевых запросов.

## Требования

- Python 3.10 или новее. Режим `--llm` использует только стандартную библиотеку.
- Android SDK `platform-tools` (`adb`) для проверки запуска. Скрипт ищет `ANDROID_HOME`, `ANDROID_SDK_ROOT`, `%LOCALAPPDATA%\Android\Sdk` (Windows) или `~/Android/Sdk` (Linux/macOS), а также `adb` в PATH.
- Для проверки запуска: AVD Android 11 (API 30) или Android 12 (API 31) в SDK, либо подключённое устройство этой версии. Без них APK проверяется статически, а в результате появляется `runtime-skipped`.
- На Linux для ускорения эмулятора нужен KVM (`/dev/kvm`).

## Как запускать (агенты: всегда `--llm`)

```bash
python3 <skill-dir>/checkify.py --llm --android 12 --changes changes.md path/to/app-debug.apk
```

На Windows вместо `python3` используйте `python` или `py -3`.

- `--llm` обязателен для агентов. Вывод простым текстом, без вопросов. Без этого флага скрипт открывает интерактивное меню и ждёт ввода, и агент зависнет.
- `--android 11` или `--android 12`: версия Android для проверки.
- `--changes ФАЙЛ`: записывает отчёт для агента: ошибки, где они находятся и что поменять.
- `APK` (позиционный, обязательный): путь к APK. `<skill-dir>` — полный путь к папке, где лежит этот файл.

Коды возврата: `0` ошибок нет, `1` найдены ошибки, `2` неверные аргументы или файл не найден.

## Как читать результат

- `Success 0 Errors`: статические проверки прошли, и запуск прошёл, если было устройство.
- `N Errors`: у каждой ошибки есть код, место (класс, activity или строка стека), описание и способ исправления.
- `WARNING runtime-skipped`: APK прошёл статические проверки, но не запускался (нет эмулятора или устройства нужной версии Android). Не говорите пользователю, что приложение работает. Скажите, что запуск не проверен.

## Что делать агенту с `--changes`

1. Прочитайте отчёт и исправляйте ошибки по порядку. В каждой записи написано, что поменять.
2. Для `runtime-crash` поле «Где» содержит `класс.метод(Файл.java:строка)` из стека. Откройте этот файл на этой строке.
3. Пересоберите APK так же, как раньше.
4. Запускайте скрипт снова с теми же аргументами, пока результат не станет `Success 0 Errors`.
5. Если `runtime-skipped` всё ещё есть, сообщите, что запуск не проверен.

## Коды ошибок

| Код | Что значит | Что сделать |
|---|---|---|
| `not-zip` | файл не является ZIP/APK | пересобрать APK |
| `no-manifest` / `bad-manifest` | нет или повреждён манифест | пересобрать APK |
| `no-package` | в манифесте нет `package` | указать `applicationId` в build.gradle |
| `no-dex` / `bad-dex` | нет или повреждён `classes.dex` | исправить ошибки компиляции, пересобрать |
| `not-signed` | APK не подписан, установка невозможна | подписать (`apksigner sign`) или собрать debug-вариант |
| `min-sdk` | `minSdkVersion` выше выбранной версии Android | понизить `minSdkVersion` |
| `no-launcher` | нет activity с `MAIN` и `LAUNCHER` | добавить intent-filter нужной activity |
| `missing-class` | класс есть в манифесте, но нет в dex; запуск упадёт с `ClassNotFoundException` | исправить имя класса или добавить класс |
| `exported-required` | Android 12, `targetSdk` 31+, intent-filter без `android:exported` | добавить `android:exported="true"` или `"false"` |
| `install-failed` | adb не смог установить APK | смотреть сообщение adb в ошибке |
| `launch-failed` | activity не открылась (`am start`) | проверить объявление activity и её класс |
| `runtime-crash` | приложение упало при запуске (`FATAL EXCEPTION` в logcat) | исправить код на строке из стека |
| `anr` | приложение зависло при запуске | вынести тяжёлую работу из `onCreate` с главного потока |
| `native-crash` | нативный сбой (`Fatal signal`) | проверить файлы `.so` и ABI |
| `process-died` | процесс завершился сразу после запуска, в logcat нет исключения | проверить `finish()` в `onCreate` и смотреть logcat вручную |

## Ограничения

- Скрипт видит APK и logcat, но не исходный код. Места ошибок — это имена классов и строки стека.
- Запуск проверяется около 6 секунд после старта activity. Падение позже не поймается.
- Проверяется один эмулятор или устройство одной версии Android. Другие версии и ABI не покрыты.
- Скрипт не ставит Android SDK и эмуляторы. Установите их заранее (Android Studio или `sdkmanager`).

## Примеры

Тестовые APK лежат в `samples/`:

- `valid.apk`: рабочее приложение, ожидается `Success 0 Errors`.
- `crash.apk`: падает в `onCreate` с `NullPointerException`. Статические проверки проходят, падение видно только при запуске на эмуляторе.
- `broken.apk`: манифест ссылается на несуществующие activity. Android 11: 2 ошибки `missing-class`. Android 12: ещё `exported-required`.

```bash
python3 <skill-dir>/checkify.py --llm --android 11 --changes changes.md samples/broken.apk
```
