"""Kiểm chứng log trực tiếp + progress bar khi thu thập headless thật.

Lưu ý: tác vụ có thể xong nhanh, nên test lấy mẫu sớm và yêu cầu ít nhất một
lần quan sát thấy log tăng trong lúc đang chạy.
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


def main() -> int:
    app = QApplication([])
    apply_theme(app)
    window = MainWindow()
    window.show()
    window.nav.setCurrentRow(1)
    collect = window.pages["Thu thập Chrome"]
    collect.limit.setValue(300)
    collect.enrich.setValue(2)
    collect.headless.setChecked(True)
    collect.clear_log()

    seen = {"samples": [], "max_percent": 0, "grew_while_running": False}

    def start():
        collect.start()
        QTimer.singleShot(1200, tick)

    def tick():
        running = collect.is_running()
        count = collect.log.count
        percent = collect.progress.bar.value()
        seen["samples"].append((running, count, percent))
        seen["max_percent"] = max(seen["max_percent"], percent)
        # Log tăng trong lúc đang chạy
        if running and len(seen["samples"]) >= 2:
            previous = seen["samples"][-2]
            if previous[0] and count > previous[1]:
                seen["grew_while_running"] = True
        if running and len(seen["samples"]) < 80:
            QTimer.singleShot(1500, tick)
            return
        finish()

    def finish():
        try:
            assert seen["samples"], "Không chạy"
            assert seen["grew_while_running"], "Log không tăng trong lúc tác vụ chạy"
            assert collect.log.count > 0, "Log rỗng"
            assert seen["max_percent"] >= 90, f"Progress cao nhất {seen['max_percent']}%"
            assert collect.friend_count > 0, "Không đếm được hồ sơ"
            state["ok"] = True
            print(f"LIVE_LOG_OK samples={len(seen['samples'])} log_total={collect.log.count} "
                  f"max_progress={seen['max_percent']} friends={collect.friend_count} "
                  f"enriched={collect.enriched_count}")
        except AssertionError as exc:
            print("LIVE_LOG_FAIL:", exc)
            print("samples:", seen["samples"][:10])
        finally:
            window.close()
            app.quit()

    QTimer.singleShot(600, start)
    app.exec()
    return 0 if state["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
