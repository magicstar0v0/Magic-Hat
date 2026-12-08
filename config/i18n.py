"""语言包：内置 JSON 词条 + 用户可导入的 .lang 文件。

词条键是扁平的点分字符串（``menu.status``）。
查找顺序：当前语言 → 英文 → 调用方 default → key 本身。

内置语言放在 ``config/lang/<code>.json``（随程序发布）；
用户语言包放在 **main.py 所在的根目录**（``core.paths.PROGRAM_DIR``）或
用户数据目录（``core.paths.APP_DIR``），后缀为 ``.lang``，
格式参考 Minecraft 基岩版语言文件：

    ## 注释
    language.name=Français
    menu.status=Statut
    menu.exit=Quitter

文件名（去掉 .lang）就是语言代码，例如 ``fr_FR.lang`` → ``fr_FR``。
值里的 ``\\n`` 会转成换行；``=`` 之后的空白会去掉。
"""

import json
import os
import time

from core.paths import APP_DIR, CONFIG_DIR, PROGRAM_DIR


LANG_EXTENSION = ".lang"
DEFAULT_LANGUAGE = "en"

# 运行中语言文件被改动时，最多每 2 秒检查一次。
CHECK_INTERVAL = 2.0

# 内置 JSON 词条：优先用程序目录里随程序发布的，其次用户目录里的副本。
BUILTIN_LANG_DIRS = (
    PROGRAM_DIR / "config" / "lang",
    CONFIG_DIR / "lang",
)

# 用户 .lang 包：程序目录（main.py 同级）和用户数据目录都认。
PACK_DIRS = (PROGRAM_DIR, APP_DIR)

GLOBAL_LANG_DIR = str(BUILTIN_LANG_DIRS[0])

BUILTIN_LANGUAGES = (
    ("en", "English"),
    ("zh-CN", "简体中文"),
)

LANGUAGES = BUILTIN_LANGUAGES

_strings = {}
_default_strings = {}
_current = DEFAULT_LANGUAGE
_listeners = []
_cache = {}
_last_check = 0.0


# ==================================================
# 语言列表
# ==================================================

def _pack_files():
    """扫描可放 .lang 的目录，返回 {code: path}；用户目录优先。"""
    found = {}

    for directory in PACK_DIRS:
        directory = str(directory)

        try:
            names = sorted(os.listdir(directory))
        except OSError:
            continue

        for name in names:
            if not name.lower().endswith(LANG_EXTENSION):
                continue

            code = name[: -len(LANG_EXTENSION)]

            if not code or code.startswith("."):
                continue

            path = os.path.join(directory, name)

            if os.path.isfile(path):
                found[code] = path

    return found


def pack_paths():
    """给界面/测试用：{code: path}。"""
    return _pack_files()


def language_path(code):
    packs = _pack_files()

    if code in packs:
        return packs[code]

    for directory in BUILTIN_LANG_DIRS:
        path = directory / f"{code}.json"

        if path.is_file():
            return str(path)

    return str(BUILTIN_LANG_DIRS[-1] / f"{code}.json")


def available_languages():
    """返回 [(code, 显示名)]；用户 .lang 包排在内置语言后面。"""
    packs = _pack_files()

    entries = []
    seen = set()

    for code, name in BUILTIN_LANGUAGES:
        if code in packs:
            name = _pack_name(code) or name

        entries.append((code, name))
        seen.add(code)

    for code in sorted(packs):
        if code in seen:
            continue

        entries.append((code, _pack_name(code) or code))
        seen.add(code)

    return entries


def language_codes():
    return [code for code, _name in available_languages()]


def is_supported(code):
    return code in language_codes()


def language_name(code):
    for supported, name in available_languages():
        if supported == code:
            return name

    return str(code or "")


# ==================================================
# 读取词条
# ==================================================

def parse_lang_text(text):
    """解析基岩版风格的 key=value 文本。"""
    strings = {}

    for raw_line in str(text or "").splitlines():
        line = raw_line.strip()

        if not line or line.startswith("#"):
            continue

        if "=" not in line:
            continue

        key, _, value = line.partition("=")
        key = key.strip()

        if not key:
            continue

        value = value.strip()
        value = value.replace("\\n", "\n").replace("\\t", "\t")

        strings[key] = value

    return strings


def _read(code):
    """读取一个语言的词条：.lang 包优先，否则内置 JSON。"""
    path = language_path(code)

    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return {}

    cached = _cache.get(code)

    if cached and cached.get("path") == path and cached.get("mtime") == mtime:
        return cached.get("strings", {})

    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            raw = handle.read()
    except OSError:
        return {}

    if path.lower().endswith(LANG_EXTENSION):
        strings = parse_lang_text(raw)
    else:
        try:
            data = json.loads(raw)
        except ValueError:
            data = {}

        strings = data if isinstance(data, dict) else {}

    _cache[code] = {
        "path": path,
        "mtime": mtime,
        "strings": strings,
    }

    return strings


def _pack_name(code):
    """从 .lang 里读 language.name 作为显示名。"""
    strings = _read(code)
    name = strings.get("language.name")

    return str(name).strip() if name else ""


def _load(code):
    return dict(_read(code))


def reload(code=None):
    """重新读盘；code 为空时清空全部缓存。"""
    global _default_strings

    if code is None:
        _cache.clear()
    else:
        _cache.pop(code, None)

    _default_strings = _load(DEFAULT_LANGUAGE)


def refresh():
    """重新扫描 .lang 并重载当前语言（菜单打开时调用）。"""
    global _default_strings, _strings, _last_check

    _default_strings = _load(DEFAULT_LANGUAGE)
    _strings = _load(_current)
    _last_check = time.time()

    return available_languages()


def maybe_refresh(force=False):
    """语言文件被改动时自动重载，避免界面一直用启动时缓存的旧词条。"""
    global _last_check, _strings, _default_strings

    now = time.time()

    if not force and now - _last_check < CHECK_INTERVAL:
        return False

    _last_check = now
    changed = False

    for code in (_current, DEFAULT_LANGUAGE):
        path = language_path(code)
        cached = _cache.get(code)

        if cached is None or cached.get("path") != path:
            changed = True
            continue

        try:
            current_mtime = os.path.getmtime(path)
        except OSError:
            current_mtime = None

        if cached.get("mtime") != current_mtime:
            changed = True

    if not changed:
        return False

    _default_strings = _load(DEFAULT_LANGUAGE)
    _strings = _load(_current)
    return True


# ==================================================
# 切换
# ==================================================

def set_language(code):
    global _current, _strings, _default_strings

    if not is_supported(code):
        code = DEFAULT_LANGUAGE

    _default_strings = _load(DEFAULT_LANGUAGE)
    _strings = _load(code)
    _current = code

    for listener in list(_listeners):
        try:
            listener(code)
        except Exception as exc:
            print("Language listener failed:", type(exc).__name__, exc)

    return code


def current_language():
    return _current


def add_listener(listener):
    if callable(listener) and listener not in _listeners:
        _listeners.append(listener)


def remove_listener(listener):
    if listener in _listeners:
        _listeners.remove(listener)


# ==================================================
# 查表
# ==================================================

def tr(key, default=None, **kwargs):
    maybe_refresh()

    text = _strings.get(key)

    if text is None:
        text = _default_strings.get(key)

    if text is None:
        text = default if default is not None else key

    text = str(text)

    if kwargs:
        try:
            text = text.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            pass

    return text


set_language(DEFAULT_LANGUAGE)
