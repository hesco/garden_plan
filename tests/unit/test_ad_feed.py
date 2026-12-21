"""garden/ad_feed.py and the card space in garden serve's pages (#444)."""
import base64
import datetime
import json
import re
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from garden import ad_feed, webview  # noqa: E402

# the smallest PNG there is: one transparent pixel
ONE_PIXEL_PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=")

FEED = {"disclosure": "Ad",
        "turn_off": {"label": "Turn ads off", "link": "https://example.org/off"},
        "shop": {"label": "Shop", "link": "https://example.org/shop"},
        "cards": [{"id": "a", "image": "a.png", "line1": "First card", "line2": "example.org/a",
                   "link": "https://example.org/a"},
                  {"id": "b", "image": "b.png", "line1": "Second card", "line2": "example.org/b"}]}


class FeedTest(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        for name in ("a.png", "b.png"):
            with open(os.path.join(self.folder, name), "wb") as picture:
                picture.write(ONE_PIXEL_PNG)
        self.feed_path = self.write_feed(FEED)

    def write_feed(self, feed, name="feed.json"):
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8") as feed_file:
            json.dump(feed, feed_file)
        return path

    def test_cards_take_turns_by_day(self):
        monday = datetime.date(2027, 1, 4)
        first = ad_feed.load(self.feed_path, monday)["card"]["id"]
        second = ad_feed.load(self.feed_path, monday + datetime.timedelta(days=1))["card"]["id"]
        self.assertEqual({"a", "b"}, {first, second})

    def test_the_picture_is_inlined(self):
        card = ad_feed.load(self.feed_path)["card"]
        self.assertTrue(card["picture"].startswith("data:image/png;base64,"))

    def test_problems_say_what_is_wrong(self):
        missing_picture = self.write_feed({"cards": [{"image": "nowhere.png"}]}, "bad.json")
        with self.assertRaises(ad_feed.FeedProblem) as raised:
            ad_feed.load(missing_picture)
        self.assertIn("nowhere.png", str(raised.exception))

        with self.assertRaises(ad_feed.FeedProblem):
            ad_feed.load(os.path.join(self.folder, "no-such-feed.json"))

    def test_only_http_addresses_become_links(self):
        self.assertIsNone(ad_feed.link_of({"label": "x", "link": "javascript:alert(1)"}))
        self.assertEqual("https://example.org", ad_feed.link_of({"link": "https://example.org"})["link"])


class CardSpaceTest(unittest.TestCase):

    def test_no_feed_means_no_space_at_all(self):
        self.assertEqual("", webview.card_space(None))
        self.assertEqual("", webview.shop_link(None))
        page = webview.document("Plan", "<p>body</p>", "footer", webview.card_space(None), webview.shop_link(None))
        self.assertNotIn("<aside", page)

    def test_a_card_with_its_lines_disclosure_and_turn_off_link(self):
        feed = {"card": dict(FEED["cards"][0], picture="data:image/png;base64,AAAA"), "disclosure": "Ad",
                "turn_off": FEED["turn_off"], "shop": FEED["shop"]}
        space = webview.card_space(feed)
        self.assertIn("First card", space)
        self.assertIn("example.org/a", space)
        self.assertIn(">Turn ads off<", space)
        self.assertIn("https://example.org/off", space)
        self.assertIn(">Shop<", webview.shop_link(feed))

    def test_text_from_the_feed_is_escaped(self):
        feed = {"card": {"picture": "data:image/png;base64,AAAA", "line1": "<script>x</script>", "line2": ""},
                "disclosure": "Ad", "turn_off": None, "shop": None}
        self.assertNotIn("<script>x", webview.card_space(feed))

    def test_the_picture_fills_the_frame_side_to_side_keeping_its_shape(self):
        """@hesco, in chat, 2026-12-21 00:33: "this ad card should scale to fill the frame, side-to-side, without
        adversely impacting the aspect ratio." The lines go below the picture, at every width."""
        rule = re.search(r"\.card-space img \{([^}]*)\}", webview.STYLE).group(1)
        space = re.search(r"\.card-space \{([^}]*)\}", webview.STYLE).group(1)

        self.assertIn("width: 100%", rule)
        self.assertIn("height: auto", rule)
        self.assertIn("flex-direction: column", space)


if __name__ == "__main__":
    unittest.main()
