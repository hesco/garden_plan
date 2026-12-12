# Acceptance tests (TAP, bash)

Tests of the `garden` command as a user runs it, written in bash and reporting TAP. They run the real command in a
throwaway HOME, never your own garden:

```
. .venv/bin/activate
prove tests/acceptance/            # summary; add -v to see each test
bash tests/acceptance/0214_site_reanchor.t   # raw TAP
```

`prove` comes with Perl (Debian: already installed). `GARDEN=/path/to/garden` picks another build. Tests needing the
postal-code tables are skipped until `garden site build` has been run.

A test marked `# TODO #NN` describes behavior issue #NN has not built yet: it prints `not ok`, but `prove` still
passes. The issue is done when its TODO markers are gone and the tests pass. Helpers: `tap.sh` (plan, ok, is, like,
unlike, skip, diag; set `TODO=` before a test).

## One file per ticket

`NNNN_<topic>.t` (the ticket's number, padded with zeros to four digits, so `ls` and `prove` run them in ticket
order: #199) holds ticket #NN's **Anticipated acceptance tests**, one TAP line per checkbox, worded as the box is.
The PR that builds or fixes #NN adds it, and the PR's test recipe runs the same commands by hand (.claude/CLAUDE.md,
"Acceptance tests live in the code"). Something not built yet: write the test with `TODO="#NN …"`. Something that
can't run here (network, LibreOffice): `skip "reason"`. Something only a person can check (a PDF page, a calendar app):
a comment naming it. Start from `0214_site_reanchor.t`: the throwaway HOME, `g()`, and `plan N`.
