"""The plan's calculations in Python: what the workbook's formulas used to work out (#54).

    from garden import model
    results = model.calculate(con)          # Results: plain Python values, nothing stored
    model.refresh(con)                      # calculate when the inputs changed, and keep the results (cache.py)

Inputs are the database tables (plantings, varieties, settings, market prices, seed costs). The results carry the
workbook's column names, one module per sheet:

    plantings.py   dates, emergence, harvest, yields, values, pair check   (the Plantings sheet)
    prices.py      price per pound, farmers-market placeholders             (Market Prices)
    weekly.py      actions per week                                         (Weekly)
    budget.py      bags and soil to buy, harvest value, week-by-week view   (Budget)
    seeds.py       seed prices per 1000 / per ounce, counts                 (Seed costs, Seed vendors, Varieties)

tests/unit/test_model.py checks every result against the values LibreOffice calculated in tests/fixtures/garden_plan_2027.ods.
"""
import dataclasses

from . import budget, cache, inputs as plan_inputs, plantings, prices, seeds, weekly


@dataclasses.dataclass
class Results:
    plantings: list             # [dict] per planting, plan order
    market_prices: list         # [dict] per crop
    price_ratios: dict          # farmers-market / wholesale ratio statistics
    seed_costs: list            # [dict] per observation, same order as the seed_costs table
    vendor_counts: dict         # {vendor: observations}
    variety_counts: dict        # {variety: (planting rows, bags enabled)}
    soil_cu_ft_by_bag_size: dict
    weekly: list                # [dict] per week
    weekly_totals: dict
    weekly_summary: dict
    budget: dict                # see budget.calculate_budget


def calculate(con):
    """Every calculated value of the plan, from the database's inputs."""
    return calculate_from_inputs(plan_inputs.read_inputs(con))


def calculate_from_inputs(inputs):
    """Every calculated value, from inputs already read (see inputs.read_inputs). Lets a caller try a change, such
    as other frost dates, before writing it."""
    price_rows, price_ratios = prices.calculate_market_prices(inputs.market_prices)
    prices_by_variety = {row["variety"]: row for row in price_rows}

    planting_rows = plantings.calculate_plantings(inputs, prices_by_variety)
    week_rows, week_totals, week_summary = weekly.calculate_weekly(inputs.plantings, planting_rows,
                                                                    inputs.weekly_first_week)

    return Results(
        plantings=planting_rows,
        market_prices=price_rows,
        price_ratios=price_ratios,
        seed_costs=seeds.calculate_seed_costs(inputs.seed_costs),
        vendor_counts=seeds.calculate_vendor_counts(inputs.seed_vendors, inputs.seed_costs),
        variety_counts=seeds.calculate_variety_counts(inputs.varieties, inputs.plantings),
        soil_cu_ft_by_bag_size=seeds.nominal_soil_cu_ft(inputs.settings),
        weekly=week_rows,
        weekly_totals=week_totals,
        weekly_summary=week_summary,
        budget=budget.calculate_budget(inputs, planting_rows),
    )


def refresh(con, force=False):
    """Calculate and store the results when the inputs changed since the last time (or always, with force).
    Returns True when it calculated."""
    fingerprint = cache.inputs_fingerprint(con)
    if not force and cache.stored_fingerprint(con) == fingerprint:
        return False
    results = calculate(con)
    cache.store(con, result_tables(con, results), fingerprint)
    return True


def result_tables(con, results):
    """{result: (columns, rows)} for cache.store: the Results as flat tables."""
    tables = {}

    planting_keys = con.execute("SELECT species_variety, planting_id, row_type, planting_number "
                                "FROM plantings ORDER BY ord").fetchall()
    planting_columns = list(results.plantings[0]) if results.plantings else []
    tables["plantings"] = (cache.KEY_COLUMNS["plantings"] + planting_columns,
                           [list(key) + [row[column] for column in planting_columns]
                            for key, row in zip(planting_keys, results.plantings)])

    tables["market_prices"] = _table(results.market_prices)

    seed_cost_ords = [ord_ for (ord_,) in con.execute("SELECT ord FROM seed_costs ORDER BY ord")]
    tables["seed_costs"] = _table([{"seed_cost_ord": ord_, **row}
                                   for ord_, row in zip(seed_cost_ords, results.seed_costs)])

    tables["seed_vendors"] = (["vendor", "costs_recorded"], [list(item) for item in results.vendor_counts.items()])
    tables["varieties"] = (["variety", "plantings", "bags_enabled"],
                           [[variety, count, bags] for variety, (count, bags) in results.variety_counts.items()])
    tables["weekly"] = _table(results.weekly)
    tables["budget_weeks"] = _table(results.budget["weeks"])
    tables["budget_bag_sizes"] = _table([{**row, "nominal_soil_cu_ft": results.soil_cu_ft_by_bag_size[row["bag_size_gal"]]}
                                         for row in results.budget["bag_sizes"]])
    tables["summary"] = (["section", "item", "value"], summary_rows(results))
    return tables


def summary_rows(results):
    rows = []
    for item, value in results.price_ratios.items():
        rows.append(["market price ratio", item, value])
    for item, value in {**results.weekly_totals, **results.weekly_summary}.items():
        rows.append(["weekly", item, value])
    for item, value in {**results.budget["bag_totals"], **results.budget["summary"]}.items():
        rows.append(["budget", item, value])
    for kind, figures in results.budget["value"].items():
        for item, value in figures.items():
            rows.append(["harvest value " + kind.replace("_", " "), item, value])
    return rows


def _table(dict_rows):
    columns = list(dict_rows[0]) if dict_rows else []
    return columns, [[row[column] for column in columns] for row in dict_rows]


def update(connection, data_folder, force=False, skip_if_no_plan=False):
    """Bring the stored results up to date and write their text copies.
    Returns {"calculated": bool, "written": [paths of text files that changed], "skipped": why, or None}.
    skip_if_no_plan: for commands that also write shared data (data dump, save); a garden with no plan yet (#113)
    skips the calculation instead of stopping them."""
    try:
        calculated = refresh(connection, force=force)
    except plan_inputs.PlanIncomplete as missing:
        if not skip_if_no_plan:
            raise
        return {"calculated": False, "written": [], "skipped": "plan not calculated: %s" % str(missing).rstrip(".")}
    written = cache.write_text(connection, data_folder)
    return {"calculated": calculated, "written": written, "skipped": None}


def refresh_unless_no_plan(connection, force=False):
    """refresh(), for commands that change only shared data (seed apply, fill, rename; data dump): a garden with no
    plan yet is not an error for them. Returns why the calculation was skipped, or None when it ran (or was current).
    Their data is already committed when this runs, so a failure here must not read as 'nothing was saved'."""
    try:
        refresh(connection, force=force)
    except plan_inputs.PlanIncomplete as missing:
        return "plan not calculated: %s" % str(missing).rstrip(".")
    return None
