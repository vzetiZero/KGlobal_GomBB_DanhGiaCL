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
    app = QApplication([])
    apply_theme(app)
    window = MainWindow()
    window.show()

    def check():
        try:
            if not (window.report or {}).get("results"):
                # Báo cáo mới nhất có thể rỗng (vd danh sách bạn bè bị ẩn): dùng báo cáo
                # gần nhất có dữ liệu để kiểm giao diện.
                import json as _json
                for path in sorted((ROOT / "exports").glob("ffi-report-*.json"), reverse=True):
                    try:
                        if _json.loads(path.read_text(encoding="utf-8")).get("results"):
                            window.load_path(path)
                            app.processEvents()
                            break
                    except (OSError, ValueError):
                        continue
            assert window.report is not None, "Không nạp được báo cáo JSON"
            rows = len(window.report["results"])
            assert rows > 0, "Báo cáo rỗng"
            assert window.pages["Tổng quan"].cards["profiles"].value.text() != "—"

            # Mọi màn hình phải nạp không lỗi.
            for index, (name, _) in enumerate(NAV):
                window.nav.setCurrentRow(index)
                app.processEvents()
                # Mỗi màn hình được bọc trong vùng cuộn (giao diện co giãn).
                assert window.stack.currentWidget().page is window.pages[name], name

            # Cửa sổ nhỏ: thanh bên tự thu gọn, màn hình Thu thập cuộn được tới đáy.
            window.resize(1000, 600)
            app.processEvents()
            assert window.sidebar_collapsed, "Thanh bên phải tự thu gọn khi cửa sổ hẹp"
            window.nav.setCurrentRow(NAV.index(next(n for n in NAV if n[0] == "Thu thập Chrome")))
            app.processEvents()
            scroll = window.stack.currentWidget()
            bar = scroll.verticalScrollBar()
            bar.setValue(bar.maximum())
            app.processEvents()
            note_bottom = window.pages["Thu thập Chrome"].height()
            assert bar.maximum() > 0 or note_bottom <= scroll.viewport().height(), \
                "Màn hình thu thập bị cắt mà không cuộn được"
            window.resize(1440, 900)
            app.processEvents()
            if window.width() > 1280:  # màn hình thật có thể nhỏ hơn 1440
                assert not window.sidebar_collapsed, "Thanh bên phải mở lại khi cửa sổ rộng"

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
                # Báo cáo mới nhất không có hồ sơ HIGH: bỏ lọc để vẫn kiểm được chi tiết.
                database.filters.reach.setCurrentIndex(0)
                app.processEvents()
            database.paged.table.selectRow(0)
            database.show_detail()
            assert database.detail.toPlainText().strip(), "Chi tiết trống"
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
