from __future__ import annotations
from PySide6.QtWidgets import QDialog,QHBoxLayout,QPushButton,QTableWidget,QTableWidgetItem,QVBoxLayout
from odm.core.manager import DownloadManager
from .formatting import format_bytes,human_status

class QueueDialog(QDialog):
    def __init__(self,manager:DownloadManager,parent=None):
        super().__init__(parent);self.manager=manager;self.setWindowTitle('Queue Manager');self.resize(780,430)
        self.table=QTableWidget(0,5);self.table.setHorizontalHeaderLabels(['Order','File','Status','Size','Priority']);self.table.setSelectionBehavior(self.table.SelectionBehavior.SelectRows);self.table.setSelectionMode(self.table.SelectionMode.SingleSelection)
        up=QPushButton('Move Up');down=QPushButton('Move Down');start=QPushButton('Start Queue');stop=QPushButton('Stop Queue');close=QPushButton('Close')
        up.clicked.connect(lambda:self._move(-1));down.clicked.connect(lambda:self._move(1));start.clicked.connect(self.manager.start_scheduler);stop.clicked.connect(self.manager.stop_scheduler);close.clicked.connect(self.close)
        row=QHBoxLayout();row.addWidget(up);row.addWidget(down);row.addStretch(1);row.addWidget(start);row.addWidget(stop);row.addWidget(close);layout=QVBoxLayout(self);layout.addWidget(self.table);layout.addLayout(row);self.refresh()
    def refresh(self):
        tasks=[t for t in self.manager.list_downloads() if t.status.value in {'queued','waiting','paused'}];tasks.sort(key=lambda t:t.queue_position);self.table.setRowCount(len(tasks))
        for r,t in enumerate(tasks):
            vals=[str(t.queue_position),t.filename,human_status(t.status.value),format_bytes(t.total_size) if t.total_size else 'Unknown',t.priority.name.title()]
            for c,v in enumerate(vals):
                item=QTableWidgetItem(v);item.setData(256,t.id);self.table.setItem(r,c,item)
    def _move(self,d):
        r=self.table.currentRow()
        if r<0:return
        item=self.table.item(r,0);tid=item.data(256) if item else None
        if tid and self.manager.move_queue(tid,d):self.refresh();self.table.selectRow(max(0,min(self.table.rowCount()-1,r+d)))
