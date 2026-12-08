import os
import shutil

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from animation.animation_resource import AnimationResource
from config import animation_extras, sprite_sheet, user_assets
from config.i18n import tr
from core import sound_player
from core.direction import Direction
from menu.effect_dialog import EffectDialog
from menu.frame_effect_preview import FrameEffectPreview
from menu.sprite_sheet_dialog import SpriteSheetDialog
from ui import effects, theme
from ui.stripes import StripeDialog


class AnimationEditorDialog(StripeDialog):
    """管理用户层动画，并在 config/user_assets/<模型>/ 下创建同名素材目录。"""

    def __init__(self, pet, action_config):
        super().__init__(pet)

        self.pet = pet
        self.action_config = action_config
        self.model = getattr(pet, "model", None)
        self.model_info = getattr(pet, "model_info", None)

        if self.model is None or self.model_info is None:
            raise ValueError("当前没有可编辑的模型。")

        self.model_id = self.model_info.id
        self.animations = action_config.get_user_animations(
            self.model_id
        )

        self.current_id = None
        self._loading = False
        self._preview_playing = False
        self._scrubbing = False
        self._max_frame = animation_extras.MAX_FRAME

        self.setWindowTitle(tr("anim.title"))
        self.setMinimumSize(860, 620)
        self.resize(980, 880)

        saved_size = self._saved_size()

        if saved_size is not None:
            screen = pet.screen()

            if screen is not None:
                area = screen.availableGeometry()
                saved_size = (
                    min(saved_size[0], int(area.width() * 0.95)),
                    min(saved_size[1], int(area.height() * 0.95)),
                )

            self.resize(*saved_size)

        self._build_ui()

        screen = pet.screen()
        if screen is not None:
            geometry = screen.availableGeometry()
            self.move(
                geometry.center().x() - self.width() // 2,
                geometry.center().y() - self.height() // 2,
            )

        self._refresh_list()

    # ==================================================
    # 窗口尺寸（自调并记住）
    # ==================================================

    def _saved_size(self):
        config = getattr(self.pet, "user_config", None)

        if config is None:
            return None

        try:
            value = config.get("animation_editor_size")
        except Exception:
            return None

        if not isinstance(value, (list, tuple)) or len(value) != 2:
            return None

        try:
            width = int(value[0])
            height = int(value[1])
        except (TypeError, ValueError):
            return None

        if width < 400 or height < 300:
            return None

        return (width, height)

    def _save_size(self):
        config = getattr(self.pet, "user_config", None)

        if config is None:
            return

        try:
            config.set(
                "animation_editor_size",
                [int(self.width()), int(self.height())],
            )
        except Exception:
            pass

    # ==================================================
    # UI
    # ==================================================

    def _build_ui(self):
        outer = QVBoxLayout(self)

        # 控件多，窗口缩小时整体滚动，不挤坏布局。
        self.content = QWidget()
        self.content.setObjectName("editorBody")
        self.content.setStyleSheet(
            "QWidget#editorBody { background: transparent; }"
        )

        content_layout = QVBoxLayout(self.content)
        content_layout.setContentsMargins(4, 4, 4, 4)

        body = QHBoxLayout()

        left = QVBoxLayout()

        self.list = QListWidget()
        self.list.currentItemChanged.connect(self._on_selection_changed)
        left.addWidget(self.list, 1)

        buttons = QHBoxLayout()
        self.new_button = QPushButton(tr("anim.new"))
        self.new_button.clicked.connect(self.new_animation)
        self.delete_button = QPushButton(tr("anim.delete"))
        self.delete_button.clicked.connect(self.delete_animation)
        buttons.addWidget(self.new_button)
        buttons.addWidget(self.delete_button)
        buttons.addStretch(1)
        left.addLayout(buttons)

        body.addLayout(left, 1)

        right = QVBoxLayout()

        form = QFormLayout()

        self.id_edit = QLineEdit()
        self.id_edit.setReadOnly(True)
        form.addRow(tr("anim.id"), self.id_edit)

        self.type_label = QLabel("-")
        form.addRow(tr("anim.type"), self.type_label)

        self.interval_spin = QDoubleSpinBox()
        self.interval_spin.setRange(1, 60000)
        self.interval_spin.setDecimals(0)
        self.interval_spin.setSingleStep(10)
        self.interval_spin.valueChanged.connect(
            self._auto_apply_fields
        )
        form.addRow(tr("anim.interval"), self.interval_spin)

        self.loop_check = QCheckBox(tr("anim.loop"))
        self.loop_check.toggled.connect(self._auto_apply_fields)
        form.addRow("", self.loop_check)

        self.folder_edit = QLineEdit()
        self.folder_edit.setReadOnly(True)
        form.addRow(tr("anim.folder"), self.folder_edit)

        right.addLayout(form)

        folder_buttons = QHBoxLayout()
        self.open_folder_button = QPushButton(tr("anim.open_folder"))
        self.open_folder_button.clicked.connect(self.open_folder)
        self.scan_button = QPushButton(tr("anim.scan"))
        self.scan_button.clicked.connect(self.scan_folder)
        folder_buttons.addWidget(self.open_folder_button)
        folder_buttons.addWidget(self.scan_button)
        folder_buttons.addStretch(1)
        right.addLayout(folder_buttons)

        import_buttons = QHBoxLayout()
        self.import_gif_button = QPushButton(tr("anim.import_gif"))
        self.import_gif_button.clicked.connect(self.import_gif)
        self.import_png_button = QPushButton(tr("anim.import_png"))
        self.import_png_button.clicked.connect(self.import_png)
        self.import_sheet_button = QPushButton(tr("anim.import_sheet"))
        self.import_sheet_button.clicked.connect(self.import_sheet)
        import_buttons.addWidget(self.import_gif_button)
        import_buttons.addWidget(self.import_png_button)
        import_buttons.addStretch(1)
        right.addLayout(import_buttons)

        sheet_buttons = QHBoxLayout()
        sheet_buttons.addWidget(self.import_sheet_button)
        sheet_buttons.addStretch(1)
        right.addLayout(sheet_buttons)

        self.frame_label = QLabel(tr("anim.frames", count=0))
        right.addWidget(self.frame_label)

        self.apply_button = QPushButton(tr("anim.apply"))
        self.apply_button.clicked.connect(self.apply_fields)
        right.addWidget(self.apply_button)

        self.preview = FrameEffectPreview()
        self.preview.setFixedHeight(240)
        self.preview.frameChanged.connect(
            self._on_preview_frame_changed
        )
        right.addWidget(self.preview)

        # 时间轴：拖动查看某一帧，松手继续播。
        self.frame_slider = QSlider(Qt.Orientation.Horizontal)
        self.frame_slider.setRange(0, 0)
        self.frame_slider.setSingleStep(1)
        self.frame_slider.sliderPressed.connect(self._on_scrub_start)
        self.frame_slider.sliderReleased.connect(self._on_scrub_end)
        self.frame_slider.valueChanged.connect(self._on_scrub)
        right.addWidget(self.frame_slider)

        self.scrub_label = QLabel("0 / 0")
        self.scrub_label.setStyleSheet(
            f"color: {theme.colors()['muted']}; background: transparent;"
        )
        right.addWidget(self.scrub_label)

        self.preview_button = QPushButton(tr("anim.stop_preview"))
        self.preview_button.clicked.connect(self.toggle_preview)
        right.addWidget(self.preview_button)

        self.preview_sound_check = QCheckBox(tr("anim.preview_sound"))
        self.preview_sound_check.toggled.connect(
            self._on_preview_sound_toggled
        )
        right.addWidget(self.preview_sound_check)

        right.addStretch(1)

        body.addLayout(right, 1)
        content_layout.addLayout(body, 1)
        content_layout.addLayout(self._build_extras_row())

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self.scroll.setWidget(self.content)
        self.scroll.setStyleSheet(
            "QScrollArea, QScrollArea > QWidget > QWidget {"
            " background: transparent; }"
        )
        self.scroll.viewport().setAutoFillBackground(False)
        outer.addWidget(self.scroll, 1)

        close_button = QPushButton(tr("common.close"))
        close_button.clicked.connect(self.accept)
        outer.addWidget(close_button)

    # ==================================================
    # 帧特效 / 帧音效
    # ==================================================

    def _build_extras_row(self):
        row = QHBoxLayout()
        row.setSpacing(12)

        self._extras_loading = True
        self._sound_paths = {}

        # ---------- 帧特效 ----------
        effects_group = QGroupBox(tr("anim.effects"))
        effects_layout = QVBoxLayout(effects_group)
        effects_layout.setContentsMargins(12, 14, 12, 12)

        self.effect_table = QTableWidget(0, 3)
        self.effect_table.setHorizontalHeaderLabels(
            [tr("anim.frame"), tr("anim.effect"), tr("anim.position")]
        )
        self.effect_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents
        )
        self.effect_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        self.effect_table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.ResizeToContents
        )
        self.effect_table.setShowGrid(False)
        self.effect_table.verticalHeader().setVisible(False)
        self.effect_table.verticalHeader().setDefaultSectionSize(32)
        self.effect_table.setMinimumHeight(110)
        self.effect_table.doubleClicked.connect(
            lambda _index: self.edit_effect_row()
        )
        effects_layout.addWidget(self.effect_table)

        effect_buttons = QHBoxLayout()
        self.add_effect_button = QPushButton(tr("anim.add_effect"))
        self.add_effect_button.clicked.connect(self.add_effect_dialog)
        self.edit_effect_button = QPushButton(tr("anim.edit_effect"))
        self.edit_effect_button.clicked.connect(self.edit_effect_row)
        self.remove_effect_button = QPushButton(tr("anim.remove_effect"))
        self.remove_effect_button.clicked.connect(
            self.remove_effect_row
        )
        self.play_effect_button = QPushButton(tr("anim.play_effect"))
        self.play_effect_button.clicked.connect(self.preview_effect_row)
        effect_buttons.addWidget(self.add_effect_button)
        effect_buttons.addWidget(self.edit_effect_button)
        effect_buttons.addWidget(self.remove_effect_button)
        effect_buttons.addWidget(self.play_effect_button)
        effect_buttons.addStretch(1)
        effects_layout.addLayout(effect_buttons)

        row.addWidget(effects_group, 1)

        # ---------- 帧音效 ----------
        sounds_group = QGroupBox(tr("anim.sounds"))
        sounds_layout = QVBoxLayout(sounds_group)
        sounds_layout.setContentsMargins(12, 14, 12, 12)

        self.sound_table = QTableWidget(0, 3)
        self.sound_table.setHorizontalHeaderLabels(
            [
                tr("anim.frame"),
                tr("anim.sound_file"),
                tr("anim.volume"),
            ]
        )
        self.sound_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents
        )
        self.sound_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        self.sound_table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.ResizeToContents
        )
        self.sound_table.setShowGrid(False)
        self.sound_table.verticalHeader().setVisible(False)
        self.sound_table.verticalHeader().setDefaultSectionSize(32)
        self.sound_table.setMinimumHeight(110)
        sounds_layout.addWidget(self.sound_table)

        sound_buttons = QHBoxLayout()
        self.add_sound_button = QPushButton(tr("anim.add_sound"))
        self.add_sound_button.clicked.connect(self.add_sound)
        self.remove_sound_button = QPushButton(
            tr("anim.remove_sound")
        )
        self.remove_sound_button.clicked.connect(self.remove_sound)
        self.play_sound_button = QPushButton(tr("anim.play_sound"))
        self.play_sound_button.clicked.connect(self.preview_sound)

        sound_buttons.addWidget(self.add_sound_button)
        sound_buttons.addWidget(self.remove_sound_button)
        sound_buttons.addWidget(self.play_sound_button)
        sound_buttons.addStretch(1)
        sounds_layout.addLayout(sound_buttons)

        row.addWidget(sounds_group, 1)

        return row

    # ==================================
    # 帧特效
    # ==================================

    def add_effect_dialog(self):
        """新建一条帧特效：打开完整编辑器（可点图定位）。"""
        frame = max(0, self.preview.current_index())
        entry = self._open_effect_dialog(None, frame)

        if entry is not None:
            self.add_effect_row(entry)

    def _open_effect_dialog(self, entry, frame=None):
        dialog = EffectDialog(
            self,
            entry,
            frame if frame is not None else (
                entry.get("frame", 0) if isinstance(entry, dict) else 0
            ),
            self.preview.frame_pixmap(),
            self.preview.frames(),
        )

        result = None

        if dialog.exec() == QDialog.DialogCode.Accepted:
            result = animation_extras.normalize_effect_entry(
                dialog.collect()
            )

        dialog.deleteLater()
        return result

    def edit_effect_row(self):
        row = self.effect_table.currentRow()

        if row < 0 or row >= self.effect_table.rowCount():
            return

        item = self.effect_table.item(row, 1)

        if item is None:
            return

        entry = item.data(Qt.ItemDataRole.UserRole)

        if not isinstance(entry, dict):
            return

        spin = self.effect_table.cellWidget(row, 0)
        frame = int(spin.value()) if spin is not None else entry.get("frame", 0)

        updated = self._open_effect_dialog(entry, frame)

        if updated is None:
            return

        self._fill_effect_row(row, updated)
        self._sync_extras()

    def add_effect_row(self, entry=None, frame=0, effect_id=None):
        """插入一行特效；entry 可以是完整配置，也可只给 frame/type。"""
        # 兼容旧调用：add_effect_row(frame, effect_id)
        if isinstance(entry, bool) or isinstance(entry, str):
            entry, effect_id = None, entry
        elif isinstance(entry, (int, float)):
            entry, frame = None, int(entry)

        if entry is None:
            entry = dict(effects.DEFAULT_SPEC)
            entry["frame"] = int(frame or 0)

            if effect_id:
                entry["type"] = effect_id
        else:
            entry = dict(entry)

        entry = animation_extras.normalize_effect_entry(entry)

        if entry is None:
            return

        row = self.effect_table.rowCount()
        self.effect_table.insertRow(row)
        self._fill_effect_row(row, entry)
        self._sync_extras()

    def _fill_effect_row(self, row, entry):
        limit = self._frame_limit()

        spin = QSpinBox()
        spin.setRange(0, limit)
        spin.setValue(min(int(entry.get("frame", 0)), limit))
        spin.valueChanged.connect(self._sync_extras)

        type_key = effects.label_key(entry.get("type"))
        type_text = tr(type_key) if type_key else str(entry.get("type"))
        shape_text = effects.shape_label(entry.get("shape"))

        type_item = QTableWidgetItem(f"{type_text} · {shape_text}")
        type_item.setData(Qt.ItemDataRole.UserRole, dict(entry))
        type_item.setToolTip(tr("anim.edit_effect_hint"))
        type_item.setFlags(
            type_item.flags() & ~Qt.ItemFlag.ItemIsEditable
        )

        position_item = QTableWidgetItem(
            f'{float(entry.get("x", 0.5)):.2f}, '
            f'{float(entry.get("y", 0.5)):.2f}'
        )
        position_item.setFlags(
            position_item.flags() & ~Qt.ItemFlag.ItemIsEditable
        )

        self.effect_table.setCellWidget(row, 0, spin)
        self.effect_table.setItem(row, 1, type_item)
        self.effect_table.setItem(row, 2, position_item)

    def preview_effect_row(self):
        row = self.effect_table.currentRow()

        if row < 0 or row >= self.effect_table.rowCount():
            return

        item = self.effect_table.item(row, 1)

        if item is None:
            return

        entry = item.data(Qt.ItemDataRole.UserRole)

        if isinstance(entry, dict):
            self.preview.play_single(entry)

    def remove_effect_row(self):
        row = self.effect_table.currentRow()

        if row < 0 and self.effect_table.rowCount():
            row = self.effect_table.rowCount() - 1

        if row >= 0:
            self.effect_table.removeRow(row)
            self._sync_extras()

    # ==================================
    # 帧音效
    # ==================================

    def add_sound(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            tr("anim.add_sound"),
            "",
            tr("anim.sound_filter"),
        )

        if not paths:
            return

        for path in paths:
            row = self.sound_table.rowCount()
            self.sound_table.insertRow(row)

            spin = QSpinBox()
            spin.setRange(0, self._frame_limit())
            spin.setValue(0)
            spin.valueChanged.connect(self._sync_extras)

            item = QTableWidgetItem(os.path.basename(path))
            item.setToolTip(path)
            item.setData(
                Qt.ItemDataRole.UserRole,
                user_assets.to_relative(path),
            )
            item.setFlags(
                item.flags() & ~Qt.ItemFlag.ItemIsEditable
            )

            self.sound_table.setCellWidget(row, 0, spin)
            self.sound_table.setCellWidget(
                row,
                2,
                self._volume_spin(1.0),
            )
            self.sound_table.setItem(row, 1, item)

        self._sync_extras()

    def _volume_spin(self, value=1.0):
        spin = QDoubleSpinBox()
        spin.setRange(0.0, 1.0)
        spin.setDecimals(2)
        spin.setSingleStep(0.05)
        spin.setValue(float(1.0 if value is None else value))
        spin.valueChanged.connect(self._sync_extras)
        return spin

    def remove_sound(self):
        row = self.sound_table.currentRow()

        if row < 0 and self.sound_table.rowCount():
            row = self.sound_table.rowCount() - 1

        if row >= 0:
            self.sound_table.removeRow(row)
            self._sync_extras()

    def preview_sound(self):
        row = self.sound_table.currentRow()

        if row < 0 or row >= self.sound_table.rowCount():
            return

        item = self.sound_table.item(row, 1)

        if item is None:
            return

        relative = item.data(Qt.ItemDataRole.UserRole)
        path = user_assets.resolve(relative)

        volume_spin = self.sound_table.cellWidget(row, 2)
        volume = (
            float(volume_spin.value())
            if volume_spin is not None
            else 1.0
        )

        if not sound_player.play_sound(path, volume):
            QMessageBox.warning(
                self,
                tr("anim.sounds"),
                tr("anim.sound_missing", path=str(path)),
            )

    # ==================================
    # 读取 / 保存
    # ==================================

    def _load_extras(self, animation):
        # 帧号上限跟着动画帧数走，避免配置出根本不存在的帧。
        if isinstance(animation, dict) and animation:
            frames = animation.get("frames")

            if isinstance(frames, list) and frames:
                self._max_frame = len(frames) - 1
            elif animation.get("file"):
                self._max_frame = animation_extras.MAX_FRAME
            else:
                self._max_frame = 0

        self._extras_loading = True
        self.effect_table.setRowCount(0)
        self.sound_table.setRowCount(0)

        try:
            extras = animation_extras.extras_of(animation)

            for entry in extras["effects"]:
                self.add_effect_row(entry)

            for entry in extras["sounds"]:
                row = self.sound_table.rowCount()
                self.sound_table.insertRow(row)

                spin = QSpinBox()
                limit = self._frame_limit()
                spin.setRange(0, limit)
                spin.setValue(min(int(entry["frame"]), limit))
                spin.valueChanged.connect(self._sync_extras)

                relative = entry["file"]
                item = QTableWidgetItem(
                    os.path.basename(str(relative))
                )
                item.setToolTip(str(relative))
                item.setData(
                    Qt.ItemDataRole.UserRole,
                    relative,
                )
                item.setFlags(
                    item.flags() & ~Qt.ItemFlag.ItemIsEditable
                )

                self.sound_table.setCellWidget(row, 0, spin)
                self.sound_table.setCellWidget(
                    row,
                    2,
                    self._volume_spin(entry.get("volume", 1.0)),
                )
                self.sound_table.setItem(row, 1, item)

        finally:
            self._extras_loading = False

        self._refresh_preview_extras()

    def _collect_extras(self):
        effects_list = []

        for row in range(self.effect_table.rowCount()):
            spin = self.effect_table.cellWidget(row, 0)
            item = self.effect_table.item(row, 1)

            if spin is None or item is None:
                continue

            entry = item.data(Qt.ItemDataRole.UserRole)

            if not isinstance(entry, dict):
                continue

            entry = dict(entry)
            entry["frame"] = int(spin.value())
            effects_list.append(entry)

        sounds = []

        for row in range(self.sound_table.rowCount()):
            spin = self.sound_table.cellWidget(row, 0)
            item = self.sound_table.item(row, 1)
            volume_spin = self.sound_table.cellWidget(row, 2)

            if spin is None or item is None:
                continue

            relative = item.data(Qt.ItemDataRole.UserRole)

            if not relative:
                continue

            entry = {
                "frame": int(spin.value()),
                "file": relative,
            }

            if volume_spin is not None:
                volume = round(float(volume_spin.value()), 2)

                if volume < 0.999:
                    entry["volume"] = max(0.0, volume)

            sounds.append(entry)

        return effects_list, sounds

    def _sync_extras(self, *_args):
        if getattr(self, "_extras_loading", False):
            return

        animation = self._current_animation()

        if animation is None:
            return

        effects_list, sounds = self._collect_extras()

        if effects_list:
            animation["effects"] = effects_list
        else:
            animation.pop("effects", None)

        if sounds:
            animation["sounds"] = sounds
        else:
            animation.pop("sounds", None)

        # 只刷新预览里的特效/音效，不打断正在播的帧。
        self._apply_all(restart_preview=False)

    # ==================================================
    # 列表
    # ==================================================

    def _refresh_list(self, select_id=None):
        self._loading = True
        self.list.clear()

        for animation_id in sorted(self.animations):
            animation = self.animations[animation_id]
            frames = animation.get("frames")
            if isinstance(frames, list):
                count = len(frames)
            else:
                count = 1 if animation.get("file") else 0
            item = QListWidgetItem(
                tr("anim.item", id=animation_id, count=count)
            )
            item.setData(Qt.ItemDataRole.UserRole, animation_id)
            self.list.addItem(item)

        target = None

        if select_id is not None:
            for index in range(self.list.count()):
                item = self.list.item(index)
                if item.data(Qt.ItemDataRole.UserRole) == select_id:
                    target = item
                    break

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

        if current is None:
            self._load_item(None)
            return

        self._load_item(current)

    # ==================================================
    # 当前动画
    # ==================================================

    def _current_animation(self):
        if self.current_id is None:
            return None
        return self.animations.get(self.current_id)

    def _load_item(self, item):
        if item is None:
            self.current_id = None
            self.id_edit.clear()
            self.type_label.setText("-")
            self.folder_edit.clear()
            self.frame_label.setText(tr("anim.frames", count=0))
            self.new_button.setEnabled(True)
            self.delete_button.setEnabled(False)
            self._stop_preview()
            self.preview.set_frames([])
            self._reset_scrub()
            self._max_frame = animation_extras.MAX_FRAME
            self._load_extras({})
            return

        animation_id = item.data(Qt.ItemDataRole.UserRole)
        self.current_id = animation_id
        animation = self.animations.get(animation_id, {})

        self._loading = True
        try:
            self.id_edit.setText(str(animation_id))
            self.type_label.setText(
                str(animation.get("type", "sequence"))
            )

            interval = animation.get("interval", 120)
            try:
                interval = float(interval)
            except (TypeError, ValueError):
                interval = 120.0
            self.interval_spin.setValue(max(1.0, interval))

            self.loop_check.setChecked(bool(animation.get("loop", True)))

            folder = user_assets.ensure_animation_dir(
                self.model_id,
                animation_id,
            )
            self.folder_edit.setText(folder)

            frames = animation.get("frames")
            if isinstance(frames, list) and frames:
                self._max_frame = len(frames) - 1
                self.frame_label.setText(
                    tr("anim.frames", count=len(frames))
                )
            elif animation.get("file"):
                self._max_frame = animation_extras.MAX_FRAME
                self.frame_label.setText(tr("anim.gif_file"))
            else:
                self._max_frame = 0
                self.frame_label.setText(tr("anim.frames_empty"))
        finally:
            self._loading = False

        self._load_extras(animation)

        self.delete_button.setEnabled(True)
        self._start_preview()
        self._apply_frame_limits()

    # ==================================================
    # 保存
    # ==================================================

    def _apply_all(self, restart_preview=True):
        self.action_config.set_user_animations(
            self.model_id,
            self.animations,
        )

        resolved = {}
        for animation_id, animation in self.animations.items():
            resolved_animation = user_assets.resolve_animation(animation)
            if resolved_animation is not None:
                resolved[animation_id] = resolved_animation

        self.model.set_user_animations(resolved)

        if restart_preview:
            self._start_preview()
        else:
            self._refresh_preview_extras()

    def apply_fields(self):
        animation = self._current_animation()
        if animation is None:
            return

        animation["interval"] = int(self.interval_spin.value())
        animation["loop"] = self.loop_check.isChecked()
        self._apply_all()
        self._refresh_list(select_id=self.current_id)

    def _auto_apply_fields(self, *_args):
        if self._loading:
            return

        animation = self._current_animation()
        if animation is None:
            return

        animation["interval"] = int(self.interval_spin.value())
        animation["loop"] = self.loop_check.isChecked()
        self._apply_all()

    # ==================================================
    # 新建 / 删除
    # ==================================================

    def new_animation(self):
        animation_id, accepted = QInputDialog.getText(
            self,
            tr("anim.new_title"),
            tr("anim.new_prompt"),
        )

        if not accepted:
            return

        ok, message = self.create_animation(animation_id)

        if not ok:
            QMessageBox.warning(self, tr("anim.new_title"), message)
            return

        QMessageBox.information(
            self,
            tr("anim.new_title"),
            message,
        )

    def create_animation(self, animation_id):
        """创建同名素材目录；返回 (ok, message)，不弹窗。"""
        animation_id = str(animation_id or "").strip()

        if not animation_id:
            return False, tr("anim.id_required")

        if any(character.isspace() for character in animation_id):
            return False, tr("anim.id_whitespace")

        if user_assets.safe_component(animation_id) != animation_id:
            return False, tr("anim.id_unsafe")

        model_animations = self.model.data.get("animations", {})
        if (
            isinstance(model_animations, dict)
            and animation_id in model_animations
        ):
            return False, tr("anim.name_used")

        if animation_id in self.animations:
            return False, tr("anim.exists")

        try:
            folder = user_assets.ensure_animation_dir(
                self.model_id,
                animation_id,
            )
        except OSError as exc:
            return False, tr("anim.folder_failed", error=exc)

        self.animations[animation_id] = {
            "type": "sequence",
            "frames": [],
            "interval": 120,
            "loop": True,
        }

        self._apply_all()
        self._refresh_list(select_id=animation_id)

        return (
            True,
            tr("anim.created", folder=folder),
        )

    def delete_animation(self):
        animation_id = self.current_id
        if animation_id is None:
            return

        used_by = []
        for action_id, action in self.model.get_actions().items():
            if self.model.get_action_animation(action_id) == animation_id:
                used_by.append(action_id)

        if used_by:
            QMessageBox.warning(
                self,
                tr("anim.delete_title"),
                tr("anim.used_by", actions=", ".join(used_by)),
            )
            return

        answer = QMessageBox.question(
            self,
            tr("anim.delete_title"),
            tr("anim.delete_confirm", id=animation_id),
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        self.animations.pop(animation_id, None)
        self._apply_all()
        self._refresh_list()

    # ==================================================
    # 素材导入
    # ==================================================

    def import_gif(self):
        animation = self._current_animation()
        if animation is None:
            return

        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("anim.import_gif_title"),
            "",
            "GIF (*.gif)",
        )

        if not path:
            return

        folder = user_assets.ensure_animation_dir(
            self.model_id,
            self.current_id,
        )

        try:
            target = user_assets.copy_file(
                path,
                folder,
                os.path.basename(path),
            )
        except OSError as exc:
            QMessageBox.warning(
                self,
                tr("anim.import_gif_title"),
                tr("anim.copy_failed", error=exc),
            )
            return

        animation["type"] = "gif"
        animation["file"] = user_assets.to_relative(target)
        animation["frames"] = None

        self._apply_all()
        self._refresh_list(select_id=self.current_id)

    def import_png(self):
        animation = self._current_animation()
        if animation is None:
            return

        paths, _ = QFileDialog.getOpenFileNames(
            self,
            tr("anim.import_png_title"),
            "",
            "PNG (*.png)",
        )

        if not paths:
            return

        paths = sorted(paths)

        folder = user_assets.ensure_animation_dir(
            self.model_id,
            self.current_id,
        )

        frames = []

        for index, path in enumerate(paths):
            try:
                target = user_assets.copy_file(
                    path,
                    folder,
                    f"frame_{index:04d}.png",
                )
            except OSError as exc:
                QMessageBox.warning(
                    self,
                    tr("anim.import_png_title"),
                    tr(
                        "anim.copy_failed_path",
                        path=path,
                        error=exc,
                    ),
                )
                return
            frames.append(user_assets.to_relative(target))

        animation["type"] = "sequence"
        animation["frames"] = frames
        animation["file"] = None

        self._apply_all()
        self._refresh_list(select_id=self.current_id)

    def import_sheet(self):
        animation = self._current_animation()
        if animation is None:
            return

        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("anim.import_sheet_title"),
            "",
            "PNG (*.png)",
        )

        if not path:
            return

        model_animations = self.model.data.get("animations", {})
        if not isinstance(model_animations, dict):
            model_animations = {}

        existing_names = set(model_animations)
        existing_names.update(self.animations)
        existing_names.discard(self.current_id)

        try:
            dialog = SpriteSheetDialog(
                self,
                path,
                self.current_id,
                existing_names,
            )
        except ValueError as exc:
            QMessageBox.warning(
                self,
                tr("anim.import_sheet_title"),
                str(exc),
            )
            return

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        plans = dialog.slicing_plans()

        if not isinstance(plans, dict):
            return

        target_folders = []

        for output in plans.get("outputs", []):
            output_name = output.get("name")

            if not isinstance(output_name, str) or not output_name:
                QMessageBox.warning(
                    self,
                    tr("anim.import_sheet_title"),
                    tr("anim.invalid_output"),
                )
                return

            if (
                output_name != self.current_id
                and output_name in model_animations
            ):
                QMessageBox.warning(
                    self,
                    tr("anim.import_sheet_title"),
                    tr("anim.output_exists", name=output_name),
                )
                return

            folder = user_assets.ensure_animation_dir(
                self.model_id,
                output_name,
            )
            target_folders.append((output, output_name, folder))

        existing_frames = []

        for _output, output_name, folder in target_folders:
            if user_assets.scan_frames(folder):
                existing_frames.append(output_name)

        if existing_frames:
            answer = QMessageBox.question(
                self,
                tr("anim.import_sheet_title"),
                tr(
                    "anim.overwrite",
                    names=", ".join(existing_frames),
                ),
            )
            if answer != QMessageBox.StandardButton.Yes:
                return

        interval = animation.get("interval", 120)
        loop = animation.get("loop", True)

        try:
            interval = max(1, int(interval))
        except (TypeError, ValueError):
            interval = 120

        if not isinstance(loop, bool):
            loop = True

        first_name = None

        for output, output_name, folder in target_folders:
            try:
                targets = sprite_sheet.slice_cells(
                    path,
                    folder,
                    output.get("cells", []),
                    plans["frame_width"],
                    plans["frame_height"],
                    margin=plans.get("margin", 0),
                    spacing=plans.get("spacing", 0),
                )
            except (OSError, ValueError) as exc:
                QMessageBox.warning(
                    self,
                    tr("anim.import_sheet_title"),
                    tr(
                        "anim.slice_failed",
                        name=output_name,
                        error=exc,
                    ),
                )
                return

            if first_name is None:
                first_name = output_name

            self.animations[output_name] = {
                "type": "sequence",
                "frames": [
                    user_assets.to_relative(target)
                    for target in targets
                ],
                "interval": interval,
                "loop": loop,
            }

        self._apply_all()
        self._refresh_list(select_id=first_name)

    def scan_folder(self):
        animation = self._current_animation()
        if animation is None:
            return

        folder = user_assets.ensure_animation_dir(
            self.model_id,
            self.current_id,
        )

        frames = user_assets.scan_frames(folder)

        if not frames:
            QMessageBox.warning(
                self,
                tr("anim.scan_title"),
                tr("anim.no_frames_found", folder=folder),
            )
            return

        animation["type"] = "sequence"
        animation["frames"] = [
            user_assets.to_relative(frame) for frame in frames
        ]
        animation["file"] = None

        self._apply_all()
        self._refresh_list(select_id=self.current_id)

    def open_folder(self):
        if self.current_id is None:
            return

        folder = user_assets.ensure_animation_dir(
            self.model_id,
            self.current_id,
        )
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    # ==================================================
    # 预览
    # ==================================================

    def _reset_scrub(self):
        self.frame_slider.blockSignals(True)
        self.frame_slider.setRange(0, 0)
        self.frame_slider.setValue(0)
        self.frame_slider.blockSignals(False)
        self._update_scrub_label(0)

    def _start_preview(self):
        self._stop_preview()
        self.preview.set_frames([])
        self._reset_scrub()
        self.preview_button.setEnabled(False)

        if self.current_id is None:
            return

        data = self.model.get_animation(self.current_id)

        if data is None:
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
            print(
                "Failed to build animation preview:",
                type(exc).__name__,
                exc,
            )
            return

        frames = [frame for frame in frames if not frame.isNull()]

        if not frames:
            return

        interval = data.get("interval", 120)
        try:
            interval = max(40, int(interval))
        except (TypeError, ValueError):
            interval = 120

        self.preview.set_frames(frames, interval)
        self._refresh_preview_extras()

        self.frame_slider.blockSignals(True)
        self.frame_slider.setRange(0, max(0, len(frames) - 1))
        self.frame_slider.setValue(0)
        self.frame_slider.blockSignals(False)
        self._update_scrub_label(0)

        self._preview_playing = self.preview.play()
        self.preview_button.setEnabled(True)
        self.preview_button.setText(
            tr("anim.stop_preview")
            if self._preview_playing
            else tr("anim.play_preview")
        )

    def _refresh_preview_extras(self):
        effects_list, sounds = self._collect_extras()
        self.preview.set_extras(effects_list, sounds)

    def _on_preview_sound_toggled(self, checked):
        self.preview.set_sound_enabled(checked)

    # ==================================
    # 时间轴
    # ==================================

    def _on_scrub_start(self):
        self._scrubbing = True
        self.preview.pause()

    def _on_scrub_end(self):
        self._scrubbing = False
        self.preview.resume()

    def _on_scrub(self, value):
        if not self._scrubbing:
            return

        self.preview.seek(int(value))
        self._update_scrub_label(int(value))

    def _on_preview_frame_changed(self, index):
        self.frame_slider.blockSignals(True)
        self.frame_slider.setValue(int(index))
        self.frame_slider.blockSignals(False)
        self._update_scrub_label(int(index))

    def _update_scrub_label(self, index):
        count = self.preview.frame_count()

        if count <= 0:
            self.scrub_label.setText("0 / 0")
            return

        self.scrub_label.setText(f"{int(index) + 1} / {count}")

    def _frame_limit(self):
        return max(
            0,
            int(getattr(self, "_max_frame", animation_extras.MAX_FRAME)),
        )

    def _apply_frame_limits(self):
        """帧特效/帧音效的帧号不能超过当前动画的帧数。"""
        count = self.preview.frame_count()

        if count <= 0:
            return

        limit = count - 1

        if limit == self._max_frame:
            return

        self._max_frame = limit
        changed = False

        for table in (self.effect_table, self.sound_table):
            for row in range(table.rowCount()):
                spin = table.cellWidget(row, 0)

                if spin is None:
                    continue

                spin.blockSignals(True)
                spin.setRange(0, limit)

                if spin.value() > limit:
                    spin.setValue(limit)
                    changed = True

                spin.blockSignals(False)

        if changed:
            self._sync_extras()

    def _stop_preview(self):
        self.preview.stop()
        self._preview_playing = False
        self.preview_button.setText(tr("anim.play_preview"))

    def toggle_preview(self):
        if self._preview_playing:
            self._stop_preview()
        else:
            self._start_preview()

    # ==================================================
    # 关闭
    # ==================================================

    def accept(self):
        self._stop_preview()
        self._save_size()
        super().accept()

    def reject(self):
        self._stop_preview()
        self._save_size()
        super().reject()

    def closeEvent(self, event):
        self._stop_preview()
        self._save_size()
        super().closeEvent(event)
