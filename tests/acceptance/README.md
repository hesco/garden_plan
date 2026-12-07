# Acceptance tests (TAP, bash)

Tests of the `garden` command as a user runs it, written in bash and reporting TAP. They run the real command in a
throwaway HOME, never your own garden:

```
. .venv/bin/activate
prove tests/acceptance/            # summary; add -v to see each test
bash tests/acceptance/site_reanchor.t   # raw TAP
```

`prove` comes with Perl (Debian: already installed). `GARDEN=/path/to/garden` picks another build. Tests needing the
postal-code tables are skipped until `garden site build` has been run.

A test marked `# TODO #NN` describes behaviour issue #NN has not built yet: it prints `not ok`, but `prove` still
passes. The issue is done when its TODO markers are gone and the tests pass. Helpers: `tap.sh` (plan, ok, is, like,
unlike, skip, diag; set `TODO=` before a test).
