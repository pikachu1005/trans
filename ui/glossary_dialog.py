import tkinter as tk
from tkinter import ttk, messagebox
from core.glossary import load_glossary, save_glossary

LANG_OPTIONS = [
    ("俄文 (ru)", "ru"),
    ("英文 (en)", "en"),
    ("韓文 (ko)", "ko"),
    ("土耳其文 (tr)", "tr"),
    ("南非語 (af)", "af"),
    ("葡萄牙文 (pt)", "pt"),
]


class GlossaryDialog(tk.Toplevel):
    def __init__(self, parent, current_lang: str = "ru"):
        super().__init__(parent)
        self.title("自訂詞彙表")
        self.geometry("760x480")
        self.grab_set()

        self._lang = current_lang
        self._glossary = load_glossary()
        self._build_ui()
        self._refresh_table()
        self._center(parent)

    def _build_ui(self):
        top = ttk.Frame(self, padding=(8, 8, 8, 0))
        top.pack(fill="x")

        ttk.Label(top, text="目標語言：").pack(side="left")
        self.lang_var = tk.StringVar(value=self._lang)
        for label, code in LANG_OPTIONS:
            ttk.Radiobutton(top, text=label, variable=self.lang_var, value=code,
                            command=self._refresh_table).pack(side="left", padx=4)

        # Table
        cols = ("source", "translation")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", selectmode="browse")
        self.tree.heading("source", text="原文（中文）")
        self.tree.heading("translation", text="翻譯")
        self.tree.column("source", width=280)
        self.tree.column("translation", width=280)

        vsb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        vsb.pack(side="left", fill="y", pady=8)

        # Side buttons
        btn_frame = ttk.Frame(self, padding=(4, 8))
        btn_frame.pack(side="left", fill="y")
        ttk.Button(btn_frame, text="新增", width=8, command=self._add).pack(pady=4)
        ttk.Button(btn_frame, text="編輯", width=8, command=self._edit).pack(pady=4)
        ttk.Button(btn_frame, text="刪除", width=8, command=self._delete).pack(pady=4)
        ttk.Separator(btn_frame, orient="horizontal").pack(fill="x", pady=8)
        ttk.Button(btn_frame, text="關閉", width=8, command=self.destroy).pack(pady=4)

    def _current_lang(self):
        return self.lang_var.get()

    def _refresh_table(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        lang = self._current_lang()
        entries = self._glossary.get(lang, {})
        for src, tr in sorted(entries.items()):
            self.tree.insert("", "end", values=(src, tr))

    def _add(self):
        EntryDialog(self, title="新增詞彙", on_save=self._on_add)

    def _on_add(self, source: str, translation: str):
        lang = self._current_lang()
        if lang not in self._glossary:
            self._glossary[lang] = {}
        self._glossary[lang][source] = translation
        save_glossary(self._glossary)
        self._refresh_table()

    def _edit(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("請選擇", "請先選取要編輯的詞彙", parent=self)
            return
        src, tr = self.tree.item(sel[0])["values"]
        EntryDialog(self, title="編輯詞彙", source=src, translation=tr,
                    on_save=lambda s, t: self._on_edit(src, s, t))

    def _on_edit(self, old_source: str, new_source: str, translation: str):
        lang = self._current_lang()
        if old_source != new_source and old_source in self._glossary.get(lang, {}):
            del self._glossary[lang][old_source]
        self._glossary.setdefault(lang, {})[new_source] = translation
        save_glossary(self._glossary)
        self._refresh_table()

    def _delete(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("請選擇", "請先選取要刪除的詞彙", parent=self)
            return
        src, _ = self.tree.item(sel[0])["values"]
        if not messagebox.askyesno("確認", f"確定刪除「{src}」？", parent=self):
            return
        lang = self._current_lang()
        if lang in self._glossary and src in self._glossary[lang]:
            del self._glossary[lang][src]
            save_glossary(self._glossary)
        self._refresh_table()

    def _center(self, parent):
        self.update_idletasks()
        pw = parent.winfo_rootx() + parent.winfo_width() // 2
        ph = parent.winfo_rooty() + parent.winfo_height() // 2
        w, h = self.winfo_width(), self.winfo_height()
        self.geometry(f"{w}x{h}+{pw - w // 2}+{ph - h // 2}")


class EntryDialog(tk.Toplevel):
    def __init__(self, parent, title: str, on_save, source: str = "", translation: str = ""):
        super().__init__(parent)
        self.title(title)
        self.resizable(False, False)
        self.grab_set()
        self._on_save = on_save

        frame = ttk.Frame(self, padding=16)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="原文（中文）：").grid(row=0, column=0, sticky="w", pady=4)
        self.src_var = tk.StringVar(value=source)
        ttk.Entry(frame, textvariable=self.src_var, width=36).grid(row=0, column=1, pady=4)

        ttk.Label(frame, text="翻譯：").grid(row=1, column=0, sticky="w", pady=4)
        self.tr_var = tk.StringVar(value=translation)
        ttk.Entry(frame, textvariable=self.tr_var, width=36).grid(row=1, column=1, pady=4)

        btn = ttk.Frame(frame)
        btn.grid(row=2, column=0, columnspan=2, pady=(12, 0))
        ttk.Button(btn, text="儲存", command=self._save).pack(side="left", padx=6)
        ttk.Button(btn, text="取消", command=self.destroy).pack(side="left", padx=6)

        self.update_idletasks()
        pw = parent.winfo_rootx() + parent.winfo_width() // 2
        ph = parent.winfo_rooty() + parent.winfo_height() // 2
        w, h = self.winfo_width(), self.winfo_height()
        self.geometry(f"+{pw - w // 2}+{ph - h // 2}")

    def _save(self):
        src = self.src_var.get().strip()
        tr = self.tr_var.get().strip()
        if not src or not tr:
            messagebox.showwarning("欄位不可空白", "請填寫原文和翻譯", parent=self)
            return
        self._on_save(src, tr)
        self.destroy()
