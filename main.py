"""Điểm khởi động Facebook Friend Intelligence (PySide6)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from ui.main_window import MainWindow  # noqa: E402
from ui.theme import apply_theme  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Facebook Friend Intelligence")
    parser.add_argument("--report", help="Mở báo cáo JSON chỉ định")
    args = parser.parse_args()

    app = QApplication(sys.argv[:1])
    app.setApplicationName("Facebook Friend Intelligence")
    app.setOrganizationName("FFI")
    apply_theme(app)

    window = MainWindow()
    window.show()
    if args.report:
        window.load_path(Path(args.report))
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
