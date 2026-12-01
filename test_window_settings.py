import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from window_settings import DEFAULT_SIZE, SizeError, load_size, save_size, validate_size


class WindowSizeTests(unittest.TestCase):
    def test_persistence_and_default(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "prefs" / "window.json"
            self.assertEqual(load_size(path), DEFAULT_SIZE)
            save_size(path, 1000, 650)
            self.assertEqual(load_size(path), (1000, 650))
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")),
                             {"width": 1000, "height": 650})

    def test_rejects_out_of_bounds_and_corrupt_settings(self):
        for size in [(679, 420), (900, 900), (True, 560)]:
            with self.subTest(size=size), self.assertRaises(SizeError):
                validate_size(*size, (1300, 800))
        with TemporaryDirectory() as folder:
            path = Path(folder) / "window.json"
            path.write_text('{"width": "1000", "height": 650}', encoding="utf-8")
            with self.assertRaises(SizeError):
                load_size(path)
