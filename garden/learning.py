"""Garden education (#106): a curated library of links to videos and articles, filed by subject, and the lessons that
fit your own plan this month and next.

garden links and never hosts: a resource is a URL plus a description written for garden by a person (never the
creator's text), with who reviewed it and when. learning_index files a resource under any number of subjects, each a
(kind, value) pair: topic, crop, family, variety, month (1-12), skill, space or anchor. A new kind needs no schema
change.

Subjects inherit: a variety's lessons include its crop's and its plant family's (crop_families), so a video on
brassicas shows up for Kale 'Dwarf Siberian'. Nothing here reaches the network: `add` records what a person gives it
(rule 7).
"""
import calendar
import dataclasses
import datetime
import re
import time

from . import db, paths, plant, plant_list
from .db import GardenError
from .model.shopping import crop_of

KINDS = ("topic", "crop", "family", "variety", "month", "skill", "space", "anchor")


@dataclasses.dataclass
class Resource:
    resource_id: str
    title: str
    url: str
    source: str
    length_minutes: object
    language: str
    description: str
    description_by: str
    reviewed_by: str
    reviewed_on: str
    filed_under: list          # [(kind, value)]


@dataclasses.dataclass
class Lesson:
    """A resource, and why it is shown here: the subject it matched ('crop: kale', 'family: Brassicaceae')."""
    resource: Resource
    because: str


@dataclasses.dataclass
class MonthLessons:
    month: int
    month_name: str
    plan_actions: list         # [(variety, action date)] in this month, from your plan
    lessons: list              # [Lesson]


# ============================================================================================ reading the library
def all_resources(connection):
    """{resource_id: Resource}, each with the subjects it is filed under."""
    filed = {}
    for resource_id, kind, value in connection.execute(
            "SELECT resource_id, kind, value FROM learning_index ORDER BY resource_id, kind, value"):
        filed.setdefault(resource_id, []).append((kind, str(value)))

    cursor = connection.execute("SELECT * FROM learning_resources ORDER BY title")
    names = [column[0] for column in cursor.description]
    resources = {}
    for values in cursor:
        row = dict(zip(names, values))
        resources[row["resource_id"]] = Resource(filed_under=filed.get(row["resource_id"], []), **row)
    return resources


def family_of_crop(connection, crop):
    row = connection.execute("SELECT family FROM crop_families WHERE crop = ?", (crop.lower(),)).fetchone()
    return row[0] if row else None


def subjects_of_variety(connection, variety, reference_path):
    """[(kind, value)] a variety inherits lessons from: itself, its crop, its plant family (most specific first)."""
    subjects = [("variety", variety)]
    try:
        template_crop, _ = plant.resolve(connection, variety, reference_path)
        crop = crop_of(template_crop)
    except GardenError:
        crop = crop_of(variety)
    subjects.append(("crop", crop))

    family = family_of_crop(connection, crop)
    if family:
        subjects.append(("family", family))
    return subjects


def lessons_for(resources, subjects):
    """[Lesson] filed under any of the subjects, each resource once, in the order of the subjects."""
    lessons, seen = [], set()
    for kind, value in subjects:
        for resource in resources.values():
            if resource.resource_id in seen:
                continue
            filed = [(filed_kind, normalised(filed_value)) for filed_kind, filed_value in resource.filed_under]
            if (kind, normalised(value)) in filed:
                lessons.append(Lesson(resource, "%s: %s" % (kind, value)))
                seen.add(resource.resource_id)
    return lessons


def normalised(text):
    return re.sub(r"\s+", " ", str(text or "")).strip().lower()


# ============================================================================================ the questions
def lessons_about(connection, subject, reference_path):
    """`garden learn about SUBJECT`: a variety (with its crop and family), a crop (with its family), a family, or a
    topic. Returns (what the subject was taken as, [Lesson])."""
    resources = all_resources(connection)
    varieties = {name for (name,) in connection.execute("SELECT variety FROM varieties")}

    if subject in varieties:
        return "variety", lessons_for(resources, subjects_of_variety(connection, subject, reference_path))

    crop_family = family_of_crop(connection, subject)
    filed_crops = {normalised(value) for resource in resources.values() for kind, value in resource.filed_under
                   if kind == "crop"}
    if crop_family or normalised(subject) in filed_crops:
        subjects = [("crop", subject)] + ([("family", crop_family)] if crop_family else [])
        return "crop", lessons_for(resources, subjects)

    for kind in ("family", "topic", "skill", "space"):
        lessons = lessons_for(resources, [(kind, subject)])
        if lessons:
            return kind, lessons
    if is_known_family(connection, subject):
        return "family", []                     # a family garden knows, with nothing filed under it yet
    return "subject", []


def is_known_family(connection, name):
    row = connection.execute("SELECT 1 FROM crop_families WHERE lower(family) = ?", (normalised(name),)).fetchone()
    return row is not None


def lessons_now(data_folder, today=None):
    """`garden learn now`: for this month and next, the varieties your plan acts on (sow, transplant, plant) and the
    lessons for them, plus anything filed under that month. [MonthLessons, MonthLessons]."""
    today = today or datetime.date.today()
    reference_path = paths.crop_reference(data_folder)
    connection = db.connect(data_folder)
    try:
        plantings = plant_list.list_plantings(connection, enabled=True, dates=True)
        resources = all_resources(connection)
        months = []
        for month_start in (today.replace(day=1), next_month(today)):
            actions = sorted({(planting["species_variety"].split(" — ")[0], planting["action_date"])
                              for planting in plantings
                              if in_month(planting["action_date"], month_start)}, key=lambda action: action[1])
            subjects = [("month", str(month_start.month))]
            for variety, _ in actions:
                subjects += subjects_of_variety(connection, variety, reference_path)
            months.append(MonthLessons(month_start.month, calendar.month_name[month_start.month], actions,
                                       lessons_for(resources, subjects)))
    finally:
        connection.close()
    return months


def next_month(day):
    first = day.replace(day=1)
    return (first + datetime.timedelta(days=32)).replace(day=1)


def in_month(day, month_start):
    if isinstance(day, str):
        day = datetime.date.fromisoformat(day[:10]) if day else None
    return bool(day) and day.year == month_start.year and day.month == month_start.month


# ============================================================================================ adding to the library
def add_resource(connection, url, title, description, reviewed_by, filed_under, source=None, length_minutes=None,
                 language="en", today=None):
    """Record a resource a person chose and described (garden fetches nothing). filed_under: [(kind, value)].
    Returns its resource_id."""
    if not re.match(r"https?://", url or ""):
        raise GardenError("the link must start with http:// or https://")
    if not (title or "").strip() or not (description or "").strip():
        raise GardenError("a resource needs a title and a description written for garden (not the creator's text)")
    if not filed_under:
        raise GardenError("file it under at least one subject: --topic, --crop, --family, --variety, --month ...")
    for kind, value in filed_under:
        if kind not in KINDS:
            raise GardenError("unknown kind %r; kinds: %s" % (kind, ", ".join(KINDS)))
        if kind == "month" and str(value) not in {str(number) for number in range(1, 13)}:
            raise GardenError("a month is 1 to 12, not %r" % value)
    if connection.execute("SELECT 1 FROM learning_resources WHERE url = ?", (url,)).fetchone():
        raise GardenError("that link is already in the library")

    resource_id = unused_id(connection, slug(title))
    with connection:
        connection.execute(
            "INSERT INTO learning_resources (resource_id, title, url, source, length_minutes, language, description, "
            "description_by, reviewed_by, reviewed_on) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (resource_id, title.strip(), url, source, length_minutes, language, description.strip(),
             "written for garden by %s" % reviewed_by, reviewed_by, (today or datetime.date.today()).isoformat()))
        connection.executemany("INSERT OR IGNORE INTO learning_index (resource_id, kind, value) VALUES (?, ?, ?)",
                               [(resource_id, kind, str(value).strip()) for kind, value in filed_under])
    return resource_id


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "resource"


def unused_id(connection, wanted):
    candidate, number = wanted, 2
    while connection.execute("SELECT 1 FROM learning_resources WHERE resource_id = ?", (candidate,)).fetchone():
        candidate = "%s-%d" % (wanted, number)
        number += 1
    return candidate


# ============================================================================================ link health
@dataclasses.dataclass
class LinkCheck:
    resource: Resource
    state: str          # ok · moved · gone · refused · not checked · failed
    detail: str


def check_links(connection, link_status, allowed, pause_seconds=2.0, say=None):
    """[LinkCheck] for every resource, run when a person asks (`garden learn check`, rule 7): robots.txt honoured,
    one request per link, a pause between them. link_status(url) -> (HTTP status, final URL); allowed(url) -> bool
    (webfetch's, passed in so tests need no network)."""
    checks = []
    for number, resource in enumerate(all_resources(connection).values()):
        if number:
            time.sleep(pause_seconds)
        checks.append(check_one(resource, link_status, allowed))
        if say:
            say("%-11s %s" % (checks[-1].state, resource.url))
    return checks


def check_one(resource, link_status, allowed):
    if not allowed(resource.url):
        return LinkCheck(resource, "not checked", "the site's robots.txt asks automated tools not to; open it yourself")
    try:
        status, final_url = link_status(resource.url)
    except Exception as error:                      # network down, DNS, TLS: say what happened, check the rest
        return LinkCheck(resource, "failed", str(error))

    if status in (404, 410):
        return LinkCheck(resource, "gone", "HTTP %d: find a replacement or remove it" % status)
    if status in (401, 403, 429, 503):
        return LinkCheck(resource, "refused", "HTTP %d: the site refuses automated checks; open it yourself" % status)
    if status is None or status >= 400:
        return LinkCheck(resource, "failed", "HTTP %s" % status)
    if final_url.rstrip("/") != resource.url.rstrip("/"):
        return LinkCheck(resource, "moved", "now at %s" % final_url)
    return LinkCheck(resource, "ok", "HTTP %d" % status)
