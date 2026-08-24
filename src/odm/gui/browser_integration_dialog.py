from __future__ import annotations

from pathlib import Path
from PySide6.QtCore import QSettings, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QGroupBox, QHBoxLayout,
    QLabel, QMessageBox, QPushButton, QVBoxLayout,
)

from odm.runtime.paths import browser_extension_root


class BrowserIntegrationDialog(QDialog):
    def __init__(self, bridge, project_root: Path | None = None, parent=None):
        super().__init__(parent)
        self.bridge = bridge
        self.project_root = project_root or browser_extension_root().parent
        self.settings = QSettings()

        self.setWindowTitle("Browser Integration")
        self.resize(650, 430)

        self.status_label = QLabel()
        self.endpoint_label = QLabel()
        self.error_label = QLabel()
        self.error_label.setWordWrap(True)
        self.error_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        status_form = QFormLayout()
        status_form.addRow("Bridge status:", self.status_label)
        status_form.addRow("Local endpoint:", self.endpoint_label)
        status_form.addRow("Last error:", self.error_label)

        status_box = QGroupBox("ODM Browser Bridge")
        status_box.setLayout(status_form)

        chromium_button = QPushButton("Open Chrome / Edge Extension Folder")
        chromium_button.clicked.connect(lambda: self._open_folder(self.project_root / "browser-extension" / "chromium"))

        firefox_button = QPushButton("Open Firefox Extension Folder")
        firefox_button.clicked.connect(lambda: self._open_folder(self.project_root / "browser-extension" / "firefox"))

        chrome_extensions_button = QPushButton("Open chrome://extensions")
        chrome_extensions_button.clicked.connect(lambda: self._open_url("chrome://extensions"))

        edge_extensions_button = QPushButton("Open edge://extensions")
        edge_extensions_button.clicked.connect(lambda: self._open_url("edge://extensions"))

        test_button = QPushButton("Refresh Bridge Status")
        test_button.clicked.connect(self.refresh_status)

        restart_button = QPushButton("Restart Browser Bridge")
        restart_button.clicked.connect(self._restart)

        buttons_row = QHBoxLayout()
        buttons_row.addWidget(test_button)
        buttons_row.addWidget(restart_button)
        buttons_row.addStretch(1)

        instructions = QLabel(
            "<b>Chrome / Microsoft Edge</b><br>"
            "1. Open <code>chrome://extensions</code> or <code>edge://extensions</code>.<br>"
            "2. Enable Developer mode.<br>"
            "3. Choose <b>Load unpacked</b> and select the Chromium extension folder.<br><br>"
            "<b>Firefox</b><br>"
            "Open <code>about:debugging#/runtime/this-firefox</code>, choose "
            "<b>Load Temporary Add-on</b>, and select the Firefox manifest.json.<br><br>"
            "The extension also discovers direct media and downloadable page resources, and shows an in-page "
            "download button with a video/audio quality picker on sites like YouTube. It hands HTTP/HTTPS URLs "
            "to a bridge bound to <code>127.0.0.1</code>. If ODM is unavailable, normal browser downloads are "
            "left untouched."
        )
        instructions.setWordWrap(True)

        folder_row = QHBoxLayout()
        folder_row.addWidget(chromium_button)
        folder_row.addWidget(firefox_button)

        extensions_page_row = QHBoxLayout()
        extensions_page_row.addWidget(chrome_extensions_button)
        extensions_page_row.addWidget(edge_extensions_button)

        close_buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close_buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(status_box)
        layout.addLayout(buttons_row)
        layout.addWidget(instructions)
        layout.addLayout(folder_row)
        layout.addLayout(extensions_page_row)
        layout.addStretch(1)
        layout.addWidget(close_buttons)

        self.refresh_status()

    def refresh_status(self) -> None:
        state = self.bridge.state
        self.status_label.setText("Listening" if state.running else "Stopped")
        self.endpoint_label.setText(self.bridge.endpoint)
        self.error_label.setText(state.last_error or "None")

    def _restart(self) -> None:
        port = self.settings.value("integration/browser_bridge_port", 17654, type=int)
        if self.bridge.restart(port):
            self.refresh_status()
        else:
            QMessageBox.warning(self, "Browser Bridge", self.bridge.state.last_error or "Unable to start browser bridge.")
            self.refresh_status()

    def _open_folder(self, path: Path) -> None:
        if not path.exists():
            QMessageBox.warning(self, "Browser Extension", f"Extension folder not found:\n{path}")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _open_url(self, url: str) -> None:
        if not QDesktopServices.openUrl(QUrl(url)):
            QMessageBox.warning(
                self,
                "Browser Extension",
                f"Could not open {url}\n\nMake sure the browser is installed, then open this "
                "address manually.",
            )


_FIRST_RUN_KEY = "integration/browser_extension_prompt_answered"


def maybe_prompt_browser_extension_install(bridge, parent=None) -> None:
    """Ask once whether to set up browser integration; remember the answer.

    Shown on first launch only (tracked via QSettings). Accepting opens
    BrowserIntegrationDialog so the user can load the extension into their
    browser(s); declining is remembered and the prompt is not shown again.
    The feature stays reachable afterwards via the Browser toolbar action.
    """
    settings = QSettings()
    if settings.value(_FIRST_RUN_KEY, False, type=bool):
        return
    settings.setValue(_FIRST_RUN_KEY, True)

    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle("Set Up Browser Integration?")
    box.setText(
        "Open Download Manager can capture downloads directly from your "
        "browser (Chrome, Edge, or Firefox)."
    )
    box.setInformativeText(
        "This adds an extension that hands download links to ODM instead "
        "of the browser's own downloader. You can set this up now or skip "
        "it — it's always available later from the Browser button."
    )
    install_button = box.addButton("Set Up Now", QMessageBox.ButtonRole.AcceptRole)
    box.addButton("Not Now", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(install_button)
    box.exec()

    if box.clickedButton() is install_button:
        BrowserIntegrationDialog(bridge, parent=parent).exec()
