"""自定义粒子形状编辑器（专业模式：写 Python 绘制函数）。"""

from PyQt6.QtCore import QRectF, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from config import user_shapes
from ui import theme
from ui.stripes import StripeDialog


class ShapeCanvas(QWidget):
    """把用户函数画到一小块画布上。"""

    errorChanged = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setMinimumSize(220, 220)
        self._painter_fn = None
        self._error = ""

    def set_painter(self, painter_fn):
        self._painter_fn = painter_fn
        self._error = ""
        self.update()

    def error(self):
        return self._error

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        tokens = theme.colors()
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)

        painter.setPen(QPen(QColor(tokens["border"]), 1))
        painter.setBrush(QColor(tokens["surface_alt"]))
        painter.drawRoundedRect(rect, 10, 10)

        center = rect.center()

        pen = QPen(QColor(tokens["border_strong"]), 1)
        pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.drawLine(
            rect.left() + 12,
            center.y(),
            rect.right() - 12,
            center.y(),
        )
        painter.drawLine(
            center.x(),
            rect.top() + 12,
            center.x(),
            rect.bottom() - 12,
        )

        if self._painter_fn is not None:
            color = QColor(tokens["accent"])

            try:
                painter.save()
                self._painter_fn(
                    painter,
                    center,
                    26.0,
                    0.4,
                    color,
                )
                painter.restore()
            except Exception as exc:
                try:
                    painter.restore()
                except Exception:
                    pass

                self._error = f"{type(exc).__name__}: {exc}"
                self.errorChanged.emit(self._error)

        painter.end()


class ShapeEditorDialog(StripeDialog):
    """管理 user_shapes.json 里的自定义粒子形状。"""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.definitions = user_shapes.load_definitions()
        self.current_id = None
        self._loading = False

        self.setWindowTitle(tr_text("shape_editor.title"))
        self.resize(900, 620)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(450)
        self._debounce.timeout.connect(self._live_preview)

        self._build_ui()
        self._refresh_list()

        # 一个都没有时先给一份模板，方便直接改。
        if self.list.count() == 0:
            self.code_edit.setPlainText(user_shapes.TEMPLATE)
            self._live_preview()

    # ==================================
    # UI
    # ==================================

    def _build_ui(self):
        outer = QHBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)
        outer.setSpacing(14)

        left = QVBoxLayout()
        left.setSpacing(8)

        self.list = QListWidget()
        self.list.currentItemChanged.connect(self._on_selection_changed)
        left.addWidget(self.list, 1)

        list_buttons = QHBoxLayout()

        self.new_button = QPushButton(tr_text("shape_editor.new"))
        self.new_button.clicked.connect(self.new_shape)
        self.delete_button = QPushButton(tr_text("shape_editor.delete"))
        self.delete_button.clicked.connect(self.delete_shape)

        list_buttons.addWidget(self.new_button)
        list_buttons.addWidget(self.delete_button)
        list_buttons.addStretch(1)
        left.addLayout(list_buttons)

        outer.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(8)

        self.hint = QLabel(tr_text("shape_editor.hint"))
        self.hint.setWordWrap(True)
        self.hint.setStyleSheet(
            f"color: {theme.colors()['muted']}; background: transparent;"
        )
        right.addWidget(self.hint)

        name_row = QHBoxLayout()

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText(tr_text("shape_editor.name"))
        name_row.addWidget(self.name_edit, 1)

        self.id_label = QLabel("")
        self.id_label.setStyleSheet(
            f"color: {theme.colors()['muted']}; background: transparent;"
        )
        name_row.addWidget(self.id_label)

        right.addLayout(name_row)

        self.code_edit = QPlainTextEdit()
        self.code_edit.setFont(QFont("Consolas", 10))
        self.code_edit.setTabChangesFocus(False)
        self.code_edit.textChanged.connect(self._on_code_changed)
        right.addWidget(self.code_edit, 1)

        body = QHBoxLayout()
        body.setSpacing(12)

        self.canvas = ShapeCanvas()
        self.canvas.errorChanged.connect(self._show_error)
        body.addWidget(self.canvas, 1)

        side = QVBoxLayout()

        self.test_button = QPushButton(tr_text("shape_editor.test"))
        self.test_button.clicked.connect(self._live_preview)
        side.addWidget(self.test_button)

        self.template_button = QPushButton(tr_text("shape_editor.template"))
        self.template_button.clicked.connect(self.insert_template)
        side.addWidget(self.template_button)

        self.save_button = QPushButton(tr_text("shape_editor.save"))
        self.save_button.setProperty("role", "primary")
        self.save_button.clicked.connect(self.save_current)
        side.addWidget(self.save_button)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(
            f"color: {theme.colors()['muted']}; background: transparent;"
        )
        side.addWidget(self.status_label)
        side.addStretch(1)

        body.addLayout(side, 1)
        right.addLayout(body, 1)

        self.warning = QLabel(tr_text("shape_editor.warning"))
        self.warning.setWordWrap(True)
        self.warning.setStyleSheet(
            f"color: {theme.colors()['warning']}; background: transparent;"
        )
        right.addWidget(self.warning)

        bottom = QHBoxLayout()
        bottom.addStretch(1)

        self.close_button = QPushButton(tr_text("common.close"))
        self.close_button.clicked.connect(self.accept)
        bottom.addWidget(self.close_button)

        right.addLayout(bottom)

        outer.addLayout(right, 2)

    # ==================================
    # 列表
    # ==================================

    def _refresh_list(self, select_id=None):
        self._loading = True
        self.list.clear()

        target = None

        for item in self.definitions:
            row = QListWidgetItem(
                f"{item['name']}  ·  {item['id']}"
            )
            row.setData(Qt.ItemDataRole.UserRole, item["id"])
            self.list.addItem(row)

            if item["id"] == select_id:
                target = row

        if target is None and self.list.count():
            target = self.list.item(0)

        self._loading = False

        self.list.blockSignals(True)
        self.list.setCurrentItem(target)
        self.list.blockSignals(False)

        self._load_item(target)

    def _on_selection_changed(self, current, previous):
        if self._loading:
            return

        self._load_item(current)

    def _load_item(self, item):
        if item is None:
            self.current_id = None
            self.name_edit.clear()
            self.code_edit.setPlainText("")
            self.id_label.setText("")
            self.canvas.set_painter(None)
            self.status_label.setText("")
            self.delete_button.setEnabled(False)
            return

        shape_id = item.data(Qt.ItemDataRole.UserRole)
        definition = self._definition(shape_id)

        if definition is None:
            return

        self.current_id = shape_id
        self.name_edit.setText(definition["name"])
        self.code_edit.setPlainText(definition["code"])
        self.id_label.setText(shape_id)
        self.delete_button.setEnabled(True)
        self.status_label.setText("")

        self._live_preview()

    def _definition(self, shape_id):
        for item in self.definitions:
            if item["id"] == shape_id:
                return item

        return None

    # ==================================
    # 编辑
    # ==================================

    def _on_code_changed(self):
        if not self._loading:
            self._debounce.start()

    def _live_preview(self):
        code = self.code_edit.toPlainText()

        if not code.strip():
            self.canvas.set_painter(None)
            self.status_label.setText("")
            return

        try:
            painter_fn = user_shapes.compile_shape(code)
        except user_shapes.ShapeCodeError as exc:
            self.canvas.set_painter(None)
            self._show_error(str(exc))
            return

        self.canvas.set_painter(painter_fn)
        self._show_error("")

    def _show_error(self, message):
        if not message:
            self.status_label.setText("")
            self.status_label.setStyleSheet(
                f"color: {theme.colors()['muted']};"
                " background: transparent;"
            )
            return

        self.status_label.setText(
            tr_text("shape_editor.error", error=message)
        )
        self.status_label.setStyleSheet(
            f"color: {theme.colors()['danger']};"
            " background: transparent;"
        )

    def insert_template(self):
        self.code_edit.setPlainText(user_shapes.TEMPLATE)

    def new_shape(self):
        existing = {item["id"] for item in self.definitions}

        if len(self.definitions) >= user_shapes.MAX_SHAPES:
            QMessageBox.warning(
                self,
                tr_text("shape_editor.title"),
                tr_text(
                    "shape_editor.full",
                    count=user_shapes.MAX_SHAPES,
                ),
            )
            return

        shape_id = user_shapes.make_id("new_shape", existing)
        label = tr_text("shape_editor.new_name")
        self.definitions.append(
            {
                "id": shape_id,
                "name": label,
                "code": user_shapes.TEMPLATE,
            }
        )
        user_shapes.save_definitions(self.definitions)
        self._refresh_list(shape_id)

    def delete_shape(self):
        if self.current_id is None:
            return

        definition = self._definition(self.current_id)

        if definition is None:
            return

        answer = QMessageBox.question(
            self,
            tr_text("shape_editor.title"),
            tr_text(
                "shape_editor.delete_confirm",
                name=definition["name"],
            ),
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        self.definitions = [
            item
            for item in self.definitions
            if item["id"] != self.current_id
        ]
        user_shapes.save_definitions(self.definitions)
        user_shapes.install()
        self._refresh_list()

    def save_current(self):
        code = self.code_edit.toPlainText()

        try:
            user_shapes.compile_shape(code)
        except user_shapes.ShapeCodeError as exc:
            self._show_error(str(exc))
            QMessageBox.warning(
                self,
                tr_text("shape_editor.title"),
                tr_text("shape_editor.error", error=str(exc)),
            )
            return

        name = self.name_edit.text().strip()

        if not name:
            name = tr_text("shape_editor.new_name")

        existing = {
            item["id"] for item in self.definitions
        }
        shape_id = self.current_id

        if shape_id is None or shape_id not in existing:
            shape_id = user_shapes.make_id(name, existing)

        definition = {
            "id": shape_id,
            "name": name,
            "code": code,
        }

        self.definitions = [
            item
            for item in self.definitions
            if item["id"] != shape_id
        ]
        self.definitions.append(definition)

        saved = user_shapes.save_definitions(self.definitions)
        self.definitions = saved if saved else self.definitions

        user_shapes.install()
        self._refresh_list(shape_id)

        self.status_label.setText(tr_text("shape_editor.saved"))
        self.status_label.setStyleSheet(
            f"color: {theme.colors()['success']};"
            " background: transparent;"
        )

    # ==================================
    # 关闭
    # ==================================

    def accept(self):
        self._debounce.stop()
        super().accept()

    def reject(self):
        self._debounce.stop()
        super().reject()


def tr_text(key, **kwargs):
    from config.i18n import tr

    return tr(key, **kwargs)


def open_shape_editor(parent=None):
    dialog = ShapeEditorDialog(parent)
    dialog.exec()
    dialog.deleteLater()
    return dialog
