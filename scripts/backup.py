"""Daily backup of medicore.db (documentation Section 8.2).

Uses SQLite's online backup API (Python's sqlite3 backup()), which makes
a consistent copy even while the server is running. A plain file copy of
a live database can come out damaged.

Run from the project folder (Windows Task Scheduler does this daily):

    python -m scripts.backup E:\\medicore-backups

It writes medicore-YYYY-MM-DD.db (Korean date) into that folder.
"""
import argparse
import sqlite3
import sys
from pathlib import Path

from config import BASE_DIR
from services import clock


def backup(source, destination_folder):
    """Copy the database at source into destination_folder; return the
    path of the new copy."""
    source = Path(source)
    if not source.exists():
        raise FileNotFoundError(f"No database at {source}")
    folder = Path(destination_folder)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"medicore-{clock.today_kst().isoformat()}.db"

    src = sqlite3.connect(source)
    dst = sqlite3.connect(target)
    try:
        with dst:
            src.backup(dst)
    finally:
        dst.close()
        src.close()
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description="Back up medicore.db.")
    parser.add_argument("destination", help="folder for the backup copy")
    parser.add_argument("--source", default=str(BASE_DIR / "medicore.db"),
                        help="database to copy (default: medicore.db)")
    args = parser.parse_args(argv)
    try:
        target = backup(args.source, args.destination)
    except (OSError, sqlite3.Error) as error:
        print(f"Backup FAILED: {error}", file=sys.stderr)
        return 1
    print(f"Backup written to {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
