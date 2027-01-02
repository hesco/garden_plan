# Snapshots, not files: how garden remembers your plan

garden doesn't save your plan into a file you have to find again.
It keeps your plan for you as you work, and it keeps **snapshots** of it: your plan as it was at a moment, to go back to whenever you like.

## Your plan is kept as you work

Every change you make, a planting added, bags resized, a journal entry, is kept the moment you make it.
There's no Save to forget. If the power goes out, your plan is still there when you come back.

## A snapshot is a picture of your plan

Think of a photo album for your garden plan.

- Each **snapshot** is one photo: your whole plan, just as it was at that moment.
- The photos go into the album in order, newest first, each with its date and a few words about what changed.
- Nobody takes photos out of the album. New ones are only ever added.

That album is your plan's **history**. The **History** page in the window shows it (Alt-G H).

## When a snapshot is taken

- **When you ask**: press **Ctrl-S**, or choose **File → Save snapshot** (Alt-F S).
  If nothing has changed since the last snapshot, garden says so and takes none.
- **With a note**: on the History page, write a few words, such as "before the fall plan", and choose **Keep a snapshot now**.
  With a note, a snapshot is always taken, changed or not, so the note marks that moment.
- **When garden closes** after a change, unless you already took one.
- **Before anything big**: removing plantings from the plan, or going back to an older snapshot.
- **Every few changes or minutes**, if you chose that when you set garden up (`history.snapshot = periodic` in garden.toml).

## Going back

On the **History** page, find the snapshot you want, by its date and what changed, and choose **Restore**.
Your plan becomes just what it was then.

Going back never loses anything:

- First, garden takes a snapshot of your plan as it is now.
- Then it brings the old one back.
- The plan you brought back becomes a new snapshot too.

So if you change your mind, the plan you had a minute ago is right there in the album. Restore it, and you're back.

That makes it safe to try things:

1. Take a snapshot with a note: "before trying more tomatoes".
2. Change whatever you like.
3. Don't like it? Restore the snapshot with your note.

## Save snapshot as: a copy under a new name

**Ctrl-Shift-S**, or **File → Save snapshot as** (Alt-F A), copies the garden you're looking at, plan and all, into a new garden with a name you choose. The new one opens, and it becomes your default.
The old garden stays as it was, with its own album.

## For the curious: it's git

The album is a **git** repository. Git is the tool programmers use to keep every version of their work.
garden writes it for you: you don't need git installed, or any git skills.

Each garden keeps its own, in its data folder: `local/history.git`.
Git itself can read it, if you'd like to look:

```
git --git-dir DATA/local/history.git log -p
```

On the command line, `garden history` lists the snapshots, and `garden history restore DATE|ID` brings one back ([its page](Usage.garden.history.md)).

If garden can't keep snapshots (it needs the `dulwich` library: on Debian, `apt install python3-dulwich`), it says so once, and your plan is still kept as you work.
