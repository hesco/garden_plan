# Recovery: getting back on your feet, and cleaning up

When something goes wrong while you test a PR or work in your checkout, the way back is written here, one entry per
stumble, as it happens (#447; @hesco, in chat, 2026-12-20 20:41: "the recipe for recovery from the stumbles I discover
along the way, are documented along the way, providing guidance for recovery and cleanup").

Each entry: **what you see**, **why**, **recover**, **clean up**, **avoid it**.

## The client branches are never changed by hand or by a recipe

`master`, `cli_client`, `desktop_client` and `phone_client` change only by a merged pull request on GitHub. In your
checkout they only ever move forward to match `origin`. Anything else, such as trying a merge or checking out a PR's
work, happens on a throwaway branch of its own, deleted when you're done:

```
cd ~/sandbox/garden_plan && git checkout cli_client && git pull origin cli_client --tags

git checkout -b try-a-merge-throw-me-away

git merge origin/master

git merge --abort

git checkout cli_client

git branch -D try-a-merge-throw-me-away
```

To see that a client branch is as GitHub has it:

```
git fetch origin

git status
```

Expect `Your branch is up to date with 'origin/cli_client'` and `nothing to commit, working tree clean`.

---

## A merge stopped with conflicts on a client branch

**What you see:** `CONFLICT (content): Merge conflict in …`, then `Automatic merge failed; fix conflicts and then
commit the result.`, while `git branch` shows you on `cli_client` (or another client branch).

**Why:** a merge was run on the client branch itself, as #423's recipe once said (`git merge origin/master`).

**Recover:** if you haven't committed the merge:

```
git merge --abort
```

If you did commit it (or don't know), first see whether anything is yours alone:

```
git log --oneline origin/cli_client..cli_client
```

Nothing listed, or only the merge: put the branch back to GitHub's. This throws away what's listed, so read it first:

```
git reset --hard origin/cli_client
```

**Clean up:** `git status` should say `nothing to commit, working tree clean`.

**Avoid it:** try a merge on a throwaway branch (above). The merge itself arrives as its own PR (#423 is one).

## A stash during a merge lost the merge

**What you see:** after `git stash` and `git stash pop` in the middle of resolving conflicts, `git commit` makes an
ordinary commit, not a merge, and `git log --graph` shows one parent.

**Why:** `git stash` records the files but not that a merge was under way (`MERGE_HEAD`), so popping brings back the
resolutions without the merge.

**Recover:** on a throwaway branch, start the merge again and bring back your resolved files from the stash:

```
git reset --hard HEAD~1

git merge origin/master

git checkout stash@{0} -- PATH-YOU-RESOLVED

git add PATH-YOU-RESOLVED

git commit
```

**Clean up:** `git stash drop` once the merge commit is right.

**Avoid it:** don't stash during a merge. Finish it (`git add`, `git commit`) or abort it (`git merge --abort`).

## A pull rebased your branch instead of merging it

**What you see:** `git pull` printed `Successfully rebased and updated`, and `git log` shows your commits replayed
on top with new ids.

**Why:** your git is set to rebase on pull (`pull.rebase = true`). On a client branch with nothing of your own, it's
harmless. On a branch that has commits of its own already pushed, the ids change.

**Recover:** the branch before the pull is in the reflog:

```
git reflog -5

git reset --hard ORIG_HEAD
```

**Clean up:** `git status` and `git log --oneline -5` should match what you had.

**Avoid it:** client branches have nothing of your own, so they only fast-forward. For a branch with your own work,
`git pull --no-rebase` merges instead.

## A try shell can't sign in to GitHub

**What you see:** in a `garden dev try N` shell, a step that needs GitHub (`garden dev recipe`, `gh`) says you need
to sign in, though you're signed in in your own shell.

**Why:** a try has its own HOME, so `gh` there doesn't see your sign-in (#317).

**Recover:** inside the try, point `gh` at your own configuration for this shell only:

```
export GH_CONFIG_DIR="$GARDEN_TRY_REAL_HOME/.config/gh"
```

**Clean up:** nothing: `exit` leaves the try, and the variable with it.

**Avoid it:** #424 keeps a `GH_CONFIG_DIR` you export yourself; `garden dev gh-auth` hands the sign-in to tries.

## A try left behind

**What you see:** `garden dev try N` re-enters an old try with yesterday's code, or `git branch` lists `try-*`
branches you don't use.

**Why:** a try is kept on purpose, so you can come back to it, until you clean it (#412).

**Recover / clean up:** from your own shell, not inside a try:

```
garden dev try --clean
```

**Avoid it:** `--clean` when you're done with a PR, not between sessions.

## A branch a recipe made is still there

**What you see:** `git branch` lists a branch like `check-merge` or `pull423-throw-me-away`. Or a recipe stops on one
of these:

```
fatal: a branch named 'check-merge' already exists
```

```
error: cannot delete branch 'check-merge' used by worktree at '/tmp/garden-try-423-…/code'
```

```
Your branch is behind 'origin/merge-master-into-cli_client' by 5 commits, and can be fast-forwarded.
```

**Why:** every try's `code` folder is a git worktree of your own checkout, and all worktrees share one set of branches.
A branch a recipe made in one try is still there in the next, and in your checkout, at the commit it was made from.
`garden dev try --clean` removes the try folders, not the branches they made. A branch checked out in another try
can't be deleted until that try is cleaned. (#423, 2026-12-20.)

**Recover / clean up:** `garden dev try --clean` first, if another try holds the branch. Then, from the try or your
checkout, step off the branch, since git won't delete the branch you're on:

```
git checkout --detach
```

```
git branch -D check-merge
```

**Avoid it:** a recipe checks against `origin/…` branches directly and makes no branch of its own. When it must make
one, it ends by deleting it.

## A client branch won't check out in a try

**What you see**, in a try shell:

```
fatal: 'cli_client' is already used by worktree at '~/sandbox/garden_plan'
```

**Why:** a try's `code` folder is a worktree of your checkout, and git lets a branch be checked out in only one
worktree at a time. `cli_client` is checked out in your own checkout, so the try can't have it too. Nothing changed.
(#423, 2026-12-20.)

**Recover:** none needed. Steps that check out a client branch belong in your own shell, in your checkout: a recipe's
step 0 says so. In a try, read the branch where it is instead: `origin/cli_client`.

**Avoid it:** each recipe step says which shell it runs in, your own or the try's.

## A check says "not a git repository"

**What you see**, in a try shell:

```
fatal: not a git repository (or any parent up to mount point /)
```

**Why:** the try shell starts in its `garden` folder, the try's garden, which isn't a git repository. Checks that read
git, and the tests, run from `../code`, the pull request's checkout. (#417, 2026-12-20.)

**Recover:** `cd ../code`, then run the check again.

**Avoid it:** a recipe says "From `../code`" above each check that needs it, and starts that check's block with the
`cd`.

## `~` in a try shell is the try's home

**What you see**, in a try shell, after `mkdir -p ~/feed444` worked:

```
FileNotFoundError: [Errno 2] No such file or directory: '/home/you/feed444/card.png'
```

**Why:** a try shell sets `HOME` to a folder of its own, so `~` and `$HOME` there mean the try's home, under
`/tmp/garden-try-N-…/`, not yours. A step that spells out `/home/$USER/…` reaches past it to your real home, where the
folder `~/…` made doesn't exist. Nothing was written to your home. (#446, 2026-12-21.)

**Recover:** use `"$HOME/…"` in every step of the recipe, then run them again from the first.

**Clean up:** nothing; `garden dev try --clean` removes the try's home with everything in it.

**Avoid it:** a recipe writes paths as `"$HOME/…"`, never `/home/…` or `$USER`, and a script is given its path as an
argument rather than building one.

## The phone finds the APK's file server

**What you see**, on the desktop, in the window that shares the APK:

```
192.168.1.201 - - [21/Dec/2026 01:38:41] "GET /api/v1/garden HTTP/1.1" 404 -
```

On the phone, Sync finds no garden.

**Why:** the phone looks for garden on its sync port, 8000 unless Configuration says otherwise. A file server left
running on 8000 to share the APK answers first, but it only serves files, so every question about a garden gets a 404.
(#401, 2026-12-21.)

**Recover:** stop the file server with Ctrl-C. Then start what should answer on 8000 (the stand-in
`phone/tools/garden_identity_stub.py`, later `garden server run`), and tap **Look again** on the phone.

**Avoid it:** share the APK on another port: `python3 -m http.server 8080 --directory ~/apk_share`.

## The phone's app tests are skipped

**What you see**, from `phone/` in a try shell:

```
22 passed, 1 skipped in 2.62s
```

where the recipe expects many more passed.

**Why:** `tests/test_app.py` drives the app's window through Toga's test backend, and skips itself whole when Toga
can't be imported. A try's venv has garden's own dependencies, not Toga's. (#401, 2026-12-21.)

**Recover:** install Toga and its test backend into the try's venv, then run the tests again, with `-rs` to name any
skip's reason:

```
python3 -m pip install "toga-core~=0.6.0" "toga-dummy~=0.6.0"
```

```
TOGA_BACKEND=toga_dummy python3 -m pytest -q -rs tests
```

**Clean up:** nothing; `garden dev try --clean` removes the venv with them.

**Avoid it:** a phone recipe installs them before its tests, and expects the count from GitHub's run of the same
branch.

## A stacked pull request still points at a merged branch

**What you see:** the pull request under it is merged, but this one's page still says it merges into that branch
(`issue-390-discovery`), not the client branch. Merged as it is, it lands on the old branch, and the client branch
never gets it.

**Why:** GitHub moves a stacked pull request down to the next branch only when the branch under it is deleted after
merging. A branch kept after its merge keeps its stacked pull requests pointing at it. (#404, 2026-12-21.)

**Recover:** before merging, change the base: "Edit" beside the title on the pull request's page, then choose the
client branch. Check that GitHub still says it merges cleanly.

**Avoid it:** delete a pull request's branch when you merge it ("Delete branch" on the merged page), or let Claude
retarget the pull requests stacked on it.

## A recipe's checks run in another pull request's try

**What you see:** fewer tests than the recipe expects, or older output, and the prompt names another pull request:
`(try #420)` while testing #424.

**Why:** each try holds one pull request's code, and a try shell stays open until you leave it. Commands typed there
test that pull request, whichever recipe they came from. (#424, 2026-12-21.)

**Recover:** leave the try with `exit`, then open the right one with `garden dev try N`, and run the check again.

**Avoid it:** before a recipe's checks, look at the prompt: `(try #N)` should name the pull request you're testing.
A recipe gives the number of tests to expect, so a wrong try shows at once.

## An export pointed gh at no sign-in

**What you see:** after an `export GH_CONFIG_DIR="$GARDEN_TRY_REAL_HOME/.config/gh"` in your own shell, `gh` says
you're not signed in, and so does garden ("GitHub needs a sign-in").

**Why:** `GARDEN_TRY_REAL_HOME` is set only in a try shell. In your own shell it's empty, so the line pointed `gh` at
`/.config/gh`, where there's no sign-in. Nothing was deleted: your sign-in is still in `~/.config/gh`, and only that
shell is affected. (#424, 2026-12-21.)

**Recover:** in that shell:

```
unset GH_CONFIG_DIR
```

Then `gh auth status` shows your sign-in again. Closing the terminal does the same.

**Avoid it:** a recipe writes the line so it refuses outside a try shell:
`export GH_CONFIG_DIR="${GARDEN_TRY_REAL_HOME:?not in a try shell}/.config/gh"`.

## The phone's adb connection drops when you touch the phone

**What you see:** `adb devices` lists nothing, or the emulator acceptance script stops after a few tests, each time
the phone's cable moves.

**Why:** a USB connection resets when the cable or port moves, and Android forgets the debugging session.

**Recover:** connect over Wi-Fi instead of USB: wireless debugging, in `docs/dev/phone_client.md` on `phone_client`.

**Clean up:** `adb disconnect` when you're done.

**Avoid it:** run long acceptance runs over wireless debugging, the phone on its charger.

## A check prints nothing where it should say something

**What you see:** a check like this one prints nothing:

```
git merge-base --is-ancestor origin/master HEAD && echo "master is in"
```

**Why:** `git merge-base --is-ancestor A B` succeeds when commit A is in B's history: here, when every commit on
`origin/master` is already in the branch you're on. When it isn't, the command fails quietly, and `&&` skips the
`echo`. For #423 (2026-12-20), master had moved on: #420 was merged into master after #423 was made.

**Recover:** tell us. The PR's own branch gets master merged in again (never `cli_client` itself). Then fetch both and
check again, with no branch of your own:

```
git fetch origin master merge-master-into-cli_client
```

```
git merge-base --is-ancestor origin/master origin/merge-master-into-cli_client && echo "master is in" || echo "NOT in"
```

**Avoid it:** end a check with `|| echo "NOT …"`, so a failure says so.

