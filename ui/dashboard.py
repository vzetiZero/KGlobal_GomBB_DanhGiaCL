"""Màn hình Dashboard theo mockup: KPI, biểu đồ phân bố, nguồn và job gần đây."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget,
)

from ui.theme import ACCENT, DANGER, LABEL_COLOR, LABEL_VI, MUTED, SUCCESS, TIER_COLOR, WARNING
from ui.widgets import KpiCard, ScoreBar, StatusChip


class DistributionBar(QWidget):
    """Thanh phân bố ngang có chú thích, không cần thư viện biểu đồ."""

    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 8)
        self.title = QLabel(title)
        self.title.setObjectName("RowLabel")
        layout.addWidget(self.title)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(6)
        layout.addLayout(self.rows)

    def set_data(self, data: list[tuple[str, int, str]], total: int) -> None:
        while self.rows.count():
            item = self.rows.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for text, count, color in data:
            row = QWidget()
            box = QHBoxLayout(row)
            box.setContentsMargins(0, 0, 0, 0)
            box.setSpacing(10)
            label = QLabel(text)
            label.setFixedWidth(200)
            label.setWordWrap(False)
            bar = QProgressRow(count, total, color)
            bar.setMinimumWidth(60)
            value = QLabel(str(count))
            value.setFixedWidth(36)
            value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            row.setFixedHeight(24)
            box.addWidget(label)
            box.addWidget(bar, 1)
            box.addWidget(value)
            self.rows.addWidget(row)


class QProgressRow(QWidget):
    def __init__(self, count: int, total: int, color: str, parent=None):
        super().__init__(parent)
        self.ratio = (count / total) if total else 0
        self.color = color
        self.setMinimumHeight(10)

    def paintEvent(self, event) -> None:
        from PySide6.QtGui import QColor, QPainter

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#eaeef2"))
        painter.drawRoundedRect(0, 2, self.width(), 6, 3, 3)
        if self.ratio > 0:
            painter.setBrush(QColor(self.color))
            painter.drawRoundedRect(0, 2, max(int(self.width() * self.ratio), 4), 6, 3, 3)


class DashboardPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Page")
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        content = QWidget()
        scroll.setWidget(content)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(4, 4, 12, 12)
        layout.setSpacing(16)

        header = QHBoxLayout()
        title = QLabel("Tổng quan")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Tổng quan dữ liệu")
        subtitle.setObjectName("PageSub")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(subtitle)
        layout.addLayout(header)

        cards = QHBoxLayout()
        cards.setSpacing(14)
        self.cards = {
            "profiles": KpiCard("Hồ sơ nhập"),
            "valid": KpiCard("Hồ sơ hợp lệ"),
            "duplicates": KpiCard("Bản ghi trùng"),
            "high_reach": KpiCard("Tầm ảnh hưởng cao"),
        }
        for card in self.cards.values():
            cards.addWidget(card)
        layout.addLayout(cards)

        self.notice = QLabel("Số liệu lấy từ báo cáo đang mở. Không phải dữ liệu minh họa.")
        self.notice.setObjectName("PageSub")
        layout.addWidget(self.notice)

        grid = QGridLayout()
        grid.setSpacing(14)
        layout.addLayout(grid)

        analysis = self._card("Profile Analysis – điểm trung bình")
        self.dq_bar = ScoreBar("Profile Data Quality", SUCCESS)
        self.bf_bar = ScoreBar("Business Fit", ACCENT)
        self.coverage_bar = ScoreBar("Evidence Coverage", WARNING)
        for bar in (self.dq_bar, self.bf_bar, self.coverage_bar):
            analysis.layout().addWidget(bar)
        self.chip_row = QHBoxLayout()
        self.primary_chip = StatusChip("—", MUTED)
        self.chip_row.addWidget(self.primary_chip)
        self.chip_row.addStretch()
        analysis.layout().addLayout(self.chip_row)
        grid.addWidget(analysis, 0, 0)

        distribution = self._card("Phân bố phân loại")
        self.distribution = DistributionBar("")
        distribution.layout().addWidget(self.distribution)
        grid.addWidget(distribution, 0, 1)

        reach_card = self._card("Phân bố tầm ảnh hưởng")
        self.reach_dist = DistributionBar("")
        reach_card.layout().addWidget(self.reach_dist)
        grid.addWidget(reach_card, 1, 0)

        obs_card = self._card("Mức quan sát hồ sơ")
        self.obs_dist = DistributionBar("")
        obs_card.layout().addWidget(self.obs_dist)
        grid.addWidget(obs_card, 1, 1)

        sources = self._card("Nguồn dữ liệu và phiên chạy")
        self.sources = QLabel("—")
        self.sources.setWordWrap(True)
        self.sources.setObjectName("PageSub")
        self.sources.setTextInteractionFlags(Qt.TextSelectableByMouse)
        sources.layout().addWidget(self.sources)
        layout.addWidget(sources)
        layout.addStretch()

    @staticmethod
    def _card(title: str) -> QFrame:
        frame = QFrame()
        frame.setObjectName("Card")
        box = QVBoxLayout(frame)
        box.setContentsMargins(18, 16, 18, 16)
        heading = QLabel(title)
        heading.setObjectName("CardTitle")
        box.addWidget(heading)
        return frame

    def load(self, report: dict | None, source: str = "") -> None:
        if not report:
            for card in self.cards.values():
                card.set("—")
            self.sources.setText("Chưa có báo cáo. Vào Import Center hoặc Thu thập để tạo dữ liệu.")
            return
        summary = report.get("summary", {})
        meta = report.get("metadata", {})
        rows = report.get("results", [])

        self.cards["profiles"].set(summary.get("profiles", len(rows)))
        self.cards["valid"].set(summary.get("valid", sum(1 for r in rows if r.get("id") or r.get("profile_url"))))
        self.cards["duplicates"].set(summary.get("duplicates", 0))
        self.cards["high_reach"].set(summary.get("high_reach", 0))
        displayed = summary.get("displayed_total") or meta.get("displayed_total")
        coverage = ""
        if displayed:
            collected = summary.get("profiles", len(rows))
            coverage = (f" · độ đầy đủ {collected}/{displayed} "
                        f"({collected / displayed * 100:.0f}%)")
            if collected < displayed:
                coverage += " — Facebook không trả thêm"
        self.notice.setText(
            f"Nguồn: {meta.get('source_name') or meta.get('profile_url') or meta.get('source') or '—'} · "
            f"tạo lúc {meta.get('generated_at', '—')}{coverage}"
        )

        dq = [r["dq_score"] for r in rows if r.get("dq_score") is not None]
        bf = [r["bf_score"] for r in rows if r.get("bf_score") is not None]
        cov = [r["bf_coverage"] for r in rows if r.get("bf_coverage") is not None]
        self.dq_bar.set_value(sum(dq) / len(dq) if dq else None)
        self.bf_bar.set_value(sum(bf) / len(bf) if bf else None)
        self.coverage_bar.set_value(sum(cov) / len(cov) if cov else None)

        primary = max(summary.get("classified", {}).items(), key=lambda item: item[1], default=("", 0))
        if primary[0]:
            self.primary_chip.setText(f"{LABEL_VI.get(primary[0], primary[0])} · {primary[1]} hồ sơ")
            self.primary_chip.set_color(LABEL_COLOR.get(primary[0], MUTED))
        else:
            self.primary_chip.setText("Chưa phân loại")
            self.primary_chip.set_color(MUTED)

        total = len(rows) or 1
        self.distribution.set_data(
            sorted([(LABEL_VI.get(k, k), v, LABEL_COLOR.get(k, MUTED))
                    for k, v in summary.get("classified", {}).items()], key=lambda x: -x[1]), total)
        self.reach_dist.set_data(
            [("Tầm ảnh hưởng cao", summary.get("reach_tiers", {}).get("HIGH", 0), TIER_COLOR["HIGH"]),
             ("Trung bình", summary.get("reach_tiers", {}).get("MEDIUM", 0), TIER_COLOR["MEDIUM"]),
             ("Thấp", summary.get("reach_tiers", {}).get("LOW", 0), TIER_COLOR["LOW"]),
             ("Chưa quan sát được", summary.get("reach_tiers", {}).get("UNKNOWN", 0), "#8c959f")], total)
        self.obs_dist.set_data(
            [("Mở – quan sát tốt", summary.get("observability", {}).get("OPEN", 0), SUCCESS),
             ("Hạn chế thông tin", summary.get("observability", {}).get("LIMITED", 0), WARNING),
             ("Bị khóa", summary.get("observability", {}).get("LOCKED", 0), DANGER),
             ("Không khả dụng", summary.get("observability", {}).get("UNAVAILABLE", 0), "#8c959f")], total)

        health = meta.get("health") or {}
        lines = [
            f"<b>Loại nguồn:</b> {meta.get('source', '—')}",
            f"<b>Hồ sơ gốc:</b> {meta.get('profile_url') or '—'}",
            f"<b>Tiêu đề:</b> {meta.get('title') or '—'}",
            f"<b>Số hồ sơ đã làm giàu:</b> {meta.get('enriched', summary.get('enriched', 0))}",
            f"<b>Phiên bản chấm điểm:</b> {meta.get('scoring_version', '—')}",
        ]
        if meta.get("source_name"):
            lines.append(f"<b>File nhập:</b> {meta['source_name']}")
        if health:
            lines.append(f"<b>Phiên Chrome:</b> {'hợp lệ' if health.get('has_login') else 'thiếu đăng nhập'}")
        if meta.get("ai_summary"):
            lines.append("<b>Tổng hợp AI:</b> đã tạo cho báo cáo này")
        self.sources.setText("<br>".join(lines))
        if source:
            self.notice.setToolTip(source)
