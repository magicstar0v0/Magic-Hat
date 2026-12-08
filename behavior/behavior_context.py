from datetime import date, datetime


class BehaviorContext:
    """保存行为运行时记录，并动态读取当前桌宠的持久状态。"""

    def __init__(self, status=None):
        # PetStatus 是模型当前状态的唯一数据源；不复制 favor，避免数据脱节。
        self.status = status

        self.current_behavior = None
        self.behavior_start_time = None

        # 桌宠启动时间：行为尚未执行过时，min_wait 从这里开始计算。
        self.started_at = datetime.now()

        # 记录每种行为最近一次结束时间，供 min_wait 使用。
        self.finished_times = {}

        self.last_behavior = None
        self.repeat_count = 0

        # {"sleep": datetime, "special": datetime}
        self.cooldowns = {}

        # {"sleep": date}
        self.daily_records = {}

        # 兼容未传入 status 的独立测试或旧调用场景。
        self._fallback_favor = 0

    @property
    def favor(self):
        """每次读取都从 PetStatus 获取最新存档值。"""
        if self.status is not None:
            try:
                value = self.status.get("favor", self._fallback_favor)
                if value is not None:
                    return value
            except (AttributeError, TypeError, ValueError):
                pass
        return self._fallback_favor

    @favor.setter
    def favor(self, value):
        """保留旧接口兼容性；绑定 status 时优先更新持久状态。"""
        if self.status is not None:
            try:
                if self.status.set("favor", value):
                    return
            except (AttributeError, TypeError, ValueError):
                pass
        self._fallback_favor = value

    def start_behavior(self, name):
        self.current_behavior = name
        self.behavior_start_time = datetime.now()

    def finish_behavior(self):
        current = self.current_behavior
        if current is None:
            return

        self.record_finished(current)

        if self.last_behavior == current:
            self.repeat_count += 1
        else:
            self.repeat_count = 1

        self.last_behavior = current
        self.current_behavior = None
        self.behavior_start_time = None

    def record_finished(self, name):
        """记录行为实际结束时间，包含正常结束和被玩家打断的情况。"""
        if isinstance(name, str) and name:
            self.finished_times[name] = datetime.now()

    def get_last_finished(self, name):
        return self.finished_times.get(name)

    def record_cooldown(self, name):
        self.cooldowns[name] = datetime.now()

    def record_daily(self, name):
        self.daily_records[name] = datetime.now().date()

    def get_last_cooldown(self, name):
        return self.cooldowns.get(name)

    def get_daily_record(self, name):
        return self.daily_records.get(name)

    # ==================================
    # 存档
    # ==================================

    @staticmethod
    def _parse_datetime(value):
        if not isinstance(value, str):
            return None
        try:
            return datetime.fromisoformat(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _parse_date(value):
        if not isinstance(value, str):
            return None
        try:
            return date.fromisoformat(value)
        except (TypeError, ValueError):
            return None

    def export_state(self):
        """导出需要跨重启保留的行为记忆。"""
        return {
            "finished_times": {
                name: value.isoformat()
                for name, value in self.finished_times.items()
                if isinstance(value, datetime)
            },
            "cooldowns": {
                name: value.isoformat()
                for name, value in self.cooldowns.items()
                if isinstance(value, datetime)
            },
            "daily_records": {
                name: value.isoformat()
                for name, value in self.daily_records.items()
                if isinstance(value, date)
            },
        }

    def import_state(self, state):
        """从存档恢复行为记忆；非法数据直接忽略。"""
        if not isinstance(state, dict):
            return

        finished = state.get("finished_times")
        if isinstance(finished, dict):
            for name, value in finished.items():
                parsed = self._parse_datetime(value)
                if isinstance(name, str) and parsed is not None:
                    self.finished_times[name] = parsed

        cooldowns = state.get("cooldowns")
        if isinstance(cooldowns, dict):
            for name, value in cooldowns.items():
                parsed = self._parse_datetime(value)
                if isinstance(name, str) and parsed is not None:
                    self.cooldowns[name] = parsed

        daily = state.get("daily_records")
        if isinstance(daily, dict):
            for name, value in daily.items():
                parsed = self._parse_date(value)
                if isinstance(name, str) and parsed is not None:
                    self.daily_records[name] = parsed
