from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from odm.core.download_task import DownloadStatus
from odm.core.manager import DownloadManager

from .connection_map import ConnectionMap
from .formatting import format_bytes, format_eta, human_status
from .transfer_graph import TransferGraph


class DownloadDetailDialog(QDialog):
    def __init__(self, manager: DownloadManager, task_id: str, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.task_id = task_id

        self.setWindowTitle('Download Progress')
        self.resize(840, 650)
        self.setMinimumSize(720, 540)

        self.file_label = QLabel()
        self.url_label = QLabel()
        self.url_label.setWordWrap(True)
        self.status_label = QLabel()
        self.size_label = QLabel()
        self.speed_label = QLabel()
        self.average_label = QLabel()
        self.eta_label = QLabel()
        self.connections_label = QLabel()

        form = QFormLayout()
        form.addRow('File:', self.file_label)
        form.addRow('URL:', self.url_label)
        form.addRow('Status:', self.status_label)
        form.addRow('Downloaded:', self.size_label)
        form.addRow('Transfer rate:', self.speed_label)
        form.addRow('Average rate:', self.average_label)
        form.addRow('Time left:', self.eta_label)
        form.addRow('Connections:', self.connections_label)

        info = QGroupBox('Transfer Information')
        info.setLayout(form)

        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(True)
        self.progress.setMinimumHeight(24)

        self.graph = TransferGraph()
        graph_box = QGroupBox('Transfer Rate')
        graph_layout = QVBoxLayout(graph_box)
        graph_layout.addWidget(self.graph)

        status_page = QWidget()
        status_layout = QVBoxLayout(status_page)
        status_layout.addWidget(info)
        status_layout.addWidget(self.progress)
        status_layout.addWidget(graph_box, 1)

        self.connection_map = ConnectionMap()
        map_box = QGroupBox('Connection Activity')
        map_layout = QVBoxLayout(map_box)
        map_layout.addWidget(self.connection_map)

        self.segment_table = QTableWidget(0, 6)
        self.segment_table.setHorizontalHeaderLabels(
            ['Connection', 'Byte Range', 'Downloaded', 'Progress', 'Retries', 'State']
        )
        self.segment_table.horizontalHeader().setStretchLastSection(True)

        connections_page = QWidget()
        connections_layout = QVBoxLayout(connections_page)
        connections_layout.addWidget(map_box)
        connections_layout.addWidget(self.segment_table, 1)

        tabs = QTabWidget()
        tabs.addTab(status_page, 'Download Status')
        tabs.addTab(connections_page, 'Connections')

        self.pause_button = QPushButton('Pause')
        self.resume_button = QPushButton('Resume')
        self.cancel_button = QPushButton('Cancel')
        self.open_button = QPushButton('Open File')
        self.folder_button = QPushButton('Open Folder')
        self.copy_button = QPushButton('Copy URL')
        self.redownload_button = QPushButton('Redownload')
        self.close_button = QPushButton('Close')

        self.pause_button.clicked.connect(self._pause)
        self.resume_button.clicked.connect(self._resume)
        self.cancel_button.clicked.connect(self._cancel)
        self.open_button.clicked.connect(self._open_file)
        self.folder_button.clicked.connect(self._open_folder)
        self.copy_button.clicked.connect(self._copy_url)
        self.redownload_button.clicked.connect(self._redownload)
        self.close_button.clicked.connect(self.close)

        controls = QHBoxLayout()
        for button in (
            self.pause_button,
            self.resume_button,
            self.cancel_button,
            self.open_button,
            self.folder_button,
            self.copy_button,
            self.redownload_button,
        ):
            controls.addWidget(button)
        controls.addStretch(1)
        controls.addWidget(self.close_button)

        layout = QVBoxLayout(self)
        layout.addWidget(tabs, 1)
        layout.addLayout(controls)

        self.timer = QTimer(self)
        self.timer.setInterval(400)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        self.refresh()

    def refresh(self) -> None:
        task = self.manager.get_download(self.task_id)
        if task is None:
            self.close()
            return

        self.file_label.setText(task.filename)
        self.url_label.setText(task.final_url or task.url)
        self.status_label.setText(human_status(task.status.value))
        self.size_label.setText(
            f'{format_bytes(task.downloaded_size)} / {format_bytes(task.total_size)}'
            if task.total_size > 0
            else format_bytes(task.downloaded_size)
        )
        self.speed_label.setText(f'{format_bytes(task.speed)}/s' if task.speed > 0 else '--')
        self.average_label.setText(f'{format_bytes(task.average_speed)}/s' if task.average_speed > 0 else '--')
        self.eta_label.setText(format_eta(task.eta_seconds))
        self.connections_label.setText(
            f'{task.active_connections} active / {len(task.segments)} segment(s)'
            if task.segments
            else ('1 active' if task.status in {DownloadStatus.CONNECTING, DownloadStatus.DOWNLOADING} else '--')
        )
        self.progress.setValue(int(task.progress * 10))
        self.progress.setFormat(f'{task.progress:.1f}%')
        self.graph.add_sample(task.speed)
        self.connection_map.set_segments(task.segments)

        self.segment_table.setRowCount(len(task.segments))
        for row, segment in enumerate(task.segments):
            state = (
                'Complete' if segment.completed else
                'Active' if segment.active else
                'Error' if segment.failed else
                'Waiting'
            )
            values = (
                str(segment.index + 1),
                f'{segment.start_byte:,} - {segment.end_byte:,}',
                format_bytes(segment.downloaded_bytes),
                f'{segment.progress:.1f}%',
                str(segment.retry_count),
                state,
            )
            for column, value in enumerate(values):
                self.segment_table.setItem(row, column, QTableWidgetItem(value))

        active = task.status in {
            DownloadStatus.CONNECTING,
            DownloadStatus.DOWNLOADING,
            DownloadStatus.MERGING,
            DownloadStatus.VERIFYING,
        }
        self.pause_button.setEnabled(active or task.status in {DownloadStatus.QUEUED, DownloadStatus.WAITING})
        self.resume_button.setEnabled(task.status in {
            DownloadStatus.PAUSED,
            DownloadStatus.FAILED,
            DownloadStatus.CANCELLED,
            DownloadStatus.QUEUED,
            DownloadStatus.WAITING,
        })
        self.cancel_button.setEnabled(task.status not in {DownloadStatus.COMPLETED, DownloadStatus.CANCELLED})
        self.open_button.setEnabled(task.status == DownloadStatus.COMPLETED and task.output_path.exists())
        self.folder_button.setEnabled(Path(task.destination).exists())

    def _pause(self) -> None:
        try:
            self.manager.pause(self.task_id)
        except Exception as exc:
            QMessageBox.warning(self, 'Pause Download', str(exc))

    def _resume(self) -> None:
        try:
            self.manager.resume(self.task_id)
        except Exception as exc:
            QMessageBox.warning(self, 'Resume Download', str(exc))

    def _cancel(self) -> None:
        try:
            self.manager.cancel(self.task_id)
        except Exception as exc:
            QMessageBox.warning(self, 'Cancel Download', str(exc))

    def _open_file(self) -> None:
        task = self.manager.get_download(self.task_id)
        if task and task.output_path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(task.output_path)))

    def _open_folder(self) -> None:
        task = self.manager.get_download(self.task_id)
        if task:
            Path(task.destination).mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(task.destination))))

    def _copy_url(self) -> None:
        task = self.manager.get_download(self.task_id)
        if task:
            QApplication.clipboard().setText(task.original_url or task.url)

    def _redownload(self) -> None:
        try:
            new_task = self.manager.redownload(self.task_id, auto_start=True)
            QMessageBox.information(
                self,
                'Redownload',
                f'A new download was created as:\n{new_task.filename}',
            )
        except Exception as exc:
            QMessageBox.warning(self, 'Redownload', str(exc))
