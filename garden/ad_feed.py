"""The card feed a published build of garden may show in its card space (#444): read it, pick today's card.

    feed = ad_feed.read_feed(data_folder)        # None: no space at all (no feed, ads off, or a problem)
    problem = ad_feed.feed_problem(data_folder)  # why a set feed shows nothing, for garden doctor

garden ships with no feed: `ads.feed` in garden.toml is empty unless whoever builds or installs garden sets it, so a
build from source shows no card space. The feed names its cards, pictures and addresses; this module only reads it.
"""
import base64
import datetime
import json
import mimetypes
import os

from . import config, paths

PICTURE_TYPES = ("image/png", "image/jpeg", "image/webp")
LARGEST_PICTURE = 2_000_000


class FeedProblem(Exception):
    """A feed is set but can't be shown: why, in words for garden doctor."""


def settings(data_folder):
    """(feed path or "", ads off?) from the garden's garden.toml; ("", False) outside a garden."""
    garden_folder = os.path.dirname(os.path.abspath(data_folder))
    toml_path = os.path.join(garden_folder, paths.CONFIG_NAME)
    if not os.path.isfile(toml_path):
        return "", False

    data = config.read(toml_path)
    feed = config.get(data, "ads.feed", "") or ""
    turned_off = bool(config.get(data, "ads.off", False))
    if feed:
        feed = os.path.expanduser(feed)
        if not os.path.isabs(feed):
            feed = os.path.join(garden_folder, feed)
    return feed, turned_off


def load(feed_path, today=None):
    """The feed with today's card chosen and its picture inlined; raises FeedProblem."""
    try:
        with open(feed_path, encoding="utf-8") as feed_file:
            feed = json.load(feed_file)
    except OSError as failure:
        raise FeedProblem("ads.feed %s can't be read (%s)" % (feed_path, failure.strerror)) from None
    except ValueError as failure:
        raise FeedProblem("ads.feed %s is not JSON (%s)" % (feed_path, failure)) from None

    cards = [card for card in feed.get("cards", []) if isinstance(card, dict) and card.get("image")]
    if not cards:
        raise FeedProblem("ads.feed %s lists no cards with a picture" % feed_path)

    card = todays_card(cards, today)
    picture = os.path.join(os.path.dirname(os.path.abspath(feed_path)), card["image"])
    return {"card": dict(card, picture=picture_data(picture)),
            "disclosure": feed.get("disclosure", "Ad"),
            "turn_off": link_of(feed.get("turn_off")),
            "shop": link_of(feed.get("shop"))}


def todays_card(cards, today=None):
    """Cards take turns by day, so every page of a day shows the same one."""
    day = (today or datetime.date.today()).toordinal()
    return cards[day % len(cards)]


def picture_data(path):
    """The picture as a data: address, so the page needs no route of its own to show it."""
    kind = mimetypes.guess_type(path)[0]
    if kind not in PICTURE_TYPES:
        raise FeedProblem("the card's picture %s is not a PNG, JPEG or WebP" % path)
    try:
        size = os.path.getsize(path)
        if size > LARGEST_PICTURE:
            raise FeedProblem("the card's picture %s is larger than %d bytes" % (path, LARGEST_PICTURE))
        with open(path, "rb") as picture_file:
            encoded = base64.b64encode(picture_file.read()).decode("ascii")
    except OSError as failure:
        raise FeedProblem("the card's picture %s can't be read (%s)" % (path, failure.strerror)) from None
    return "data:%s;base64,%s" % (kind, encoded)


def link_of(entry):
    """{"label", "link"} from the feed, or None when it gives no http(s) address."""
    if not isinstance(entry, dict):
        return None
    link = str(entry.get("link") or "")
    if not link.startswith(("https://", "http://")):
        return None
    return {"label": str(entry.get("label") or ""), "link": link}


def read_feed(data_folder, today=None):
    """Today's feed for the card space, or None: no feed set, ads turned off, or a problem (see feed_problem)."""
    feed_path, turned_off = settings(data_folder)
    if not feed_path or turned_off:
        return None
    try:
        return load(feed_path, today)
    except FeedProblem:
        return None


def feed_problem(data_folder):
    """Why a set feed shows nothing, or None when there's no feed or it's fine."""
    feed_path, turned_off = settings(data_folder)
    if not feed_path or turned_off:
        return None
    try:
        load(feed_path)
    except FeedProblem as problem:
        return str(problem)
    return None

# ad_feed.py: the card feed's format, and why it is read this way.
#
# The feed (JSON)
#   {"disclosure": "Ad",
#    "turn_off": {"label": "Turn ads off", "link": "https://..."},
#    "shop": {"label": "Shop", "link": "https://..."},
#    "cards": [{"id": "m05", "image": "m05.png", "line1": "...", "line2": "...", "link": "https://...",
#               "alt": "..."}]}
#   Pictures are found beside the feed file. Every address comes from the feed: none is in garden's code.
# Settings
#   ads.feed: the feed file, relative to the garden folder or absolute; empty (the default) means no card space.
#   ads.off: true hides the space even with a feed set.
# Rule 9
#   A problem with the feed never breaks a page: the space is left out, and garden doctor says why.
