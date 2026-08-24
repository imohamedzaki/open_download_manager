from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QDateTime, QSettings
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from odm.core.download_task import DownloadPriority
from odm.core.manager import DownloadManager


class NewScheduleDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Schedule Download')
        self.setMinimumWidth(580)
        self.url = QLineEdit()
        self.destination = QLineEdit(str(Path.home() / 'Downloads'))
        browse = QPushButton('Browse...')
        browse.clicked.connect(self._browse)
        destination_row = QHBoxLayout()
        destination_row.addWidget(self.destination, 1)
        destination_row.addWidget(browse)
        self.connections = QSpinBox()
        self.connections.setRange(1, 32)
        self.connections.setValue(8)
        self.priority = QComboBox()
        self.priority.addItems(['Normal', 'High', 'Low'])
        self.start = QDateTimeEdit()
        self.start.setCalendarPopup(True)
        self.start.setDisplayFormat('yyyy-MM-dd HH:mm')
        self.start.setDateTime(QDateTime.currentDateTime().addSecs(300))

        form = QFormLayout()
        form.addRow('URL:', self.url)
        form.addRow('Save to:', destination_row)
        form.addRow('Connections:', self.connections)
        form.addRow('Priority:', self.priority)
        form.addRow('Start at:', self.start)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def accept(self):
        if not self.url.text().strip().startswith(('http://', 'https://')):
            self.url.setFocus()
            return
        super().accept()

    def _browse(self):
        path = QFileDialog.getExistingDirectory(
            self,
            'Choose Download Directory',
            self.destination.text(),
        )
        if path:
            self.destination.setText(path)

    def values(self):
        return {
            'url': self.url.text().strip(),
            'destination': self.destination.text().strip(),
            'connections': self.connections.value(),
            'priority': DownloadPriority[self.priority.currentText().upper()],
            'start_at': self.start.dateTime().toPython(),
        }


class SchedulerDialog(QDialog):
    ACTIONS = {
        'Do nothing': 'none',
        'Exit Open Download Manager': 'exit',
        'Put computer to sleep': 'sleep',
        'Shut down computer': 'shutdown',
    }

    def __init__(self, manager: DownloadManager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.settings = QSettings()
        self.setWindowTitle('Download Scheduler')
        self.resize(920, 560)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ['ID', 'Start At', 'URL', 'Destination', 'Connections', 'Status']
        )
        self.table.setSelectionBehavior(self.table.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(self.table.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setStretchLastSection(True)

        add = QPushButton('Add Schedule')
        delete = QPushButton('Delete')
        refresh = QPushButton('Refresh')
        add.clicked.connect(self.add_schedule)
        delete.clicked.connect(self.delete_schedule)
        refresh.clicked.connect(self.refresh)

        row = QHBoxLayout()
        row.addWidget(add)
        row.addWidget(delete)
        row.addWidget(refresh)
        row.addStretch(1)

        completion_box = QGroupBox('Queue Completion')
        completion_form = QFormLayout(completion_box)
        self.completion_enabled = QCheckBox('Run an action when all active and queued downloads finish')
        self.completion_enabled.setChecked(
            self.settings.value('scheduler/completion_enabled', False, type=bool)
        )
        self.completion_action = QComboBox()
        for label, value in self.ACTIONS.items():
            self.completion_action.addItem(label, value)
        configured = self.settings.value('scheduler/completion_action', 'none', type=str)
        index = self.completion_action.findData(configured)
        self.completion_action.setCurrentIndex(max(0, index))
        note = QLabel(
            'Sleep and shutdown require confirmation when the queue finishes. '
            'ODM never enables these actions by default.'
        )
        note.setWordWrap(True)
        completion_form.addRow('', self.completion_enabled)
        completion_form.addRow('After queue completion:', self.completion_action)
        completion_form.addRow('', note)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Close
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).clicked.connect(self.save_settings)
        buttons.rejected.connect(self.close)

        layout = QVBoxLayout(self)
        layout.addWidget(self.table, 1)
        layout.addLayout(row)
        layout.addWidget(completion_box)
        layout.addWidget(buttons)
        self.refresh()

    def refresh(self):
        rows = self.manager.database.list_schedules()
        self.table.setRowCount(len(rows))
        for row, schedule in enumerate(rows):
            values = [
                str(schedule['id']),
                schedule['start_at'].replace('T', ' ')[:16],
                schedule['url'],
                schedule['destination'],
                str(schedule['connections']),
                schedule['status'],
            ]
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(value))
        self.table.resizeColumnsToContents()

    def add_schedule(self):
        dialog = NewScheduleDialog(self)
        if dialog.exec() != dialog.DialogCode.Accepted:
            return
        values = dialog.values()
        self.manager.database.add_schedule(
            values['url'],
            values['destination'],
            values['connections'],
            values['priority'].value,
            values['start_at'],
        )
        self.refresh()

    def delete_schedule(self):
        row = self.table.currentRow()
        if row < 0:
            return
        schedule_id = int(self.table.item(row, 0).text())
        self.manager.database.delete_schedule(schedule_id)
        self.refresh()

    def save_settings(self):
        self.settings.setValue('scheduler/completion_enabled', self.completion_enabled.isChecked())
        self.settings.setValue('scheduler/completion_action', self.completion_action.currentData())
