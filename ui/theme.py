"""统一主题：颜色 token、QPalette、QSS 与强调色。

界面用 Fusion 风格 + 自定义 QSS，保证 Windows / 其它平台看起来一致。
强调色（accent）由用户设置，存在 user_config 的 theme_accent 里，
形如 [79, 156, 249]。
"""

import os

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QPainter, QPalette, QPen, QPixmap, QPolygonF
from PyQt6.QtWidgets import QApplication

from core.paths import APP_DIR


DEFAULT_ACCENT = (79, 156, 249)
DEFAULT_PATTERN = "stripes"
DEFAULT_MODE = "dark"

DARK_TOKENS = {
    "window": "#14161b",
    "surface": "#1b1f27",
    "surface_alt": "#232835",
    "surface_soft": "#1f2430",
    "border": "#313847",
    "border_strong": "#3d4658",
    "text": "#e7eaf0",
    "muted": "#98a1b2",
    "danger": "#e5646e",
    "success": "#4cc38a",
    "warning": "#e6b450",
    "on_accent": "#14161b",
}

LIGHT_TOKENS = {
    "window": "#f2f5fb",
    "surface": "#ffffff",
    "surface_alt": "#eceff7",
    "surface_soft": "#f7f9fe",
    "border": "#d5dcea",
    "border_strong": "#b9c3d6",
    "text": "#1d2533",
    "muted": "#5b6779",
    "danger": "#c93a46",
    "success": "#188a58",
    "warning": "#9a6a0c",
    "on_accent": "#ffffff",
}

# 兼容旧代码：TOKENS 指向当前模式的颜色。
TOKENS = DARK_TOKENS

_accent = DEFAULT_ACCENT
_pattern = DEFAULT_PATTERN
_mode = DEFAULT_MODE
_applied = False


# ==================================================
# 颜色
# ==================================================

def _clamp(value):
    try:
        value = int(round(float(value)))
    except (TypeError, ValueError):
        value = 0

    return max(0, min(255, value))


def normalize_rgb(rgb):
    if isinstance(rgb, (list, tuple)) and len(rgb) == 3:
        return tuple(_clamp(value) for value in rgb)

    return DEFAULT_ACCENT


def rgb_text(rgb=None, alpha=None):
    red, green, blue = normalize_rgb(rgb or _accent)
    text = f"rgba({red}, {green}, {blue}, {alpha})"
    return text if alpha is not None else f"#{red:02x}{green:02x}{blue:02x}"


def current_accent():
    return _accent


def set_accent(rgb):
    global _accent
    _accent = normalize_rgb(rgb)
    return _accent


def load_accent(user_config):
    """从配置里读强调色；缺省时返回默认值。"""
    if user_config is None:
        return DEFAULT_ACCENT

    try:
        return normalize_rgb(user_config.get("theme_accent", DEFAULT_ACCENT))
    except Exception:
        return DEFAULT_ACCENT


def save_accent(user_config, rgb=None):
    rgb = normalize_rgb(rgb or _accent)

    if user_config is None:
        return rgb

    try:
        user_config.set("theme_accent", list(rgb))
    except Exception as exc:
        print("Failed to save theme accent:", exc)

    return rgb


def current_pattern():
    return _pattern


def set_pattern(pattern_id):
    global _pattern

    _pattern = str(pattern_id or DEFAULT_PATTERN)
    return _pattern


def load_pattern(user_config):
    if user_config is None:
        return DEFAULT_PATTERN

    try:
        value = user_config.get("theme_pattern", DEFAULT_PATTERN)
    except Exception:
        return DEFAULT_PATTERN

    return str(value or DEFAULT_PATTERN)


def save_pattern(user_config, pattern_id=None):
    pattern_id = str(pattern_id or _pattern)

    if user_config is None:
        return pattern_id

    try:
        user_config.set("theme_pattern", pattern_id)
    except Exception as exc:
        print("Failed to save theme pattern:", exc)

    return pattern_id


def colors():
    tokens = dict(
        LIGHT_TOKENS if _mode == "light" else DARK_TOKENS
    )
    tokens["accent"] = rgb_text()
    tokens["accent_soft"] = rgb_text(alpha=0.16)
    tokens["accent_mid"] = rgb_text(alpha=0.35)
    tokens["accent_strong"] = rgb_text(alpha=0.55)
    return tokens


def current_mode():
    return _mode


def set_mode(mode):
    global _mode
    _mode = "light" if str(mode or "").lower() == "light" else "dark"
    return _mode


def load_mode(user_config):
    if user_config is None:
        return DEFAULT_MODE

    try:
        value = user_config.get("theme_mode", DEFAULT_MODE)
    except Exception:
        return DEFAULT_MODE

    return "light" if str(value).lower() == "light" else "dark"


def save_mode(user_config, mode=None):
    mode = set_mode(mode or _mode)

    if user_config is None:
        return mode

    try:
        user_config.set("theme_mode", mode)
    except Exception as exc:
        print("Failed to save theme mode:", exc)

    return mode


def _arrow_asset(direction):
    """QSS 里的小箭头必须是图片，这里生成一次缓存起来。

    按 2x 画（24px）再让 QSS 缩到 10px 显示，界面缩放/高 DPI 下不会糊。
    """
    directory = os.path.join(str(APP_DIR), "cache")
    name = f"spin_{direction}_{_mode}_v2.png"
    path = os.path.join(directory, name)

    try:
        os.makedirs(directory, exist_ok=True)

        if not os.path.isfile(path):
            pixmap = QPixmap(24, 24)
            pixmap.fill(Qt.GlobalColor.transparent)

            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)

            pen = QPen(QColor(colors()["muted"]))
            pen.setWidthF(3.6)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)

            if direction == "up":
                points = [QPointF(5, 15), QPointF(12, 8), QPointF(19, 15)]
            else:
                points = [QPointF(5, 9), QPointF(12, 16), QPointF(19, 9)]

            painter.drawPolyline(QPolygonF(points))
            painter.end()

            pixmap.save(path, "PNG")

    except Exception as exc:
        print("Failed to build spin arrow asset:", exc)
        return ""

    return path.replace("\\", "/")


# ==================================================
# 应用
# ==================================================

def _mix(color_a, color_b, ratio):
    """把 color_a 按 ratio 混进 color_b，返回不透明 QColor。"""
    red = round(color_a.red() * ratio + color_b.red() * (1 - ratio))
    green = round(color_a.green() * ratio + color_b.green() * (1 - ratio))
    blue = round(color_a.blue() * ratio + color_b.blue() * (1 - ratio))
    return QColor(red, green, blue)


def palette():
    tokens = colors()
    pal = QPalette()

    accent = QColor(tokens["accent"])
    window = QColor(tokens["window"])
    text = QColor(tokens["text"])

    pal.setColor(QPalette.ColorRole.Window, window)
    pal.setColor(QPalette.ColorRole.WindowText, text)
    pal.setColor(QPalette.ColorRole.Base, QColor(tokens["surface"]))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(tokens["surface_alt"]))
    pal.setColor(QPalette.ColorRole.Text, text)
    pal.setColor(QPalette.ColorRole.Button, QColor(tokens["surface_alt"]))
    pal.setColor(QPalette.ColorRole.ButtonText, text)
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(tokens["surface_alt"]))
    pal.setColor(QPalette.ColorRole.ToolTipText, text)

    # 选中态用混合色，避免整行亮成强调色。
    pal.setColor(
        QPalette.ColorRole.Highlight,
        _mix(accent, window, 0.24),
    )
    pal.setColor(
        QPalette.ColorRole.HighlightedText,
        text,
    )

    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(tokens["muted"]))
    pal.setColor(
        QPalette.ColorGroup.Disabled,
        QPalette.ColorRole.WindowText,
        QColor(tokens["muted"]),
    )
    pal.setColor(
        QPalette.ColorGroup.Disabled,
        QPalette.ColorRole.Text,
        QColor(tokens["muted"]),
    )
    pal.setColor(
        QPalette.ColorGroup.Disabled,
        QPalette.ColorRole.ButtonText,
        QColor(tokens["muted"]),
    )

    return pal


def stylesheet():
    tokens = colors()
    tokens["arrow_up"] = _arrow_asset("up")
    tokens["arrow_down"] = _arrow_asset("down")

    return """
QWidget {
    color: %(text)s;
}
QLabel {
    background: transparent;
}
QWidget#card, QFrame#card {
    background: %(surface)s;
    border: 1px solid %(border)s;
    border-radius: 12px;
}
QToolTip {
    background: %(surface_alt)s;
    color: %(text)s;
    border: 1px solid %(border_strong)s;
    border-radius: 6px;
    padding: 5px 8px;
}

QPushButton {
    background: %(surface_alt)s;
    color: %(text)s;
    border: 1px solid %(border)s;
    border-radius: 8px;
    padding: 6px 14px;
    min-height: 20px;
}
QPushButton:hover {
    background: %(surface_soft)s;
    border-color: %(border_strong)s;
}
QPushButton:pressed {
    background: %(window)s;
}
QPushButton:disabled {
    color: %(muted)s;
    background: %(surface)s;
    border-color: %(border)s;
}
QPushButton:checked {
    background: %(accent_soft)s;
    border-color: %(accent)s;
}
QPushButton[role="primary"] {
    background: %(accent)s;
    color: %(on_accent)s;
    border: 1px solid %(accent)s;
    font-weight: 600;
}
QPushButton[role="primary"]:hover {
    background: %(accent_mid)s;
    color: %(text)s;
}
QPushButton[role="danger"] {
    background: transparent;
    color: %(danger)s;
    border: 1px solid %(danger)s;
}
QPushButton[role="danger"]:hover {
    background: rgba(229, 100, 110, 0.16);
}

QLineEdit, QComboBox {
    background: %(surface)s;
    color: %(text)s;
    border: 1px solid %(border)s;
    border-radius: 8px;
    padding: 5px 9px;
    min-height: 20px;
}
QLineEdit:focus, QComboBox:focus {
    border-color: %(accent)s;
}
QLineEdit:read-only {
    color: %(muted)s;
    background: %(surface_soft)s;
}
QComboBox::drop-down {
    border: none;
    width: 22px;
}
QComboBox QAbstractItemView {
    background: %(surface)s;
    border: 1px solid %(border_strong)s;
    border-radius: 8px;
    padding: 4px;
    selection-background-color: %(accent_soft)s;
    selection-color: %(text)s;
    outline: none;
}

QSpinBox, QDoubleSpinBox, QTimeEdit {
    background: %(surface)s;
    color: %(text)s;
    border: 1px solid %(border)s;
    border-radius: 8px;
    padding: 4px 20px 4px 8px;
    min-height: 20px;
}
QSpinBox:focus, QDoubleSpinBox:focus, QTimeEdit:focus {
    border-color: %(accent)s;
}
QSpinBox::up-button, QDoubleSpinBox::up-button, QTimeEdit::up-button {
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 20px;
    margin: 3px 3px 0px 0px;
    border: none;
    background: transparent;
}
QSpinBox::down-button, QDoubleSpinBox::down-button,
QTimeEdit::down-button {
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 20px;
    margin: 0px 3px 3px 0px;
    border: none;
    background: transparent;
}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow, QTimeEdit::up-arrow {
    image: url(%(arrow_up)s);
    width: 10px;
    height: 10px;
}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow,
QTimeEdit::down-arrow {
    image: url(%(arrow_down)s);
    width: 10px;
    height: 10px;
}

QMenu {
    background: %(surface)s;
    border: 1px solid %(border_strong)s;
    border-radius: 10px;
    padding: 6px;
}
QMenu::item {
    padding: 7px 26px 7px 12px;
    border-radius: 7px;
    background: transparent;
}
QMenu::item:selected {
    background: %(accent_soft)s;
}
QMenu::item:disabled {
    color: %(muted)s;
}
QMenu::separator {
    height: 1px;
    background: %(border)s;
    margin: 5px 10px;
}
QMenu::icon {
    margin-left: 8px;
}
QMenu::indicator {
    width: 16px;
    height: 16px;
    margin-left: 8px;
}

QTableWidget, QTableView {
    background: %(surface)s;
    alternate-background-color: %(surface_soft)s;
    border: 1px solid %(border)s;
    border-radius: 10px;
    gridline-color: %(border)s;
}
QTableWidget::item, QTableView::item {
    padding: 6px 8px;
}
QTableWidget::item:selected, QTableView::item:selected {
    background: %(accent_soft)s;
    color: %(text)s;
}
QHeaderView::section {
    background: %(surface_alt)s;
    color: %(muted)s;
    border: none;
    border-bottom: 1px solid %(border)s;
    padding: 7px 8px;
}
QTableCornerButton::section {
    background: %(surface_alt)s;
    border: none;
}

QListWidget, QListView {
    background: %(surface)s;
    border: 1px solid %(border)s;
    border-radius: 10px;
    padding: 4px;
    outline: none;
}
QListWidget::item, QListView::item {
    padding: 6px 8px;
    border-radius: 7px;
}
QListWidget::item:selected, QListView::item:selected {
    background: %(accent_soft)s;
    color: %(text)s;
}

QGroupBox {
    background: %(surface)s;
    border: 1px solid %(border)s;
    border-radius: 12px;
    margin-top: 14px;
    padding: 16px 12px 12px 12px;
    font-weight: 600;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 6px;
    color: %(muted)s;
}

QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 4px 2px 4px 2px;
}
QScrollBar::handle:vertical {
    background: %(border_strong)s;
    border-radius: 5px;
    min-height: 30px;
}
QScrollBar::handle:vertical:hover {
    background: %(accent)s;
}
QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 2px 4px 2px 4px;
}
QScrollBar::handle:horizontal {
    background: %(border_strong)s;
    border-radius: 5px;
    min-width: 30px;
}
QScrollBar::handle:horizontal:hover {
    background: %(accent)s;
}
QScrollBar::add-line, QScrollBar::sub-line {
    width: 0px;
    height: 0px;
}
QScrollBar::add-page, QScrollBar::sub-page {
    background: transparent;
}

QTextBrowser, QTextEdit, QPlainTextEdit {
    background: %(surface)s;
    border: 1px solid %(border)s;
    border-radius: 10px;
    padding: 6px;
}
QCheckBox {
    spacing: 8px;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 5px;
    border: 1px solid %(border_strong)s;
    background: %(surface)s;
}
QCheckBox::indicator:checked {
    background: %(accent)s;
    border-color: %(accent)s;
}
QSlider::groove:horizontal {
    height: 4px;
    background: %(surface_alt)s;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: %(accent)s;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    width: 14px;
    margin: -6px 0px;
    border-radius: 7px;
    background: %(accent)s;
}
QSlider::handle:horizontal:hover {
    background: %(accent_mid)s;
}
QDockWidget, QTabWidget::pane {
    border: 1px solid %(border)s;
}
""" % tokens


def apply(app=None, force=False):
    """给 QApplication 套上主题；重复调用只生效一次（除非 force）。"""
    global _applied

    app = app or QApplication.instance()

    if app is None:
        return False

    if _applied and not force:
        return False

    try:
        app.setStyle("Fusion")
    except Exception:
        pass

    app.setPalette(palette())
    app.setStyleSheet(stylesheet())

    _applied = True
    return True


def ensure_applied(app=None, user_config=None):
    """启动时调用一次：读强调色/背景图案/明暗模式并应用主题。"""
    if user_config is not None:
        set_accent(load_accent(user_config))
        set_pattern(load_pattern(user_config))
        set_mode(load_mode(user_config))

    return apply(app)
