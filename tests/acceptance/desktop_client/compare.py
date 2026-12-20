"""Compare a page's screenshot with its approved baseline (#334): prints "same", "recorded" or "differs N%".

    python3 compare.py BASELINE.png NEW.png DIFF.png
"""
import os
import shutil
import sys

from PIL import Image, ImageChops

# a page may differ by this share of its pixels (anti-aliasing) and still count as the same
TOLERANCE = 0.001


def compare(baseline_path, new_path, diff_path):
    # A picture of differences belongs to the run that made it: an earlier run's must not outlive a match.
    if os.path.exists(diff_path):
        os.remove(diff_path)

    if not os.path.exists(baseline_path):
        shutil.copyfile(new_path, baseline_path)
        return "recorded"

    baseline = Image.open(baseline_path).convert("RGB")
    new = Image.open(new_path).convert("RGB")
    if baseline.size != new.size:
        side_by_side(baseline, new).save(diff_path)
        return "differs in size: %dx%d, was %dx%d" % (new.size + baseline.size)

    difference = ImageChops.difference(baseline, new)
    changed = sum(1 for pixel in difference.getdata() if pixel != (0, 0, 0))
    share = changed / (new.size[0] * new.size[1])
    if share <= TOLERANCE:
        return "same"

    highlighted(new, difference).save(diff_path)
    return "differs: %.2f%% of its pixels" % (share * 100)


def highlighted(new, difference):
    """The new picture, faded, with the changed pixels in vermillion (Okabe-Ito), to see what moved."""
    faded = Image.blend(new, Image.new("RGB", new.size, "white"), 0.6)
    mask = difference.convert("L").point(lambda value: 255 if value else 0)
    faded.paste(Image.new("RGB", new.size, (213, 94, 0)), mask=mask)
    return faded


def side_by_side(baseline, new):
    width = baseline.size[0] + new.size[0]
    height = max(baseline.size[1], new.size[1])
    both = Image.new("RGB", (width, height), "white")
    both.paste(baseline, (0, 0))
    both.paste(new, (baseline.size[0], 0))
    return both


if __name__ == "__main__":
    print(compare(*sys.argv[1:4]))

# compare.py: a page's screenshot against its baseline.
#
# recorded
#   no baseline yet: the new picture becomes it. Look at it, and commit it if it's right.
# same
#   at most 0.1% of the pixels differ (TOLERANCE), which anti-aliasing alone can cause.
# differs
#   DIFF.png shows the new picture faded, with what changed in vermillion; a different size puts the two side by side.
