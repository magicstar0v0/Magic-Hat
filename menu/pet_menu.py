from PyQt6.QtWidgets import QMenu


class PetMenu:


    def __init__(
            self,
            parent=None
    ):

        self.parent = parent



    def show(
            self,
            pos,
            callback
    ):


        menu = QMenu(
            self.parent
        )


        # ==========================
        # 状态
        # ==========================

        status_action = menu.addAction(
            "查看状态"
        )


        status_action.triggered.connect(
            lambda:
            callback("status")
        )



        menu.addSeparator()



        # ==========================
        # 退出
        # ==========================

        exit_action = menu.addAction(
            "退出桌宠"
        )


        exit_action.triggered.connect(
            lambda:
            callback("exit")
        )



        menu.exec(
            pos
        )