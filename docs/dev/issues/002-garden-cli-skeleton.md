# Add the `garden` command: argparse targets, pyproject entry point, thin wrappers
Labels: cli

Implement the interface in Usage.md: `garden ( init | config | data | seed | crops | plant | sheet | report | images | save | doctor )`.

- argparse subparsers, one module per target; `pyproject.toml` entry point (`pip install -e .`).
- Global switches `--data-dir`, `--dry-run`, `--yes`, `--verbose/--quiet`, `--no-color`; exit codes 0-4.
- Destructive commands default to dry run and write a timestamped backup under `data/local/backup/`.
- Keep the existing script names as thin wrappers for a release or two.
- `garden doctor`: dependencies (LibreOffice, UNO, Playwright), schema version, data checks.
Open: name of the `plan` target is `sheet` to avoid confusion with `plant`.
