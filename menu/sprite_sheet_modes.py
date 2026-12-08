"""精灵图导入模式注册表。

新增模式只需要：
1. 继承 SheetMode，实现 create_widget / grid_size / validate / outputs。
2. 把实例加到 MODES。
"""

from dataclasses import dataclass, field

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from config import sprite_sheet, user_assets
from config.i18n import tr


DIRECTIONS = (
    "up",
    "down",
    "left",
    "right",
    "up_left",
    "up_right",
    "down_left",
    "down_right",
)

# 顺时针顺序，作为八方向模式默认的行/列映射。
DEFAULT_DIRECTION_ORDER = (
    "up",
    "up_right",
    "right",
    "down_right",
    "down",
    "down_left",
    "left",
    "up_left",
)


@dataclass
class SheetContext:
    sheet_width: int
    sheet_height: int
    current_animation_id: str
    existing_names: set = field(default_factory=set)


@dataclass
class SheetOutput:
    name: str
    cells: list
    direction: str = None


def _spin(minimum, maximum, value=0):
    widget = QSpinBox()
    widget.setRange(minimum, maximum)
    widget.setValue(value)
    return widget


def _add_frame_fields(form, widget, preview):
    widget.frame_width_spin = _spin(1, 10000, 64)
    widget.frame_height_spin = _spin(1, 10000, 64)
    widget.margin_spin = _spin(0, 500, 0)
    widget.spacing_spin = _spin(0, 500, 0)

    form.addRow(tr("sprite.frame_width"), widget.frame_width_spin)
    form.addRow(tr("sprite.frame_height"), widget.frame_height_spin)
    form.addRow(tr("sprite.margin"), widget.margin_spin)
    form.addRow(tr("sprite.spacing"), widget.spacing_spin)

    for spin in (
        widget.frame_width_spin,
        widget.frame_height_spin,
        widget.margin_spin,
        widget.spacing_spin,
    ):
        spin.valueChanged.connect(preview)

    widget.auto_button = QPushButton(tr("sprite.auto_size"))
    form.addRow("", widget.auto_button)


def _frame_params(widget):
    return {
        "frame_width": widget.frame_width_spin.value(),
        "frame_height": widget.frame_height_spin.value(),
        "margin": widget.margin_spin.value(),
        "spacing": widget.spacing_spin.value(),
    }


def _required_size(columns, rows, frame_width, frame_height, margin, spacing):
    return (
        margin * 2 + columns * frame_width + (columns - 1) * spacing,
        margin * 2 + rows * frame_height + (rows - 1) * spacing,
    )


def _validate_grid(widget, context, columns, rows):
    params = _frame_params(widget)

    required_width, required_height = _required_size(
        columns,
        rows,
        params["frame_width"],
        params["frame_height"],
        params["margin"],
        params["spacing"],
    )

    if required_width > context.sheet_width:
        return tr("sprite.grid_too_wide")
    if required_height > context.sheet_height:
        return tr("sprite.grid_too_tall")

    return None


def _auto_frame_size(widget, context, columns, rows, preview):
    try:
        frame_width, frame_height = sprite_sheet.compute_frame_size(
            context.sheet_width,
            context.sheet_height,
            columns,
            rows,
            widget.margin_spin.value(),
            widget.spacing_spin.value(),
        )
    except ValueError:
        return

    for spin, value in (
        (widget.frame_width_spin, frame_width),
        (widget.frame_height_spin, frame_height),
    ):
        spin.blockSignals(True)
        spin.setValue(value)
        spin.blockSignals(False)

    preview()


class SingleAnimationMode:
    id = "single"
    label_key = "sprite.mode_single_label"
    description_key = "sprite.mode_single_description"

    @property
    def label(self):
        return tr(self.label_key)

    @property
    def description(self):
        return tr(self.description_key)

    def create_widget(self, context, preview):
        widget = QWidget()
        form = QFormLayout(widget)

        widget.columns_spin = _spin(1, 200, 4)
        widget.rows_spin = _spin(1, 200, 1)
        widget.count_spin = _spin(1, 40000, 4)
        widget.order_combo = QComboBox()
        widget.order_combo.addItem(tr("sprite.rows_first"), "row")
        widget.order_combo.addItem(
            tr("sprite.columns_first"),
            "column",
        )

        form.addRow(tr("sprite.columns"), widget.columns_spin)
        form.addRow(tr("sprite.rows"), widget.rows_spin)
        form.addRow(tr("sprite.frame_count"), widget.count_spin)
        form.addRow(tr("sprite.read_order"), widget.order_combo)

        _add_frame_fields(form, widget, preview)
        widget.auto_button.clicked.connect(
            lambda: _auto_frame_size(
                widget,
                context,
                widget.columns_spin.value(),
                widget.rows_spin.value(),
                preview,
            )
        )

        for spin in (
            widget.columns_spin,
            widget.rows_spin,
            widget.count_spin,
        ):
            spin.valueChanged.connect(preview)
        widget.order_combo.currentIndexChanged.connect(preview)

        return widget

    def grid_size(self, widget):
        return widget.columns_spin.value(), widget.rows_spin.value()

    def validate(self, widget, context):
        columns, rows = self.grid_size(widget)
        count = widget.count_spin.value()

        if count > columns * rows:
            return tr("sprite.count_exceeds")

        grid_error = _validate_grid(widget, context, columns, rows)
        if grid_error:
            return grid_error

        name = context.current_animation_id
        if not name:
            return tr("sprite.no_animation_id")

        return None

    def outputs(self, widget, context):
        columns, rows = self.grid_size(widget)
        count = widget.count_spin.value()
        order = widget.order_combo.currentData()

        cells = []

        for index in range(count):
            if order == "column":
                row = index % rows
                column = index // rows
            else:
                row = index // columns
                column = index % columns
            cells.append((row, column))

        return [SheetOutput(context.current_animation_id, cells)]


class EightDirectionsMode:
    id = "eight_directions"
    label_key = "sprite.mode_eight_label"
    description_key = "sprite.mode_eight_description"

    @property
    def label(self):
        return tr(self.label_key)

    @property
    def description(self):
        return tr(self.description_key)

    def create_widget(self, context, preview):
        widget = QWidget()
        form = QFormLayout(widget)

        widget.layout_combo = QComboBox()
        widget.layout_combo.addItem(tr("sprite.rows_are_directions"), "rows")
        widget.layout_combo.addItem(
            tr("sprite.columns_are_directions"),
            "columns",
        )

        widget.frames_spin = _spin(1, 200, 4)

        widget.base_edit = QLineEdit(
            context.current_animation_id or "anim"
        )

        widget.direction_table = QTableWidget(8, 2)
        widget.direction_table.setHorizontalHeaderLabels(
            [tr("sprite.row"), tr("sprite.direction")]
        )
        widget.direction_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents
        )
        widget.direction_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        widget.direction_table.setMinimumHeight(250)
        widget.direction_combos = []

        for index, direction in enumerate(DEFAULT_DIRECTION_ORDER):
            item = QTableWidgetItem(str(index))
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            widget.direction_table.setItem(index, 0, item)

            combo = QComboBox()
            combo.addItems(DIRECTIONS)
            combo.setCurrentText(direction)
            widget.direction_table.setCellWidget(index, 1, combo)
            widget.direction_combos.append(combo)

        widget.name_preview = QLabel("")
        widget.name_preview.setWordWrap(True)

        form.addRow(tr("sprite.layout"), widget.layout_combo)
        form.addRow(
            tr("sprite.frames_per_direction"),
            widget.frames_spin,
        )
        form.addRow(tr("sprite.base_name"), widget.base_edit)
        form.addRow(
            tr("sprite.direction_mapping"),
            widget.direction_table,
        )
        form.addRow(tr("sprite.outputs"), widget.name_preview)

        _add_frame_fields(form, widget, preview)

        widget.auto_button.clicked.connect(
            lambda: _auto_frame_size(
                widget,
                context,
                self.grid_size(widget)[0],
                self.grid_size(widget)[1],
                preview,
            )
        )

        def refresh(*_args):
            self.update_name_preview(widget)
            preview()

        for signal in (
            widget.layout_combo.currentIndexChanged,
            widget.frames_spin.valueChanged,
            widget.base_edit.textChanged,
        ):
            signal.connect(refresh)

        for combo in widget.direction_combos:
            combo.currentIndexChanged.connect(refresh)

        self.update_name_preview(widget)

        return widget

    def update_name_preview(self, widget):
        base = widget.base_edit.text().strip() or "?"
        names = [
            f"{base}_{combo.currentText()}"
            for combo in widget.direction_combos
        ]
        widget.name_preview.setText(
            ", ".join(names[:4])
            + (
                tr("sprite.names_total", count=len(names))
                if len(names) > 4
                else ""
            )
        )

    def grid_size(self, widget):
        frames = widget.frames_spin.value()
        if widget.layout_combo.currentData() == "columns":
            return 8, frames
        return frames, 8

    def output_names(self, widget):
        base = widget.base_edit.text().strip()
        return {
            combo.currentText(): f"{base}_{combo.currentText()}"
            for combo in widget.direction_combos
        }

    def validate(self, widget, context):
        columns, rows = self.grid_size(widget)

        if widget.frames_spin.value() <= 0:
            return tr("sprite.frames_positive")

        base = widget.base_edit.text().strip()
        if not base:
            return tr("sprite.base_required")
        if any(character.isspace() for character in base):
            return tr("sprite.base_whitespace")
        if user_assets.safe_component(base) != base:
            return tr("sprite.base_unsafe")

        directions = [
            combo.currentText()
            for combo in widget.direction_combos
        ]
        if len(set(directions)) != len(directions):
            return tr("sprite.duplicate_direction")

        grid_error = _validate_grid(widget, context, columns, rows)
        if grid_error:
            return grid_error

        for direction, name in self.output_names(widget).items():
            if name in context.existing_names:
                return tr("sprite.output_exists", name=name)

        return None

    def outputs(self, widget, context):
        base = widget.base_edit.text().strip()
        frames = widget.frames_spin.value()
        rows_layout = widget.layout_combo.currentData() == "rows"
        columns, rows = self.grid_size(widget)

        outputs = []

        for index, combo in enumerate(widget.direction_combos):
            direction = combo.currentText()
            name = f"{base}_{direction}"

            cells = []

            for frame_index in range(frames):
                if rows_layout:
                    row = index
                    column = frame_index
                else:
                    row = frame_index
                    column = index
                cells.append((row, column))

            outputs.append(
                SheetOutput(name, cells, direction=direction)
            )

        return outputs

    def first_cell(self, widget, context):
        return (0, 0)


MODES = [
    SingleAnimationMode(),
    EightDirectionsMode(),
]
