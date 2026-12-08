"""系统托盘：显示 / 隐藏桌宠、打开设置与退出。"""

from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

from config.i18n import tr
from ui.app_icon import app_icon


class PetTray(QSystemTrayIcon):
    def __init__(self, pet):
        super().__init__(app_icon(), pet)

        self.pet = pet
        self.setToolTip(tr("tray.tooltip"))

        self.menu = QMenu()

        self.show_action = self.menu.addAction(tr("tray.show"))
        self.show_action.triggered.connect(
            lambda checked=False: self.show_pet()
        )

        self.hide_action = self.menu.addAction(tr("tray.hide"))
        self.hide_action.triggered.connect(
            lambda checked=False: self.hide_pet()
        )

        self.menu.addSeparator()

        self.appearance_action = self.menu.addAction(tr("tray.appearance"))
        self.appearance_action.triggered.connect(self.open_appearance)

        self.data_action = self.menu.addAction(tr("tray.data_folder"))
        self.data_action.triggered.connect(self.open_data_folder)

        self.menu.addSeparator()

        self.quit_action = self.menu.addAction(tr("tray.exit"))
        self.quit_action.triggered.connect(self.quit_app)

        self.setContextMenu(self.menu)
        self.activated.connect(self._on_activated)

        self.refresh_actions()

    # ==================================
    # 动作
    # ==================================

    def show_pet(self):
        try:
            self.pet.show()
            self.pet.raise_()
            self.pet.activateWindow()
        except Exception as exc:
            print("Failed to show pet from tray:", exc)

        self.refresh_actions()

    def hide_pet(self):
        try:
            self.pet.hide()
        except Exception as exc:
            print("Failed to hide pet from tray:", exc)

        self.refresh_actions()

    def toggle_pet(self):
        if self.pet.isVisible():
            self.hide_pet()
        else:
            self.show_pet()

    def open_appearance(self):
        controller = getattr(self.pet, "menu_controller", None)

        if controller is not None:
            controller.open_appearance()

    def open_data_folder(self):
        controller = getattr(self.pet, "menu_controller", None)

        if controller is not None:
            controller.open_data_folder()

    def quit_app(self):
        try:
            self.hide()
        except Exception:
            pass

        try:
            self.pet.shutdown()
        except Exception as exc:
            print("Failed to quit from tray:", exc)

    def refresh_actions(self):
        visible = self.pet.isVisible()

        self.show_action.setEnabled(not visible)
        self.hide_action.setEnabled(visible)

    def notify(self, title, message):
        try:
            self.showMessage(str(title), str(message))
        except Exception:
            pass

    # ==================================
    # 事件
    # ==================================

    def _on_activated(self, reason):
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.toggle_pet()


def create_tray(pet):
    """系统支持托盘时返回 PetTray，否则 None。"""
    try:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return None
    except Exception:
        return None

    tray = PetTray(pet)
    tray.show()

    return tray
