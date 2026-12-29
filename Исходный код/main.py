#!/usr/bin/env python3
"""
DEB Package Creator — Tkinter GUI

Creates a Debian package from metadata and files whose contents you enter
(or load from disk). Requires dpkg-deb, normally available on Debian/Ubuntu.
"""
import os
import re
import shutil
import subprocess
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pathlib import Path


class FileRow:
    def __init__(self, parent, index, remove_callback):
        self.frame = ttk.LabelFrame(parent, text=f"Файл {index}")
        self.frame.pack(fill="x", padx=8, pady=6)
        self.name_var = tk.StringVar()
        self.dest_var = tk.StringVar(value="/usr/share/")
        self.source_var = tk.StringVar()

        top = ttk.Frame(self.frame)
        top.pack(fill="x", padx=8, pady=(6, 3))
        ttk.Label(top, text="Имя файла:").grid(row=0, column=0, sticky="w")
        ttk.Entry(top, textvariable=self.name_var, width=24).grid(row=0, column=1, padx=5, sticky="ew")
        ttk.Label(top, text="Установить в:").grid(row=0, column=2, sticky="w")
        ttk.Entry(top, textvariable=self.dest_var, width=34).grid(row=0, column=3, padx=5, sticky="ew")
        ttk.Button(top, text="Удалить", command=lambda: remove_callback(self)).grid(row=0, column=4, padx=4)
        top.columnconfigure(3, weight=1)

        source_line = ttk.Frame(self.frame)
        source_line.pack(fill="x", padx=8, pady=3)
        ttk.Label(source_line, text="Загрузить исходный файл (необязательно):").pack(side="left")
        ttk.Entry(source_line, textvariable=self.source_var).pack(side="left", fill="x", expand=True, padx=5)
        ttk.Button(source_line, text="Обзор…", command=self.choose_source).pack(side="left")

        ttk.Label(self.frame, text="Или введите содержимое файла ниже:").pack(anchor="w", padx=8, pady=(4, 0))
        self.editor = tk.Text(self.frame, height=6, wrap="none", undo=True)
        self.editor.pack(fill="x", padx=8, pady=(2, 8))

    def choose_source(self):
        path = filedialog.askopenfilename(title="Выберите файл")
        if path:
            self.source_var.set(path)
            if not self.name_var.get().strip():
                self.name_var.set(Path(path).name)

    def get_content(self):
        source = self.source_var.get().strip()
        if source:
            p = Path(source).expanduser()
            if not p.is_file():
                raise ValueError(f"Исходный файл не найден: {source}")
            return p.read_bytes()
        return self.editor.get("1.0", "end-1c").encode("utf-8")


class DebCreator:
    def __init__(self, root):
        self.root = root
        root.title("Создатель DEB-пакетов")
        root.geometry("850x820")
        root.minsize(700, 600)

        self.rows = []
        self.row_counter = 0

        outer = ttk.Frame(root)
        outer.pack(fill="both", expand=True)
        canvas = tk.Canvas(outer, highlightthickness=0)
        scrollbar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        self.content = ttk.Frame(canvas)
        self.content.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas_window = canvas.create_window((0, 0), window=self.content, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(canvas_window, width=e.width))
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.content.columnconfigure(0, weight=1)
        self.build_metadata()
        self.files_frame = ttk.LabelFrame(self.content, text="Прочие файлы")
        self.files_frame.pack(fill="x", padx=12, pady=8)
        ttk.Button(self.files_frame, text="＋ Создать ещё файл", command=self.add_file).pack(anchor="w", padx=8, pady=8)
        self.add_file()

        settings = ttk.LabelFrame(self.content, text="DEB-Настройки")
        settings.pack(fill="x", padx=12, pady=8)
        self.deb_name = tk.StringVar(value="my-package.deb")
        ttk.Label(settings, text="Имя DEB-файла:").grid(row=0, column=0, padx=8, pady=10, sticky="w")
        ttk.Entry(settings, textvariable=self.deb_name, width=45).grid(row=0, column=1, padx=8, pady=10, sticky="ew")
        settings.columnconfigure(1, weight=1)

        ttk.Button(self.content, text="Создать DEB-файл в ~/Загрузки/ !",
                   command=self.build_package).pack(fill="x", padx=12, pady=(8, 16), ipady=7)

    def build_metadata(self):
        frame = ttk.LabelFrame(self.content, text="DEBIAN/control")
        frame.pack(fill="x", padx=12, pady=10)
        fields = [
            ("Имя пакета:", "package", "Например, mydeb"),
            ("Версия пакета:", "version", "Например, 1.0.0-1"),
            ("Зависимости:", "depends", "Например, python3-tk"),
            ("Владелец (Maintainer):", "maintainer", "Например, User <user@example.com>"),
            ("Описание:", "description", "Краткое описание пакета"),
        ]
        self.vars = {}
        for r, (label, key, hint) in enumerate(fields):
            ttk.Label(frame, text=label).grid(row=r, column=0, sticky="w", padx=8, pady=6)
            var = tk.StringVar()
            self.vars[key] = var
            entry = ttk.Entry(frame, textvariable=var)
            entry.grid(row=r, column=1, sticky="ew", padx=8, pady=6)
            entry.insert(0, "")
            entry.configure()
            # Placeholder is shown as a hint, not as actual field content.
            ttk.Label(frame, text=hint, foreground="gray").grid(row=r, column=2, sticky="w", padx=4)
        frame.columnconfigure(1, weight=1)

    def add_file(self):
        self.row_counter += 1
        row = FileRow(self.files_frame, self.row_counter, self.remove_file)
        self.rows.append(row)

    def remove_file(self, row):
        if len(self.rows) == 1:
            messagebox.showinfo("Файлы", "В пакете должен остаться хотя бы один файл.")
            return
        row.frame.destroy()
        self.rows.remove(row)

    def build_package(self):
        if not shutil.which("dpkg-deb"):
            messagebox.showerror("Не найден dpkg-deb",
                "Для сборки нужен dpkg-deb. Установите пакет dpkg (например: sudo apt install dpkg).")
            return

        data = {k: v.get().strip() for k, v in self.vars.items()}
        if not data["package"] or not re.fullmatch(r"[a-z0-9][a-z0-9+.-]+", data["package"]):
            messagebox.showerror("Проверка данных", "Имя пакета должно быть в нижнем регистре и содержать только a-z, 0-9, +, . или -.")
            return
        if not data["version"] or any(c.isspace() for c in data["version"]):
            messagebox.showerror("Проверка данных", "Укажите версию без пробелов.")
            return
        if not data["maintainer"] or not data["description"]:
            messagebox.showerror("Проверка данных", "Заполните владельца и описание.")
            return

        output_name = self.deb_name.get().strip() or f'{data["package"]}_{data["version"]}_all.deb'
        if not output_name.endswith(".deb"):
            output_name += ".deb"
        if Path(output_name).name != output_name:
            messagebox.showerror("Имя файла", "Укажите только имя файла, без пути.")
            return

        try:
            files = []
            for row in self.rows:
                name = row.name_var.get().strip()
                dest = row.dest_var.get().strip()
                if not name or not dest.startswith("/"):
                    raise ValueError("Для каждого файла укажите имя и абсолютный путь установки (начинается с /).")
                if ".." in Path(dest).parts or "\x00" in dest:
                    raise ValueError(f"Недопустимый путь установки: {dest}")
                content = row.get_content()
                if not content:
                    raise ValueError(f"Файл {name}: добавьте содержимое или выберите исходный файл.")
                files.append((name, dest, content))
        except Exception as exc:
            messagebox.showerror("Ошибка файла", str(exc))
            return

        downloads = Path.home() / "Загрузки"
        if not downloads.exists():
            downloads = Path.home() / "Downloads"
        downloads.mkdir(parents=True, exist_ok=True)
        output_path = downloads / output_name

        try:
            with tempfile.TemporaryDirectory(prefix="deb_creator_") as tmp:
                root_dir = Path(tmp)
                debian = root_dir / "DEBIAN"
                debian.mkdir()
                control_lines = [
                    f'Package: {data["package"]}',
                    f'Version: {data["version"]}',
                    'Section: misc',
                    'Priority: optional',
                    'Architecture: all',
                    f'Maintainer: {data["maintainer"]}',
                ]
                if data["depends"]:
                    control_lines.append(f'Depends: {data["depends"]}')
                control_lines.extend(["Description: " + data["description"], ""])
                (debian / "control").write_text("\n".join(control_lines), encoding="utf-8")

                for name, dest, content in files:
                    # The destination field is a full install path, e.g. /usr/share/app/main.py.
                    target = root_dir / dest.lstrip("/")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(content)
                    target.chmod(0o755 if name.endswith((".sh",)) else 0o644)

                if output_path.exists():
                    if not messagebox.askyesno("Файл существует", f"{output_path} уже существует. Перезаписать?"):
                        return
                    output_path.unlink()

                result = subprocess.run(
                    ["dpkg-deb", "--build", "--root-owner-group", str(root_dir), str(output_path)],
                    capture_output=True, text=True
                )
                if result.returncode != 0:
                    raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "dpkg-deb завершился с ошибкой.")
            messagebox.showinfo("Готово", f"DEB-пакет создан:\n{output_path}")
        except Exception as exc:
            messagebox.showerror("Ошибка сборки", str(exc))


def main():
    root = tk.Tk()
    try:
        ttk.Style().theme_use("clam")
    except tk.TclError:
        pass
    DebCreator(root)
    root.mainloop()


if __name__ == "__main__":
    main()
