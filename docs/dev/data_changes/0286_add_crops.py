"""#286: add the crops every planting calendar relies on to garden's shipped data (data/crops, data/templates).

    python3 docs/dev/data_changes/0286_add_crops.py            # from the repository's root

Loads the shipped text into a scratch database, adds each crop below (a "(variety TBD)" variety, its provenance and
its planting templates), gives them short codes, and dumps the text back over data/. Run it again on data/ as it was
before #286 and it makes the same rows; run on data/ that already has them, it stops.

Researched values name their source (provenance "researched"); every other value is a generalized estimate (rule 8).
"""
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

UGA = "UGA Extension C963, Vegetable Planting Chart (middle Georgia), fetched 2026-12-16"
KSTATE = "K-State Research and Extension MF315, Vegetable Garden Planting Guide, fetched 2026-12-16"
OSU = "OSU Extension PNW 548 supplement, Table 2 (west of the Cascades), fetched 2026-12-16"
ESTIMATE = "generalized 8b estimate (#286)"
FROSTS = ("UGA C963's planting dates for middle Georgia, as days from Macon's average frosts (last spring Mar 29, first "
          "fall Nov 4; 30%, NOAA 1991-2020 normals via almanac.com)")
BY_ANALOGY = "windows estimated: UGA C963 doesn't list this crop"

FIELDS = ["annual_perennial", "planting_depth_in", "bag_size_min_gal", "bag_size_preferred_gal", "root_depth_in",
          "spacing_in", "thin_to_in", "plants_per_bag", "days_to_germinate", "days_to_harvest", "harvest_window_days",
          "indoor_lead_days", "winter_slowdown_applies", "harvest_type", "cold_hardy_to_F", "bolt_risk_temp_F",
          "heat_tolerance_F", "sun_hours_needed", "sun_fit_6hr", "needs_push_into_sun", "est_yield_lb_per_plant",
          "food_crop"]

# One crop per entry. A value given as (value, source) is researched; a bare value is an estimate.
# windows: (anchor, [offsets], start method, note); several offsets are successions.
CROPS = [
    {"name": "Peas, English (variety TBD)", "slug": "peas", "confidence": "UGA C963, K-State MF315; other fields estimated",
     "note": "Trellis them. Cool weather only: they stop bearing in the heat.",
     "values": {"annual_perennial": "annual", "planting_depth_in": (1.5, UGA + ": 1-2 in"),
                "bag_size_min_gal": 5, "bag_size_preferred_gal": 7, "root_depth_in": 12,
                "spacing_in": (2, UGA + ": 2 in"), "thin_to_in": (2, UGA + ": 2 in"), "plants_per_bag": 10,
                "days_to_germinate": 10, "days_to_harvest": (65, UGA + ": 60-70 days"), "harvest_window_days": 21,
                "indoor_lead_days": None, "winter_slowdown_applies": "yes", "harvest_type": "cut-and-come-again",
                "cold_hardy_to_F": 28, "bolt_risk_temp_F": "n/a", "heat_tolerance_F": 80, "sun_hours_needed": "6",
                "sun_fit_6hr": "good", "needs_push_into_sun": "no",
                "est_yield_lb_per_plant": (0.05, "estimated from " + KSTATE + ": 2 lb per 10 ft at about 3 in"),
                "food_crop": "yes"},
     "windows": [("LSF27", [-70, -49], "direct", "Spring crop: UGA Jan 15-Feb 15; no fall window there.")]},

    {"name": "Snap beans, bush (variety TBD)", "slug": "snapbeans", "confidence": "UGA C963, K-State MF315; other fields estimated",
     "note": "Pick every few days to keep them bearing. Tender: sow after the last frost.",
     "values": {"annual_perennial": "annual", "planting_depth_in": (1.25, UGA + ": 1-1.5 in"),
                "bag_size_min_gal": 5, "bag_size_preferred_gal": 10, "root_depth_in": 12,
                "spacing_in": (3, UGA + ": 2-4 in"), "thin_to_in": (3, UGA + ": 2-4 in"), "plants_per_bag": 6,
                "days_to_germinate": 8, "days_to_harvest": (55, UGA + ": 50-60 days; " + KSTATE + ": 50-60"),
                "harvest_window_days": 28, "indoor_lead_days": None, "winter_slowdown_applies": "yes",
                "harvest_type": "cut-and-come-again", "cold_hardy_to_F": 32, "bolt_risk_temp_F": "n/a",
                "heat_tolerance_F": 90, "sun_hours_needed": "6-8", "sun_fit_6hr": "marginal", "needs_push_into_sun": "yes",
                "est_yield_lb_per_plant": (0.4, "estimated from " + KSTATE + ": 12 lb per 10 ft at 3-5 in"),
                "food_crop": "yes"},
     "windows": [("LSF27", [0, 21], "direct", "Spring: UGA Mar 15-May 1."),
                 ("FFF27", [-110], "direct", "Fall: UGA Jul 5-Aug 10.")]},

    {"name": "Southern peas / cowpeas (variety TBD)", "slug": "southernpeas", "confidence": "UGA C963, K-State MF315; other fields estimated",
     "note": "Heat lovers: field peas, crowders, black-eyed peas. Fresh shelled or left to dry.",
     "values": {"annual_perennial": "annual", "planting_depth_in": (1.5, UGA + ": 1-2 in"),
                "bag_size_min_gal": 5, "bag_size_preferred_gal": 10, "root_depth_in": 18,
                "spacing_in": (3.5, UGA + ": 3-4 in"), "thin_to_in": (3.5, UGA + ": 3-4 in"), "plants_per_bag": 5,
                "days_to_germinate": 8, "days_to_harvest": (65, UGA + ": 60-70 days"), "harvest_window_days": 35,
                "indoor_lead_days": None, "winter_slowdown_applies": "yes", "harvest_type": "cut-and-come-again",
                "cold_hardy_to_F": 32, "bolt_risk_temp_F": "n/a", "heat_tolerance_F": 100, "sun_hours_needed": "6-8",
                "sun_fit_6hr": "marginal", "needs_push_into_sun": "yes",
                "est_yield_lb_per_plant": (0.12, "estimated from " + KSTATE + ": 4 lb per 10 ft"),
                "food_crop": "yes"},
     "windows": [("LSF27", [7, 42], "direct", "UGA Apr 1-Aug 10.")]},

    {"name": "Turnips (variety TBD)", "slug": "turnips", "confidence": "UGA C963, K-State MF315; other fields estimated",
     "note": "Roots and greens both. Fall turnips are sweetest.",
     "values": {"annual_perennial": "annual (biennial)", "planting_depth_in": (0.5, UGA + ": 0.5 in"),
                "bag_size_min_gal": 3, "bag_size_preferred_gal": 5, "root_depth_in": 10,
                "spacing_in": (3, KSTATE + ": 2-4 in; " + UGA + ": 2 in"), "thin_to_in": (3, KSTATE + ": 2-4 in"),
                "plants_per_bag": 6, "days_to_germinate": 5,
                "days_to_harvest": (50, UGA + ": 40-60 days; " + KSTATE + ": 40-50"), "harvest_window_days": 21,
                "indoor_lead_days": None, "winter_slowdown_applies": "yes", "harvest_type": "one-time",
                "cold_hardy_to_F": (15, OSU + ": 10-20 F"), "bolt_risk_temp_F": 80, "heat_tolerance_F": 85,
                "sun_hours_needed": "4-6", "sun_fit_6hr": "good", "needs_push_into_sun": "no",
                "est_yield_lb_per_plant": (0.19, "estimated from " + KSTATE + ": 5-10 lb of roots per 10 ft at 2-4 in"),
                "food_crop": "yes"},
     "windows": [("LSF27", [-56, -35], "direct", "Spring: UGA Jan 15-Apr 1."),
                 ("FFF27", [-80, -60], "direct", "Fall: UGA Aug 10-Sep 15.")]},

    {"name": "Radishes (variety TBD)", "slug": "radishes", "confidence": "UGA C963, K-State MF315; other fields estimated",
     "note": "Ready in about a month. Sow a little every two weeks.",
     "values": {"annual_perennial": "annual", "planting_depth_in": (0.5, UGA + ": 0.5 in"),
                "bag_size_min_gal": 3, "bag_size_preferred_gal": 5, "root_depth_in": 6,
                "spacing_in": (2, KSTATE + ": 2-3 in; " + UGA + ": 1 in"), "thin_to_in": (2, KSTATE + ": 2-3 in"),
                "plants_per_bag": 12, "days_to_germinate": 5,
                "days_to_harvest": (28, UGA + ": 25-30 days; " + KSTATE + ": 25-40"), "harvest_window_days": 10,
                "indoor_lead_days": None, "winter_slowdown_applies": "yes", "harvest_type": "one-time",
                "cold_hardy_to_F": (18, OSU + ": 15-20 F"), "bolt_risk_temp_F": 75, "heat_tolerance_F": 80,
                "sun_hours_needed": "4-6", "sun_fit_6hr": "good", "needs_push_into_sun": "no",
                "est_yield_lb_per_plant": (0.08, "estimated from " + KSTATE + ": 10 bunches per 10 ft (about 0.4 lb a bunch assumed)"),
                "food_crop": "yes"},
     "windows": [("LSF27", [-56, -42, -28], "direct", "Spring: UGA Jan 15-Apr 1."),
                 ("FFF27", [-60, -46, -32], "direct", "Fall: UGA Sep 1-Oct 15.")]},

    {"name": "Swiss chard (variety TBD)", "slug": "chard", "confidence": "K-State MF315, OSU PNW 548; other fields estimated",
     "note": "Cut outer leaves for months. Takes some heat and some frost.",
     "values": {"annual_perennial": "annual (biennial)", "planting_depth_in": (0.75, KSTATE + ": 0.5-1 in"),
                "bag_size_min_gal": 5, "bag_size_preferred_gal": 7, "root_depth_in": 12,
                "spacing_in": (7, KSTATE + ": 6-8 in"), "thin_to_in": (7, KSTATE + ": 6-8 in"), "plants_per_bag": 3,
                "days_to_germinate": 7, "days_to_harvest": (52, KSTATE + ": 40-65 days"), "harvest_window_days": 90,
                "indoor_lead_days": None, "winter_slowdown_applies": "yes", "harvest_type": "cut-and-come-again",
                "cold_hardy_to_F": (5, OSU + ": 5 F"), "bolt_risk_temp_F": 85, "heat_tolerance_F": 90,
                "sun_hours_needed": "4-6", "sun_fit_6hr": "good", "needs_push_into_sun": "no",
                "est_yield_lb_per_plant": (0.44, "estimated from " + KSTATE + ": 7.5 lb per 10 ft at 6-8 in"),
                "food_crop": "yes"},
     "windows": [("LSF27", [-28], "direct", "Spring, like beets: " + BY_ANALOGY + "."),
                 ("FFF27", [-75], "direct", "Fall, like beets: " + BY_ANALOGY + ".")]},

    {"name": "Broccoli (variety TBD)", "slug": "broccoli", "confidence": "UGA C963, K-State MF315; other fields estimated",
     "note": "Cut the main head, then side shoots follow for a few weeks.",
     "values": {"annual_perennial": "annual (biennial)", "planting_depth_in": (0.5, KSTATE + ": 0.5 in"),
                "bag_size_min_gal": 7, "bag_size_preferred_gal": 10, "root_depth_in": 18,
                "spacing_in": (18, KSTATE + ": 18-24 in; " + UGA + ": 12 in"), "thin_to_in": (18, KSTATE + ": 18-24 in"),
                "plants_per_bag": 1, "days_to_germinate": 7,
                "days_to_harvest": (70, UGA + ": 60-80 days; " + KSTATE + ": 60-80"), "harvest_window_days": 21,
                "indoor_lead_days": 42, "winter_slowdown_applies": "yes", "harvest_type": "cut-and-come-again",
                "cold_hardy_to_F": (18, OSU + ": sprouting broccoli 15-20 F"), "bolt_risk_temp_F": 80,
                "heat_tolerance_F": 85, "sun_hours_needed": "6", "sun_fit_6hr": "good", "needs_push_into_sun": "no",
                "est_yield_lb_per_plant": (1.75, "estimated from " + KSTATE + ": 10 lb per 10 ft at 18-24 in"),
                "food_crop": "yes"},
     "windows": [("LSF27", [-35], "transplant", "Spring: UGA Feb 15-Mar 15."),
                 ("FFF27", [-90], "transplant", "Fall: UGA Aug 1-Sep 1.")]},

    {"name": "Cabbage (variety TBD)", "slug": "cabbage", "confidence": "UGA C963, K-State MF315; other fields estimated",
     "note": "One head per plant. Fall heads keep well.",
     "values": {"annual_perennial": "annual (biennial)", "planting_depth_in": (0.5, KSTATE + ": 0.5 in"),
                "bag_size_min_gal": 7, "bag_size_preferred_gal": 10, "root_depth_in": 18,
                "spacing_in": (15, KSTATE + ": 12-18 in; " + UGA + ": 12 in"), "thin_to_in": (15, KSTATE + ": 12-18 in"),
                "plants_per_bag": 1, "days_to_germinate": 7,
                "days_to_harvest": (85, UGA + ": 70-120 days; " + KSTATE + ": 65-100"), "harvest_window_days": 14,
                "indoor_lead_days": 42, "winter_slowdown_applies": "yes", "harvest_type": "one-time",
                "cold_hardy_to_F": (22, OSU + ": winter cabbage 20-25 F"), "bolt_risk_temp_F": 80, "heat_tolerance_F": 85,
                "sun_hours_needed": "6", "sun_fit_6hr": "good", "needs_push_into_sun": "no",
                "est_yield_lb_per_plant": (1.9, "estimated from " + KSTATE + ": 15 lb per 10 ft at 12-18 in"),
                "food_crop": "yes"},
     "windows": [("LSF27", [-56], "transplant", "Spring: UGA Jan 15-Mar 15."),
                 ("FFF27", [-90], "transplant", "Fall: UGA Aug 1-Oct 1.")]},

    {"name": "Brussels sprouts (variety TBD)", "slug": "brussels", "confidence": "K-State MF315, OSU PNW 548; other fields estimated",
     "note": "A long season; sweetest picked after frost, from the bottom of the stalk up.",
     "values": {"annual_perennial": "annual (biennial)", "planting_depth_in": (0.5, KSTATE + ": 0.5 in"),
                "bag_size_min_gal": 10, "bag_size_preferred_gal": 15, "root_depth_in": 18,
                "spacing_in": (21, KSTATE + ": 18-24 in"), "thin_to_in": (21, KSTATE + ": 18-24 in"), "plants_per_bag": 1,
                "days_to_germinate": 7, "days_to_harvest": (98, KSTATE + ": 85-110 days"), "harvest_window_days": 42,
                "indoor_lead_days": 42, "winter_slowdown_applies": "yes", "harvest_type": "cut-and-come-again",
                "cold_hardy_to_F": (27, OSU + ": 25-30 F"), "bolt_risk_temp_F": 80, "heat_tolerance_F": 85,
                "sun_hours_needed": "6", "sun_fit_6hr": "good", "needs_push_into_sun": "no",
                "est_yield_lb_per_plant": (1.3, "estimated from " + KSTATE + ": 7.5 lb per 10 ft at 18-24 in"),
                "food_crop": "yes"},
     "windows": [("FFF27", [-130], "transplant", "Fall, for a harvest after frost: " + BY_ANALOGY + ".")]},

    {"name": "Leeks (variety TBD)", "slug": "leeks", "confidence": "K-State MF315, OSU PNW 548; other fields estimated",
     "note": "Hill soil up the stems to blanch them. Stands in the bag into winter.",
     "values": {"annual_perennial": "annual (biennial)", "planting_depth_in": (0.25, KSTATE + ": 0.25 in"),
                "bag_size_min_gal": 5, "bag_size_preferred_gal": 7, "root_depth_in": 12,
                "spacing_in": (6, KSTATE + ": 6 in"), "thin_to_in": (6, KSTATE + ": 6 in"), "plants_per_bag": 6,
                "days_to_germinate": 10, "days_to_harvest": (98, KSTATE + ": 75-120 days"), "harvest_window_days": 60,
                "indoor_lead_days": 70, "winter_slowdown_applies": "yes", "harvest_type": "one-time",
                "cold_hardy_to_F": (5, OSU + ": 5 F"), "bolt_risk_temp_F": "n/a", "heat_tolerance_F": 90,
                "sun_hours_needed": "6", "sun_fit_6hr": "good", "needs_push_into_sun": "no",
                "est_yield_lb_per_plant": 0.33, "food_crop": "yes"},
     "windows": [("LSF27", [-35], "transplant", "Spring, like bulb onions: " + BY_ANALOGY + ".")]},

    {"name": "Parsnips (variety TBD)", "slug": "parsnips", "confidence": "K-State MF315, OSU PNW 548; other fields estimated",
     "note": "Slow to come up: keep the surface moist. Sweeter after frost; hold them in the bag.",
     "values": {"annual_perennial": "annual (biennial)", "planting_depth_in": (0.375, KSTATE + ": 0.25-0.5 in"),
                "bag_size_min_gal": 7, "bag_size_preferred_gal": 10, "root_depth_in": 18,
                "spacing_in": (3, KSTATE + ": 2-4 in"), "thin_to_in": (3, KSTATE + ": 2-4 in"), "plants_per_bag": 6,
                "days_to_germinate": 21, "days_to_harvest": (110, KSTATE + ": 100-120 days"), "harvest_window_days": 90,
                "indoor_lead_days": None, "winter_slowdown_applies": "yes", "harvest_type": "one-time",
                "cold_hardy_to_F": (5, OSU + ": 5 F"), "bolt_risk_temp_F": "n/a", "heat_tolerance_F": 90,
                "sun_hours_needed": "6", "sun_fit_6hr": "good", "needs_push_into_sun": "no",
                "est_yield_lb_per_plant": (0.25, "estimated from " + KSTATE + ": 10 lb per 10 ft at 2-4 in"),
                "food_crop": "yes"},
     "windows": [("LSF27", [-21], "direct", "Spring, for a fall and winter harvest: " + BY_ANALOGY + ".")]},

    {"name": "Winter squash (variety TBD)", "slug": "wintersquash", "confidence": "UGA C963, K-State MF315; other fields estimated",
     "note": "Big vines: one per large bag, trellised or let run. Cure, then store for months.",
     "values": {"annual_perennial": "annual", "planting_depth_in": (1, KSTATE + ": 1 in; " + UGA + ": 1-2 in"),
                "bag_size_min_gal": 15, "bag_size_preferred_gal": 20, "root_depth_in": 18,
                "spacing_in": (36, UGA + ": 36 in; " + KSTATE + ": 48-60"), "thin_to_in": (36, UGA + ": 36 in"),
                "plants_per_bag": 1, "days_to_germinate": 7,
                "days_to_harvest": (100, UGA + ": 85-120 days; " + KSTATE + ": 80-105"), "harvest_window_days": 14,
                "indoor_lead_days": None, "winter_slowdown_applies": "yes", "harvest_type": "one-time",
                "cold_hardy_to_F": 32, "bolt_risk_temp_F": "n/a", "heat_tolerance_F": 95, "sun_hours_needed": "6-8",
                "sun_fit_6hr": "marginal", "needs_push_into_sun": "yes",
                "est_yield_lb_per_plant": (5, "estimated from " + KSTATE + ": 10 lb per 10 ft (1-3 hills)"),
                "food_crop": "yes"},
     "windows": [("LSF27", [14], "direct", "UGA Apr 1-Jul 1.")]},

    {"name": "Eggplant (variety TBD)", "slug": "eggplant", "confidence": "UGA C963, K-State MF315; other fields estimated",
     "note": "Wants real heat. Pick fruit glossy and firm.",
     "values": {"annual_perennial": "tender perennial (grown as annual)", "planting_depth_in": 0.25,
                "bag_size_min_gal": 7, "bag_size_preferred_gal": 10, "root_depth_in": 18,
                "spacing_in": (24, UGA + ": 24 in; " + KSTATE + ": 18-24"), "thin_to_in": (24, UGA + ": 24 in"),
                "plants_per_bag": 1, "days_to_germinate": 10,
                "days_to_harvest": (75, UGA + ": 75-90 days; " + KSTATE + ": 50-75"),
                "harvest_window_days": 75, "indoor_lead_days": 56, "winter_slowdown_applies": "yes",
                "harvest_type": "cut-and-come-again", "cold_hardy_to_F": 32, "bolt_risk_temp_F": "n/a",
                "heat_tolerance_F": 100, "sun_hours_needed": "6-8", "sun_fit_6hr": "marginal",
                "needs_push_into_sun": "yes",
                "est_yield_lb_per_plant": (1.75, "estimated from " + KSTATE + ": 10 lb per 10 ft at 18-24 in"),
                "food_crop": "yes"},
     "windows": [("LSF27", [21], "transplant", "Spring: UGA Apr 1-May 15."),
                 ("FFF27", [-105], "transplant", "Fall: UGA Jul 10-30.")]},

    {"name": "Cantaloupe / muskmelon (variety TBD)", "slug": "cantaloupe", "confidence": "UGA C963, K-State MF315; other fields estimated",
     "note": "Ripe when it slips from the vine with a light push. Sling the fruit on a trellis.",
     "values": {"annual_perennial": "annual", "planting_depth_in": (1, UGA + ": 1 in"),
                "bag_size_min_gal": 10, "bag_size_preferred_gal": 15, "root_depth_in": 18,
                "spacing_in": (36, UGA + ": 36 in; " + KSTATE + ": 18-24"), "thin_to_in": (36, UGA + ": 36 in"),
                "plants_per_bag": 1, "days_to_germinate": 7, "days_to_harvest": (85, UGA + ": 80-90 days"),
                "harvest_window_days": 21, "indoor_lead_days": None, "winter_slowdown_applies": "yes",
                "harvest_type": "cut-and-come-again", "cold_hardy_to_F": 32, "bolt_risk_temp_F": "n/a",
                "heat_tolerance_F": 100, "sun_hours_needed": "8+", "sun_fit_6hr": "poor", "needs_push_into_sun": "yes",
                "est_yield_lb_per_plant": (5, "estimated from " + KSTATE + ": 10 fruits per 10 ft (about 3 lb a fruit assumed)"),
                "food_crop": "yes"},
     "windows": [("LSF27", [14], "direct", "UGA Mar 20-Jun 20.")]},

    {"name": "Corn salad / mache (variety TBD)", "slug": "cornsalad", "confidence": "OSU PNW 548; other fields estimated",
     "note": "One of the hardiest salad greens: cut rosettes all winter, best under a cover.",
     "values": {"annual_perennial": "annual", "planting_depth_in": 0.25,
                "bag_size_min_gal": 3, "bag_size_preferred_gal": 5, "root_depth_in": 6,
                "spacing_in": 3, "thin_to_in": 3, "plants_per_bag": 10, "days_to_germinate": 10,
                "days_to_harvest": 50, "harvest_window_days": 60, "indoor_lead_days": None,
                "winter_slowdown_applies": "yes", "harvest_type": "cut-and-come-again",
                "cold_hardy_to_F": (0, OSU + ": 0 F"), "bolt_risk_temp_F": 70, "heat_tolerance_F": 75,
                "sun_hours_needed": "4-6", "sun_fit_6hr": "good", "needs_push_into_sun": "no",
                "est_yield_lb_per_plant": 0.05, "food_crop": "yes"},
     "windows": [("FFF27", [-50], "direct", "Fall, for winter: OSU sows it in September, harvests November to February; "
                                           "offset estimated.")]},

    {"name": "Rhubarb (crowns)", "slug": "rhubarb_crown", "confidence": "K-State MF315; other fields estimated",
     "note": "Leaves are poisonous: eat the stalks only. Struggles in hot summers (zone 8b). The bag stays for years.",
     "values": {"annual_perennial": "perennial", "planting_depth_in": 2,
                "bag_size_min_gal": 15, "bag_size_preferred_gal": 20, "root_depth_in": 24,
                "spacing_in": 36, "thin_to_in": 36, "plants_per_bag": 1, "days_to_germinate": "n/a",
                "days_to_harvest": (365, KSTATE + ": first harvest in the second season"), "harvest_window_days": 56,
                "indoor_lead_days": None, "winter_slowdown_applies": "no", "harvest_type": "cut-and-come-again",
                "cold_hardy_to_F": -20, "bolt_risk_temp_F": "n/a", "heat_tolerance_F": 85, "sun_hours_needed": "6",
                "sun_fit_6hr": "good", "needs_push_into_sun": "no", "est_yield_lb_per_plant": 2, "food_crop": "yes"},
     "windows": [("LSF27", [-35], "crown", "Spring crown planting: " + BY_ANALOGY + ".")]},
]

ROW_KIND = {"direct": ("seed", "direct sow"), "crown": ("crowns", "plant crowns")}


def value_of(entry):
    return entry[0] if isinstance(entry, tuple) else entry


def provenance_of(entry):
    return ("researched", entry[1]) if isinstance(entry, tuple) and not entry[1].startswith("estimated") else \
           ("estimated", entry[1] if isinstance(entry, tuple) else ESTIMATE)


def template_rows(crop, next_ord):
    """The planting_templates rows of one crop: per window, per succession, a direct-sow (or crown) row, or a
    start-indoors row and its transplant row."""
    rows = []
    for anchor, offsets, method, window_note in crop["windows"]:
        season = "Spring" if anchor.startswith("LSF") else "Fall"
        interval = (offsets[1] - offsets[0]) if len(offsets) > 1 else None
        for number, offset in enumerate(offsets, start=1):
            planting_id = "%s|%s|%d|%s" % (crop["slug"], anchor, offset, method)
            place = " %s succession. Planting %d of %d." % (season, number, len(offsets)) if len(offsets) > 1 else ""
            base = "%s %s%s" % (crop["note"], window_note, place)
            if method == "transplant":
                parts = [("seed", "start indoors", base + " Indoor seed start (tray, not a bag). Paired with its "
                                                         "'starts' row."),
                         ("starts", "transplant", base + " Move seedlings into the bag.")]
            else:
                label, row_type = ROW_KIND[method]
                parts = [(label, row_type, base)]
            for label, row_type, notes in parts:
                next_ord += 10
                rows.append((next_ord, crop["name"], "%s — %s" % (crop["name"], label), row_type, number, planting_id,
                             interval, method, anchor, offset, notes, None, None, None))
    return rows, next_ord


def run(command, data):
    subprocess.run([sys.executable, "-m", "garden", "--data-dir", data] + command, check=True, cwd=ROOT)


def main():
    work = tempfile.mkdtemp(prefix="garden-0286-")
    data = os.path.join(work, "data")
    shutil.copytree(os.path.join(ROOT, "data"), data, ignore=shutil.ignore_patterns("local"))
    run(["data", "load"], data)

    connection = sqlite3.connect(os.path.join(data, "local", "garden.sqlite"))
    have = {row[0] for row in connection.execute("SELECT variety FROM varieties")}
    already = [crop["name"] for crop in CROPS if crop["name"] in have]
    if already:
        sys.exit("already in data/: %s" % ", ".join(already))

    variety_ord = connection.execute("SELECT MAX(ord) FROM varieties").fetchone()[0]
    template_ord = connection.execute("SELECT MAX(ord) FROM planting_templates").fetchone()[0]
    for crop in CROPS:
        variety_ord += 10
        values = [value_of(crop["values"][field]) for field in FIELDS]
        connection.execute("INSERT INTO varieties (ord, variety, %s, date_confidence) VALUES (?, ?, %s, ?)"
                           % (", ".join(FIELDS), ", ".join("?" * len(FIELDS))),
                           [variety_ord, crop["name"]] + values + [crop["confidence"]])
        for field in FIELDS:
            if value_of(crop["values"][field]) is None:
                continue
            provenance, source = provenance_of(crop["values"][field])
            connection.execute("INSERT INTO provenance (table_name, key, \"column\", provenance, source) "
                               "VALUES ('varieties', ?, ?, ?, ?)", (crop["name"], field, provenance, source))
        rows, template_ord = template_rows(crop, template_ord)
        connection.executemany("INSERT INTO planting_templates (ord, crop, species_variety, row_type, planting_number, "
                               "planting_id, succession_interval_days, start_method, anchor, offset_days, notes, "
                               "days_to_harvest_override, harvest_window_days_override, indoor_lead_days_override) "
                               "VALUES (%s)" % ", ".join("?" * 14), rows)
    connection.commit()
    connection.close()

    run(["data", "codes", "--assign", "--system"], data)
    run(["data", "dump"], data)
    for folder in ("crops", "templates"):
        shutil.rmtree(os.path.join(ROOT, "data", folder))
        shutil.copytree(os.path.join(data, folder), os.path.join(ROOT, "data", folder))
    shutil.copy(os.path.join(data, "manifest.json"), os.path.join(ROOT, "data", "manifest.json"))
    shutil.rmtree(work)
    print("added %d crops; FROSTS: %s" % (len(CROPS), FROSTS))


if __name__ == "__main__":
    main()
