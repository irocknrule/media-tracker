"""Create a full SQLite snapshot plus every study attachment in one ZIP archive.

Run from the repository root while uploads and deletions are paused:
    python scripts/backup-studies.py --output backups/media-tracker-with-notes.zip
"""
import argparse
from contextlib import closing
import os
import sqlite3
import tempfile
import zipfile
from pathlib import Path
from sqlalchemy.engine import make_url


def create_backup(database, uploads, output):
    database, uploads, output = Path(database), Path(uploads), Path(output)
    if not database.is_file():
        raise ValueError(f'Database not found: {database}')
    if output.exists():
        raise ValueError(f'Backup already exists: {output}; choose a new filename')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        snapshot = Path(temp) / 'media_tracker.db'
        with closing(sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True)) as source:
            with closing(sqlite3.connect(snapshot)) as dest:
                source.backup(dest)
        with closing(sqlite3.connect(snapshot)) as db:
            has_table = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='study_attachments'").fetchone()
            names = [r[0] for r in db.execute('SELECT storage_name FROM study_attachments')] if has_table else []
        archive = Path(temp) / 'backup.zip'
        with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as bundle:
            bundle.write(snapshot, 'data/media_tracker.db')
            for name in names:
                if Path(name).name != name:
                    raise ValueError('Invalid attachment storage name in database')
                path = uploads / name
                if not path.is_file():
                    raise ValueError(f'Missing attachment: {name}. Backup aborted; restore this file first.')
                bundle.write(path, f'data/study_uploads/{name}')
        # Exclusive creation avoids accidentally replacing another backup.
        with output.open('xb') as target, archive.open('rb') as source:
            try:
                import shutil
                shutil.copyfileobj(source, target)
            except BaseException:
                output.unlink(missing_ok=True)
                raise
    return len(names)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', help='SQLite database path (defaults to DATABASE_URL or data/media_tracker.db)')
    parser.add_argument('--uploads', default=os.getenv('STUDY_UPLOAD_DIR', 'data/study_uploads'))
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    url = make_url(os.getenv('DATABASE_URL', 'sqlite:///./data/media_tracker.db'))
    if args.database is None and url.get_backend_name() != 'sqlite':
        parser.error('This backup command supports SQLite only.')
    try:
        count = create_backup(args.database or url.database, args.uploads, args.output)
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.exit(1, f'Backup failed: {exc}\n')
    print(f'Created {args.output}: full database and {count} study attachment(s).')


if __name__ == '__main__':
    main()
