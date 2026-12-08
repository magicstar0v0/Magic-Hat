"""欢迎向导左侧的矢量插画：黑猫趴在魔法帽下，金色月牙与星环。

全部用 QPainter 绘制，不再依赖可替换的图片资源。
"""

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PyQt6.QtWidgets import QWidget


WHITE = QColor("#f2f4f8")
GOLD = QColor("#e2b44e")
GOLD_SOFT = QColor(226, 180, 78, 170)
INK = QColor("#06070b")

BASE_W = 300.0
BASE_H = 450.0


def _sparkle(center, radius):
    path = QPainterPath()
    path.moveTo(center.x(), center.y() - radius)
    path.cubicTo(
        center.x() + radius * 0.16, center.y() - radius * 0.16,
        center.x() + radius * 0.16, center.y() - radius * 0.16,
        center.x() + radius, center.y(),
    )
    path.cubicTo(
        center.x() + radius * 0.16, center.y() + radius * 0.16,
        center.x() + radius * 0.16, center.y() + radius * 0.16,
        center.x(), center.y() + radius,
    )
    path.cubicTo(
        center.x() - radius * 0.16, center.y() + radius * 0.16,
        center.x() - radius * 0.16, center.y() + radius * 0.16,
        center.x() - radius, center.y(),
    )
    path.cubicTo(
        center.x() - radius * 0.16, center.y() - radius * 0.16,
        center.x() - radius * 0.16, center.y() - radius * 0.16,
        center.x(), center.y() - radius,
    )
    path.closeSubpath()
    return path


class WelcomeArt(QWidget):
    """欢迎向导的插画面板（矢量绘制）。"""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setFixedSize(300, 450)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(self.width() / BASE_W, self.height() / BASE_H)

        self._paint_background(painter)
        self._paint_stars(painter)
        self._paint_orbit(painter)
        self._paint_cat(painter)
        self._paint_hat(painter)
        self._paint_accents(painter)

        painter.end()

    # ==================================
    # 背景
    # ==================================

    def _paint_background(self, painter):
        painter.fillRect(QRectF(0, 0, BASE_W, BASE_H), INK)

        glow = QRadialGradient(QPointF(150, 230), 190)
        glow.setColorAt(0.0, QColor(38, 48, 78, 120))
        glow.setColorAt(0.6, QColor(18, 23, 38, 60))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(QPointF(150, 230), 210, 250)

    # ==================================
    # 星点
    # ==================================

    def _paint_stars(self, painter):
        painter.setPen(Qt.PenStyle.NoPen)

        stars = (
            (48, 128, 7, GOLD),
            (238, 305, 6, GOLD),
            (258, 350, 4, WHITE),
            (70, 372, 5, GOLD),
            (38, 96, 3, WHITE),
            (218, 78, 4, WHITE),
            (270, 232, 3, GOLD),
            (28, 250, 3, WHITE),
            (196, 392, 3, GOLD),
        )

        for x, y, radius, color in stars:
            painter.fillPath(_sparkle(QPointF(x, y), radius), color)

        # 细小的十字星
        pen = QPen(QColor(242, 244, 248, 150))
        pen.setWidthF(1.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)

        for x, y, size in ((108, 74, 5), (246, 176, 4), (58, 214, 3)):
            painter.drawLine(
                QPointF(x - size, y), QPointF(x + size, y)
            )
            painter.drawLine(
                QPointF(x, y - size), QPointF(x, y + size)
            )

    # ==================================
    # 金色星环
    # ==================================

    def _paint_orbit(self, painter):
        painter.save()
        painter.translate(150, 218)
        painter.rotate(-16)

        pen = QPen(GOLD_SOFT)
        pen.setWidthF(1.6)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QPointF(0, 0), 106, 40)

        painter.restore()

    # ==================================
    # 黑猫
    # ==================================

    def _body_path(self):
        path = QPainterPath()
        path.moveTo(QPointF(62, 356))
        path.cubicTo(
            QPointF(58, 388), QPointF(92, 404), QPointF(150, 404)
        )
        path.cubicTo(
            QPointF(208, 404), QPointF(244, 392), QPointF(246, 366)
        )
        path.cubicTo(
            QPointF(248, 344), QPointF(222, 332), QPointF(186, 330)
        )
        path.cubicTo(
            QPointF(146, 328), QPointF(96, 330), QPointF(76, 338)
        )
        path.cubicTo(
            QPointF(66, 342), QPointF(62, 348), QPointF(62, 356)
        )
        path.closeSubpath()
        return path

    def _head_path(self):
        path = QPainterPath()
        path.addEllipse(QPointF(104, 346), 44, 38)
        return path

    def _paint_cat(self, painter):
        body = self._body_path()
        head = self._head_path()

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(INK)
        painter.drawPath(body)
        painter.drawPath(head)

        # 尾巴
        tail = QPainterPath()
        tail.moveTo(QPointF(238, 374))
        tail.cubicTo(
            QPointF(266, 368), QPointF(276, 344), QPointF(262, 326)
        )
        tail.cubicTo(
            QPointF(252, 312), QPointF(238, 318), QPointF(242, 332)
        )

        pen = QPen(WHITE)
        pen.setWidthF(2.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(tail)

        # 身体和头的轮廓
        painter.drawPath(body)
        painter.drawPath(head)

        # 耳朵
        left_ear = QPainterPath()
        left_ear.moveTo(QPointF(72, 322))
        left_ear.lineTo(QPointF(76, 292))
        left_ear.lineTo(QPointF(100, 314))
        left_ear.closeSubpath()

        right_ear = QPainterPath()
        right_ear.moveTo(QPointF(112, 312))
        right_ear.lineTo(QPointF(134, 292))
        right_ear.lineTo(QPointF(138, 322))
        right_ear.closeSubpath()

        painter.setBrush(INK)
        painter.drawPath(left_ear)
        painter.drawPath(right_ear)

        # 耳朵内侧
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(GOLD)

        inner_left = QPainterPath()
        inner_left.moveTo(QPointF(79, 313))
        inner_left.lineTo(QPointF(82, 300))
        inner_left.lineTo(QPointF(92, 311))
        inner_left.closeSubpath()
        painter.drawPath(inner_left)

        inner_right = QPainterPath()
        inner_right.moveTo(QPointF(117, 311))
        inner_right.lineTo(QPointF(128, 300))
        inner_right.lineTo(QPointF(131, 313))
        inner_right.closeSubpath()
        painter.drawPath(inner_right)

        # 眼睛
        painter.setBrush(GOLD)
        painter.drawEllipse(QPointF(89, 345), 9, 11)
        painter.drawEllipse(QPointF(118, 345), 9, 11)

        painter.setBrush(INK)
        painter.drawEllipse(QPointF(89, 346), 2.4, 7)
        painter.drawEllipse(QPointF(118, 346), 2.4, 7)

        painter.setBrush(QColor(255, 255, 255, 210))
        painter.drawEllipse(QPointF(86.5, 341), 2.2, 2.2)
        painter.drawEllipse(QPointF(115.5, 341), 2.2, 2.2)

        # 鼻子和嘴
        nose = QPainterPath()
        nose.moveTo(QPointF(100, 358))
        nose.lineTo(QPointF(108, 358))
        nose.lineTo(QPointF(104, 363))
        nose.closeSubpath()
        painter.setBrush(GOLD)
        painter.drawPath(nose)

        pen = QPen(WHITE)
        pen.setWidthF(1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(QPointF(104, 363), QPointF(104, 366))
        painter.drawArc(
            QRectF(94, 362, 10, 8), 200 * 16, 140 * 16
        )
        painter.drawArc(
            QRectF(104, 362, 10, 8), 200 * 16, 140 * 16
        )

        # 胡须
        for offset in (-4, 0, 4):
            painter.drawLine(
                QPointF(84, 360 + offset),
                QPointF(66, 356 + offset * 1.7),
            )
            painter.drawLine(
                QPointF(124, 360 + offset),
                QPointF(142, 356 + offset * 1.7),
            )

        # 前爪
        pen.setWidthF(2.0)
        painter.setPen(pen)

        for x, y in ((122, 398), (158, 400)):
            painter.drawArc(
                QRectF(x - 20, y - 12, 40, 24), 200 * 16, 140 * 16
            )

    # ==================================
    # 魔法帽
    # ==================================

    def _crown_path(self):
        path = QPainterPath()
        path.moveTo(QPointF(64, 296))
        path.cubicTo(
            QPointF(82, 252), QPointF(104, 206), QPointF(134, 168)
        )
        path.cubicTo(
            QPointF(156, 138), QPointF(188, 120), QPointF(208, 130)
        )
        path.cubicTo(
            QPointF(230, 141), QPointF(236, 164), QPointF(220, 176)
        )
        path.cubicTo(
            QPointF(206, 186), QPointF(198, 202), QPointF(204, 222)
        )
        path.cubicTo(
            QPointF(209, 242), QPointF(216, 274), QPointF(226, 296)
        )
        path.closeSubpath()
        return path

    def _brim_path(self):
        path = QPainterPath()
        path.addEllipse(QRectF(20, 266, 260, 68))
        return path

    def _paint_hat(self, painter):
        crown = self._crown_path()
        brim = self._brim_path()

        # 帽身先画，帽檐盖住底边
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(INK)
        painter.drawPath(crown)
        painter.drawPath(brim)

        pen = QPen(WHITE)
        pen.setWidthF(2.2)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(crown)
        painter.drawPath(brim)

        # 帽子上的折痕
        fold = QPainterPath()
        fold.moveTo(QPointF(176, 152))
        fold.cubicTo(
            QPointF(186, 168), QPointF(180, 188), QPointF(170, 202)
        )
        pen.setWidthF(1.6)
        painter.setPen(pen)
        painter.drawPath(fold)

        # 帽带
        band = QPainterPath()
        band.moveTo(QPointF(70, 286))
        band.cubicTo(
            QPointF(112, 270), QPointF(178, 268), QPointF(222, 286)
        )
        pen = QPen(GOLD)
        pen.setWidthF(3.0)
        painter.setPen(pen)
        painter.drawPath(band)

        # 帽带上的小星星
        painter.setPen(Qt.PenStyle.NoPen)
        for x, y, radius in ((136, 278, 4.5), (198, 278, 3.6)):
            painter.fillPath(_sparkle(QPointF(x, y), radius), GOLD)

    # ==================================
    # 收尾高光
    # ==================================

    def _paint_accents(self, painter):
        # 帽子正面的金色月牙（画在帽子之后，避免被帽身盖住）
        radius = 28.0
        center = QPointF(170, 234)

        outer = QPainterPath()
        outer.addEllipse(center, radius, radius)

        inner = QPainterPath()
        inner.addEllipse(
            QPointF(center.x() + 10, center.y() - 7),
            radius * 0.84,
            radius * 0.84,
        )

        painter.fillPath(outer.subtracted(inner), GOLD)

        # 月牙里的小星星
        painter.fillPath(
            _sparkle(QPointF(168, 234), 4.0),
            QColor("#f7d98a"),
        )

        # 帽檐边缘的金色微光
        pen = QPen(QColor(226, 180, 78, 95))
        pen.setWidthF(1.0)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QRectF(22, 268, 256, 64))

        # 左上角淡光
        gradient = QLinearGradient(QPointF(0, 0), QPointF(150, 200))
        gradient.setColorAt(0.0, QColor(255, 255, 255, 18))
        gradient.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.fillRect(QRectF(0, 0, BASE_W, BASE_H), gradient)
