"""Модальные формы записи и размера окна."""

import secrets
import string
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from vault import Entry, VaultError
from window_settings import SizeError


class EntryDialog(simpledialog.Dialog):
    def __init__(self, parent, save, entry: Entry | None = None):
        self.save_entry = save
        self.entry = entry
        super().__init__(parent, "Изменить запись" if entry else "Новая запись")

    def body(self, parent):
        entry = self.entry
        self.title_value = tk.StringVar(value=entry.title if entry else "")
        self.login_value = tk.StringVar(value=entry.login if entry else "")
        self.password_value = tk.StringVar(value=entry.password if entry else "")
        self.show_value = tk.BooleanVar(value=False)
        entries = []
        for row, (label, value) in enumerate([
            ("Название", self.title_value), ("Логин", self.login_value),
            ("Пароль", self.password_value),
        ]):
            ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=6, pady=5)
            widget = ttk.Entry(parent, width=38, textvariable=value, show="*" if row == 2 else "")
            widget.grid(row=row, column=1, sticky="ew", padx=6, pady=5)
            entries.append(widget)
        ttk.Checkbutton(parent, text="Показать пароль", variable=self.show_value,
                        command=lambda: entries[2].configure(show="" if self.show_value.get() else "*")
                        ).grid(row=3, column=1, sticky="w", padx=6)
        ttk.Button(parent, text="Сгенерировать", command=self.generate).grid(row=4, column=1, sticky="w", padx=6, pady=5)
        ttk.Label(parent, text="Примечание").grid(row=5, column=0, sticky="nw", padx=6, pady=5)
        self.note = tk.Text(parent, height=4, width=38, wrap="word")
        self.note.grid(row=5, column=1, sticky="ew", padx=6, pady=5)
        if entry:
            self.note.insert("1.0", entry.note)
        parent.columnconfigure(1, weight=1)
        return entries[0]

    def generate(self):
        alphabet = string.ascii_letters + string.digits + "!@#%+-_"
        self.password_value.set("".join(secrets.choice(alphabet) for _ in range(24)))

    def buttonbox(self):
        buttons(self, "Сохранить")

    def validate(self):
        try:
            self.result = self.save_entry(
                self.title_value.get(), self.login_value.get(), self.password_value.get(),
                self.note.get("1.0", "end-1c"), self.entry.id if self.entry else None,
            )
        except (OSError, VaultError) as error:
            messagebox.showerror("Не удалось сохранить", str(error), parent=self)
            return False
        return True


class SizeDialog(simpledialog.Dialog):
    def __init__(self, parent, width, height, save):
        self.initial = width, height
        self.save_size = save
        super().__init__(parent, "Размер окна")

    def body(self, parent):
        self.width_value, self.height_value = map(lambda n: tk.StringVar(value=str(n)), self.initial)
        entries = []
        for row, (label, value) in enumerate([
            ("Ширина, px", self.width_value), ("Высота, px", self.height_value),
        ]):
            ttk.Label(parent, text=label).grid(row=row, column=0, padx=8, pady=6, sticky="w")
            field = ttk.Entry(parent, width=12, textvariable=value)
            field.grid(row=row, column=1, padx=8, pady=6)
            entries.append(field)
        return entries[0]

    def buttonbox(self):
        buttons(self, "Применить")

    def validate(self):
        try:
            width, height = int(self.width_value.get()), int(self.height_value.get())
            self.save_size(width, height)
        except SizeError as error:
            messagebox.showerror("Размер окна", str(error), parent=self)
            return False
        except ValueError:
            messagebox.showerror("Размер окна", "Введите целые числа.", parent=self)
            return False
        except OSError:
            messagebox.showerror("Размер окна", "Не удалось сохранить настройки.", parent=self)
            return False
        self.result = width, height
        return True


def buttons(dialog, label):
    box = ttk.Frame(dialog, padding=(8, 10))
    ttk.Button(box, text=label, command=dialog.ok).pack(side="left", padx=4)
    ttk.Button(box, text="Отмена", command=dialog.cancel).pack(side="left", padx=4)
    dialog.bind("<Return>", lambda event: dialog.ok() if not isinstance(event.widget, tk.Text) else None)
    dialog.bind("<Escape>", dialog.cancel)
    box.pack()
