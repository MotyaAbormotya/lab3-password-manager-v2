"""Консольная точка запуска графического менеджера паролей."""

import logging
import os
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from dialogs import EntryDialog, SizeDialog
from vault import Vault, VaultError
from window_settings import DEFAULT_SIZE, MIN_SIZE, SizeError, load_size, save_size, validate_size


def settings_path() -> Path:
    directory = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".config")
    return directory / "student-password-manager" / "window.json"


class PasswordManager:
    def __init__(self, root: tk.Tk, preferences: Path):
        self.root = root
        self.preferences = preferences
        self.vault: Vault | None = None
        self.copied = None
        self.clipboard_timer = None
        self.search = tk.StringVar()
        self.status = tk.StringVar(value="Создайте или откройте хранилище.")
        root.title("Менеджер паролей")
        root.minsize(*MIN_SIZE)
        root.protocol("WM_DELETE_WINDOW", self.quit)
        root.report_callback_exception = self.on_callback_error
        self.build_menu()
        self.build_screen()
        self.apply_initial_size()
        self.refresh()

    def ceiling(self):
        return self.root.winfo_screenwidth(), max(MIN_SIZE[1], self.root.winfo_screenheight() - 80)

    def apply_initial_size(self):
        try:
            size = load_size(self.preferences)
            validate_size(*size, self.ceiling())
        except (OSError, ValueError):
            self.status.set("Сохранённый размер недоступен. Применён стандартный размер.")
            size = DEFAULT_SIZE
        size = tuple(min(v, max(low, high)) for v, low, high in zip(size, MIN_SIZE, self.ceiling()))
        self.root.geometry(f"{size[0]}x{size[1]}")

    def build_menu(self):
        menu = tk.Menu(self.root)
        file_menu = tk.Menu(menu, tearoff=False)
        file_menu.add_command(label="Создать хранилище…", command=self.create)
        file_menu.add_command(label="Открыть хранилище…", command=self.open)
        file_menu.add_command(label="Заблокировать", command=self.lock)
        file_menu.add_separator()
        file_menu.add_command(label="Выход", command=self.quit)
        menu.add_cascade(label="Файл", menu=file_menu)
        self.file_menu = file_menu

        records = tk.Menu(menu, tearoff=False)
        records.add_command(label="Добавить…", command=self.add)
        records.add_command(label="Изменить…", command=self.edit)
        records.add_command(label="Скопировать пароль", command=self.copy_password)
        records.add_command(label="Удалить…", command=self.remove)
        menu.add_cascade(label="Записи", menu=records)
        self.records_menu = records

        view = tk.Menu(menu, tearoff=False)
        view.add_command(label="Размер окна…", command=self.resize)
        menu.add_cascade(label="Вид", menu=view)
        self.root.configure(menu=menu)

    def build_screen(self):
        frame = ttk.Frame(self.root, padding=20)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Менеджер паролей", font=("Segoe UI", 20, "bold")).pack(anchor="w")
        self.vault_label = ttk.Label(frame, text="Хранилище закрыто")
        self.vault_label.pack(anchor="w", pady=(3, 14))

        toolbar = ttk.Frame(frame)
        toolbar.pack(fill="x")
        self.add_button = ttk.Button(toolbar, text="Новая запись", command=self.add)
        self.add_button.pack(side="left")
        self.selection_buttons = []
        for label, action in [
            ("Изменить", self.edit), ("Копировать пароль", self.copy_password), ("Удалить", self.remove),
        ]:
            button = ttk.Button(toolbar, text=label, command=action)
            button.pack(side="left", padx=(6, 0))
            self.selection_buttons.append(button)

        finder = ttk.Frame(frame)
        finder.pack(fill="x", pady=(12, 8))
        ttk.Label(finder, text="Поиск по названию и логину").pack(side="left")
        self.search_box = ttk.Entry(finder, textvariable=self.search)
        self.search_box.pack(side="left", fill="x", expand=True, padx=(8, 0))
        self.search.trace_add("write", lambda *_: self.refresh())

        panel = ttk.Frame(frame)
        panel.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(panel, columns=("title", "login"), show="headings", selectmode="browse")
        self.tree.heading("title", text="Название")
        self.tree.heading("login", text="Логин")
        self.tree.column("title", width=270, minwidth=130)
        self.tree.column("login", width=380, minwidth=150)
        scrollbar = ttk.Scrollbar(panel, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.update_controls())
        self.tree.bind("<Double-1>", self.edit_selected_row)
        self.tree.bind("<Return>", lambda _: self.edit() if self.tree.selection() else None)
        ttk.Label(frame, textvariable=self.status).pack(anchor="w", pady=(9, 0))

    def update_controls(self):
        active = "normal" if self.vault else "disabled"
        on_row = "normal" if self.vault and self.tree.selection() else "disabled"
        self.add_button.configure(state=active)
        self.search_box.configure(state=active)
        self.file_menu.entryconfigure(2, state=active)
        self.records_menu.entryconfigure(0, state=active)
        for index, button in enumerate(self.selection_buttons, start=1):
            button.configure(state=on_row)
            self.records_menu.entryconfigure(index, state=on_row)

    def refresh(self, selected=None):
        if not hasattr(self, "tree"):
            return
        for item in self.tree.get_children():
            self.tree.delete(item)
        if self.vault:
            for entry in self.vault.search(self.search.get()):
                self.tree.insert("", "end", iid=entry.id, values=(entry.title, entry.login))
            if selected and self.tree.exists(selected):
                self.tree.selection_set(selected)
                self.tree.focus(selected)
                self.tree.see(selected)
        self.update_controls()

    def edit_selected_row(self, event):
        row = self.tree.identify_row(event.y)
        if row:
            self.tree.selection_set(row)
            self.edit()

    def create(self):
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".vault",
                                          filetypes=[("Хранилище", "*.vault")])
        if not path:
            return
        password = simpledialog.askstring("Новое хранилище", "Мастер-пароль, минимум 12 символов",
                                          show="*", parent=self.root)
        if password is None:
            return
        confirmation = simpledialog.askstring("Подтверждение", "Повторите мастер-пароль",
                                              show="*", parent=self.root)
        if confirmation is None:
            return
        if confirmation != password:
            messagebox.showerror("Пароли различаются", "Введите одинаковый мастер-пароль дважды.", parent=self.root)
            return
        self.switch_vault(lambda: Vault.create(Path(path), password))

    def open(self):
        path = filedialog.askopenfilename(parent=self.root, filetypes=[("Хранилище", "*.vault")])
        if not path:
            return
        password = simpledialog.askstring("Открыть хранилище", "Введите мастер-пароль",
                                          show="*", parent=self.root)
        if password is not None:
            self.switch_vault(lambda: Vault.open(Path(path), password))

    def switch_vault(self, action):
        try:
            vault = action()
        except (OSError, VaultError) as error:
            messagebox.showerror("Хранилище", str(error), parent=self.root)
            return
        self.clear_clipboard()
        self.vault = vault
        self.search.set("")
        self.vault_label.configure(text=vault.path.name)
        self.status.set("Хранилище открыто.")
        self.refresh()

    def lock(self):
        self.clear_clipboard()
        self.vault = None
        self.search.set("")
        self.vault_label.configure(text="Хранилище закрыто")
        self.status.set("Хранилище заблокировано.")
        self.refresh()

    def add(self):
        if self.vault:
            self.record_dialog()

    def edit(self):
        selected = self.tree.selection()
        if self.vault and selected:
            self.record_dialog(self.vault.get(selected[0]))

    def record_dialog(self, entry=None):
        result = EntryDialog(self.root, self.vault.save_entry, entry).result
        if result:
            self.refresh(result.id)
            self.status.set("Запись сохранена.")

    def remove(self):
        selected = self.tree.selection()
        if not self.vault or not selected:
            return
        if messagebox.askyesno("Удалить запись", "Удалить выбранную запись?", parent=self.root):
            try:
                self.vault.delete(selected[0])
            except (OSError, VaultError) as error:
                messagebox.showerror("Не удалось удалить", str(error), parent=self.root)
                return
            self.refresh()
            self.status.set("Запись удалена.")

    def copy_password(self):
        selected = self.tree.selection()
        if not self.vault or not selected:
            return
        secret = self.vault.get(selected[0]).password
        self.clear_clipboard()
        self.root.clipboard_clear()
        self.root.clipboard_append(secret)
        self.copied = secret
        self.clipboard_timer = self.root.after(20_000, self.clear_clipboard)
        self.status.set("Пароль скопирован. Через 20 секунд приложение попытается очистить буфер.")

    def clear_clipboard(self):
        if self.clipboard_timer:
            self.root.after_cancel(self.clipboard_timer)
            self.clipboard_timer = None
        if self.copied is not None:
            try:
                if self.root.clipboard_get() == self.copied:
                    self.root.clipboard_clear()
            except tk.TclError:
                pass
            self.copied = None

    def resize(self):
        SizeDialog(self.root, self.root.winfo_width(), self.root.winfo_height(), self.apply_size)

    def apply_size(self, width, height):
        validate_size(width, height, self.ceiling())
        save_size(self.preferences, width, height)
        self.root.geometry(f"{width}x{height}")
        self.status.set(f"Размер сохранён. {width} × {height} px.")

    def on_callback_error(self, error_type, error, traceback):
        logging.error("Ошибка обработчика интерфейса", exc_info=(error_type, error, traceback))
        messagebox.showerror("Ошибка", "Действие не выполнено. Приложение продолжает работу.", parent=self.root)

    def quit(self):
        self.clear_clipboard()
        self.root.destroy()


def main():
    root = tk.Tk()
    PasswordManager(root, settings_path())
    root.mainloop()


if __name__ == "__main__":
    main()
