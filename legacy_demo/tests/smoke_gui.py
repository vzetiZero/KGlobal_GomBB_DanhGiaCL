"""Exercise the actual GUI start button, process events and rendered result rows."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import App
from unittest.mock import patch

window = App()
deadline = time.monotonic() + 15
outcome = {"ok": False}
phase = {"value": "normal"}
window.limit.set("7")


def verify():
    if window.process is None:
        try:
            if phase["value"] == "normal":
                assert len(window.records) == 7, window.metadata
                assert len(window.table.get_children()) == 7
                assert window.metadata["status"] == "limit_reached", window.metadata
                assert window.metadata["is_demo"] is True
                assert str(window.export_buttons[0]["state"]) == "normal"
                phase["value"] = "cancelled"
                with patch("app.messagebox.askyesno", return_value=True):
                    window.start_button.invoke()
                window.stop_button.invoke()
                window.after(100, verify)
                return
            if phase["value"] == "cancelled":
                assert window.metadata["status"] == "cancelled", window.metadata
                phase["value"] = "deadline_exceeded"
                with patch("app.messagebox.askyesno", return_value=True):
                    window.start_button.invoke()
                window.started = time.monotonic() - 4000
                window.after(100, verify)
                return
            assert window.metadata["status"] == "deadline_exceeded", window.metadata
            outcome["ok"] = True
            print("GUI_SMOKE_OK: 7 synthetic rows; export enabled; cancellation and deadline verified")
        finally:
            if outcome["ok"] or sys.exc_info()[0] is not None:
                window.destroy()
    elif time.monotonic() > deadline:
        window.stop()
        window.destroy()
    else:
        window.after(100, verify)


window.after(100, window.start_button.invoke)
window.after(250, verify)
window.mainloop()
raise SystemExit(0 if outcome["ok"] else 1)
