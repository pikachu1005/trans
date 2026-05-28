import tkinter as tk
from tkinter import ttk, messagebox
from core.translator import load_settings, save_settings


class SettingsDialog(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("API 設定")
        self.resizable(False, False)
        self.grab_set()

        settings = load_settings()
        self._build_ui(settings)
        self._center(parent)

    def _build_ui(self, settings):
        pad = {"padx": 12, "pady": 6}

        frame = ttk.Frame(self, padding=16)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="DeepSeek API Key:").grid(row=0, column=0, sticky="w", **pad)
        self.deepseek_var = tk.StringVar(value=settings.get("deepseek_key", ""))
        ttk.Entry(frame, textvariable=self.deepseek_var, width=48, show="*").grid(row=0, column=1, **pad)

        ttk.Label(frame, text="Gemini API Key:").grid(row=1, column=0, sticky="w", **pad)
        self.gemini_var = tk.StringVar(value=settings.get("gemini_key", ""))
        ttk.Entry(frame, textvariable=self.gemini_var, width=48, show="*").grid(row=1, column=1, **pad)

        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=2, column=0, columnspan=2, pady=(12, 0))
        ttk.Button(btn_frame, text="儲存", command=self._save).pack(side="left", padx=6)
        ttk.Button(btn_frame, text="取消", command=self.destroy).pack(side="left", padx=6)

    def _save(self):
        settings = load_settings()
        settings["deepseek_key"] = self.deepseek_var.get().strip()
        settings["gemini_key"] = self.gemini_var.get().strip()
        save_settings(settings)
        messagebox.showinfo("成功", "API Key 已儲存", parent=self)
        self.destroy()

    def _center(self, parent):
        self.update_idletasks()
        pw = parent.winfo_rootx() + parent.winfo_width() // 2
        ph = parent.winfo_rooty() + parent.winfo_height() // 2
        w, h = self.winfo_width(), self.winfo_height()
        self.geometry(f"+{pw - w // 2}+{ph - h // 2}")
