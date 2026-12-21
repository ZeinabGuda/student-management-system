from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import tempfile

DEFAULT_STUDENTS = ["Ahmed", "Mona", "Ali"]
logger = logging.getLogger("student_manager")


class StorageError(Exception):
    """Raised when saving or backing up data fails."""


def configure_logging(
    log_file: Path = Path("student_manager.log"),
    console_level: int = logging.WARNING,
) -> bool:
    """Set up console and file logging; return True if file logging works."""
    if logger.handlers:
        return any(type(h) is logging.FileHandler for h in logger.handlers)

    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")

    console = logging.StreamHandler()
    console.setLevel(console_level)
    console.setFormatter(fmt)
    logger.addHandler(console)

    try:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_h = logging.FileHandler(log_file, encoding="utf-8")
        file_h.setLevel(logging.INFO)
        file_h.setFormatter(fmt)
        logger.addHandler(file_h)
        return True
    except OSError as exc:
        console.setLevel(logging.INFO)
        logger.warning("Log file unavailable (%s); using console.", exc)
        return False


def sanitize_students(raw_items: object) -> tuple[list[str], dict[str, int]]:
    """Clean student names and count skipped items."""
    if not isinstance(raw_items, list):
        raise ValueError("Student data must be a JSON list.")

    cleaned: list[str] = []
    seen: set[str] = set()
    skipped = {"non_string": 0, "empty": 0, "duplicate": 0}

    for item in raw_items:
        if not isinstance(item, str):
            skipped["non_string"] += 1
            continue
        name = item.strip()
        if not name:
            skipped["empty"] += 1
            continue
        key = name.casefold()
        if key in seen:
            skipped["duplicate"] += 1
            continue
        seen.add(key)
        cleaned.append(name)

    return cleaned, skipped


def _atomic_write_text(target_file: Path, content: str) -> None:
    """Write text atomically via a temporary file."""
    parent = target_file.parent.resolve()
    parent.mkdir(parents=True, exist_ok=True)

    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=parent,
            prefix=f".{target_file.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)
            tmp.write(content)
            tmp.flush()
            os.fsync(tmp.fileno())

        os.replace(tmp_path, target_file)
        tmp_path = None
    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                logger.warning("Failed to remove temp file %s.", tmp_path)


def save_students(
    students: list[str],
    data_file: Path = Path("students.json"),
    atomic: bool = True,
) -> None:
    """Save students to JSON; raise StorageError on failure."""
    cleaned, skipped = sanitize_students(students)
    if any(skipped.values()):
        logger.info("Skipped entries: %s", skipped)

    payload = json.dumps(cleaned, indent=2, ensure_ascii=False)
    try:
        if atomic:
            _atomic_write_text(data_file, payload)
        else:
            data_file.parent.mkdir(parents=True, exist_ok=True)
            data_file.write_text(payload, encoding="utf-8")
        logger.info("Saved %d student(s) to %s.", len(cleaned), data_file)
    except OSError as exc:
        logger.error("Save failed for %s: %s", data_file, exc)
        raise StorageError(f"Could not save to {data_file}.") from exc


def _backup_corrupt_file(data_file: Path) -> Path:
    """Move a corrupt file to a timestamped backup."""
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = data_file.with_name(f"{data_file.name}.corrupt-{ts}.bak")
    counter = 1
    while backup.exists():
        backup = data_file.with_name(
            f"{data_file.name}.corrupt-{ts}-{counter}.bak"
        )
        counter += 1

    try:
        os.replace(data_file, backup)
        logger.warning("Backed up %s to %s.", data_file, backup)
        return backup
    except OSError as exc:
        logger.error("Backup failed for %s: %s", data_file, exc)
        raise StorageError(f"Could not back up {data_file}.") from exc


def load_students(
    data_file: Path = Path("students.json"),
    atomic: bool = True,
) -> list[str]:
    """Load students from JSON; back up and repair corrupt files."""
    if not data_file.exists():
        logger.info("Missing %s; creating defaults.", data_file)
        defaults = DEFAULT_STUDENTS.copy()
        try:
            save_students(defaults, data_file, atomic=atomic)
        except StorageError:
            logger.warning("Could not create %s.", data_file)
        return defaults

    try:
        raw = data_file.read_text(encoding="utf-8")
        students, skipped = sanitize_students(json.loads(raw))
        if any(skipped.values()):
            logger.warning("Cleaned %s (%s); rewriting.", data_file, skipped)
            save_students(students, data_file, atomic=atomic)
        return students
    except (json.JSONDecodeError, ValueError, OSError) as exc:
        logger.warning("Corrupt %s (%s); backing up.", data_file, exc)
        defaults = DEFAULT_STUDENTS.copy()
        try:
            _backup_corrupt_file(data_file)
        except StorageError:
            logger.error("Backup failed; keeping original %s.", data_file)
            return defaults

        try:
            save_students(defaults, data_file, atomic=atomic)
        except StorageError:
            logger.warning("Repair failed; using in-memory defaults.")
        return defaults


def find_student_index(students: list[str], name: str) -> int:
    """Return case-insensitive index, or -1 if not found."""
    target = name.strip().casefold()
    if not target:
        return -1
    for index, student in enumerate(students):
        if student.casefold() == target:
            return index
    return -1


def show_students(students: list[str]) -> None:
    if not students:
        print("No students on the list yet.")
        return

    print("\n--- Students ---")
    for index, student in enumerate(students, start=1):
        print(f"{index}. {student}")


def add_student(
    students: list[str],
    data_file: Path = Path("students.json"),
) -> bool:
    name = input("Student name to add: ").strip()
    if not name:
        print("Please enter a valid student name.")
        return False
    if find_student_index(students, name) != -1:
        print("That student is already on the list.")
        return False

    updated = [*students, name]
    try:
        save_students(updated, data_file)
    except StorageError:
        print("Could not save. Please try again.")
        return False

    students[:] = updated
    print(f"Added {name}.")
    show_students(students)
    return True


def remove_student(
    students: list[str],
    data_file: Path = Path("students.json"),
) -> bool:
    name = input("Student name to remove: ").strip()
    if not name:
        print("Please enter a valid student name.")
        return False

    index = find_student_index(students, name)
    if index == -1:
        print("No matching student was found.")
        return False

    updated = students.copy()
    removed = updated.pop(index)
    try:
        save_students(updated, data_file)
    except StorageError:
        print("Could not save. Please try again.")
        return False

    students[:] = updated
    print(f"Removed {removed}.")
    show_students(students)
    return True


def search_student(students: list[str]) -> None:
    name = input("Student name to search for: ").strip()
    if not name:
        print("Please enter a valid student name.")
        return

    index = find_student_index(students, name)
    if index == -1:
        print("No matching student was found.")
    else:
        print(f"Found: {students[index]}")


def update_student(
    students: list[str],
    data_file: Path = Path("students.json"),
) -> bool:
    old_name = input("Current student name: ").strip()
    if not old_name:
        print("Please enter a valid current name.")
        return False

    index = find_student_index(students, old_name)
    if index == -1:
        print("No matching student was found.")
        return False

    new_name = input("New student name: ").strip()
    if not new_name:
        print("Please enter a valid new name.")
        return False

    dup = find_student_index(students, new_name)
    if dup != -1 and dup != index:
        print("Another student already has that name.")
        return False

    updated = students.copy()
    updated[index] = new_name
    try:
        save_students(updated, data_file)
    except StorageError:
        print("Could not save. Please try again.")
        return False

    students[:] = updated
    print(f"Updated to {new_name}.")
    show_students(students)
    return True


def main() -> None:
    configure_logging()
    students = load_students()

    while True:
        print("\n1 - Show students")
        print("2 - Add student")
        print("3 - Remove student")
        print("4 - Search student")
        print("5 - Update student")
        print("6 - Exit")

        choice = input("Choose an option (1-6): ").strip()

        if choice == "1":
            show_students(students)
        elif choice == "2":
            add_student(students)
        elif choice == "3":
            remove_student(students)
        elif choice == "4":
            search_student(students)
        elif choice == "5":
            update_student(students)
        elif choice == "6":
            print("Goodbye.")
            break
        else:
            print("Invalid option. Choose 1 to 6.")


if __name__ == "__main__":
    main()