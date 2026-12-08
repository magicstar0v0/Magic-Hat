import os

from PyQt6.QtGui import QActionGroup, QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QMessageBox,
    QMenu,
)

from config import i18n
from config.i18n import tr
from menu.action_dialog import ActionDialog
from menu import model_report
from menu.proactive_menu import format_entry as format_proactive
from status.status_window import StatusWindow
from ui import icons, theme


class MenuController:
    """负责桌宠右键菜单、鼠标动作绑定和菜单动作管理。"""

    def __init__(
        self,
        pet,
        action_controller,
        status,
        model_controller,
        model_switcher,
        action_config,
    ):
        self.pet = pet
        self.action_controller = action_controller
        self.status = status

        # 模型系统
        self.model_controller = model_controller
        self.model_switcher = model_switcher

        # 用户侧动作配置
        self.action_config = action_config

        # 状态窗口
        self.status_window = StatusWindow(status)

    # =================================
    # 动作库与绑定
    # =================================

    def model_id(self):
        info = getattr(self.pet, "model_info", None)
        return info.id if info is not None else ""

    def action_library(self):
        """返回按 id -> 显示名排列的动作库，click 永远在第一位。"""
        model = getattr(self.pet, "model", None)
        getter = getattr(model, "get_actions", None)

        actions = getter() if callable(getter) else {}
        if not isinstance(actions, dict):
            actions = {}

        label_getter = getattr(model, "get_action_label", None)
        kind_getter = getattr(model, "get_action_kind", None)
        labels = {}

        for action_id in actions:
            # proactive 动作只能由触发器执行，不出现在菜单/左右键绑定里。
            if action_id != "click" and callable(kind_getter):
                try:
                    if kind_getter(action_id) != "click":
                        continue
                except Exception:
                    pass

            label = (
                label_getter(action_id)
                if callable(label_getter)
                else action_id
            )
            labels[action_id] = (
                str(label) if label else str(action_id)
            )

        ordered = {"click": labels.pop("click", "Click")}
        for action_id, label in labels.items():
            ordered[action_id] = label

        return ordered

    def resolved_config(self, library=None):
        """返回 (动作库, 左键动作, 右键动作, 菜单动作)。"""
        library = library or self.action_library()
        action_ids = list(library)

        saved = self.action_config.get_model(self.model_id())
        bindings = saved.get("bindings")
        if not isinstance(bindings, dict):
            bindings = {}

        left = bindings.get("left")
        if left not in action_ids:
            left = "click"

        right = bindings.get("right")
        if right not in action_ids:
            right = "click"

        raw_menu = saved.get("menu")

        if isinstance(raw_menu, list):
            menu_actions = []
            for action_id in raw_menu:
                if (
                    isinstance(action_id, str)
                    and action_id in action_ids
                    and action_id not in menu_actions
                ):
                    menu_actions.append(action_id)
        else:
            # 没有保存过菜单时，默认展示全部动作。
            menu_actions = action_ids

        menu_actions = ["click"] + [
            action_id
            for action_id in menu_actions
            if action_id != "click"
        ]

        return library, left, right, menu_actions

    def binding_for(self, button):
        _, left, right, _ = self.resolved_config()
        return left if button == "left" else right

    def set_binding(self, button, action_id, library=None):
        library = library or self.action_library()

        if action_id not in library:
            return False

        return self.action_config.set_binding(
            self.model_id(),
            button,
            action_id,
        )

    # =================================
    # 显示右键菜单
    # =================================

    def show(self, pos):
        # 每次打开菜单都重新扫一遍根目录的 .lang，用户丢进去就能看到。
        try:
            i18n.refresh()
        except Exception as exc:
            print("Failed to refresh languages:", exc)

        library, left, right, menu_actions = self.resolved_config()

        menu = QMenu(self.pet)

        # -----------------------------
        # 固定动作：Click 永远在第一位
        # -----------------------------

        click_action = menu.addAction(library.get("click", "Click"))
        click_action.setIcon(icons.icon("dot"))
        click_action.triggered.connect(
            lambda checked=False: self.execute_action("click")
        )

        # -----------------------------
        # 用户添加到菜单的动作
        # -----------------------------

        for action_id in menu_actions:
            if action_id == "click":
                continue

            action = menu.addAction(
                library.get(action_id, action_id)
            )
            action.setIcon(icons.icon("dot"))
            action.triggered.connect(
                lambda checked=False, a=action_id:
                self.execute_action(a)
            )

        menu.addSeparator()

        # -----------------------------
        # 状态
        # -----------------------------

        status_action = menu.addAction(tr("menu.status"))
        status_action.setIcon(icons.icon("status"))
        status_action.triggered.connect(
            lambda checked=False: self.status_window.show()
        )

        # -----------------------------
        # 模型（切换 + 管理，导出/导入在管理窗口里）
        # -----------------------------

        models_menu = menu.addMenu(tr("menu.models"))
        models_menu.setIcon(icons.icon("models"))

        switch_menu = models_menu.addMenu(tr("menu.switch_model"))
        switch_menu.setIcon(icons.icon("refresh"))
        self._build_model_menu(switch_menu)

        models_menu.addSeparator()

        manage_models_action = models_menu.addAction(
            tr("menu.manage_models")
        )
        manage_models_action.setIcon(icons.icon("grid"))
        manage_models_action.triggered.connect(
            lambda checked=False: self.open_model_manager()
        )

        models_menu.addSeparator()

        # 校验结果：有配置问题时在入口上显示数量，点开看明细。
        issues = model_report.collect_issues(
            self.pet,
            self.action_config,
        )
        check_action = models_menu.addAction(
            model_report.menu_text(issues)
        )
        check_action.setIcon(icons.icon("check"))
        check_action.triggered.connect(
            lambda checked=False: self.show_model_check()
        )

        # -----------------------------
        # 动作设定
        # -----------------------------

        actions_menu = menu.addMenu(tr("menu.actions"))
        actions_menu.setIcon(icons.icon("actions"))

        editor_action = actions_menu.addAction(
            tr("menu.action_editor")
        )
        editor_action.setIcon(icons.icon("sliders"))
        editor_action.triggered.connect(
            lambda checked=False: self.open_action_editor()
        )

        actions_menu.addSeparator()

        left_menu = actions_menu.addMenu(tr("menu.left_click"))
        left_menu.setIcon(icons.icon("arrow_left"))
        self._build_binding_menu(left_menu, library, left, "left")

        right_menu = actions_menu.addMenu(tr("menu.right_click"))
        right_menu.setIcon(icons.icon("arrow_right"))
        self._build_binding_menu(right_menu, library, right, "right")

        actions_menu.addSeparator()

        manage_action = actions_menu.addAction(
            tr("menu.manage_actions")
        )
        manage_action.setIcon(icons.icon("plus"))
        manage_action.triggered.connect(
            lambda checked=False:
            self.manage_actions(library, menu_actions)
        )

        actions_menu.addSeparator()

        proactive_menu = actions_menu.addMenu(tr("menu.proactive"))
        proactive_menu.setIcon(icons.icon("sparkles"))
        self._build_proactive_menu(proactive_menu)

        # -----------------------------
        # 工具（外观 / 自启 / 设置备份 / 语言 / 数据目录 / 关于）
        # -----------------------------

        tools_menu = menu.addMenu(tr("menu.tools"))
        tools_menu.setIcon(icons.icon("tools"))

        language_menu = tools_menu.addMenu(tr("menu.language"))
        language_menu.setIcon(icons.icon("globe"))
        language_group = QActionGroup(language_menu)
        language_group.setExclusive(True)

        for code, name in i18n.available_languages():
            entry = language_menu.addAction(name)
            entry.setCheckable(True)
            entry.setChecked(i18n.current_language() == code)
            language_group.addAction(entry)
            entry.triggered.connect(
                lambda checked=False, c=code: self.set_language(c)
            )

        appearance_action = tools_menu.addAction(tr("menu.appearance"))
        appearance_action.setIcon(icons.icon("palette"))
        appearance_action.triggered.connect(
            lambda checked=False: self.open_appearance()
        )

        # 开机自启：Windows 注册表 HKCU Run。
        autostart_action = tools_menu.addAction(tr("menu.autostart"))
        autostart_action.setCheckable(True)

        try:
            from core import autostart

            autostart_action.setChecked(autostart.is_enabled())

            if not autostart.available():
                autostart_action.setEnabled(False)

        except Exception as exc:
            print("Failed to read autostart state:", exc)
            autostart_action.setEnabled(False)

        autostart_action.toggled.connect(self.set_autostart)

        gravity_action = tools_menu.addAction(tr("menu.gravity"))
        gravity_action.setCheckable(True)
        gravity_action.setChecked(self._gravity_enabled())
        gravity_action.toggled.connect(self.set_gravity)

        tools_menu.addSeparator()

        settings_menu = tools_menu.addMenu(tr("menu.settings_backup"))
        settings_menu.setIcon(icons.icon("gear"))

        export_settings_action = settings_menu.addAction(
            tr("menu.settings_export")
        )
        export_settings_action.setIcon(icons.icon("download"))
        export_settings_action.triggered.connect(
            lambda checked=False: self.export_settings()
        )

        import_settings_action = settings_menu.addAction(
            tr("menu.settings_import")
        )
        import_settings_action.setIcon(icons.icon("upload"))
        import_settings_action.triggered.connect(
            lambda checked=False: self.import_settings()
        )

        settings_menu.addSeparator()

        reset_settings_action = settings_menu.addAction(
            tr("menu.settings_reset")
        )
        reset_settings_action.setIcon(icons.icon("refresh"))
        reset_settings_action.triggered.connect(
            lambda checked=False: self.reset_settings()
        )

        tools_menu.addSeparator()

        data_action = tools_menu.addAction(tr("menu.data_folder"))
        data_action.setIcon(icons.icon("folder"))
        data_action.triggered.connect(
            lambda checked=False: self.open_data_folder()
        )

        about_action = tools_menu.addAction(tr("menu.about"))
        about_action.setIcon(icons.icon("info"))
        about_action.triggered.connect(
            lambda checked=False: self.show_about()
        )

        tools_menu.addSeparator()

        uninstall_action = tools_menu.addAction(tr("menu.uninstall"))
        uninstall_action.setIcon(
            icons.icon("trash", theme.colors()["danger"])
        )
        uninstall_action.triggered.connect(
            lambda checked=False: self.uninstall_data()
        )

        menu.addSeparator()

        # -----------------------------
        # 退出
        # -----------------------------

        quit_action = menu.addAction(tr("menu.exit"))
        quit_action.setIcon(icons.icon("exit"))
        quit_action.triggered.connect(
            lambda checked=False: self.pet.shutdown()
        )

        menu.exec(pos)

    def open_appearance(self):
        try:
            from ui.appearance_dialog import open_appearance_dialog

            return open_appearance_dialog(self.pet)

        except Exception as exc:
            print(
                "Failed to open appearance dialog:",
                type(exc).__name__,
                exc,
            )
            return None

    def set_language(self, code):
        """切换语言并记住选择；菜单下次打开就是新语言。"""
        applied = i18n.set_language(code)

        try:
            self.pet.user_config.set("language", applied)
        except Exception as exc:
            print("Failed to save language:", exc)

        print("Language:", applied)
        return applied

    def open_data_folder(self):
        try:
            from menu.welcome_dialog import open_data_folder

            return open_data_folder()

        except Exception as exc:
            print(
                "Failed to open data folder:",
                type(exc).__name__,
                exc,
            )
            return False

    # =================================
    # 自启 / 重力 / 设置备份 / 关于
    # =================================

    def _gravity_enabled(self):
        try:
            return bool(
                self.pet.user_config.get("drop_to_bottom", True)
            )
        except Exception:
            return True

    def set_gravity(self, enabled):
        try:
            self.pet.user_config.set(
                "drop_to_bottom",
                bool(enabled),
            )
        except Exception as exc:
            print("Failed to save gravity setting:", exc)

    def set_autostart(self, enabled):
        try:
            from core import autostart

            ok = autostart.apply(bool(enabled))
        except Exception as exc:
            print("Failed to apply autostart:", exc)
            ok = False

        try:
            self.pet.user_config.set("auto_start", bool(enabled))
        except Exception as exc:
            print("Failed to save autostart setting:", exc)

        if not ok:
            QMessageBox.warning(
                self.pet,
                tr("menu.autostart"),
                tr("autostart.failed"),
            )

        return ok

    def export_settings(self):
        from menu.settings_backup import export_settings

        try:
            path = export_settings()
        except Exception as exc:
            QMessageBox.warning(
                self.pet,
                tr("settings.title"),
                tr("settings.failed", error=exc),
            )
            return None

        box = QMessageBox(self.pet)
        box.setWindowTitle(tr("settings.title"))
        box.setText(tr("settings.export_done", path=path))

        open_button = box.addButton(
            tr("export.open_folder"),
            QMessageBox.ButtonRole.AcceptRole,
        )
        box.addButton(
            tr("common.close"),
            QMessageBox.ButtonRole.RejectRole,
        )
        box.exec()

        if box.clickedButton() is open_button:
            self.open_folder(os.path.dirname(path))

        return path

    def import_settings(self):
        from PyQt6.QtWidgets import QFileDialog

        from menu.settings_backup import import_settings

        path, _ = QFileDialog.getOpenFileName(
            self.pet,
            tr("settings.import_title"),
            "",
            tr("settings.filter"),
        )

        if not path:
            return None

        if not self.ask(
            tr("settings.import_title"),
            tr("settings.import_confirm"),
        ):
            return None

        status, message = import_settings(path)

        if status != "ok":
            QMessageBox.warning(
                self.pet,
                tr("settings.title"),
                str(message),
            )
            return None

        self._offer_restart(message)
        return status

    def reset_settings(self):
        if not self.ask(
            tr("settings.reset_title"),
            tr("settings.reset_confirm"),
        ):
            return None

        from menu.settings_backup import reset_settings

        status, message = reset_settings()

        if status != "ok":
            QMessageBox.warning(
                self.pet,
                tr("settings.title"),
                str(message),
            )
            return None

        self._offer_restart(message)
        return status

    def _offer_restart(self, message):
        box = QMessageBox(self.pet)
        box.setWindowTitle(tr("settings.title"))
        box.setText(
            str(message)
            + "\n\n"
            + tr("settings.restart_question")
        )

        restart_button = box.addButton(
            tr("settings.restart_now"),
            QMessageBox.ButtonRole.AcceptRole,
        )
        box.addButton(
            tr("settings.later"),
            QMessageBox.ButtonRole.RejectRole,
        )
        box.exec()

        if box.clickedButton() is restart_button:
            from menu.settings_backup import restart_app

            if restart_app():
                self.pet.shutdown()

    def show_about(self):
        from core import version
        from core.logging_setup import log_path
        from core.paths import APP_DIR

        QMessageBox.information(
            self.pet,
            tr("about.title"),
            tr(
                "about.text",
                name=version.APP_NAME,
                version=version.VERSION,
                data=APP_DIR,
                log=log_path(),
            ),
        )

    def uninstall_data(self):
        """删除所有产品数据（不删除程序本身），然后退出。"""
        from menu.uninstall_dialog import UninstallDialog

        dialog = UninstallDialog(self.pet)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        dialog.deleteLater()

        if not accepted:
            return None

        removed, failed, scheduled = self.pet.uninstall_and_exit()

        from core import uninstall

        message = uninstall.summary(removed, failed, scheduled)

        QMessageBox.information(
            self.pet,
            tr("uninstall.title"),
            message + "\n\n" + tr("uninstall.finished"),
        )

        QApplication.quit()

        return message

    # =================================
    # 模型管理 / 导出
    # =================================

    def open_model_manager(self):
        try:
            from menu.model_manager_dialog import ModelManagerDialog

            dialog = ModelManagerDialog(self.pet, self.action_config)
            dialog.exec()
            dialog.deleteLater()
            return True

        except Exception as exc:
            print(
                "Failed to open model manager:",
                type(exc).__name__,
                exc,
            )
            return False

    def export_current_model(self):
        return self.export_model(getattr(self.pet, "model_info", None))

    def export_model(self, model_info=None):
        from menu.export_package import export_model_package

        try:
            zip_path, message = export_model_package(
                model_info,
                self.action_config,
            )
        except Exception as exc:
            zip_path, message = None, tr("export.failed", error=exc)

        if zip_path is None:
            QMessageBox.warning(
                self.pet,
                tr("export.title"),
                str(message),
            )
            return None

        box = QMessageBox(self.pet)
        box.setWindowTitle(tr("export.title"))
        box.setText(str(message))
        open_button = box.addButton(
            tr("export.open_folder"),
            QMessageBox.ButtonRole.AcceptRole,
        )
        box.addButton(
            tr("common.close"),
            QMessageBox.ButtonRole.RejectRole,
        )
        box.exec()

        if box.clickedButton() is open_button:
            self.open_folder(os.path.dirname(zip_path))

        return zip_path

    @staticmethod
    def open_folder(directory):
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QDesktopServices

        if not directory:
            return False

        return QDesktopServices.openUrl(QUrl.fromLocalFile(directory))

    def ask(self, title, text):
        """带本地化按钮的确认框。"""
        box = QMessageBox(self.pet)
        box.setWindowTitle(str(title))
        box.setText(str(text))
        box.setIcon(QMessageBox.Icon.Question)

        yes_button = box.addButton(
            tr("common.yes"),
            QMessageBox.ButtonRole.YesRole,
        )
        box.addButton(
            tr("common.no"),
            QMessageBox.ButtonRole.NoRole,
        )

        box.exec()

        return box.clickedButton() is yes_button

    def import_model_package(self):
        from PyQt6.QtWidgets import QFileDialog

        from menu.import_package import import_model_package

        path, _ = QFileDialog.getOpenFileName(
            self.pet,
            tr("import.title"),
            "",
            tr("import.filter"),
        )

        if not path:
            return None

        status, model_id, message = import_model_package(path)

        if status == "exists":
            if not self.ask(tr("import.title"), message):
                return None

            status, model_id, message = import_model_package(
                path,
                replace=True,
            )

        if status != "ok":
            QMessageBox.warning(
                self.pet,
                tr("import.title"),
                str(message),
            )
            return None

        if self.model_controller is not None:
            try:
                self.model_controller.rescan()
            except Exception as exc:
                print("Failed to rescan models:", exc)

        if self.ask(
            tr("import.title"),
            message + "\n\n" + tr("import.switch_question"),
        ):
            self.switch_model(model_id)

        return model_id

    # =================================
    # 子菜单
    # =================================

    def _build_binding_menu(
            self,
            submenu,
            library,
            current_action,
            button,
    ):
        group = QActionGroup(submenu)
        group.setExclusive(True)

        for action_id, label in library.items():
            action = submenu.addAction(label)
            action.setCheckable(True)
            action.setChecked(action_id == current_action)
            group.addAction(action)
            action.triggered.connect(
                lambda checked=False, a=action_id:
                self.set_binding(button, a, library)
            )

    def _build_model_menu(self, model_menu):
        models = self.model_controller.get_models()

        current_id = None
        if self.pet.model_info:
            current_id = self.pet.model_info.id

        for model in models:
            action = model_menu.addAction(str(model.name))

            preview = model.get_preview_path()
            if preview:
                action.setIcon(QIcon(preview))

            if (
                current_id
                and str(model.id).lower() == str(current_id).lower()
            ):
                action.setText("✓ " + str(model.name))
                action.setEnabled(False)
            else:
                action.triggered.connect(
                    lambda checked=False, m=model:
                    self.switch_model(m.id)
                )

    def _build_proactive_menu(self, submenu):
        """列出 proactive 动作及其冷却状态；只展示，不绑定。"""
        controller = getattr(self.pet, "controller", None)
        getter = getattr(controller, "proactive_status", None)

        entries = []

        if callable(getter):
            try:
                entries = getter() or []
            except Exception as exc:
                print(
                    "Failed to read proactive status:",
                    type(exc).__name__,
                    exc,
                )
                entries = []

        if not entries:
            empty = submenu.addAction(tr("proactive.none"))
            empty.setEnabled(False)
            return

        from menu.proactive_menu import blocker_text, format_remaining

        submenu.setToolTipsVisible(True)

        for entry in entries:
            action = submenu.addAction(format_proactive(entry))
            action.setEnabled(False)

            try:
                cooldown = format_remaining(
                    entry.get("cooldown", 0)
                )
            except Exception:
                cooldown = "?"

            tooltip = tr("proactive.cooldown_tip", cooldown=cooldown)
            waiting = blocker_text(entry)

            if waiting:
                tooltip += "\n" + waiting

            action.setToolTip(tooltip)

    # =================================
    # 动作编辑器
    # =================================

    def open_action_editor(self):
        if self.pet.model is None or self.pet.model_info is None:
            print("No model is active; cannot edit actions.")
            return

        try:
            from menu.action_editor import ActionEditorDialog

            dialog = ActionEditorDialog(
                self.pet,
                self.action_config,
            )
            dialog.exec()

            exported = getattr(dialog, "exported", False)
            dialog.deleteLater()

        except Exception as exc:
            print(
                "Failed to open action editor:",
                type(exc).__name__,
                exc,
            )
            return

        if exported:
            self.pet.reload_current_model()

    # =================================
    # 模型校验结果
    # =================================

    def show_model_check(self):
        try:
            from menu.model_check_dialog import open_model_check

            return open_model_check(
                self.pet,
                self.action_config,
                parent=self.pet,
            )

        except Exception as exc:
            print(
                "Failed to open model check:",
                type(exc).__name__,
                exc,
            )
            return None

    # =================================
    # 动作菜单管理
    # =================================

    def manage_actions(self, library, current_menu):
        dialog = ActionDialog(
            self.pet,
            library,
            current_menu,
            lambda actions: self.action_config.set_menu(
                self.model_id(),
                actions,
            ),
        )
        dialog.exec()

    # =================================
    # 执行动作
    # =================================

    def execute_action(self, action_name):
        if self.action_controller is None:
            print("ActionController is not available.")
            return

        result = self.action_controller.execute(action_name)

        print(
            "Menu action:",
            action_name,
            "result:",
            result,
        )

    # =================================
    # 切换模型
    # =================================

    def switch_model(self, model_id):
        print("Menu switch:", model_id)

        self.model_switcher.switch(model_id)
