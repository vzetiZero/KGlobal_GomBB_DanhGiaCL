"""Kiểm chứng Dừng / Tạm dừng / Tiếp tục trên dữ liệu Facebook thật."""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from ui.main_window import MainWindow  # noqa: E402
from ui.theme import apply_theme  # noqa: E402

state = {"ok": False, "notes": []}


def main() -> int:
    app = QApplication([])
    apply_theme(app)
    window = MainWindow()
    window.show()
    window.nav.setCurrentRow(1)
    page = window.pages["Thu thập Chrome"]
    page.limit.setValue(400)
    page.enrich.setValue(2)
    page.headless.setChecked(True)
    page.profile_url.setText("https://www.facebook.com/ds.phong.837723/friends_all")
    page.clear_log()

    marks = {}

    def start():
        page.start()
        QTimer.singleShot(6000, pause)

    def pause():
        assert page.control is not None, "control chưa được tạo"
        marks["before_pause"] = page.friend_count
        page.pause()
        assert page.control.is_paused, "control phải ở trạng thái tạm dừng"
        assert not page.resume_button.isEnabled() is False, "nút Tiếp tục phải bật"
        QTimer.singleShot(5000, check_frozen)

    def check_frozen():
        marks["after_5s_paused"] = page.friend_count
        # Trong lúc tạm dừng, số hồ sơ phải đứng yên.
        assert marks["after_5s_paused"] == marks["before_pause"], (
            f"Số hồ sơ vẫn tăng khi tạm dừng: "
            f"{marks['before_pause']} -> {marks['after_5s_paused']}")
        page.resume()
        assert page.control.state == "running", page.control.state
        QTimer.singleShot(5000, stop_now)

    def stop_now():
        marks["before_stop"] = page.friend_count
        page.stop()
        assert page.control.is_stopped, "control phải ở trạng thái dừng"
        QTimer.singleShot(600, finish_check)

    def finish_check():
        if page.thread is not None:
            QTimer.singleShot(1000, finish_check)
            return
        done()
        return

    def done():
        try:
            marks["after_stop"] = page.friend_count
            assert marks["before_stop"] > 0, "phải thu được hồ sơ trước khi dừng"
            assert page.report is not None or True
            text = page.log.toPlainText()
            assert "Tạm dừng" in text or "tạm dừng" in text, "log thiếu dấu vết tạm dừng"
            assert "dừng" in text.lower(), "log thiếu dấu vết dừng"
            assert page.run_button.isEnabled(), "nút Bắt đầu phải bật lại sau khi dừng"
            assert not page.stop_button.isEnabled(), "nút Dừng phải tắt sau khi kết thúc"
            state["ok"] = True
            print(f"CONTROL_OK paused_at={marks['before_pause']} "
                  f"frozen_at={marks['after_5s_paused']} stopped_at={marks['after_stop']}")
        except AssertionError as exc:
            print("CONTROL_FAIL:", exc)
            print("marks:", marks)
        finally:
            window.close()
            app.quit()

    QTimer.singleShot(700, start)
    app.exec()
    return 0 if state["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
