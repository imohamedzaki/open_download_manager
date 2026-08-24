from __future__ import annotations

from pathlib import Path
from threading import Event

from PySide6.QtCore import QSettings,QThread,Signal,Qt
from PySide6.QtWidgets import (
    QAbstractItemView,QCheckBox,QDialog,QDialogButtonBox,QFileDialog,QFormLayout,QGroupBox,QHBoxLayout,QLabel,QLineEdit,
    QMessageBox,QProgressBar,QPushButton,QSpinBox,QSplitter,QTableWidget,QTableWidgetItem,QVBoxLayout,QWidget
)

from odm.grabber.crawler import DEFAULT_RESOURCE_EXTENSIONS
from odm.grabber.manager import GrabberManager


class NewGrabberProjectDialog(QDialog):
    def __init__(self,parent=None):
        super().__init__(parent);self.settings=QSettings();self.setWindowTitle('New Grabber Project');self.resize(680,560)
        self.name=QLineEdit('Website Grabber Project');self.url=QLineEdit();self.url.setPlaceholderText('https://example.com/')
        self.destination=QLineEdit(self.settings.value('downloads/default_directory',str(Path.home()/'Downloads'),type=str))
        browse=QPushButton('Browse...');browse.clicked.connect(self._browse);dest=QHBoxLayout();dest.addWidget(self.destination,1);dest.addWidget(browse)
        self.depth=QSpinBox();self.depth.setRange(0,10);self.depth.setValue(2)
        self.pages=QSpinBox();self.pages.setRange(1,10000);self.pages.setValue(100)
        self.same_domain=QCheckBox('Stay on the starting domain');self.same_domain.setChecked(True)
        self.robots=QCheckBox('Respect robots.txt');self.robots.setChecked(True)
        self.extensions=QLineEdit(','.join(sorted(DEFAULT_RESOURCE_EXTENSIONS)))
        self.include=QLineEdit();self.include.setPlaceholderText('Optional, comma-separated: /releases/, *.pdf')
        self.exclude=QLineEdit();self.exclude.setPlaceholderText('Optional, comma-separated: /logout, /private/')
        form=QFormLayout();form.addRow('Project name:',self.name);form.addRow('Start URL:',self.url);form.addRow('Save downloads to:',dest);form.addRow('Maximum depth:',self.depth);form.addRow('Maximum pages:',self.pages);form.addRow('Resource extensions:',self.extensions);form.addRow('Include patterns:',self.include);form.addRow('Exclude patterns:',self.exclude)
        options=QGroupBox('Crawler Safety & Scope');opts=QVBoxLayout(options);opts.addWidget(self.same_domain);opts.addWidget(self.robots)
        note=QLabel('The grabber only follows HTTP/HTTPS links, applies page/depth limits, and can obey robots.txt. It does not submit forms or authenticate into websites automatically.');note.setWordWrap(True)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject)
        layout=QVBoxLayout(self);layout.addLayout(form);layout.addWidget(options);layout.addWidget(note);layout.addWidget(buttons)
    def _browse(self):
        value=QFileDialog.getExistingDirectory(self,'Download Directory',self.destination.text());
        if value:self.destination.setText(value)
    def values(self):
        split=lambda text:[x.strip() for x in text.split(',') if x.strip()]
        return {'name':self.name.text().strip(),'start_url':self.url.text().strip(),'destination':self.destination.text().strip(),'max_depth':self.depth.value(),'max_pages':self.pages.value(),'same_domain':self.same_domain.isChecked(),'respect_robots':self.robots.isChecked(),'extensions':split(self.extensions.text()),'include_patterns':split(self.include.text()),'exclude_patterns':split(self.exclude.text())}


class GrabberScanThread(QThread):
    progress=Signal(int,int,str);finished_result=Signal(object,object,object);failed=Signal(str)
    def __init__(self,grabber,project_id,parent=None):
        super().__init__(parent);self.grabber=grabber;self.project_id=project_id;self.cancel_event=Event()
    def run(self):
        try:
            project,rows,errors=self.grabber.scan_project(self.project_id,progress_callback=lambda p,r,u:self.progress.emit(p,r,u),cancel_event=self.cancel_event)
            self.finished_result.emit(project,rows,errors)
        except Exception as exc:self.failed.emit(str(exc))
    def cancel(self):self.cancel_event.set()


class GrabberProjectsDialog(QDialog):
    def __init__(self,download_manager,parent=None):
        super().__init__(parent);self.download_manager=download_manager;self.grabber=GrabberManager(download_manager.database,download_manager);self.worker=None
        self.setWindowTitle('Grabber Projects');self.resize(1180,720)
        self.projects=QTableWidget(0,6);self.projects.setHorizontalHeaderLabels(['Project','Start URL','Status','Pages','Resources','Updated']);self.projects.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);self.projects.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);self.projects.itemSelectionChanged.connect(self._project_changed)
        self.resources=QTableWidget(0,6);self.resources.setHorizontalHeaderLabels(['Type','File','Extension','Source Page','Download','URL']);self.resources.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);self.resources.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection);self.resources.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        splitter=QSplitter(Qt.Orientation.Vertical);splitter.addWidget(self.projects);splitter.addWidget(self.resources);splitter.setSizes([230,390])
        self.status=QLabel('Ready');self.progress=QProgressBar();self.progress.setRange(0,0);self.progress.hide()
        new=QPushButton('New Project');new.clicked.connect(self.new_project);scan=QPushButton('Scan / Rescan');scan.clicked.connect(self.scan_selected);cancel=QPushButton('Cancel Scan');cancel.clicked.connect(self.cancel_scan);queue=QPushButton('Download Selected');queue.clicked.connect(self.queue_selected);export=QPushButton('Export URLs...');export.clicked.connect(self.export_urls);delete=QPushButton('Delete Project');delete.clicked.connect(self.delete_project)
        buttons=QHBoxLayout();
        for b in (new,scan,cancel,queue,export):buttons.addWidget(b)
        buttons.addStretch(1);buttons.addWidget(delete)
        close=QDialogButtonBox(QDialogButtonBox.StandardButton.Close);close.rejected.connect(self.reject)
        layout=QVBoxLayout(self);layout.addLayout(buttons);layout.addWidget(splitter,1);layout.addWidget(self.status);layout.addWidget(self.progress);layout.addWidget(close)
        self.refresh_projects()
    def current_project(self):
        row=self.projects.currentRow();
        if row<0:return None
        item=self.projects.item(row,0);return self.grabber.database.load_grabber_project(item.data(Qt.ItemDataRole.UserRole)) if item else None
    def refresh_projects(self):
        rows=self.grabber.database.list_grabber_projects();self.projects.setRowCount(len(rows))
        for r,p in enumerate(rows):
            vals=[p['name'],p['start_url'],p['status'],str(p['pages_scanned']),str(p['resources_found']),p['updated_at'][:19].replace('T',' ')]
            for c,v in enumerate(vals):
                item=QTableWidgetItem(v);item.setData(Qt.ItemDataRole.UserRole,p['id']);self.projects.setItem(r,c,item)
        self.projects.resizeColumnsToContents();self.projects.setColumnWidth(1,380)
        if rows and self.projects.currentRow()<0:self.projects.selectRow(0)
    def _project_changed(self):
        project=self.current_project();self.resources.setRowCount(0)
        if not project:return
        rows=self.grabber.database.list_grabber_resources(project['id']);self.resources.setRowCount(len(rows))
        for r,x in enumerate(rows):
            vals=[x['resource_type'],x['filename'],x['extension'],x['source_page'],'Queued' if x['download_task_id'] else '',x['url']]
            for c,v in enumerate(vals):
                item=QTableWidgetItem(str(v));item.setData(Qt.ItemDataRole.UserRole,x['id']);self.resources.setItem(r,c,item)
        self.resources.resizeColumnsToContents();self.resources.setColumnWidth(3,300);self.resources.setColumnWidth(5,420)
        self.status.setText(f"{project['pages_scanned']} pages scanned • {len(rows)} resources" + (f" • {project['error_message'].splitlines()[0]}" if project['error_message'] else ''))
    def new_project(self):
        dialog=NewGrabberProjectDialog(self)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        try:self.grabber.create_project(**dialog.values())
        except Exception as exc:QMessageBox.warning(self,'Grabber Project',str(exc));return
        self.refresh_projects()
    def scan_selected(self):
        project=self.current_project()
        if not project or (self.worker and self.worker.isRunning()):return
        self.progress.show();self.status.setText('Starting scan...');self.worker=GrabberScanThread(self.grabber,project['id'],self);self.worker.progress.connect(lambda p,r,u:self.status.setText(f'Pages {p} • Resources {r} • {u}'));self.worker.finished_result.connect(self._scan_done);self.worker.failed.connect(self._scan_failed);self.worker.start()
    def cancel_scan(self):
        if self.worker and self.worker.isRunning():self.worker.cancel();self.status.setText('Cancelling scan...')
    def _scan_done(self,project,rows,errors):
        self.progress.hide();self.status.setText(f"Scan complete • {len(rows)} resources" + (f" • {len(errors)} warning(s)" if errors else ''));self.worker=None;self.refresh_projects();self._project_changed()
    def _scan_failed(self,message):
        self.progress.hide();self.worker=None;QMessageBox.warning(self,'Grabber Scan',message);self.refresh_projects()
    def queue_selected(self):
        ids=[]
        for idx in self.resources.selectionModel().selectedRows():
            item=self.resources.item(idx.row(),0)
            if item:ids.append(int(item.data(Qt.ItemDataRole.UserRole)))
        if not ids:return
        created,errors=self.grabber.queue_resources(ids,auto_start=True,connections=8);self._project_changed()
        QMessageBox.information(self,'Grabber',f'Queued {len(created)} download(s).' + (f'\nFailed: {len(errors)}' if errors else ''))
    def export_urls(self):
        project=self.current_project()
        if not project:return
        path,_=QFileDialog.getSaveFileName(self,'Export Grabber URLs',f"{project['name']}.txt",'Text files (*.txt)')
        if path:self.grabber.export_project_urls(project['id'],path)
    def delete_project(self):
        project=self.current_project()
        if not project:return
        if QMessageBox.question(self,'Delete Grabber Project',f"Delete '{project['name']}' and its discovery list?")!=QMessageBox.StandardButton.Yes:return
        self.grabber.database.delete_grabber_project(project['id']);self.refresh_projects();self.resources.setRowCount(0)
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning():
            if QMessageBox.question(self,'Grabber Scan','A scan is running. Cancel it and close?')!=QMessageBox.StandardButton.Yes:event.ignore();return
            self.worker.cancel();self.worker.wait(2500)
        event.accept()
