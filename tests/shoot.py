"""Chụp ảnh giao diện: bảng có STT/phân trang/link, sidebar thu gọn, toast."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from ui.main_window import MainWindow  # noqa: E402
from ui.theme import apply_theme  # noqa: E402

OUT = ROOT / "docs" / "screens"


def main() -> int:
    app = QApplication([])
    apply_theme(app)
    window = MainWindow()
    window.resize(1440, 900)
    window.move(30, 20)
    window.show()

    def step():
        window.nav.setCurrentRow(3)
        app.processEvents()
        window.grab().save(str(OUT / "database.png"))
        # Trang 2 để thấy STT liên tục
        db = window.pages["Cơ sở dữ liệu"]
        db.paged.pager.next.click()
        app.processEvents()
        window.grab().save(str(OUT / "database-page2.png"))
        first = db.paged.table.model().index(0, 0).data()
        print("STT trang 2:", first, "| rows:", db.paged.table.model().rowCount(),
              "| total:", db.paged.pager.total)
        # Sidebar thu gọn
        window.toggle_nav()
        app.processEvents()
        window.grab().save(str(OUT / "sidebar-collapsed.png"))
        print("sidebar width:", window.sidebar.width())
        window.toggle_nav()
        # Toast xếp đúng
        window.toast("Đã bật chế độ chạy ẩn — Chrome không hiện cửa sổ.", "info")
        window.toast("Đã thu thập #12: Ngân Hải (ID 61595409570605)", "success")
        window.toast("Đang đọc chỉ số 3/500 hồ sơ", "warning")
        QTimer.singleShot(900, shoot)

    def shoot():
        app.primaryScreen().grabWindow(0).save(str(OUT / "toast.png"))
        print("toasts:", len(window.toasts.active))
        window.close()
        app.quit()

    QTimer.singleShot(900, step)
    app.exec()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
