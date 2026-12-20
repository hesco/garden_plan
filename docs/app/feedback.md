# Offering feedback

[Back to the README](../../README.md)

Open an issue at https://github.com/hesco/garden_plan/issues and pick a template:
- **Something broke**: what you ran, what it printed, and the output of `garden doctor` and `garden --version`.
- **Wrong for my area**: your postal code (or zone and frost dates), the crop, what the plan said, and what you know
  to be right (a seed packet, your Extension service, your own seasons).
- **Works on my platform**: you installed garden; tell us how it went, whether it worked or not. Paste what
  `garden doctor --report` prints, pick how it went, and press Create; the form's top shows the commands from `git
  clone` to the report. Anything more, such as a trouble you hit, goes in an issue of its own (Something broke, or
  Ticket). Early adopters' reports are how we can say where garden runs (#240, #269, #275).
- **Ticket**: an idea, or anything else: a user story, steps to reproduce, and how you'd check it's done.

**Vote for what matters to you.** A 👍 on an issue is a vote; the
[open issues, most voted first](https://github.com/hesco/garden_plan/issues?q=is%3Aissue%20is%3Aopen%20sort%3Areactions-%2B1-desc)
shows what growers want most, and helps decide what comes next.

When you report a planting that's wrong for your area, the most useful thing is what you know to be right and where it
comes from, since garden marks every value as researched, estimated or yours (see [principles](../dev/principles.md)).

## Trying the fix before it's merged

When a fix for your report is ready, its pull request links to your issue and has a "How to test this PR" section: the
commands to run, with what each should print. You can try it before it's merged, without touching your own garden.
This needs a git checkout of garden (`git clone https://github.com/hesco/garden_plan`, then garden run from there; an
installed garden can't try pull requests):

```
garden dev try 123          # 123: the pull request's number. Sets up a throwaway copy and opens its shell
#   ...
#   ok 1 - `which garden` found expect path: .../venv/bin/garden      <- this shell runs the fix's code
(try #123) $ garden ...      # the recipe's commands, in the try shell
(try #123) $ exit            # back to your own shell; your garden was never touched
garden dev try 123          # later: back into the same copy, where you left off (no setup)
garden dev try --clean      # when you're done with it: remove the throwaway copy
```

Then say on the pull request what you saw: that it works, or which step printed something else (paste it). If the
pull request gets new commits after you've tried it, `garden dev try 123` says so: `garden dev try 123 --new` gets the
current code. See [`garden dev`](Usage.garden.dev.md).
