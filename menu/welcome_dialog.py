"""首次启动的欢迎向导，以及“打开数据目录”的小工具。"""

import os

from PyQt6.QtCore import Qt, QTimer, QUrl
from PyQt6.QtGui import QDesktopServices, QPixmap
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from core import paths
from config.i18n import tr
from ui import theme
from ui.stripes import StripeDialog


BULLET_KEYS = (
    "welcome.left",
    "welcome.right",
    "welcome.editor",
    "welcome.animations",
    "welcome.language",
    "welcome.check",
)

ILLUSTRATION_SIZE = (300, 450)


def open_data_folder():
    """在资源管理器里打开用户数据目录。"""
    directory = str(paths.APP_DIR)

    try:
        os.makedirs(directory, exist_ok=True)
    except OSError:
        pass

    return QDesktopServices.openUrl(QUrl.fromLocalFile(directory))


class WelcomeDialog(StripeDialog):
    """第一次启动时告诉用户：左键/右键怎么用、在哪里改动作和动画。"""

    def __init__(self, parent, data_dir=None):
        super().__init__(parent)

        self.data_dir = str(data_dir or paths.APP_DIR)

        self.setWindowTitle(tr("welcome.title"))
        self.resize(900, 560)

        root = QHBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(18)

        self.illustration = QLabel()
        self.illustration.setFixedSize(*ILLUSTRATION_SIZE)
        self.illustration.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.illustration.setStyleSheet("background: transparent;")

        illustration = self._load_illustration()

        if illustration is None:
            self.illustration.hide()
        else:
            self.illustration.setPixmap(illustration)

        root.addWidget(self.illustration)

        outer = QVBoxLayout()
        outer.setSpacing(8)

        title = QLabel(tr("welcome.title"))
        title.setStyleSheet("font-size: 16px; font-weight: 600;")
        outer.addWidget(title)

        intro = QLabel(tr("welcome.intro"))
        intro.setWordWrap(True)
        intro.setMaximumWidth(520)
        outer.addWidget(intro)

        for key in BULLET_KEYS:
            line = QLabel("• " + tr(key))
            line.setWordWrap(True)
            line.setMaximumWidth(520)
            line.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )
            outer.addWidget(line)

        outer.addStretch(1)

        data_label = QLabel(
            tr("welcome.data", path=self.data_dir)
        )
        data_label.setWordWrap(True)
        data_label.setMaximumWidth(520)
        data_label.setStyleSheet(
            f"color: {theme.colors()['muted']};"
        )
        outer.addWidget(data_label)

        buttons = QHBoxLayout()

        self.open_button = QPushButton(tr("welcome.open_folder"))
        self.open_button.clicked.connect(
            lambda: open_data_folder()
        )
        buttons.addWidget(self.open_button)

        buttons.addStretch(1)

        self.start_button = QPushButton(tr("welcome.start"))
        self.start_button.setProperty("role", "primary")
        self.start_button.clicked.connect(self.accept)
        buttons.addWidget(self.start_button)

        outer.addLayout(buttons)

        root.addLayout(outer, 1)

        self._center_on_screen(parent)

    def showEvent(self, event):
        super().showEvent(event)

        # 布局算完最终尺寸后再居中一次（文字宽度会撑大窗口）；
        # Windows 还会在 show 之后按父窗口重新定位，所以再延迟一次。
        self._center_on_screen(self.parent())
        QTimer.singleShot(
            0,
            lambda: self._center_on_screen(self.parent()),
        )

    def _center_on_screen(self, parent):
        from PyQt6.QtWidgets import QApplication

        screen = parent.screen() if parent is not None else None
        screen = screen or QApplication.primaryScreen()

        if screen is None:
            return

        area = screen.availableGeometry()

        self.move(
            area.center().x() - self.width() // 2,
            area.center().y() - self.height() // 2,
        )

    def _load_illustration(self):
        """欢迎插画：assets/welcome.jpg；缺失时退回纯文字。"""
        path = paths.PROGRAM_DIR / "assets" / "welcome.jpg"

        if not path.is_file():
            return None

        pixmap = QPixmap(str(path))

        if pixmap.isNull():
            return None

        return pixmap.scaled(
            ILLUSTRATION_SIZE[0],
            ILLUSTRATION_SIZE[1],
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

    def accept(self):
        super().accept()


def should_show_guide(pet):
    """第一次成功启动模型、且还没看过向导时返回 True。"""
    user_config = getattr(pet, "user_config", None)

    if user_config is None:
        return False

    try:
        if user_config.get("guide_done", False):
            return False
    except Exception:
        return False

    if getattr(pet, "model", None) is None:
        return False

    if getattr(pet, "_guide_shown", False):
        return False

    return True


def maybe_show_guide(pet):
    """显示欢迎向导；第一次显示后写入 guide_done，避免每次启动都弹。"""
    if not should_show_guide(pet):
        return None

    pet._guide_shown = True

    user_config = getattr(pet, "user_config", None)

    if user_config is not None:
        try:
            user_config.set("guide_done", True)
        except Exception as exc:
            print("Failed to save guide flag:", exc)

    try:
        dialog = WelcomeDialog(pet, str(paths.APP_DIR))
        dialog.exec()
        return dialog
    except Exception as exc:
        print(
            "Failed to show welcome guide:",
            type(exc).__name__,
            exc,
        )
        return None
