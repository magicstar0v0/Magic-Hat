from datetime import datetime


class BehaviorRuntime:


    def __init__(self):

        self.behavior = None

        self.start_time = None



    def start(self, behavior):

        self.behavior = behavior

        self.start_time = datetime.now()



    def update(self):

        if self.behavior is None:

            return False


        duration = self.behavior.get(
            "duration"
        )


        if duration is None:

            return False


        elapsed = (
            datetime.now()
            -
            self.start_time
        ).total_seconds()


        return elapsed >= duration



    def clear(self):

        self.behavior = None

        self.start_time = None