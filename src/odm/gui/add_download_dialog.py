from __future__ import annotations
from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
    QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox,
    QTabWidget, QVBoxLayout, QWidget,
)


class AddDownloadDialog(QDialog):
    def __init__(self, parent=None, initial_url: str | None = None, *, initial_filename: str = '', browser_capture: bool = False):
        super().__init__(parent)
        self.settings = QSettings()
        self.setWindowTitle('Confirm Browser Download' if browser_capture else 'Download File Info')
        self.resize(650, 510)

        tabs = QTabWidget()

        # General
        general = QWidget(); form = QFormLayout(general)
        self.url_edit = QLineEdit()
        candidate = (initial_url or QApplication.clipboard().text()).strip()
        if candidate.startswith(('http://','https://')): self.url_edit.setText(candidate)
        self.filename_edit = QLineEdit(Path(str(initial_filename).replace('\\','/')).name)
        self.destination_edit = QLineEdit(self.settings.value('downloads/default_directory', str(Path.home()/'Downloads'), type=str))
        browse = QPushButton('Browse...'); browse.clicked.connect(self._browse)
        destination_row = QHBoxLayout(); destination_row.addWidget(self.destination_edit,1); destination_row.addWidget(browse)
        self.connections = QSpinBox(); self.connections.setRange(1,32); self.connections.setValue(self.settings.value('downloads/connections',8,type=int))
        self.priority = QComboBox(); self.priority.addItems(['Normal','High','Low'])
        self.start_now = QCheckBox('Start downloading immediately'); self.start_now.setChecked(True)
        self.auto_category = QCheckBox('Automatically route to the configured category folder'); self.auto_category.setChecked(self.settings.value('categories/auto_route',False,type=bool))
        if browser_capture:
            notice=QLabel('A browser page requested this download. Review the URL and choose where to save it before continuing.');notice.setWordWrap(True);form.addRow('',notice)
        form.addRow('URL:',self.url_edit); form.addRow('File name:',self.filename_edit); form.addRow('Save to:',destination_row); form.addRow('Maximum connections:',self.connections); form.addRow('Priority:',self.priority); form.addRow('',self.start_now); form.addRow('',self.auto_category)
        tabs.addTab(general,'General')

        # Engine / integrity
        engine = QWidget(); eform = QFormLayout(engine)
        self.adaptive = QCheckBox('Use adaptive dynamic segmentation'); self.adaptive.setChecked(self.settings.value('engine/adaptive_connections',True,type=bool))
        self.preallocate = QCheckBox('Preallocate final file when practical'); self.preallocate.setChecked(self.settings.value('engine/preallocate_output',True,type=bool))
        self.verify_resume = QCheckBox('Validate ETag / Last-Modified before resuming'); self.verify_resume.setChecked(self.settings.value('engine/verify_resume_identity',True,type=bool))
        self.checksum_algo = QComboBox(); self.checksum_algo.addItems(['None','SHA256','SHA512','SHA1','MD5'])
        self.checksum_expected = QLineEdit(); self.checksum_expected.setPlaceholderText('Optional expected checksum hex digest')
        eform.addRow('',self.adaptive); eform.addRow('',self.preallocate); eform.addRow('',self.verify_resume); eform.addRow('Checksum:',self.checksum_algo); eform.addRow('Expected digest:',self.checksum_expected)
        tabs.addTab(engine,'Engine & Integrity')

        # Basic auth
        auth = QWidget(); aform = QFormLayout(auth)
        self.username = QLineEdit(); self.password = QLineEdit(); self.password.setEchoMode(QLineEdit.EchoMode.Password)
        note = QLabel('HTTP Basic credentials are kept only in the running ODM session. Passwords are not written to odm.db.'); note.setWordWrap(True)
        aform.addRow('Username:',self.username); aform.addRow('Password:',self.password); aform.addRow('',note)
        tabs.addTab(auth,'Authentication')

        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject)
        layout=QVBoxLayout(self);layout.addWidget(tabs);layout.addWidget(buttons)

    def accept(self):
        if not self.url_edit.text().strip().startswith(('http://','https://')):
            self.url_edit.setFocus(); return
        if not self.destination_edit.text().strip(): self.destination_edit.setFocus(); return
        super().accept()

    def values(self):
        algo=self.checksum_algo.currentText().lower()
        return {
            'url':self.url_edit.text().strip(),'destination':self.destination_edit.text().strip(),
            'suggested_filename':self.filename_edit.text().strip(),
            'connections':self.connections.value(),'priority':self.priority.currentText().lower(),'auto_start':self.start_now.isChecked(),
            'adaptive_connections':self.adaptive.isChecked(),'preallocate_output':self.preallocate.isChecked(),
            'verify_resume_identity':self.verify_resume.isChecked(),'checksum_algorithm':'' if algo=='none' else algo,
            'checksum_expected':self.checksum_expected.text().strip(),'auth_username':self.username.text().strip(),'auth_password':self.password.text(),'auto_category':self.auto_category.isChecked(),
        }

    def _browse(self):
        p=QFileDialog.getExistingDirectory(self,'Choose Download Directory',self.destination_edit.text())
        if p:self.destination_edit.setText(p)
