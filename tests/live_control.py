"""Kiểm chứng Dừng / Tạm dừng / Tiếp tục trên dữ liệu Facebook thật.

Lưu ý: phản hồi GraphQL đang bay có thể đến sau khi bấm Tạm dừng. Vì vậy chỉ
kiểm tra "đứng yên" sau khi đã chờ một khoảng đủ để các phản hồi đang treo tới,
không so sánh ngay tại thời điểm bấm nút.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from ui.main_window import MainWindow  # noqa: E402
from ui.theme import apply_theme  # noqa: E402

state = {"ok": False}
marks = {}


def main() -> int:
    app = QApplication([])
    apply_theme(app)
    window = MainWindow()
    window.show()
    window.nav.setCurrentRow(1)
    page = window.pages["Thu thập Chrome"]
    page.limit.setValue(400)
    page.enrich.setValue(1)
    page.headless.setChecked(True)
    page.profile_url.setText("https://www.facebook.com/ds.phong.837723/friends_all")
    page.clear_log()

    def start():
        page.start()
        QTimer.singleShot(8000, pause)

    def pause():
        page.pause()
        marks["ui_state"] = page.control.state
        assert page.control.is_paused, "phải ở trạng thái tạm dừng"
        assert page.resume_button.isEnabled(), "nút Tiếp tục phải bật"
        assert not page.pause_button.isEnabled(), "nút Tạm dừng phải tắt"
        # Chờ phản hồi đang bay lắng xuống rồi mới đo.
        QTimer.singleShot(6000, mark_settled)

    def mark_settled():
        marks["settled"] = page.friend_count
        QTimer.singleShot(6000, check_frozen)

    def check_frozen():
        marks["after_pause"] = page.friend_count
        if marks["after_pause"] != marks["settled"]:
            fail(f"vẫn tăng khi tạm dừng: {marks['settled']} -> {marks['after_pause']}")
            return
        page.resume()
        assert page.control.state == "running", page.control.state
        QTimer.singleShot(6000, stop_now)

    def stop_now():
        marks["before_stop"] = page.friend_count
        page.stop()
        assert page.control.is_stopped, "phải ở trạng thái dừng"
        assert not page.stop_button.isEnabled(), "nút Dừng phải tắt"
        QTimer.singleShot(800, wait_thread)

    def wait_thread():
        if page.thread is not None:
            QTimer.singleShot(1000, wait_thread)
            return
        done()

    def done():
        try:
            marks["after_stop"] = page.friend_count
            assert marks["before_stop"] > 0, "phải thu được hồ sơ trước khi dừng"
            text = page.log.toPlainText().lower()
            assert "tạm dừng" in text, "log thiếu dấu vết tạm dừng"
            assert "dừng" in text, "log thiếu dấu vết dừng"
            assert page.run_button.isEnabled(), "nút Bắt đầu phải bật lại"
            state["ok"] = True
            print(f"CONTROL_OK paused_at={marks['settled']} "
                  f"frozen_at={marks['after_pause']} stopped_at={marks['after_stop']} "
                  f"ui_state={marks['ui_state']}")
        except AssertionError as exc:
            fail(str(exc))
        else:
            window.close()
            app.quit()

    def fail(message: str):
        print("CONTROL_FAIL:", message)
        print("marks:", marks)
        window.close()
        app.quit()

    QTimer.singleShot(700, start)
    app.exec()
    return 0 if state["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
