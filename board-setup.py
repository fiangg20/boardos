#!/usr/bin/env python3
"""BoardOS graphical installer. It collects answers and passes them to board-install."""

import json
import os
import re
import subprocess
import sys
import zoneinfo

from PySide6.QtCore import QProcess, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QTextCursor
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QPlainTextEdit, QProgressBar, QPushButton, QRadioButton,
    QStackedWidget, QVBoxLayout, QWidget,
)

# board-install checks the same number, change both together
MINIMUM_BYTES = 40_000_000_000
INSTALLER = "/usr/local/bin/board-install"
BASES_ICON = "/usr/local/share/boardos/bases.png"
STEPS = ["Welcome", "Location", "Partitions", "Users", "Summary", "Install", "Finish"]
WELCOME, LOCATION, PARTITIONS, USERS, SUMMARY, INSTALL, FINISH = range(len(STEPS))

EFI_TYPE = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
XBOOTLDR_TYPE = "bc13c2ff-59e6-4262-a352-b275fd6f7172"
HIDDEN_TYPES = {
    "e3c9e316-0b5c-4db8-817d-f92df00215ae": "Reserved",
    "de94bba4-06d1-4d40-a16a-bfd50179d6ac": "Recovery",
}

TEXT, MUTED, ACCENT, DANGER, LINE = "#fcfcfc", "#a7b0bc", "#7fd1ae", "#ff8a7a", "#6b7482"
# kind: (fill, dashed outline or None)
SEGMENTS = {
    "efi": ("#aab1bd", None),
    "windows": ("#5b78a8", None),
    "other": ("#46566e", None),
    "free": ("#202326", "#8b93a0"),
    "boardos": (ACCENT, None),
    "erased": ("#7a3330", DANGER),
}

STYLE = f"""
QWidget {{ background: #202326; color: {TEXT}; font-size: 14px; }}
QLabel {{ background: transparent; }}
QLabel#heading {{ font-size: 20px; font-weight: bold; }}
QLabel#hero {{ font-size: 24px; font-weight: bold; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#small {{ color: {MUTED}; font-size: 12px; }}
QLabel#danger {{ color: {DANGER}; }}
QLabel#problem {{ color: #f4bf6a; font-size: 13px; }}
QFrame#rule {{ background: #3a414c; max-height: 1px; border: 0; }}
QWidget#stepbar {{ background: #292c30; }}
QLabel#step {{ background: #292c30; color: {MUTED}; font-size: 13px; border-top: 3px solid #292c30; padding: 8px 0 11px 0; }}
QLabel#step[active="true"] {{ color: {TEXT}; font-weight: bold; border-top: 3px solid {ACCENT}; }}
QLineEdit, QComboBox {{ background: #141618; border: 1px solid {LINE}; border-radius: 4px; padding: 8px; }}
QLineEdit:focus, QComboBox:focus {{ border: 1px solid {ACCENT}; }}
QPlainTextEdit {{ background: #141618; border: 1px solid #3a414c; border-radius: 4px; color: {MUTED}; font-family: monospace; font-size: 12px; }}
QPushButton {{ background: #292c30; border: 1px solid {LINE}; border-radius: 4px; padding: 8px 22px; }}
QPushButton:focus {{ border: 2px solid {ACCENT}; padding: 7px 21px; }}
QPushButton:disabled {{ color: #6b7482; border-color: #3a414c; }}
QPushButton#primary {{ background: {ACCENT}; color: #0d1a14; border: 2px solid {ACCENT}; font-weight: bold; padding: 7px 21px; }}
QPushButton#primary:focus {{ border: 2px solid {TEXT}; }}
QPushButton#danger {{ background: {DANGER}; color: #0d1a14; border: 2px solid {DANGER}; font-weight: bold; padding: 7px 21px; }}
QPushButton#primary:disabled, QPushButton#danger:disabled {{ background: #3a3f46; border-color: #3a3f46; color: {MUTED}; }}
QRadioButton {{ font-weight: bold; spacing: 10px; }}
QRadioButton::indicator {{ width: 12px; height: 12px; border-radius: 8px; border: 2px solid {LINE}; background: #141618; }}
QRadioButton::indicator:checked {{ border: 2px solid {ACCENT}; background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5, stop:0 {ACCENT}, stop:0.55 {ACCENT}, stop:0.65 #141618, stop:1 #141618); }}
QRadioButton::indicator:focus {{ border: 2px solid {TEXT}; }}
QProgressBar {{ background: #141618; border: 0; border-radius: 2px; max-height: 8px; }}
QProgressBar::chunk {{ background: {ACCENT}; }}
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


def partition_start(name):
    """Offset of a partition in bytes. sysfs always counts 512 byte units."""
    try:
        with open(f"/sys/class/block/{os.path.basename(name)}/start") as handle:
            return int(handle.read()) * 512
    except (OSError, ValueError):
        return 0


def layout_of(disk):
    """Partitions and gaps of a disk, in order, as (name, bytes, kind)."""
    parts = sorted(
        (p for p in disk.get("children", []) if p.get("type") == "part" and p["size"] > 1_000_000),
        key=lambda p: partition_start(p["name"]),
    )
    types = [(p.get("parttype") or "").lower() for p in parts]
    ntfs = [p for p in parts if p.get("fstype") in ("ntfs", "BitLocker")]
    # the biggest NTFS volume next to an EFI partition is almost always C:
    windows = max(ntfs, key=lambda p: p["size"])["name"] if ntfs and EFI_TYPE in types else None

    segments, cursor = [], 0
    for part, parttype in zip(parts, types):
        start = partition_start(part["name"])
        if start - cursor > 1_000_000_000:
            segments.append(("Unallocated", start - cursor, "free"))
        kind, fstype = "other", part.get("fstype") or ""
        if parttype == EFI_TYPE:
            name, kind = "EFI", "efi"
        elif part["name"] == windows:
            name, kind = "Windows", "windows"
        elif parttype == XBOOTLDR_TYPE:
            name = "Linux boot"
        elif parttype in HIDDEN_TYPES:
            name = HIDDEN_TYPES[parttype]
        elif fstype in ("ext4", "btrfs", "xfs"):
            name = "Linux"
        else:
            name = part.get("label") or fstype or "Partition"
        segments.append((name, part["size"], kind))
        cursor = start + part["size"]
    if disk["size"] - cursor > 1_000_000_000:
        segments.append(("Unallocated", disk["size"] - cursor, "free"))
    return segments


def list_disks():
    live_part = output("findmnt", "-no", "SOURCE", "/run/archiso/bootmnt")
    live_disk = output("lsblk", "-no", "PKNAME", live_part).split("\n")[0] if live_part else ""
    data = output("lsblk", "-J", "-b", "-p", "-o", "NAME,TYPE,SIZE,MODEL,PTTYPE,LOG-SEC,FSTYPE,LABEL,PARTTYPE")
    disks = []
    for disk in json.loads(data or "{}").get("blockdevices", []):
        name = disk["name"]
        if disk["type"] != "disk" or "zram" in name or name == f"/dev/{live_disk}":
            continue
        disk["free"] = largest_free_bytes(name, int(disk["log-sec"])) if disk["pttype"] == "gpt" else 0
        disk["layout"] = layout_of(disk)
        disks.append(disk)
    return disks


def gigabytes(size):
    if size < 1e9:
        return f"{size / 1e6:.0f} MB"
    return f"{size / 1e9:.1f} GB" if size < 10e9 else f"{size / 1e9:.0f} GB"


class Logo(QWidget):
    """The board mark, drawn so it stays sharp at any size."""

    def __init__(self, size):
        super().__init__()
        self.setFixedSize(size, size)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.scale(self.width() / 48, self.height() / 48)
        painter.setPen(QPen(QColor(TEXT), 4))
        painter.drawRoundedRect(QRectF(6, 6, 36, 36), 3, 3)
        painter.drawLine(22, 6, 22, 42)
        painter.drawLine(22, 22, 42, 22)
        painter.drawLine(6, 30, 22, 30)


class PartitionBar(QWidget):
    """A disk drawn to scale, with a legend underneath."""

    def __init__(self):
        super().__init__()
        self.segments = []
        self.setFixedHeight(56)

    def set_segments(self, segments):
        self.segments = segments
        self.setAccessibleName(", ".join(f"{name} {gigabytes(size)}" for name, size, _ in segments))
        self.update()

    def style_painter(self, painter, kind):
        fill, outline = SEGMENTS[kind]
        painter.setBrush(QColor(fill))
        painter.setPen(QPen(QColor(outline), 1, Qt.DashLine) if outline else Qt.NoPen)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(LINE), 1))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, 31), 4, 4)
        if not self.segments:
            return

        room = self.width() - 6 - 2 * (len(self.segments) - 1)
        total = sum(size for _, size, _ in self.segments)
        # small partitions still get a visible sliver, the biggest one pays for it
        widths = [max(8, room * size / total) for _, size, _ in self.segments]
        widths[widths.index(max(widths))] -= sum(widths) - room

        x = 3.0
        for (_, _, kind), width in zip(self.segments, widths):
            self.style_painter(painter, kind)
            painter.drawRoundedRect(QRectF(x, 3, width, 26), 2, 2)
            x += width + 2

        font = painter.font()
        font.setPixelSize(12)
        painter.setFont(font)
        metrics = painter.fontMetrics()
        x = 0
        # slivers like the 16 MB Windows reserved partition would only add noise here
        listed = [segment for segment in self.segments if segment[1] >= 100_000_000]
        for index, (name, size, kind) in enumerate(listed):
            needed = 15 + metrics.horizontalAdvance(name) + metrics.horizontalAdvance(gigabytes(size)) + 26
            if x + needed > self.width() - 60:
                painter.setPen(QColor(MUTED))
                painter.drawText(x, 51, f"+{len(listed) - index} more")
                break
            self.style_painter(painter, kind)
            painter.drawRect(QRectF(x + 0.5, 42.5, 9, 9))
            x += 15
            for text, color in ((name, TEXT), (gigabytes(size), MUTED)):
                painter.setPen(QColor(color))
                painter.drawText(x, 51, text)
                x += metrics.horizontalAdvance(text) + 6
            x += 14


def label(text="", name="", wrap=True):
    widget = QLabel(text)
    widget.setWordWrap(wrap)
    widget.setObjectName(name)
    return widget


def rule():
    line = QFrame()
    line.setObjectName("rule")
    line.setFixedHeight(1)
    return line


def button(text, slot, name=""):
    widget = QPushButton(text)
    widget.setObjectName(name)
    widget.clicked.connect(slot)
    return widget


def field(caption, widget):
    box = QVBoxLayout()
    box.setSpacing(6)
    text = QLabel(caption)
    text.setBuddy(widget)
    widget.setAccessibleName(caption)
    box.addWidget(text)
    box.addWidget(widget)
    return box


def page(heading=""):
    widget = QWidget()
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(12)
    if heading:
        layout.addWidget(label(heading, "heading"))
    return widget, layout


def current_after():
    """The two disk drawings, used on the partitions page and on the summary."""
    box = QVBoxLayout()
    box.setSpacing(6)
    bars = PartitionBar(), PartitionBar()
    for title, bar in zip(("Current:", "After:"), bars):
        box.addWidget(QLabel(title))
        box.addWidget(bar)
    return box, bars


class Confirm(QDialog):
    """Yes or no box. With a word set, it has to be typed before the yes button works."""

    def __init__(self, parent, title, text, accept, word="", danger=False):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(14)
        layout.addWidget(label(title, "heading"))
        layout.addWidget(label(text, "danger" if danger else ""))

        yes = button(accept, self.accept, "danger" if danger else "primary")
        yes.setAutoDefault(False)
        if word:
            typed = QLineEdit()
            typed.textChanged.connect(lambda value: yes.setEnabled(value == word))
            layout.addLayout(field(f"Type {word} to continue", typed))
            yes.setEnabled(False)

        back = button("Go back", self.reject)
        back.setDefault(True)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(back)
        row.addWidget(yes)
        layout.addLayout(row)


class Installer(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("BoardOS Installer")
        self.setWindowIcon(QIcon.fromTheme("boardos"))
        self.resize(880, 600)
        self.setMinimumSize(820, 560)

        self.disks = list_disks()
        self.online = None
        self.step = WELCOME
        self.process = None
        self.failed = False
        self.network = QProcess(self)
        self.network.finished.connect(self.network_checked)

        self.pages = QStackedWidget()
        for build in (self.welcome_page, self.location_page, self.partitions_page, self.users_page,
                      self.summary_page, self.install_page, self.finish_page):
            self.pages.addWidget(build())

        self.problem = label("", "problem")
        self.back = button("Back", lambda: self.show_step(self.step - 1))
        self.next = button("Next", self.advance, "primary")
        self.cancel = button("Cancel", self.ask_cancel)
        self.close_button = button("Close", self.close)
        self.shutdown = button("Shut down now", self.power_off, "primary")
        nav = QHBoxLayout()
        nav.setContentsMargins(32, 8, 32, 14)
        nav.addWidget(self.problem, 1)
        for widget in (self.back, self.next):
            nav.addWidget(widget)
        nav.addSpacing(8)
        for widget in (self.cancel, self.close_button, self.shutdown):
            nav.addWidget(widget)

        stepbar = QWidget()
        stepbar.setObjectName("stepbar")
        stepbar.setAttribute(Qt.WA_StyledBackground)
        row = QHBoxLayout(stepbar)
        row.setContentsMargins(20, 0, 20, 0)
        row.setSpacing(0)
        self.step_labels = []
        for text in STEPS:
            item = label(text, "step", wrap=False)
            item.setAlignment(Qt.AlignCenter)
            row.addWidget(item, 1)
            self.step_labels.append(item)

        body = QVBoxLayout()
        body.setContentsMargins(32, 24, 32, 0)
        body.addWidget(self.pages)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addLayout(body, 1)
        root.addLayout(nav)
        root.addWidget(stepbar)

        self.show_step(WELCOME)
        self.check_network()

    # pages

    def welcome_page(self):
        widget, layout = page()
        layout.addStretch()
        layout.addWidget(Logo(88), 0, Qt.AlignHCenter)
        hero = label("Welcome to the BoardOS installer", "hero")
        hero.setAlignment(Qt.AlignCenter)
        layout.addWidget(hero)

        credit = QHBoxLayout()
        credit.addStretch()
        icon = QPixmap(BASES_ICON)
        if not icon.isNull():
            picture = QLabel()
            picture.setPixmap(icon.scaled(QSize(16, 16), Qt.KeepAspectRatio, Qt.SmoothTransformation))
            credit.addWidget(picture)
        credit.addWidget(label("by Bases", "small", wrap=False))
        credit.addStretch()
        layout.addLayout(credit)

        checks = QWidget()
        checks.setFixedWidth(360)
        rows = QVBoxLayout(checks)
        rows.setSpacing(8)
        self.checks = []
        for text in ("Started in UEFI mode", "Connected to the internet",
                     f"Drive with at least {MINIMUM_BYTES // 10**9} GB"):
            rows.addWidget(rule())
            row = QHBoxLayout()
            state = QLabel()
            row.addWidget(QLabel(text))
            row.addStretch()
            row.addWidget(state)
            rows.addLayout(row)
            self.checks.append(state)
        rows.addWidget(rule())
        layout.addWidget(checks, 0, Qt.AlignHCenter)
        layout.addStretch()
        return widget

    def location_page(self):
        widget, layout = page("Location")
        self.zones = sorted(z for z in zoneinfo.available_timezones() if "/" in z)
        self.region = QComboBox()
        self.region.addItems(sorted({z.split("/", 1)[0] for z in self.zones}))
        self.city = QComboBox()
        self.region.currentTextChanged.connect(self.fill_cities)
        self.region.setCurrentText("Asia")
        self.fill_cities(self.region.currentText())
        self.city.setCurrentText("Jakarta")

        row = QHBoxLayout()
        row.setSpacing(16)
        row.addLayout(field("Region", self.region), 1)
        row.addLayout(field("Zone", self.city), 1)
        layout.addLayout(row)
        self.zone_note = label("", "muted")
        self.city.currentIndexChanged.connect(lambda _: self.describe_zone())
        layout.addWidget(self.zone_note)
        layout.addStretch()
        self.describe_zone()
        return widget

    def partitions_page(self):
        widget, layout = page()
        self.disk_box = QComboBox()
        row = QHBoxLayout()
        row.setSpacing(12)
        caption = QLabel("Select storage device:")
        caption.setBuddy(self.disk_box)
        row.addWidget(caption)
        row.addWidget(self.disk_box, 1)
        layout.addLayout(row)

        self.dual = QRadioButton("Install alongside Windows")
        self.erase = QRadioButton("Erase disk")
        group = QButtonGroup(widget)
        for radio, text, name in (
            (self.dual, "Uses unallocated space only. Existing partitions stay, "
                        "and a boot menu is added to the EFI partition.", "small"),
            (self.erase, "Deletes everything on the selected device.", "danger"),
        ):
            group.addButton(radio)
            box = QVBoxLayout()
            box.setSpacing(2)
            hint = label(text, name)
            hint.setContentsMargins(28, 0, 0, 0)
            box.addWidget(radio)
            box.addWidget(hint)
            layout.addLayout(box)
        self.dual.setChecked(True)

        bars, self.disk_bars = current_after()
        layout.addLayout(bars)
        layout.addStretch()
        self.disk_box.currentIndexChanged.connect(lambda _: self.refresh())
        self.dual.toggled.connect(lambda _: self.refresh())
        return widget

    def users_page(self):
        widget, layout = page("Users")
        self.user = QLineEdit()
        self.user.setPlaceholderText("lowercase")
        self.password = QLineEdit()
        self.again = QLineEdit()
        for entry in (self.password, self.again):
            entry.setEchoMode(QLineEdit.Password)
        name = field("What name do you want to use to log in?", self.user)
        self.user.setFixedWidth(400)
        layout.addLayout(name)
        row = QHBoxLayout()
        row.setSpacing(16)
        row.addLayout(field("Choose a password", self.password))
        row.addLayout(field("Repeat password", self.again))
        layout.addLayout(row)
        layout.addStretch()
        for entry in (self.user, self.password, self.again):
            entry.textChanged.connect(lambda _: self.validate())
        return widget

    def summary_page(self):
        widget, layout = page("Summary")
        self.summary = {}
        layout.addWidget(rule())
        for title in ("Location", "Users", "Partitions"):
            row = QHBoxLayout()
            head = QLabel(f"<b>{title}</b>")
            head.setFixedWidth(130)
            value = label()
            row.addWidget(head)
            row.addWidget(value, 1)
            layout.addLayout(row)
            layout.addWidget(rule())
            self.summary[title] = value
        bars, self.summary_bars = current_after()
        layout.addLayout(bars)
        layout.addStretch()
        return widget

    def install_page(self):
        widget, layout = page()
        splash, inner = page()
        inner.addStretch()
        inner.addWidget(Logo(72), 0, Qt.AlignHCenter)
        self.run_title = label("Installing BoardOS", "hero")
        self.run_title.setAlignment(Qt.AlignCenter)
        inner.addWidget(self.run_title)
        hint = label("Packages are downloaded as they are installed.", "muted")
        hint.setAlignment(Qt.AlignCenter)
        inner.addWidget(hint)
        inner.addStretch()

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(2000)
        self.views = QStackedWidget()
        self.views.addWidget(splash)
        self.views.addWidget(self.log)

        self.status = label("Keep the computer on and connected to the internet.", "muted")
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.log_button = button("Show log", lambda: self.show_log(self.views.currentIndex() == 0))
        column = QVBoxLayout()
        column.addWidget(self.status)
        column.addWidget(self.progress)
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addLayout(column, 1)
        row.addWidget(self.log_button, 0, Qt.AlignBottom)

        layout.addWidget(self.views, 1)
        layout.addLayout(row)
        return widget

    def finish_page(self):
        widget, layout = page()
        layout.addStretch()
        layout.addWidget(Logo(72), 0, Qt.AlignHCenter)
        for text, name in (("All done.", "hero"), ("BoardOS is installed.", ""),
                           ("Shut down, remove the USB drive, then power on again.", "muted")):
            item = label(text, name)
            item.setAlignment(Qt.AlignCenter)
            layout.addWidget(item)
        layout.addStretch()
        return widget

    # state

    @property
    def word(self):
        return "INSTALL" if self.dual.isChecked() else "ERASE"

    @property
    def zone(self):
        return f"{self.region.currentText()}/{self.city.currentText()}"

    @property
    def running(self):
        return bool(self.process) and self.process.state() != QProcess.NotRunning

    def selected_disk(self):
        row = self.disk_box.currentIndex()
        return self.disks[row] if 0 <= row < len(self.disks) else None

    def fill_cities(self, region):
        self.city.clear()
        self.city.addItems([z.split("/", 1)[1] for z in self.zones if z.startswith(region + "/")])

    def describe_zone(self):
        self.zone_note.setText(
            f"Time zone: {self.zone}\n"
            "Language: English (US). Keyboard: US. Both can be changed later in System Settings."
        )

    def refresh_disks(self):
        chosen = self.disk_box.currentIndex()
        self.disks = list_disks()
        self.disk_box.blockSignals(True)
        self.disk_box.clear()
        for disk in self.disks:
            model = (disk["model"] or "Disk").strip()
            self.disk_box.addItem(f"{model}, {gigabytes(disk['size'])} ({disk['name']})")
        if self.disks:
            self.disk_box.setCurrentIndex(chosen if 0 <= chosen < len(self.disks) else 0)
        self.disk_box.blockSignals(False)

    def check_network(self):
        self.network.start("curl", ["-fsI", "--max-time", "8", "https://archlinux.org"])

    def network_checked(self, code, status):
        self.online = code == 0 and status == QProcess.NormalExit
        if not self.online and self.step == WELCOME:
            QTimer.singleShot(3000, self.check_network)
        self.validate()

    # the same rules board-install applies, so nothing fails halfway

    def welcome_problem(self):
        uefi = os.path.isdir("/sys/firmware/efi")
        drive = any(disk["size"] >= MINIMUM_BYTES for disk in self.disks)
        for state, ok in zip(self.checks, (uefi, self.online, drive)):
            state.setText("Checking" if ok is None else "Yes" if ok else "No")
            color = MUTED if ok is None else ACCENT if ok else DANGER
            state.setStyleSheet(f"color: {color}; font-weight: bold;")
        if not uefi:
            return "Restart and boot the USB drive in UEFI mode."
        if not drive:
            return f"No drive with at least {MINIMUM_BYTES // 10**9} GB was found."
        if self.online is None:
            return "Checking the internet connection..."
        if not self.online:
            return "Connect to Wi-Fi or plug in a network cable to continue."
        return ""

    def disk_problem(self):
        disk = self.selected_disk()
        if not disk:
            return "No usable disk found."
        minimum = MINIMUM_BYTES // 10**9
        if not self.dual.isChecked():
            return "" if disk["size"] >= MINIMUM_BYTES else f"The disk must be at least {minimum} GB."
        if disk["pttype"] != "gpt":
            return "Dual boot needs a GPT disk."
        types = [(p.get("parttype") or "").lower() for p in disk.get("children", [])]
        if EFI_TYPE not in types:
            return "No EFI partition on this disk. Pick the disk that has Windows."
        if XBOOTLDR_TYPE in types:
            return "This disk has a Linux boot partition. Delete the old Linux partitions first."
        if disk["free"] < MINIMUM_BYTES:
            return f"Not enough unallocated space. Shrink Windows to free at least {minimum} GB."
        return ""

    def users_problem(self):
        name, password = self.user.text(), self.password.text()
        if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,30}", name) or name == "root":
            return "Use a lowercase username other than root."
        if not password or password != self.again.text():
            return "Passwords are empty or do not match."
        if password != password.strip():
            return "The password cannot start or end with a space."
        return ""

    def draw_disk(self):
        disk = self.selected_disk()
        before, after = [], []
        if disk:
            before = after = disk["layout"]
            if not self.dual.isChecked():
                efi = 1 << 30
                before = [(name, size, "erased") for name, size, _ in before]
                after = [("EFI", efi, "efi"), ("BoardOS", disk["size"] - efi, "boardos")]
            elif not self.disk_problem():
                gaps = [i for i, (_, _, kind) in enumerate(before) if kind == "free"]
                if gaps:
                    target = max(gaps, key=lambda i: before[i][1])
                    after = list(before)
                    after[target] = ("BoardOS", before[target][1], "boardos")
        for now, then in (self.disk_bars, self.summary_bars):
            now.set_segments(before)
            then.set_segments(after)

    def refresh(self):
        self.draw_disk()
        self.validate()

    def validate(self):
        checks = {WELCOME: self.welcome_problem, PARTITIONS: self.disk_problem, USERS: self.users_problem}
        problem = checks[self.step]() if self.step in checks else ""
        self.problem.setText(problem)
        self.next.setEnabled(not problem and self.step < INSTALL)

    def show_step(self, step):
        self.step = step
        if step == PARTITIONS:
            self.refresh_disks()
        if step == SUMMARY:
            disk = self.selected_disk()["name"]
            self.summary["Location"].setText(f"Time zone {self.zone}")
            self.summary["Users"].setText(f'Account "{self.user.text()}"')
            self.summary["Partitions"].setText(
                f"Install alongside Windows on {disk}" if self.dual.isChecked()
                else f"Erase {disk} and install BoardOS"
            )
        self.pages.setCurrentIndex(step)
        for index, item in enumerate(self.step_labels):
            item.setProperty("active", index == step)
            item.style().unpolish(item)
            item.style().polish(item)

        for widget in (self.back, self.next, self.cancel):
            widget.setVisible(step < FINISH)
        for widget in (self.close_button, self.shutdown):
            widget.setVisible(step == FINISH)
        self.back.setEnabled(WELCOME < step < INSTALL)
        self.cancel.setEnabled(step != INSTALL)
        self.next.setText("Install" if step == SUMMARY else "Next")
        self.refresh()
        if self.next.isEnabled():
            self.next.setFocus()

    def advance(self):
        if self.step < SUMMARY:
            self.show_step(self.step + 1)
        elif self.confirm_install():
            self.install()

    def confirm_install(self):
        disk = self.selected_disk()["name"]
        if self.dual.isChecked():
            return Confirm(
                self, "Start installing?",
                "BoardOS will write to the unallocated space. Back up your files first. "
                "If BitLocker is on, keep your recovery key ready.",
                "Install now",
            ).exec() == QDialog.Accepted
        return Confirm(
            self, f"Erase {disk}?",
            f"Everything on {disk} will be deleted and cannot be brought back.",
            "Install now", word="ERASE", danger=True,
        ).exec() == QDialog.Accepted

    def ask_cancel(self):
        text = ("The installation did not finish. The disk may be partly changed."
                if self.failed else "Your disks have not been changed.")
        if Confirm(self, "Cancel setup?", text, "Cancel setup", danger=True).exec() == QDialog.Accepted:
            self.close()

    # install

    def install(self):
        password = self.password.text()
        answers = [
            "1" if self.dual.isChecked() else "2",
            self.selected_disk()["name"],
            self.user.text(),
            password,
            password,
            self.zone,
            self.word,
        ]
        self.show_step(INSTALL)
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

    def show_log(self, visible):
        self.views.setCurrentIndex(1 if visible else 0)
        self.log_button.setText("Hide log" if visible else "Show log")

    def read_log(self):
        text = bytes(self.process.readAllStandardOutput()).decode(errors="replace")
        self.log.moveCursor(QTextCursor.End)
        self.log.insertPlainText(text.replace("\r", "\n"))
        self.log.moveCursor(QTextCursor.End)

    def finished(self, code, status):
        self.read_log()
        if code == 0 and status == QProcess.NormalExit:
            self.show_step(FINISH)
        else:
            self.stop("Installation stopped. Take a photo of the log if you need help.")

    def failed_to_start(self, error):
        if error == QProcess.FailedToStart:
            self.stop("The installer could not be started.")

    def stop(self, message):
        self.failed = True
        self.run_title.setText("Installation stopped")
        self.status.setObjectName("danger")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        self.status.setText(message)
        self.progress.hide()
        self.cancel.setEnabled(True)
        self.show_log(True)

    def power_off(self):
        QProcess.startDetached("systemctl", ["poweroff"])

    def closeEvent(self, event):
        if self.running:
            self.status.setText("Installation is still running. Do not close this window.")
            event.ignore()
        else:
            event.accept()


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    window = Installer()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
