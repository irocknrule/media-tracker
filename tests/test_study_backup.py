import importlib.util
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path

spec = importlib.util.spec_from_file_location('study_backup', Path(__file__).resolve().parents[1] / 'scripts' / 'backup-studies.py')
backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup)


class StudyBackupTests(unittest.TestCase):
    def test_snapshot_includes_original_files_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            database = root / 'source.db'; uploads = root / 'notes'; uploads.mkdir()
            with sqlite3.connect(database) as db:
                db.execute('CREATE TABLE study_attachments (storage_name TEXT)')
                db.execute("INSERT INTO study_attachments VALUES ('abc.pdf')")
            original = b'%PDF-1.4\nnotes\n%%EOF'
            (uploads / 'abc.pdf').write_bytes(original)
            archive = root / 'backup.zip'
            self.assertEqual(backup.create_backup(database, uploads, archive), 1)
            with zipfile.ZipFile(archive) as z:
                self.assertEqual(z.read('data/study_uploads/abc.pdf'), original)
                restored = root / 'restored.db'
                restored.write_bytes(z.read('data/media_tracker.db'))
            with sqlite3.connect(restored) as db:
                self.assertEqual(db.execute('SELECT storage_name FROM study_attachments').fetchone()[0], 'abc.pdf')
            with self.assertRaises(ValueError):
                backup.create_backup(database, uploads, archive)
            (uploads / 'abc.pdf').unlink()
            with self.assertRaises(ValueError):
                backup.create_backup(database, uploads, root / 'missing.zip')
            self.assertFalse((root / 'missing.zip').exists())

    def test_older_database_without_studies_and_missing_database(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            database = root / 'old.db'
            with sqlite3.connect(database) as db:
                db.execute('CREATE TABLE books (id INTEGER)')
            self.assertEqual(backup.create_backup(database, root / 'notes', root / 'old.zip'), 0)
            with self.assertRaises(ValueError):
                backup.create_backup(root / 'missing.db', root, root / 'invalid.zip')
            self.assertFalse((root / 'missing.db').exists())
