"""模型选择页：首次启动或没有可用模型时，在这里选模型、导入模型包或新建模型。"""

import os

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from config.i18n import tr
from core import paths
from ui import icons, theme
from ui.stripes import StripeDialog


CARD_WIDTH = 190
CARD_HEIGHT = 278
PREVIEW_SIZE = 132


class ModelSelectWindow(StripeDialog):
    """选择模型；没有模型时给出“导入模型包 / 新建模型”的入口。"""

    def __init__(
            self,
            models,
            callback,
            error=None,
            on_cancel=None,
            controller=None,
            parent=None,
    ):
        super().__init__(parent)

        self.callback = callback
        self.on_cancel = on_cancel
        self.controller = controller
        self._models = list(models or [])
        self._selected = False
        self._cancel_notified = False

        self.setWindowTitle(tr("select_model.title"))
        self.resize(880, 560)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 20, 22, 18)
        outer.setSpacing(12)

        # ==================================
        # 标题 / 说明
        # ==================================

        title = QLabel(tr("select_model.title"))
        title.setStyleSheet("font-size: 18px; font-weight: 600;")
        outer.addWidget(title)

        hint = QLabel(tr("select_model.hint"))
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {theme.colors()['muted']};")
        outer.addWidget(hint)

        if error:
            message = QLabel(str(error))
            message.setWordWrap(True)
            message.setStyleSheet(
                f"color: {theme.colors()['danger']};"
            )
            outer.addWidget(message)

        # ==================================
        # 模型列表
        # ==================================

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self.scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.scroll.setStyleSheet("QScrollArea { background: transparent; }")

        self._cards_host = QWidget()
        self._cards_layout = QHBoxLayout(self._cards_host)
        self._cards_layout.setContentsMargins(0, 4, 0, 4)
        self._cards_layout.setSpacing(14)
        self._cards_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.scroll.setWidget(self._cards_host)
        outer.addWidget(self.scroll, 1)

        self.empty_panel = self._build_empty_panel()
        outer.addWidget(self.empty_panel, 1)

        # ==================================
        # 底部按钮
        # ==================================

        buttons = QHBoxLayout()
        buttons.setSpacing(8)

        self.open_button = QPushButton(tr("select_model.open_models"))
        self.open_button.setIcon(icons.icon("folder"))
        self.open_button.clicked.connect(self.open_models_folder)
        buttons.addWidget(self.open_button)

        if self.controller is None:
            self.open_button.setVisible(False)

        buttons.addStretch(1)

        self.import_button = QPushButton(tr("models.import"))
        self.import_button.setIcon(icons.icon("download"))
        self.import_button.clicked.connect(self.import_model)
        buttons.addWidget(self.import_button)

        self.create_button = QPushButton(tr("models.new"))
        self.create_button.setIcon(icons.icon("plus"))
        self.create_button.setProperty("role", "primary")
        self.create_button.clicked.connect(self.create_model)
        buttons.addWidget(self.create_button)

        self.close_button = QPushButton(tr("common.close"))
        self.close_button.clicked.connect(self.reject)
        buttons.addWidget(self.close_button)

        outer.addLayout(buttons)

        self.reload()

    # ==================================
    # 模型卡片
    # ==================================

    def _build_empty_panel(self):
        panel = QFrame()
        panel.setObjectName("card")

        inner = QVBoxLayout(panel)
        inner.setContentsMargins(28, 26, 28, 26)
        inner.setSpacing(12)
        inner.setAlignment(Qt.AlignmentFlag.AlignCenter)

        icon_label = QLabel()
        icon_label.setPixmap(icons.pixmap("models", theme.colors()["accent"], 56))
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        inner.addWidget(icon_label, 0, Qt.AlignmentFlag.AlignHCenter)

        empty_title = QLabel(tr("select_model.empty_title"))
        empty_title.setStyleSheet("font-size: 16px; font-weight: 600;")
        empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        inner.addWidget(empty_title)

        empty_hint = QLabel(tr("select_model.empty_hint"))
        empty_hint.setWordWrap(True)
        empty_hint.setFixedWidth(540)
        empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_hint.setStyleSheet(f"color: {theme.colors()['muted']};")
        inner.addWidget(empty_hint, 0, Qt.AlignmentFlag.AlignHCenter)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        actions.addStretch(1)

        import_button = QPushButton(tr("models.import"))
        import_button.setIcon(icons.icon("download"))
        import_button.clicked.connect(self.import_model)
        actions.addWidget(import_button)

        create_button = QPushButton(tr("models.new"))
        create_button.setIcon(icons.icon("plus"))
        create_button.setProperty("role", "primary")
        create_button.clicked.connect(self.create_model)
        actions.addWidget(create_button)

        actions.addStretch(1)
        inner.addLayout(actions)

        return panel

    def _build_card(self, model):
        card = QFrame()
        card.setObjectName("card")
        card.setFixedSize(CARD_WIDTH, CARD_HEIGHT)

        inner = QVBoxLayout(card)
        inner.setContentsMargins(12, 12, 12, 12)
        inner.setSpacing(8)

        image = QLabel()
        image.setFixedSize(PREVIEW_SIZE, PREVIEW_SIZE)
        image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        image.setStyleSheet("background: transparent;")

        preview = None

        try:
            preview = model.get_preview_path()
        except Exception:
            preview = None

        if preview is not None:
            pixmap = QPixmap(preview)

            if not pixmap.isNull():
                image.setPixmap(
                    pixmap.scaled(
                        PREVIEW_SIZE,
                        PREVIEW_SIZE,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
            else:
                image.setText(tr("select_model.no_preview"))
        else:
            image.setText(tr("select_model.no_preview"))

        inner.addWidget(image, 0, Qt.AlignmentFlag.AlignHCenter)

        name = QLabel(str(getattr(model, "name", model.id)))
        name.setWordWrap(True)
        name.setStyleSheet("font-weight: 600;")
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        inner.addWidget(name)

        model_id = QLabel(str(getattr(model, "id", "")))
        model_id.setStyleSheet(
            f"color: {theme.colors()['muted']}; font-size: 11px;"
        )
        model_id.setAlignment(Qt.AlignmentFlag.AlignCenter)
        inner.addWidget(model_id)

        inner.addStretch(1)

        button = QPushButton(tr("select_model.use"))
        button.setProperty("role", "primary")
        button.clicked.connect(
            lambda checked=False, m=model: self.select(m)
        )
        inner.addWidget(button)

        return card

    # ==================================
    # 刷新列表
    # ==================================

    def reload(self):
        while self._cards_layout.count():
            item = self._cards_layout.takeAt(0)
            widget = item.widget()

            if widget is not None:
                widget.deleteLater()

        self._cards_layout.addStretch(1)

        has_models = bool(self._models)

        if not has_models:
            self.scroll.setVisible(False)
            self.empty_panel.setVisible(True)
        else:
            self.scroll.setVisible(True)
            self.empty_panel.setVisible(False)

        # 空列表时入口在空白卡片里，底部就不再重复放一组按钮。
        self.import_button.setVisible(has_models)
        self.create_button.setVisible(has_models)

        if not has_models:
            return

        for model in self._models:
            self._cards_layout.insertWidget(
                self._cards_layout.count() - 1,
                self._build_card(model),
            )

    def rescan(self):
        """重新扫描模型目录；扫描失败时保留原来的列表。"""
        if self.controller is None:
            return

        try:
            self.controller.rescan()
        except Exception as exc:
            print("Failed to rescan models:", exc)

        try:
            models = self.controller.get_models()
        except Exception:
            models = None

        if models is not None:
            self._models = list(models)

        self.reload()

    def _find_model(self, model_id):
        if not model_id:
            return None

        target = str(model_id).casefold()

        for model in self._models:
            if str(getattr(model, "id", "")).casefold() == target:
                return model

        return None

    # ==================================
    # 导入 / 新建
    # ==================================

    def import_model(self):
        from menu.import_package import import_model_package

        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("import.title"),
            "",
            tr("import.filter"),
        )

        if not path:
            return None

        status, model_id, message = import_model_package(path)

        if status == "exists":
            answer = QMessageBox.question(
                self,
                tr("import.title"),
                str(message),
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No,
            )

            if answer != QMessageBox.StandardButton.Yes:
                return None

            status, model_id, message = import_model_package(
                path,
                replace=True,
            )

        if status != "ok":
            QMessageBox.warning(
                self,
                tr("import.title"),
                str(message),
            )
            return None

        self.rescan()

        model = self._find_model(model_id)

        if model is not None:
            self.select(model)

        return model_id

    def create_model(self):
        from menu.model_wizard import ModelWizardDialog

        dialog = ModelWizardDialog(self)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        model_id = dialog.model_id
        dialog.deleteLater()

        if not accepted or not model_id:
            return None

        self.rescan()

        model = self._find_model(model_id)

        if model is not None:
            self.select(model)

        return model_id

    # ==================================
    # 目录 / 选择 / 关闭
    # ==================================

    def open_models_folder(self):
        directory = str(paths.MODELS_DIR)

        try:
            os.makedirs(directory, exist_ok=True)
        except OSError:
            pass

        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl.fromLocalFile(directory))

    def select(self, model):
        self._selected = True

        try:
            self.callback(model)
        finally:
            self.close()

    def _notify_cancel(self):
        if self._selected or self._cancel_notified:
            return

        self._cancel_notified = True

        if self.on_cancel is None:
            return

        try:
            self.on_cancel()
        except Exception as exc:
            print(
                "Model select cancelled callback failed:",
                type(exc).__name__,
                exc,
            )

    def reject(self):
        super().reject()
        self._notify_cancel()

    def closeEvent(self, event):
        super().closeEvent(event)
        self._notify_cancel()

    # ==================================
    # 屏幕自适应 / 居中
    # ==================================

    def showEvent(self, event):
        super().showEvent(event)
        self._center_on_screen()
        QTimer.singleShot(0, self._center_on_screen)

    def _center_on_screen(self):
        screen = self.screen() or QApplication.primaryScreen()

        if screen is None:
            return

        area = screen.availableGeometry()
        self.move(
            area.center().x() - self.width() // 2,
            area.center().y() - self.height() // 2,
        )
