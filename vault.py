"""Зашифрованное хранилище записей менеджера паролей."""

import base64
import json
import os
import secrets
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC = b"PMVAULT1\n"
SALT_SIZE = 16
MAX_FILE_BYTES = 8 * 1024 * 1024


class VaultError(Exception):
    """Ошибка, которую можно показать в интерфейсе."""


@dataclass(frozen=True)
class Entry:
    id: str
    title: str
    login: str
    password: str
    note: str = ""


def _cipher(password: str, salt: bytes) -> Fernet:
    kdf = Scrypt(salt=salt, length=32, n=2**17, r=8, p=1)
    return Fernet(base64.urlsafe_b64encode(kdf.derive(password.encode("utf-8"))))


class Vault:
    def __init__(self, path: Path, salt: bytes, cipher: Fernet, entries: dict[str, Entry],
                 snapshot: bytes | None):
        self.path = path
        self._salt = salt
        self._cipher = cipher
        self._entries = entries
        self._snapshot = snapshot

    @classmethod
    def create(cls, path: Path, password: str) -> "Vault":
        if len(password) < 12:
            raise VaultError("Мастер-пароль должен содержать минимум 12 символов.")
        salt = secrets.token_bytes(SALT_SIZE)
        vault = cls(path, salt, _cipher(password, salt), {}, None)
        vault._save({})
        return vault

    @classmethod
    def open(cls, path: Path, password: str) -> "Vault":
        with path.open("rb") as file:
            snapshot = file.read(MAX_FILE_BYTES + 1)
        if len(snapshot) > MAX_FILE_BYTES or not snapshot.startswith(MAGIC):
            raise VaultError("Файл хранилища имеет неизвестный формат или слишком велик.")
        salt = snapshot[len(MAGIC):len(MAGIC) + SALT_SIZE]
        cipher = _cipher(password, salt)
        try:
            plain = cipher.decrypt(snapshot[len(MAGIC) + SALT_SIZE:])
            rows = json.loads(plain)
            if not isinstance(rows, list):
                raise ValueError
            entries = {}
            for row in rows:
                entry = Entry(**row)
                if (not all(isinstance(value, str) for value in asdict(entry).values())
                        or not entry.id or not entry.title or not entry.password
                        or entry.id in entries):
                    raise ValueError
                entries[entry.id] = entry
        except (InvalidToken, TypeError, ValueError) as error:
            raise VaultError("Неверный мастер-пароль или файл повреждён.") from error
        return cls(path, salt, cipher, entries, snapshot)

    def search(self, query: str = "") -> list[Entry]:
        query = query.strip().casefold()
        return sorted(
            (entry for entry in self._entries.values()
             if query in entry.title.casefold() or query in entry.login.casefold()),
            key=lambda e: (e.title.casefold(), e.id),
        )

    def get(self, entry_id: str) -> Entry:
        try:
            return self._entries[entry_id]
        except KeyError as error:
            raise VaultError("Запись отсутствует.") from error

    def save_entry(self, title: str, login: str, password: str, note: str = "",
                   entry_id: str | None = None) -> Entry:
        title, login, note = title.strip(), login.strip(), note.strip()
        if not title or not password:
            raise VaultError("Введите название и пароль.")
        if len(title) > 160 or len(login) > 320 or len(password) > 1024 or len(note) > 4000:
            raise VaultError("Одно из полей превышает допустимую длину.")
        if entry_id is not None:
            self.get(entry_id)
        entry = Entry(entry_id or uuid4().hex, title, login, password, note)
        updated = {**self._entries, entry.id: entry}
        self._save(updated)
        return entry

    def delete(self, entry_id: str) -> None:
        self.get(entry_id)
        updated = self._entries.copy()
        del updated[entry_id]
        self._save(updated)

    def _save(self, entries: dict[str, Entry]) -> None:
        payload = json.dumps([asdict(e) for e in entries.values()], ensure_ascii=False)
        encoded = MAGIC + self._salt + self._cipher.encrypt(payload.encode("utf-8"))
        if len(encoded) > MAX_FILE_BYTES:
            raise VaultError("В хранилище больше нет свободного места.")
        lock_path = self.path.with_name(self.path.name + ".lock")
        try:
            lock = lock_path.open("xb")
        except FileExistsError as error:
            raise VaultError("Хранилище уже записывается. Если сбой оставил файл .lock, закройте приложения и удалите его.") from error
        temporary = None
        try:
            with lock:
                if self._snapshot is None and self.path.exists():
                    raise VaultError("Файл уже существует. Откройте его или выберите другое имя.")
                if self._snapshot is not None:
                    with self.path.open("rb") as existing:
                        if existing.read(MAX_FILE_BYTES + 1) != self._snapshot:
                            raise VaultError("Файл изменился. Заблокируйте хранилище и откройте его заново.")
                with NamedTemporaryFile(dir=self.path.parent, suffix=".vault.tmp",
                                        mode="wb", delete=False) as file:
                    temporary = Path(file.name)
                    file.write(encoded)
                    file.flush()
                    os.fsync(file.fileno())
                os.replace(temporary, self.path)
                self._entries, self._snapshot = entries, encoded
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
            lock_path.unlink(missing_ok=True)
