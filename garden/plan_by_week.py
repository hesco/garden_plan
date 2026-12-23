"""What the plan feeds, and when (#354): the plantings with their dates, the harvest week by week, the budget, and the
hungry weeks with what would fill them. The numbers behind the report's cover chart, for the window and any client.

Every projection is an estimate (rule 8): the JSON says which values are, and where the estimates come from."""
import os

from . import config, db, model, paths, plant_gaps, plant_list
from .model import inputs as plan_inputs
from .report.content import estimate_origin

# What a week's and a planting's numbers are made of: projections, never measurements (rule 8).
ESTIMATED_WEEK_FIELDS = ["harvest_lb", "perennial_lb", "annual_lb", "value_usd"]


def garden_zone(data_folder):
    """The garden's site.zone, or "8b" (what the estimates were made for) when it has none."""
    workspace = paths._ws_of(data_folder)
    if not workspace:
        return "8b"
    try:
        settings = config.read(os.path.join(workspace, paths.CONFIG_NAME))
    except (OSError, ValueError):
        return "8b"
    return str(config.get(settings, "site.zone") or "8b")


def estimated_columns(connection):
    """{variety: [its columns whose value is estimated or inherited, not researched]}, from the provenance table."""
    estimated = {}
    rows = connection.execute("SELECT key, \"column\" FROM provenance WHERE table_name = 'varieties' "
                              "AND provenance != 'researched' ORDER BY key, \"column\"")
    for variety, column in rows:
        estimated.setdefault(variety, []).append(column)
    return estimated


def variety_of(species_variety):
    """'Kale (variety TBD) — seed' -> 'Kale (variety TBD)': a planting's variety, as the varieties table names it."""
    return species_variety.split(" — ")[0]


def week_view(week):
    """One week of the budget, named for a reader: its pounds, bags in use, and whether anything is in harvest."""
    return {"week_start": week["week_start"],
            "harvest_lb": week["projected_harvest_lb"],
            "perennial_lb": week["projected_harvest_perennial_lb"],
            "annual_lb": week["projected_harvest_annual_lb"],
            "value_usd": {kind: week["projected_value_%s_usd" % kind] for kind in ("wholesale", "retail", "farmers_market")},
            "bags_in_use": week["bags_in_use_total"],
            "crops_in_harvest": week["food_crops_in_harvest"],
            "gap": week["harvest_check"] == "GAP"}


def plan_view(data_folder):
    """{plantings, weeks, budget, estimates}: the enabled plantings with their dates, the harvest by week, and the
    budget's summary, each estimate marked."""
    connection = db.connect(data_folder)
    try:
        plantings = plant_list.list_plantings(connection, enabled=True, dates=True)
        estimated = estimated_columns(connection)
        results = model.calculate_from_inputs(plan_inputs.read_inputs(connection))
    finally:
        connection.close()

    for planting in plantings:
        planting["estimated"] = estimated.get(variety_of(planting["species_variety"]), [])

    budget = results.budget
    return {"plantings": plantings,
            "weeks": [week_view(week) for week in budget["weeks"]],
            "budget": {"summary": budget["summary"], "bag_totals": budget["bag_totals"], "value": budget["value"]},
            "estimates": {"week_fields": ESTIMATED_WEEK_FIELDS, "origin": estimate_origin(garden_zone(data_folder)),
                          "planting_field": "estimated"}}


def gaps_view(data_folder, today=None, need_lb_per_week=None, include_growing=False):
    """{runs, average_week_lb, need_lb_per_week, estimates}: the hungry and lean weeks, each with the plantings that
    would fill them, as `garden plant gaps`."""
    runs, average_week, need = plant_gaps.gaps_for_garden(data_folder, today=today, need_lb_per_week=need_lb_per_week,
                                                          include_growing=include_growing)
    return {"runs": runs, "average_week_lb": average_week, "need_lb_per_week": need,
            "estimates": {"candidate_fields": ["pounds_per_bag_in_gap", "pounds_per_bag_per_week", "bags_for_target"],
                          "origin": estimate_origin(garden_zone(data_folder))}}

# plan_by_week.py: the plan's numbers by week, for GET /api/v1/plan and /gaps, and the window's By week page.
#
# estimated_columns
#   A planting's variety's values that aren't researched: the window shows them orange italic, as the report does.
# week_view
#   The budget's week rows (model/budget.py), with the names a client reads: projected_harvest_lb becomes
#   harvest_lb, and so on. The report's cover chart draws the same numbers (#274).
# gaps_view
#   plant_gaps.gaps_for_garden, the same runs `garden plant gaps` prints, with their candidates.


# The window marks hungry weeks in red, as its tour says (@hesco, in chat, 2026-12-21 14:35); the printed report keeps
# its greys.
WINDOW_HUNGRY_FILLS = ("#f2b8b0", "#fbe1dd")


def harvest_chart_svg(data_folder):
    """The report's chart of projected harvest and bags in use by week, with its axes, legend and title, for the By
    week page (@hesco, in chat, 2026-12-21 14:35: "the real chart, with the scales and legends and titles").
    None when matplotlib is missing: the page falls back to its plain bars (rule 9)."""
    try:
        from .report import charts, content
        import matplotlib  # noqa: F401
    except ImportError:
        return None

    connection = db.connect(data_folder, readonly=True)
    try:
        inputs = plan_inputs.read_inputs(connection)
        results = model.calculate_from_inputs(inputs)
        plan = content.PlanView(inputs, results, connection)
        plan.data_folder = data_folder
        chart = content.bags_and_harvest_chart(plan)
    finally:
        connection.close()

    return charts.harvest_chart_svg(chart, width_in=10, height_in=3.6, hungry_fills=WINDOW_HUNGRY_FILLS)


def hunger_threshold(gaps):
    """How this plan tells a hungry or lean week (#354): the household's weekly need when it's set
    (growing.need_lb_per_week), else garden's own rule, half the average harvest week. gaps: gaps_view's answer."""
    from .model import gaps as gap_rules

    return gap_rules.hunger_threshold(gaps["average_week_lb"], gaps["need_lb_per_week"])


def candidate_view(candidate):
    """A planting that would fill a hungry run, as the window shows it: dates as text, its bags recommendation."""
    return {"variety": candidate.variety, "planting_id": candidate.planting_id,
            "action_date": candidate.action_date.isoformat() if candidate.action_date else None,
            "pounds_per_bag_in_gap": candidate.pounds_per_bag_in_gap,
            "bags_in_plan": candidate.bags_in_plan, "bag_size_gal": candidate.bag_size_gal,
            "too_late": candidate.too_late}


def set_hunger_threshold(data_folder, pounds_per_week):
    """Set growing.need_lb_per_week in the garden's garden.toml (0 clears it, back to garden's rule); returns the
    value saved. The importable endpoint behind the window's Set Hunger Threshold (#354)."""
    from . import config_set

    value = config.convert("growing.need_lb_per_week", str(pounds_per_week))
    workspace = paths._ws_of(data_folder)
    if not workspace:
        raise db.GardenError("no garden.toml beside %s, so the hunger threshold has nowhere to be kept" % data_folder)

    config_path = os.path.join(workspace, paths.CONFIG_NAME)
    config_data = config.read(config_path)
    preview = config_set.preview_settings_change(config_path, config_data, {"growing.need_lb_per_week": value})
    config_set.apply_settings_change(config_data, preview)
    return value
