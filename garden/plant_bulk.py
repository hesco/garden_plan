"""Act on several plantings at once (#479): resize them, disable them in the plan, or remove them from it. The Plan
page's checkboxes come here, through POST /api/v1/plantings/bulk.

@hesco, in chat, 2026-12-21 15:52: "two options then, `disable in plan`, `remove from plan`". Disabling sets 0 bags
and keeps the rows; removing takes the rows out of the plan. Neither touches the crops, varieties or planting windows,
so the finder adds a planting back."""
from . import db, history, model, plant_bags
from .db import GardenError

ACTIONS = ("resize", "disable", "remove")


def apply(data_folder, action, plantings, bags=None):
    """Do action to each planting ({"planting_id", "planting_number"}; a start-indoors row and its transplant share
    both, so they change together). Returns {"action", "plantings", "bags", "snapshot"}."""
    if action not in ACTIONS:
        raise GardenError("the action is one of %s, not %r" % (", ".join(ACTIONS), action))

    chosen = sorted({(planting["planting_id"], int(planting["planting_number"])) for planting in plantings or []})
    if not chosen:
        raise GardenError("check at least one planting first")

    new_bags = bags_for(action, bags)
    snapshot = snapshot_before(data_folder, action, len(chosen), new_bags)

    connection = db.connect(data_folder)
    try:
        db.backup(db.db_path(data_folder), data_folder, "before-" + action)
        for planting_id, planting_number in chosen:
            if action == "remove":
                with connection:
                    connection.execute("DELETE FROM plantings WHERE planting_id = ? AND planting_number = ?",
                                       (planting_id, planting_number))
            else:
                plant_bags.set_bags(connection, planting_id, new_bags, planting_number)
        model.refresh(connection)
    finally:
        connection.close()

    return {"action": action, "plantings": len(chosen), "bags": new_bags, "snapshot": snapshot}


def bags_for(action, bags):
    """The bags each planting gets: the number asked for when resizing, 0 when disabling, none when removing."""
    if action == "disable":
        return 0.0
    if action == "remove":
        return None

    try:
        new_bags = float(bags)
    except (TypeError, ValueError):
        raise GardenError("resizing needs a number of bags")
    if new_bags <= 0:
        raise GardenError("resize to 1 bag or more; Disable in plan sets 0")
    return new_bags


def snapshot_before(data_folder, action, count, new_bags):
    """Keep the plan in its history first, so the change can be undone from the History page (#356). The snapshot's
    id, or None when history isn't available or nothing had changed since the last one."""
    if not history.available():
        return None

    what = {"resize": "resizing %d planting(s) to %g bag(s)" % (count, new_bags or 0),
            "disable": "disabling %d planting(s)" % count,
            "remove": "removing %d planting(s) from the plan" % count}[action]
    kept = history.save_now(data_folder, "before " + what)
    return kept["id"] if kept else None
