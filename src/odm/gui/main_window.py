from __future__ import annotations

from pathlib import Path
from collections import deque
from threading import Lock

from PySide6.QtCore import QSettings, QSize, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QAction, QCloseEvent, QIcon, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QFrame, QHeaderView, QLabel, QMainWindow,
    QMenu,
    QSystemTrayIcon, QMessageBox, QStyle, QSplitter, QTableView, QToolBar, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from odm.core.download_task import DownloadPriority, DownloadStatus, DownloadTask
from odm.core.manager import DownloadManager
from odm.integration.browser_bridge import BrowserBridgeServer
from odm.integration.capture_policy import CapturePolicy,DEFAULT_INTERCEPT_EXTENSIONS,RepeatDownloadGuard
from odm.media.manager import MediaManager
from .add_download_dialog import AddDownloadDialog
from .detail_dialog import DownloadDetailDialog
from .formatting import file_category, format_bytes
from .settings_dialog import SettingsDialog
from .properties_dialog import PropertiesDialog
from .queue_dialog import QueueDialog
from .scheduler_dialog import SchedulerDialog
from .browser_integration_dialog import BrowserIntegrationDialog, maybe_prompt_browser_extension_install
from .browser_capture_dialog import BrowserCaptureDialog
from .capture_rules_dialog import CaptureRulesDialog
from .media_download_dialog import MediaDownloadDialog
from .grabber_dialog import GrabberProjectsDialog
from .batch_dialog import BatchDownloadsDialog
from .status_delegate import StatusDelegate
from .table_model import DownloadTableModel
from .system_actions import perform_system_action


class MainWindow(QMainWindow):
    browser_capture_requested = Signal(dict)

    def __init__(self, manager: DownloadManager):
        super().__init__()
        self.manager = manager
        self.settings = QSettings()
        self.manager.configure_network(
            self.settings.value('network/proxy_url','',type=str),
            self.settings.value('network/proxy_username','',type=str),
            '',
        )
        self.manager.configure_engine_defaults(
            adaptive_connections=self.settings.value('engine/adaptive_connections',True,type=bool),
            preallocate_output=self.settings.value('engine/preallocate_output',True,type=bool),
            verify_resume_identity=self.settings.value('engine/verify_resume_identity',True,type=bool),
        )
        self.manager.configure_category_routing(
            self.settings.value('categories/auto_route',False,type=bool),
            self._category_mapping(),
        )
        self._queue_was_busy = False
        self._completion_action_fired = False
        self.current_category = "All Downloads"
        self.detail_windows: list[DownloadDetailDialog] = []
        self._force_exit = False
        self._exit_requested = False
        self._status_snapshot = {}
        self._clipboard_last = QApplication.clipboard().text().strip()
        self.setAcceptDrops(True)

        self.media_manager = MediaManager(self.manager.database)
        self.browser_repeat_guard = RepeatDownloadGuard()
        self._browser_prompt_keys=set();self._browser_prompt_lock=Lock();self._browser_confirmation_queue=deque();self._browser_dialog_active=False
        self.browser_capture_requested.connect(self._confirm_browser_capture)

        self.browser_bridge = BrowserBridgeServer(
            capture_handler=self._handle_browser_capture,
            resources_handler=self._handle_browser_resources,
            decision_handler=self._browser_capture_decision,
            rules_handler=self._browser_rules_snapshot,
            probe_handler=self._browser_probe,
            format_capture_handler=self._handle_browser_format_capture,
            port=self.settings.value("integration/browser_bridge_port", 17654, type=int),
        )
        if self.settings.value("integration/browser_bridge_enabled", True, type=bool):
            self.browser_bridge.start()

        self.setWindowTitle("Open Download Manager")
        self.resize(1420, 800)
        self.setMinimumSize(1000, 620)

        self._set_icon()
        self._create_actions()
        self._create_menus()
        self._create_toolbar()
        self._create_central_ui()
        self._create_status_bar()
        self._apply_style()
        self._setup_tray()

        self.refresh_timer = QTimer(self)
        self.refresh_timer.setInterval(450)
        self.refresh_timer.timeout.connect(self.refresh)
        self.refresh_timer.start()

        self.schedule_timer = QTimer(self)
        self.schedule_timer.setInterval(2000)
        self.schedule_timer.timeout.connect(self._process_schedules)
        self.schedule_timer.start()

        self.clipboard_timer = QTimer(self)
        self.clipboard_timer.setInterval(1200)
        self.clipboard_timer.timeout.connect(self._check_clipboard)
        self.clipboard_timer.start()

        self.manager.start_scheduler()
        self.refresh()

        QTimer.singleShot(400, self._maybe_prompt_browser_extension)

    @property
    def asset_dir(self) -> Path:
        return Path(__file__).resolve().parent / "assets"

    def _set_icon(self) -> None:
        logo = self.asset_dir / "odm_icon_mark.png"
        if logo.exists():
            self.setWindowIcon(QIcon(str(logo)))

    def _icon(self, name: str) -> QIcon:
        path = self.asset_dir / "icons" / name
        return QIcon(str(path)) if path.exists() else QIcon()

    def _standard_icon(self, pixmap: QStyle.StandardPixmap) -> QIcon:
        return self.style().standardIcon(pixmap)

    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = None
            return

        icon = self.windowIcon()
        if icon.isNull():
            icon = self._standard_icon(QStyle.StandardPixmap.SP_DriveNetIcon)

        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip("Open Download Manager")

        # Keep explicit references: native Windows tray menus may outlive the
        # local Python variables used to create them.
        self.tray_menu = QMenu(self)
        self.tray_show_action = QAction("Show", self.tray_menu)
        self.tray_show_action.triggered.connect(self._restore_from_tray)
        self.tray_menu.addAction(self.tray_show_action)
        self.tray_menu.addSeparator()
        self.tray_exit_action = QAction("Exit Open Download Manager", self.tray_menu)
        self.tray_exit_action.triggered.connect(self._exit_app)
        self.tray_menu.addAction(self.tray_exit_action)
        self.tray.setContextMenu(self.tray_menu)

        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _restore_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._restore_from_tray()

    def _create_actions(self) -> None:
        self.add_action = QAction(self._icon("add.svg"), "Add URL", self)
        self.add_action.setShortcut("Ctrl+N")
        self.add_action.triggered.connect(self.add_download)

        self.resume_action = QAction(self._icon("resume.svg"), "Resume", self)
        self.resume_action.triggered.connect(self.resume_selected)

        self.stop_action = QAction(self._icon("stop.svg"), "Stop", self)
        self.stop_action.triggered.connect(self.cancel_selected)

        self.stop_all_action = QAction(self._icon("stop_all.svg"), "Stop All", self)
        self.stop_all_action.triggered.connect(self.pause_all)

        self.delete_action = QAction(self._icon("delete.svg"), "Delete", self)
        self.delete_action.setShortcut("Delete")
        self.delete_action.triggered.connect(self.delete_selected)

        self.open_file_action = QAction(self._icon("open_file.svg"), "Open File", self)
        self.open_file_action.triggered.connect(self.open_selected_file)

        self.open_folder_action = QAction(self._icon("folder.svg"), "Open Folder", self)
        self.open_folder_action.triggered.connect(self.open_selected_folder)

        self.copy_url_action = QAction(self._icon("copy.svg"), "Copy URL", self)
        self.copy_url_action.triggered.connect(self.copy_selected_url)

        self.redownload_action = QAction(self._icon("redownload.svg"), "Redownload", self)
        self.redownload_action.triggered.connect(self.redownload_selected)

        self.options_action = QAction(self._icon("options.svg"), "Options", self)
        self.options_action.triggered.connect(self.open_options)

        self.scheduler_action = QAction(self._icon("scheduler.svg"), "Scheduler", self)
        self.scheduler_action.triggered.connect(self.scheduler_placeholder)

        self.start_queue_action = QAction(self._icon("queue_start.svg"), "Start Queue", self)
        self.start_queue_action.triggered.connect(self.manager.start_scheduler)

        self.stop_queue_action = QAction(self._icon("queue_stop.svg"), "Stop Queue", self)
        self.stop_queue_action.triggered.connect(self.manager.stop_scheduler)

        self.queue_manager_action = QAction(
            self._standard_icon(QStyle.StandardPixmap.SP_FileDialogListView),
            "Queue Manager",
            self,
        )
        self.queue_manager_action.triggered.connect(self.open_queue_manager)

        self.browser_action = QAction(self._icon("browser.svg"), "Browser", self)
        self.browser_action.triggered.connect(self.open_browser_integration)

        self.capture_action = QAction(self._icon("capture.svg"), "Capture", self)
        self.capture_action.triggered.connect(self.open_browser_capture)

        self.capture_rules_action = QAction(self._icon("rules.svg"), "Rules", self)
        self.capture_rules_action.triggered.connect(self.open_capture_rules)

        self.media_action = QAction(self._icon("media.svg"), "Media", self)
        self.media_action.setToolTip("Analyze and download non-protected HLS / DASH media")
        self.media_action.triggered.connect(self.open_media_downloader)

        self.grabber_action = QAction(self._icon("grabber.svg"), "Grabber", self)
        self.grabber_action.setToolTip("Create website resource grabber projects")
        self.grabber_action.triggered.connect(self.open_grabber_projects)

        self.batch_action = QAction(self._icon("batch.svg"), "Batch", self)
        self.batch_action.setToolTip("Generate, import and queue batches of URLs")
        self.batch_action.triggered.connect(self.open_batch_downloads)

        self.refresh_action = QAction("Refresh", self)
        self.refresh_action.setShortcut("F5")
        self.refresh_action.triggered.connect(self.refresh)

        self.exit_action = QAction("Exit", self)
        self.exit_action.triggered.connect(self._exit_app)

        self.about_action = QAction("About Open Download Manager", self)
        self.about_action.triggered.connect(self.show_about)

    def _create_menus(self) -> None:
        tasks = self.menuBar().addMenu("&Tasks")
        tasks.addAction(self.add_action)
        tasks.addSeparator()
        tasks.addAction(self.resume_action)
        tasks.addAction(self.stop_action)
        tasks.addAction(self.stop_all_action)
        tasks.addSeparator()
        tasks.addAction(self.open_file_action)
        tasks.addAction(self.open_folder_action)
        tasks.addAction(self.copy_url_action)
        tasks.addAction(self.redownload_action)
        tasks.addSeparator()
        tasks.addAction(self.delete_action)

        file_menu = self.menuBar().addMenu("&File")
        file_menu.addAction(self.add_action)
        file_menu.addSeparator()
        file_menu.addAction(self.exit_action)

        downloads = self.menuBar().addMenu("&Downloads")
        downloads.addAction(self.start_queue_action)
        downloads.addAction(self.stop_queue_action)
        downloads.addSeparator()
        downloads.addAction(self.options_action)
        downloads.addAction(self.scheduler_action)
        downloads.addAction(self.browser_action)
        downloads.addAction(self.capture_action)
        downloads.addAction(self.capture_rules_action)
        downloads.addAction(self.media_action)
        downloads.addSeparator()
        downloads.addAction(self.grabber_action)
        downloads.addAction(self.batch_action)

        view = self.menuBar().addMenu("&View")
        view.addAction(self.refresh_action)

        help_menu = self.menuBar().addMenu("&Help")
        help_menu.addAction(self.about_action)

    def _create_toolbar(self) -> None:
        toolbar = QToolBar("Main Download Controls", self)
        toolbar.setObjectName("mainToolbar")
        toolbar.setMovable(False)
        toolbar.setFloatable(False)
        toolbar.setIconSize(QSize(32, 32))
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)

        for action in (self.add_action, self.resume_action, self.stop_action, self.stop_all_action):
            toolbar.addAction(action)
        toolbar.addSeparator()
        toolbar.addAction(self.delete_action)
        toolbar.addSeparator()
        toolbar.addAction(self.options_action)
        toolbar.addAction(self.scheduler_action)
        toolbar.addSeparator()
        toolbar.addAction(self.start_queue_action)
        toolbar.addAction(self.stop_queue_action)
        toolbar.addAction(self.queue_manager_action)
        toolbar.addAction(self.browser_action)
        toolbar.addAction(self.capture_action)
        toolbar.addAction(self.capture_rules_action)
        toolbar.addAction(self.media_action)
        toolbar.addSeparator()
        toolbar.addAction(self.grabber_action)
        toolbar.addAction(self.batch_action)
        self.addToolBar(toolbar)

    def _create_central_ui(self) -> None:
        wrapper = QWidget()
        wrapper_layout = QVBoxLayout(wrapper)
        wrapper_layout.setContentsMargins(0, 0, 0, 0)
        wrapper_layout.setSpacing(0)

        self.summary_strip = QFrame()
        self.summary_strip.setObjectName("summaryStrip")
        strip_layout = QVBoxLayout(self.summary_strip)
        strip_layout.setContentsMargins(18, 9, 18, 9)
        strip_layout.setSpacing(1)

        self.page_title = QLabel("All Downloads")
        self.page_title.setObjectName("pageTitle")
        self.page_subtitle = QLabel("Manage downloads, queues and completed transfers")
        self.page_subtitle.setObjectName("pageSubtitle")
        strip_layout.addWidget(self.page_title)
        strip_layout.addWidget(self.page_subtitle)
        wrapper_layout.addWidget(self.summary_strip)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        self.category_tree = QTreeWidget()
        self.category_tree.setObjectName("categoryTree")
        self.category_tree.setHeaderLabel("Categories")
        self.category_tree.setMinimumWidth(215)
        self.category_tree.setMaximumWidth(310)
        self.category_tree.setIndentation(18)
        self._build_category_tree()

        self.model = DownloadTableModel(self)
        self.table = QTableView()
        self.table.setObjectName("downloadTable")
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(39)
        self.table.setShowGrid(False)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._context_menu)
        self.table.doubleClicked.connect(self.open_details)
        self.table.clicked.connect(lambda _: self._update_action_state())
        self.table.setItemDelegateForColumn(3, StatusDelegate(self.model.task_at, self.table))

        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col, width in {1: 46, 2: 105, 3: 190, 4: 105, 5: 130, 6: 150, 7: 250}.items():
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Interactive)
            self.table.setColumnWidth(col, width)

        splitter.addWidget(self.category_tree)
        splitter.addWidget(self.table)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([235, 1185])
        wrapper_layout.addWidget(splitter, 1)
        self.setCentralWidget(wrapper)

    def _build_category_tree(self) -> None:
        self.category_tree.clear()
        all_item = QTreeWidgetItem(["All Downloads"])
        all_item.setData(0, Qt.ItemDataRole.UserRole, "All Downloads")
        for name in ("Compressed", "Documents", "Music", "Programs", "Video"):
            item = QTreeWidgetItem([name])
            item.setData(0, Qt.ItemDataRole.UserRole, name)
            all_item.addChild(item)

        unfinished = QTreeWidgetItem(["Unfinished"])
        unfinished.setData(0, Qt.ItemDataRole.UserRole, "Unfinished")
        finished = QTreeWidgetItem(["Finished"])
        finished.setData(0, Qt.ItemDataRole.UserRole, "Finished")
        grabber = QTreeWidgetItem(["Grabber Projects"])
        grabber.setData(0, Qt.ItemDataRole.UserRole, "Grabber Projects")
        queues = QTreeWidgetItem(["Queues"])
        queues.setData(0, Qt.ItemDataRole.UserRole, "Queues")
        main_queue = QTreeWidgetItem(["Main Download Queue"])
        main_queue.setData(0, Qt.ItemDataRole.UserRole, "All Downloads")
        queues.addChild(main_queue)

        for item in (all_item, unfinished, finished, grabber, queues):
            self.category_tree.addTopLevelItem(item)
        all_item.setExpanded(True)
        self.category_tree.setCurrentItem(all_item)
        self.category_tree.currentItemChanged.connect(self._category_changed)

    def _create_status_bar(self) -> None:
        self.summary_label = QLabel("Ready")
        self.summary_label.setObjectName("statusSummary")
        self.speed_label = QLabel("Transfer rate: --")
        self.speed_label.setObjectName("statusSpeed")
        self.statusBar().addWidget(self.summary_label, 1)
        self.statusBar().addPermanentWidget(self.speed_label)
        self.browser_status_label = QLabel("Browser: --")
        self.browser_status_label.setObjectName("statusBrowser")
        self.statusBar().addPermanentWidget(self.browser_status_label)

    def _apply_style(self) -> None:
        self.setStyleSheet(r"""
        * { font-family: "Segoe UI", Arial; font-size: 12px; }
        QMainWindow { background: #f5f7fa; }
        QMenuBar { background: #ffffff; border-bottom: 1px solid #dfe4ea; padding: 2px 5px; }
        QMenuBar::item { padding: 5px 8px; border-radius: 4px; }
        QMenuBar::item:selected { background: #edf4ff; color: #155fa9; }
        QMenu { background: #ffffff; border: 1px solid #d9dfe7; padding: 5px; }
        QMenu::item { padding: 7px 30px 7px 10px; border-radius: 4px; }
        QMenu::item:selected { background: #edf4ff; color: #155fa9; }
        QToolBar#mainToolbar { background: #ffffff; border: none; border-bottom: 1px solid #dfe4ea; spacing: 2px; padding: 6px 8px; }
        QToolBar#mainToolbar::separator { width: 1px; margin: 8px 7px; background: #e1e6ec; }
        QToolButton { min-width: 69px; min-height: 59px; padding: 3px 7px; border: 1px solid transparent; border-radius: 8px; color: #243247; font-size: 11px; }
        QToolButton:hover { background: #edf5ff; border: 1px solid #d5e8fc; color: #145fa9; }
        QToolButton:pressed { background: #dcecff; }
        QToolButton:disabled { color: #9ea8b5; }
        QFrame#summaryStrip { background: #f8fbff; border-bottom: 1px solid #e0e6ed; }
        QLabel#pageTitle { font-size: 17px; font-weight: 700; color: #1d2c3e; }
        QLabel#pageSubtitle { font-size: 11px; color: #758296; }
        QTreeWidget#categoryTree { background: #fbfcfe; border: none; border-right: 1px solid #dfe4ea; outline: none; color: #2d3a4b; }
        QTreeWidget#categoryTree::item { min-height: 27px; padding: 2px 6px; border-radius: 5px; margin: 1px 4px; }
        QTreeWidget#categoryTree::item:hover { background: #edf4ff; }
        QTreeWidget#categoryTree::item:selected { background: #dcecff; color: #145b9f; font-weight: 600; }
        QHeaderView::section { background: #f2f4f7; color: #3d4b5d; border: none; border-right: 1px solid #e3e7ec; border-bottom: 1px solid #d8dee6; padding: 8px 7px; font-weight: 600; }
        QTableView#downloadTable { background: #ffffff; alternate-background-color: #fbfcfe; border: none; selection-background-color: #dcecff; selection-color: #1d2a3a; outline: none; }
        QTableView#downloadTable::item { padding: 6px 7px; border-bottom: 1px solid #f0f2f5; }
        QTableView#downloadTable::item:selected { background: #dcecff; color: #1d2a3a; }
        QStatusBar { background: #ffffff; border-top: 1px solid #dfe4ea; color: #536174; }
        QLabel#statusSummary, QLabel#statusSpeed { padding: 2px 7px; }
        QDialog { background: #f8fafc; }
        QLabel#hintLabel { color: #667386; }
        QLineEdit, QSpinBox, QComboBox { min-height: 30px; border: 1px solid #cbd2db; border-radius: 6px; background: #ffffff; padding: 2px 8px; color: #263447; }
        QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border: 1px solid #378be8; }
        QPushButton { min-height: 30px; padding: 2px 13px; border: 1px solid #cbd2db; border-radius: 6px; background: #ffffff; color: #263447; }
        QPushButton:hover { background: #edf4ff; border-color: #aacdef; }
        QProgressBar { border: 1px solid #bfc7d1; border-radius: 4px; background: #ffffff; text-align: center; }
        QProgressBar::chunk { background: #2486ef; border-radius: 3px; }
        """)

    def _process_schedules(self) -> None:
        created = self.manager.process_due_schedules()
        if created:
            self.refresh()

    def refresh(self) -> None:
        tasks = self.manager.list_downloads()
        current_status = {task.id: task.status.value for task in tasks}
        if self._status_snapshot and self.settings.value("ui/completion_notifications", True, type=bool):
            for task in tasks:
                if current_status.get(task.id) == "completed" and self._status_snapshot.get(task.id) not in {None, "completed"}:
                    if self.tray and self.tray.isVisible():
                        self.tray.showMessage("Download Complete", task.filename)
        self._status_snapshot = current_status
        filtered = [task for task in tasks if self._matches_category(task, self.current_category)]
        selected_id = None
        current = self.table.currentIndex()
        if current.isValid():
            current_task = self.model.task_at(current.row())
            selected_id = current_task.id if current_task else None

        self.model.set_tasks(filtered)
        if selected_id:
            for row, task in enumerate(filtered):
                if task.id == selected_id:
                    self.table.selectRow(row)
                    break
        self._update_category_counts(tasks)
        self._update_status(tasks)
        self._update_action_state()
        self._process_queue_completion_action(tasks)

    def add_download(self) -> None:
        self._open_add_dialog()

    def selected_task(self) -> DownloadTask | None:
        index = self.table.currentIndex()
        return self.model.task_at(index.row()) if index.isValid() else None

    def resume_selected(self) -> None:
        task = self.selected_task()
        if not task:
            return
        try:
            self.manager.retry(task.id) if task.status == DownloadStatus.FAILED else self.manager.resume(task.id)
        except Exception as exc:
            QMessageBox.warning(self, "Resume Download", str(exc))
        self.refresh()

    def cancel_selected(self) -> None:
        task = self.selected_task()
        if not task:
            return
        try:
            self.manager.cancel(task.id)
        except Exception as exc:
            QMessageBox.warning(self, "Stop Download", str(exc))
        self.refresh()

    def pause_all(self) -> None:
        self.manager.pause_all()
        self.refresh()

    def open_selected_file(self) -> None:
        task = self.selected_task()
        if not task or task.status != DownloadStatus.COMPLETED or not task.output_path.exists():
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(task.output_path)))

    def open_selected_folder(self) -> None:
        task = self.selected_task()
        if not task:
            return
        folder = Path(task.destination)
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def copy_selected_url(self) -> None:
        task = self.selected_task()
        if task:
            QApplication.clipboard().setText(task.original_url or task.url)

    def redownload_selected(self) -> None:
        task = self.selected_task()
        if not task:
            return
        try:
            new_task = self.manager.redownload(task.id, auto_start=True)
            self.refresh()
            self._show_task_details(new_task.id)
        except Exception as exc:
            QMessageBox.warning(self, 'Redownload', str(exc))

    def delete_selected(self) -> None:
        task = self.selected_task()
        if not task:
            return
        if task.status in {DownloadStatus.CONNECTING, DownloadStatus.DOWNLOADING, DownloadStatus.MERGING, DownloadStatus.VERIFYING}:
            QMessageBox.information(self, "Delete Download", "Stop the active transfer before deleting it from the list.")
            return
        if QMessageBox.question(self, "Delete Download", f"Remove '{task.filename}' from Open Download Manager?\n\nThe completed file itself will be kept.") != QMessageBox.StandardButton.Yes:
            return
        try:
            self.manager.remove(task.id, delete_files=False)
        except Exception as exc:
            QMessageBox.warning(self, "Delete Download", str(exc))
        self.refresh()

    def open_details(self, index=None) -> None:
        task = self.selected_task()
        if task:
            self._show_task_details(task.id)

    def _show_task_details(self, task_id: str) -> None:
        dialog = DownloadDetailDialog(self.manager, task_id, self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.detail_windows.append(dialog)
        dialog.show()

    def _open_add_dialog(self, initial_url: str | None = None) -> None:
        dialog = AddDownloadDialog(self, initial_url=initial_url)
        if dialog.exec() != dialog.DialogCode.Accepted:
            return
        values = dialog.values()
        priority = {'low':DownloadPriority.LOW,'normal':DownloadPriority.NORMAL,'high':DownloadPriority.HIGH}[values.pop('priority')]
        try:
            task = self.manager.add_download(priority=priority, **values)
        except Exception as exc:
            QMessageBox.critical(self, 'Unable to Add Download', str(exc)); return
        self.refresh()
        if values.get('auto_start', True): self._show_task_details(task.id)

    def open_properties(self) -> None:
        task = self.selected_task()
        if task is None: return
        active = task.id in self.manager.active_ids()
        dialog = PropertiesDialog(task, active=active, parent=self)
        if dialog.exec() != dialog.DialogCode.Accepted: return
        try:
            self.manager.update_properties(task.id, **dialog.values())
        except Exception as exc:
            QMessageBox.warning(self, 'Download Properties', str(exc))
        self.refresh()

    def dragEnterEvent(self, event) -> None:
        urls = event.mimeData().urls() if event.mimeData().hasUrls() else []
        if any(u.toString().startswith(('http://','https://')) for u in urls): event.acceptProposedAction()
        else: event.ignore()

    def dropEvent(self, event) -> None:
        urls = [u.toString() for u in event.mimeData().urls() if u.toString().startswith(('http://','https://'))]
        if urls:
            self._open_add_dialog(urls[0]); event.acceptProposedAction()

    def _check_clipboard(self) -> None:
        if not self.settings.value('integration/clipboard_monitor',False,type=bool): return
        text=QApplication.clipboard().text().strip()
        if not text or text==self._clipboard_last: return
        self._clipboard_last=text
        if text.startswith(('http://','https://')): self._open_add_dialog(text)

    def open_options(self) -> None:
        dialog = SettingsDialog(self)
        if dialog.exec() == dialog.DialogCode.Accepted:
            self.manager.max_active_downloads = max(1, self.settings.value('queue/max_active_downloads',3,type=int))
            self.manager.set_global_speed_limit(self.settings.value('speed/global_kbps',0,type=int)*1024)
            network = dialog.network_values()
            self.manager.configure_network(**network)
            self.manager.configure_engine_defaults(
                adaptive_connections=self.settings.value('engine/adaptive_connections',True,type=bool),
                preallocate_output=self.settings.value('engine/preallocate_output',True,type=bool),
                verify_resume_identity=self.settings.value('engine/verify_resume_identity',True,type=bool),
            )
            self.manager.configure_category_routing(
                self.settings.value('categories/auto_route',False,type=bool),
                self._category_mapping(),
            )
            self.manager.start_scheduler()
            self._apply_browser_bridge_settings()

    def scheduler_placeholder(self) -> None:
        QMessageBox.information(self, "Scheduler", "The full visual scheduler is planned for Phase 5. The automatic queue scheduler is already functional.")

    def show_about(self) -> None:
        QMessageBox.about(self, "About Open Download Manager", "<b>Open Download Manager 0.11.0</b><br><br>Modern open-source download manager built with Python and PySide6.<br>Phase 10 adds an advanced transfer window, live speed/connection visualization, file actions, category routing and queue-completion automation.")

    def open_browser_integration(self) -> None:
        BrowserIntegrationDialog(self.browser_bridge, parent=self).exec()

    def _maybe_prompt_browser_extension(self) -> None:
        maybe_prompt_browser_extension_install(self.browser_bridge, parent=self)

    def open_queue_manager(self) -> None:
        QueueDialog(self.manager, self).exec()
        self.refresh()

    def open_browser_capture(self) -> None:
        BrowserCaptureDialog(self.manager,self).exec()

    def open_capture_rules(self) -> None:
        CaptureRulesDialog(self.manager.database,self).exec()

    def open_media_downloader(self) -> None:
        MediaDownloadDialog(self.manager.database,self,media_manager=self.media_manager).exec()

    def open_grabber_projects(self) -> None:
        GrabberProjectsDialog(self.manager, self).exec()
        self.refresh()

    def open_batch_downloads(self) -> None:
        BatchDownloadsDialog(self.manager, self).exec()
        self.refresh()

    def _category_mapping(self) -> dict[str, str]:
        root = Path.home() / 'Downloads'
        return {
            name: self.settings.value(
                f'categories/{name.lower()}',
                str(root / name),
                type=str,
            )
            for name in ('Compressed', 'Documents', 'Music', 'Programs', 'Video', 'Other')
        }

    def _process_queue_completion_action(self, tasks: list[DownloadTask]) -> None:
        busy = any(
            task.status in {
                DownloadStatus.CONNECTING,
                DownloadStatus.DOWNLOADING,
                DownloadStatus.MERGING,
                DownloadStatus.VERIFYING,
                DownloadStatus.QUEUED,
                DownloadStatus.WAITING,
            }
            for task in tasks
        )

        if busy:
            self._queue_was_busy = True
            self._completion_action_fired = False
            return

        if not self._queue_was_busy or self._completion_action_fired:
            return

        self._queue_was_busy = False
        if not self.settings.value('scheduler/completion_enabled', False, type=bool):
            return

        action = self.settings.value('scheduler/completion_action', 'none', type=str)
        if action == 'none':
            return

        self._completion_action_fired = True

        if action == 'exit':
            self._exit_app()
            return

        label = 'put the computer to sleep' if action == 'sleep' else 'shut down the computer'
        answer = QMessageBox.question(
            self,
            'Queue Completed',
            f'All queued downloads have finished.\n\nODM is configured to {label}. Run this action now?',
        )
        if answer == QMessageBox.StandardButton.Yes:
            if not perform_system_action(action):
                QMessageBox.warning(self, 'Queue Completion', 'This system action is not supported on the current platform.')

    def _capture_policy(self) -> CapturePolicy:
        extensions={x.strip().lower().lstrip(".") for x in self.settings.value("capture/extensions",",".join(DEFAULT_INTERCEPT_EXTENSIONS),type=str).split(",") if x.strip()}
        excluded=[x.strip() for x in self.settings.value("capture/excluded_domains","",type=str).split(",") if x.strip()]
        return CapturePolicy(extensions=extensions,excluded_domains=excluded,min_size_bytes=max(0,self.settings.value("capture/min_size_kb",0,type=int)*1024),intercept_unknown=self.settings.value("capture/intercept_unknown",False,type=bool),intercept_media=self.settings.value("capture/intercept_media",True,type=bool),intercept_manifests=self.settings.value("capture/intercept_manifests",True,type=bool))

    def _browser_capture_decision(self,payload:dict) -> dict:
        rule=self.manager.database.site_rule_for_url(payload.get("url",""));decision=self._capture_policy().evaluate(payload,site_action=rule["action"] if rule else None)
        result=decision.to_dict()
        if not decision.intercept:return result
        repeat=self.browser_repeat_guard.check(
            payload,
            enabled=self.settings.value('integration/repeat_block_enabled',True,type=bool),
            max_attempts=self.settings.value('integration/repeat_block_limit',3,type=int),
            window_seconds=self.settings.value('integration/repeat_block_window_seconds',30,type=int),
            block_seconds=self.settings.value('integration/repeat_block_minutes',5,type=int)*60,
        )
        if repeat.blocked:
            return {**result,'intercept':False,'cancel_browser':True,'reason':'repeat-blocked','retry_after_seconds':repeat.retry_after_seconds}
        return result

    def _handle_browser_resources(self,payload:dict) -> int:
        resources=payload.get("resources")
        if not isinstance(resources,list):return 0
        return self.manager.database.add_browser_resources(payload.get("page_url",""),payload.get("page_title",""),payload.get("browser",""),resources)

    def _browser_rules_snapshot(self) -> dict:
        p=self._capture_policy();return {"extensions":sorted(p.extensions),"excluded_domains":p.excluded_domains,"min_size_bytes":p.min_size_bytes,"intercept_unknown":p.intercept_unknown,"intercept_media":p.intercept_media,"intercept_manifests":p.intercept_manifests}

    def _apply_browser_bridge_settings(self) -> None:
        enabled = self.settings.value("integration/browser_bridge_enabled", True, type=bool)
        port = self.settings.value("integration/browser_bridge_port", 17654, type=int)

        if not enabled:
            self.browser_bridge.stop()
            return

        if not self.browser_bridge.state.running or self.browser_bridge.state.port != port:
            self.browser_bridge.restart(port)

    def _handle_browser_capture(self, payload: dict):
        # Browser bridge callbacks run on a worker thread. Queue the request onto
        # Qt's GUI thread; a task is created only after the user accepts.
        prompt=dict(payload);key=RepeatDownloadGuard.fingerprint(prompt)
        with self._browser_prompt_lock:
            if key in self._browser_prompt_keys:return {'confirmation_pending':True,'duplicate_prompt':True}
            self._browser_prompt_keys.add(key)
        prompt['_odm_prompt_key']=key;self.browser_capture_requested.emit(prompt)
        return {'confirmation_pending':True}

    @Slot(dict)
    def _confirm_browser_capture(self,payload:dict) -> None:
        self._browser_confirmation_queue.append(payload)
        if self._browser_dialog_active:return
        self._browser_dialog_active=True
        try:
            while self._browser_confirmation_queue:self._show_browser_capture_dialog(self._browser_confirmation_queue.popleft())
        finally:
            self._browser_dialog_active=False

    def _show_browser_capture_dialog(self,payload:dict) -> None:
        prompt_key=payload.pop('_odm_prompt_key','')
        if self.isMinimized():self.showNormal()
        self.show();self.raise_();self.activateWindow()
        dialog=AddDownloadDialog(
            self,initial_url=str(payload.get('url','')),
            initial_filename=str(payload.get('filename') or payload.get('suggested_filename') or ''),
            browser_capture=True,
        )
        try:
            if dialog.exec()!=dialog.DialogCode.Accepted:return
            values=dialog.values();priority={'low':DownloadPriority.LOW,'normal':DownloadPriority.NORMAL,'high':DownloadPriority.HIGH}[values.pop('priority')]
            selected_url=values.pop('url');payload=dict(payload);payload['url']=selected_url
            try:
                task=self.manager.add_browser_capture(payload,priority=priority,**values)
            except Exception as exc:
                QMessageBox.critical(self,'Unable to Add Browser Download',str(exc));return
            self.refresh()
            if values.get('auto_start',True):self._show_task_details(task.id)
        finally:
            with self._browser_prompt_lock:self._browser_prompt_keys.discard(prompt_key)

    def _handle_browser_format_capture(self, payload: dict) -> dict:
        """Route a capture that names a specific yt-dlp format (sent by the
        in-page overlay picker) to the media pipeline instead of a plain
        HTTP download. Runs synchronously so the extension gets a real
        success/failure response.
        """
        format_id = str(payload.get("format_id") or "").strip()
        url = str(payload.get("url") or payload.get("page_url") or "").strip()
        if not format_id or not url:
            return {"accepted": False, "error": "Missing URL or format."}

        destination = self.settings.value(
            "downloads/default_directory",
            str(Path.home() / "Downloads"),
            type=str,
        )
        connections = self.settings.value("downloads/connections", 8, type=int)

        try:
            manifest = self.media_manager.analyze(url)
        except Exception as exc:
            return {"accepted": False, "error": str(exc)}

        is_audio = any(track.id == format_id for track in manifest.audio_tracks)
        variant_id = "" if is_audio else format_id
        audio_id = format_id if is_audio else ""

        try:
            job = self.media_manager.start(
                manifest,
                destination=destination,
                output_name=manifest.title or "media",
                variant_id=variant_id,
                audio_id=audio_id,
                connections=connections,
            )
        except Exception as exc:
            return {"accepted": False, "error": str(exc)}
        return {"accepted": True, "capture_id": job.id, "media_job_id": job.id}

    def _browser_probe(self, payload: dict) -> dict:
        url = str(payload.get("url", "")).strip()
        if not url:
            return {"ok": False, "error": "Missing URL."}
        try:
            manifest = self.media_manager.analyze(url)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        return {
            "ok": True,
            "title": manifest.title,
            "variants": [
                {
                    "id": v.id,
                    "label": v.label,
                    "resolution": v.resolution or v.label,
                    "ext": v.extra.get("ext", v.mime_type),
                    "filesize_label": v.extra.get("filesize_label", ""),
                }
                for v in manifest.variants
            ],
            "audio_tracks": [
                {
                    "id": t.id,
                    "label": t.label,
                    "ext": t.extra.get("ext", t.mime_type),
                    "filesize_label": t.extra.get("filesize_label", ""),
                }
                for t in manifest.audio_tracks
            ],
        }

    def _context_menu(self, position) -> None:
        if not self.selected_task():
            return
        menu = QMenu(self)
        menu.addAction(self.resume_action)
        menu.addAction(self.stop_action)
        menu.addSeparator()
        menu.addAction(self.open_file_action)
        menu.addAction(self.open_folder_action)
        menu.addAction(self.copy_url_action)
        menu.addAction(self.redownload_action)
        menu.addSeparator()
        details = menu.addAction("Download Properties...")
        details.triggered.connect(self.open_properties)
        progress = menu.addAction("Connection Details...")
        progress.triggered.connect(self.open_details)
        menu.addSeparator()
        menu.addAction(self.delete_action)
        menu.exec(self.table.viewport().mapToGlobal(position))

    def _category_changed(self, current: QTreeWidgetItem | None, previous: QTreeWidgetItem | None) -> None:
        if current is None:
            return
        value = current.data(0, Qt.ItemDataRole.UserRole) or "All Downloads"
        self.current_category = value
        self.page_title.setText(value)
        if value == "Grabber Projects":
            self.page_subtitle.setText("Website crawler projects are available from the Grabber toolbar button")
            self.open_grabber_projects()
        elif value == "Queues":
            self.page_subtitle.setText("Select a queue to view its downloads")
        else:
            self.page_subtitle.setText("Manage downloads, queues and completed transfers")
        self.refresh()

    def _matches_category(self, task: DownloadTask, category: str) -> bool:
        if category == "All Downloads":
            return True
        if category == "Unfinished":
            return task.status != DownloadStatus.COMPLETED
        if category == "Finished":
            return task.status == DownloadStatus.COMPLETED
        if category in {"Grabber Projects", "Queues"}:
            return False
        return file_category(task.filename) == category

    def _update_category_counts(self, tasks: list[DownloadTask]) -> None:
        counts = {"All Downloads": len(tasks), "Unfinished": 0, "Finished": 0, "Compressed": 0, "Documents": 0, "Music": 0, "Programs": 0, "Video": 0}
        for task in tasks:
            counts["Finished" if task.status == DownloadStatus.COMPLETED else "Unfinished"] += 1
            category = file_category(task.filename)
            if category in counts:
                counts[category] += 1

        def update(item: QTreeWidgetItem):
            key = item.data(0, Qt.ItemDataRole.UserRole)
            if key in counts:
                item.setText(0, f"{key} ({counts[key]})")
            for i in range(item.childCount()):
                update(item.child(i))

        for i in range(self.category_tree.topLevelItemCount()):
            update(self.category_tree.topLevelItem(i))

    def _update_status(self, tasks: list[DownloadTask]) -> None:
        active = sum(1 for task in tasks if task.status in {DownloadStatus.CONNECTING, DownloadStatus.DOWNLOADING, DownloadStatus.MERGING, DownloadStatus.VERIFYING})
        queued = sum(1 for task in tasks if task.status in {DownloadStatus.QUEUED, DownloadStatus.WAITING})
        total_speed = sum(task.speed for task in tasks)
        self.summary_label.setText(f"{len(tasks)} downloads   •   {active} active   •   {queued} queued")
        self.speed_label.setText("Transfer rate: " + (f"{format_bytes(total_speed)}/s" if total_speed > 0 else "--"))
        if hasattr(self, "browser_status_label"):
            if self.browser_bridge.state.running:
                self.browser_status_label.setText(f"Browser: :{self.browser_bridge.state.port} • {self.browser_bridge.state.resources_received} resources")
            else:
                self.browser_status_label.setText("Browser: off")


    def _update_action_state(self) -> None:
        task = self.selected_task()
        self.delete_action.setEnabled(task is not None)
        self.stop_action.setEnabled(task is not None and task.status not in {DownloadStatus.COMPLETED, DownloadStatus.CANCELLED} if task else False)
        self.resume_action.setEnabled(task is not None and task.status in {DownloadStatus.PAUSED, DownloadStatus.FAILED, DownloadStatus.CANCELLED, DownloadStatus.QUEUED, DownloadStatus.WAITING} if task else False)
        self.open_file_action.setEnabled(bool(task and task.status == DownloadStatus.COMPLETED and task.output_path.exists()))
        self.open_folder_action.setEnabled(task is not None)
        self.copy_url_action.setEnabled(task is not None)
        self.redownload_action.setEnabled(task is not None)

    def _exit_app(self, _checked: bool = False) -> None:
        """Actually quit ODM, bypassing the close-to-tray behavior.

        Used by the tray/File menu "Exit" actions, which must terminate the
        app even when "close to tray" is enabled — unlike the window's X
        button, which should still minimize to tray.
        """
        if self._exit_requested:return
        self._exit_requested=True
        # Leave the native tray-menu callback before destroying its owner.
        QTimer.singleShot(0,self._perform_exit)

    def _perform_exit(self) -> None:
        if self.manager.active_count()>0 and not self.isVisible():self._restore_from_tray()
        self._force_exit=True
        self.close()

    def closeEvent(self, event: QCloseEvent) -> None:
        if (not self._force_exit and self.tray and self.tray.isVisible() and self.settings.value("ui/close_to_tray", True, type=bool)):
            self.hide()
            self.tray.showMessage("Open Download Manager", "ODM is still running in the system tray.")
            event.ignore()
            return
        active = self.manager.active_count()
        if active > 0:
            answer = QMessageBox.question(self, "Exit Open Download Manager", f"{active} download(s) are active.\n\nExit and pause them so they can be resumed later?")
            if answer != QMessageBox.StandardButton.Yes:
                self._force_exit=False;self._exit_requested=False;event.ignore();return
        self.refresh_timer.stop(); self.schedule_timer.stop(); self.clipboard_timer.stop()
        self.browser_bridge.stop()
        self.manager.shutdown(pause_active=True, timeout=5)
        if self.tray:self.tray.hide()
        QApplication.instance().quit()
        event.accept()
