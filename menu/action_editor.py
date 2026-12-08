import copy
import math

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from animation.animation_resource import AnimationResource
from config import conditions as condition_rules
from config.i18n import tr
from core.direction import Direction
from menu.action_export import export_user_actions_to_model
from menu.condition_editor import ConditionDialog
from menu.help_tip import attach_help, hide_help
from ui import theme
from ui.stripes import StripeDialog


class ActionEditorDialog(StripeDialog):
    """可视化的用户层动作编辑器。

    - 模型动作 / click 只读，可以复制成自定义动作。
    - 新建动作写入用户 overlay，不直接修改 model.json。
    - 只使用模型已有的动画（第一版）。
    """

    SOURCE_FIXED = "fixed"
    SOURCE_MODEL = "model"
    SOURCE_USER = "user"

    def __init__(self, pet, action_config):
        super().__init__(pet)

        self.pet = pet
        self.action_config = action_config

        self.model = getattr(pet, "model", None)
        self.model_info = getattr(pet, "model_info", None)
        self.status = getattr(pet, "status", None)

        if self.model is None or self.model_info is None:
            raise ValueError("当前没有可编辑的模型。")

        self.model_id = self.model_info.id

        model_actions = self.model.get_model_actions()
        saved_actions = action_config.get_user_actions(self.model_id)
        self.animations = action_config.get_user_animations(
            self.model_id
        )

        # 过滤掉与模型动作冲突或不合法的历史数据。
        self.actions = {}
        for action_id, action in saved_actions.items():
            if action_id == "click" or action_id in model_actions:
                continue
            if not isinstance(action, dict):
                continue
            self.actions[action_id] = self.normalize_action(action_id, action)

        self.new_ids = set()
        self.current_source = None
        self.current_action_id = None
        self._loading = False
        self._preview_frames = []
        self._preview_index = 0
        self._preview_playing = False
        self.conditions = []

        self.exported = False
        self.saved = False

        self.default_status = self.model.data.get("default_status", {})
        if not isinstance(self.default_status, dict):
            self.default_status = {}
        self.status_keys = [
            key for key in self.default_status if key != "level"
        ]

        self.setWindowTitle("Action Editor")
        self.resize(1020, 760)

        screen = pet.screen()
        if screen is not None:
            geometry = screen.availableGeometry()
            self.move(
                geometry.center().x() - self.width() // 2,
                geometry.center().y() - self.height() // 2,
            )

        self._build_ui()
        self._refresh_list(select_id="click", select_source=self.SOURCE_FIXED)

    # ==================================================
    # 基础数据
    # ==================================================

    @staticmethod
    def normalize_action(action_id, action):
        label = action.get("label")
        animation = action.get("animation")
        effects = action.get("status_effects")
        kind = action.get("kind", "click")
        trigger = action.get("trigger")

        if kind not in ("click", "proactive"):
            kind = "click"

        return {
            "label": (
                label.strip()
                if isinstance(label, str) and label.strip()
                else None
            ),
            "animation": (
                animation.strip()
                if isinstance(animation, str) and animation.strip()
                else None
            ),
            "status_effects": (
                dict(effects) if isinstance(effects, dict) else {}
            ),
            "kind": kind,
            "trigger": (
                dict(trigger) if isinstance(trigger, dict) else {}
            ),
        }

    def unique_id(self, base):
        base = str(base or "custom").strip() or "custom"
        candidate = base
        index = 2

        model_actions = self.model.get_model_actions()

        while (
            candidate == "click"
            or candidate in model_actions
            or candidate in self.actions
        ):
            candidate = f"{base}_{index}"
            index += 1

        return candidate

    # ==================================================
    # UI
    # ==================================================

    def _build_ui(self):
        outer = QVBoxLayout(self)

        top = QHBoxLayout()

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(tr("editor.search"))
        self.search_edit.textChanged.connect(self._apply_filter)

        self.new_button = QPushButton(tr("editor.new"))
        self.new_button.clicked.connect(self.new_action)

        self.duplicate_button = QPushButton(tr("editor.duplicate"))
        self.duplicate_button.clicked.connect(self.duplicate_action)

        self.delete_button = QPushButton(tr("editor.delete"))
        self.delete_button.clicked.connect(self.delete_action)

        top.addWidget(self.search_edit, 1)
        top.addWidget(self.new_button)
        top.addWidget(self.duplicate_button)
        top.addWidget(self.delete_button)

        outer.addLayout(top)

        body = QHBoxLayout()

        # ---------- 左：动作列表 ----------

        self.action_list = QListWidget()
        self.action_list.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.action_list.currentItemChanged.connect(
            self._on_selection_changed
        )
        body.addWidget(self.action_list, 1)

        # ---------- 中：表单 ----------

        form_box = QVBoxLayout()

        self.hint_label = QLabel(tr("editor.hint"))
        self.hint_label.setWordWrap(True)
        form_box.addWidget(self.hint_label)

        form = QFormLayout()

        self.id_edit = QLineEdit()
        self.id_edit.setPlaceholderText("action_id")
        form.addRow(tr("editor.id"), self.id_edit)

        self.label_edit = QLineEdit()
        self.label_edit.setPlaceholderText("Display name")
        form.addRow(tr("editor.label"), self.label_edit)

        self.kind_combo = QComboBox()
        self.kind_combo.addItem(tr("editor.kind_click"), "click")
        self.kind_combo.addItem(tr("editor.kind_proactive"), "proactive")
        self.kind_combo.currentIndexChanged.connect(
            self._update_kind_ui
        )
        form.addRow(tr("editor.kind"), self.kind_combo)

        self.animation_combo = QComboBox()
        self._build_animation_combo()
        self.animation_combo.currentIndexChanged.connect(
            self._on_animation_changed
        )
        form.addRow(tr("editor.animation"), self.animation_combo)

        self.animations_button = QPushButton(
            tr("editor.manage_animations")
        )
        self.animations_button.clicked.connect(
            self.open_animation_manager
        )
        form.addRow("", self.animations_button)

        form_box.addLayout(form)

        effects_label = QLabel(tr("editor.status_effects"))
        form_box.addWidget(effects_label)

        self.effects_table = QTableWidget(0, 2)
        self.effects_table.setHorizontalHeaderLabels(
            [tr("editor.status"), tr("editor.amount")]
        )
        self.effects_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        self.effects_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.ResizeToContents
        )
        self.effects_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.effects_table.setMinimumHeight(90)
        self.effects_table.setAlternatingRowColors(True)
        self.effects_table.setShowGrid(False)
        self.effects_table.verticalHeader().setVisible(False)
        self.effects_table.verticalHeader().setDefaultSectionSize(32)
        form_box.addWidget(self.effects_table)

        effect_buttons = QHBoxLayout()

        self.add_effect_button = QPushButton(tr("editor.add_effect"))
        self.add_effect_button.clicked.connect(
            lambda: self.add_effect_row()
        )
        self.remove_effect_button = QPushButton(
            tr("editor.remove_effect")
        )
        self.remove_effect_button.clicked.connect(self.remove_effect_row)

        effect_buttons.addWidget(self.add_effect_button)
        effect_buttons.addWidget(self.remove_effect_button)
        effect_buttons.addStretch(1)

        form_box.addLayout(effect_buttons)

        # ---------- 主动触发条件 ----------

        self.trigger_group = QGroupBox(tr("editor.trigger_group"))
        trigger_form = QFormLayout()

        self.trigger_enabled = QCheckBox(tr("editor.enabled"))
        trigger_form.addRow(self.trigger_enabled)

        self.chance_spin = QDoubleSpinBox()
        self.chance_spin.setRange(0.0, 1.0)
        self.chance_spin.setDecimals(2)
        self.chance_spin.setSingleStep(0.05)
        self.chance_spin.setValue(0.1)
        trigger_form.addRow(tr("editor.chance"), self.chance_spin)

        self.cooldown_spin = QDoubleSpinBox()
        self.cooldown_spin.setRange(0, 86400)
        self.cooldown_spin.setDecimals(0)
        self.cooldown_spin.setSingleStep(10)
        self.cooldown_spin.setValue(60)
        trigger_form.addRow(tr("editor.cooldown"), self.cooldown_spin)

        time_row = QHBoxLayout()
        self.day_only_check = QCheckBox(tr("editor.day_only"))
        self.night_only_check = QCheckBox(tr("editor.night_only"))
        time_row.addWidget(self.day_only_check)
        time_row.addWidget(self.night_only_check)
        time_row.addStretch(1)
        trigger_form.addRow(tr("editor.time"), time_row)

        self.trigger_table = QTableWidget(0, 3)
        self.trigger_table.setHorizontalHeaderLabels(
            [
                tr("editor.status"),
                tr("conditions.min"),
                tr("conditions.max"),
            ]
        )
        self.trigger_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        self.trigger_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.ResizeToContents
        )
        self.trigger_table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.ResizeToContents
        )
        self.trigger_table.setMinimumHeight(70)
        self.trigger_table.setAlternatingRowColors(True)
        self.trigger_table.setShowGrid(False)
        self.trigger_table.verticalHeader().setVisible(False)
        self.trigger_table.verticalHeader().setDefaultSectionSize(32)
        trigger_form.addRow(tr("editor.requirements"), self.trigger_table)

        conditions_row = QHBoxLayout()

        self.conditions_label = QLabel(tr("editor.no_conditions"))
        self.conditions_label.setWordWrap(True)

        self.conditions_button = QPushButton(
            tr("editor.edit_conditions")
        )
        self.conditions_button.clicked.connect(self.open_conditions)

        conditions_row.addWidget(self.conditions_label, 1)
        trigger_form.addRow(tr("editor.conditions"), conditions_row)
        trigger_form.addRow("", self.conditions_button)

        trigger_buttons = QHBoxLayout()
        self.add_requirement_button = QPushButton(
            tr("editor.add_requirement")
        )
        self.add_requirement_button.clicked.connect(
            lambda: self.add_requirement_row()
        )
        self.remove_requirement_button = QPushButton(
            tr("editor.remove_requirement")
        )
        self.remove_requirement_button.clicked.connect(
            self.remove_requirement_row
        )
        self.reset_cooldown_button = QPushButton(
            tr("editor.reset_cooldown")
        )
        self.reset_cooldown_button.clicked.connect(
            self.reset_cooldown
        )
        trigger_buttons.addWidget(self.add_requirement_button)
        trigger_buttons.addWidget(self.remove_requirement_button)
        trigger_buttons.addWidget(self.reset_cooldown_button)
        trigger_buttons.addStretch(1)
        trigger_form.addRow("", trigger_buttons)

        self.trigger_group.setLayout(trigger_form)
        form_box.addWidget(self.trigger_group)

        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet(
            f"color: {theme.colors()['danger']};"
        )
        form_box.addWidget(self.error_label)

        self.menu_hint = QLabel("")
        self.menu_hint.setWordWrap(True)
        self.menu_hint.setStyleSheet(
            f"color: {theme.colors()['muted']};"
        )
        form_box.addWidget(self.menu_hint)

        form_box.addStretch(1)

        # 中间表单放进一张卡片，避免条纹背景直接透到输入框之间。
        form_card = QWidget()
        form_card.setObjectName("card")
        form_box.setContentsMargins(16, 16, 16, 16)
        form_card.setLayout(form_box)
        body.addWidget(form_card, 2)

        # ---------- 右：预览 ----------

        preview_box = QVBoxLayout()

        preview_title = QLabel(tr("editor.preview"))
        preview_box.addWidget(preview_title)

        self.preview_label = QLabel()
        self.preview_label.setFixedSize(240, 240)
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setStyleSheet(
            "border: 1px solid "
            f"{theme.colors()['border']};"
            " border-radius: 12px;"
            f" background: {theme.colors()['surface_alt']};"
        )
        preview_box.addWidget(self.preview_label)

        self.preview_button = QPushButton(tr("editor.stop_preview"))
        self.preview_button.clicked.connect(self.toggle_preview)
        preview_box.addWidget(self.preview_button)

        self.effect_preview = QLabel("No effects")
        self.effect_preview.setWordWrap(True)
        preview_box.addWidget(self.effect_preview)

        preview_box.addStretch(1)

        body.addLayout(preview_box, 1)

        outer.addLayout(body, 1)

        # ---------- 底部按钮 ----------

        bottom = QHBoxLayout()

        self.export_button = QPushButton(tr("editor.export"))
        self.export_button.clicked.connect(self.export_actions)
        bottom.addWidget(self.export_button)

        bottom.addStretch(1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.save_actions)
        buttons.rejected.connect(self.reject)

        save_button = buttons.button(
            QDialogButtonBox.StandardButton.Save
        )
        if save_button is not None:
            save_button.setText(tr("common.save"))
            save_button.setProperty("role", "primary")

        cancel_button = buttons.button(
            QDialogButtonBox.StandardButton.Cancel
        )
        if cancel_button is not None:
            cancel_button.setText(tr("common.cancel"))

        bottom.addWidget(buttons)

        outer.addLayout(bottom)

        # ---------- 预览定时器 ----------

        self.preview_timer = QTimer(self)
        self.preview_timer.timeout.connect(self._show_preview_frame)

        self._attach_help_tips()

    # ==================================================
    # 悬停说明（只在动作编辑器内部）
    # ==================================================

    def _attach_help_tips(self):
        self._helps = []

        helps = (
            (self.search_edit, "search"),
            (self.id_edit, "id"),
            (self.label_edit, "label"),
            (self.kind_combo, "kind"),
            (self.animation_combo, "animation"),
            (self.animations_button, "animations"),
            (self.effects_table, "effects"),
            (self.add_effect_button, "add_effect"),
            (self.remove_effect_button, "remove_effect"),
            (self.trigger_enabled, "enabled"),
            (self.chance_spin, "chance"),
            (self.cooldown_spin, "cooldown"),
            (self.day_only_check, "day_only"),
            (self.night_only_check, "night_only"),
            (self.trigger_table, "requirements"),
            (self.add_requirement_button, "add_requirement"),
            (self.remove_requirement_button, "remove_requirement"),
            (self.conditions_button, "conditions"),
            (self.conditions_label, "conditions_label"),
            (self.reset_cooldown_button, "reset_cooldown"),
            (self.preview_label, "preview"),
            (self.preview_button, "preview_button"),
            (self.export_button, "export"),
        )

        for widget, key in helps:
            helper = attach_help(
                widget,
                tr(f"help.{key}.title"),
                tr(f"help.{key}.text"),
            )

            if helper is not None:
                self._helps.append(helper)

    def hideEvent(self, event):
        hide_help()
        super().hideEvent(event)

    def _build_animation_combo(self):
        self.animation_combo.blockSignals(True)
        self.animation_combo.clear()
        self.animation_combo.addItem(tr("editor.animation_none"), None)

        names = []

        getter = getattr(self.model, "get_animation_names", None)
        if callable(getter):
            try:
                names = list(getter())
            except Exception:
                names = []
        else:
            animations = self.model.data.get("animations", {})
            if isinstance(animations, dict):
                names = list(animations)

        for name in names:
            if self.model.get_animation(name) is not None:
                self.animation_combo.addItem(str(name), str(name))

        self.animation_combo.blockSignals(False)

    def _refresh_animations(self):
        current = self.animation_combo.currentData()

        self._build_animation_combo()

        if current:
            index = self.animation_combo.findData(current)
            if index < 0:
                self.animation_combo.addItem(
                    f"{current} (missing)",
                    current,
                )
                index = self.animation_combo.count() - 1
            self.animation_combo.setCurrentIndex(index)

    def open_animation_manager(self):
        try:
            from menu.animation_editor import AnimationEditorDialog

            dialog = AnimationEditorDialog(
                self.pet,
                self.action_config,
            )
            dialog.exec()
            dialog.deleteLater()
        except Exception as exc:
            QMessageBox.warning(
                self,
                "Animation editor",
                f"Failed to open animation editor:\n{exc}",
            )
            return

        self.animations = self.action_config.get_user_animations(
            self.model_id
        )
        self._refresh_animations()
        self._update_effect_preview()
        self._start_preview()

    # ==================================================
    # 列表
    # ==================================================

    def _add_list_item(self, source, action_id, text):
        item = QListWidgetItem(text)
        item.setData(Qt.ItemDataRole.UserRole, (source, action_id))
        self.action_list.addItem(item)
        return item

    def _refresh_list(self, select_id=None, select_source=None):
        self._loading = True
        self.current_source = None
        self.current_action_id = None

        self.action_list.clear()

        self._add_list_item(
            self.SOURCE_FIXED,
            "click",
            f"{self.model.get_action_label('click')}  "
            f"[{tr('editor.source_fixed')}]",
        )

        for action_id in self.model.get_model_actions():
            if action_id == "click":
                continue
            kind = self.model.get_action_kind(action_id)
            suffix = (
                tr("editor.source_model_proactive")
                if kind == "proactive"
                else tr("editor.source_model")
            )
            self._add_list_item(
                self.SOURCE_MODEL,
                action_id,
                f"{self.model.get_action_label(action_id)}  [{suffix}]",
            )

        for action_id in sorted(self.actions):
            action = self.actions[action_id]
            label = action.get("label") or action_id
            suffix = (
                tr("editor.source_custom_proactive")
                if action.get("kind") == "proactive"
                else tr("editor.source_custom")
            )
            self._add_list_item(
                self.SOURCE_USER,
                action_id,
                f"{label}  [{suffix}]",
            )

        self._apply_filter()

        target = None
        for index in range(self.action_list.count()):
            item = self.action_list.item(index)
            source, action_id = item.data(Qt.ItemDataRole.UserRole)

            if (
                (select_id is None or action_id == select_id)
                and (select_source is None or source == select_source)
            ):
                target = item
                break

        if target is None and self.action_list.count():
            target = self.action_list.item(0)

        self._loading = False

        self.action_list.blockSignals(True)
        self.action_list.setCurrentItem(target)
        self.action_list.blockSignals(False)

        self._load_item(target)

    def _apply_filter(self):
        query = self.search_edit.text().strip().casefold()

        for index in range(self.action_list.count()):
            item = self.action_list.item(index)
            item.setHidden(
                bool(query) and query not in item.text().casefold()
            )

    def _on_selection_changed(self, current, previous):
        if self._loading or current is None:
            return

        old_id = self.current_action_id
        committed_id = self._commit_current(show_errors=True)

        if committed_id is None:
            self.action_list.blockSignals(True)
            self.action_list.setCurrentItem(previous)
            self.action_list.blockSignals(False)
            return

        if committed_id != old_id:
            self._refresh_list(
                select_id=committed_id,
                select_source=self.SOURCE_USER,
            )
            return

        self._load_item(current)

    # ==================================================
    # 表单读写
    # ==================================================

    def _load_item(self, item):
        if item is None:
            self._clear_form()
            return

        source, action_id = item.data(Qt.ItemDataRole.UserRole)

        self.current_source = source
        self.current_action_id = action_id

        self._loading = True

        try:
            if source == self.SOURCE_FIXED:
                action = {
                    "label": self.model.get_action_label("click"),
                    "animation": self.model.get_action_animation("click"),
                    "status_effects": self.model.get_status_effects(
                        "click",
                        category="action_effects",
                    ),
                    "kind": self.model.get_action_kind("click"),
                    "trigger": self.model.get_action_trigger("click"),
                }
            elif source == self.SOURCE_MODEL:
                action = {
                    "label": self.model.get_action_label(action_id),
                    "animation": self.model.get_action_animation(action_id),
                    "status_effects": self.model.get_status_effects(
                        action_id,
                        category="action_effects",
                    ),
                    "kind": self.model.get_action_kind(action_id),
                    "trigger": self.model.get_action_trigger(action_id),
                }
            else:
                action = self.actions.get(
                    action_id,
                    {
                        "label": None,
                        "animation": None,
                        "status_effects": {},
                        "kind": "click",
                        "trigger": {},
                    },
                )

            if not self.model.get_animation(action.get("animation") or ""):
                action = dict(action)
                action["animation"] = None

            self.id_edit.setText(str(action_id))
            self.label_edit.setText(
                str(action.get("label") or action_id)
            )
            self._set_animation_combo(action.get("animation"))
            self._populate_effects(action.get("status_effects") or {})
            self._set_kind(action.get("kind", "click"))
            self._populate_trigger(action.get("trigger") or {})

            editable = source == self.SOURCE_USER
            self.id_edit.setEnabled(editable)
            self.id_edit.setReadOnly(
                not editable or action_id not in self.new_ids
            )
            self.label_edit.setEnabled(editable)
            self.kind_combo.setEnabled(editable)
            self.animation_combo.setEnabled(editable)
            self.effects_table.setEnabled(editable)
            self.add_effect_button.setEnabled(
                editable and bool(self.status_keys)
            )
            self.remove_effect_button.setEnabled(editable)
            self.animations_button.setEnabled(True)
        finally:
            self._loading = False

        self.delete_button.setEnabled(source == self.SOURCE_USER)
        self.duplicate_button.setEnabled(True)
        self._set_error("")
        self._update_kind_ui()
        self._update_effect_preview()
        self._start_preview()

    def _clear_form(self):
        self._loading = True
        self.id_edit.clear()
        self.label_edit.clear()
        self._set_animation_combo(None)
        self._populate_effects({})
        self._loading = False
        self.delete_button.setEnabled(False)
        self.duplicate_button.setEnabled(False)
        self._set_error("")
        self._stop_preview()
        self.preview_label.setText("No selection")

    def _commit_current(self, show_errors=True):
        if self._loading:
            return self.current_action_id

        if self.current_source in (self.SOURCE_FIXED, self.SOURCE_MODEL):
            return self.current_action_id

        if self.current_source != self.SOURCE_USER:
            return self.current_action_id

        try:
            action_id = self._validate_id(
                self.id_edit.text().strip(),
                self.current_action_id,
            )
            animation = self.animation_combo.currentData()
            if animation is not None:
                if not isinstance(animation, str) or not animation:
                    raise ValueError("Invalid animation name.")
                if self.model.get_animation(animation) is None:
                    raise ValueError(
                        f"Animation {animation!r} does not exist."
                    )

            effects = self.collect_effects()

            kind = self.kind_combo.currentData() or "click"
            if kind not in ("click", "proactive"):
                kind = "click"

            trigger = (
                self.collect_trigger()
                if kind == "proactive"
                else {}
            )

            label = self.label_edit.text().strip() or action_id
        except ValueError as exc:
            if show_errors:
                self._set_error(str(exc))
            return None

        old_id = self.current_action_id

        self.actions[action_id] = {
            "label": label,
            "animation": animation,
            "status_effects": effects,
            "kind": kind,
            "trigger": trigger,
        }

        if old_id != action_id:
            self.actions.pop(old_id, None)
            self.new_ids.discard(old_id)
            self.new_ids.add(action_id)

        self.current_action_id = action_id
        self._set_error("")
        return action_id

    # ==================================================
    # 校验
    # ==================================================

    def _validate_id(self, candidate, current_id):
        if not candidate:
            raise ValueError("ID is required.")

        if candidate == "click":
            raise ValueError("click is built-in and cannot be redefined.")

        if any(character.isspace() for character in candidate):
            raise ValueError("ID cannot contain whitespace.")

        if len(candidate) > 48:
            raise ValueError("ID is too long (max 48 characters).")

        if candidate in self.model.get_model_actions():
            raise ValueError(
                f"{candidate!r} is already a model action."
            )

        if candidate in self.actions and candidate != current_id:
            raise ValueError(f"Action {candidate!r} already exists.")

        return candidate

    def collect_effects(self):
        effects = {}

        for row in range(self.effects_table.rowCount()):
            combo = self.effects_table.cellWidget(row, 0)
            spin = self.effects_table.cellWidget(row, 1)

            if combo is None or spin is None:
                continue

            key = combo.currentText().strip()
            if not key:
                continue

            if key not in self.status_keys:
                raise ValueError(
                    f"Status {key!r} is not in default_status."
                )

            if key in effects:
                raise ValueError(f"Duplicate effect for {key!r}.")

            value = spin.value()
            effects[key] = (
                int(value) if float(value).is_integer() else round(value, 2)
            )

        return effects

    def _validate_all(self):
        for action_id, action in self.actions.items():
            try:
                self._validate_id(action_id, action_id)
            except ValueError as exc:
                return action_id, str(exc)

            animation = action.get("animation")
            if animation is not None:
                if not isinstance(animation, str) or not animation:
                    return action_id, "Invalid animation name."
                if self.model.get_animation(animation) is None:
                    return (
                        action_id,
                        f"Animation {animation!r} does not exist.",
                    )

            effects = action.get("status_effects")
            if not isinstance(effects, dict):
                return action_id, "status_effects must be an object."

            for key, value in effects.items():
                if key not in self.status_keys:
                    return (
                        action_id,
                        f"Status {key!r} is not in default_status.",
                    )
                if isinstance(value, bool) or not isinstance(
                    value, (int, float)
                ):
                    return action_id, f"Effect {key!r} must be a number."

            kind = action.get("kind", "click")
            if kind not in ("click", "proactive"):
                return action_id, "kind must be click or proactive."

            if kind == "proactive":
                trigger_error = self._validate_trigger_dict(
                    action.get("trigger")
                )
                if trigger_error is not None:
                    return action_id, trigger_error

        return None

    def _validate_trigger_dict(self, trigger):
        if not isinstance(trigger, dict):
            return "trigger must be an object."

        chance = trigger.get("chance", 0.1)
        if (
            isinstance(chance, bool)
            or not isinstance(chance, (int, float))
            or not math.isfinite(chance)
            or not 0 <= chance <= 1
        ):
            return "trigger.chance must be between 0 and 1."

        cooldown = trigger.get("cooldown", 60)
        if (
            isinstance(cooldown, bool)
            or not isinstance(cooldown, (int, float))
            or not math.isfinite(cooldown)
            or cooldown < 0
        ):
            return "trigger.cooldown must be a non-negative number."

        day_only = trigger.get("day_only", False)
        night_only = trigger.get("night_only", False)
        if not isinstance(day_only, bool) or not isinstance(
            night_only, bool
        ):
            return "trigger day_only/night_only must be booleans."
        if day_only and night_only:
            return "trigger cannot be both day_only and night_only."

        requirements = trigger.get("status_requirements", {})
        if not isinstance(requirements, dict):
            return "trigger.status_requirements must be an object."

        for key, limits in requirements.items():
            if key not in self.status_keys:
                return f"Trigger status {key!r} is not in default_status."
            if not isinstance(limits, dict):
                return f"Trigger {key!r} must be an object."
            unknown = set(limits) - {"min", "max"}
            if unknown:
                return f"Trigger {key!r} has unknown fields: {sorted(unknown)}"

            minimum = limits.get("min")
            maximum = limits.get("max")

            for value in (minimum, maximum):
                if value is None:
                    continue
                if (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(value)
                ):
                    return f"Trigger {key!r} limits must be numbers."

            if (
                minimum is not None
                and maximum is not None
                and minimum > maximum
            ):
                return f"Trigger {key!r}: min is greater than max."

        condition_errors = condition_rules.validate_conditions(
            trigger.get("conditions", [])
        )

        if condition_errors:
            return condition_errors[0]

        return None

    def _set_error(self, message):
        self.error_label.setText(str(message or ""))

    # ==================================================
    # 效果表
    # ==================================================

    def _populate_effects(self, effects):
        self.effects_table.setRowCount(0)

        if not isinstance(effects, dict):
            return

        for key, value in effects.items():
            self.add_effect_row(key, value, update_preview=False)

    def add_effect_row(self, status=None, value=0.0, update_preview=True):
        row = self.effects_table.rowCount()
        self.effects_table.insertRow(row)

        combo = QComboBox()
        combo.addItems(self.status_keys)

        if status and status not in self.status_keys:
            combo.addItem(str(status))

        if status:
            combo.setCurrentText(str(status))

        spin = QDoubleSpinBox()
        spin.setRange(-9999, 9999)
        spin.setDecimals(2)
        spin.setSingleStep(1)
        spin.setValue(float(value) if isinstance(value, (int, float)) else 0.0)

        combo.currentTextChanged.connect(
            lambda *_: self._update_effect_preview()
        )
        spin.valueChanged.connect(
            lambda *_: self._update_effect_preview()
        )

        self.effects_table.setCellWidget(row, 0, combo)
        self.effects_table.setCellWidget(row, 1, spin)

        if update_preview:
            self._update_effect_preview()

    def remove_effect_row(self):
        row = self.effects_table.currentRow()

        if row < 0 and self.effects_table.rowCount():
            row = self.effects_table.rowCount() - 1

        if row >= 0:
            self.effects_table.removeRow(row)
            self._update_effect_preview()

    def _update_effect_preview(self):
        if self._loading:
            return

        try:
            effects = self.collect_effects()
        except ValueError as exc:
            self.effect_preview.setText(str(exc))
            return

        lines = []

        for key, value in effects.items():
            current = None

            if self.status is not None:
                try:
                    current = self.status.get(key)
                except Exception:
                    current = None

            if isinstance(current, (int, float)) and not isinstance(
                current, bool
            ):
                lines.append(
                    f"{key}: {current:g} -> {current + value:g}"
                )
            else:
                lines.append(f"{key}: {value:+g}")

        self.effect_preview.setText("\n".join(lines) or "No effects")

    # ==================================================
    # 主动触发条件
    # ==================================================

    def _set_kind(self, kind):
        index = self.kind_combo.findData(kind)
        if index < 0:
            index = 0
        self.kind_combo.setCurrentIndex(index)

    def _update_kind_ui(self, _index=None):
        if self._loading:
            return

        proactive = self.kind_combo.currentData() == "proactive"
        editable = self.kind_combo.isEnabled()

        self.trigger_group.setEnabled(proactive and editable)
        self.reset_cooldown_button.setEnabled(proactive)

        if proactive:
            self.menu_hint.setText(tr("editor.proactive_hint"))
        else:
            self.menu_hint.setText(tr("editor.click_hint"))

    def _populate_trigger(self, trigger):
        if not isinstance(trigger, dict):
            trigger = {}

        self.trigger_enabled.setChecked(
            bool(trigger.get("enabled", True))
        )

        chance = trigger.get("chance", 0.1)
        try:
            chance = float(chance)
        except (TypeError, ValueError):
            chance = 0.1
        self.chance_spin.setValue(min(1.0, max(0.0, chance)))

        cooldown = trigger.get("cooldown", 60)
        try:
            cooldown = float(cooldown)
        except (TypeError, ValueError):
            cooldown = 60
        self.cooldown_spin.setValue(max(0.0, cooldown))

        self.day_only_check.setChecked(bool(trigger.get("day_only", False)))
        self.night_only_check.setChecked(
            bool(trigger.get("night_only", False))
        )

        self.trigger_table.setRowCount(0)
        requirements = trigger.get("status_requirements")
        if isinstance(requirements, dict):
            for key, limits in requirements.items():
                if not isinstance(limits, dict):
                    continue
                self.add_requirement_row(
                    key,
                    limits.get("min"),
                    limits.get("max"),
                )

        raw_conditions = trigger.get("conditions")

        self.conditions = [
            dict(condition)
            for condition in raw_conditions or []
            if isinstance(condition, dict)
        ] if isinstance(raw_conditions, list) else []

        self._update_conditions_label()

    def add_requirement_row(self, status=None, minimum=None, maximum=None):
        row = self.trigger_table.rowCount()
        self.trigger_table.insertRow(row)

        combo = QComboBox()
        combo.addItems(self.status_keys)
        if status and status not in self.status_keys:
            combo.addItem(str(status))
        if status:
            combo.setCurrentText(str(status))

        min_edit = QLineEdit()
        min_edit.setPlaceholderText("any")
        max_edit = QLineEdit()
        max_edit.setPlaceholderText("any")

        if minimum is not None:
            min_edit.setText(str(minimum))
        if maximum is not None:
            max_edit.setText(str(maximum))

        self.trigger_table.setCellWidget(row, 0, combo)
        self.trigger_table.setCellWidget(row, 1, min_edit)
        self.trigger_table.setCellWidget(row, 2, max_edit)

    def remove_requirement_row(self):
        row = self.trigger_table.currentRow()
        if row < 0 and self.trigger_table.rowCount():
            row = self.trigger_table.rowCount() - 1
        if row >= 0:
            self.trigger_table.removeRow(row)

    # ==================================================
    # 条件编辑
    # ==================================================

    def _update_conditions_label(self):
        if not self.conditions:
            self.conditions_label.setText(tr("editor.no_conditions"))
            return

        texts = [
            condition_rules.describe_condition(condition)
            for condition in self.conditions
        ]

        shown = texts[:3]
        text = tr(
            "editor.conditions_summary",
            count=len(texts),
            items="; ".join(shown),
        )

        if len(texts) > len(shown):
            text += tr(
                "editor.conditions_more",
                count=len(texts) - len(shown),
            )

        self.conditions_label.setText(text)

    def open_conditions(self):
        behaviors = self.model.get_behaviors()
        if not isinstance(behaviors, dict):
            behaviors = {}

        actions = self.model.get_actions()
        if not isinstance(actions, dict):
            actions = {}

        options = {
            "actions": list(actions),
            "behaviors": list(behaviors),
            "statuses": list(self.status_keys),
        }

        dialog = ConditionDialog(self, self.conditions, options)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.conditions = dialog.collected_conditions()
            self._update_conditions_label()

        dialog.deleteLater()

    def reset_cooldown(self):
        action_id = self.current_action_id

        if not action_id:
            return

        controller = getattr(self.pet, "controller", None)
        resetter = getattr(
            controller,
            "reset_proactive_cooldown",
            None,
        )

        if callable(resetter):
            try:
                reset = resetter(action_id)
            except Exception as exc:
                QMessageBox.warning(
                    self,
                    "Reset cooldown",
                    str(exc),
                )
                return

            if reset:
                QMessageBox.information(
                    self,
                    "Reset cooldown",
                    f"Cooldown for {action_id!r} cleared.",
                )
                return

        QMessageBox.information(
            self,
            "Reset cooldown",
            "No saved cooldown for this action.",
        )

    def collect_trigger(self):
        if self.day_only_check.isChecked() and self.night_only_check.isChecked():
            raise ValueError("Day only and Night only cannot both be set.")

        requirements = {}

        for row in range(self.trigger_table.rowCount()):
            combo = self.trigger_table.cellWidget(row, 0)
            min_edit = self.trigger_table.cellWidget(row, 1)
            max_edit = self.trigger_table.cellWidget(row, 2)

            if combo is None or min_edit is None or max_edit is None:
                continue

            key = combo.currentText().strip()
            if not key:
                continue
            if key not in self.status_keys:
                raise ValueError(
                    f"Status {key!r} is not in default_status."
                )
            if key in requirements:
                raise ValueError(f"Duplicate condition for {key!r}.")

            values = {}

            for name, edit in (("min", min_edit), ("max", max_edit)):
                text = edit.text().strip()
                if not text:
                    continue
                try:
                    value = float(text)
                except (TypeError, ValueError):
                    raise ValueError(
                        f"Condition {key}.{name} must be a number."
                    )
                if not math.isfinite(value):
                    raise ValueError(
                        f"Condition {key}.{name} must be finite."
                    )
                values[name] = (
                    int(value)
                    if float(value).is_integer()
                    else round(value, 2)
                )

            if (
                "min" in values
                and "max" in values
                and values["min"] > values["max"]
            ):
                raise ValueError(
                    f"Condition {key}: min is greater than max."
                )

            if values:
                requirements[key] = values

        return {
            "enabled": self.trigger_enabled.isChecked(),
            "chance": round(self.chance_spin.value(), 2),
            "cooldown": int(self.cooldown_spin.value()),
            "day_only": self.day_only_check.isChecked(),
            "night_only": self.night_only_check.isChecked(),
            "status_requirements": requirements,
            "conditions": [dict(condition) for condition in self.conditions],
        }

    # ==================================================
    # 预览
    # ==================================================

    def _set_animation_combo(self, animation):
        index = self.animation_combo.findData(animation)

        if index < 0:
            if animation:
                self.animation_combo.addItem(
                    f"{animation} (missing)",
                    animation,
                )
                index = self.animation_combo.count() - 1
            else:
                index = 0

        self.animation_combo.setCurrentIndex(index)

    def _on_animation_changed(self, _index):
        if self._loading:
            return

        self._start_preview()

    def _start_preview(self):
        self._stop_preview()

        animation = self.animation_combo.currentData()

        if not animation:
            self.preview_label.setText(tr("editor.no_animation"))
            self.preview_button.setEnabled(False)
            return

        data = self.model.get_animation(animation)

        if data is None:
            self.preview_label.setText(
                tr("editor.animation_missing", animation=animation)
            )
            self.preview_button.setEnabled(False)
            return

        if data.get("type") == "gif":
            source = data.get("file")
        else:
            source = data.get("frames")

        try:
            resource = AnimationResource(
                source,
                self.model.get_scale(),
            )
            frames = resource.get_frames(Direction.RIGHT)
        except Exception as exc:
            self.preview_label.setText(
                f"Preview failed\n{type(exc).__name__}"
            )
            self.preview_button.setEnabled(False)
            return

        self._preview_frames = []

        for frame in frames:
            if frame.isNull():
                continue
            self._preview_frames.append(
                frame.scaled(
                    230,
                    230,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )

        if not self._preview_frames:
            self.preview_label.setText("No frames")
            self.preview_button.setEnabled(False)
            return

        self._preview_index = 0
        self._show_preview_frame()

        interval = data.get("interval", 300)
        try:
            interval = max(40, int(interval))
        except (TypeError, ValueError):
            interval = 300

        self.preview_timer.start(interval)
        self._preview_playing = True
        self.preview_button.setEnabled(True)
        self.preview_button.setText(tr("editor.stop_preview"))

    def _show_preview_frame(self):
        if not self._preview_frames:
            return

        self.preview_label.setPixmap(
            self._preview_frames[self._preview_index]
        )
        self._preview_index = (
            self._preview_index + 1
        ) % len(self._preview_frames)

    def _stop_preview(self):
        self.preview_timer.stop()
        self._preview_frames = []
        self._preview_playing = False
        self.preview_button.setText(tr("editor.start_preview"))

    def toggle_preview(self):
        if self._preview_playing:
            self._stop_preview()
            self.preview_label.setText(tr("editor.preview_stopped"))
        else:
            self._start_preview()

    # ==================================================
    # 操作
    # ==================================================

    def new_action(self):
        if self._commit_current() is None:
            return

        new_id = self.unique_id("custom")
        self.actions[new_id] = {
            "label": None,
            "animation": None,
            "status_effects": {},
            "kind": "click",
            "trigger": {},
        }
        self.new_ids.add(new_id)
        self._refresh_list(
            select_id=new_id,
            select_source=self.SOURCE_USER,
        )
        self.id_edit.setFocus()

    def duplicate_action(self):
        if self._commit_current() is None:
            return

        if self.current_source is None:
            return

        try:
            kind = self.kind_combo.currentData() or "click"
            action = {
                "label": self.label_edit.text().strip()
                or self.current_action_id,
                "animation": self.animation_combo.currentData(),
                "status_effects": self.collect_effects(),
                "kind": kind,
                "trigger": (
                    self.collect_trigger()
                    if kind == "proactive"
                    else {}
                ),
            }
        except ValueError as exc:
            self._set_error(str(exc))
            return

        new_id = self.unique_id(
            f"{self.current_action_id}_copy"
        )
        self.actions[new_id] = copy.deepcopy(action)
        self.new_ids.add(new_id)
        self._refresh_list(
            select_id=new_id,
            select_source=self.SOURCE_USER,
        )

    def delete_action(self):
        if self.current_source != self.SOURCE_USER:
            return

        answer = QMessageBox.question(
            self,
            "Delete action",
            f"Delete custom action {self.current_action_id!r}?",
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        self.actions.pop(self.current_action_id, None)
        self.new_ids.discard(self.current_action_id)
        self._refresh_list(
            select_id="click",
            select_source=self.SOURCE_FIXED,
        )

    # ==================================================
    # 保存 / 导出
    # ==================================================

    def save_actions(self):
        if self._commit_current() is None:
            return

        invalid = self._validate_all()

        if invalid is not None:
            action_id, message = invalid
            self._refresh_list(
                select_id=action_id,
                select_source=self.SOURCE_USER,
            )
            self._set_error(message)
            return

        self.action_config.set_user_actions(
            self.model_id,
            self.actions,
        )

        valid_ids = ["click"]
        valid_ids.extend(self.model.get_model_actions())
        valid_ids.extend(self.actions)

        visible_ids = ["click"]
        for action_id in self.model.get_model_actions():
            if self.model.get_action_kind(action_id) == "click":
                visible_ids.append(action_id)
        for action_id, action in self.actions.items():
            if action.get("kind", "click") == "click":
                visible_ids.append(action_id)

        self.action_config.prune(
            self.model_id,
            valid_ids,
            visible_ids,
        )

        self.model.set_user_actions(self.actions)

        self.saved = True
        self.accept()

    def export_actions(self):
        if self._commit_current() is None:
            return

        invalid = self._validate_all()
        if invalid is not None:
            action_id, message = invalid
            self._refresh_list(
                select_id=action_id,
                select_source=self.SOURCE_USER,
            )
            self._set_error(message)
            return

        if not self.actions:
            QMessageBox.information(
                self,
                "Export",
                "There are no custom actions to export.",
            )
            return

        answer = QMessageBox.question(
            self,
            "Export to model.json",
            "Move all custom actions into model.json?\n"
            "A backup of model.json will be created.",
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        ok, message = export_user_actions_to_model(
            self.model_info,
            self.actions,
            self.animations,
        )

        if not ok:
            QMessageBox.warning(self, "Export failed", message)
            return

        used_animations = set()
        for action in self.actions.values():
            animation = action.get("animation")
            if isinstance(animation, str) and animation in self.animations:
                used_animations.add(animation)

        for animation_id in used_animations:
            self.animations.pop(animation_id, None)

        self.action_config.set_user_animations(
            self.model_id,
            self.animations,
        )

        valid_ids = ["click"]
        valid_ids.extend(self.model.get_model_actions())
        valid_ids.extend(self.actions)

        visible_ids = ["click"]
        for action_id in self.model.get_model_actions():
            if self.model.get_action_kind(action_id) == "click":
                visible_ids.append(action_id)
        for action_id, action in self.actions.items():
            if action.get("kind", "click") == "click":
                visible_ids.append(action_id)

        self.action_config.prune(
            self.model_id,
            valid_ids,
            visible_ids,
        )

        self.action_config.set_user_actions(self.model_id, {})
        self.exported = True

        QMessageBox.information(self, "Export complete", message)
        self.accept()

    # ==================================================
    # 关闭
    # ==================================================

    def accept(self):
        self._stop_preview()
        super().accept()

    def reject(self):
        self._stop_preview()
        super().reject()

    def closeEvent(self, event):
        self._stop_preview()
        super().closeEvent(event)
