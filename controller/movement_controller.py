
import math
import random

from PyQt6.QtCore import QTimer


class MovementController:
    """负责桌宠自主移动；移动算法由 path.type 决定。"""

    POINT_PATH_TYPES = {"random_xy", "random_point"}
    MAX_TARGET_ATTEMPTS = 80

    def __init__(self, pet):
        self.pet = pet
        self.target_x = None
        self.target_y = None
        self.speed = 3.0
        self.finished = True
        self.moving = False
        self.last_horizontal_direction = -1
        self.waypoint_index = 0

        self.timer = QTimer()
        self.timer.timeout.connect(self.update)

    def _screen_bounds(self):
        screen = self.pet.screen()
        if screen is None:
            return None

        geometry = screen.availableGeometry()
        left = geometry.left()
        top = geometry.top()
        right = geometry.right() - self.pet.width() + 1
        bottom = geometry.bottom() - self.pet.height() + 1

        return (
            left,
            top,
            max(left, right),
            max(top, bottom),
        )

    @staticmethod
    def _number(settings, key, default, minimum=None):
        value = settings.get(key, default) if isinstance(settings, dict) else default

        if isinstance(value, bool) or not isinstance(value, (int, float)):
            value = default

        value = float(value)

        if not math.isfinite(value):
            value = float(default)

        if minimum is not None:
            value = max(minimum, value)

        return value

    @staticmethod
    def _path_settings(settings):
        if not isinstance(settings, dict):
            return {}

        path = settings.get("path", {})
        return path if isinstance(path, dict) else {}

    def _area_bounds(self, path, bounds):
        """将 area 比例转换为桌宠左上角可移动的像素范围。"""
        left, top, right, bottom = bounds
        area = path.get("area")

        if area is None:
            return left, top, right, bottom

        if not isinstance(area, dict):
            return None

        x = self._number(area, "x", 0)
        y = self._number(area, "y", 0)
        width = self._number(area, "width", 1)
        height = self._number(area, "height", 1)

        if (
            x < 0 or y < 0
            or width <= 0 or height <= 0
            or x + width > 1
            or y + height > 1
        ):
            return None

        area_left = round(left + (right - left) * x)
        area_top = round(top + (bottom - top) * y)
        area_right = round(left + (right - left) * (x + width))
        area_bottom = round(top + (bottom - top) * (y + height))

        return (
            max(left, area_left),
            max(top, area_top),
            min(right, area_right),
            min(bottom, area_bottom),
        )

    def generate_target(self, settings=None):
        """生成 horizontal 路径的水平目标点。"""
        bounds = self._screen_bounds()
        if bounds is None:
            return None

        path = self._path_settings(settings)

        # horizontal 是水平移动唯一合法的路径类型。
        if path.get("type", "horizontal") != "horizontal":
            return None

        left, _top, right, _bottom = bounds
        current_x = self.pet.x()

        distance_min = self._number(path, "distance_min", 200, 1)
        distance_max = self._number(
            path, "distance_max", 600, distance_min
        )

        direction_weights = path.get("direction_weights", {})
        if not isinstance(direction_weights, dict):
            direction_weights = {}

        right_weight = self._number(
            direction_weights, "right", 35, 0
        )
        left_weight = self._number(
            direction_weights, "left", 65, 0
        )

        if right_weight + left_weight <= 0:
            right_weight, left_weight = 35, 65

        # 只在有足够空间的方向上抽目标；贴边时反向移动，
        # 而不是把目标钳到当前位置后只走 1px 的“假走路”。
        left_room = current_x - left
        right_room = right - current_x

        options = []
        if left_room >= 1 and left_weight > 0:
            options.append((-1, left_weight))
        if right_room >= 1 and right_weight > 0:
            options.append((1, right_weight))

        if not options:
            # 两个方向权重都被配成 0 时，按有空间的一侧兜底。
            if left_room >= 1:
                options.append((-1, 1.0))
            if right_room >= 1:
                options.append((1, 1.0))

        if not options:
            return None

        directions, weights = zip(*options)
        direction = random.choices(directions, weights=weights, k=1)[0]

        room = left_room if direction < 0 else right_room
        distance = random.uniform(distance_min, distance_max)
        distance = max(1.0, min(distance, room))

        target_x = int(round(current_x + direction * distance))
        target_x = max(left, min(right, target_x))

        if target_x == current_x:
            return None

        self.last_horizontal_direction = (
            1 if target_x > current_x else -1
        )

        return target_x

    def generate_point_target(self, settings=None):
        """生成 random_xy 或 random_point 的二维目标点。"""
        bounds = self._screen_bounds()
        if bounds is None:
            return None

        path = self._path_settings(settings)
        mode = path.get("type")

        if mode not in self.POINT_PATH_TYPES:
            return None

        area_bounds = self._area_bounds(path, bounds)
        if area_bounds is None:
            return None

        left, top, right, bottom = area_bounds
        if right < left or bottom < top:
            return None

        current_x = self.pet.x()
        current_y = self.pet.y()

        radius = self._number(path, "radius", 250, 1)

        if mode == "random_point":
            points = path.get("points", [])
            if not isinstance(points, list) or not points:
                return None

            candidates = []

            for point in points:
                if not isinstance(point, dict):
                    continue

                x = point.get("x")
                y = point.get("y")

                if (
                    isinstance(x, bool) or not isinstance(x, (int, float))
                    or isinstance(y, bool) or not isinstance(y, (int, float))
                ):
                    continue

                if not (
                    math.isfinite(x) and math.isfinite(y)
                    and 0 <= x <= 1 and 0 <= y <= 1
                ):
                    continue

                target_x = round(
                    self._screen_bounds()[0]
                    + (
                        self._screen_bounds()[2]
                        - self._screen_bounds()[0]
                    ) * x
                )
                target_y = round(
                    self._screen_bounds()[1]
                    + (
                        self._screen_bounds()[3]
                        - self._screen_bounds()[1]
                    ) * y
                )

                if not (
                    left <= target_x <= right
                    and top <= target_y <= bottom
                ):
                    continue

                distance = math.hypot(
                    target_x - current_x,
                    target_y - current_y,
                )

                if 0 < distance <= radius:
                    candidates.append((target_x, target_y))

            return random.choice(candidates) if candidates else None

        # random_xy：随机角度和随机距离，距离不会超过 radius。
        # 候选点必须同时满足活动区域和半径约束。
        for _ in range(self.MAX_TARGET_ATTEMPTS):
            angle = random.uniform(0, math.tau)
            distance = radius * math.sqrt(random.random())

            target_x = round(
                current_x + math.cos(angle) * distance
            )
            target_y = round(
                current_y + math.sin(angle) * distance
            )

            if not (
                left <= target_x <= right
                and top <= target_y <= bottom
            ):
                continue

            if math.hypot(
                target_x - current_x,
                target_y - current_y,
            ) > radius:
                continue

            if target_x == current_x and target_y == current_y:
                continue

            return target_x, target_y

        # 区域太小或当前坐标不适合时，不无限循环，也不越界。
        return None

    @staticmethod
    def get_point_animation_name(dx, dy):
        """根据目标方向返回八方向键名，由行为配置映射到实际动画。"""
        if dx == 0 and dy == 0:
            return None

        vertical = "up" if dy < 0 else "down" if dy > 0 else None
        horizontal = "left" if dx < 0 else "right" if dx > 0 else None

        if vertical and horizontal:
            return f"{vertical}_{horizontal}"
        if vertical:
            return vertical
        return horizontal

    def start_move(self, target_x, target_y=None, speed=None):
        if target_x is None:
            self.stop_move()
            return

        self.target_x = int(target_x)
        self.target_y = (
            self.pet.y() if target_y is None else int(target_y)
        )

        if (
            isinstance(speed, (int, float))
            and not isinstance(speed, bool)
            and math.isfinite(speed)
        ):
            self.speed = max(1.0, float(speed))

        self.finished = False
        self.moving = True

        if not self.timer.isActive():
            self.timer.start(16)

    def update(self):
        if self.target_x is None or self.target_y is None:
            return

        x = self.pet.x()
        y = self.pet.y()

        dx = self.target_x - x
        dy = self.target_y - y
        distance = math.hypot(dx, dy)

        if distance <= self.speed:
            self.pet.move(self.target_x, self.target_y)
            self.stop_move()
            return

        step_x = dx / distance * self.speed
        step_y = dy / distance * self.speed

        next_x = x + round(step_x)
        next_y = y + round(step_y)

        if next_x == x and dx:
            next_x += 1 if dx > 0 else -1

        if next_y == y and dy:
            next_y += 1 if dy > 0 else -1

        self.pet.move(next_x, next_y)

    def stop_move(self):
        if self.timer.isActive():
            self.timer.stop()

        self.target_x = None
        self.target_y = None
        self.finished = True
        self.moving = False

    def is_finished(self):
        return self.finished

    def is_moving(self):
        return self.moving

    def set_speed(self, speed):
        if (
            isinstance(speed, bool)
            or not isinstance(speed, (int, float))
            or not math.isfinite(speed)
        ):
            return

        self.speed = max(1.0, float(speed))
