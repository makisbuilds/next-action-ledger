# Changelog

## Unreleased

- Correct action titles and clear owners without creating replacement actions.
- Report duplicate active actions clearly and show the database path on initialization.
- Keep reads non-writing, serialize initialization with the write transaction, and decline unknown schema versions without changing the database.
- Keep the existing SQLite format and avoid adding deletion, import/export, or audit-history commands.
