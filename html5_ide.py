"""A small HTML5 editor built with Python's standard-library Tkinter."""

from pathlib import Path
import re
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import webbrowser


HTML5_TEMPLATE = """<!doctype html>
<html lang=\"en\">
<head>
    <meta charset=\"utf-8\">
    <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">
    <title>My HTML5 Page</title>
</head>
<body>
    <h1>Hello, HTML5!</h1>
</body>
</html>
"""


class Html5IDE:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("HTML5 IDE - Untitled")
        self.root.geometry("1050x720")
        self.root.minsize(720, 480)
        self.current_file: Path | None = None
        self.is_dirty = False
        self.highlight_job: str | None = None

        self._build_menu()
        self._build_toolbar()
        self._build_editor()
        self._build_statusbar()

        self.editor.insert("1.0", HTML5_TEMPLATE)
        self.editor.edit_modified(False)
        self.highlight()
        self._update_status()
        self._update_title()

        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.bind("<Control-n>", lambda _event: self.new_file())
        self.root.bind("<Control-o>", lambda _event: self.open_file())
        self.root.bind("<Control-s>", lambda _event: self.save_file())
        self.root.bind("<Control-Shift-S>", lambda _event: self.save_as())
        self.root.bind("<F5>", lambda _event: self.preview())

    def _build_menu(self) -> None:
        menu = tk.Menu(self.root)
        file_menu = tk.Menu(menu, tearoff=False)
        file_menu.add_command(label="New HTML5 Document", accelerator="Ctrl+N", command=self.new_file)
        file_menu.add_command(label="Open…", accelerator="Ctrl+O", command=self.open_file)
        file_menu.add_separator()
        file_menu.add_command(label="Save", accelerator="Ctrl+S", command=self.save_file)
        file_menu.add_command(label="Save As…", accelerator="Ctrl+Shift+S", command=self.save_as)
        file_menu.add_separator()
        file_menu.add_command(label="Preview in Browser", accelerator="F5", command=self.preview)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.close)
        menu.add_cascade(label="File", menu=file_menu)

        edit_menu = tk.Menu(menu, tearoff=False)
        edit_menu.add_command(label="Undo", accelerator="Ctrl+Z", command=lambda: self.editor.event_generate("<<Undo>>"))
        edit_menu.add_command(label="Redo", accelerator="Ctrl+Y", command=lambda: self.editor.event_generate("<<Redo>>"))
        edit_menu.add_separator()
        edit_menu.add_command(label="Select All", accelerator="Ctrl+A", command=self.select_all)
        menu.add_cascade(label="Edit", menu=edit_menu)
        self.root.config(menu=menu)

    def _build_toolbar(self) -> None:
        bar = ttk.Frame(self.root, padding=(8, 6))
        bar.pack(side="top", fill="x")
        for label, action in (
            ("New", self.new_file),
            ("Open", self.open_file),
            ("Save", self.save_file),
            ("Save As", self.save_as),
            ("Preview (F5)", self.preview),
        ):
            ttk.Button(bar, text=label, command=action).pack(side="left", padx=(0, 6))

    def _build_editor(self) -> None:
        area = ttk.Frame(self.root)
        area.pack(fill="both", expand=True)

        self.line_numbers = tk.Canvas(
            area, width=48, background="#252526", highlightthickness=0,
        )
        self.line_numbers.grid(row=0, column=0, sticky="ns")

        self.editor = tk.Text(
            area,
            wrap="none",
            undo=True,
            maxundo=-1,
            font=("Consolas", 12),
            background="#1e1e1e",
            foreground="#d4d4d4",
            insertbackground="#ffffff",
            selectbackground="#264f78",
            padx=8,
            pady=8,
            tabs=(32,),
            yscrollcommand=self._on_editor_scroll,
            xscrollcommand=lambda first, last: self.h_scroll.set(first, last),
        )
        self.editor.grid(row=0, column=1, sticky="nsew")

        self.v_scroll = ttk.Scrollbar(area, orient="vertical", command=self._scroll_editor)
        self.v_scroll.grid(row=0, column=2, sticky="ns")
        self.h_scroll = ttk.Scrollbar(area, orient="horizontal", command=self.editor.xview)
        self.h_scroll.grid(row=1, column=1, sticky="ew")
        area.rowconfigure(0, weight=1)
        area.columnconfigure(1, weight=1)

        self.editor.tag_configure("comment", foreground="#6a9955")
        self.editor.tag_configure("tag", foreground="#569cd6")
        self.editor.tag_configure("attribute", foreground="#9cdcfe")
        self.editor.tag_configure("string", foreground="#ce9178")
        self.editor.tag_configure("entity", foreground="#dcdcaa")

        self.editor.bind("<KeyRelease>", self._on_key_release)
        self.editor.bind("<ButtonRelease-1>", lambda _event: self._update_status())
        self.editor.bind("<<Modified>>", self._on_modified)
        self.editor.bind("<Configure>", lambda _event: self._draw_line_numbers())
        self.editor.bind("<Tab>", self._insert_indent)

    def _build_statusbar(self) -> None:
        self.status = ttk.Label(self.root, text="Ready", anchor="w", padding=(8, 4))
        self.status.pack(side="bottom", fill="x")

    def _on_editor_scroll(self, first: str, last: str) -> None:
        self.v_scroll.set(first, last)
        self._draw_line_numbers()

    def _scroll_editor(self, *args: str) -> None:
        self.editor.yview(*args)
        self._draw_line_numbers()

    def _draw_line_numbers(self) -> None:
        if not hasattr(self, "editor"):
            return
        self.line_numbers.delete("all")
        try:
            first_line = int(self.editor.index("@0,0").split(".")[0])
            total_lines = int(self.editor.index("end-1c").split(".")[0])
            digits = len(str(max(total_lines, 1)))
            self.line_numbers.configure(width=max(42, 16 + digits * 9))
            line = first_line
            while line <= total_lines:
                info = self.editor.dlineinfo(f"{line}.0")
                if info is None:
                    break
                self.line_numbers.create_text(
                    8, info[1], anchor="nw", text=str(line),
                    fill="#858585", font=("Consolas", 11),
                )
                line += 1
        except tk.TclError:
            pass

    def _on_key_release(self, _event: tk.Event) -> None:
        self._update_status()
        if self.highlight_job is not None:
            self.root.after_cancel(self.highlight_job)
        self.highlight_job = self.root.after(120, self.highlight)

    def _insert_indent(self, _event: tk.Event) -> str:
        self.editor.insert("insert", "    ")
        return "break"

    def _on_modified(self, _event: tk.Event | None = None) -> None:
        if self.editor.edit_modified():
            self.is_dirty = True
            self.editor.edit_modified(False)
            self._update_title()

    def _update_title(self) -> None:
        name = self.current_file.name if self.current_file else "Untitled"
        marker = " *" if self.is_dirty else ""
        self.root.title(f"HTML5 IDE - {name}{marker}")

    def _update_status(self) -> None:
        line, column = self.editor.index("insert").split(".")
        self.status.config(text=f"Line {line}, Column {int(column) + 1}    |    HTML5")
        self._draw_line_numbers()

    def highlight(self) -> None:
        self.highlight_job = None
        source = self.editor.get("1.0", "end-1c")
        for tag in ("comment", "tag", "attribute", "string", "entity"):
            self.editor.tag_remove(tag, "1.0", "end")

        comment_spans = [m.span() for m in re.finditer(r"<!--.*?-->", source, re.DOTALL)]

        def inside_comment(start: int, end: int) -> bool:
            return any(start < comment_end and end > comment_start for comment_start, comment_end in comment_spans)

        patterns = (
            ("tag", r"</?[A-Za-z][^<>]*?>|<!doctype\b[^>]*?>"),
            ("attribute", r"\b[A-Za-z_:][\w:.-]*(?=\s*=)"),
            ("string", r"(?:\"[^\"]*\"|'[^']*')"),
            ("entity", r"&(?:#[0-9]+|#x[0-9A-Fa-f]+|[A-Za-z][A-Za-z0-9]+);"),
        )
        for start, end in comment_spans:
            self.editor.tag_add("comment", f"1.0+{start}c", f"1.0+{end}c")
        for tag, pattern in patterns:
            for match in re.finditer(pattern, source, re.IGNORECASE):
                start, end = match.span()
                if not inside_comment(start, end):
                    self.editor.tag_add(tag, f"1.0+{start}c", f"1.0+{end}c")
        self.editor.tag_raise("comment")
        self._draw_line_numbers()

    def select_all(self) -> str:
        self.editor.tag_add("sel", "1.0", "end-1c")
        self.editor.mark_set("insert", "1.0")
        self.editor.see("insert")
        return "break"

    def _set_content(self, content: str) -> None:
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", content)
        self.editor.edit_reset()
        self.editor.edit_modified(False)
        self.is_dirty = False
        self.highlight()
        self._update_title()
        self._update_status()

    def _confirm_discard(self) -> bool:
        if not self.is_dirty:
            return True
        answer = messagebox.askyesnocancel(
            "Unsaved Changes", "Save changes before continuing?", parent=self.root,
        )
        if answer is None:
            return False
        if answer:
            return self.save_file()
        return True

    def new_file(self) -> None:
        if self._confirm_discard():
            self.current_file = None
            self._set_content(HTML5_TEMPLATE)

    def open_file(self) -> None:
        if not self._confirm_discard():
            return
        filename = filedialog.askopenfilename(
            parent=self.root,
            title="Open HTML file",
            filetypes=[("HTML files", "*.html *.htm"), ("All files", "*.*")],
        )
        if not filename:
            return
        path = Path(filename)
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            messagebox.showerror("Open Failed", str(exc), parent=self.root)
            return
        self.current_file = path
        self._set_content(content)
        self.status.config(text=f"Opened {path}")

    def save_file(self) -> bool:
        if self.current_file is None:
            return self.save_as()
        return self._write_file(self.current_file)

    def save_as(self) -> bool:
        filename = filedialog.asksaveasfilename(
            parent=self.root,
            title="Save HTML file",
            defaultextension=".html",
            filetypes=[("HTML files", "*.html"), ("HTML files", "*.htm"), ("All files", "*.*")],
        )
        if not filename:
            return False
        path = Path(filename)
        if not path.suffix:
            path = path.with_suffix(".html")
        if self._write_file(path):
            self.current_file = path
            self.is_dirty = False
            self._update_title()
            return True
        return False

    def _write_file(self, path: Path) -> bool:
        try:
            path.write_text(self.editor.get("1.0", "end-1c"), encoding="utf-8", newline="\n")
        except OSError as exc:
            messagebox.showerror("Save Failed", str(exc), parent=self.root)
            return False
        self.current_file = path
        self.is_dirty = False
        self._update_title()
        self.status.config(text=f"Saved {path}")
        return True

    def preview(self) -> None:
        preview_path = Path(tempfile.gettempdir()) / "tkinter_html5_ide_preview.html"
        try:
            preview_path.write_text(self.editor.get("1.0", "end-1c"), encoding="utf-8", newline="\n")
            webbrowser.open(preview_path.resolve().as_uri())
            self.status.config(text="Preview opened in your default browser")
        except OSError as exc:
            messagebox.showerror("Preview Failed", str(exc), parent=self.root)

    def close(self) -> None:
        if self._confirm_discard():
            self.root.destroy()


if __name__ == "__main__":
    app_root = tk.Tk()
    Html5IDE(app_root)
    app_root.mainloop()
