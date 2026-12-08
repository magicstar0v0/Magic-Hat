"""日志与崩溃记录：写到 APP_DIR/logs/magichat.log。

启动时调用一次 ``setup()`` 即可：
- 按 2 MB 滚动，保留 3 份；
- 未捕获异常（主线程 / 线程）写 critical；
- faulthandler 记录段错误等硬崩溃；
- 打包成窗口程序后 sys.stdout/stderr 为 None，这里换成日志写入器，
  避免 print 直接报错。
"""

import faulthandler
import logging
import sys
import threading

from logging.handlers import RotatingFileHandler

from core.paths import APP_DIR


LOG_DIR = APP_DIR / "logs"
LOG_FILE = LOG_DIR / "magichat.log"

MAX_BYTES = 2_000_000
BACKUP_COUNT = 3

_installed = False
_fault_file = None
_original_excepthook = None


class _LogWriter:
    """把 print 输出接到 logging，窗口模式下不再丢日志。"""

    def __init__(self, name, level):
        self._logger = logging.getLogger(name)
        self._level = level

    def write(self, text):
        text = str(text or "").rstrip()

        if not text:
            return

        for line in text.splitlines():
            self._logger.log(self._level, line)

    def flush(self):
        pass

    def isatty(self):
        return False


def log_path():
    return str(LOG_FILE)


def setup(level=logging.INFO):
    """安装日志；重复调用无害。返回日志文件路径。"""
    global _installed, _fault_file

    if _installed:
        return str(LOG_FILE)

    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print("Failed to create log directory:", exc)

    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s [%(name)s] %(message)s"
    )

    root = logging.getLogger()
    root.setLevel(level)

    try:
        handler = RotatingFileHandler(
            str(LOG_FILE),
            maxBytes=MAX_BYTES,
            backupCount=BACKUP_COUNT,
            encoding="utf-8",
        )
        handler.setFormatter(formatter)
        root.addHandler(handler)

    except OSError as exc:
        print("Failed to open log file:", exc)

    if sys.stderr is not None:
        console = logging.StreamHandler(sys.stderr)
        console.setFormatter(formatter)
        root.addHandler(console)

    # pythonw / 打包后的窗口程序没有控制台。
    if getattr(sys, "stdout", None) is None:
        sys.stdout = _LogWriter("stdout", logging.INFO)

    if getattr(sys, "stderr", None) is None:
        sys.stderr = _LogWriter("stderr", logging.WARNING)

    try:
        _fault_file = open(LOG_FILE, "a", encoding="utf-8")
        faulthandler.enable(_fault_file)
    except OSError:
        _fault_file = None

    _install_hooks()
    _install_qt_handler()

    _installed = True
    logging.getLogger("app").info(
        "Logging started: %s", LOG_FILE
    )

    return str(LOG_FILE)


def _install_hooks():
    global _original_excepthook

    _original_excepthook = sys.excepthook

    def hook(exc_type, exc_value, exc_traceback):
        logging.getLogger("crash").critical(
            "Uncaught exception",
            exc_info=(exc_type, exc_value, exc_traceback),
        )

        try:
            if _original_excepthook is not None:
                _original_excepthook(
                    exc_type,
                    exc_value,
                    exc_traceback,
                )
        except Exception:
            pass

    sys.excepthook = hook

    try:
        def thread_hook(args):
            logging.getLogger("crash").critical(
                "Uncaught thread exception in %r",
                getattr(args.thread, "name", "?"),
                exc_info=(
                    args.exc_type,
                    args.exc_value,
                    args.exc_traceback,
                ),
            )

        threading.excepthook = thread_hook

    except Exception:
        pass


def _install_qt_handler():
    try:
        from PyQt6.QtCore import QtMsgType, qInstallMessageHandler
    except Exception:
        return

    levels = {
        QtMsgType.QtDebugMsg: logging.DEBUG,
        QtMsgType.QtInfoMsg: logging.INFO,
        QtMsgType.QtWarningMsg: logging.WARNING,
        QtMsgType.QtCriticalMsg: logging.ERROR,
        QtMsgType.QtFatalMsg: logging.CRITICAL,
    }

    def handler(mode, context, message):
        level = levels.get(mode, logging.INFO)

        if not logging.getLogger().isEnabledFor(level):
            return

        logging.getLogger("qt").log(level, "%s", message)

    try:
        qInstallMessageHandler(handler)
    except Exception:
        pass


def shutdown():
    """关闭日志句柄（退出 / 卸载前调用），避免数据目录被占用。"""
    global _fault_file

    root = logging.getLogger()

    for handler in list(root.handlers):
        try:
            root.removeHandler(handler)
            handler.close()
        except Exception:
            pass

    if _fault_file is not None:
        try:
            faulthandler.disable()
        except Exception:
            pass

        try:
            _fault_file.close()
        except Exception:
            pass

        _fault_file = None
