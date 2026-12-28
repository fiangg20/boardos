#!/usr/bin/env python3
"""BoardOS graphical setup. It collects answers and passes them to board-install."""

import json
import re
import subprocess
import sys
import zoneinfo

from PySide6.QtCore import QProcess, Qt
from PySide6.QtGui import QIcon, QTextCursor
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QPlainTextEdit, QProgressBar, QPushButton,
    QRadioButton, QStackedWidget, QVBoxLayout, QWidget,
)

MINIMUM_BYTES = 40_000_000_000
INSTALLER = "/usr/local/bin/board-install"
STEPS = ["Install mode", "Disk", "Account", "Review", "Install"]

STYLE = """
QWidget { background: #202326; color: #fcfcfc; font-size: 14px; }
QLabel#title { font-size: 24px; font-weight: bold; }
QLabel#warning { color: #f6b44b; }
QListWidget#steps { background: #292c30; border: 0; padding: 12px; }
QListWidget#steps::item { padding: 10px; border-radius: 5px; }
QListWidget#steps::item:selected { background: #3daee9; color: #101214; }
QRadioButton { background: #292c30; padding: 18px; border-radius: 8px; }
QLineEdit, QComboBox, QPlainTextEdit, QListWidget { background: #141618; border: 1px solid #6c7277; border-radius: 5px; padding: 6px; }
QPushButton { background: #292c30; border: 1px solid #6c7277; border-radius: 5px; padding: 10px 26px; }
QPushButton:disabled { color: #6c7277; }
"""


def output(*command):
    return subprocess.run(command, capture_output=True, text=True, check=False).stdout.strip()


def largest_free_bytes(disk, sector):
    try:
        start = int(output("sudo", "-n", "sgdisk", "-F", disk).splitlines()[-1])
        end = int(output("sudo", "-n", "sgdisk", "-E", disk).splitlines()[-1])
    except (IndexError, ValueError):
        return 0
    return max(0, end - start + 1) * sector


def list_disks():
    live_part = output("findmnt", "-no", "SOURCE", "/run/archiso/bootmnt")
    live_disk = output("lsblk", "-no", "PKNAME", live_part).split("\n")[0] if live_part else ""
    data = output("lsblk", "-J", "-b", "-d", "-p", "-o", "NAME,TYPE,SIZE,MODEL,PTTYPE,LOG-SEC")
    disks = []
    for disk in json.loads(data or "{}").get("blockdevices", []):
        name = disk["name"]
        if disk["type"] != "disk" or "zram" in name or name == f"/dev/{live_disk}":
            continue
        disk["free"] = largest_free_bytes(name, int(disk["log-sec"])) if disk["pttype"] == "gpt" else 0
        disks.append(disk)
    return disks


def page(title):
    widget = QWidget()
    layout = QVBoxLayout(widget)
    layout.setSpacing(12)
    heading = QLabel(title)
    heading.setObjectName("title")
    layout.addWidget(heading)
    return widget, layout


def note(text, name=""):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setObjectName(name)
    return label


class Setup(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("BoardOS Setup")
        self.setWindowIcon(QIcon.fromTheme("boardos"))
        self.resize(880, 600)
        self.disks = []
        self.process = None

        self.steps = QListWidget()
        self.steps.setObjectName("steps")
        self.steps.addItems(STEPS)
        self.steps.setFixedWidth(200)
        self.steps.setFocusPolicy(Qt.NoFocus)
        self.steps.setAttribute(Qt.WA_TransparentForMouseEvents)

        self.pages = QStackedWidget()
        for build in (self.mode_page, self.disk_page, self.account_page, self.review_page, self.install_page):
            self.pages.addWidget(build())

        self.back = QPushButton("Back")
        self.back.clicked.connect(lambda: self.show_step(self.pages.currentIndex() - 1))
        self.next = QPushButton("Next")
        self.next.clicked.connect(self.advance)

        buttons = QHBoxLayout()
        buttons.addWidget(self.back)
        buttons.addStretch()
        buttons.addWidget(self.next)
        right = QVBoxLayout()
        right.setContentsMargins(24, 20, 24, 16)
        right.addWidget(self.pages)
        right.addLayout(buttons)
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(self.steps)
        root.addLayout(right)
        self.show_step(0)

    def mode_page(self):
        widget, layout = page("How do you want to install?")
        self.dual = QRadioButton("Keep Windows (dual boot)\nUses unallocated space. Existing partitions stay.")
        self.erase = QRadioButton("Erase a whole disk\nEverything on the disk is deleted.")
        self.dual.setChecked(True)
        layout.addWidget(self.dual)
        layout.addWidget(self.erase)
        layout.addStretch()
        return widget

    def disk_page(self):
        widget, layout = page("Choose a disk")
        self.disk_list = QListWidget()
        self.disk_list.currentRowChanged.connect(lambda _: self.validate())
        self.disk_note = note("")
        layout.addWidget(self.disk_list)
        layout.addWidget(self.disk_note)
        return widget

    def account_page(self):
        widget, layout = page("Create your account")
        self.user = QLineEdit()
        self.user.setPlaceholderText("lowercase")
        self.password = QLineEdit()
        self.again = QLineEdit()
        for field in (self.password, self.again):
            field.setEchoMode(QLineEdit.Password)
        self.zone = QComboBox()
        self.zone.addItems(sorted(zoneinfo.available_timezones()))
        self.zone.setCurrentText("Asia/Jakarta")
        form = QFormLayout()
        form.addRow("Username", self.user)
        form.addRow("Password", self.password)
        form.addRow("Repeat password", self.again)
        form.addRow("Time zone", self.zone)
        layout.addLayout(form)
        self.account_note = note("", "warning")
        layout.addWidget(self.account_note)
        layout.addStretch()
        for field in (self.user, self.password, self.again):
            field.textChanged.connect(lambda _: self.validate())
        return widget

    def review_page(self):
        widget, layout = page("Check before installing")
        self.summary = note("")
        self.warning = note("", "warning")
        self.prompt = note("")
        self.confirm = QLineEdit()
        self.confirm.textChanged.connect(lambda _: self.validate())
        for item in (self.summary, self.warning, self.prompt, self.confirm):
            layout.addWidget(item)
        layout.addStretch()
        return widget

    def install_page(self):
        widget, layout = page("Installing BoardOS")
        self.status = note("Keep the computer on and connected to the internet.")
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(2000)
        layout.addWidget(self.status)
        layout.addWidget(self.progress)
        layout.addWidget(self.log)
        return widget

    @property
    def word(self):
        return "INSTALL" if self.dual.isChecked() else "ERASE"

    def selected_disk(self):
        row = self.disk_list.currentRow()
        return self.disks[row] if 0 <= row < len(self.disks) else None

    def refresh_disks(self):
        self.disks = list_disks()
        self.disk_list.clear()
        for disk in self.disks:
            text = f"{disk['name']}   {disk['size'] / 1e9:.0f} GB   {disk['model'] or ''}"
            if self.dual.isChecked():
                text += f"\nLargest unallocated block: {disk['free'] / 1e9:.1f} GB"
            self.disk_list.addItem(QListWidgetItem(text))
        if self.disks:
            self.disk_list.setCurrentRow(0)

    def disk_problem(self):
        disk = self.selected_disk()
        if not disk:
            return "No usable disk found."
        if self.dual.isChecked():
            if disk["pttype"] != "gpt":
                return "Dual boot needs a GPT disk."
            if disk["free"] < MINIMUM_BYTES:
                return "Not enough unallocated space. Shrink Windows to free at least 40 GB."
        elif disk["size"] < MINIMUM_BYTES:
            return "The disk must be at least 40 GB."
        return ""

    def account_problem(self):
        name, password = self.user.text(), self.password.text()
        if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,30}", name) or name == "root":
            return "Use a lowercase username other than root."
        if not password or password != self.again.text():
            return "Passwords are empty or do not match."
        if password != password.strip():
            return "The password cannot start or end with a space."
        return ""

    def validate(self):
        step = self.pages.currentIndex()
        problem = ""
        if step == 1:
            problem = self.disk_problem()
            self.disk_note.setText(problem)
        elif step == 2:
            problem = self.account_problem()
            self.account_note.setText(problem)
        elif step == 3 and self.confirm.text() != self.word:
            problem = "Confirmation needed"
        self.next.setEnabled(not problem)

    def show_step(self, step):
        if step == 1 and self.pages.currentIndex() == 0:
            self.refresh_disks()
        if step == 3:
            dual = self.dual.isChecked()
            disk = self.selected_disk()["name"]
            self.confirm.clear()
            self.summary.setText(
                f"Mode: {'Keep Windows (dual boot)' if dual else 'Erase disk'}\n"
                f"Disk: {disk}\nUsername: {self.user.text()}\nTime zone: {self.zone.currentText()}"
            )
            self.warning.setText(
                "Back up your files first. If BitLocker is on, keep your recovery key ready."
                if dual else f"EVERYTHING ON {disk} WILL BE ERASED."
            )
            self.prompt.setText(f"Type {self.word} to continue")
        self.pages.setCurrentIndex(step)
        self.steps.setCurrentRow(step)
        self.back.setVisible(0 < step < 4)
        self.next.setVisible(step < 4)
        self.next.setText("Install" if step == 3 else "Next")
        self.validate()

    def advance(self):
        step = self.pages.currentIndex()
        if step < 3:
            self.show_step(step + 1)
        else:
            self.install()

    def install(self):
        password = self.password.text()
        answers = [
            "1" if self.dual.isChecked() else "2",
            self.selected_disk()["name"],
            self.user.text(),
            password,
            password,
            self.zone.currentText(),
            self.word,
        ]
        self.show_step(4)
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.MergedChannels)
        self.process.readyReadStandardOutput.connect(self.read_log)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.failed_to_start)
        self.process.start("sudo", ["-n", INSTALLER])
        self.process.write(("\n".join(answers) + "\n").encode())
        self.process.closeWriteChannel()
        self.password.clear()
        self.again.clear()

    def read_log(self):
        text = bytes(self.process.readAllStandardOutput()).decode(errors="replace")
        self.log.moveCursor(QTextCursor.End)
        self.log.insertPlainText(text.replace("\r", "\n"))
        self.log.moveCursor(QTextCursor.End)

    def finished(self, code, status):
        ok = code == 0 and status == QProcess.NormalExit
        self.progress.setRange(0, 1)
        self.progress.setValue(1 if ok else 0)
        self.status.setText(
            "Done. Shut down, remove the USB drive, then power on again."
            if ok else "Installation stopped. Take a photo of the log if you need help."
        )

    def failed_to_start(self, error):
        if error == QProcess.FailedToStart:
            self.progress.setRange(0, 1)
            self.status.setText("The installer could not be started.")

    def closeEvent(self, event):
        if self.process and self.process.state() != QProcess.NotRunning:
            self.status.setText("Installation is still running. Do not close this window.")
            event.ignore()
        else:
            event.accept()


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    window = Setup()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
