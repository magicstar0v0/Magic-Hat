"""外观设置：强调色（RGB）与条纹背景预览。"""

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialogButtonBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ui import patterns, stripes, theme
from ui.stripes import StripeDialog


PRESETS = (
    ("Ocean", (79, 156, 249)),
    ("Indigo", (124, 126, 255)),
    ("Mint", (94, 214, 178)),
    ("Sunset", (244, 138, 106)),
    ("Sakura", (232, 122, 178)),
    ("Lilac", (167, 139, 250)),
    ("Amber", (227, 179, 92)),
    ("Slate", (148, 163, 184)),
)


class PreviewPanel(QWidget):
    """一块小型预览：卡片 + 按钮 + 输入框 + 条纹背景。"""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setMinimumHeight(150)
        self._phase = 0.0
        self._pattern = theme.current_pattern()

    def set_phase(self, phase):
        self._phase = phase
        self.update()

    def set_pattern(self, pattern_id):
        self._pattern = pattern_id
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(self.rect())

        patterns.paint(
            painter,
            rect,
            self._phase,
            theme.current_accent(),
            self._pattern,
        )

        tokens = theme.colors()
        accent = QColor(tokens["accent"])

        # 半透明卡片
        card = QRectF(rect.left() + 14, rect.top() + 14, rect.width() - 28, rect.height() - 28)
        painter.setPen(QColor(tokens["border"]))
        card_color = QColor(tokens["surface"])
        card_color.setAlpha(225)
        painter.setBrush(card_color)
        painter.drawRoundedRect(card, 12, 12)

        # 标题条
        title = QRectF(card.left() + 14, card.top() + 14, card.width() * 0.45, 10)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(tokens["text"]))
        painter.drawRoundedRect(title, 5, 5)

        # 强调色按钮
        button = QRectF(card.left() + 14, card.top() + 40, 96, 30)
        painter.setBrush(accent)
        painter.drawRoundedRect(button, 8, 8)

        # 灰色按钮
        button2 = QRectF(button.right() + 12, button.top(), 88, 30)
        painter.setBrush(QColor(tokens["surface_alt"]))
        painter.setPen(QColor(tokens["border"]))
        painter.drawRoundedRect(button2, 8, 8)

        # 输入框
        field = QRectF(card.left() + 14, card.top() + 84, card.width() - 28, 30)
        painter.setPen(QColor(tokens["border"]))
        painter.setBrush(QColor(tokens["surface"]))
        painter.drawRoundedRect(field, 8, 8)

        painter.end()


class AppearanceDialog(StripeDialog):
    """选择强调色，实时预览条纹背景。"""

    def __init__(self, parent, user_config=None):
        super().__init__(parent)

        self.user_config = user_config
        self._original = theme.current_accent()
        self._selected = theme.current_accent()
        self._original_pattern = theme.current_pattern()
        self._pattern = theme.current_pattern()
        self._original_mode = theme.current_mode()
        self._mode = theme.current_mode()

        self.setWindowTitle(tr_text("appearance.title"))
        self.resize(560, 520)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 20, 22, 20)
        outer.setSpacing(14)

        title = QLabel(tr_text("appearance.title"))
        title.setStyleSheet(
            "font-size: 18px; font-weight: 600; background: transparent;"
        )

        subtitle = QLabel(tr_text("appearance.subtitle"))
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet(
            f"color: {theme.colors()['muted']}; background: transparent;"
        )

        outer.addWidget(title)
        outer.addWidget(subtitle)

        self.preview = PreviewPanel()
        outer.addWidget(self.preview, 1)

        swatch_title = QLabel(tr_text("appearance.presets"))
        swatch_title.setStyleSheet("background: transparent;")
        outer.addWidget(swatch_title)

        grid = QGridLayout()
        grid.setSpacing(8)

        self.swatches = []

        for index, (name, rgb) in enumerate(PRESETS):
            button = QPushButton(name)
            button.setCheckable(True)
            button.setFixedHeight(34)
            button.setStyleSheet(
                "QPushButton {"
                f" background: rgba({rgb[0]}, {rgb[1]}, {rgb[2]}, 0.18);"
                f" border: 1px solid rgba({rgb[0]}, {rgb[1]}, {rgb[2]}, 0.55);"
                " border-radius: 8px;"
                "}"
                "QPushButton:checked {"
                f" border: 2px solid rgb({rgb[0]}, {rgb[1]}, {rgb[2]});"
                "}"
            )
            button.clicked.connect(
                lambda checked=False, value=rgb: self.choose(value)
            )
            grid.addWidget(button, index // 4, index % 4)
            self.swatches.append((button, rgb))

        outer.addLayout(grid)

        pattern_title = QLabel(tr_text("appearance.patterns"))
        pattern_title.setStyleSheet("background: transparent;")
        outer.addWidget(pattern_title)

        pattern_row = QHBoxLayout()
        pattern_row.setSpacing(8)

        self.pattern_buttons = []

        for pattern_id in patterns.pattern_ids():
            button = QPushButton(
                tr_text(patterns.label_key(pattern_id))
            )
            button.setCheckable(True)
            button.clicked.connect(
                lambda checked=False, value=pattern_id:
                self.choose_pattern(value)
            )
            pattern_row.addWidget(button)
            self.pattern_buttons.append((button, pattern_id))

        pattern_row.addStretch(1)
        outer.addLayout(pattern_row)

        mode_title = QLabel(tr_text("appearance.mode"))
        mode_title.setStyleSheet("background: transparent;")
        outer.addWidget(mode_title)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(8)

        self.mode_buttons = []

        for mode_id in ("dark", "light"):
            button = QPushButton(
                tr_text(f"appearance.mode_{mode_id}")
            )
            button.setCheckable(True)
            button.clicked.connect(
                lambda checked=False, value=mode_id:
                self.choose_mode(value)
            )
            mode_row.addWidget(button)
            self.mode_buttons.append((button, mode_id))

        mode_row.addStretch(1)
        outer.addLayout(mode_row)

        scale_title = QLabel(tr_text("appearance.scale"))
        scale_title.setStyleSheet("background: transparent;")
        outer.addWidget(scale_title)

        scale_row = QHBoxLayout()

        self.scale_combo = QComboBox()

        for value in (0.9, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0):
            self.scale_combo.addItem(f"{value:g}x", value)

        index = self.scale_combo.findData(self._scale_value())

        if index >= 0:
            self.scale_combo.setCurrentIndex(index)

        scale_row.addWidget(self.scale_combo)

        scale_hint = QLabel(tr_text("appearance.scale_hint"))
        scale_hint.setStyleSheet(
            f"color: {theme.colors()['muted']};"
            " background: transparent;"
        )
        scale_row.addWidget(scale_hint, 1)

        outer.addLayout(scale_row)

        popup_row = QHBoxLayout()

        self.popup_check = QCheckBox(tr_text("appearance.status_popup"))
        self.popup_check.setChecked(self._popup_enabled())
        popup_row.addWidget(self.popup_check)
        popup_row.addStretch(1)

        outer.addLayout(popup_row)

        custom_row = QHBoxLayout()

        self.custom_button = QPushButton(tr_text("appearance.custom"))
        self.custom_button.clicked.connect(self.pick_custom)
        custom_row.addWidget(self.custom_button)

        self.rgb_label = QLabel("")
        self.rgb_label.setStyleSheet(
            f"color: {theme.colors()['muted']}; background: transparent;"
        )
        custom_row.addWidget(self.rgb_label, 1)

        outer.addLayout(custom_row)

        buttons = QHBoxLayout()

        self.reset_button = QPushButton(tr_text("appearance.reset"))
        self.reset_button.clicked.connect(
            lambda: self.choose(theme.DEFAULT_ACCENT)
        )
        buttons.addWidget(self.reset_button)

        buttons.addStretch(1)

        box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)

        ok_button = box.button(QDialogButtonBox.StandardButton.Ok)
        if ok_button is not None:
            ok_button.setText(tr_text("common.ok"))
            ok_button.setProperty("role", "primary")

        cancel_button = box.button(QDialogButtonBox.StandardButton.Cancel)
        if cancel_button is not None:
            cancel_button.setText(tr_text("common.cancel"))

        buttons.addWidget(box)
        outer.addLayout(buttons)

        self._preview_timer = self._stripe_timer
        self._preview_timer.timeout.connect(self._refresh_preview)

        self.choose(theme.current_accent())
        self.choose_pattern(theme.current_pattern())
        self.choose_mode(theme.current_mode(), live=False)

    # ==================================
    # 选择
    # ==================================

    def _popup_enabled(self):
        if self.user_config is None:
            return True

        try:
            return bool(
                self.user_config.get("show_status_popup", True)
            )
        except Exception:
            return True

    def _scale_value(self):
        if self.user_config is None:
            return 1.0

        try:
            value = float(self.user_config.get("ui_scale", 1.0))
        except (TypeError, ValueError):
            return 1.0

        for allowed in (0.9, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0):
            if abs(value - allowed) < 1e-6:
                return allowed

        return 1.0

    def choose(self, rgb):
        rgb = theme.normalize_rgb(rgb)
        self._selected = rgb
        theme.set_accent(rgb)

        self.rgb_label.setText(
            f"RGB({rgb[0]}, {rgb[1]}, {rgb[2]})"
        )

        for button, value in self.swatches:
            button.setChecked(tuple(value) == tuple(rgb))

        self.update()
        self._refresh_preview()

    def choose_pattern(self, pattern_id):
        self._pattern = str(pattern_id)
        theme.set_pattern(self._pattern)

        for button, value in self.pattern_buttons:
            button.setChecked(value == self._pattern)

        self.preview.set_pattern(self._pattern)
        self.update()

    def choose_mode(self, mode, live=True):
        self._mode = theme.set_mode(mode)

        for button, value in self.mode_buttons:
            button.setChecked(value == self._mode)

        if live:
            theme.apply(force=True)
            self.update()
            self._refresh_preview()

    def pick_custom(self):
        color = QColorDialog.getColor(
            QColor(theme.rgb_text(self._selected)),
            self,
            tr_text("appearance.custom"),
        )

        if color.isValid():
            self.choose((color.red(), color.green(), color.blue()))

    def _refresh_preview(self):
        self.preview.set_phase(self._phase)

    # ==================================
    # 结果
    # ==================================

    def accept(self):
        theme.set_accent(self._selected)
        theme.set_pattern(self._pattern)
        theme.set_mode(self._mode)
        theme.save_accent(self.user_config, self._selected)
        theme.save_pattern(self.user_config, self._pattern)
        theme.save_mode(self.user_config, self._mode)

        if self.user_config is not None:
            try:
                self.user_config.set(
                    "show_status_popup",
                    bool(self.popup_check.isChecked()),
                )
            except Exception as exc:
                print("Failed to save popup setting:", exc)

            try:
                self.user_config.set(
                    "ui_scale",
                    float(self.scale_combo.currentData() or 1.0),
                )
            except Exception as exc:
                print("Failed to save UI scale:", exc)

        theme.apply(force=True)

        super().accept()

    def reject(self):
        theme.set_accent(self._original)
        theme.set_pattern(self._original_pattern)
        theme.set_mode(self._original_mode)
        theme.apply(force=True)
        super().reject()


def tr_text(key, **kwargs):
    from config.i18n import tr

    return tr(key, **kwargs)


def open_appearance_dialog(pet):
    dialog = AppearanceDialog(
        pet,
        getattr(pet, "user_config", None),
    )
    dialog.exec()
    dialog.deleteLater()
    return dialog
