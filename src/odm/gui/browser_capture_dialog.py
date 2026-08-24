from __future__ import annotations
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QAbstractItemView,QComboBox,QDialog,QDialogButtonBox,QHBoxLayout,QLabel,QLineEdit,QMessageBox,QPushButton,QTableWidget,QTableWidgetItem,QVBoxLayout
from .formatting import format_bytes
from odm.grabber.batch import export_urls
from .media_download_dialog import MediaDownloadDialog

class BrowserCaptureDialog(QDialog):
    def __init__(self,manager,parent=None):
        super().__init__(parent);self.manager=manager;self.database=manager.database;self.settings=QSettings();self.rows=[];self.setWindowTitle('Browser Resource Capture');self.resize(1080,650)
        self.search=QLineEdit();self.search.setPlaceholderText('Filter filename, page or URL...');self.search.textChanged.connect(self.refresh);self.type=QComboBox();self.type.addItems(['All','Video','Audio','Manifest','Archive','Program','Document','Other']);self.type.currentTextChanged.connect(self.refresh)
        filters=QHBoxLayout();filters.addWidget(QLabel('Search:'));filters.addWidget(self.search,1);filters.addWidget(QLabel('Type:'));filters.addWidget(self.type)
        self.table=QTableWidget(0,7);self.table.setHorizontalHeaderLabels(['Type','File / Resource','Size','Source','Browser','Page','URL']);self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection);self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);self.table.horizontalHeader().setStretchLastSection(True);self.table.doubleClicked.connect(lambda _:self.open_or_download())
        refresh=QPushButton('Refresh');refresh.clicked.connect(self.refresh);download=QPushButton('Download Selected');download.clicked.connect(self.download_selected);media=QPushButton('Open Manifest in Media Downloader');media.clicked.connect(self.open_manifest);clear=QPushButton('Clear Discovery List');clear.clicked.connect(self.clear);actions=QHBoxLayout();actions.addWidget(refresh);actions.addWidget(download);actions.addWidget(media);actions.addStretch(1);actions.addWidget(clear)
        note=QLabel('Phase 8 can open discovered .m3u8/.mpd manifests in the Media Downloader for quality/track analysis and legitimate non-protected stream assembly.');note.setWordWrap(True)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close);buttons.rejected.connect(self.reject);layout=QVBoxLayout(self);layout.addLayout(filters);layout.addWidget(note);layout.addWidget(self.table,1);layout.addLayout(actions);layout.addWidget(buttons);self.refresh()
    def refresh(self):
        query=self.search.text().strip().lower();kind=self.type.currentText();items=[]
        for r in self.database.list_browser_resources():
            if kind!='All' and r['resource_type']!=kind:continue
            text=' '.join([str(r.get('filename','')),str(r.get('url','')),str(r.get('page_title','')),str(r.get('page_url',''))]).lower()
            if query and query not in text:continue
            items.append(r)
        self.rows=items;self.table.setRowCount(len(items))
        for row,r in enumerate(items):
            filename=r.get('filename') or str(r.get('url','')).split('/')[-1] or '(resource)';values=[r.get('resource_type','Other'),filename,format_bytes(r.get('size_bytes',0)) if r.get('size_bytes',0) else '--',r.get('resource_source',''),r.get('source_browser',''),r.get('page_title') or r.get('page_url',''),r.get('url','')]
            for col,value in enumerate(values):self.table.setItem(row,col,QTableWidgetItem(str(value)))
        self.table.resizeColumnsToContents();self.table.setColumnWidth(6,380)
    def selected_rows(self):return sorted({i.row() for i in self.table.selectionModel().selectedRows()})
    def open_or_download(self):
        rows=self.selected_rows()
        if len(rows)==1 and self.rows[rows[0]].get('resource_type')=='Manifest':self.open_manifest()
        else:self.download_selected()
    def open_manifest(self):
        rows=self.selected_rows()
        if len(rows)!=1:
            QMessageBox.information(self,'Media Downloader','Select one manifest resource.');return
        resource=self.rows[rows[0]]
        if resource.get('resource_type')!='Manifest' and not str(resource.get('url','')).lower().split('?',1)[0].endswith(('.m3u8','.mpd')):
            QMessageBox.information(self,'Media Downloader','The selected resource is not recognized as an HLS/DASH manifest.');return
        MediaDownloadDialog(self.database,self,initial_url=resource.get('url','')).exec()
    def download_selected(self):
        rows=self.selected_rows()
        if not rows:return
        destination=self.settings.value('downloads/default_directory','downloads',type=str);connections=self.settings.value('downloads/connections',8,type=int);created=0;errors=[]
        for row in rows:
            resource=self.rows[row]
            if resource.get('resource_type')=='Manifest':
                errors.append(f"{resource.get('filename') or resource.get('url')}: use Media Downloader for manifests")
                continue
            try:self.manager.add_discovered_resource(resource,destination=destination,connections=connections,auto_start=True);created+=1
            except Exception as e:errors.append(str(e))
        if errors:QMessageBox.warning(self,'Browser Resources',f'Started {created} download(s).\n\n'+'\n'.join(errors[:5]))
        else:QMessageBox.information(self,'Browser Resources',f'Started {created} download(s).')
        self.refresh()
    def clear(self):
        if QMessageBox.question(self,'Clear Browser Resources','Clear all discovered browser resources?\n\nThis does not delete downloaded files or download history.')==QMessageBox.StandardButton.Yes:self.database.clear_browser_resources();self.refresh()
