from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from vault import Vault, VaultError


class VaultTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "demo.vault"
        self.master = "test master password"
        self.vault = Vault.create(self.path, self.master)

    def test_crud_and_encrypted_file(self):
        entry = self.vault.save_entry("Почта", "student", "example-secret", "demo")
        self.assertNotIn(b"example-secret", self.path.read_bytes())
        opened = Vault.open(self.path, self.master)
        self.assertEqual(opened.search("ПОЧ")[0], entry)
        changed = opened.save_entry("Почта", "student", "updated", entry_id=entry.id)
        self.assertEqual(Vault.open(self.path, self.master).get(entry.id), changed)
        opened.delete(entry.id)
        self.assertEqual(Vault.open(self.path, self.master).search(), [])

    def test_wrong_password_and_corrupted_data(self):
        with self.assertRaises(VaultError):
            Vault.open(self.path, "another password")
        self.path.write_bytes(self.path.read_bytes()[:-1])
        with self.assertRaises(VaultError):
            Vault.open(self.path, self.master)

    def test_existing_file_and_stale_session(self):
        stale = Vault.open(self.path, self.master)
        self.vault.save_entry("Site", "user", "secret")
        before = self.path.read_bytes()
        with self.assertRaises(VaultError):
            Vault.create(self.path, self.master)
        with self.assertRaises(VaultError):
            stale.save_entry("Other", "user", "secret")
        self.assertEqual(self.path.read_bytes(), before)

    def test_invalid_entry_and_master_password(self):
        with self.assertRaises(VaultError):
            self.vault.save_entry(" ", "login", "secret")
        with self.assertRaises(VaultError):
            self.vault.save_entry("Site", "login", "")
        with self.assertRaises(VaultError):
            Vault.create(self.path.with_name("short.vault"), "short")
        self.assertEqual(self.vault.search(), [])
