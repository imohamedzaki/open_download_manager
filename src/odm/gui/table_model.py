from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QColor, QFont

from odm.core.download_task import DownloadStatus, DownloadTask
from .formatting import file_category, format_bytes, format_datetime, format_eta, human_status


class DownloadTableModel(QAbstractTableModel):
    COLUMNS = (
        "File Name", "Q", "Size", "Status", "Time left",
        "Transfer rate", "Last Try Date", "Description",
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self._tasks: list[DownloadTask] = []

    def set_tasks(self, tasks: list[DownloadTask]) -> None:
        self.beginResetModel()
        self._tasks = tasks
        self.endResetModel()

    def task_at(self, row: int) -> DownloadTask | None:
        return self._tasks[row] if 0 <= row < len(self._tasks) else None

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._tasks)

    def columnCount(self, parent=QModelIndex()) -> int:
        return len(self.COLUMNS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            if 0 <= section < len(self.COLUMNS):
                return self.COLUMNS[section]
        return None

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        task = self.task_at(index.row())
        if task is None:
            return None
        col = index.column()

        if role == Qt.ItemDataRole.UserRole:
            return task.id

        if role == Qt.ItemDataRole.ToolTipRole:
            parts = [task.filename, task.final_url or task.url, f"Status: {human_status(task.status.value)}"]
            if task.error_message:
                parts.append(f"Error: {task.error_message}")
            return "\n".join(parts)

        if role == Qt.ItemDataRole.ForegroundRole:
            if task.status == DownloadStatus.FAILED:
                return QColor("#c43b3b")
            if task.status == DownloadStatus.COMPLETED:
                return QColor("#237a57")
            if task.status == DownloadStatus.PAUSED:
                return QColor("#85681e")

        if role == Qt.ItemDataRole.FontRole and col == 0:
            font = QFont()
            font.setWeight(QFont.Weight.DemiBold)
            return font

        if role != Qt.ItemDataRole.DisplayRole:
            return None

        if col == 0:
            return task.filename
        if col == 1:
            return str(task.queue_position or "")
        if col == 2:
            return format_bytes(task.total_size) if task.total_size > 0 else "Unknown"
        if col == 3:
            base = human_status(task.status.value)
            return f"{base}  {task.progress:.1f}%" if task.status == DownloadStatus.DOWNLOADING else base
        if col == 4:
            return format_eta(task.eta_seconds)
        if col == 5:
            return f"{format_bytes(task.speed)}/s" if task.speed > 0 else "--"
        if col == 6:
            return format_datetime(task.updated_at)
        if col == 7:
            if task.error_message:
                return task.error_message
            if task.status == DownloadStatus.COMPLETED:
                return "Downloaded successfully"
            if task.segments:
                return f"{task.max_connections} connections • {file_category(task.filename)}"
            return file_category(task.filename)
        return None
