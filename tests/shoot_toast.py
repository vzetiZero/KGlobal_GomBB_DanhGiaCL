"""Xác nhận GUI cho phép nhập enrich 500 và toast xếp chồng đúng."""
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
    window.move(60, 40)
    window.show()
    window.nav.setCurrentRow(1)
    collect = window.pages["Thu thập Chrome"]
    collect.limit.setValue(2000)
    collect.enrich.setValue(500)
    print("enrich value:", collect.enrich.value(), "| max:", collect.enrich.maximum())

    def grab_toast():
        window.toast("Đã bật chế độ chạy ẩn — Chrome không hiện cửa sổ.", "info")
        window.toast("Đã thu thập #12: Ngân Hải (ID 61595409570605)", "success")
        window.toast("Đang đọc chỉ số 3/500 hồ sơ", "warning")
        QTimer.singleShot(800, shoot)

    def shoot():
        app.primaryScreen().grabWindow(0).save(str(OUT / "toast.png"))
        print("toasts:", len(window.toasts.active))
        window.nav.setCurrentRow(1)
        app.processEvents()
        window.grab().save(str(OUT / "collect-500.png"))
        window.close()
        app.quit()

    QTimer.singleShot(900, grab_toast)
    app.exec()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
