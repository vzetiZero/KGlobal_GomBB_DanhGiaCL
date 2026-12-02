"""Kiểu hiển thị dùng chung cho GUI FFI."""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QApplication

ACCENT = "#0b63ce"
SUCCESS = "#1a7f37"
WARNING = "#9a6700"
DANGER = "#a40e26"
MUTED = "#57606a"
FAINT = "#8c959f"
TEXT = "#1f2328"
BORDER = "#d8dee4"
CARD = "#ffffff"
BG = "#f6f8fa"

TIER_COLOR = {"HIGH": SUCCESS, "MEDIUM": WARNING, "LOW": MUTED, "UNKNOWN": FAINT}
LABEL_COLOR = {
    "STRONG_MATCH": SUCCESS, "POTENTIAL_MATCH": ACCENT, "NEEDS_MORE_DATA": WARNING,
    "LOW_EVIDENCE": WARNING, "LOW_MATCH": MUTED, "INSUFFICIENT_DATA": FAINT,
    "LOCKED_PROFILE": DANGER,
}
OBS_COLOR = {"OPEN": SUCCESS, "LIMITED": WARNING, "LOCKED": DANGER, "UNAVAILABLE": FAINT}
LABEL_VI = {
    "STRONG_MATCH": "Phù hợp cao", "POTENTIAL_MATCH": "Tiềm năng",
    "NEEDS_MORE_DATA": "Cần thêm dữ liệu", "LOW_EVIDENCE": "Bằng chứng ít",
    "LOW_MATCH": "Ít phù hợp", "INSUFFICIENT_DATA": "Chưa đủ dữ liệu",
    "LOCKED_PROFILE": "Trang bị khóa",
}

STYLESHEET = f"""
QMainWindow, QWidget#Page {{ background: {BG}; }}
QWidget#Card {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 12px; }}
QLabel#PageTitle {{ font-size: 20px; font-weight: 600; color: {TEXT}; }}
QLabel#PageSub {{ color: {MUTED}; font-size: 13px; }}
QLabel#CardTitle {{ font-size: 15px; font-weight: 600; color: {TEXT}; }}
QLabel#KpiValue {{ font-size: 28px; font-weight: 600; color: {TEXT}; }}
QLabel#KpiLabel {{ color: {MUTED}; font-size: 12px; }}
QLabel#RowLabel {{ color: {MUTED}; font-size: 12px; }}
QLabel#RowValue {{ font-size: 13px; font-weight: 500; color: {TEXT}; }}
QPushButton {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 8px;
               padding: 6px 12px; color: {TEXT}; }}
QPushButton:hover {{ border-color: {ACCENT}; color: {ACCENT}; }}
QPushButton:focus {{ border-color: {ACCENT}; outline: none; }}
QPushButton#Primary {{ background: {ACCENT}; border-color: {ACCENT}; color: #ffffff; font-weight: 500; }}
QPushButton#Primary:hover {{ background: #0a58b8; }}
QPushButton:disabled {{ color: {FAINT}; border-color: #e5e9ee; background: {CARD}; }}
QPushButton#Danger {{ background: {DANGER}; border-color: {DANGER}; color: #ffffff; font-weight: 500; }}
QPushButton#Danger:hover {{ background: #82071e; color: #ffffff; }}
QPushButton#Danger:disabled {{ background: #e8b4bc; border-color: #e8b4bc; color: #ffffff; }}
QPushButton#Primary:disabled {{ background: #9fbfe6; border-color: #9fbfe6; color: #ffffff; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background: {CARD}; border: 1px solid {BORDER}; border-radius: 8px;
    padding: 4px 8px; min-height: 24px; color: {TEXT}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {ACCENT}; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: {MUTED}; background: {BG}; }}
QTableView {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 12px;
              gridline-color: #eef1f4; selection-background-color: #eaf1fb;
              selection-color: {TEXT}; }}
QHeaderView::section {{ background: {BG}; border: none; border-bottom: 1px solid {BORDER};
                        padding: 8px; font-weight: 500; color: {MUTED}; }}
QListWidget#Nav {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 12px;
                   padding: 8px; outline: none; }}
QListWidget#Nav::item {{ padding: 8px 12px; border-radius: 8px; color: {TEXT}; border: none; }}
QListWidget#Nav::item:selected {{ background: #eaf1fb; color: {ACCENT}; font-weight: 500; border: none; }}
QListWidget#Nav::item:hover {{ background: #f1f5fb; }}
QListWidget#Nav::item:focus {{ border: none; outline: none; }}
QProgressBar {{ border: none; background: #eaeef2; border-radius: 4px; height: 8px; text-align: center; }}
QProgressBar::chunk {{ border-radius: 4px; background: {ACCENT}; }}
QTextBrowser {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 12px; padding: 8px; }}
QStatusBar {{ color: {MUTED}; }}
QToolTip {{ background: {CARD}; color: {TEXT}; border: 1px solid {BORDER}; padding: 4px 8px; }}
QScrollArea#PageScroll {{ background: transparent; border: none; }}
QWidget#PageViewport {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 11px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #c5ccd4; border-radius: 5px; min-height: 32px; }}
QScrollBar::handle:vertical:hover {{ background: #aab2bb; }}
QScrollBar:horizontal {{ background: transparent; height: 11px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #c5ccd4; border-radius: 5px; min-width: 32px; }}
QScrollBar::handle:horizontal:hover {{ background: #aab2bb; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""


def apply_theme(app: QApplication) -> None:
    font = QFont("Segoe UI", 10)
    app.setFont(font)
    app.setStyleSheet(STYLESHEET)
