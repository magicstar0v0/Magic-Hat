"""单实例：第二个进程把 show 发给正在运行的那个，然后自己退出。"""

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtNetwork import QLocalServer, QLocalSocket


DEFAULT_NAME = "MagicHat.SingleInstance"


class SingleInstance(QObject):
    """``acquire()`` 返回 False 表示已有实例在跑。"""

    showRequested = pyqtSignal()

    def __init__(self, name=DEFAULT_NAME):
        super().__init__()

        self.name = str(name)
        self.server = None
        self._already_running = False

    # ==================================
    # 获取
    # ==================================

    def acquire(self):
        probe = QLocalSocket()

        try:
            probe.connectToServer(self.name)

            if probe.waitForConnected(300):
                probe.write(b"show")
                probe.flush()
                probe.waitForBytesWritten(300)
                probe.disconnectFromServer()

                self._already_running = True
                return False
        except Exception:
            pass
        finally:
            try:
                probe.abort()
                probe.deleteLater()
            except Exception:
                pass

        # 没有活着的实例：清掉可能残留的地址再监听。
        try:
            QLocalServer.removeServer(self.name)
        except Exception:
            pass

        self.server = QLocalServer(self)

        try:
            self.server.setSocketOptions(
                QLocalServer.SocketOption.UserAccessOption
            )
        except Exception:
            pass

        if not self.server.listen(self.name):
            # 监听失败不阻止启动，只是失去单实例能力。
            self.server = None
            return True

        self.server.newConnection.connect(self._on_new_connection)

        return True

    def already_running(self):
        return self._already_running

    # ==================================
    # 连接
    # ==================================

    def _on_new_connection(self):
        while self.server is not None and self.server.hasPendingConnections():
            client = self.server.nextPendingConnection()

            if client is None:
                break

            client.readyRead.connect(
                lambda c=client: self._read_client(c)
            )
            client.disconnected.connect(client.deleteLater)

    def _read_client(self, client):
        try:
            data = bytes(client.readAll())
        except Exception:
            data = b""

        client.disconnectFromServer()

        if b"show" in data:
            self.showRequested.emit()

    def release(self):
        if self.server is not None:
            try:
                self.server.close()
                QLocalServer.removeServer(self.name)
            except Exception:
                pass

            self.server = None
