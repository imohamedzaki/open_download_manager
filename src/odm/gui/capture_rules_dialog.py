from __future__ import annotations
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QCheckBox,QDialog,QDialogButtonBox,QFormLayout,QGroupBox,QHBoxLayout,QInputDialog,QLabel,QLineEdit,QMessageBox,QPushButton,QSpinBox,QTableWidget,QTableWidgetItem,QVBoxLayout
from odm.integration.capture_policy import DEFAULT_INTERCEPT_EXTENSIONS
class CaptureRulesDialog(QDialog):
    def __init__(self,database,parent=None):
        super().__init__(parent);self.database=database;self.settings=QSettings();self.setWindowTitle('Browser Capture Rules');self.resize(760,620)
        self.extensions_edit=QLineEdit(self.settings.value('capture/extensions',','.join(DEFAULT_INTERCEPT_EXTENSIONS),type=str));self.excluded_edit=QLineEdit(self.settings.value('capture/excluded_domains','',type=str));self.min_size=QSpinBox();self.min_size.setRange(0,10_000_000);self.min_size.setSuffix(' KB');self.min_size.setValue(self.settings.value('capture/min_size_kb',0,type=int))
        self.unknown=QCheckBox('Intercept downloads with unknown/unlisted file types');self.unknown.setChecked(self.settings.value('capture/intercept_unknown',False,type=bool));self.media=QCheckBox('Intercept direct video/audio resources');self.media.setChecked(self.settings.value('capture/intercept_media',True,type=bool));self.manifests=QCheckBox('Capture HLS/DASH manifests (.m3u8 / .mpd)');self.manifests.setChecked(self.settings.value('capture/intercept_manifests',True,type=bool))
        form=QFormLayout();form.addRow('Intercept extensions:',self.extensions_edit);form.addRow('Excluded domains:',self.excluded_edit);form.addRow('Minimum known size:',self.min_size)
        gb=QGroupBox('Global Interception Rules');gl=QVBoxLayout(gb);gl.addLayout(form);gl.addWidget(self.unknown);gl.addWidget(self.media);gl.addWidget(self.manifests)
        self.table=QTableWidget(0,3);self.table.setHorizontalHeaderLabels(['ID','Domain','Action']);self.table.setColumnHidden(0,True)
        add=QPushButton('Add Site Rule');add.clicked.connect(self._add);remove=QPushButton('Remove Selected');remove.clicked.connect(self._remove);row=QHBoxLayout();row.addWidget(add);row.addWidget(remove);row.addStretch(1)
        sb=QGroupBox('Per-Site Overrides');sl=QVBoxLayout(sb);sl.addWidget(QLabel('Site rules override global rules. Intercept always hands matching site downloads to ODM; Ignore leaves them in the browser.'));sl.addWidget(self.table);sl.addLayout(row)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel);buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject)
        layout=QVBoxLayout(self);layout.addWidget(gb);layout.addWidget(sb,1);layout.addWidget(buttons);self._load()
    def accept(self):
        s=self.settings;s.setValue('capture/extensions',self.extensions_edit.text().strip());s.setValue('capture/excluded_domains',self.excluded_edit.text().strip());s.setValue('capture/min_size_kb',self.min_size.value());s.setValue('capture/intercept_unknown',self.unknown.isChecked());s.setValue('capture/intercept_media',self.media.isChecked());s.setValue('capture/intercept_manifests',self.manifests.isChecked());super().accept()
    def _load(self):
        rules=self.database.list_site_rules();self.table.setRowCount(len(rules))
        for row,r in enumerate(rules):
            self.table.setItem(row,0,QTableWidgetItem(str(r['id'])));self.table.setItem(row,1,QTableWidgetItem(r['domain']));self.table.setItem(row,2,QTableWidgetItem(r['action'].title()))
        self.table.resizeColumnsToContents()
    def _add(self):
        domain,ok=QInputDialog.getText(self,'Site Rule','Domain (example.com):')
        if not ok or not domain.strip():return
        action,ok=QInputDialog.getItem(self,'Site Rule Action','Action:',['Ignore','Intercept'],0,False)
        if not ok:return
        try:self.database.upsert_site_rule(domain.strip(),action.lower())
        except Exception as e:QMessageBox.warning(self,'Site Rule',str(e))
        self._load()
    def _remove(self):
        row=self.table.currentRow();item=self.table.item(row,0) if row>=0 else None
        if item:self.database.delete_site_rule(int(item.text()));self._load()
