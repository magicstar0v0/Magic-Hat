"""条件编辑器：编辑 proactive 动作的 conditions 列表。"""

from PyQt6.QtCore import QTime, Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from config import conditions as condition_rules
from config.i18n import tr
from ui import theme
from ui.stripes import StripeDialog


class ConditionDialog(StripeDialog):
    """列表 + 参数面板；每个条件类型在注册表里有一套默认值和校验。"""

    def __init__(self, parent, conditions, options=None):
        super().__init__(parent)

        options = options if isinstance(options, dict) else {}

        self.actions = [
            str(item)
            for item in options.get("actions", [])
            if isinstance(item, str) and item
        ]
        self.behaviors = [
            str(item)
            for item in options.get("behaviors", [])
            if isinstance(item, str) and item
        ]
        self.statuses = [
            str(item)
            for item in options.get("statuses", [])
            if isinstance(item, str) and item
        ]

        self.conditions = []
        for condition in conditions or []:
            if isinstance(condition, dict):
                self.conditions.append(dict(condition))

        self.current_index = -1
        self._param_getter = None
        self._loading = False

        self.setWindowTitle(tr("conditions.title"))
        self.resize(760, 480)

        outer = QVBoxLayout(self)

        hint = QLabel(tr("conditions.hint"))
        hint.setWordWrap(True)
        outer.addWidget(hint)

        body = QHBoxLayout()

        list_box = QVBoxLayout()
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self._on_row_changed)
        list_box.addWidget(self.list, 1)

        list_buttons = QHBoxLayout()
        self.add_type_combo = QComboBox()
        for condition_type in condition_rules.CONDITION_TYPES:
            self.add_type_combo.addItem(
                condition_type.label,
                condition_type.id,
            )

        self.add_button = QPushButton(tr("conditions.add"))
        self.add_button.clicked.connect(self.add_condition)
        self.remove_button = QPushButton(tr("conditions.remove"))
        self.remove_button.clicked.connect(self.remove_condition)

        list_buttons.addWidget(self.add_type_combo, 1)
        list_buttons.addWidget(self.add_button)
        list_buttons.addWidget(self.remove_button)

        list_box.addLayout(list_buttons)
        body.addLayout(list_box, 1)

        editor_box = QVBoxLayout()

        self.type_label = QLabel(tr("conditions.no_selection"))
        self.type_label.setStyleSheet("font-weight: 600;")
        editor_box.addWidget(self.type_label)

        self.description_label = QLabel("")
        self.description_label.setWordWrap(True)
        self.description_label.setStyleSheet(
            f"color: {theme.colors()['muted']};"
        )
        editor_box.addWidget(self.description_label)

        self.params_area = QWidget()
        self.params_layout = QFormLayout(self.params_area)
        editor_box.addWidget(self.params_area)

        self.summary_label = QLabel("")
        self.summary_label.setWordWrap(True)
        editor_box.addWidget(self.summary_label)

        editor_box.addStretch(1)

        body.addLayout(editor_box, 2)

        outer.addLayout(body, 1)

        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet(
            f"color: {theme.colors()['danger']};"
        )
        outer.addWidget(self.error_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)

        self._refresh_list()

        if self.conditions:
            self.list.setCurrentRow(0)

    # ==================================================
    # 列表
    # ==================================================

    def _refresh_list(self):
        self._loading = True
        self.list.clear()

        for condition in self.conditions:
            item = QListWidgetItem(
                condition_rules.describe_condition(condition)
            )
            self.list.addItem(item)

        self._loading = False

    def _on_row_changed(self, row):
        if self._loading:
            return

        self._store_current()
        self.current_index = row
        self._load_condition(row)

    def _store_current(self):
        if self.current_index < 0:
            return

        if self.current_index >= len(self.conditions):
            return

        params = self._read_params()

        if params is None:
            return

        condition = self.conditions[self.current_index]
        previous_type = condition.get("type")

        merged = {"type": previous_type}
        merged.update(params)
        self.conditions[self.current_index] = merged

        item = self.list.item(self.current_index)

        if item is not None:
            item.setText(condition_rules.describe_condition(merged))

    def _load_condition(self, row):
        self._clear_params()

        if row < 0 or row >= len(self.conditions):
            self.current_index = -1
            self.type_label.setText(tr("conditions.no_selection"))
            self.description_label.setText("")
            self.summary_label.setText("")
            return

        condition = self.conditions[row]
        type_id = condition.get("type")
        condition_type = condition_rules.get_type(type_id)

        if condition_type is None:
            self.type_label.setText(
                tr("conditions.unknown_type", type=type_id)
            )
            return

        self.type_label.setText(condition_type.label)
        self.description_label.setText(condition_type.description)

        self.summary_label.setText(
            tr(
                "conditions.summary",
                text=condition_rules.describe_condition(condition),
            )
        )

        self._param_getter = self._build_params(
            type_id,
            condition,
        )

    def _clear_params(self):
        self._param_getter = None

        while self.params_layout.rowCount():
            self.params_layout.removeRow(0)

    # ==================================================
    # 参数控件
    # ==================================================

    def _time_edit(self, text):
        parsed = QTime.fromString(str(text or ""), "HH:mm")

        if not parsed.isValid():
            parsed = QTime(0, 0)

        widget = QTimeEdit(parsed)
        widget.setDisplayFormat("HH:mm")
        return widget

    def _spin(self, minimum, maximum, value):
        widget = QSpinBox()
        widget.setRange(minimum, maximum)

        try:
            widget.setValue(int(value))
        except (TypeError, ValueError):
            pass

        return widget

    def _combo(self, items, current):
        widget = QComboBox()

        for item in items:
            widget.addItem(str(item), str(item))

        index = widget.findData(current)
        if index < 0 and current:
            widget.addItem(str(current), str(current))
            index = widget.count() - 1

        if index >= 0:
            widget.setCurrentIndex(index)

        return widget

    def _status_combo(self, current):
        statuses = list(self.statuses)

        if current and current not in statuses:
            statuses.append(current)

        if not statuses:
            statuses = ["favor"]

        return self._combo(statuses, current)

    def _build_params(self, type_id, condition):
        if type_id == "time_window":
            start = self._time_edit(condition.get("start", "22:00"))
            end = self._time_edit(condition.get("end", "01:00"))
            self.params_layout.addRow(tr("conditions.from"), start)
            self.params_layout.addRow(tr("conditions.to"), end)

            return lambda: {
                "start": start.time().toString("HH:mm"),
                "end": end.time().toString("HH:mm"),
            }

        if type_id in (
            "since_interaction",
            "user_idle",
            "after_resume",
        ):
            minutes = self._spin(
                0,
                1440,
                condition.get("minutes", 30),
            )
            self.params_layout.addRow(tr("conditions.minutes"), minutes)
            return lambda: {"minutes": minutes.value()}

        if type_id in ("max_per_hour", "max_per_day"):
            count = self._spin(
                1,
                100,
                condition.get("count", 2),
            )
            self.params_layout.addRow(tr("conditions.max_times"), count)
            return lambda: {"count": count.value()}

        if type_id == "once_per_day":
            self.params_layout.addRow(
                QLabel(tr("conditions.once_per_day_note"))
            )
            return lambda: {}

        if type_id == "not_within":
            action = self._combo(
                self.actions,
                condition.get("action", ""),
            )
            minutes = self._spin(
                0,
                1440,
                condition.get("minutes", 30),
            )
            self.params_layout.addRow(
                tr("conditions.after_action"),
                action,
            )
            self.params_layout.addRow(tr("conditions.minutes"), minutes)

            return lambda: {
                "action": action.currentData() or "",
                "minutes": minutes.value(),
            }

        if type_id == "click_streak":
            count = self._spin(
                1,
                50,
                condition.get("count", 5),
            )
            within = self._spin(
                1,
                60,
                condition.get("within", 3),
            )
            self.params_layout.addRow(tr("conditions.clicks"), count)
            self.params_layout.addRow(tr("conditions.within"), within)

            return lambda: {
                "count": count.value(),
                "within": within.value(),
            }

        if type_id == "status_trend":
            status = self._status_combo(
                condition.get("status", "favor")
            )
            direction = QComboBox()
            direction.addItem(tr("conditions.falling"), "down")
            direction.addItem(tr("conditions.rising"), "up")
            index = direction.findData(
                condition.get("direction", "down")
            )
            direction.setCurrentIndex(max(0, index))

            window = self._spin(
                1,
                720,
                condition.get("window_minutes", 30),
            )
            delta = self._spin(
                0,
                1000,
                condition.get("delta", 10),
            )

            self.params_layout.addRow(
                tr("conditions.status"),
                status,
            )
            self.params_layout.addRow(
                tr("conditions.direction"),
                direction,
            )
            self.params_layout.addRow(
                tr("conditions.window"),
                window,
            )
            self.params_layout.addRow(
                tr("conditions.change_by"),
                delta,
            )

            return lambda: {
                "status": status.currentData() or "favor",
                "direction": direction.currentData() or "down",
                "window_minutes": window.value(),
                "delta": delta.value(),
            }

        if type_id == "behavior_is":
            behavior = self._combo(
                self.behaviors or ["idle"],
                condition.get("name", "idle"),
            )
            exclude = QCheckBox(tr("conditions.exclude"))
            exclude.setChecked(bool(condition.get("exclude", False)))

            self.params_layout.addRow(
                tr("conditions.behavior"),
                behavior,
            )
            self.params_layout.addRow("", exclude)

            return lambda: {
                "name": behavior.currentData() or "idle",
                "exclude": exclude.isChecked(),
            }

        if type_id == "status_range":
            status = self._status_combo(
                condition.get("status", "favor")
            )
            minimum = QLineEdit()
            maximum = QLineEdit()
            minimum.setPlaceholderText("any")
            maximum.setPlaceholderText("any")

            if condition.get("min") is not None:
                minimum.setText(str(condition.get("min")))

            if condition.get("max") is not None:
                maximum.setText(str(condition.get("max")))

            self.params_layout.addRow(tr("conditions.status"), status)
            self.params_layout.addRow(tr("conditions.min"), minimum)
            self.params_layout.addRow(tr("conditions.max"), maximum)

            def read_status_range():
                params = {"status": status.currentData() or "favor"}

                for name, edit in (("min", minimum), ("max", maximum)):
                    text = edit.text().strip()
                    if not text:
                        continue
                    try:
                        params[name] = float(text)
                    except ValueError:
                        raise ValueError(
                            f"status_range.{name} must be a number."
                        )

                return params

            return read_status_range

        if type_id == "foreground_app":
            names = QLineEdit()
            names.setText(
                ", ".join(
                    str(item)
                    for item in condition.get("any_of", [])
                )
            )
            names.setPlaceholderText("chrome, code, explorer")

            self.params_layout.addRow(
                tr("conditions.app_names"),
                names,
            )

            def read_apps():
                tokens = [
                    token.strip()
                    for token in names.text().split(",")
                    if token.strip()
                ]
                return {"any_of": tokens}

            return read_apps

        if type_id == "fullscreen":
            active = QCheckBox(tr("conditions.fullscreen_active"))
            active.setChecked(bool(condition.get("active", True)))
            self.params_layout.addRow("", active)
            return lambda: {"active": active.isChecked()}

        if type_id == "battery":
            percent = self._spin(
                0,
                100,
                condition.get("max_percent", 20),
            )
            on_battery = QCheckBox(tr("conditions.on_battery"))
            on_battery.setChecked(
                bool(condition.get("on_battery", True))
            )

            self.params_layout.addRow(
                tr("conditions.at_or_below"),
                percent,
            )
            self.params_layout.addRow("", on_battery)

            return lambda: {
                "max_percent": percent.value(),
                "on_battery": on_battery.isChecked(),
            }

        self.params_layout.addRow(
            QLabel(tr("conditions.no_params"))
        )
        return lambda: {}

    def _read_params(self):
        if self._param_getter is None:
            return None

        try:
            params = self._param_getter()
        except ValueError as exc:
            self.error_label.setText(str(exc))
            return None

        return params if isinstance(params, dict) else None

    # ==================================================
    # 增删
    # ==================================================

    def add_condition(self):
        self._store_current()

        type_id = self.add_type_combo.currentData()
        condition_type = condition_rules.get_type(type_id)

        if condition_type is None:
            return

        condition = condition_type.new()
        error = condition_rules.validate_condition(condition)

        if error:
            self.error_label.setText(error)
            return

        self.error_label.setText("")
        self.conditions.append(condition)
        self._refresh_list()
        self.list.setCurrentRow(len(self.conditions) - 1)

    def remove_condition(self):
        row = self.list.currentRow()

        if row < 0 or row >= len(self.conditions):
            return

        self.current_index = -1
        self.conditions.pop(row)
        self._refresh_list()

        if self.conditions:
            self.list.setCurrentRow(min(row, len(self.conditions) - 1))
        else:
            self._load_condition(-1)

    # ==================================================
    # 结果
    # ==================================================

    def collected_conditions(self):
        self._store_current()

        result = []

        for condition in self.conditions:
            cleaned = {
                key: value
                for key, value in condition.items()
                if value is not None
            }
            result.append(cleaned)

        return result

    def accept(self):
        self._store_current()

        errors = condition_rules.validate_conditions(
            self.collected_conditions()
        )

        if errors:
            self.error_label.setText("\n".join(errors))
            return

        self.error_label.setText("")
        super().accept()
