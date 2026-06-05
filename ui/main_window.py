import os
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from core.file_handler import read_file, save_file, Segment
from core.translator import translate_one, load_settings, save_settings
from core.glossary import load_glossary, save_glossary
from ui.settings_dialog import SettingsDialog
from ui.glossary_dialog import GlossaryDialog
from ui.find_replace_dialog import FindReplaceDialog

LANG_OPTIONS = [("俄文", "ru"), ("英文", "en"), ("韓文", "ko"), ("土耳其文", "tr"), ("南非語", "af"), ("葡萄牙文", "pt")]
DISPLAY_REFRESH_EVERY = 5


class MainWindow(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("中文翻譯工具")
        self.geometry("1200x700")
        self.minsize(800, 500)

        self._file_path: str | None = None
        self._segments: list[Segment] = []
        self._translations: list[str] = []
        self._page_labels: dict[int, str] = {}
        self._translating = False
        self._pause_event = threading.Event()
        self._pause_event.set()
        self._stop_event = threading.Event()
        self._last_done_idx = 0   # 追蹤最後翻譯到的段落

        self._build_menu()
        self._build_toolbar()
        self._build_panels()
        self._build_statusbar()

    # ─────────────────── Menu ───────────────────

    def _build_menu(self):
        menubar = tk.Menu(self)
        self.config(menu=menubar)

        file_menu = tk.Menu(menubar, tearoff=False)
        menubar.add_cascade(label="檔案", menu=file_menu)
        file_menu.add_command(label="開啟檔案…", accelerator="Ctrl+O", command=self._open_file)
        file_menu.add_separator()
        file_menu.add_command(label="儲存原文…", command=self._save_original)
        file_menu.add_command(label="儲存翻譯…", command=self._save_translated)
        file_menu.add_separator()
        file_menu.add_command(label="離開", command=self.quit)

        edit_menu = tk.Menu(menubar, tearoff=False)
        menubar.add_cascade(label="編輯", menu=edit_menu)
        edit_menu.add_command(label="尋找與取代…", accelerator="Ctrl+H", command=self._find_replace)

        tools_menu = tk.Menu(menubar, tearoff=False)
        menubar.add_cascade(label="工具", menu=tools_menu)
        tools_menu.add_command(label="詞彙表…", command=self._open_glossary)
        tools_menu.add_command(label="API 設定…", command=self._open_settings)

        self.bind_all("<Control-o>", lambda _: self._open_file())
        self.bind_all("<Control-h>", lambda _: self._find_replace())

    # ─────────────────── Toolbar ───────────────────

    def _build_toolbar(self):
        bar = ttk.Frame(self, relief="ridge", padding=(4, 2))
        bar.pack(side="top", fill="x")

        ttk.Button(bar, text="📂 開啟", command=self._open_file).pack(side="left", padx=2)
        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=4)

        self.translate_btn = ttk.Button(bar, text="▶ 開始翻譯", command=self._start_translate)
        self.translate_btn.pack(side="left", padx=2)

        self.pause_btn = ttk.Button(bar, text="⏸ 暫停", command=self._toggle_pause, state="disabled")
        self.pause_btn.pack(side="left", padx=2)

        self.stop_btn = ttk.Button(bar, text="⏹ 停止", command=self._stop_translate, state="disabled")
        self.stop_btn.pack(side="left", padx=2)

        # 從第 N 段開始
        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=4)
        ttk.Label(bar, text="從第").pack(side="left")
        self._start_from_var = tk.StringVar(value="1")
        self._start_from_sb = ttk.Spinbox(bar, from_=1, to=99999, width=6,
                                           textvariable=self._start_from_var)
        self._start_from_sb.pack(side="left", padx=2)
        ttk.Label(bar, text="段").pack(side="left")

        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=4)
        ttk.Button(bar, text="💾 儲存原文", command=self._save_original).pack(side="left", padx=2)
        ttk.Button(bar, text="💾 儲存翻譯", command=self._save_translated).pack(side="left", padx=2)
        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=4)
        ttk.Button(bar, text="詞彙表", command=self._open_glossary).pack(side="left", padx=2)
        ttk.Button(bar, text="⚙ 設定", command=self._open_settings).pack(side="left", padx=2)

        right = ttk.Frame(bar)
        right.pack(side="right")

        ttk.Label(right, text="API：").pack(side="left")
        settings = load_settings()
        self.api_var = tk.StringVar(value=settings.get("api", "deepseek"))
        api_cb = ttk.Combobox(right, textvariable=self.api_var, state="readonly",
                               values=["deepseek", "gemini"], width=10)
        api_cb.pack(side="left", padx=(0, 8))
        api_cb.bind("<<ComboboxSelected>>", self._on_api_change)

        ttk.Label(right, text="翻譯語言：").pack(side="left")
        self.lang_var = tk.StringVar(value="俄文")
        lang_cb = ttk.Combobox(right, textvariable=self.lang_var, state="readonly",
                                values=[label for label, _ in LANG_OPTIONS], width=8)
        lang_cb.pack(side="left", padx=(0, 4))
        self._lang_labels = [label for label, _ in LANG_OPTIONS]
        self._lang_codes = [code for _, code in LANG_OPTIONS]

    def _get_lang_code(self) -> str:
        try:
            return self._lang_codes[self._lang_labels.index(self.lang_var.get())]
        except ValueError:
            return "ru"

    def _on_api_change(self, _=None):
        settings = load_settings()
        settings["api"] = self.api_var.get()
        save_settings(settings)

    # ─────────────────── Panels ───────────────────

    def _build_panels(self):
        paned = ttk.PanedWindow(self, orient="horizontal")
        paned.pack(fill="both", expand=True, padx=4, pady=4)

        left_frame = ttk.LabelFrame(paned, text="原文（中文）", padding=4)
        paned.add(left_frame, weight=1)
        self.left_text = tk.Text(left_frame, wrap="word", font=("Arial", 11),
                                 undo=True, relief="flat", bg="#fafafa")
        self.left_text.tag_configure("page_sep", foreground="#999999",
                                     font=("Arial", 9, "bold"), spacing1=6, spacing3=2)
        left_sb = ttk.Scrollbar(left_frame, command=self.left_text.yview)
        left_sb.pack(side="right", fill="y")
        self.left_text.pack(fill="both", expand=True)

        right_frame = ttk.LabelFrame(paned, text="翻譯（目標語言）", padding=4)
        paned.add(right_frame, weight=1)
        self.right_text = tk.Text(right_frame, wrap="word", font=("Arial", 11),
                                  undo=True, relief="flat", bg="#f0f8ff")
        self.right_text.tag_configure("page_sep", foreground="#999999",
                                      font=("Arial", 9, "bold"), spacing1=6, spacing3=2)
        right_sb = ttk.Scrollbar(right_frame, command=self.right_text.yview)
        right_sb.pack(side="right", fill="y")
        self.right_text.pack(fill="both", expand=True)

        # 同步捲動
        def _sync_left(*args):
            self.right_text.yview_moveto(args[0])
            left_sb.set(*args)
        def _sync_right(*args):
            self.left_text.yview_moveto(args[0])
            right_sb.set(*args)
        self.left_text.configure(yscrollcommand=_sync_left)
        self.right_text.configure(yscrollcommand=_sync_right)

        # 右鍵選單綁定（macOS: Button-2 / Windows+Linux: Button-3）
        for btn in ("<Button-3>", "<Button-2>"):
            self.left_text.bind(btn, lambda e: self._show_context_menu(e, "left"))
            self.right_text.bind(btn, lambda e: self._show_context_menu(e, "right"))

    # ─────────────────── Status bar ───────────────────

    def _build_statusbar(self):
        bar = ttk.Frame(self, relief="sunken")
        bar.pack(side="bottom", fill="x")
        self.status_var = tk.StringVar(value="請開啟檔案開始使用")
        ttk.Label(bar, textvariable=self.status_var, anchor="w").pack(side="left", padx=6)
        self.progress = ttk.Progressbar(bar, length=200, mode="determinate")
        self.progress.pack(side="right", padx=6, pady=2)

    def _set_status(self, msg: str):
        self.status_var.set(msg)
        self.update_idletasks()

    # ─────────────────── Page labels ───────────────────

    def _compute_page_labels(self, segments: list[Segment]) -> dict[int, str]:
        labels: dict[int, str] = {}
        prev_key = None
        for i, seg in enumerate(segments):
            t = seg.meta.get("type", "")
            if "pdf" in t:
                key = ("page", seg.meta.get("page", 0))
                label = f"第 {seg.meta.get('page', 0) + 1} 頁"
            elif "pptx" in t:
                key = ("slide", seg.meta.get("slide", 0))
                label = f"第 {seg.meta.get('slide', 0) + 1} 張投影片"
            elif t in ("xlsx", "xls"):
                key = ("sheet", seg.meta.get("sheet", 0))
                label = f"工作表 {seg.meta.get('sheet', 0) + 1}"
            elif t == "docx_table":
                key = ("table", seg.meta.get("tbl", 0))
                label = f"表格 {seg.meta.get('tbl', 0) + 1}"
            else:
                key = ("body",)
                label = "本文"
            if key != prev_key:
                labels[i] = label
                prev_key = key
        return labels

    # ─────────────────── Display ───────────────────

    def _display_original(self, segments: list[Segment]):
        w = self.left_text
        w.config(state="normal")
        w.delete("1.0", "end")
        for i, seg in enumerate(segments):
            if i in self._page_labels:
                if i > 0:
                    w.insert("end", "\n")
                w.insert("end", f"── {self._page_labels[i]} ──\n\n", "page_sep")
            elif i > 0:
                w.insert("end", "\n\n")
            w.insert("end", seg.text)

    def _display_translations(self, translations: list[str]):
        w = self.right_text
        w.config(state="normal")
        w.delete("1.0", "end")
        for name in list(w.mark_names()):
            if name.startswith("seg_"):
                w.mark_unset(name)
        if not translations:
            return

        full_text = ""
        offsets: list[tuple[int, int]] = []
        for i, tr in enumerate(translations):
            if i in self._page_labels:
                if i > 0:
                    full_text += "\n"
                full_text += f"── {self._page_labels[i]} ──\n\n"
            elif i > 0:
                full_text += "\n\n"
            start = len(full_text)
            full_text += tr or ""
            offsets.append((start, len(full_text)))

        w.insert("1.0", full_text)
        for i, (start, end) in enumerate(offsets):
            w.mark_set(f"seg_start_{i}", f"1.0+{start}c")
            w.mark_gravity(f"seg_start_{i}", "left")
            w.mark_set(f"seg_end_{i}", f"1.0+{end}c")
            w.mark_gravity(f"seg_end_{i}", "right")

    def _sync_translations_from_panel(self):
        w = self.right_text
        marks = set(w.mark_names())
        for i in range(len(self._segments)):
            s, e = f"seg_start_{i}", f"seg_end_{i}"
            if s in marks and e in marks:
                panel_text = w.get(s, e)
                # Only overwrite if panel has content, or we have nothing yet
                if panel_text or not self._translations[i]:
                    self._translations[i] = panel_text

    def _find_segment_at(self, click_index: str) -> int | None:
        """Return segment index containing the given right-panel index."""
        w = self.right_text
        marks = set(w.mark_names())
        for i in range(len(self._segments)):
            s, e = f"seg_start_{i}", f"seg_end_{i}"
            if s in marks and e in marks:
                if w.compare(s, "<=", click_index) and w.compare(click_index, "<=", e):
                    return i
        return None

    # ─────────────────── Context menu ───────────────────

    def _show_context_menu(self, event, panel: str):
        widget = self.left_text if panel == "left" else self.right_text
        # Place cursor at click position
        widget.focus_set()
        click_idx = widget.index(f"@{event.x},{event.y}")

        menu = tk.Menu(self, tearoff=False)

        # 基本編輯
        menu.add_command(label="複製", command=lambda: widget.event_generate("<<Copy>>"))
        if panel == "right":
            menu.add_command(label="剪下", command=lambda: widget.event_generate("<<Cut>>"))
            menu.add_command(label="貼上", command=lambda: widget.event_generate("<<Paste>>"))
        menu.add_separator()

        # 取得選取文字
        try:
            sel_text = widget.get("sel.first", "sel.last").strip()
        except tk.TclError:
            sel_text = ""

        # 加入詞彙表
        if sel_text:
            if panel == "left":
                menu.add_command(
                    label=f"加入詞彙表（原文）…",
                    command=lambda t=sel_text: self._ctx_add_glossary(source=t, translation=""),
                )
            else:
                # 嘗試找對應原文
                seg_idx = self._find_segment_at(click_idx)
                src = self._segments[seg_idx].text if seg_idx is not None else ""
                menu.add_command(
                    label="加入詞彙表…",
                    command=lambda t=sel_text, s=src: self._ctx_add_glossary(source=s, translation=t),
                )
            menu.add_separator()

        # 右欄限定：重新翻譯、編輯此段
        if panel == "right":
            seg_idx = self._find_segment_at(click_idx)
            if seg_idx is not None:
                menu.add_command(
                    label=f"重新翻譯此段（第 {seg_idx + 1} 段）",
                    command=lambda i=seg_idx: self._ctx_retranslate(i),
                )
                menu.add_command(
                    label=f"編輯此段（第 {seg_idx + 1} 段）…",
                    command=lambda i=seg_idx: self._ctx_edit_segment(i),
                )

        menu.tk_popup(event.x_root, event.y_root)

    def _ctx_add_glossary(self, source: str, translation: str):
        lang = self._get_lang_code()
        QuickGlossaryDialog(self, source=source, translation=translation, lang=lang)

    def _ctx_retranslate(self, seg_idx: int):
        if self._translating:
            messagebox.showwarning("提示", "翻譯進行中，請先暫停或停止")
            return
        lang = self._get_lang_code()
        api = self.api_var.get()
        seg = self._segments[seg_idx]
        self._set_status(f"重新翻譯第 {seg_idx + 1} 段…")

        def worker():
            try:
                tr = translate_one(seg.text, lang, api)
            except Exception as exc:
                tr = f"[翻譯失敗: {exc}]"
            self._translations[seg_idx] = tr
            self.after(0, self._refresh_right_panel)
            self.after(0, lambda: self._set_status(f"第 {seg_idx + 1} 段重新翻譯完成"))

        threading.Thread(target=worker, daemon=True).start()

    def _ctx_edit_segment(self, seg_idx: int):
        original = self._segments[seg_idx].text
        current_tr = self._translations[seg_idx] if seg_idx < len(self._translations) else ""

        def on_save(new_tr: str):
            self._translations[seg_idx] = new_tr
            self._refresh_right_panel()

        SegmentEditDialog(self, seg_idx=seg_idx, original=original,
                          translation=current_tr, on_save=on_save)

    # ─────────────────── File operations ───────────────────

    def _open_file(self):
        path = filedialog.askopenfilename(
            title="選擇檔案",
            filetypes=[
                ("所有支援格式", "*.pdf *.docx *.doc *.pptx *.ppt *.xlsx *.xls"),
                ("PDF", "*.pdf"),
                ("Word", "*.docx *.doc"),
                ("PowerPoint", "*.pptx *.ppt"),
                ("Excel", "*.xlsx *.xls"),
            ],
        )
        if not path:
            return
        try:
            self._set_status("讀取檔案中…")
            segments = read_file(path)
            self._file_path = path
            self._segments = segments
            self._translations = [""] * len(segments)
            self._page_labels = self._compute_page_labels(segments)
            self._last_done_idx = 0
            self._start_from_var.set("1")
            self._start_from_sb.config(to=max(1, len(segments)))

            self._display_original(segments)
            self.right_text.config(state="normal")
            self.right_text.delete("1.0", "end")
            for name in list(self.right_text.mark_names()):
                if name.startswith("seg_"):
                    self.right_text.mark_unset(name)

            filename = os.path.basename(path)
            body_count = sum(1 for s in segments if s.meta.get("type") == "docx")
            tbl_count = sum(1 for s in segments if s.meta.get("type") == "docx_table")
            other_count = len(segments) - body_count - tbl_count
            self._set_status(f"已載入：{filename}｜共 {len(segments)} 段（正文 {body_count}，表格 {tbl_count}）")
            self.title(f"中文翻譯工具 — {filename}")

            # 顯示讀取結果
            ext = os.path.splitext(path)[1].lower()
            if ext in (".docx", ".doc"):
                # 前 15 個正文段落
                body_segs = [s for s in segments if s.meta.get("type") == "docx"]
                body_lines = [f"[B{i+1:3d}] {s.text[:35]}" for i, s in enumerate(body_segs[:15])]
                # 前 15 個表格段落
                tbl_segs = [s for s in segments if s.meta.get("type") == "docx_table"]
                tbl_lines = [
                    f"[T{i+1:3d}] tbl={s.meta['tbl']} r={s.meta['row']} c={s.meta['col']}  {s.text[:25]}"
                    for i, s in enumerate(tbl_segs[:15])
                ]
                if tbl_count == 0:
                    warning = "\n\n⚠️ 警告：未讀取到任何表格段落！"
                    tbl_section = warning
                else:
                    tbl_section = "\n\n── 前 15 個表格段落 ──\n" + "\n".join(tbl_lines)
                messagebox.showinfo(
                    "載入結果",
                    f"共 {len(segments)} 段｜正文 {body_count}｜表格 {tbl_count}\n\n── 前 15 個正文段落 ──\n" + "\n".join(body_lines) + tbl_section,
                    parent=self,
                )
        except Exception as exc:
            messagebox.showerror("載入失敗", str(exc))
            self._set_status("載入失敗")

    def _save_original(self):
        if not self._file_path:
            messagebox.showwarning("提示", "請先開啟檔案"); return
        ext = os.path.splitext(self._file_path)[1]
        out = filedialog.asksaveasfilename(
            defaultextension=ext, filetypes=[(f"{ext.upper()} 檔案", f"*{ext}")],
            initialfile="original" + ext)
        if not out:
            return
        import shutil
        shutil.copy2(self._file_path, out)
        self._set_status(f"原文已儲存：{os.path.basename(out)}")

    def _save_translated(self):
        if not self._file_path:
            messagebox.showwarning("提示", "請先開啟檔案"); return
        if not any(t.strip() for t in self._translations):
            messagebox.showwarning("提示", "尚未有翻譯內容"); return
        self._sync_translations_from_panel()
        ext = os.path.splitext(self._file_path)[1].lower()
        save_ext = ".xlsx" if ext == ".xls" else ".docx" if ext == ".doc" else ext
        out = filedialog.asksaveasfilename(
            defaultextension=save_ext,
            filetypes=[(f"{save_ext.upper()} 檔案", f"*{save_ext}")],
            initialfile="translated" + save_ext)
        if not out:
            return
        try:
            self._set_status("儲存翻譯中…")
            save_file(self._file_path, self._segments, self._translations, out)
            self._set_status(f"翻譯已儲存：{os.path.basename(out)}")
        except Exception as exc:
            messagebox.showerror("儲存失敗", str(exc))

    # ─────────────────── Translation ───────────────────

    def _start_translate(self):
        if not self._segments:
            messagebox.showwarning("提示", "請先開啟檔案"); return
        if self._translating:
            return

        try:
            start_idx = max(0, int(self._start_from_var.get()) - 1)
        except ValueError:
            start_idx = 0

        lang = self._get_lang_code()
        api = self.api_var.get()
        total = len(self._segments)

        self._translating = True
        self._stop_event.clear()
        self._pause_event.set()

        self.translate_btn.config(state="disabled")
        self.pause_btn.config(state="normal", text="⏸ 暫停")
        self.stop_btn.config(state="normal")
        self.progress["value"] = int(start_idx / total * 100) if total else 0
        self._set_status(f"翻譯中… 從第 {start_idx + 1} 段開始")

        def worker():
            for i in range(start_idx, total):
                if self._stop_event.is_set():
                    break
                self._pause_event.wait()
                if self._stop_event.is_set():
                    break

                seg_type = self._segments[i].meta.get("type", "")
                type_label = "表格" if "table" in seg_type else "正文"
                self.after(0, lambda ii=i, tl=type_label: self._set_status(
                    f"翻譯中… 第 {ii+1}/{total} 段（{tl}）：{self._segments[ii].text[:20]}"))

                try:
                    tr = translate_one(self._segments[i].text, lang, api)
                except Exception as exc:
                    tr = f"[翻譯失敗: {exc}]"

                self._translations[i] = tr
                self._last_done_idx = i
                done = i + 1
                pct = int(done / total * 100)

                self.after(0, lambda p=pct, d=done: self._update_progress(p, d, total))
                if (i - start_idx + 1) % DISPLAY_REFRESH_EVERY == 0 or done == total:
                    self.after(0, self._refresh_right_panel)

            self.after(0, self._on_translate_done)

        threading.Thread(target=worker, daemon=True).start()

    def _toggle_pause(self):
        if self._pause_event.is_set():
            self._pause_event.clear()
            self.pause_btn.config(text="▶ 繼續")
            self._set_status("已暫停 — 按「繼續」恢復翻譯")
        else:
            self._pause_event.set()
            self.pause_btn.config(text="⏸ 暫停")
            self._set_status("翻譯中…")

    def _stop_translate(self):
        self._stop_event.set()
        self._pause_event.set()
        self.pause_btn.config(state="disabled", text="⏸ 暫停")
        self.stop_btn.config(state="disabled")
        next_seg = self._last_done_idx + 2  # 1-based, next segment
        self._start_from_var.set(str(min(next_seg, len(self._segments))))
        self._set_status(f"已停止，下次可從第 {next_seg} 段繼續")

    def _update_progress(self, pct: int, done: int, total: int):
        self.progress["value"] = pct
        paused = "（已暫停）" if not self._pause_event.is_set() else ""
        self._set_status(f"翻譯中… {done}/{total}{paused}")

    def _refresh_right_panel(self):
        self._display_translations(self._translations)

    def _on_translate_done(self):
        self._translating = False
        self.translate_btn.config(state="normal")
        self.pause_btn.config(state="disabled", text="⏸ 暫停")
        self.stop_btn.config(state="disabled")
        self.progress["value"] = 100
        self._display_translations(self._translations)
        translated = sum(1 for t in self._translations if t.strip())
        self._set_status(f"翻譯完成，共 {translated}/{len(self._translations)} 段")

    # ─────────────────── Dialogs ───────────────────

    def _open_settings(self):
        SettingsDialog(self)

    def _open_glossary(self):
        GlossaryDialog(self, current_lang=self._get_lang_code())

    def _find_replace(self):
        if not self._segments:
            messagebox.showwarning("提示", "請先開啟檔案"); return
        FindReplaceDialog(self, self.left_text, self.right_text)


# ─────────────────────────── Quick Glossary Dialog ───────────────────────────

class QuickGlossaryDialog(tk.Toplevel):
    def __init__(self, parent, source: str, translation: str, lang: str):
        super().__init__(parent)
        self.title("快速加入詞彙表")
        self.resizable(False, False)
        self.grab_set()
        self._lang = lang

        frame = ttk.Frame(self, padding=16)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="目標語言：").grid(row=0, column=0, sticky="w", pady=4)
        lang_labels = {"ru": "俄文 (ru)", "en": "英文 (en)", "ko": "韓文 (ko)", "tr": "土耳其文 (tr)", "af": "南非語 (af)", "pt": "葡萄牙文 (pt)"}
        ttk.Label(frame, text=lang_labels.get(lang, lang)).grid(row=0, column=1, sticky="w")

        ttk.Label(frame, text="原文（中文）：").grid(row=1, column=0, sticky="w", pady=4)
        self.src_var = tk.StringVar(value=source)
        ttk.Entry(frame, textvariable=self.src_var, width=38).grid(row=1, column=1, pady=4)

        ttk.Label(frame, text="翻譯：").grid(row=2, column=0, sticky="w", pady=4)
        self.tr_var = tk.StringVar(value=translation)
        ttk.Entry(frame, textvariable=self.tr_var, width=38).grid(row=2, column=1, pady=4)

        btn = ttk.Frame(frame)
        btn.grid(row=3, column=0, columnspan=2, pady=(12, 0))
        ttk.Button(btn, text="儲存", command=self._save).pack(side="left", padx=6)
        ttk.Button(btn, text="取消", command=self.destroy).pack(side="left", padx=6)

        self.update_idletasks()
        px = parent.winfo_rootx() + parent.winfo_width() // 2
        py = parent.winfo_rooty() + parent.winfo_height() // 2
        self.geometry(f"+{px - self.winfo_width() // 2}+{py - self.winfo_height() // 2}")

    def _save(self):
        src = self.src_var.get().strip()
        tr = self.tr_var.get().strip()
        if not src or not tr:
            messagebox.showwarning("欄位不可空白", "請填寫原文和翻譯", parent=self)
            return
        glossary = load_glossary()
        glossary.setdefault(self._lang, {})[src] = tr
        save_glossary(glossary)
        messagebox.showinfo("成功", f"已加入詞彙表：{src} → {tr}", parent=self)
        self.destroy()


# ─────────────────────────── Segment Edit Dialog ───────────────────────────

class SegmentEditDialog(tk.Toplevel):
    def __init__(self, parent, seg_idx: int, original: str, translation: str, on_save):
        super().__init__(parent)
        self.title(f"編輯第 {seg_idx + 1} 段翻譯")
        self.geometry("720x380")
        self.grab_set()
        self._on_save = on_save

        top = ttk.Frame(self, padding=(8, 8, 8, 0))
        top.pack(fill="both", expand=True)
        top.columnconfigure(0, weight=1)
        top.columnconfigure(1, weight=1)

        ttk.Label(top, text="原文（中文，唯讀）", font=("Arial", 9, "bold")).grid(
            row=0, column=0, sticky="w", padx=4)
        ttk.Label(top, text="翻譯（可編輯）", font=("Arial", 9, "bold")).grid(
            row=0, column=1, sticky="w", padx=4)

        # 原文
        orig_frame = ttk.Frame(top)
        orig_frame.grid(row=1, column=0, sticky="nsew", padx=(4, 2), pady=4)
        orig_text = tk.Text(orig_frame, wrap="word", font=("Arial", 11), bg="#f5f5f5",
                            height=14, relief="flat")
        orig_sb = ttk.Scrollbar(orig_frame, command=orig_text.yview)
        orig_text.configure(yscrollcommand=orig_sb.set)
        orig_sb.pack(side="right", fill="y")
        orig_text.pack(fill="both", expand=True)
        orig_text.insert("1.0", original)
        orig_text.config(state="disabled")

        # 翻譯
        tr_frame = ttk.Frame(top)
        tr_frame.grid(row=1, column=1, sticky="nsew", padx=(2, 4), pady=4)
        self.tr_text = tk.Text(tr_frame, wrap="word", font=("Arial", 11), bg="#f0f8ff",
                               height=14, relief="flat", undo=True)
        tr_sb = ttk.Scrollbar(tr_frame, command=self.tr_text.yview)
        self.tr_text.configure(yscrollcommand=tr_sb.set)
        tr_sb.pack(side="right", fill="y")
        self.tr_text.pack(fill="both", expand=True)
        self.tr_text.insert("1.0", translation)

        top.rowconfigure(1, weight=1)

        btn_bar = ttk.Frame(self, padding=(8, 4))
        btn_bar.pack(fill="x")
        ttk.Button(btn_bar, text="儲存", command=self._save).pack(side="left", padx=6)
        ttk.Button(btn_bar, text="取消", command=self.destroy).pack(side="left", padx=6)

        self.update_idletasks()
        px = parent.winfo_rootx() + parent.winfo_width() // 2
        py = parent.winfo_rooty() + parent.winfo_height() // 2
        self.geometry(f"720x380+{px - 360}+{py - 190}")

    def _save(self):
        self._on_save(self.tr_text.get("1.0", "end-1c"))
        self.destroy()
