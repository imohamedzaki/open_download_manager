from __future__ import annotations

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QStyle, QStyledItemDelegate

from odm.core.download_task import DownloadStatus


class StatusDelegate(QStyledItemDelegate):
    def __init__(self, task_resolver, parent=None):
        super().__init__(parent)
        self.task_resolver = task_resolver

    def paint(self, painter: QPainter, option, index) -> None:
        task = self.task_resolver(index.row())
        if task is None:
            super().paint(painter, option, index)
            return

        painter.save()
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(option.rect, QColor("#dcecff"))

        rect = option.rect.adjusted(10, 4, -10, -4)

        if task.status == DownloadStatus.DOWNLOADING and task.total_size > 0:
            track = QRect(rect.left(), rect.bottom() - 4, rect.width(), 4)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#e3e8ef"))
            painter.drawRoundedRect(track, 2, 2)
            progress_width = int(track.width() * task.progress / 100.0)
            if progress_width > 0:
                bar = QRect(track.left(), track.top(), progress_width, track.height())
                painter.setBrush(QColor("#2486ef"))
                painter.drawRoundedRect(bar, 2, 2)

        painter.setPen(QColor("#c43b3b") if task.status == DownloadStatus.FAILED else QColor("#253246"))
        font = QFont(option.font)
        font.setWeight(QFont.Weight.Medium)
        painter.setFont(font)
        text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        painter.drawText(
            rect.adjusted(0, -3, 0, -5),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            text,
        )
        painter.restore()
