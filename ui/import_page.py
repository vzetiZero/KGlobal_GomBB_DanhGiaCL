"""Màn hình nhập dữ liệu: chọn file, xem trước, ánh xạ cột, import."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QMessageBox,
    QProgressBar, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from services import importer
from ui.theme import MUTED, SUCCESS, WARNING


class ImportWorker(QObject):
    finished = Signal(dict)
    failed = Signal(str)

    def __init__(self, path: Path, mapping: dict, criteria: dict):
        super().__init__()
        self.path, self.mapping, self.criteria = path, mapping, criteria

    def run(self) -> None:
        try:
            report = importer.import_file(self.path, self.mapping, self.criteria)
        except (OSError, ValueError) as exc:
            self.failed.emit(str(exc))
            return
        self.finished.emit(report)


class ImportPage(QWidget):
    report_ready = Signal(dict, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Page")
        self.path: Path | None = None
        self.columns: list[str] = []
        self.preview: list[dict] = []
        self.mapping_boxes: dict[str, QComboBox] = {}
        self.thread: QThread | None = None
        self.worker: ImportWorker | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 12, 12)
        layout.setSpacing(12)

        title = QLabel("Nhập dữ liệu")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Nhập CSV, XLSX hoặc JSON · ánh xạ cột · kiểm tra · import")
        subtitle.setObjectName("PageSub")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        picker = QFrame()
        picker.setObjectName("Card")
        box = QHBoxLayout(picker)
        box.setContentsMargins(16, 14, 16, 14)
        self.file_label = QLabel("Chưa chọn file")
        self.file_label.setObjectName("PageSub")
        browse = QPushButton("Chọn file…")
        browse.clicked.connect(self.pick_file)
        self.import_button = QPushButton("Import")
        self.import_button.setObjectName("Primary")
        self.import_button.setEnabled(False)
        self.import_button.clicked.connect(self.start_import)
        box.addWidget(self.file_label, 1)
        box.addWidget(browse)
        box.addWidget(self.import_button)
        layout.addWidget(picker)

        mapping_card = QFrame()
        mapping_card.setObjectName("Card")
        grid = QGridLayout(mapping_card)
        grid.setContentsMargins(16, 14, 16, 14)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        heading = QLabel("Ánh xạ cột")
        heading.setObjectName("CardTitle")
        grid.addWidget(heading, 0, 0, 1, 4)
        fields = [
            ("name", "Tên hiển thị *"), ("profile_url", "Profile URL"), ("id", "ID"),
            ("headline", "Mô tả/headline"), ("work", "Công việc"), ("city", "Thành phố"),
            ("followers_count", "Người theo dõi"), ("friends_count", "Bạn bè"),
            ("business_description", "Mô tả kinh doanh"), ("business_category", "Ngành hàng"),
        ]
        for index, (field, caption) in enumerate(fields):
            row, col = 1 + index // 2, (index % 2) * 2
            label = QLabel(caption)
            label.setObjectName("RowLabel")
            label.setMinimumWidth(130)
            label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            combo = QComboBox()
            combo.setMinimumWidth(230)
            combo.setMinimumHeight(30)
            self.mapping_boxes[field] = combo
            grid.addWidget(label, row, col)
            grid.addWidget(combo, row, col + 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        layout.addWidget(mapping_card)

        preview_card = QFrame()
        preview_card.setObjectName("Card")
        preview_box = QVBoxLayout(preview_card)
        preview_box.setContentsMargins(16, 14, 16, 14)
        heading = QLabel("Xem trước 20 dòng đầu")
        heading.setObjectName("CardTitle")
        preview_box.addWidget(heading)
        self.preview_table = QTableWidget(0, 0)
        self.preview_table.setMinimumHeight(220)
        self.preview_table.verticalHeader().setVisible(False)
        preview_box.addWidget(self.preview_table)
        layout.addWidget(preview_card, 1)

        self.status = QLabel("Chọn file để bắt đầu.")
        self.status.setObjectName("PageSub")
        layout.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setMaximumHeight(8)
        layout.addWidget(self.progress)

    def pick_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Chọn dữ liệu", "", "Dữ liệu (*.csv *.xlsx *.xlsm *.json);;Tất cả (*.*)")
        if not path:
            return
        self.load_file(Path(path))

    def load_file(self, path: Path) -> None:
        try:
            columns, rows = importer.read_rows(path)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Không đọc được file", str(exc))
            return
        if not rows:
            QMessageBox.warning(self, "File rỗng", "Không có dòng dữ liệu nào.")
            return
        self.path, self.columns, self.preview = path, columns, rows[:20]
        self.file_label.setText(f"{path.name} · {len(rows)} dòng · {len(columns)} cột")
        self.status.setText("Kiểm tra ánh xạ rồi bấm Import.")
        self._fill_mapping(columns)
        self._fill_preview(columns, self.preview)
        self.import_button.setEnabled(True)

    def _fill_mapping(self, columns: list[str]) -> None:
        suggested = importer.suggest_mapping(columns)
        for field, combo in self.mapping_boxes.items():
            combo.blockSignals(True)
            combo.clear()
            combo.addItem("— không dùng —", "")
            for column in columns:
                combo.addItem(column, column)
            if suggested.get(field):
                index = combo.findData(suggested[field])
                if index >= 0:
                    combo.setCurrentIndex(index)
            combo.blockSignals(False)

    def _fill_preview(self, columns: list[str], rows: list[dict]) -> None:
        self.preview_table.setColumnCount(len(columns))
        self.preview_table.setHorizontalHeaderLabels(columns)
        self.preview_table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, column in enumerate(columns):
                value = row.get(column)
                item = QTableWidgetItem("" if value is None else str(value))
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.preview_table.setItem(r, c, item)
        self.preview_table.resizeColumnsToContents()

    def mapping(self) -> dict[str, str]:
        return {field: combo.currentData() for field, combo in self.mapping_boxes.items()
                if combo.currentData()}

    def start_import(self) -> None:
        if not self.path:
            return
        if "name" not in self.mapping():
            QMessageBox.warning(self, "Thiếu ánh xạ", "Cần ánh xạ ít nhất cột tên hiển thị.")
            return
        self.import_button.setEnabled(False)
        self.progress.setRange(0, 0)
        self.status.setText("Đang import và chấm điểm…")
        self.thread = QThread(self)
        self.worker = ImportWorker(self.path, self.mapping(), {})
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.finished.connect(self._done)
        self.worker.failed.connect(self._failed)
        self.thread.start()

    def _done(self, report: dict) -> None:
        self._stop_thread()
        summary = report["summary"]
        self.status.setText(
            f"Đã import {summary['profiles']} hồ sơ · trùng {summary['duplicates']} · "
            f"lỗi {summary['issues']['error']} · cảnh báo {summary['issues']['warning']}")
        self.import_button.setEnabled(True)
        self.report_ready.emit(report, str(self.path))

    def _failed(self, message: str) -> None:
        self._stop_thread()
        self.status.setText("Import thất bại.")
        self.import_button.setEnabled(True)
        QMessageBox.critical(self, "Import thất bại", message)

    def _stop_thread(self) -> None:
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        if self.thread:
            self.thread.quit()
            self.thread.wait(3000)
            self.thread = None
