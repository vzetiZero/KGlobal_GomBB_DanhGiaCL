"""Smoke test GUI hợp nhất: mọi màn hình nạp được báo cáo thật và không lỗi."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from ui.main_window import NAV, MainWindow  # noqa: E402
from ui.theme import apply_theme  # noqa: E402

state = {"ok": False, "detail": ""}


def main() -> int:
    # Console Windows mặc định cp1252 không in được tiếng Việt → lỗi khi báo kết quả.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    app = QApplication([])
    apply_theme(app)
    window = MainWindow()
    window.show()

    def check():
        try:
            assert window.report is not None, "Không nạp được báo cáo JSON"
            rows = len(window.report["results"])
            assert rows > 0, "Báo cáo rỗng"
            assert window.pages["Tổng quan"].cards["profiles"].value.text() != "—"

            # Mọi màn hình phải nạp không lỗi.
            for index, (name, _) in enumerate(NAV):
                window.nav.setCurrentRow(index)
                app.processEvents()
                # Mỗi trang được bọc trong QScrollArea; so sánh trang bên trong.
                assert window.current_page() is window.pages[name], name

            # Thứ tự menu: Thu thập Chrome đứng trước Nhập dữ liệu.
            names = [name for name, _ in NAV]
            assert names[0] == "Tổng quan"
            assert names.index("Thu thập Chrome") < names.index("Nhập dữ liệu"), names

            database = window.pages["Cơ sở dữ liệu"]
            database.filters.reach.setCurrentIndex(database.filters.reach.findData("HIGH"))
            app.processEvents()
            high = database.paged.pager.total
            assert high <= rows
            if high == 0:
                # Báo cáo mới có thể chưa có hồ sơ tầm ảnh hưởng cao; kiểm tra toàn bộ.
                database.filters.reach.setCurrentIndex(database.filters.reach.findData(""))
                app.processEvents()
                high = database.paged.pager.total
            database.paged.table.selectRow(0)
            dialog = database.show_detail()
            assert dialog is not None and dialog.isVisible(), "Popup chi tiết không mở"
            assert "Phân loại" in dialog.text() and dialog.text().strip(), "Chi tiết trống"
            first_title = dialog.title.text()
            dialog._step(1)
            if database.paged.table.model().rowCount() > 1:
                assert dialog.title.text() != first_title, "Nút Hồ sơ sau không chuyển hồ sơ"
            dialog._step(-1)
            dialog.close()
            # STT là số thứ tự toàn cục trong báo cáo, phải tăng dần.
            first = database.paged.table.model().index(0, 0).data()
            assert isinstance(first, int) and first >= 1, f"STT không hợp lệ: {first}"
            if database.paged.table.model().rowCount() > 1:
                second = database.paged.table.model().index(1, 0).data()
                assert second > first, f"STT phải tăng dần: {first} -> {second}"
            link_col = next(i for i, (key, _, _) in enumerate(
                __import__("ui.widgets", fromlist=["COLUMNS"]).COLUMNS) if key == "profile_url")
            assert database.paged.table.model().index(0, link_col).data() in ("Mở hồ sơ ↗", "—")

            ai_page = window.pages["Phân tích AI"]
            assert ai_page.model.count() > 0, "Không đọc được model AI từ config"
            assert ai_page.model.findData("gpt-6.2-astra") >= 0

            review = window.pages["Duyệt kết quả"]
            review.load(window.report)
            assert review.selector.count() > 0

            # Toast phải hiển thị và tự xếp lớp.
            window.toast("Kiểm thử toast", "success")
            app.processEvents()
            assert len(window.toasts.active) >= 1, "Toast không hiển thị"

            collect = window.pages["Thu thập Chrome"]
            assert collect.progress.bar is not None
            collect.progress.set_state("Đang chạy", 42, "thử")
            assert collect.progress.bar.value() == 42
            collect.log.append_line("Log thử", "info")
            assert collect.log.count == 1

            # Cấu hình: chỉ đọc thống kê, không bấm xoá dữ liệu thật.
            settings = window.pages["Cấu hình"]
            assert settings.stats_label.text(), "Cấu hình không hiện thống kê"
            assert not settings.clear_button.isEnabled(), "Nút xoá phải khoá khi chưa xác nhận"

            state["ok"] = True
            print(f"GUI_SMOKE_OK screens={len(NAV)} profiles={rows} high_reach={high} "
                  f"toast={len(window.toasts.active)}")
        except AssertionError as exc:
            state["detail"] = str(exc)
            print("GUI_SMOKE_FAIL:", exc)
        finally:
            window.close()
            app.quit()

    QTimer.singleShot(600, check)
    app.exec()
    return 0 if state["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
