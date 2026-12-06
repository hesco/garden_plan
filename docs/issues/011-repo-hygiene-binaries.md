# Repo hygiene: stop tracking .ods, PDF, SQLite; decide on history
Labels: hygiene

Gitignore the generated `.ods`, `.sqlite` and PDF once `garden data import-ods` and `sheet build` exist (until then the workbook is the only copy of the user's data: do not remove it). Gitignore `seed_ingest_example/*.html` and similar caches. Decide whether to rewrite history to drop old binaries (few commits, needs a force-push).
