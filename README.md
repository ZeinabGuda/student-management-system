# Student Manager (CLI)

A lightweight Python command-line application for managing a list of student names with local JSON persistence, input sanitization, atomic file writes, and automatic backup when a data file is corrupt.

## Features
- Interactive CLI menu to list, add, update, remove, and search student names.
- Input sanitization (`sanitize_students`) to strip whitespace, skip non-string/empty entries, and prevent case-insensitive duplicates.
- Atomic JSON writes (`_atomic_write_text`) using a temporary file in the same directory, `fsync`, and `os.replace`.
- Timestamped backup (`.corrupt-<UTC>.bak`) and repair flow when `students.json` is invalid or unreadable.
- Console and file logging (`student_manager.log`) with fallback to console-only logging if file creation fails.

## Scope & Limitations
- Uses local JSON storage only (no database, authentication, or multi-process file locking).
- Stores student names only (no IDs, grades, or attendance records).
- Automated unit test files are not currently included in the repository; behavior is verified manually through CLI runs and edge-case checks.

## How to Run
```bash
python student_manager.py
```
## Screenshot
![Student Manager CLI Demo](images/demo.png)