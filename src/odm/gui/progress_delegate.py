from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionProgressBar,
)


class ProgressDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index) -> None:
        value = index.data(Qt.ItemDataRole.UserRole)

        if value is None:
            super().paint(painter, option, index)
            return

        progress = QStyleOptionProgressBar()
        progress.rect = option.rect.adjusted(5, 5, -5, -5)
        progress.minimum = 0
        progress.maximum = 1000
        progress.progress = int(float(value) * 10)
        progress.text = f"{float(value):.1f}%"
        progress.textVisible = True
        progress.textAlignment = Qt.AlignmentFlag.AlignCenter

        QApplication.style().drawControl(
            QStyle.ControlElement.CE_ProgressBar,
            progress,
            painter,
        )
