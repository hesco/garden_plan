# Handoff

Trimmed when it moved here (#175, 2026-12-11). Its dated updates from 2026-12-06 and 12-07 described branches long
merged; they are in this file's git history (`git log --follow -p .claude/HANDOFF.md`) and summarized in
[docs/dev/development_history.md](../docs/dev/development_history.md).

**Where things stand** is the roadmap, [#81](https://github.com/hesco/garden_plan/issues/81): what's next, the merge
queue, and every decision waiting on the maintainer. **How to work** is [the project guide](CLAUDE.md).

What a new session also needs:
- The maintainer reviews, merges, tags and pushes; Claude writes branches and PRs, each with a test recipe (`garden dev
  recipe`) and its ticket's `tests/acceptance/NNNN_<topic>.t`.
- Run the suites with `PYTHONUNBUFFERED` unset, as the maintainer's machine and Jenkins do: with it set, stdout and
  stderr can't come out of order, so a bug like #195's test 39 hides.
- Tests that use git hide `XDG_CONFIG_HOME` and `GIT_CONFIG_GLOBAL` as well as `HOME`, so the maintainer's identity
  never leaks in (#168).
- No tracked file outside the project's history names the maintainer's town (#169); the example site is Lawrence, KS
  (66044).
