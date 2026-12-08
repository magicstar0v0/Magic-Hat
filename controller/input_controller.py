class InputController:


    def __init__(
            self,
            action_controller
    ):

        self.action = action_controller



    def on_left_click(self):

        self.action.execute(
            "click"
        )