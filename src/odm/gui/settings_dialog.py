from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSettings
from odm.runtime.startup import is_startup_enabled, set_startup_enabled

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)


class SettingsDialog(QDialog):
    CATEGORY_NAMES = ('Compressed', 'Documents', 'Music', 'Programs', 'Video', 'Other')

    def __init__(self, parent=None):
        super().__init__(parent)
        self.settings = QSettings()
        self.setWindowTitle('Open Download Manager Options')
        self.resize(760, 610)
        tabs = QTabWidget()

        downloads = QWidget()
        form = QFormLayout(downloads)
        self.directory = QLineEdit(
            self.settings.value(
                'downloads/default_directory',
                str(Path.home() / 'Downloads'),
                type=str,
            )
        )
        browse = QPushButton('Browse...')
        browse.clicked.connect(lambda: self._browse_into(self.directory))
        directory_row = QHBoxLayout()
        directory_row.addWidget(self.directory, 1)
        directory_row.addWidget(browse)

        self.connections = QSpinBox()
        self.connections.setRange(1, 32)
        self.connections.setValue(self.settings.value('downloads/connections', 8, type=int))
        self.active = QSpinBox()
        self.active.setRange(1, 20)
        self.active.setValue(self.settings.value('queue/max_active_downloads', 3, type=int))
        self.speed = QSpinBox()
        self.speed.setRange(0, 10_000_000)
        self.speed.setSuffix(' KB/s')
        self.speed.setSpecialValueText('Unlimited')
        self.speed.setValue(self.settings.value('speed/global_kbps', 0, type=int))
        self.adaptive = QCheckBox('Adaptive dynamic segmentation')
        self.adaptive.setChecked(self.settings.value('engine/adaptive_connections', True, type=bool))
        self.preallocate = QCheckBox('Preallocate final files')
        self.preallocate.setChecked(self.settings.value('engine/preallocate_output', True, type=bool))
        self.verify_resume = QCheckBox('Validate remote identity before resume')
        self.verify_resume.setChecked(self.settings.value('engine/verify_resume_identity', True, type=bool))

        form.addRow('Default download directory:', directory_row)
        form.addRow('Maximum connections per file:', self.connections)
        form.addRow('Simultaneous files:', self.active)
        form.addRow('Global speed limit:', self.speed)
        form.addRow('', self.adaptive)
        form.addRow('', self.preallocate)
        form.addRow('', self.verify_resume)
        tabs.addTab(downloads, 'Downloads & Engine')

        categories = QWidget()
        categories_layout = QVBoxLayout(categories)
        self.auto_route = QCheckBox('Automatically route downloads to category folders')
        self.auto_route.setChecked(self.settings.value('categories/auto_route', False, type=bool))
        categories_layout.addWidget(self.auto_route)

        note = QLabel(
            'When enabled for a download, ODM chooses the destination after the remote filename is known. '
            'Manual downloads can override this in the Add Download window.'
        )
        note.setWordWrap(True)
        categories_layout.addWidget(note)

        grid = QGridLayout()
        grid.addWidget(QLabel('Category'), 0, 0)
        grid.addWidget(QLabel('Destination'), 0, 1)
        self.category_edits = {}
        default_root = Path.home() / 'Downloads'

        for row, category in enumerate(self.CATEGORY_NAMES, start=1):
            default = default_root / category
            edit = QLineEdit(
                self.settings.value(
                    f'categories/{category.lower()}',
                    str(default),
                    type=str,
                )
            )
            button = QPushButton('Browse...')
            button.clicked.connect(lambda checked=False, target=edit: self._browse_into(target))
            grid.addWidget(QLabel(category), row, 0)
            grid.addWidget(edit, row, 1)
            grid.addWidget(button, row, 2)
            self.category_edits[category] = edit

        categories_layout.addLayout(grid)
        categories_layout.addStretch(1)
        tabs.addTab(categories, 'Categories')

        network = QWidget()
        network_form = QFormLayout(network)
        self.proxy_url = QLineEdit(self.settings.value('network/proxy_url', '', type=str))
        self.proxy_url.setPlaceholderText('http://proxy:8080 or socks5://127.0.0.1:1080')
        self.proxy_user = QLineEdit(self.settings.value('network/proxy_username', '', type=str))
        self.proxy_password = QLineEdit()
        self.proxy_password.setEchoMode(QLineEdit.EchoMode.Password)
        proxy_note = QLabel(
            'Proxy passwords are session-only and are not stored in QSettings or odm.db. SOCKS support uses PySocks.'
        )
        proxy_note.setWordWrap(True)
        network_form.addRow('Proxy URL:', self.proxy_url)
        network_form.addRow('Proxy username:', self.proxy_user)
        network_form.addRow('Proxy password:', self.proxy_password)
        network_form.addRow('', proxy_note)
        tabs.addTab(network, 'Network & Proxy')

        desktop = QWidget()
        desktop_form = QFormLayout(desktop)
        self.close_tray = QCheckBox('Close window to system tray')
        self.close_tray.setChecked(self.settings.value('ui/close_to_tray', True, type=bool))
        self.notifications = QCheckBox('Show completion notifications')
        self.notifications.setChecked(self.settings.value('ui/completion_notifications', True, type=bool))
        self.clipboard = QCheckBox('Monitor clipboard for HTTP/HTTPS URLs')
        self.clipboard.setChecked(self.settings.value('integration/clipboard_monitor', False, type=bool))
        self.browser = QCheckBox('Enable browser integration bridge')
        self.browser.setChecked(self.settings.value('integration/browser_bridge_enabled', True, type=bool))
        self.repeat_block = QCheckBox('Block repeated browser download requests')
        self.repeat_block.setChecked(self.settings.value('integration/repeat_block_enabled', True, type=bool))
        self.repeat_limit = QSpinBox();self.repeat_limit.setRange(2,20);self.repeat_limit.setValue(self.settings.value('integration/repeat_block_limit',3,type=int))
        self.repeat_window = QSpinBox();self.repeat_window.setRange(5,600);self.repeat_window.setSuffix(' seconds');self.repeat_window.setValue(self.settings.value('integration/repeat_block_window_seconds',30,type=int))
        self.repeat_minutes = QSpinBox();self.repeat_minutes.setRange(1,1440);self.repeat_minutes.setSuffix(' minutes');self.repeat_minutes.setValue(self.settings.value('integration/repeat_block_minutes',5,type=int))
        self.port = QSpinBox()
        self.port.setRange(1024, 65535)
        self.port.setValue(self.settings.value('integration/browser_bridge_port', 17654, type=int))
        for widget in (self.close_tray, self.notifications, self.clipboard, self.browser, self.repeat_block):
            desktop_form.addRow('', widget)
        desktop_form.addRow('Block after attempts:',self.repeat_limit)
        desktop_form.addRow('Repeat detection window:',self.repeat_window)
        desktop_form.addRow('Block repeated URL for:',self.repeat_minutes)
        desktop_form.addRow('Browser bridge port:', self.port)
        tabs.addTab(desktop, 'Desktop & Integration')
        self.start_with_windows_check = QCheckBox("Start Open Download Manager with Windows")
        self.start_with_windows_check.setChecked(is_startup_enabled())


        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(tabs)
        layout.addWidget(self.start_with_windows_check)
        layout.addWidget(buttons)

    def accept(self):
        settings = self.settings
        settings.setValue('downloads/default_directory', self.directory.text().strip())
        settings.setValue('downloads/connections', self.connections.value())
        settings.setValue('queue/max_active_downloads', self.active.value())
        settings.setValue('speed/global_kbps', self.speed.value())
        settings.setValue('engine/adaptive_connections', self.adaptive.isChecked())
        settings.setValue('engine/preallocate_output', self.preallocate.isChecked())
        settings.setValue('engine/verify_resume_identity', self.verify_resume.isChecked())
        settings.setValue('categories/auto_route', self.auto_route.isChecked())
        for category, edit in self.category_edits.items():
            settings.setValue(f'categories/{category.lower()}', edit.text().strip())
        settings.setValue('network/proxy_url', self.proxy_url.text().strip())
        settings.setValue('network/proxy_username', self.proxy_user.text().strip())
        settings.setValue('ui/close_to_tray', self.close_tray.isChecked())
        settings.setValue('ui/completion_notifications', self.notifications.isChecked())
        settings.setValue('integration/clipboard_monitor', self.clipboard.isChecked())
        settings.setValue('integration/browser_bridge_enabled', self.browser.isChecked())
        settings.setValue('integration/repeat_block_enabled',self.repeat_block.isChecked())
        settings.setValue('integration/repeat_block_limit',self.repeat_limit.value())
        settings.setValue('integration/repeat_block_window_seconds',self.repeat_window.value())
        settings.setValue('integration/repeat_block_minutes',self.repeat_minutes.value())
        settings.setValue('integration/browser_bridge_port', self.port.value())
        set_startup_enabled(self.start_with_windows_check.isChecked())
        super().accept()

    def network_values(self):
        return {
            'proxy_url': self.proxy_url.text().strip(),
            'proxy_username': self.proxy_user.text().strip(),
            'proxy_password': self.proxy_password.text(),
        }

    def category_values(self):
        return {
            category: edit.text().strip()
            for category, edit in self.category_edits.items()
        }

    def _browse_into(self, edit: QLineEdit):
        path = QFileDialog.getExistingDirectory(
            self,
            'Choose Download Directory',
            edit.text() or str(Path.home()),
        )
        if path:
            edit.setText(path)
