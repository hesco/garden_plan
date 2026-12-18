"""Check that every number in one garden report is in another, section by section (#56).

    python3 tests/compare_report_values.py LEGACY.pdf NEW.pdf
    python3 tests/compare_report_values.py BASELINE.json NEW.pdf          # the frozen legacy values
    python3 tests/compare_report_values.py --freeze LEGACY.pdf BASELINE.json LIBREOFFICE_VERSION

The legacy pipeline was removed after 0.29.0 (#56 phase 6). Its last report of the 2027 fixture is kept as values
only, in tests/fixtures/legacy_report_values_2027.json ({section: [distinct values]}), so the new report is still
checked against every value the legacy report printed.

The legacy report (LibreOffice prints) and the new one (garden/report) are laid out differently, so this compares
values, not pages: for each section, every number, money amount, percentage and date printed in the legacy section
must appear in the new section, at the precision the legacy report printed it. Page numbers, the generation time and
the report's own page references are left out. Exit status 1 when a section is missing values.
"""
import collections
import json
import os
import re
import sys

from pypdf import PdfReader

SECTION_TITLES = (                 # (name, pattern that starts the section in either report)
    ("cover", r"AT A GLANCE|At a glance"),
    ("contents", r"^Contents"),
    ("budget", r"Budget\b"),
    ("settings", r"Settings"),
    ("varieties", r"(?i)appendix a"),
    ("read me", r"(?i)appendix b"),
    ("columns", r"(?i)appendix c"),
    ("plantings", r"(?i)appendix d"),
    ("weekly", r"(?i)appendix e"),
)
IGNORED = [
    r"Page \d+ of \d+", r"Report page \d+", r"(?i)variety \d+ of \d+",
    r"Report generated.*?(EST|EDT|UTC|[A-Z]{3,4})\b", r"last saved [^)]*\)", r"built \d{4}-\d{2}-\d{2}",
]
# Text extraction runs neighbouring cells together in the legacy PDF; these "values" are not values
KNOWN_EXTRACTION_ARTIFACTS = {
    "settings": {"0.13371"},      # "0.1337" then "1 US gallon = ..." in the next cell
}
DATE = r"\d{4}-\d{2}-\d{2}"
NUMBER = r"(?:(?<![\w-])-)?\$?(?<![\d.,])\d[\d,]*(?:\.\d+)?%?"     # a minus sign only where it is not a hyphen
TOKEN = re.compile(r"%s|%s" % (DATE, NUMBER))


def page_sections(path, footers):
    """[(section name, page text)] for each page, by the section marker each page carries."""
    pages = [page.extract_text() or "" for page in PdfReader(path).pages]
    named = []
    current = "cover"
    for number, text in enumerate(pages, start=1):
        marker = footers(number, text)
        if marker:
            current = marker
        named.append((current, text))
    return named


def legacy_marker(number, text):
    if number == 1:
        return "cover"
    if number == 2:
        return "contents"
    head = text[:200]
    for name, pattern in reversed(SECTION_TITLES[2:]):
        if re.search(pattern, head):
            return name
    return None


def new_marker(number, text):
    if number == 1:
        return "cover"
    footer = text[-160:]
    labels = {"Contents": "contents", "Budget": "budget", "Settings": "settings", "Appendix A": "varieties",
              "Appendix B": "read me", "Appendix C": "columns", "Appendix D": "plantings", "Appendix E": "weekly"}
    for label, name in labels.items():
        if "· " + label in footer or "· " + label in footer:
            return name
    return None


SPACED_LETTERS = 6


def close_letter_spacing(line):
    """A line as pypdf 5 reads letter-spaced text, put back together (#126): "$ 1 4 . 9 0" -> "$14.90".

    pypdf before 6 puts a space between the characters of text the page spaces out (the report's small-capital
    headings, some tables), and two between its words. A run of three or more one-character pieces is joined up;
    a double space stays a word break. Only a line with letters spaced out is touched: a table row of single digits
    ("0 0 0 0", the Weekly view's bag counts) is a row of values, and stays one."""
    pieces = line.split(" ")
    if sum(1 for piece in pieces if len(piece) == 1 and piece.isalpha()) < SPACED_LETTERS:
        return line
    rebuilt = []
    run = []
    for piece in pieces + [None]:
        if piece is not None and len(piece) == 1:
            run.append(piece)
            continue
        rebuilt.append("".join(run) if len(run) >= 3 else " ".join(run))
        run = []
        if piece is not None:
            rebuilt.append(piece)
    return " ".join(part for part in rebuilt if part != "")


def values(text):
    text = "\n".join(close_letter_spacing(line) for line in text.split("\n"))
    text = text.replace("\ue088", "-").replace("\ue082", ")")     # glyphs a font maps to private-use code points
    text = text.replace("-\n", "-")                       # a date wrapped in a narrow cell: 2028-\n05-31
    # LibreOffice's PDFs lose the hyphens in dates (20271016): put them back
    text = re.sub(r"\b(20\d\d)(\d\d)(\d\d)\b", r"\1-\2-\3", text)
    for pattern in IGNORED:
        text = re.sub(pattern, " ", text)
    return [token for token in TOKEN.findall(text)]


def as_number(token):
    """(value, decimals) for a numeric token; (token, None) for a date."""
    if re.fullmatch(DATE, token):
        return token, None
    plain = token.replace("$", "").replace(",", "").replace("%", "")
    decimals = len(plain.split(".")[1]) if "." in plain else 0
    value = float(plain)
    if token.endswith("%"):
        value /= 100
        decimals += 2
    return value, decimals


def present(token, new_values):
    value, decimals = as_number(token)
    if decimals is None:
        return value in new_values["dates"]
    rounded = round(value, decimals)
    return any(round(candidate, decimals) == rounded for candidate in new_values["numbers"])


def section_values(named_pages):
    by_section = collections.defaultdict(list)
    for name, text in named_pages:
        by_section[name].extend(values(text))
    return by_section


# Plantings row 22's winter delay is 31.5 days, stored as 31.4999...: LibreOffice before 25 rounds it to 31, garden
# and LibreOffice 25 to 32 (#79). With an older LibreOffice the legacy report carries the day-earlier harvest date.
KNOWN_WITH_LIBREOFFICE_24 = {"varieties": {"2027-02-22"}}


def quiet_week_values(data_folder):
    """{"weekly": the dates and ISO week numbers of the weeks with nothing to plant}, from the plan in data_folder.
    The new report leaves those weeks out of Appendix E by design (#277, @hesco, 2026-12-16); exactly their values
    are excused, and nothing else."""
    if not data_folder:
        return {}
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from garden import db, model
    connection = db.connect(data_folder, readonly=True)
    weeks = model.calculate(connection).weekly
    connection.close()
    left_out = set()
    for week in weeks:
        if not week["total_actions"]:
            left_out.add(str(week["week_start"])[:10])
            # the page prints "2027-W16", and the comparison reads its numbers: 2027 and 16
            left_out.update(re.findall(r"\d+", str(week["iso_week"]))[1:])
    return {"weekly": left_out}
OLD_ROUNDING = os.environ.get("GARDEN_OLD_LIBREOFFICE_ROUNDING") == "1"


def legacy_values(path):
    """({section: [values]}, made with LibreOffice before 25?) from a legacy PDF, or from a baseline frozen with
    --freeze (which records the LibreOffice version it was made with)."""
    if path.endswith(".json"):
        with open(path, encoding="utf-8") as baseline:
            frozen = json.load(baseline)
        return frozen["sections"], int(frozen["libreoffice"].split(".")[0]) < 25
    return section_values(page_sections(path, legacy_marker)), OLD_ROUNDING


def freeze(legacy_pdf, baseline_path, libreoffice_version):
    """Write the legacy report's distinct values per section, with where they came from and which LibreOffice
    version printed it (LibreOffice before 25 rounds row 22 differently: KNOWN_WITH_LIBREOFFICE_24)."""
    sections = {name: sorted(set(found)) for name, found in section_values(page_sections(legacy_pdf, legacy_marker)).items()}
    with open(baseline_path, "w", encoding="utf-8") as baseline:
        json.dump({"about": "Distinct values per section of the last legacy report (scripts/build_report.py, removed "
                            "after 0.29.0) of tests/fixtures/garden_plan_2027.ods; made with "
                            "`compare_report_values.py --freeze` (#56 phase 6).",
                   "libreoffice": libreoffice_version, "pypdf": pypdf_version(), "sections": sections}, baseline, indent=1, sort_keys=True)
        baseline.write("\n")
    return 0


def reader_line(legacy_path):
    """Which pypdf read the pages, and which read the frozen values (#126): pypdf 5 and 6 read letter-spaced text
    differently, so a failure names both."""
    frozen_with = None
    if legacy_path.endswith(".json"):
        with open(legacy_path, encoding="utf-8") as baseline:
            frozen_with = json.load(baseline).get("pypdf")
    return "read with pypdf %s (frozen values: pypdf %s)" % (pypdf_version(), frozen_with or "not recorded")


def pypdf_version():
    import pypdf
    return pypdf.__version__


def compare(legacy_path, new_path, data_folder=None):
    print(reader_line(legacy_path))
    left_out = quiet_week_values(data_folder)
    legacy, old_rounding = legacy_values(legacy_path)
    new = section_values(page_sections(new_path, new_marker))
    missing_any = False
    for name, _ in SECTION_TITLES:
        if name == "contents":
            continue                                  # page numbers only: they move with the layout
        new_tokens = new.get(name, [])
        new_values = {"dates": set(), "numbers": []}
        for token in new_tokens:
            value, decimals = as_number(token)
            (new_values["dates"].add(value) if decimals is None else new_values["numbers"].append(value))
        legacy_tokens = sorted(set(legacy.get(name, [])))
        artifacts = set(KNOWN_EXTRACTION_ARTIFACTS.get(name, set()))
        if old_rounding:
            artifacts |= KNOWN_WITH_LIBREOFFICE_24.get(name, set())
        missing = [token for token in legacy_tokens if token not in artifacts and not present(token, new_values)
                   and token not in left_out.get(name, set())]
        status = "ok" if not missing else "%d missing" % len(missing)
        print("%-10s legacy %4d distinct values, new %4d: %s" % (name, len(legacy_tokens), len(set(new_tokens)), status))
        if missing:
            missing_any = True
            print("           missing: %s" % " ".join(missing[:40]))
    return 1 if missing_any else 0


if __name__ == "__main__":
    if sys.argv[1] == "--freeze":
        sys.exit(freeze(sys.argv[2], sys.argv[3], sys.argv[4]))
    sys.exit(compare(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None))
