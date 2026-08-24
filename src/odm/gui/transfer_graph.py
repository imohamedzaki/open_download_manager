from __future__ import annotations

from collections import deque

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .formatting import format_bytes


class TransferGraph(QWidget):
    """Small real-time transfer-speed graph without external plotting dependencies."""

    def __init__(self, parent=None, capacity: int = 90):
        super().__init__(parent)
        self.capacity = max(20, int(capacity))
        self.samples = deque(maxlen=self.capacity)
        self.setMinimumHeight(125)

    def add_sample(self, speed_bps: float) -> None:
        self.samples.append(max(0.0, float(speed_bps or 0.0)))
        self.update()

    def clear(self) -> None:
        self.samples.clear()
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(1, 1, -1, -1)
        painter.fillRect(rect, QColor('#fbfdff'))
        painter.setPen(QPen(QColor('#d9e1ea'), 1))
        painter.drawRoundedRect(rect, 6, 6)

        plot = rect.adjusted(44, 12, -10, -24)
        if plot.width() <= 0 or plot.height() <= 0:
            return

        maximum = max(max(self.samples, default=0.0), 1024.0)

        painter.setPen(QPen(QColor('#e8edf3'), 1))
        for i in range(1, 4):
            y = plot.top() + plot.height() * i / 4
            painter.drawLine(plot.left(), int(y), plot.right(), int(y))

        painter.setPen(QColor('#718096'))
        painter.setFont(QFont('Segoe UI', 8))
        painter.drawText(
            QRectF(4, plot.top() - 2, 37, 18),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            format_bytes(maximum) + '/s',
        )
        painter.drawText(
            QRectF(4, plot.bottom() - 8, 37, 18),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            '0',
        )

        samples = list(self.samples)
        if not samples:
            painter.setPen(QColor('#8a96a6'))
            painter.drawText(plot, Qt.AlignmentFlag.AlignCenter, 'Waiting for transfer data...')
            return

        if len(samples) == 1:
            samples.insert(0, samples[0])

        path = QPainterPath()
        fill = QPainterPath()

        for index, value in enumerate(samples):
            x = plot.left() + (plot.width() * index / max(1, len(samples) - 1))
            y = plot.bottom() - (plot.height() * value / maximum)
            point = QPointF(x, y)
            if index == 0:
                path.moveTo(point)
                fill.moveTo(plot.left(), plot.bottom())
                fill.lineTo(point)
            else:
                path.lineTo(point)
                fill.lineTo(point)

        fill.lineTo(plot.right(), plot.bottom())
        fill.closeSubpath()

        painter.fillPath(fill, QColor(37, 131, 235, 35))
        painter.setPen(QPen(QColor('#2583eb'), 2))
        painter.drawPath(path)

        current = samples[-1]
        painter.setPen(QColor('#334155'))
        painter.setFont(QFont('Segoe UI', 9, QFont.Weight.DemiBold))
        painter.drawText(
            QRectF(plot.left(), plot.bottom() + 3, plot.width(), 20),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f'Current: {format_bytes(current)}/s',
        )
