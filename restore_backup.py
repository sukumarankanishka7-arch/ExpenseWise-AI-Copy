"""Restore a backup:  python restore_backup.py path/to/backup.db

Stop the app first. The current database is copied aside before it is replaced.
"""
import sys

import config
import database


def main(arguments: list[str]) -> int:
    if len(arguments) != 1:
        print(__doc__)
        return 1
    try:
        safety = database.restore_database(arguments[0], config.DATABASE_PATH)
    except database.DatabaseError as error:
        print(error)
        return 1
    print("Backup restored.")
    if safety:
        print(f"Your previous database was saved as {safety.name} in the data folder.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
