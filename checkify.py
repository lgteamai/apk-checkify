import argparse
import dataclasses
import importlib
import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

ui_libraries = {"rich": "rich"}
logo_style = "bold white"
logo_lines = (
    "    ▄▄█▄           ▄▄▄    ",
    " ▄███████▄         █████▄ ",
    "███████████▄       ███████",
    "█████████████▄     ███████",
    "███████████████▄   ███████",
    "███████ ▀▀███████  ███████",
    "███████    ▀██████ ███████",
    "███████ ██▄  ▀████ ███████",
    "███████ ████▄  ▀██ ███████",
    "███████ ██████▄    ███████",
    "███████ ▀███████▄  ███████",
    "███████  ▀████████████████",
    "███████     ▀█████████████",
    "███████       ▀███████████",
    "▀██████         ▀████████▀",
    "   ▀▀██           ▀██▀▀   ",
)
android_levels = {"11": (30,), "12": (31, 32)}
android_names = {"11": "Android 11 (API 30)", "12": "Android 12 (API 31)"}
codename_levels = {"R": 30, "S": 31, "Sv2": 32, "Tiramisu": 33, "UpsideDownCake": 34, "VanillaIceCream": 35, "Baklava": 36}
component_tags = ("activity", "service", "receiver", "provider")
ansi_codes = {"red": "31", "green": "32", "yellow": "33", "blue": "34", "magenta": "35", "cyan": "36", "bold": "1"}
hello_colors = ("red", "yellow", "green", "cyan", "blue", "magenta")
slash_pattern = "/\\" * 30
launch_wait_seconds = 6
boot_timeout_seconds = 600
logcat_pattern = re.compile(r"^\d\d-\d\d \d\d:\d\d:\d\d\.\d+\s+\d+\s+\d+\s+\w\s+(.*?):\s?(.*)$")
crash_hints = (
    ("ClassNotFoundException", ("A class from AndroidManifest.xml is not found in dex: check the class name and package", "Класс из AndroidManifest.xml не найден в dex: проверьте имя класса и пакет")),
    ("NoClassDefFoundError", ("A class was not found at runtime: check dependencies and class names", "Класс не найден во время работы: проверьте зависимости и имена классов")),
    ("UnsatisfiedLinkError", ("A native .so library is missing for the device ABI: check System.loadLibrary and the lib/ folder", "Нативная библиотека .so не найдена для ABI устройства: проверьте System.loadLibrary и папку lib/")),
    ("NullPointerException", ("A variable is null at the stated line: check its initialization in onCreate", "Переменная равна null в указанной строке: проверьте её инициализацию в onCreate")),
    ("InflateException", ("Layout XML error: check View names and attributes in res/layout", "Ошибка layout XML: проверьте имена View и атрибуты в res/layout")),
    ("NotFoundException", ("Resource not found: check R.* references and files in res/", "Ресурс не найден: проверьте ссылки R.* и файлы в res/")),
    ("SecurityException", ("A permission is missing: check uses-permission in AndroidManifest.xml", "Не хватает разрешения: проверьте uses-permission в AndroidManifest.xml")),
    ("ActivityNotFoundException", ("Activity not found: check its declaration in the manifest", "Activity не найдена: проверьте её объявление в манифесте")),
    ("IllegalStateException", ("Invalid state at startup: check the order of calls in onCreate", "Неверное состояние при старте: проверьте порядок вызовов в onCreate")),
    ("IllegalArgumentException", ("Invalid argument at startup: check the values in the stack trace line", "Неверный аргумент при старте: проверьте значения в строке стека вызовов")),
)
default_crash_hint = ("Open the stack trace line and fix the code at that place", "Откройте строку стека вызовов и исправьте код в этом месте")
install_hints = (
    ("INSTALL_FAILED_OLDER_SDK", ("minSdkVersion is higher than the device version: lower minSdkVersion", "minSdkVersion выше версии устройства: понизьте minSdkVersion")),
    ("INSTALL_FAILED_UPDATE_INCOMPATIBLE", ("The device has a version signed with another key: uninstall the old app or sign with the same key", "На устройстве стоит версия с другой подписью: удалите старое приложение или подпишите тем же ключом")),
    ("INSTALL_FAILED_NO_MATCHING_ABIS", ("The APK has no native libraries for the device or emulator ABI", "В APK нет нативных библиотек под ABI устройства или эмулятора")),
    ("NO_CERTIFICATES", ("The APK is not signed: sign it with apksigner or build the debug variant", "APK не подписан: подпишите его через apksigner или соберите debug-вариант")),
    ("exported", ("On Android 12+, set android:exported on components with intent-filter", "Для Android 12+ укажите android:exported у компонентов с intent-filter")),
    ("INVALID_APK", ("The APK is corrupted: rebuild it", "APK повреждён: пересоберите его")),
    ("MANIFEST_MALFORMED", ("AndroidManifest.xml is corrupted or fails validation: rebuild the APK", "AndroidManifest.xml повреждён или не проходит проверку: пересоберите APK")),
    ("DEXOPT", ("The dex fails verification on install: rebuild the APK with d8 or R8", "Dex не проходит проверку при установке: пересоберите APK через d8 или R8")),
)
default_install_hint = ("Read the installation error text and fix the APK", "Смотрите текст ошибки установки и исправьте APK")


@dataclasses.dataclass
class Finding:
    level: str
    code: str
    where: str
    message: tuple
    fix: tuple


@dataclasses.dataclass
class XmlNode:
    name: str
    attrs: dict
    children: list


@dataclasses.dataclass
class Component:
    cls: str
    tag: str
    exported: bool
    has_filter: bool
    launcher: bool


@dataclasses.dataclass
class ApkReport:
    apk: str
    version: str
    package: str = ""
    launcher: str = ""
    min_sdk: int = 1
    target_sdk: int = 1
    manifest_ok: bool = False
    dex_ok: bool = False
    components: list = dataclasses.field(default_factory=list)
    defined: set = dataclasses.field(default_factory=set)
    findings: list = dataclasses.field(default_factory=list)

    @property
    def level_api(self):
        return android_levels[self.version][0]

    def add(self, level, code, where, message, fix):
        self.findings.append(Finding(level, code, where, message, fix))

    def items(self, level):
        return [item for item in self.findings if item.level == level]


def read_length(data, position):
    first = data[position]
    if first & 0x80:
        return ((first & 0x7F) << 8) | data[position + 1], position + 2
    return first, position + 1


def read_pool(data, offset):
    header_size = struct.unpack_from("<H", data, offset + 2)[0]
    count, _, flags, strings_start = struct.unpack_from("<4I", data, offset + 8)
    utf8 = bool(flags & 0x100)
    offsets = struct.unpack_from(f"<{count}I", data, offset + header_size)
    pool = []
    for item in offsets:
        position = offset + strings_start + item
        if utf8:
            _, position = read_length(data, position)
            size, position = read_length(data, position)
            pool.append(data[position:position + size].decode("utf-8", "replace"))
        else:
            size = struct.unpack_from("<H", data, position)[0]
            position += 2
            if size & 0x8000:
                size = ((size & 0x7FFF) << 16) | struct.unpack_from("<H", data, position)[0]
                position += 2
            pool.append(data[position:position + size * 2].decode("utf-16-le", "replace"))
    return pool


def read_element(data, position, pool):
    name = pool[struct.unpack_from("<I", data, position + 20)[0]]
    attr_start, attr_size, attr_count = struct.unpack_from("<HHH", data, position + 24)
    attrs = {}
    for index in range(attr_count):
        entry = position + 16 + attr_start + index * attr_size
        _, attr_name, raw, _, _, value_type, value_data = struct.unpack_from("<IIIHBBI", data, entry)
        if raw != 0xFFFFFFFF:
            value = pool[raw]
        elif value_type == 0x03:
            value = pool[value_data]
        else:
            value = value_data
        attrs[pool[attr_name]] = value
    return XmlNode(name, attrs, [])


def parse_axml(data):
    if struct.unpack_from("<H", data, 0)[0] != 0x0003:
        raise ValueError("манифест не в бинарном XML")
    pool = []
    root = None
    stack = []
    position = struct.unpack_from("<H", data, 2)[0]
    while position < len(data):
        chunk_type, _, chunk_size = struct.unpack_from("<HHI", data, position)
        if chunk_size < 8:
            raise ValueError("повреждённый чанк манифеста")
        if chunk_type == 0x0001:
            pool = read_pool(data, position)
        elif chunk_type == 0x0102:
            node = read_element(data, position, pool)
            if stack:
                stack[-1].children.append(node)
            else:
                root = node
            stack.append(node)
        elif chunk_type == 0x0103:
            stack.pop()
        position += chunk_size
    if root is None:
        raise ValueError("пустой манифест")
    return root


def read_uleb(data, position):
    result = 0
    shift = 0
    while True:
        byte = data[position]
        position += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, position
        shift += 7


def parse_dex_descriptors(data):
    if data[:4] != b"dex\n" or struct.unpack_from("<I", data, 32)[0] != len(data):
        raise ValueError("повреждённый dex")
    string_off = struct.unpack_from("<I", data, 60)[0]
    type_off = struct.unpack_from("<I", data, 68)[0]
    class_count, class_off = struct.unpack_from("<II", data, 96)
    descriptors = set()
    for index in range(class_count):
        class_index = struct.unpack_from("<I", data, class_off + index * 32)[0]
        string_index = struct.unpack_from("<I", data, type_off + class_index * 4)[0]
        string_at = struct.unpack_from("<I", data, string_off + string_index * 4)[0]
        _, start = read_uleb(data, string_at)
        end = data.index(b"\x00", start)
        descriptors.add(data[start:end].decode("utf-8", "replace"))
    return descriptors


def find_child(node, name):
    return next((child for child in node.children if child.name == name), None)


def to_level(value):
    if isinstance(value, int):
        return value
    if value.isdigit():
        return int(value)
    return codename_levels.get(value, 1)


def qualify(package, name):
    if name.startswith("."):
        return package + name
    if "." not in name and package:
        return f"{package}.{name}"
    return name


def descriptor(cls):
    return "L" + cls.replace(".", "/") + ";"


def build_component(package, node):
    filters = [child for child in node.children if child.name == "intent-filter"]
    actions = set()
    categories = set()
    for item in filters:
        for child in item.children:
            if child.name == "action":
                actions.add(child.attrs.get("name"))
            if child.name == "category":
                categories.add(child.attrs.get("name"))
    launcher = node.name == "activity" and "android.intent.action.MAIN" in actions and "android.intent.category.LAUNCHER" in categories
    return Component(qualify(package, node.attrs.get("name", "")), node.name, "exported" in node.attrs, bool(filters), launcher)


def read_manifest(report, archive, names):
    if "AndroidManifest.xml" not in names:
        report.add("error", "no-manifest", report.apk, ("The APK has no AndroidManifest.xml", "В APK нет AndroidManifest.xml"), ("Check the build: the APK must be built from the application module", "Проверьте сборку: APK должен собираться из модуля приложения"))
        return
    try:
        root = parse_axml(archive.read("AndroidManifest.xml"))
    except (struct.error, IndexError, ValueError, KeyError):
        report.add("error", "bad-manifest", "AndroidManifest.xml", ("AndroidManifest.xml is corrupted and cannot be read", "AndroidManifest.xml повреждён и не читается"), ("Rebuild the APK: never edit the binary manifest by hand", "Пересоберите APK: бинарный манифест нельзя править вручную"))
        return
    report.manifest_ok = True
    report.package = root.attrs.get("package", "")
    if not report.package:
        report.add("error", "no-package", "AndroidManifest.xml: manifest", ("The manifest has no package attribute, so the app name is unknown", "В манифесте нет атрибута package, имя приложения неизвестно"), ("Set applicationId in build.gradle and rebuild the APK", "Укажите applicationId в build.gradle и пересоберите APK"))
    uses_sdk = find_child(root, "uses-sdk")
    sdk_attrs = uses_sdk.attrs if uses_sdk else {}
    report.min_sdk = to_level(sdk_attrs.get("minSdkVersion", 1))
    report.target_sdk = to_level(sdk_attrs.get("targetSdkVersion", report.min_sdk))
    application = find_child(root, "application")
    if application is None:
        return
    if "name" in application.attrs:
        report.components.append(Component(qualify(report.package, application.attrs["name"]), "application", True, False, False))
    for node in application.children:
        if node.name in component_tags:
            report.components.append(build_component(report.package, node))
    launchers = [component for component in report.components if component.launcher]
    if launchers:
        report.launcher = launchers[0].cls


def read_dex(report, archive, names):
    dex_names = sorted(name for name in names if re.fullmatch(r"classes\d*\.dex", name))
    if not dex_names:
        report.add("error", "no-dex", report.apk, ("The APK has no classes.dex: there is nothing to run", "В APK нет classes.dex: приложению нечего запускать"), ("Check that the source code compiles without errors, then rebuild the APK", "Проверьте, что исходный код компилируется без ошибок, и пересоберите APK"))
        return
    report.dex_ok = True
    for name in dex_names:
        try:
            report.defined |= parse_dex_descriptors(archive.read(name))
        except (struct.error, IndexError, ValueError):
            report.dex_ok = False
            report.add("error", "bad-dex", name, (f"{name} is corrupted and cannot be read", f"{name} повреждён и не читается"), ("Rebuild the APK: dex must be produced by d8 or R8", "Пересоберите APK: dex должен создавать d8 или R8"))


def has_signature(content, names):
    if any(re.fullmatch(r"META-INF/[^/]+\.(RSA|DSA|EC)", name) for name in names):
        return True
    return b"APK Sig Block 42" in content


def check_components(report):
    if report.min_sdk > report.level_api:
        name = android_names[report.version]
        report.add("error", "min-sdk", "AndroidManifest.xml: uses-sdk", (f"minSdkVersion {report.min_sdk} is higher than {name}: the APK will not install", f"minSdkVersion {report.min_sdk} выше версии {name}: APK не установится"), (f"Lower minSdkVersion to {report.level_api} or less", f"Понизьте minSdkVersion до {report.level_api} или меньше"))
    if not report.launcher:
        report.add("error", "no-launcher", "AndroidManifest.xml", ("No activity has MAIN and LAUNCHER: the app icon will not open it", "Нет activity с MAIN и LAUNCHER: иконка не откроет приложение"), ("Add an intent-filter with android.intent.action.MAIN and android.intent.category.LAUNCHER to the right activity", "Добавьте intent-filter с android.intent.action.MAIN и android.intent.category.LAUNCHER нужной activity"))
    for component in report.components:
        where = f"{component.tag}: {component.cls}"
        if report.dex_ok and descriptor(component.cls) not in report.defined:
            report.add("error", "missing-class", where, (f"Class {component.cls} is declared in the manifest but missing from dex: the app will crash on launch (ClassNotFoundException)", f"Класс {component.cls} объявлен в манифесте, но в dex его нет: приложение упадёт при запуске (ClassNotFoundException)"), ("Fix the class name in AndroidManifest.xml or add the class; check for typos and the package name", "Исправьте имя класса в AndroidManifest.xml или добавьте класс в код; проверьте опечатки и пакет"))
        if report.level_api >= 31 and report.target_sdk >= 31 and component.has_filter and not component.exported:
            report.add("error", "exported-required", where, ("On Android 12+ with targetSdk 31+, a component with an intent-filter must declare android:exported explicitly", "Для Android 12+ при targetSdk 31+ компонент с intent-filter должен явно указывать android:exported"), ('Add android:exported="true" or android:exported="false" to the component tag', 'Добавьте android:exported="true" или android:exported="false" в тег компонента'))


def analyze_apk(apk, version):
    report = ApkReport(apk=str(apk), version=version)
    try:
        archive = zipfile.ZipFile(apk)
    except (zipfile.BadZipFile, OSError):
        report.add("error", "not-zip", report.apk, ("The file is not an APK: the ZIP archive cannot be opened", "Файл не является APK: ZIP-архив не открывается"), ("Rebuild the APK with the project's build command, for example ./gradlew assembleDebug", "Пересоберите APK командой сборки проекта, например ./gradlew assembleDebug"))
        return report
    with archive:
        names = archive.namelist()
        read_manifest(report, archive, names)
        read_dex(report, archive, names)
        if not has_signature(Path(apk).read_bytes(), names):
            report.add("error", "not-signed", report.apk, ("The APK is not signed: Android will not install it", "APK не подписан: Android не установит его"), ("Sign the APK: apksigner sign --ks debug.keystore app.apk, or build the debug variant", "Подпишите APK: apksigner sign --ks debug.keystore app.apk или соберите debug-вариант"))
    if report.manifest_ok:
        check_components(report)
    return report


def find_sdk():
    local = os.environ.get("LOCALAPPDATA")
    candidates = [
        os.environ.get("ANDROID_HOME"),
        os.environ.get("ANDROID_SDK_ROOT"),
        os.path.join(local, "Android", "Sdk") if local else None,
        str(Path.home() / "Android" / "Sdk"),
        str(Path.home() / "Library" / "Android" / "sdk"),
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_dir():
            return Path(candidate)
    return None


def find_tool(sdk, folder, name):
    if sdk is not None:
        for suffix in ("", ".exe"):
            path = sdk / folder / (name + suffix)
            if path.is_file():
                return str(path)
    return shutil.which(name)


def run_tool(command, timeout=120):
    return subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)


def online_devices(adb):
    listed = run_tool([adb, "devices"])
    serials = []
    for line in listed.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) == 2 and parts[1] == "device":
            serials.append(parts[0])
    return serials


def device_ready(adb, serial, levels):
    sdk_text = run_tool([adb, "-s", serial, "shell", "getprop", "ro.build.version.sdk"]).stdout.strip()
    booted = run_tool([adb, "-s", serial, "shell", "getprop", "sys.boot_completed"]).stdout.strip()
    return sdk_text.isdigit() and int(sdk_text) in levels and booted == "1"


def ready_device(adb, levels):
    for serial in online_devices(adb):
        if device_ready(adb, serial, levels):
            return serial
    return None


def find_avd(emulator, levels):
    listed = run_tool([emulator, "-list-avds"])
    home = Path(os.environ.get("ANDROID_AVD_HOME") or (Path.home() / ".android" / "avd"))
    for line in listed.stdout.splitlines():
        name = line.strip()
        config = home / f"{name}.avd" / "config.ini"
        if not name or not config.is_file():
            continue
        text = config.read_text(encoding="utf-8", errors="replace")
        if any(re.search(rf"android-{level}[\\/]", text) for level in levels):
            return name
    return None


def start_emulator(emulator, avd):
    flags = getattr(subprocess, "DETACHED_PROCESS", 0)
    return subprocess.Popen([emulator, "-avd", avd, "-no-snapshot-load", "-no-boot-anim"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)


def wait_for_device(adb, levels, process):
    deadline = time.monotonic() + boot_timeout_seconds
    while time.monotonic() < deadline:
        if process.poll() is not None:
            return None
        time.sleep(3)
        serial = ready_device(adb, levels)
        if serial:
            return serial
    return None


def prepare_device(adb, emulator, version, log):
    levels = android_levels[version]
    serial = ready_device(adb, levels)
    if serial:
        return serial, None
    avd = find_avd(emulator, levels) if emulator else None
    if avd is None:
        return None, (f"no running device and no AVD for {android_names[version]}", f"нет запущенного устройства и нет AVD для {android_names[version]}")
    log(f"starting emulator {avd} / запускаем эмулятор {avd}")
    process = start_emulator(emulator, avd)
    serial = wait_for_device(adb, levels, process)
    if serial:
        return serial, None
    if process.poll() is not None:
        code = process.returncode
        return None, (f"emulator {avd} exited immediately with code {code}, possibly not enough disk space", f"эмулятор {avd} завершился сразу с кодом {code}, возможно, не хватает места на диске")
    return None, (f"emulator {avd} did not boot within {boot_timeout_seconds} seconds", f"эмулятор {avd} не загрузился за {boot_timeout_seconds} секунд")


def find_crash(logs, package):
    blocks = []
    current = None
    for line in logs.splitlines():
        match = logcat_pattern.match(line)
        if match and match.group(1).strip() == "AndroidRuntime":
            message = match.group(2).rstrip()
            if message.startswith("FATAL EXCEPTION"):
                current = []
                blocks.append(current)
            elif current is not None:
                current.append(message)
        else:
            current = None
    for block in blocks:
        found = parse_crash(block, package)
        if found:
            return found
    return None


def parse_crash(block, package):
    if not any(line.startswith(f"Process: {package},") for line in block):
        return None
    stripped = [line.strip() for line in block]
    exception = next((line for line in stripped if re.match(r"^[\w.$]+(Exception|Error)\b", line)), "unknown exception")
    frames = [line[3:] for line in stripped if line.startswith("at ")]
    frame = next((item for item in frames if package in item), frames[0] if frames else "")
    return exception, frame


def crash_hint(exception):
    for key, hint in crash_hints:
        if key in exception:
            return hint
    return default_crash_hint


def install_hint(text):
    for key, hint in install_hints:
        if key in text:
            return hint
    return default_install_hint


def check_on_device(adb, serial, report, log):
    log("installing APK / устанавливаем APK")
    installed = run_tool([adb, "-s", serial, "install", "-r", report.apk], timeout=600)
    lines = (installed.stdout + installed.stderr).strip().splitlines()
    last_line = lines[-1].strip() if lines else "no answer from adb"
    if last_line != "Success":
        report.add("error", "install-failed", serial, (f"The APK was not installed: {last_line}", f"APK не установился: {last_line}"), install_hint(last_line))
        return
    run_tool([adb, "-s", serial, "logcat", "-c"])
    log("opening activity / открываем activity")
    started = run_tool([adb, "-s", serial, "shell", "am", "start", "-W", "-n", f"{report.package}/{report.launcher}"])
    started_text = (started.stdout + started.stderr).strip()
    if "Error" in started_text:
        line = started_text.splitlines()[-1]
        report.add("error", "launch-failed", report.launcher, (f"The activity did not open: {line}", f"Activity не открылась: {line}"), ("Check that the activity is declared in the manifest and its class exists in dex", "Проверьте, что activity объявлена в манифесте и её класс есть в dex"))
        return
    log("waiting to see if the app crashes / ждём, не упадёт ли приложение")
    time.sleep(launch_wait_seconds)
    alive = run_tool([adb, "-s", serial, "shell", "pidof", report.package]).stdout.strip()
    logs = run_tool([adb, "-s", serial, "logcat", "-d", "-v", "threadtime"], timeout=180).stdout
    run_tool([adb, "-s", serial, "shell", "am", "force-stop", report.package])
    crash = find_crash(logs, report.package)
    if crash:
        exception, frame = crash
        report.add("error", "runtime-crash", frame or report.launcher, (f"The app crashed on launch: {exception}", f"Приложение упало при запуске: {exception}"), crash_hint(exception))
    elif f"ANR in {report.package}" in logs:
        report.add("error", "anr", report.launcher, ("The app froze on launch (ANR)", "Приложение зависло при запуске (ANR)"), ("Do not run heavy work in onCreate on the main thread", "Не выполняйте тяжёлую работу в onCreate на главном потоке"))
    elif "Fatal signal" in logs and report.package in logs:
        report.add("error", "native-crash", report.launcher, ("Native crash on launch (Fatal signal)", "Нативный сбой при запуске (Fatal signal)"), ("Check the native code and the .so libraries for the device ABI", "Проверьте нативный код и библиотеки .so под ABI устройства"))
    elif not alive:
        report.add("error", "process-died", report.launcher, ("The app closed right after launch and logcat has no exception", "Приложение закрылось сразу после запуска, исключения в logcat нет"), ("Check whether the activity calls finish() in onCreate, and read adb logcat manually", "Проверьте, не вызывает ли activity finish() в onCreate, и посмотрите adb logcat вручную"))


def runtime_check(report, log):
    sdk = find_sdk()
    adb = find_tool(sdk, "platform-tools", "adb")
    emulator = find_tool(sdk, "emulator", "emulator")
    if adb is None:
        report.add("warning", "runtime-skipped", "adb", ("Not checked on a device: adb not found", "Запуск на устройстве не проверен: adb не найден"), ("Install Android SDK Platform-Tools and set ANDROID_HOME", "Установите Android SDK Platform-Tools и задайте переменную ANDROID_HOME"))
        return
    try:
        serial, reason = prepare_device(adb, emulator, report.version, log)
        if serial is None:
            name = android_names[report.version]
            report.add("warning", "runtime-skipped", "device", (f"Not checked on a device: {reason[0]}", f"Запуск на устройстве не проверен: {reason[1]}"), (f"Start an {name} emulator or connect a device, then run the check again", f"Запустите эмулятор {name} или подключите устройство и повторите проверку"))
            return
        check_on_device(adb, serial, report, log)
    except (OSError, subprocess.SubprocessError) as error:
        report.add("warning", "runtime-skipped", "device", (f"Launch check on the device was interrupted: {error}", f"Запуск на устройстве прерван: {error}"), ("Run the check again; if it keeps failing, run adb devices manually", "Повторите проверку; если ошибка сохраняется, выполните adb devices вручную"))


def run_check(apk, version, log):
    log("parsing manifest and dex / разбираем манифест и dex")
    report = analyze_apk(apk, version)
    if not report.items("error"):
        runtime_check(report, log)
    return report


def status_line(report):
    count = len(report.items("error"))
    if count == 0:
        return "Success 0 Errors"
    return f"{count} {'Error' if count == 1 else 'Errors'}"


def changes_text(report):
    errors = report.items("error")
    warnings = report.items("warning")
    lines = [
        f"# Checkify: {status_line(report)}",
        "",
        f"- APK: {report.apk}",
        f"- Android: {android_names[report.version]}",
        f"- Package / Пакет: {report.package or 'not found / не найден'}",
        f"- Launcher activity / Запускаемая activity: {report.launcher or 'not found / не найдена'}",
        "",
    ]
    if errors:
        lines += ["Fix the errors in order, rebuild the APK and run the check again.", "Исправьте ошибки по порядку, пересоберите APK и запустите проверку снова.", ""]
    else:
        lines += ["No errors, no code changes needed.", "Ошибок нет, менять код не нужно.", ""]
    for index, item in enumerate(errors, 1):
        lines += [f"## {index}. {item.code}", f"Problem: {item.message[0]}", f"Проблема: {item.message[1]}", f"Where / Где: {item.where}", f"Fix: {item.fix[0]}", f"Что поменять: {item.fix[1]}", ""]
    for item in warnings:
        lines += [f"## Warning / Предупреждение: {item.code}", f"Problem: {item.message[0]}", f"Проблема: {item.message[1]}", f"Fix: {item.fix[0]}", f"Что сделать: {item.fix[1]}", ""]
    return "\n".join(lines)


def paint(text, color):
    return f"\x1b[{ansi_codes[color]}m{text}\x1b[0m"


def enable_ansi():
    if os.name == "nt":
        os.system("")


def stream_text(text):
    for index, char in enumerate(text):
        sys.stdout.write(paint(char, hello_colors[index % len(hello_colors)]))
        sys.stdout.flush()
        time.sleep(0.12)
    sys.stdout.write("\n")
    sys.stdout.flush()


def spin(message, seconds):
    frames = "|/-\\"
    deadline = time.monotonic() + seconds
    index = 0
    while time.monotonic() < deadline:
        sys.stdout.write("\r" + paint(frames[index % len(frames)], "cyan") + " " + message)
        sys.stdout.flush()
        index += 1
        time.sleep(0.1)
    sys.stdout.write("\r" + paint("+", "green") + " " + message + "\n")
    sys.stdout.flush()


def library_word_ru(count):
    if count % 10 == 1 and count % 100 != 11:
        return "библиотеку"
    if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14:
        return "библиотеки"
    return "библиотек"


def library_word_en(count):
    return "library" if count == 1 else "libraries"


def missing_libraries():
    return [pip_name for import_name, pip_name in ui_libraries.items() if importlib.util.find_spec(import_name) is None]


def ask_yes_no(question):
    while True:
        try:
            answer = input(paint(question, "bold")).strip().lower()
        except EOFError:
            return "n"
        if answer in ("y", "n"):
            return answer


def draw_speed(name, speed, frame):
    shift = frame % 2
    frame_text = slash_pattern[shift:shift + 24]
    sys.stdout.write("\r" + paint(f"{frame_text}  {name}  {speed:.2f} mbit/s", "red") + "   ")
    sys.stdout.flush()


def download_with_speed(name, url, workdir):
    file_name = urllib.parse.unquote(url.rsplit("/", 1)[-1])
    started = time.perf_counter()
    drawn = started
    received = 0
    frame = 0
    with urllib.request.urlopen(url, timeout=60) as response, open(workdir / file_name, "wb") as target:
        while True:
            chunk = response.read(65536)
            if not chunk:
                break
            target.write(chunk)
            received += len(chunk)
            now = time.perf_counter()
            if now - drawn >= 0.1:
                draw_speed(name, received * 8 / (now - started) / 1e6, frame)
                frame += 1
                drawn = now
    elapsed = max(time.perf_counter() - started, 1e-6)
    draw_speed(name, received * 8 / elapsed / 1e6, frame)
    sys.stdout.write("\n")
    sys.stdout.flush()


def download_plan(names, workdir):
    report = workdir / "plan.json"
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "--dry-run", "--quiet", "--disable-pip-version-check", "--report", str(report), *names],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "pip could not build the download list / pip не смог построить список загрузки")
    plan = []
    for item in json.loads(report.read_text(encoding="utf-8")).get("install", []):
        url = item.get("download_info", {}).get("url")
        if url:
            plan.append((item["metadata"]["name"], url))
    return plan


def install_libraries(names):
    print(paint("Downloading / Скачиваем: " + ", ".join(names), "cyan"))
    workdir = Path(tempfile.mkdtemp(prefix="checkify-"))
    try:
        for name, url in download_plan(names, workdir):
            download_with_speed(name, url, workdir)
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install", "--no-index", "--find-links", str(workdir), *names],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    if result.returncode != 0:
        tail = result.stderr.strip().splitlines()
        print(paint(tail[-1] if tail else "pip failed / pip завершился с ошибкой", "red"))
        return False
    importlib.invalidate_caches()
    return not missing_libraries()


def bootstrap_libraries():
    stream_text("Hello")
    spin("Looking for the required libraries...", 1.5)
    missing = missing_libraries()
    if not missing:
        print(paint("All libraries are in place / Все библиотеки на месте", "green"))
        return None
    print(paint("You don't have the required libraries, but it's time to download them! / У вас нет нужных библиотек, но самое время скачать!", "yellow"))
    count = len(missing)
    question = f"Download {count} {library_word_en(count)}? / Скачать {count} {library_word_ru(count)}? y/n: "
    if ask_yes_no(question) == "n":
        print(paint("Bye! / Пока!", "magenta"))
        return 0
    try:
        installed = install_libraries(missing)
    except (OSError, RuntimeError, ValueError) as error:
        print(paint(f"Could not download the libraries / Не удалось скачать библиотеки: {error}", "red"))
        return 1
    if not installed:
        print(paint("The libraries were not installed / Библиотеки не установились", "red"))
        return 1
    print(paint("Libraries installed / Библиотеки установлены", "green"))
    return None


def render_banner(console, animated=False):
    from rich.align import Align
    from rich.text import Text

    for line in logo_lines:
        console.print(Align.center(Text(line, style=logo_style)))
        if animated:
            time.sleep(0.03)
    console.print()


def print_menu(console):
    from rich.panel import Panel
    from rich.text import Text

    menu = Text()
    menu.append("1. ", style="bold cyan")
    menu.append("Check APK / Проверить APK\n")
    menu.append("2. ", style="bold cyan")
    menu.append("Exit / Выход")
    console.print(Panel(menu, title="APK-Checkify", subtitle="by lgteamai · lgteamai.xyz", border_style="cyan"))


def pick_version(console):
    from rich.prompt import Prompt

    console.print("1. Android 11 (API 30)", style="cyan")
    console.print("2. Android 12 (API 31)", style="cyan")
    choice = Prompt.ask("Choose Android version / Выберите версию Android", choices=["1", "2"], console=console)
    return "11" if choice == "1" else "12"


def pick_apk(console):
    from rich.prompt import Prompt

    while True:
        raw = Prompt.ask("APK path / Путь к APK", console=console)
        path = Path(raw.strip().strip('"').strip("'"))
        if path.is_file():
            return path
        console.print("File not found, check the path / Файл не найден, проверьте путь", style="red")


def check_with_status(console, apk, version):
    with console.status("Checking APK... / Проверяем APK...", spinner="dots") as status:
        return run_check(apk, version, lambda text: status.update(f"Checking APK: {text}..."))


def show_report(console, report):
    from rich.panel import Panel
    from rich.text import Text

    errors = report.items("error")
    warnings = report.items("warning")
    border = "red" if errors else "green"
    console.print(Panel(Text(status_line(report), style=f"bold {border}"), border_style=border, expand=False))
    if report.package:
        console.print(Text(f"Package / Пакет: {report.package}  ·  Activity: {report.launcher or 'not found / не найдена'}"))
    for index, item in enumerate(errors, 1):
        console.print(Text(f"{index}. {item.message[0]}", style="bold red"))
        console.print(Text(f"   {item.message[1]}", style="red"))
        console.print(Text(f"   where / где: {item.where}", style="red"))
        console.print(Text(f"   fix / что сделать: {item.fix[0]}"))
        console.print(Text(f"   {item.fix[1]}"))
    for item in warnings:
        console.print(Text(f"! {item.message[0]}", style="yellow"))
        console.print(Text(f"  {item.message[1]}", style="yellow"))
        console.print(Text(f"   fix / что сделать: {item.fix[0]}", style="yellow"))
        console.print(Text(f"   {item.fix[1]}", style="yellow"))


def run_menu():
    from rich.console import Console
    from rich.prompt import Prompt
    from rich.text import Text

    console = Console()
    animated = True
    while True:
        console.clear()
        render_banner(console, animated)
        animated = False
        print_menu(console)
        if Prompt.ask("Choose an option / Выберите пункт", choices=["1", "2"], console=console) == "2":
            console.print(Text("Bye! / Пока!", style="bold magenta"))
            return 0
        version = pick_version(console)
        apk = pick_apk(console)
        report = check_with_status(console, apk, version)
        show_report(console, report)
        Prompt.ask("Press Enter to return to the menu / Нажмите Enter, чтобы вернуться в меню", console=console, default="")


def run_interactive():
    enable_ansi()
    code = bootstrap_libraries()
    if code is not None:
        return code
    return run_menu()


def run_llm(arguments):
    if not arguments.apk or not arguments.android:
        print("Need --android 11|12 and an APK path / Нужны --android 11|12 и путь к APK", file=sys.stderr)
        return 2
    apk = Path(arguments.apk)
    if not apk.is_file():
        print(f"File not found / Файл не найден: {apk}", file=sys.stderr)
        return 2
    report = run_check(apk, arguments.android, lambda text: None)
    print(status_line(report))
    for item in report.findings:
        print(f"{item.level.upper()} {item.code}: {item.message[0]}")
        print(f"  {item.message[1]}")
        print(f"  where / где: {item.where}")
        print(f"  fix / что сделать: {item.fix[0]}")
        print(f"  {item.fix[1]}")
    if arguments.changes:
        Path(arguments.changes).write_text(changes_text(report), encoding="utf-8")
    return 1 if report.items("error") else 0


def parse_arguments(argv):
    parser = argparse.ArgumentParser(description="APK-Checkify: check an APK before installing it / проверка APK перед установкой")
    parser.add_argument("apk", nargs="?", help="path to the APK / путь к APK")
    parser.add_argument("--llm", action="store_true", help="agent mode: no UI and no questions / режим для ИИ-агента: без интерфейса и вопросов")
    parser.add_argument("--android", choices=["11", "12"], help="Android version to check / версия Android для проверки")
    parser.add_argument("--changes", help="file for errors and fixes / файл для ошибок и исправлений")
    return parser.parse_args(argv)


def configure_output():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv=None):
    arguments = parse_arguments(sys.argv[1:] if argv is None else argv)
    configure_output()
    if arguments.llm:
        return run_llm(arguments)
    return run_interactive()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print()
        sys.exit(130)
    except EOFError:
        print()
        sys.exit(0)
