
import os
import sys
import sqlite3
import subprocess
from pathlib import Path

APP_NAME = "OMNISEARCH"
VERSION = "0.2"

DB_PATH = Path.home() / ".omnisearch" / "index.db"



def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(DB_PATH)


def initialize_database():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                path TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                extension TEXT,
                size INTEGER,
                modified REAL
            )
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_name
            ON files(name)
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_extension
            ON files(extension)
        """)


def index_folder(folder):
    root = Path(folder).expanduser().resolve()

    if not root.is_dir():
        print("\n[ERROR] Invalid folder path.")
        return

    indexed = 0
    skipped = 0

    print("\n[INFO] Starting indexing...")
    print(f"[INFO] Directory: {root}\n")

    with connect() as db:

        for current_root, directories, files in os.walk(root):

            # Avoid following directory symlinks
            directories[:] = [
                d for d in directories
                if not (Path(current_root) / d).is_symlink()
            ]

            for filename in files:

                path = Path(current_root) / filename

                try:
                    stat = path.stat()

                    db.execute("""
                        INSERT INTO files
                        (path, name, extension, size, modified)
                        VALUES (?, ?, ?, ?, ?)

                        ON CONFLICT(path) DO UPDATE SET
                            name = excluded.name,
                            extension = excluded.extension,
                            size = excluded.size,
                            modified = excluded.modified
                    """, (
                        str(path),
                        path.name,
                        path.suffix.lower(),
                        stat.st_size,
                        stat.st_mtime
                    ))

                    indexed += 1

                    if indexed % 1000 == 0:
                        print(f"[INDEXING] {indexed} files processed")

                except (PermissionError, OSError):
                    skipped += 1

    print("\n========== INDEX COMPLETE ==========")
    print(f"Indexed/updated : {indexed}")
    print(f"Skipped         : {skipped}")
    print("====================================")


def search_files(query, extension=None, limit=100):

    query = query.strip()

    if not query:
        return []

    sql = """
        SELECT name, path, size, modified
        FROM files
        WHERE LOWER(name) LIKE LOWER(?) ESCAPE '\\'
    """

    escaped_query = (
        query.replace("\\", "\\\\")
             .replace("%", "\\%")
             .replace("_", "\\_")
    )

    parameters = [f"%{escaped_query}%"]

    if extension:

        extension = extension.strip().lower()

        if not extension.startswith("."):
            extension = "." + extension

        sql += " AND LOWER(extension) = ?"
        parameters.append(extension)

    sql += """
        ORDER BY
            CASE
                WHEN LOWER(name) = LOWER(?) THEN 0
                ELSE 1
            END,
            name
        LIMIT ?
    """

    parameters.extend([query, limit])

    with connect() as db:
        return db.execute(sql, parameters).fetchall()



def open_file(path):

    file_path = Path(path)

    if not file_path.exists():
        print("[ERROR] File no longer exists.")
        return

    try:

        if sys.platform == "win32":
            os.startfile(str(file_path))

        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(file_path)])

        else:
            subprocess.Popen(["xdg-open", str(file_path)])

        print("[SUCCESS] Opening file...")

    except (OSError, subprocess.SubprocessError) as error:
        print("[ERROR] Could not open file:", error)



def show_statistics():

    with connect() as db:

        total = db.execute(
            "SELECT COUNT(*) FROM files"
        ).fetchone()[0]

        total_size = db.execute(
            "SELECT COALESCE(SUM(size), 0) FROM files"
        ).fetchone()[0]

    print("\n========== statistics ==========")
    print(f"Indexed files : {total:,}")
    print(f"Total size    : {total_size / (1024 ** 2):.2f} MB")
    print(f"Database      : {DB_PATH}")
    print("================================")


# ==========================================
# SEARCH INTERFACE
# ==========================================

def search_interface():

    query = input("\nEnter filename: ").strip()

    if not query:
        print("[ERROR] Search query cannot be empty.")
        return

    extension = input(
        "Extension (example: pdf, py, txt; empty = all): "
    ).strip()

    extension = extension or None

    results = search_files(query, extension)

    print(f"\n========== RESULTS ({len(results)}) ==========\n")

    if not results:
        print("No matching files found.")
        return

    for index, result in enumerate(results, start=1):

        name, path, size, modified = result

        print(f"[{index}] {name}")
        print(f"     Path: {path}")
        print(f"     Size: {size:,} bytes")
        print("-" * 55)

    choice = input(
        "\nEnter result number to open, or press Enter to return: "
    ).strip()

    if choice.isdigit():

        selected = int(choice)

        if 1 <= selected <= len(results):
            open_file(results[selected - 1][1])
        else:
            print("[ERROR] Invalid result number.")


# ==========================================
# MAIN APPLICATION
# ==========================================

def main():

    initialize_database()

    while True:

        print(f"""

             {APP_NAME} v{VERSION}
       UNIVERSAL DESKTOP SEARCH


1. Index folder
2. Search files
3. Database statistics
4. Exit


""")

        choice = input("Select option: ").strip()

        if choice == "1":

            folder = input(
                "\nEnter folder or drive path: "
            ).strip()

            index_folder(folder)

        elif choice == "2":

            search_interface()

        elif choice == "3":

            show_statistics()

        elif choice == "4":

            print("\nOMNISEARCH shutting down.")
            break

        else:

            print("\n[ERROR] Invalid option.")

if __name__ == "__main__":

    try:
        main()

    except KeyboardInterrupt:
        print("\n\nOMNISEARCH interrupted.")
