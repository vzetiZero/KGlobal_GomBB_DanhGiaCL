"""Vietnamese desktop GUI. Collection runs in a cancellable child process."""
from __future__ import annotations

import json
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from core import export_report, parse_profile, utc_now


ROOT = Path(__file__).resolve().parent
STATUS = {
    "running": "Đang thu thập", "demo_finished": "Đã đọc hết dữ liệu giả lập",
    "partial_unverified": "Có dữ liệu — chưa xác nhận đầy đủ", "no_data": "Không có dữ liệu — chưa rõ nguyên nhân",
    "limit_reached": "Đã đạt giới hạn yêu cầu", "scan_limit": "Đã đạt giới hạn quét bản ghi thô",
    "cancelled": "Đã dừng — giữ kết quả một phần", "deadline_exceeded": "Hết thời gian tác vụ — giữ kết quả một phần",
    "authentication_required": "Cần xác thực lại", "access_restricted": "Truy cập bị hạn chế",
    "dependency_error": "Thiếu hoặc lỗi thư viện", "configuration_error": "Cấu hình không hợp lệ",
    "network_error": "Lỗi kết nối", "extraction_error": "Lỗi trích xuất", "process_error": "Tiến trình bị gián đoạn",
}


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Facebook Friends Demo")
        self.geometry("1220x760")
        self.minsize(960, 650)
        self.events = queue.Queue()
        self.process = None
        self.records = []
        self.metadata = {}
        self.started = 0.0
        self.stop_status = ""
        self.terminal_received = False
        self.url = tk.StringVar(value="https://www.facebook.com/profile.php?id=61594641522088&sk=friends")
        self.mode = tk.StringVar(value="demo")
        self.limit = tk.StringVar(value="100")
        self.cookies = tk.StringVar()
        self.budget = tk.StringVar(value="600")
        self.authorized = tk.BooleanVar()
        self.state_text = tk.StringVar(value="Sẵn sàng — chế độ dữ liệu giả lập, không kết nối Facebook")
        self.count_text = tk.StringVar(value="0 hồ sơ")
        self.build_ui()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(100, self.poll)

    def build_ui(self):
        frame = ttk.Frame(self, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="FACEBOOK FRIENDS DEMO", font=("Segoe UI", 18, "bold")).pack(anchor="w")
        ttk.Label(frame, text="Điểm hiển thị đo mức đầy đủ dữ liệu; chưa đánh giá hoạt động hoặc thật/giả.").pack(anchor="w", pady=(4, 12))
        form = ttk.Frame(frame)
        form.pack(fill="x")
        form.columnconfigure(1, weight=1)
        self.inputs = []
        for row, (label, variable) in enumerate((("URL profile", self.url), ("File cookies (tùy chọn)", self.cookies), ("Giới hạn hồ sơ (1–5000)", self.limit), ("Thời gian tối đa, giây (10–3600)", self.budget))):
            ttk.Label(form, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12), pady=3)
            entry = ttk.Entry(form, textvariable=variable)
            entry.grid(row=row, column=1, sticky="ew", pady=3)
            self.inputs.append(entry)
        self.browse_button = ttk.Button(form, text="Chọn file", command=self.browse)
        self.browse_button.grid(row=1, column=2, padx=(8, 0))
        self.inputs.append(self.browse_button)
        modes = ttk.Frame(frame)
        modes.pack(fill="x", pady=8)
        for label, value in (("Dữ liệu giả lập", "demo"), ("Scraper + file cookies", "live"), ("Trình duyệt / Đăng nhập trực tiếp", "browser")):
            radio = ttk.Radiobutton(modes, text=label, variable=self.mode, value=value)
            radio.pack(side="left", padx=(0, 20))
            self.inputs.append(radio)
        consent = ttk.Checkbutton(frame, text="Tôi có quyền thực hiện thu thập đối với dữ liệu và phiên được sử dụng (bắt buộc với Facebook thật).", variable=self.authorized)
        consent.pack(anchor="w")
        self.inputs.append(consent)
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=10)
        self.check_button = ttk.Button(buttons, text="Kiểm tra URL", command=self.check_url)
        self.check_button.pack(side="left", padx=(0, 6))
        self.inputs.append(self.check_button)
        self.start_button = ttk.Button(buttons, text="Bắt đầu", command=self.start)
        self.start_button.pack(side="left", padx=6)
        self.stop_button = ttk.Button(buttons, text="Dừng", command=self.stop, state="disabled")
        self.stop_button.pack(side="left", padx=6)
        self.continue_button = ttk.Button(buttons, text="Đã đăng nhập / Lấy dữ liệu", command=self.continue_browser, state="disabled")
        self.continue_button.pack(side="left", padx=6)
        self.export_buttons = []
        for label, suffix in (("Xuất CSV", ".csv"), ("Xuất JSON", ".json")):
            button = ttk.Button(buttons, text=label, command=lambda ext=suffix: self.export(ext), state="disabled")
            button.pack(side="right", padx=4)
            self.export_buttons.append(button)
        ttk.Label(frame, textvariable=self.state_text).pack(anchor="w")
        ttk.Label(frame, textvariable=self.count_text).pack(anchor="w", pady=(3, 8))
        table_frame = ttk.Frame(frame)
        table_frame.pack(fill="both", expand=True)
        columns = ("name", "url", "id", "coverage_score", "coverage_reason", "activity")
        self.table = ttk.Treeview(table_frame, columns=columns, show="headings")
        labels = ("Tên", "URL profile", "ID", "Độ đầy đủ /100", "Căn cứ dữ liệu", "Hoạt động")
        for key, label, width in zip(columns, labels, (170, 270, 100, 115, 280, 140)):
            self.table.heading(key, text=label)
            self.table.column(key, width=width, minwidth=80)
        vertical = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        horizontal = ttk.Scrollbar(table_frame, orient="horizontal", command=self.table.xview)
        self.table.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.table.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        table_frame.columnconfigure(0, weight=1)
        table_frame.rowconfigure(0, weight=1)
        self.log = tk.Text(frame, height=5, wrap="word", state="disabled")
        self.log.pack(fill="x", pady=(10, 0))

    def log_message(self, message):
        self.log.configure(state="normal")
        self.log.insert("end", f"{utc_now()}  {message}\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def browse(self):
        selected = filedialog.askopenfilename(title="Chọn cookies Netscape hoặc JSON", filetypes=[("Cookies", "*.txt *.json"), ("Tất cả", "*.*")])
        if selected:
            self.cookies.set(selected)

    def check_url(self):
        try:
            _, canonical = parse_profile(self.url.get())
            self.log_message(f"URL đúng định dạng: {canonical}. Chưa kiểm tra quyền truy cập hoặc sự tồn tại.")
        except ValueError as exc:
            messagebox.showerror("URL không hợp lệ", str(exc))

    def start(self):
        if self.process is not None:
            return
        try:
            _, canonical = parse_profile(self.url.get())
            limit, budget = int(self.limit.get()), int(self.budget.get())
            if not 1 <= limit <= 5000 or not 10 <= budget <= 3600:
                raise ValueError("Giới hạn: 1–5000; thời gian: 10–3600 giây.")
            if self.mode.get() in {"live", "browser"} and not self.authorized.get():
                raise ValueError("Cần xác nhận quyền thu thập trước khi chạy Facebook thật.")
            if self.mode.get() == "live" and self.cookies.get() and not Path(self.cookies.get()).is_file():
                raise ValueError("File cookies không tồn tại.")
        except ValueError as exc:
            messagebox.showerror("Kiểm tra đầu vào", str(exc))
            return
        if self.metadata and not messagebox.askyesno("Phiên chạy mới", "Bắt đầu phiên mới sẽ xóa kết quả hiện trên màn hình. Đã xuất dữ liệu cần giữ chưa?"):
            return
        self.records = []
        self.metadata = {"schema_version": 1, "profile_url": canonical, "mode": self.mode.get(), "is_demo": self.mode.get() == "demo", "requested_limit": limit, "started_at": utc_now(), "status": "running", "completeness": "unverified", "time_budget_seconds": budget}
        self.table.delete(*self.table.get_children())
        self.stop_status = ""
        self.terminal_received = False
        self.started = time.monotonic()
        command = [sys.executable, "-u", str(ROOT / "collector.py"), "--mode", self.mode.get(), "--url", canonical, "--limit", str(limit)]
        if self.mode.get() == "browser":
            command[0] = str(ROOT / ".browser-venv" / "Scripts" / "python.exe")
        if self.mode.get() == "live" and self.cookies.get():
            command += ["--cookies", self.cookies.get()]
        try:
            self.process = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError:
            self.metadata.update(status="process_error", finished_at=utc_now())
            self.state_text.set(STATUS["process_error"])
            for button in self.export_buttons:
                button.configure(state="normal")
            self.log_message("Không khởi động được tiến trình Python.")
            return
        self.set_running(True)
        self.state_text.set(STATUS["running"] + (" — DỮ LIỆU GIẢ LẬP" if self.mode.get() == "demo" else " — Facebook thử nghiệm"))
        self.count_text.set("0 hồ sơ")
        self.log_message("Bắt đầu phiên mới. Kết quả không được tự động ghi ra ổ đĩa; dùng nút Xuất để lưu.")
        threading.Thread(target=self.read_process, args=(self.process,), daemon=True).start()

    def read_process(self, process):
        try:
            for line in process.stdout:
                try:
                    self.events.put(json.loads(line))
                except json.JSONDecodeError:
                    pass  # Do not expose third-party diagnostic output or cookies.
        finally:
            process.stdout.close()
            self.events.put({"type": "exit", "code": process.wait()})

    def set_running(self, running):
        self.continue_button.configure(state="disabled")
        for widget in self.inputs:
            widget.configure(state="disabled" if running else "normal")
        self.start_button.configure(state="disabled" if running else "normal")
        self.stop_button.configure(state="normal" if running else "disabled")
        for button in self.export_buttons:
            button.configure(state="disabled" if running else "normal")

    def stop(self, status="cancelled"):
        if self.process is not None and self.process.poll() is None:
            self.stop_status = status
            if self.metadata.get("mode") == "browser":
                self.send_browser_command("stop")
                process = self.process
                self.after(5000, lambda: process.terminate() if process.poll() is None else None)
            else:
                self.process.terminate()
            self.stop_button.configure(state="disabled")

    def send_browser_command(self, command):
        if self.process is not None and self.process.poll() is None:
            try:
                self.process.stdin.write(command + "\n")
                self.process.stdin.flush()
            except (OSError, ValueError):
                pass

    def continue_browser(self):
        self.continue_button.configure(state="disabled")
        self.send_browser_command("collect")

    def poll(self):
        if self.process is not None and not self.stop_status and time.monotonic() - self.started > self.metadata["time_budget_seconds"]:
            self.stop("deadline_exceeded")
        for _ in range(300):
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            kind = event.get("type")
            if kind in {"waiting_login", "message", "navigated"}:
                if kind == "navigated":
                    self.metadata["requested_url"] = event["requested_url"]
                    self.metadata["final_url"] = event["final_url"]
                else:
                    self.log_message(event["message"])
                if kind == "waiting_login":
                    self.state_text.set("Chờ đăng nhập trong trình duyệt — bấm xác nhận trên GUI khi xong")
                    self.continue_button.configure(state="normal")
            elif kind == "started":
                self.metadata.update(event["metadata"])
            elif kind == "record":
                record = event["record"]
                self.records.append(record)
                self.table.insert("", "end", values=[record[key] for key in self.table["columns"]])
                self.count_text.set(f"{len(self.records)} hồ sơ duy nhất")
            elif kind == "finished":
                self.terminal_received = True
                self.metadata.update(event["summary"])
            elif kind == "error":
                self.terminal_received = True
                self.metadata.update(status=event["status"], finished_at=utc_now(), message=event["message"])
                self.log_message(event["message"])
            elif kind == "exit":
                if self.stop_status:
                    self.metadata.update(status=self.stop_status, finished_at=utc_now())
                elif not self.terminal_received or event["code"] != 0 and self.metadata.get("status") in {"running", "demo_finished", "limit_reached", "partial_unverified"}:
                    self.metadata.update(status="process_error", finished_at=utc_now())
                self.metadata.update(unique_count=len(self.records), elapsed_seconds=round(time.monotonic() - self.started, 2), exit_code=event["code"])
                status = self.metadata["status"]
                self.state_text.set(STATUS.get(status, status) + (" — DỮ LIỆU GIẢ LẬP" if self.metadata["is_demo"] else ""))
                self.log_message(STATUS.get(status, status) + ". Chưa xác nhận độ đầy đủ danh sách trên Facebook.")
                self.process = None
                self.set_running(False)
        self.after(100, self.poll)

    def export(self, suffix):
        if not self.metadata or self.process is not None:
            return
        filename = filedialog.asksaveasfilename(title="Lưu kết quả", defaultextension=suffix, initialfile="friends-demo" + suffix, filetypes=[(suffix.upper(), "*" + suffix)])
        if not filename:
            return
        try:
            export_report(Path(filename), self.metadata, self.records)
            self.log_message("Đã lưu báo cáo " + suffix.upper() + ".")
        except (OSError, ValueError) as exc:
            messagebox.showerror("Không xuất được", "Kiểm tra quyền ghi, phần mở rộng và đóng file nếu đang mở trong Excel. " + type(exc).__name__)

    def close(self):
        if self.process is not None:
            if not messagebox.askyesno("Đóng ứng dụng", "Tác vụ đang chạy. Dừng và đóng? Kết quả chưa xuất sẽ mất."):
                return
            self.stop()
        elif self.records and not messagebox.askyesno("Đóng ứng dụng", "Kết quả chưa xuất sẽ mất khi đóng. Tiếp tục?"):
            return
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
