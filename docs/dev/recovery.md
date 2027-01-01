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

## A stacked PR merged into a branch that had already merged

**What you see:** a PR shows "merged", but its work isn't on the client branch. On GitHub, its line reads `merged
commits into issue-483-window-geometry`, a ticket branch, not `desktop_client`. The next PR in the stack still says
`wants to merge … into issue-479-bulk-actions`, and lists far more commits than its own.

**Why:** a stacked PR takes the branch below it as its base. When the PR below merges, GitHub retargets the one above
to the client branch only if the merged branch is deleted, and this repository keeps merged branches. So the PR above
still points at the old ticket branch, and merging it puts its work there, where nothing will merge it again. #486
did this on 2027-01-01, after #485 had merged `issue-483-window-geometry` into `desktop_client`.

**Recover:** first see what never reached the client branch:

```
git fetch origin
```

```
git log --oneline origin/desktop_client..origin/issue-479-bulk-actions
```

If it lists the stranded work, open a new PR from the same ticket branch into the client branch. #571 is the one for
#486. Then point the next PR in the stack at the client branch. Use the **Edit** button beside its title, or:

```
gh api -X PATCH repos/hesco/garden_plan/pulls/488 -f base=desktop_client
```

**Clean up:** once the new PR merges, the `git log` above lists nothing. Close nothing else: the stranded merge on the
old ticket branch does no harm there.

**Avoid it:**

- Before merging a stacked PR, read its base on its page. After the PR below has merged, the base should be the
  client branch. If it isn't, change it with **Edit** first.
- Or turn on **Settings → General → Automatically delete head branches**, so GitHub retargets stacked PRs itself
  when the PR below merges.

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

