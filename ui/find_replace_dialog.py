import tkinter as tk
from tkinter import ttk, messagebox


class FindReplaceDialog(tk.Toplevel):
    """Find & Replace dialog operating on two Text widgets (left and right panels)."""

    def __init__(self, parent, left_text: tk.Text, right_text: tk.Text):
        super().__init__(parent)
        self.title("尋找與取代")
        self.resizable(False, False)
        self.grab_set()

        self._left = left_text
        self._right = right_text
        self._build_ui()
        self._center(parent)

    def _build_ui(self):
        frame = ttk.Frame(self, padding=16)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="尋找：").grid(row=0, column=0, sticky="w", pady=4)
        self.find_var = tk.StringVar()
        ttk.Entry(frame, textvariable=self.find_var, width=36).grid(row=0, column=1, columnspan=2, pady=4, sticky="ew")

        ttk.Label(frame, text="取代為：").grid(row=1, column=0, sticky="w", pady=4)
        self.replace_var = tk.StringVar()
        ttk.Entry(frame, textvariable=self.replace_var, width=36).grid(row=1, column=1, columnspan=2, pady=4, sticky="ew")

        ttk.Label(frame, text="套用範圍：").grid(row=2, column=0, sticky="w", pady=4)
        self.scope_var = tk.StringVar(value="right")
        ttk.Radiobutton(frame, text="翻譯欄（右）", variable=self.scope_var, value="right").grid(row=2, column=1, sticky="w")
        ttk.Radiobutton(frame, text="原文欄（左）", variable=self.scope_var, value="left").grid(row=2, column=2, sticky="w")
        ttk.Radiobutton(frame, text="兩欄", variable=self.scope_var, value="both").grid(row=3, column=1, sticky="w")

        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=4, column=0, columnspan=3, pady=(14, 0))
        ttk.Button(btn_frame, text="全部取代", command=self._replace_all).pack(side="left", padx=6)
        ttk.Button(btn_frame, text="關閉", command=self.destroy).pack(side="left", padx=6)

        self.status_var = tk.StringVar()
        ttk.Label(frame, textvariable=self.status_var, foreground="gray").grid(
            row=5, column=0, columnspan=3, pady=(6, 0))

    def _replace_all(self):
        find = self.find_var.get()
        replace = self.replace_var.get()
        if not find:
            messagebox.showwarning("提示", "請輸入要尋找的文字", parent=self)
            return

        scope = self.scope_var.get()
        total = 0
        if scope in ("left", "both"):
            total += self._replace_in(self._left, find, replace)
        if scope in ("right", "both"):
            total += self._replace_in(self._right, find, replace)

        self.status_var.set(f"已取代 {total} 處")

    @staticmethod
    def _replace_in(widget: tk.Text, find: str, replace: str) -> int:
        content = widget.get("1.0", "end-1c")
        if find not in content:
            return 0
        count = content.count(find)
        new_content = content.replace(find, replace)
        state = widget.cget("state")
        widget.config(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", new_content)
        widget.config(state=state)
        return count

    def _center(self, parent):
        self.update_idletasks()
        pw = parent.winfo_rootx() + parent.winfo_width() // 2
        ph = parent.winfo_rooty() + parent.winfo_height() // 2
        w, h = self.winfo_width(), self.winfo_height()
        self.geometry(f"+{pw - w // 2}+{ph - h // 2}")
