from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget


class ConnectionMap(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.segments = []
        self.setMinimumHeight(120)

    def set_segments(self, segments) -> None:
        self.segments = list(segments or [])
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(8, 8, -8, -8)

        if not self.segments:
            painter.setPen(QColor('#7b8797'))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, 'Single-stream download or no active segments')
            return

        count = len(self.segments)
        gap = 4
        row_height = max(14, min(23, (rect.height() - gap * max(0, count - 1)) / count))
        font = QFont('Segoe UI', 8)
        painter.setFont(font)

        for index, segment in enumerate(self.segments):
            y = rect.top() + index * (row_height + gap)
            if y + row_height > rect.bottom() + 1:
                break

            label_width = 42
            painter.setPen(QColor('#526173'))
            painter.drawText(
                QRectF(rect.left(), y, label_width, row_height),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                f'C{segment.index + 1:02d}',
            )

            bar = QRectF(rect.left() + label_width, y + 2, rect.width() - label_width, row_height - 4)
            painter.setPen(QPen(QColor('#ccd5df'), 1))
            painter.setBrush(QColor('#eef2f6'))
            painter.drawRoundedRect(bar, 3, 3)

            progress = max(0.0, min(1.0, segment.progress / 100.0))
            if segment.completed:
                color = QColor('#22a06b')
            elif segment.failed:
                color = QColor('#d64b4b')
            elif segment.active:
                color = QColor('#2583eb')
            else:
                color = QColor('#9aa7b6')

            if progress > 0:
                fill = QRectF(bar.left(), bar.top(), max(3.0, bar.width() * progress), bar.height())
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color)
                painter.drawRoundedRect(fill, 3, 3)

            painter.setPen(QColor('#1f2937'))
            painter.drawText(bar, Qt.AlignmentFlag.AlignCenter, f'{segment.progress:.1f}%')
