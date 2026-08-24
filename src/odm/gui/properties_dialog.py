from __future__ import annotations
from PySide6.QtWidgets import QCheckBox,QComboBox,QDialog,QDialogButtonBox,QFormLayout,QLabel,QLineEdit,QSpinBox,QTabWidget,QVBoxLayout,QWidget
from odm.core.download_task import DownloadPriority,DownloadTask

class PropertiesDialog(QDialog):
    def __init__(self,task:DownloadTask,active:bool=False,parent=None):
        super().__init__(parent);self.task=task;self.setWindowTitle('Download Properties');self.resize(620,500)
        tabs=QTabWidget()
        general=QWidget();f=QFormLayout(general);self.file=QLabel(task.filename);self.url=QLabel(task.final_url or task.url);self.url.setWordWrap(True);self.destination=QLabel(task.destination)
        self.connections=QSpinBox();self.connections.setRange(1,32);self.connections.setValue(task.max_connections);self.connections.setEnabled(not active)
        self.priority=QComboBox();self.priority.addItems(['Low','Normal','High']);self.priority.setCurrentText(task.priority.name.title())
        self.speed=QSpinBox();self.speed.setRange(0,10_000_000);self.speed.setSuffix(' KB/s');self.speed.setSpecialValueText('Use global limit');self.speed.setValue(task.speed_limit_bps//1024)
        self.description=QLineEdit(task.description)
        f.addRow('File:',self.file);f.addRow('URL:',self.url);f.addRow('Save to:',self.destination);f.addRow('Maximum connections:',self.connections);f.addRow('Priority:',self.priority);f.addRow('Speed limit:',self.speed);f.addRow('Description:',self.description);tabs.addTab(general,'General')
        engine=QWidget();ef=QFormLayout(engine);self.adaptive=QCheckBox('Adaptive dynamic segmentation');self.adaptive.setChecked(task.adaptive_connections);self.preallocate=QCheckBox('Preallocate final file');self.preallocate.setChecked(task.preallocate_output);self.verify_resume=QCheckBox('Validate ETag / Last-Modified before resuming');self.verify_resume.setChecked(task.verify_resume_identity)
        self.algo=QComboBox();self.algo.addItems(['None','SHA256','SHA512','SHA1','MD5']);self.algo.setCurrentText(task.checksum_algorithm.upper() if task.checksum_algorithm else 'None');self.expected=QLineEdit(task.checksum_expected);self.actual=QLabel(task.checksum_actual or '--');self.checkstatus=QLabel(task.checksum_status or '--')
        ef.addRow('',self.adaptive);ef.addRow('',self.preallocate);ef.addRow('',self.verify_resume);ef.addRow('Checksum:',self.algo);ef.addRow('Expected:',self.expected);ef.addRow('Actual:',self.actual);ef.addRow('Status:',self.checkstatus);tabs.addTab(engine,'Engine & Integrity')
        auth=QWidget();af=QFormLayout(auth);self.username=QLineEdit(task.auth_username);self.password=QLineEdit();self.password.setEchoMode(QLineEdit.EchoMode.Password);note=QLabel('Password is session-only. Leave blank to keep no new password.');note.setWordWrap(True);af.addRow('HTTP Basic username:',self.username);af.addRow('Password:',self.password);af.addRow('',note);tabs.addTab(auth,'Authentication')
        b=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel);b.accepted.connect(self.accept);b.rejected.connect(self.reject);layout=QVBoxLayout(self);layout.addWidget(tabs);layout.addWidget(b)
    def values(self):
        algo=self.algo.currentText().lower();return {'connections':self.connections.value(),'priority':DownloadPriority[self.priority.currentText().upper()],'speed_limit_bps':self.speed.value()*1024,'description':self.description.text().strip(),'adaptive_connections':self.adaptive.isChecked(),'preallocate_output':self.preallocate.isChecked(),'verify_resume_identity':self.verify_resume.isChecked(),'checksum_algorithm':'' if algo=='none' else algo,'checksum_expected':self.expected.text().strip(),'auth_username':self.username.text().strip(),'auth_password':self.password.text()}
