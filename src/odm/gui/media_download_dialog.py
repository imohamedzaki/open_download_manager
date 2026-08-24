from __future__ import annotations

from pathlib import Path
from threading import Thread

from PySide6.QtCore import QSettings, QTimer, Signal, QObject
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QProgressBar, QPushButton, QSpinBox,
    QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from odm.media.ffmpeg import available as ffmpeg_available, version_line
from odm.media.manager import MediaManager
from odm.media.models import MediaFormat

from .formatting import format_bytes


class _Signals(QObject):
    analyzed = Signal(object, object)


class MediaDownloadDialog(QDialog):
    def __init__(self, database, parent=None, initial_url: str = "", media_manager: MediaManager | None = None):
        super().__init__(parent)
        self.database = database
        self.media_manager = media_manager or MediaManager(database)
        self.settings = QSettings()
        self.manifest = None
        self.signals = _Signals()
        self.signals.analyzed.connect(self._analysis_finished)

        self.setWindowTitle("Media Downloader — HLS / DASH")
        self.resize(900, 680)

        self.url_edit = QLineEdit(initial_url)
        self.url_edit.setPlaceholderText("https://example.com/master.m3u8 or manifest.mpd")
        analyze = QPushButton("Analyze")
        analyze.clicked.connect(self.analyze)
        url_row = QHBoxLayout()
        url_row.addWidget(self.url_edit, 1)
        url_row.addWidget(analyze)

        self.type_label = QLabel("Not analyzed")
        self.ffmpeg_label = QLabel(version_line())

        self.variant_combo = QComboBox()
        self.audio_combo = QComboBox()
        self.output_edit = QLineEdit()
        self.destination_edit = QLineEdit(
            self.settings.value("downloads/default_directory", str(Path.home() / "Downloads"), type=str)
        )
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._browse)
        destination_row = QHBoxLayout()
        destination_row.addWidget(self.destination_edit, 1)
        destination_row.addWidget(browse)

        self.connections = QSpinBox()
        self.connections.setRange(1, 32)
        self.connections.setValue(self.settings.value("downloads/connections", 8, type=int))

        form = QFormLayout()
        form.addRow("Manifest type:", self.type_label)
        form.addRow("Video / quality:", self.variant_combo)
        form.addRow("Audio track:", self.audio_combo)
        form.addRow("Output file:", self.output_edit)
        form.addRow("Save to:", destination_row)
        form.addRow("Connections:", self.connections)
        form.addRow("FFmpeg:", self.ffmpeg_label)

        settings_box = QGroupBox("Media Selection")
        settings_box.setLayout(form)

        self.start_button = QPushButton("Start Media Download")
        self.start_button.setEnabled(False)
        self.start_button.clicked.connect(self.start_download)

        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setValue(0)

        self.jobs = QTableWidget(0, 6)
        self.jobs.setHorizontalHeaderLabels(
            ["ID", "Status", "Progress", "Segments", "Quality", "Output"]
        )
        self.jobs.setColumnHidden(0, True)
        self.jobs.horizontalHeader().setStretchLastSection(True)

        cancel = QPushButton("Cancel Selected Job")
        cancel.clicked.connect(self.cancel_selected)
        refresh = QPushButton("Refresh Jobs")
        refresh.clicked.connect(self.refresh_jobs)
        job_buttons = QHBoxLayout()
        job_buttons.addWidget(refresh)
        job_buttons.addWidget(cancel)
        job_buttons.addStretch(1)

        note = QLabel(
            "Phase 8 supports legitimate, non-protected HLS and static DASH manifests. "
            "Encrypted HLS and DASH ContentProtection/DRM are rejected. DASH selections with "
            "separate audio/video tracks require FFmpeg for final merging."
        )
        note.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.addLayout(url_row)
        layout.addWidget(settings_box)
        layout.addWidget(note)
        layout.addWidget(self.start_button)
        layout.addWidget(self.progress)
        layout.addWidget(QLabel("Media Jobs"))
        layout.addWidget(self.jobs, 1)
        layout.addLayout(job_buttons)

        self.timer = QTimer(self)
        self.timer.setInterval(700)
        self.timer.timeout.connect(self.refresh_jobs)
        self.timer.start()
        self.refresh_jobs()

        if initial_url:
            QTimer.singleShot(100, self.analyze)

    def analyze(self):
        url = self.url_edit.text().strip()
        if not url.startswith(("http://", "https://")):
            QMessageBox.warning(self, "Media Downloader", "Enter an HTTP/HTTPS HLS or DASH manifest URL.")
            return
        self.type_label.setText("Analyzing...")
        self.start_button.setEnabled(False)

        def work():
            try:
                manifest = self.media_manager.analyze(url)
                self.signals.analyzed.emit(manifest, None)
            except Exception as exc:
                self.signals.analyzed.emit(None, exc)

        Thread(target=work, daemon=True).start()

    def _analysis_finished(self, manifest, error):
        if error is not None:
            self.manifest = None
            self.type_label.setText("Analysis failed")
            QMessageBox.critical(self, "Media Analysis", str(error))
            return

        self.manifest = manifest
        self.type_label.setText(f"{manifest.format.value.upper()} — {manifest.raw_type}")
        self.variant_combo.clear()
        self.audio_combo.clear()
        self.audio_combo.addItem("No separate audio", "")

        for variant in manifest.variants:
            self.variant_combo.addItem(
                f"{variant.label}{' • ' + variant.codecs if variant.codecs else ''}",
                variant.id,
            )

        for track in manifest.audio_tracks:
            self.audio_combo.addItem(
                f"{track.label}{' • ' + track.codecs if track.codecs else ''}",
                track.id,
            )

        if manifest.format == MediaFormat.DASH and manifest.audio_tracks and not ffmpeg_available():
            self.audio_combo.setToolTip("FFmpeg is required to merge a separate DASH audio track.")

        default_name = manifest.title or "media"
        if manifest.format == MediaFormat.HLS:
            default_name += ".mp4" if ffmpeg_available() else ".ts"
        else:
            default_name += ".mp4"
        self.output_edit.setText(default_name)
        self.start_button.setEnabled(bool(manifest.variants or manifest.audio_tracks))

    def start_download(self):
        if self.manifest is None:
            return
        if not self.destination_edit.text().strip():
            return

        variant_id = self.variant_combo.currentData() or ""
        audio_id = self.audio_combo.currentData() or ""

        if self.manifest.format == MediaFormat.DASH and audio_id and not ffmpeg_available():
            QMessageBox.warning(
                self,
                "FFmpeg Required",
                "The selected DASH media uses a separate audio track. Install FFmpeg and ensure ffmpeg is available on PATH, or choose 'No separate audio'.",
            )
            return

        job = self.media_manager.start(
            self.manifest,
            destination=self.destination_edit.text().strip(),
            output_name=self.output_edit.text().strip() or self.manifest.title or "media",
            variant_id=variant_id,
            audio_id=audio_id,
            connections=self.connections.value(),
        )
        QMessageBox.information(self, "Media Downloader", f"Media job started: {job.id[:8]}")
        self.refresh_jobs()

    def refresh_jobs(self):
        jobs = self.database.list_media_jobs()
        self.jobs.setRowCount(len(jobs))
        latest_progress = 0.0
        for row, job in enumerate(jobs):
            values = [
                job.id,
                job.status.value,
                f"{job.progress:.1f}%",
                f"{job.segments_done}/{job.segments_total}",
                job.quality_label or "--",
                job.output_path or job.output_name,
            ]
            for column, value in enumerate(values):
                self.jobs.setItem(row, column, QTableWidgetItem(str(value)))
            if row == 0:
                latest_progress = job.progress
        self.progress.setValue(int(latest_progress * 10))
        self.jobs.resizeColumnsToContents()

    def cancel_selected(self):
        row = self.jobs.currentRow()
        if row < 0:
            return
        item = self.jobs.item(row, 0)
        if item:
            self.media_manager.cancel(item.text())
            self.refresh_jobs()

    def _browse(self):
        directory = QFileDialog.getExistingDirectory(
            self,
            "Media Download Folder",
            self.destination_edit.text(),
        )
        if directory:
            self.destination_edit.setText(directory)
