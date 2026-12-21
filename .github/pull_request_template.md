Closes #<!-- issue number -->

## What changes
<!-- What a user notices, then how the code does it. Say if this PR is stacked on another ("Merge #NN first"). -->

## Questions on Design
<!-- Decisions this PR needs from the maintainer, one checkbox each; delete the section when there are none.
     Usually they live on the linked issue: then write "See #NN" here. While a box is unchecked the PR waits
     on the maintainer; the answer goes in a comment, and the box is checked with a link to it. -->
- [ ] **Q1.** …

<!-- how-to-test: start -->
## How to test this PR

**0. How to reproduce the issue** (in your own shell, on master, without this PR):
<!-- The issue's Steps to reproduce as commands, one per block, each followed by what goes wrong today ("Expect:").
     For new work, the commands that show it's missing. A step that merges, rebases or resets works on a throwaway
     branch, never on master or a client branch (#447). -->
```
garden …
```

Expect (what goes wrong today):

> `what happens today`

**1. Set up** (in your own shell, not a try shell):

Any branch will do, so stay on the one you're on: the try takes this PR's code from the PR, and only `garden dev try`
itself from here (docs/app/Usage.garden.dev.md, What a try takes from where).

```
cd ~/sandbox/garden_plan && git pull
```

Set up, then open the try shell (add `--empty` for a new, empty garden instead of the 2027 fixture):

```
garden dev try NN
```
`garden dev try` sets up, then opens the try shell: your prompt starts `(try #NN)`, and its first line says
``ok 1 - `which garden` found expect path: …/venv/bin/garden``, this PR's code. You start in the try garden. `garden`
runs this PR's code, and `../code` is the PR's checkout (tests run from there). Your own `~/sandbox/garden_plan`, its
venv and your default garden are not touched. `exit` takes you back; `garden dev try NN` again re-enters the
same try without setup.

**2. Check**

<!-- Code the maintainer reads before running it, so make it easy to read (the maintainer, 2026-12-12):
     - One check per block: a bold line saying what it checks (the acceptance test it covers), then a code block.
     - One command per line, one thought per line: no `;` or `&&` chains. A long command or pipe continues on
       indented lines with `\`, one option or one pipe stage per line.
     - No comments in a code block, and one command per block: what a command is for goes in a line of text just
       above its block, so a block is only what to copy (@hesco, 2026-12-20).
     - The code block holds only what to copy. The output to expect goes on the page right under it ("Expect:",
       then quoted lines of inline code, `> `line`<br>`: GitHub puts a copy button on every code block, and
       expected output is for reading, not copying), from a real run, not in the copied block as comments.
     - Mark any step that could not be run where the PR was written (no network, no LibreOffice) and why. -->
**Acceptance test 1: what it checks**
```sh
garden … \
    --option value \
    | tail -1
```

Expect:

> `the output to expect`<br>
> `one line each`

**Automated** (from `../code`):
```
prove -v tests/acceptance/NNNN_<topic>.t
```

```
python3 -m unittest tests.unit.test_…
```

Expect:

> `Result: PASS`<br>
> `OK`

**3. Clean up:**

Leave the try shell; you're back in your own shell:

```
exit
```

Remove this checkout's try folders, their worktrees and try-* branches:

```
garden dev try --clean
```
Something went wrong along the way? The way back is in `docs/dev/recovery.md`; tell us, and it's added there.
<!-- how-to-test: end -->

## Tests
<!-- tests/acceptance/NNNN_<topic>.t: the ticket's acceptance tests, one TAP line per checkbox (.claude/CLAUDE.md, "Acceptance
     tests live in the code"); then new and changed unit tests; "full suite OK". Rule 2: the before/after comparison,
     if the report or sheet changed. -->
- Acceptance: `tests/acceptance/NNNN_<topic>.t` (`prove -v tests/acceptance/NNNN_<topic>.t`)
- Unit: …
