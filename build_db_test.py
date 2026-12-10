import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from build_db import InvalidNodeError, build_database

DATA = Path(__file__).resolve().parent / "data" / "data.json"


class BuildDatabaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.db = Path(self.tmp.name) / "test.db"

    def tearDown(self):
        self.tmp.cleanup()

    def query(self, sql):
        with closing(sqlite3.connect(self.db)) as conn:
            return conn.execute(sql).fetchall()

    def test_counts(self):
        self.assertEqual(build_database(DATA, self.db), 17)
        self.assertEqual(self.query("SELECT type, COUNT(*) FROM nodes GROUP BY type"),
                         [("file", 8), ("folder", 9)])

    def test_paths(self):
        build_database(DATA, self.db)
        paths = [p for (p,) in self.query("SELECT path FROM node_paths WHERE type='file'")]
        self.assertIn("Episode123/Shot045/Scenes/Episode123_Shot045_V002.mov", paths)
        self.assertIn("Episode456/Shot101/Readme.md", paths)

    def test_order_is_preserved(self):
        build_database(DATA, self.db)
        roots = self.query("SELECT path FROM node_paths WHERE depth = 0 ORDER BY sort_key")
        self.assertEqual(roots, [("Episode123",), ("Episode678",), ("Episode456",)])

    def write(self, data):
        path = Path(self.tmp.name) / "bad.json"
        path.write_text(json.dumps(data))
        return path

    def test_rejects_bad_type(self):
        with self.assertRaises(InvalidNodeError):
            build_database(self.write([{"type": "link", "name": "x"}]), self.db)

    def test_rejects_file_with_children(self):
        bad = [{"type": "file", "name": "a", "children": [{"type": "file", "name": "b"}]}]
        with self.assertRaises(InvalidNodeError):
            build_database(self.write(bad), self.db)

    def test_rejects_duplicate_siblings_and_rolls_back(self):
        bad = [{"type": "folder", "name": "A"}, {"type": "folder", "name": "A"}]
        with self.assertRaises(sqlite3.IntegrityError):
            build_database(self.write(bad), self.db)
        self.assertEqual(self.query("SELECT COUNT(*) FROM nodes"), [(0,)])


if __name__ == "__main__":
    unittest.main()