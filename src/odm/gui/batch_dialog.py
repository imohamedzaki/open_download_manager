from __future__ import annotations

from pathlib import Path
from PySide6.QtCore import QSettings,QThread,Signal
from PySide6.QtWidgets import (
    QCheckBox,QDialog,QDialogButtonBox,QFileDialog,QFormLayout,QHBoxLayout,QLabel,QLineEdit,QMessageBox,QPlainTextEdit,
    QProgressBar,QPushButton,QSpinBox,QTabWidget,QVBoxLayout,QWidget
)
from odm.grabber.batch import BatchPatternError,deduplicate_urls,expand_numbered_pattern,export_urls,import_urls,parse_url_text


class BatchQueueWorker(QThread):
    progress=Signal(int,int,str);done=Signal(int,object)
    def __init__(self,manager,urls,destination,connections,auto_start,parent=None):
        super().__init__(parent);self.manager=manager;self.urls=urls;self.destination=destination;self.connections=connections;self.auto_start=auto_start;self._stop=False
    def run(self):
        created=0;errors=[]
        for index,url in enumerate(self.urls,1):
            if self._stop:break
            self.progress.emit(index,len(self.urls),url)
            try:self.manager.add_download(url,self.destination,self.connections,auto_start=self.auto_start,source='batch',description='Batch download',auto_category=True);created+=1
            except Exception as exc:errors.append((url,str(exc)))
        self.done.emit(created,errors)
    def cancel(self):self._stop=True


class BatchDownloadsDialog(QDialog):
    def __init__(self,manager,parent=None):
        super().__init__(parent);self.manager=manager;self.settings=QSettings();self.worker=None;self.setWindowTitle('Batch Downloads');self.resize(820,680)
        tabs=QTabWidget();tabs.addTab(self._sequence_tab(),'Numbered Sequence');tabs.addTab(self._list_tab(),'URL List / Import')
        self.destination=QLineEdit(self.settings.value('downloads/default_directory',str(Path.home()/'Downloads'),type=str));browse=QPushButton('Browse...');browse.clicked.connect(self._browse);destrow=QHBoxLayout();destrow.addWidget(self.destination,1);destrow.addWidget(browse)
        self.connections=QSpinBox();self.connections.setRange(1,32);self.connections.setValue(self.settings.value('downloads/connections',8,type=int));self.start_now=QCheckBox('Start downloads immediately');self.start_now.setChecked(True)
        form=QFormLayout();form.addRow('Save to:',destrow);form.addRow('Connections per file:',self.connections);form.addRow('',self.start_now)
        self.progress=QProgressBar();self.progress.hide();self.status=QLabel('Ready')
        queue=QPushButton('Add Current List to ODM');queue.clicked.connect(self.queue_current);cancel=QPushButton('Cancel Batch');cancel.clicked.connect(self.cancel_batch);buttons=QHBoxLayout();buttons.addWidget(queue);buttons.addWidget(cancel);buttons.addStretch(1)
        close=QDialogButtonBox(QDialogButtonBox.StandardButton.Close);close.rejected.connect(self.reject)
        layout=QVBoxLayout(self);layout.addWidget(tabs,1);layout.addLayout(form);layout.addLayout(buttons);layout.addWidget(self.progress);layout.addWidget(self.status);layout.addWidget(close)
    def _sequence_tab(self):
        w=QWidget();layout=QVBoxLayout(w);self.template=QLineEdit('https://example.com/file{num:03d}.zip');self.start=QSpinBox();self.start.setRange(-1000000,1000000);self.start.setValue(1);self.end=QSpinBox();self.end.setRange(-1000000,1000000);self.end.setValue(10);self.step=QSpinBox();self.step.setRange(-100000,100000);self.step.setValue(1);self.width=QSpinBox();self.width.setRange(0,12);self.width.setValue(0)
        form=QFormLayout();form.addRow('URL template:',self.template);form.addRow('Start:',self.start);form.addRow('End:',self.end);form.addRow('Step:',self.step);form.addRow('Width for {num}:',self.width);layout.addLayout(form)
        hint=QLabel('Examples: file{num}.zip, file{num:04d}.zip, or file###.zip');hint.setWordWrap(True);layout.addWidget(hint)
        gen=QPushButton('Generate Preview');gen.clicked.connect(self.generate_preview);layout.addWidget(gen);self.sequence_preview=QPlainTextEdit();self.sequence_preview.setPlaceholderText('Generated URLs appear here');layout.addWidget(self.sequence_preview,1);return w
    def _list_tab(self):
        w=QWidget();layout=QVBoxLayout(w);self.list_edit=QPlainTextEdit();self.list_edit.setPlaceholderText('Paste one or more HTTP/HTTPS URLs here...');layout.addWidget(self.list_edit,1)
        imp=QPushButton('Import .txt...');imp.clicked.connect(self.import_file);exp=QPushButton('Export current list...');exp.clicked.connect(self.export_file);dedupe=QPushButton('Clean / Deduplicate');dedupe.clicked.connect(self.clean_list);row=QHBoxLayout();row.addWidget(imp);row.addWidget(exp);row.addWidget(dedupe);row.addStretch(1);layout.addLayout(row);return w
    def _browse(self):
        path=QFileDialog.getExistingDirectory(self,'Batch Download Directory',self.destination.text());
        if path:self.destination.setText(path)
    def generate_preview(self):
        try:urls=expand_numbered_pattern(self.template.text(),self.start.value(),self.end.value(),step=self.step.value(),width=self.width.value())
        except Exception as exc:QMessageBox.warning(self,'Batch Pattern',str(exc));return
        self.sequence_preview.setPlainText('\n'.join(urls));self.status.setText(f'{len(urls)} generated URL(s)')
    def import_file(self):
        path,_=QFileDialog.getOpenFileName(self,'Import URLs','','Text files (*.txt);;All files (*)')
        if not path:return
        try:urls=import_urls(path)
        except Exception as exc:QMessageBox.warning(self,'Import URLs',str(exc));return
        self.list_edit.setPlainText('\n'.join(urls));self.status.setText(f'Imported {len(urls)} URL(s)')
    def export_file(self):
        urls=self._current_urls();path,_=QFileDialog.getSaveFileName(self,'Export URLs','downloads.txt','Text files (*.txt)')
        if path:export_urls(urls,path)
    def clean_list(self):
        urls=parse_url_text(self.list_edit.toPlainText());self.list_edit.setPlainText('\n'.join(urls));self.status.setText(f'{len(urls)} unique URL(s)')
    def _current_urls(self):
        # Prefer a generated sequence when it contains URLs; otherwise use imported/pasted URLs.
        seq=parse_url_text(self.sequence_preview.toPlainText());lst=parse_url_text(self.list_edit.toPlainText());return deduplicate_urls(seq if seq else lst)
    def queue_current(self):
        if self.worker and self.worker.isRunning():return
        urls=self._current_urls()
        if not urls:QMessageBox.information(self,'Batch Downloads','Generate or paste at least one valid HTTP/HTTPS URL.');return
        if len(urls)>10000:QMessageBox.warning(self,'Batch Downloads','The GUI batch limit is 10,000 URLs.');return
        self.progress.setRange(0,len(urls));self.progress.setValue(0);self.progress.show();self.worker=BatchQueueWorker(self.manager,urls,self.destination.text().strip() or 'downloads',self.connections.value(),self.start_now.isChecked(),self);self.worker.progress.connect(self._progress);self.worker.done.connect(self._done);self.worker.start()
    def _progress(self,index,total,url):self.progress.setValue(index);self.status.setText(f'Adding {index}/{total}: {url}')
    def _done(self,created,errors):
        self.progress.hide();self.worker=None;self.status.setText(f'Created {created} download(s) • Failed {len(errors)}');
        if errors:QMessageBox.warning(self,'Batch Downloads',f'Created {created} download(s).\nFailed: {len(errors)}\n\n'+ '\n'.join(f'{u}: {e}' for u,e in errors[:5]))
        else:QMessageBox.information(self,'Batch Downloads',f'Created {created} download(s).')
    def cancel_batch(self):
        if self.worker and self.worker.isRunning():self.worker.cancel();self.status.setText('Stopping after the current URL...')
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning():
            if QMessageBox.question(self,'Batch Downloads','A batch is being added. Stop it and close?')!=QMessageBox.StandardButton.Yes:event.ignore();return
            self.worker.cancel();self.worker.wait(2500)
        event.accept()
