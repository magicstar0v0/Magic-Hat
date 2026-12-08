import sys


from PyQt6.QtWidgets import (
    QApplication,
    QWidget,
    QLabel
)

from PyQt6.QtCore import Qt, QTimer

from controller.model_controller import ModelController


from core.pet_state import PetState


from core.migration import ensure_user_data


from core import window_position


from menu.menu_controller import MenuController


from status.pet_status import PetStatus


from config.action_config import ActionConfig

from config.user_assets import resolve_animation as resolve_user_animation

from config.user_config import UserConfig


from model.model_select_window import ModelSelectWindow

from model.model_runtime import ModelRuntime

from model.model_switcher import ModelSwitcher

class PetWindow(QWidget):


    def __init__(self):

        super().__init__()

        # 先把用户数据目录准备好（首次运行会把旧 config/models 搬过去）。
        try:

            ensure_user_data()

        except Exception as exc:

            print("Failed to prepare user data:", exc)

        # ==================================================
        # 窗口设置
        # ==================================================

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Tool |
            Qt.WindowType.WindowStaysOnTopHint
        )


        self.setAttribute(
            Qt.WidgetAttribute.WA_TranslucentBackground
        )



        # ==================================================
        # 显示层
        # ==================================================

        self.label = QLabel(
            self
        )


        self.label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents
        )



        # ==================================================
        # 拖拽
        # ==================================================

        self.dragging = False

        self.press_pos = None

        self.drag_threshold = 5

        self.drag_position = None

        # 右键：短按执行绑定的动作，长按后再松开打开菜单。
        self._right_pressed = False

        self._right_press_pos = None

        self._right_long_press = False

        self._right_moved = False

        self._right_timer = QTimer(self)
        self._right_timer.setSingleShot(True)
        self._right_timer.setInterval(400)
        self._right_timer.timeout.connect(self._on_right_hold)

        # 长按提示：转圈的小 logo，松手才真正打开菜单。
        self._press_spinner = None

        # 拖拽反应 / 重力下坠
        self._falling = False
        self._fall_velocity = 0.0
        self._fall_timer = QTimer(self)
        self._fall_timer.setInterval(16)
        self._fall_timer.timeout.connect(self._update_fall)



        # ==================================================
        # 系统配置
        # ==================================================

        self.model_controller = ModelController()
        self.model_switcher = ModelSwitcher(

            self,

            self.model_controller

        )
        self.user_config = UserConfig()

        # 语言包：记住上次的选择；没选过就用英文。
        try:

            from config import i18n

            i18n.set_language(
                self.user_config.get(
                    "language",
                    i18n.DEFAULT_LANGUAGE,
                )
            )

        except Exception as exc:

            print("Failed to load language:", exc)

        # 主题与强调色（用户可在「工具 → 外观」里改）。
        try:

            from ui import theme

            theme.ensure_applied(
                QApplication.instance(),
                self.user_config,
            )

        except Exception as exc:

            print(
                "Failed to apply theme:",
                type(exc).__name__,
                exc,
            )

        # 用户自定义粒子形状（专业模式里写 Python 绘制函数）。
        try:

            from config import user_shapes

            user_shapes.install()

        except Exception as exc:

            print(
                "Failed to load custom particle shapes:",
                type(exc).__name__,
                exc,
            )

        self.action_config = ActionConfig()



        # 当前对象

        self.model = None

        self.model_info = None

        self.status = None

        self.controller = None

        self.action_controller = None

        self.menu_controller = None


        self.runtime = None

        self.selector = None

        self.tray = None

        self._shutting_down = False

        self._uninstalling = False

        self._mask_key = None

        # 初始化模型

        self.initialize_model()
        
    # ==================================================
    # 模型初始化
    # ==================================================

    def initialize_model(self):

        model_id = self.user_config.get(
            "current_model"
        )

        if not model_id:

            self.show_model_select()

            return

        model = self.model_controller.load_model(
            model_id
        )

        if model is None:

            print("Saved model missing:", model_id)

            self.user_config.set(
                "current_model",
                None
            )

            self.show_model_select(
                error=self._startup_text(
                    "startup.model_load_failed",
                    id=model_id,
                )
            )

            return

        info = self.model_controller.get_info()

        if info is None:

            self.user_config.set(
                "current_model",
                None
            )

            self.show_model_select(
                error=self._startup_text("startup.model_info_missing")
            )

            return

        try:

            self.init_pet(
                model,
                info
            )

        except Exception as exc:

            self.handle_start_failure(model_id, exc)

    # ==================================================
    # 启动失败兜底
    # ==================================================

    def handle_start_failure(self, model_id, exc):

        print(
            f"Failed to start model '{model_id}': "
            f"{type(exc).__name__}: {exc}"
        )

        if self.runtime is not None:

            try:

                self.runtime.shutdown()

            except Exception as cleanup_exc:

                print("Failed to clean up runtime:", cleanup_exc)

        self.runtime = None
        self.model = None
        self.model_info = None
        self.status = None
        self.controller = None
        self.action_controller = None
        self.menu_controller = None

        # 关键：清掉坏模型记录，否则下次启动会继续崩在同一条路径上。
        self.user_config.set(
            "current_model",
            None
        )

        self.show_model_select(
            error=self._startup_text(
                "startup.model_start_failed",
                id=model_id,
                error=exc,
            )
        )

    @staticmethod
    def _startup_text(key, **kwargs):
        """启动失败提示：语言已经加载，但这里用惰性导入避免早期依赖。"""
        try:

            from config.i18n import tr

            return tr(key, **kwargs)

        except Exception:

            return str(key)

    # ==================================================
    # 重新加载当前模型
    # ==================================================

    def reload_current_model(self):

        info = self.model_info

        if info is None:

            return False

        try:

            model = self.model_controller.load_model(info.id)

            if model is None:

                raise RuntimeError("模型配置无法加载")

            self.init_pet(model, info)

        except Exception as exc:

            self.handle_start_failure(info.id, exc)

            return False

        self.show()

        return True

    # ==================================================
    # 创建宠物系统
    # ==================================================

    def init_pet(
            self,
            model,
            model_info
    ):

        # 正常情况下切换模型会先关闭旧运行时；这里再兜一层，
        # 避免直接调用 init_pet 时出现两个运行时同时跑。
        if (
            self.runtime is not None
            and not getattr(self.runtime, "closed", True)
        ):

            try:

                self.runtime.shutdown()

            except Exception as exc:

                print("Failed to stop previous runtime:", exc)

        self.runtime = None

        if self.menu_controller:

            if self.menu_controller.status_window:

                self.menu_controller.status_window.close()

        self.model = model

        self.model_info = model_info

        # 把用户层自定义动作/动画挂到本次加载的模型上。
        try:

            user_animations = {}

            for name, animation in self.action_config.get_user_animations(
                model_info.id
            ).items():

                resolved = resolve_user_animation(animation)

                if resolved is not None:

                    user_animations[name] = resolved

                else:

                    print(
                        "Skip invalid user animation:",
                        name,
                    )

            set_animation = getattr(
                model,
                "set_user_animations",
                None,
            )

            if callable(set_animation):

                set_animation(user_animations)

        except Exception as exc:

            print("Failed to apply user animations:", exc)

        setter = getattr(model, "set_user_actions", None)

        if callable(setter):

            try:

                setter(
                    self.action_config.get_user_actions(
                        model_info.id
                    )
                )

            except Exception as exc:

                print("Failed to apply user actions:", exc)

        runtime = ModelRuntime(
            self,
            model_info,
            model
        )

        self.runtime = runtime

        runtime.start()

        # 兼容旧代码

        self.status = runtime.status

        self.controller = runtime.pet_controller

        self.action_controller = runtime.action_controller

        self.menu_controller = MenuController(
            self,
            self.action_controller,
            self.status,
            self.model_controller,
            self.model_switcher,
            self.action_config
        )

        runtime.animation_manager.add_frame_callback(
            self.on_animation_frame
        )

        self._setup_tray()

        self.resize_pet()

    # ==================================================
    # 模型选择
    # ==================================================

    def show_model_select(self, error=None):

        if self.selector is not None:

            try:

                self.selector._selected = True
                self.selector.close()

            except Exception as exc:

                print("Failed to close old selector:", exc)

            self.selector = None

        models = self.model_controller.get_models()

        self.selector = ModelSelectWindow(
            models,
            self.on_model_selected,
            error=error,
            on_cancel=self.on_model_select_cancelled,
            controller=self.model_controller,
        )

        self.selector.show()

    def on_model_select_cancelled(self):

        # 没有可用模型时，用户关掉选择窗口就退出，
        # 避免留下一个没有窗口、也没有托盘图标的进程。
        if self.model is None:

            self.shutdown()

    def on_model_selected(self, model_info):

        try:

            model = self.model_controller.load_model(model_info.id)

            if model is None:

                raise RuntimeError("模型配置无法加载")

            self.init_pet(model, model_info)

        except Exception as exc:

            self.handle_start_failure(model_info.id, exc)

            return

        self.user_config.set("current_model", model_info.id)
        self.user_config.set("first_start", False)

        # 首次从选择窗口启动时，主窗口还没显示过；
        # 先按新模型尺寸重新定位，再显示。
        self.restore_position()

        self.show()

        self._schedule_welcome_guide()





    # ==================================================
    # 首次启动向导
    # ==================================================

    def _schedule_welcome_guide(self):
        # 等宠物窗口先出现，再弹引导，避免看起来像启动被卡住。
        QTimer.singleShot(400, self._show_welcome_guide)

    def _show_welcome_guide(self):
        try:
            from menu.welcome_dialog import maybe_show_guide

            maybe_show_guide(self)

        except Exception as exc:
            print(
                "Failed to show welcome guide:",
                type(exc).__name__,
                exc,
            )

    # ==================================================
    # Action结束
    # ==================================================

    def on_action_finished(
            self,
            action=None
    ):


        print(
            "Action finished:",
            action
        )



        if self.controller:


            self.controller.interrupt_behavior()


            self.controller.change_state(
                PetState.IDLE
            )





    # ==================================================
    # 右键菜单
    # ==================================================

    def contextMenuEvent(
            self,
            event
    ):

        # 右键菜单由鼠标短按/长按逻辑自己管理。
        # Windows 在右键时还会送来 QContextMenuEvent，这里直接吃掉，
        # 否则会在短按动作之外又弹一次菜单。
        event.accept()

    # ==================================================
    # 鼠标
    # ==================================================

    def mousePressEvent(
            self,
            event
    ):

        button = event.button()

        self._record_interaction()

        global_pos = (
            event.globalPosition()
            .toPoint()
        )

        if button == Qt.MouseButton.LeftButton:

            self.press_pos = global_pos

            self.drag_position = (
                global_pos
                -
                self.frameGeometry().topLeft()
            )

            self.dragging = False

            self._stop_fall()

            # 按住/拖动期间停止自主行为，避免移动定时器和拖拽互相抢位置。
            if self.controller is not None:

                try:

                    self.controller.interrupt_behavior()

                except Exception as exc:

                    print("Failed to interrupt behavior:", exc)

            return

        if button == Qt.MouseButton.RightButton:

            if self._right_pressed:

                return

            self._right_pressed = True
            self._right_press_pos = global_pos
            self._right_long_press = False
            self._right_moved = False

            if self.controller is not None:

                try:

                    self.controller.interrupt_behavior()

                except Exception as exc:

                    print("Failed to interrupt behavior:", exc)

            # 计时到 400ms 只做标记；真正打开菜单位于松开手时。
            self._right_timer.start()

            # 按住超过 120ms 才显示转圈，避免短按动作闪一下。
            self._schedule_hold_spinner()

    def mouseMoveEvent(
            self,
            event
    ):

        current = (
            event.globalPosition()
            .toPoint()
        )

        if (
            self._right_pressed
            and self._right_press_pos is not None
        ):

            distance = (
                current
                -
                self._right_press_pos
            ).manhattanLength()

            if distance >= self.drag_threshold:

                self._right_moved = True
                self._right_timer.stop()
                self._hide_hold_spinner()

        if self.press_pos is None:

            return

        distance = (
            current
            -
            self.press_pos
        ).manhattanLength()

        if distance >= self.drag_threshold:

            if not self.dragging:

                # 真正开始拖：切到 drag 动画（模型有的话）。
                self._play_drag_animation()

            self.dragging = True

            new_pos = current - self.drag_position

            screen = QApplication.screenAt(current) or self.screen()

            if screen is not None:

                geo = screen.availableGeometry()

                x = max(
                    geo.left(),
                    min(new_pos.x(), geo.right() - self.width() + 1)
                )

                y = max(
                    geo.top(),
                    min(new_pos.y(), geo.bottom() - self.height() + 1)
                )

                self.move(x, y)

            else:

                self.move(new_pos)

    def mouseReleaseEvent(
            self,
            event
    ):

        button = event.button()

        if button == Qt.MouseButton.RightButton:

            self.finish_right_click()
            return

        if button != Qt.MouseButton.LeftButton:

            return

        if not self.dragging:

            self.execute_bound_action("left")

        else:

            # 拖动结束后记住新位置，并让它落回屏幕底部。
            self.save_position()
            self._start_fall()

        self.dragging = False

        self.press_pos = None

    # ==================================================
    # 拖拽反应 / 重力
    # ==================================================

    def _has_animation(self, name):

        getter = getattr(self.model, "get_animation", None)

        if not callable(getter):

            return False

        try:

            return getter(name) is not None

        except Exception:

            return False

    def _play_runtime_animation(self, name, loop=None, owner="drag"):

        runtime = self.runtime

        channel = (
            getattr(runtime, "animation_channel", None)
            if runtime is not None
            else None
        )

        if channel is None or not self._has_animation(name):

            return False

        try:

            channel.force_play(name, owner=owner, loop_override=loop)

            return True

        except Exception as exc:

            print(
                "Failed to play drag animation:",
                type(exc).__name__,
                exc,
            )

            return False

    def _play_drag_animation(self):

        self._play_runtime_animation("drag", loop=True)

    def _finish_drag_animation(self):

        controller = self.controller

        if controller is None:

            return

        try:

            if controller.state == PetState.IDLE:

                controller.enter_idle()

            else:

                controller.change_state(PetState.IDLE)

        except Exception as exc:

            print(
                "Failed to restore idle after drag:",
                type(exc).__name__,
                exc,
            )

    def _drop_enabled(self):

        try:

            return bool(
                self.user_config.get("drop_to_bottom", True)
            )

        except Exception:

            return True

    def _current_screen_area(self):

        screen = (
            QApplication.screenAt(
                self.mapToGlobal(self.rect().center())
            )
            or self.screen()
        )

        if screen is None:

            return None

        return screen.availableGeometry()

    def _start_fall(self):

        self._fall_timer.stop()

        self._falling = False

        if not self._drop_enabled():

            self._finish_drag_animation()

            return

        area = self._current_screen_area()

        if area is None:

            self._finish_drag_animation()

            return

        floor = area.bottom() - self.height() + 1

        if self.y() >= floor - 1:

            self._finish_drag_animation()

            return

        self._falling = True

        self._fall_velocity = 2.0

        self._play_runtime_animation("fall", loop=True, owner="drag")

        self._fall_timer.start()

    def _stop_fall(self):

        self._fall_timer.stop()

        was_falling = self._falling

        self._falling = False

        self._fall_velocity = 0.0

        if was_falling:

            self._finish_drag_animation()

    def _update_fall(self):

        if not self._falling:

            self._fall_timer.stop()

            return

        area = self._current_screen_area()

        if area is None:

            self._stop_fall()

            return

        floor = area.bottom() - self.height() + 1

        self._fall_velocity = min(30.0, self._fall_velocity + 3.4)

        next_y = self.y() + int(round(self._fall_velocity))

        if next_y >= floor:

            self._falling = False

            self._fall_timer.stop()

            self.move(self.x(), max(area.top(), floor))

            self.save_position()

            self._land()

            return

        self.move(self.x(), next_y)

    def _land(self):

        if self._has_animation("land"):

            self._play_runtime_animation("land", loop=False)

            QTimer.singleShot(260, self._finish_drag_animation)

        else:

            self._finish_drag_animation()

    # ==================================================
    # 鼠标动作绑定
    # ==================================================

    def _on_right_hold(self):

        if self._right_pressed and not self._right_moved:

            self._right_long_press = True

            # 到 400ms 菜单就能开了：转圈变成转满的圆环。
            self._set_spinner_ready(True)

    def finish_right_click(self):

        self._hide_hold_spinner()

        was_pressed = self._right_pressed
        long_press = self._right_long_press
        moved = self._right_moved
        position = self._right_press_pos

        self._right_pressed = False
        self._right_timer.stop()
        self._right_long_press = False
        self._right_moved = False
        self._right_press_pos = None

        if not was_pressed or moved:

            return

        if long_press:

            self.open_context_menu(position)

        else:

            self.execute_bound_action("right")

    # ==================================================
    # 互动记录 / 长按提示
    # ==================================================

    def _record_interaction(self):

        controller = getattr(self, "controller", None)
        recorder = getattr(controller, "record_interaction", None)

        if not callable(recorder):

            return

        try:

            recorder()

        except Exception as exc:

            print("Failed to record interaction:", exc)

    def _hold_spinner(self):

        if self._press_spinner is None:

            from menu.press_spinner import PressSpinner

            self._press_spinner = PressSpinner(self)

        return self._press_spinner

    def _schedule_hold_spinner(self):

        QTimer.singleShot(120, self._show_hold_spinner)

    def _show_hold_spinner(self):

        if not self._right_pressed or self._right_moved:

            return

        position = self._right_press_pos

        if position is None:

            return

        try:

            self._hold_spinner().show_at(position)

        except Exception as exc:

            print("Failed to show hold spinner:", exc)

    def _hide_hold_spinner(self):

        spinner = self._press_spinner

        if spinner is None:

            return

        try:

            spinner.hide_spinner()

        except Exception as exc:

            print("Failed to hide hold spinner:", exc)

    def _set_spinner_ready(self, ready):

        spinner = self._press_spinner

        if spinner is None:

            return

        try:

            spinner.set_ready(ready)

        except Exception as exc:

            print("Failed to update hold spinner:", exc)

    def execute_bound_action(self, button):

        action_id = "click"

        if self.menu_controller is not None:

            try:

                action_id = self.menu_controller.binding_for(button)

            except Exception as exc:

                print("Failed to resolve action binding:", exc)

        if self.action_controller is not None:

            self.action_controller.execute(action_id)

    def open_context_menu(self, position):

        if self.menu_controller is None:

            return

        if position is None:

            position = self.mapToGlobal(self.rect().center())

        # 菜单打开期间保持暂停，避免桌宠在菜单后面继续走动。
        self._right_pressed = True

        try:

            self.menu_controller.show(position)

        finally:

            self._right_pressed = False
            self._right_long_press = False
            self._right_moved = False
            self._right_press_pos = None





    # ==================================================
    # 调整大小 / 点击区域
    # ==================================================

    def showEvent(self, event):

        super().showEvent(event)

        if self.tray is not None:

            self.tray.refresh_actions()

    def hideEvent(self, event):

        super().hideEvent(event)

        if self.tray is not None:

            self.tray.refresh_actions()

    def resize_pet(self):

        pixmap = self.label.pixmap()

        if pixmap is not None and not pixmap.isNull():

            self.on_animation_frame(pixmap)

    def on_animation_frame(self, pixmap):
        """窗口尺寸和点击区域跟随当前帧，并按底部中心保持位置。"""

        if pixmap is None or pixmap.isNull():

            return

        width = pixmap.width()

        height = pixmap.height()

        if self.width() != width or self.height() != height:

            center_x = self.x() + self.width() // 2

            bottom_y = self.y() + self.height()

            self.resize(width, height)

            self.move(
                center_x - width // 2,
                bottom_y - height
            )

        # 同一帧只计算一次 mask；QPixmap 来自缓存，cacheKey 稳定。
        key = pixmap.cacheKey()

        if key == self._mask_key:

            return

        self._mask_key = key

        mask = pixmap.mask()

        if mask.isNull():

            self.clearMask()

        else:

            # 让透明像素不接收鼠标事件，也不挡住下面的窗口。
            self.setMask(mask)

    def position_default(self):

        screen = self.screen()

        if screen is None:

            return

        geo = screen.availableGeometry()

        self.move(
            geo.right() - self.width() - 50,
            geo.bottom() - self.height() - 50
        )

    # ==================================================
    # 位置记忆 / 托盘
    # ==================================================

    def restore_position(self):
        """恢复上次位置；越界或没记录时回到默认位置。"""
        saved = window_position.load_position(self.user_config)

        if saved is None:

            self.position_default()

            return False

        point = window_position.clamp_to_screens(
            saved[0],
            saved[1],
            self.width(),
            self.height(),
        )

        if point is None:

            self.position_default()

            return False

        self.move(point)

        return True

    def save_position(self):
        if getattr(self, "_uninstalling", False):
            return False

        return window_position.save_position(self.user_config, self)

    def uninstall_and_exit(self):
        """删除所有产品数据并停止运行时；返回 (removed, failed, scheduled)。"""
        from core import logging_setup, uninstall

        self._uninstalling = True
        self._shutting_down = True

        # 先让运行时把存档写完、把定时器停掉，然后再删数据目录。
        if self.runtime is not None:

            try:

                self.runtime.shutdown()

            except Exception as exc:

                print("Failed to stop runtime before uninstall:", exc)

            finally:

                self.runtime = None

        # 日志文件在数据目录里，删之前先关掉；缓存、托盘也一并收掉。
        try:

            logging_setup.shutdown()

        except Exception:

            pass

        if self.tray is not None:

            try:

                self.tray.hide()

            except Exception:

                pass

        return uninstall.remove_all_data()

    def bring_to_front(self):
        """第二个实例启动时把已经运行的桌宠叫出来。"""
        try:

            self.show()

            self.raise_()

            self.activateWindow()

        except Exception as exc:

            print("Failed to bring pet to front:", exc)

        if self.tray is not None:

            self.tray.refresh_actions()

    def _setup_tray(self):
        if self.tray is not None:

            return self.tray

        try:

            from menu.tray import create_tray

            self.tray = create_tray(self)

        except Exception as exc:

            print("Failed to create tray icon:", exc)

            self.tray = None

        return self.tray

    def shutdown(self):

        if self._shutting_down:

            return

        self._shutting_down = True

        print("Pet shutting down...")

        self.save_position()

        if self.tray is not None:

            try:

                self.tray.hide()

            except Exception as exc:

                print("Failed to hide tray:", exc)

        if self.selector is not None:

            try:

                self.selector._selected = True
                self.selector.close()

            except Exception as exc:

                print("Failed to close selector:", exc)

            self.selector = None

        # 保存状态

        if self.runtime is not None:

            try:

                self.runtime.shutdown()

            except Exception as exc:

                print("Failed to shut down runtime:", exc)

            finally:

                self.runtime = None

        # 关闭窗口

        self.close()

        # 结束 Qt 事件循环

        QApplication.quit()

    # ==================================================
    # 窗口关闭（Alt+F4 / 系统关闭）
    # ==================================================

    def closeEvent(self, event):

        event.accept()

        if self._shutting_down:

            return

        self._shutting_down = True

        print("Pet window closed, shutting down...")

        self.save_position()

        if self.tray is not None:

            try:

                self.tray.hide()

            except Exception as exc:

                print("Failed to hide tray:", exc)

        self._hide_hold_spinner()

        if self.runtime is not None:

            try:

                self.runtime.shutdown()

            except Exception as exc:

                print("Failed to shut down runtime:", exc)

            finally:

                self.runtime = None

        QApplication.quit()



if __name__ == "__main__":

    from core import logging_setup, version

    logging_setup.setup()

    import logging

    logger = logging.getLogger("app")

    logger.info(
        "Starting %s %s",
        version.APP_NAME,
        version.VERSION,
    )

    from core.single_instance import SingleInstance

    # 界面缩放在创建 QApplication 之前就要定下来。
    try:

        from core import user_scale

        user_scale.apply()

    except Exception as exc:

        logger.warning("Failed to apply UI scale: %s", exc)

    app = QApplication(
        sys.argv
    )

    app.setQuitOnLastWindowClosed(
        False
    )

    instance = SingleInstance()

    running = instance.acquire()

    try:

        if not running:

            logger.info("Another instance is running; focusing it.")

            raise SystemExit(0)

        try:

            from ui.app_icon import app_icon

            app.setWindowIcon(app_icon())

        except Exception as exc:

            logger.warning("Failed to set app icon: %s", exc)

        # 已经启用自启时，把注册表里的路径更新成当前程序位置。
        try:

            from core import autostart

            autostart.ensure_current()

        except Exception as exc:

            logger.warning("Failed to refresh autostart: %s", exc)

        pet = PetWindow()

        instance.showRequested.connect(pet.bring_to_front)

        pet.resize_pet()

        pet.restore_position()

        # 只有在模型启动成功时才显示宠物窗口；
        # 启动失败/recovery 时选择窗口已经显示，避免多一个空的透明窗口。
        if pet.model is not None:

            pet.show()

            pet._schedule_welcome_guide()

        raise SystemExit(app.exec())

    finally:

        try:

            instance.release()

        except Exception:

            pass

        logging_setup.shutdown()