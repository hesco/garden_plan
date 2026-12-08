"""Write a garden workbook without LibreOffice (#13, phase 2).

`garden sheet build` used to drive LibreOffice through UNO. This module does the same edits on the template's own
XML, with the standard library only, so everything the template carries (styles, charts, conditional formats, the
GardenPairs macro) passes through untouched:

- `OdsDocument` opens an .ods, gives access to sheets, rows and cells, and saves it back.
- `build_workbook_odf` is `sheet.build` without UNO: rows resized to the database, per-row formulas copied from the
  prototype row with their row numbers shifted (`odsformula.shift_formula`), input values written, estimates marked
  orange italic (rule 8), Settings and the views' start dates filled in, the build stamp recorded.

No formula results are stored: LibreOffice trusts a stored result whoever wrote the file, so the writer removes them
all and LibreOffice calculates every formula when it opens the workbook.
"""
import copy
import datetime
import io
import json
import re
import shutil
import os
import zipfile
import xml.etree.ElementTree as ElementTree

from . import odsformula, schema, textio
from .db import GardenError

NAMESPACES = {
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    "style": "urn:oasis:names:tc:opendocument:xmlns:style:1.0",
    "fo": "urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0",
    "meta": "urn:oasis:names:tc:opendocument:xmlns:meta:1.0",
    "calcext": "urn:org:documentfoundation:names:experimental:calc:xmlns:calcext:1.0",
}
OFFICE, TABLE, TEXT, STYLE, FO, META, CALCEXT = ("{%s}" % NAMESPACES[prefix] for prefix in
                                                 ("office", "table", "text", "style", "fo", "meta", "calcext"))

CELL_TAGS = (TABLE + "table-cell", TABLE + "covered-table-cell")
VALUE_ATTRIBUTES = [OFFICE + name for name in ("value-type", "value", "date-value", "time-value", "boolean-value",
                                                "string-value", "currency")] + [CALCEXT + "value-type"]
ESTIMATE_COLOUR = "#c55a11"           # sheet.ORANGE: inherited or derived values (rule 8)
GENERATOR = "garden"          # must not name LibreOffice or OpenOffice: then LibreOffice recalculates on open


# ================================================================================================ the document
class OdsDocument:
    """An .ods held in memory: content.xml and meta.xml parsed, every other part kept as bytes."""

    def __init__(self, path):
        with zipfile.ZipFile(path) as archive:
            self.parts = {info.filename: archive.read(info.filename) for info in archive.infolist()}
            self.part_order = [info.filename for info in archive.infolist()]
        self.content_namespaces = declared_namespaces(self.parts["content.xml"])
        self.meta_namespaces = declared_namespaces(self.parts["meta.xml"])
        self.styles_namespaces = declared_namespaces(self.parts["styles.xml"])
        self.content = parse(self.parts["content.xml"])
        self.meta = parse(self.parts["meta.xml"])
        self.styles = parse(self.parts["styles.xml"])
        self._sheets = {}

    def sheet(self, name):
        if name not in self._sheets:
            for table in self.content.iter(TABLE + "table"):
                if table.get(TABLE + "name") == name:
                    self._sheets[name] = Sheet(table)
                    break
            else:
                raise GardenError("the workbook has no sheet %r" % name)
        return self._sheets[name]

    def has_sheet(self, name):
        return any(table.get(TABLE + "name") == name for table in self.content.iter(TABLE + "table"))

    def set_user_property(self, name, value):
        office_meta = self.meta.find(OFFICE + "meta")
        for element in office_meta.iter(META + "user-defined"):
            if element.get(META + "name") == name:
                element.text = value
                return
        element = ElementTree.SubElement(office_meta, META + "user-defined", {META + "name": name})
        element.text = value

    def user_property(self, name):
        for element in self.meta.iter(META + "user-defined"):
            if element.get(META + "name") == name:
                return element.text or ""
        return None

    def set_generator(self, text):
        """LibreOffice recalculates on open a document another program generated: say so here."""
        office_meta = self.meta.find(OFFICE + "meta")
        generator = office_meta.find(META + "generator")
        if generator is None:
            generator = ElementTree.SubElement(office_meta, META + "generator")
        generator.text = text

    def add_cell_style(self, display_name, background):
        """A named cell style (in styles.xml) with a background colour, unless one with that name is there."""
        office_styles = self.styles.find(OFFICE + "styles")
        for style in office_styles.findall(STYLE + "style"):
            if display_name in (style.get(STYLE + "display-name"), style.get(STYLE + "name")):
                return
        internal_name = display_name.replace("_", "_5f_")              # how LibreOffice writes an underscore
        style = ElementTree.SubElement(office_styles, STYLE + "style", {
            STYLE + "name": internal_name, STYLE + "display-name": display_name,
            STYLE + "family": "table-cell", STYLE + "parent-style-name": "Default"})
        ElementTree.SubElement(style, STYLE + "table-cell-properties", {FO + "background-color": background})

    def automatic_styles(self):
        return self.content.find(OFFICE + "automatic-styles")

    def save(self, path):
        """Write the .ods: mimetype first and uncompressed (the ODF rule), the edited XML, every other part as read."""
        self.parts["content.xml"] = serialise(self.content, self.content_namespaces)
        self.parts["meta.xml"] = serialise(self.meta, self.meta_namespaces)
        self.parts["styles.xml"] = serialise(self.styles, self.styles_namespaces)
        temporary = path + ".writing"
        with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(zipfile.ZipInfo("mimetype"), self.parts["mimetype"], compress_type=zipfile.ZIP_STORED)
            for name in self.part_order:
                if name != "mimetype":
                    archive.writestr(name, self.parts[name])
        os.replace(temporary, path)


def declared_namespaces(xml_bytes):
    """[(prefix, uri)] declared in a part, in order: written back even when unused, because formulas name `of:` and
    `ooow:` inside attribute values, where ElementTree cannot see them."""
    declared = []
    for _event, (prefix, uri) in ElementTree.iterparse(io.BytesIO(xml_bytes), events=["start-ns"]):
        if (prefix, uri) not in declared:
            declared.append((prefix, uri))
    return declared


def parse(xml_bytes):
    for prefix, uri in declared_namespaces(xml_bytes):
        ElementTree.register_namespace(prefix, uri)
    return ElementTree.fromstring(xml_bytes)


def serialise(root, namespaces):
    """The element as XML bytes, with every namespace the original declared also declared on the root."""
    xml = ElementTree.tostring(root, encoding="unicode")
    root_tag_end = xml.index(">")
    root_tag = xml[:root_tag_end]
    missing = ['xmlns:%s="%s"' % (prefix, uri) for prefix, uri in namespaces
               if prefix and ('xmlns:%s="' % prefix) not in root_tag]
    if missing:
        xml = root_tag + " " + " ".join(missing) + xml[root_tag_end:]
    return ('<?xml version="1.0" encoding="UTF-8"?>\n' + xml).encode("utf-8")


# ================================================================================================ sheets, rows, cells
class Sheet:
    """Rows of one table:table, addressed by 0-based index. Repeated rows and cells are split only when a caller
    needs one of them on its own."""

    def __init__(self, table):
        self.table = table

    def rows(self):
        """[(row element, its parent)] in document order, descending into header-row and row groups; a repeated run
        is one entry."""
        return list(iter_rows(self.table))

    def expand_rows(self, last_index):
        """Split repeated rows so that rows 0..last_index are one element each; add empty rows if the sheet is
        shorter. Returns [(row, parent)] for rows 0..last_index."""
        expanded = []
        for row, parent in self.rows():
            if len(expanded) > last_index:
                break
            needed = last_index + 1 - len(expanded)
            repeat = int(row.get(TABLE + "number-rows-repeated", 1))
            if repeat == 1:
                expanded.append((row, parent))
                continue
            take = min(repeat, needed)
            split_repeated(parent, row, TABLE + "number-rows-repeated", take)
            row.attrib.pop(TABLE + "number-rows-repeated", None)
            position = list(parent).index(row)
            expanded.append((row, parent))
            for offset in range(1, take):
                duplicate = copy.deepcopy(row)
                parent.insert(position + offset, duplicate)
                expanded.append((duplicate, parent))

        while len(expanded) <= last_index:
            row = ElementTree.SubElement(self.table, TABLE + "table-row")
            ElementTree.SubElement(row, TABLE + "table-cell")
            expanded.append((row, self.table))
        return expanded[:last_index + 1]

    def column_default_style(self, column_index):
        """The default cell style of a column (its number format, for instance), or None."""
        column = 0
        for element in self.table.iter(TABLE + "table-column"):
            repeat = int(element.get(TABLE + "number-columns-repeated", 1))
            if column + repeat > column_index:
                return element.get(TABLE + "default-cell-style-name")
            column += repeat
        return None

    def row(self, index):
        return self.expand_rows(index)[index][0]

    def cell(self, row_index, column_index):
        return row_cell(self.row(row_index), column_index)

    def cell_by_reference(self, reference):
        """'B12' -> the cell element."""
        match = re.match(r"^\$?([A-Z]+)\$?(\d+)$", reference)
        column = 0
        for letter in match.group(1):
            column = column * 26 + ord(letter) - 64
        return self.cell(int(match.group(2)) - 1, column - 1)


ROW_CONTAINERS = (TABLE + "table-header-rows", TABLE + "table-rows", TABLE + "table-row-group")


def iter_rows(container):
    """(row, parent) in document order."""
    for child in container:
        if child.tag == TABLE + "table-row":
            yield child, container
        elif child.tag in ROW_CONTAINERS:
            yield from iter_rows(child)


def split_repeated(parent, element, attribute, keep):
    """Leave `keep` repetitions on element and move the rest to a copy right after it."""
    repeat = int(element.get(attribute, 1))
    if repeat <= keep:
        return
    rest = copy.deepcopy(element)
    rest.set(attribute, str(repeat - keep))
    element.set(attribute, str(keep))
    parent.insert(list(parent).index(element) + 1, rest)


def row_cell(row, column_index):
    """The cell element at column_index, splitting a run of repeated cells if needed; empty cells are added when the
    row is shorter."""
    column = 0
    for cell in list(row):
        if cell.tag not in CELL_TAGS:
            continue
        repeat = int(cell.get(TABLE + "number-columns-repeated", 1))
        if column + repeat > column_index:
            before = column_index - column
            if before:
                split_repeated(row, cell, TABLE + "number-columns-repeated", before)
                cell = list(row)[list(row).index(cell) + 1]
            split_repeated(row, cell, TABLE + "number-columns-repeated", 1)
            cell.attrib.pop(TABLE + "number-columns-repeated", None)
            return cell
        column += repeat
    while column < column_index:
        ElementTree.SubElement(row, TABLE + "table-cell")
        column += 1
    return ElementTree.SubElement(row, TABLE + "table-cell")


def is_formula(cell):
    return cell.get(TABLE + "formula") is not None


def clear_value(cell):
    """Remove the value and its displayed text; keep the style, the formula and any comment."""
    for attribute in VALUE_ATTRIBUTES:
        cell.attrib.pop(attribute, None)
    for child in list(cell):
        if child.tag == TEXT + "p":
            cell.remove(child)


def set_text(cell, text):
    clear_value(cell)
    cell.set(OFFICE + "value-type", "string")
    cell.set(CALCEXT + "value-type", "string")
    paragraph = ElementTree.Element(TEXT + "p")
    paragraph.text = text
    comments = sum(1 for child in cell if child.tag == OFFICE + "annotation")
    cell.insert(comments, paragraph)          # ODF order: a comment first, then the text


def set_number(cell, number):
    clear_value(cell)
    cell.set(OFFICE + "value-type", "float")
    cell.set(OFFICE + "value", repr(float(number)))
    cell.set(CALCEXT + "value-type", "float")


def set_date(cell, iso_date):
    clear_value(cell)
    cell.set(OFFICE + "value-type", "date")
    cell.set(OFFICE + "date-value", iso_date)
    cell.set(CALCEXT + "value-type", "date")


def write_value(cell, value, date=False, text=False):
    """The same choice as sheet._set: text, a date (from an ISO string) or a number. None leaves the cell empty."""
    if value is None:
        clear_value(cell)
        return
    if text or isinstance(value, str) and not (date and ISO_DATE.match(value)):
        set_text(cell, value if isinstance(value, str) else textio.fmt(value))
    elif date and isinstance(value, str):
        set_date(cell, value)
    else:
        set_number(cell, float(value))


ISO_DATE = re.compile(r"^\d{4}-\d\d-\d\d$")


# ================================================================================================ estimate marker
class EstimateStyles:
    """Orange italic versions of the cell styles in use (rule 8), made once each as automatic styles, so a date or
    number format the cell had is kept."""

    def __init__(self, document):
        self.document = document
        self.made = {}
        self.automatic = {style.get(STYLE + "name"): style for style in document.automatic_styles()
                          if style.tag == STYLE + "style"}

    def mark(self, cell, worksheet, column_index):
        original = (cell.get(TABLE + "style-name") or worksheet.column_default_style(column_index) or "Default")
        cell.set(TABLE + "style-name", self.estimate_style(original))

    def estimate_style(self, original):
        if original in self.made:
            return self.made[original]

        name = "garden-estimate-%d" % (len(self.made) + 1)
        if original in self.automatic:
            style = copy.deepcopy(self.automatic[original])
            style.set(STYLE + "name", name)
        else:
            style = ElementTree.Element(STYLE + "style", {STYLE + "name": name, STYLE + "family": "table-cell",
                                                          STYLE + "parent-style-name": original})
        text_properties = style.find(STYLE + "text-properties")
        if text_properties is None:
            text_properties = ElementTree.SubElement(style, STYLE + "text-properties")
        text_properties.set(FO + "color", ESTIMATE_COLOUR)
        text_properties.set(FO + "font-style", "italic")
        text_properties.set(STYLE + "font-style-asian", "italic")
        text_properties.set(STYLE + "font-style-complex", "italic")
        self.document.automatic_styles().append(style)
        self.made[original] = name
        return name


# ================================================================================================ the build
def build_workbook_odf(connection, template, destination, report, plan_texts=()):
    """sheet.build without LibreOffice. Returns the build stamp. report: a list the steps append notes to."""
    from . import sheet

    document = OdsDocument(template)
    template_property = document.user_property(sheet.PROP_TEMPLATE)
    if template_property is None:
        raise GardenError("%s is not a garden template (run `garden sheet template WORKBOOK.ods`)" % template)
    layout = json.loads(template_property)["layout"]
    limits = sheet.range_limits(template)
    provenance = provenance_by_cell(connection)
    estimates = EstimateStyles(document)

    for table_name, table_layout in layout.items():
        if table_name == "sheet_inputs":
            continue
        rows = sheet._table_rows(connection, table_name)
        end = write_table(document, table_name, table_layout, rows, limits, provenance, estimates, report)
        if table_name == "plantings":
            plantings_extras(document, table_layout, end, limits)

    write_settings(document, connection, report)
    write_sheet_inputs(document, connection)
    write_plan_texts(document, plan_texts, report)

    drop_cached_results(document)
    store_results(document, connection, layout, report)

    stamp = sheet.db_hash(connection)
    document.set_user_property(sheet.PROP_BUILD, stamp)
    document.set_generator(GENERATOR)
    os.makedirs(os.path.dirname(os.path.abspath(destination)) or ".", exist_ok=True)
    document.save(destination)
    return stamp


def drop_cached_results(document):
    """Remove every formula's stored result. LibreOffice trusts a stored result, whoever wrote the file, so the
    template's results (made from cleared inputs) would show until something changed; without them it calculates
    every formula when it opens the workbook."""
    for cell in document.content.iter(TABLE + "table-cell"):
        if is_formula(cell):
            clear_value(cell)


def store_results(document, connection, layout, report):
    """garden/model's values in the formula cells it calculates (odsresults); a formula it does not calculate yet
    is left without a result and listed in the report."""
    from . import model, odsresults
    odsresults.store_model_results(document, model.calculate(connection), layout)
    missing = {}
    for table in document.content.iter(TABLE + "table"):
        for cell in table.iter(TABLE + "table-cell"):
            if is_formula(cell) and not odsresults.has_result(cell):
                name = table.get(TABLE + "name")
                missing[name] = missing.get(name, 0) + 1
    for sheet_name, count in sorted(missing.items()):
        report.append("%s: %d formula(s) without a stored result (LibreOffice calculates them when needed)"
                      % (sheet_name, count))


def provenance_by_cell(connection):
    return {(table, key, column): (provenance, source) for table, key, column, provenance, source in
            connection.execute('SELECT table_name, key, "column", provenance, source FROM provenance')}


def write_table(document, table_name, table_layout, rows, limits, provenance, estimates, report):
    """Resize the table to the rows, copy the prototype row's formulas to every row, write the inputs. Returns the
    last data row index."""
    from . import sheet

    sheet_name = table_layout["sheet"]
    worksheet = document.sheet(sheet_name)
    first, last = table_layout["first"], table_layout["last"]
    needed_last = first + len(rows) - 1

    limit = limits.get(sheet_name)
    if limit is not None and needed_last + 1 > limit:
        raise GardenError("%s: %d rows do not fit; formulas elsewhere read rows %d-%d only"
                          % (sheet_name, len(rows), first + 1, limit))

    end = resize_table(worksheet, table_name, table_layout, needed_last, report)
    write_inputs(worksheet, table_name, table_layout, rows, end, provenance, estimates)
    return end


def resize_table(worksheet, table_name, table_layout, needed_last, report):
    """Copy the prototype row (the template's last data row) the way `copyRange` did, so all rows carry its formulas:
    rows the template had get its formula cells; rows added below get every cell of the table's columns. Cells to the
    right of the table are left alone (Market Prices keeps a statistics block there). Fewer rows than the template:
    the surplus rows go, except on Market Prices, whose rows the block needs. Returns the last data row index."""
    from . import sheet

    sheet_name = table_layout["sheet"]
    first, last, span = table_layout["first"], table_layout["last"], table_layout["span"]
    keep_rows = table_name in sheet.KEEP_ROWS
    end = max(last, needed_last) if keep_rows else max(needed_last, first)

    expanded = worksheet.expand_rows(max(last, end))
    prototype = copy.deepcopy(expanded[last][0])
    prototype_cells = {column: row_cell(prototype, column) for column in range(span + 1)}

    for index in range(first, end + 1):
        row, _ = expanded[index]
        columns = table_layout["formula_cols"] if index <= last else range(span + 1)
        for column in columns:
            replace_cell(row, column, shifted_cell(prototype_cells[column], index - last))
        if index > last and prototype.get(TABLE + "style-name"):
            row.set(TABLE + "style-name", prototype.get(TABLE + "style-name"))

    removed = remove_leftover_rows(worksheet, max(last, end) + 1)
    if removed:
        report.append("%s: %d leftover formula row(s) below the table removed (no data in them)" % (sheet_name,
                                                                                                  removed))

    if not keep_rows and end < last:
        for index in range(end + 1, last + 1):
            row, parent = expanded[index]
            parent.remove(row)
        report.append("%s: %d row(s), %d template row(s) removed" % (sheet_name, needed_last - first + 1, last - end))
    elif needed_last > last:
        report.append("%s: added %d formula row(s) below the template's %d" % (sheet_name, needed_last - last,
                                                                              last - first + 1))
    return end


def remove_leftover_rows(worksheet, first_index):
    """Rows directly below a table that hold formulas but no key (a table that once was longer): a workbook garden
    writes has to store every formula's result, and these rows have no data to calculate from."""
    expanded = worksheet.expand_rows(first_index + 20)
    removed = 0
    for row, parent in expanded[first_index:]:
        cells = [cell for cell in row if cell.tag in CELL_TAGS]
        has_formula = any(is_formula(cell) for cell in cells)
        key_text = cell_text(cells[0]) if cells else ""
        if not has_formula or key_text:
            break
        parent.remove(row)
        removed += 1
    return removed


def shifted_cell(prototype_cell, row_offset):
    """A copy of one prototype cell as it reads row_offset rows further down; no stored result."""
    duplicate = copy.deepcopy(prototype_cell)
    formula = duplicate.get(TABLE + "formula")
    if formula is not None:
        duplicate.set(TABLE + "formula", odsformula.shift_formula(formula, row_offset))
        clear_value(duplicate)
    return duplicate


def replace_cell(row, column_index, new_cell):
    old_cell = row_cell(row, column_index)
    position = list(row).index(old_cell)
    row.remove(old_cell)
    row.insert(position, new_cell)


def write_inputs(worksheet, table_name, table_layout, rows, end, provenance, estimates):
    """Clear the input columns on every data row, then write the database rows; estimates get the orange italic."""
    from . import sheet

    first = table_layout["first"]
    dates = set(sheet.SHEET_TABLES[table_name][2])
    text_only = table_name in sheet.TEXT_ONLY

    for row_index in range(first, end + 1):
        for column_index in table_layout["inputs"].values():
            clear_value(worksheet.cell(row_index, column_index))

    for offset, record in enumerate(rows):
        row_index = first + offset
        for column, column_index in table_layout["inputs"].items():
            value = record.get(column)
            cell = worksheet.cell(row_index, column_index)
            is_text = text_only or (column in schema.TEXT_COLS and column not in dates)
            write_value(cell, value, date=column in dates, text=is_text)
            if value is not None and is_estimate(table_name, record, column, provenance):
                estimates.mark(cell, worksheet, column_index)


def is_estimate(table_name, record, column, provenance):
    from . import sheet
    if table_name in ("varieties", "market_prices"):
        found = provenance.get((table_name, record["variety"], column))
        return bool(found) and found[0] == "estimated" and sheet.is_estimate_style(found[1])
    if table_name == "seed_costs" and column == "seed_count":
        return "seed_count ESTIMATED" in (record.get("notes") or "")
    return False


def plantings_extras(document, table_layout, end, limits):
    """What sheet.build adds to Plantings besides its rows: pair_check over every row (its ranges reach the end of
    what other sheets read), the status dropdown and its help text, and the draft highlight."""
    from . import sheet
    worksheet = document.sheet(table_layout["sheet"])
    limit = limits.get(table_layout["sheet"])
    range_last = (limit - 1) if limit else end
    header = worksheet.row(table_layout["header_row"])
    names = [cell_text(row_cell(header, column)) for column in range(table_layout["span"] + 1)]

    write_pair_check(worksheet, table_layout, names, end, range_last)
    status_dropdown(document, worksheet, table_layout, end)
    draft_highlight(document, worksheet, table_layout, range_last)

    if document.has_sheet("Columns"):
        columns_sheet = document.sheet("Columns")
        for row_index in range(400):
            name_cell = cell_text(columns_sheet.cell(row_index, 0))
            if name_cell == "status" and "tracker" in cell_text(columns_sheet.cell(row_index, 2)):
                set_text(columns_sheet.cell(row_index, 2), sheet.STATUS_HELP)
                break


def status_dropdown(document, worksheet, table_layout, end):
    """The status column lists schema.STATUS_ORDER on every data row (sheet._status_list). The template's own
    validation on that column is reused, with its list brought up to date; one is made if there is none."""
    status_column = table_layout["inputs"]["status"]
    first = table_layout["first"]
    status_list = ";".join('&quot;%s&quot;' % status for status in schema.STATUS_ORDER).replace("&quot;", '"')

    name = None
    for row_index in range(first, end + 1):
        name = worksheet.cell(row_index, status_column).get(TABLE + "content-validation-name") or name
    validations = document.content.find(OFFICE + "body").find(OFFICE + "spreadsheet").find(
        TABLE + "content-validations")
    if validations is None:
        spreadsheet = document.content.find(OFFICE + "body").find(OFFICE + "spreadsheet")
        validations = ElementTree.Element(TABLE + "content-validations")
        spreadsheet.insert(0, validations)
    validation = next((element for element in validations if element.get(TABLE + "name") == name), None)
    if validation is None:
        name = "garden_status"
        validation = ElementTree.SubElement(validations, TABLE + "content-validation", {TABLE + "name": name})
    validation.set(TABLE + "condition", "of:cell-content-is-in-list(%s)" % status_list)
    validation.set(TABLE + "allow-empty-cell", "true")
    validation.set(TABLE + "display-list", "unsorted")

    for row_index in range(first, end + 1):
        worksheet.cell(row_index, status_column).set(TABLE + "content-validation-name", name)


def draft_highlight(document, worksheet, table_layout, range_last):
    """sheet._draft_highlight without UNO: the rule AND($status="new";N($bags)=0) -> GP_Draft (light amber) goes
    first in every conditional format of the data rows, so it wins over the grey 'disabled row' rule; it lapses by
    itself once bags > 0 or the status changes. Formats that stop short of range_last (0-based) are stretched so
    rows added by a build are covered."""
    from . import sheet
    from .imp_ods import col_letter

    document.add_cell_style(sheet.DRAFT_STYLE, "#%06x" % sheet.DRAFT_COLOR)
    first_row = table_layout["first"] + 1
    status_letter = col_letter(table_layout["inputs"]["status"])
    bags_letter = col_letter(table_layout["inputs"]["bags_to_plant"])
    condition = 'formula-is(AND([.$%s%d]="new";N([.$%s%d])=0))' % (status_letter, first_row, bags_letter, first_row)

    formats = worksheet.table.find(CALCEXT + "conditional-formats")
    if formats is None:
        return
    for conditional_format in formats.findall(CALCEXT + "conditional-format"):
        ranges = conditional_format.get(CALCEXT + "target-range-address").split(" ")
        starts = [parse_range(address) for address in ranges]
        if not any(start_row == first_row for _, start_row, _ in starts):
            continue

        stretched = [stretch_range(address, first_row, range_last + 1) for address in ranges]
        conditional_format.set(CALCEXT + "target-range-address", " ".join(stretched))

        rules = [child.get(CALCEXT + "apply-style-name") for child in conditional_format]
        if sheet.DRAFT_STYLE in rules:
            continue
        base_cell = ranges[0].split(":")[0]
        rule = ElementTree.Element(CALCEXT + "condition", {CALCEXT + "apply-style-name": sheet.DRAFT_STYLE,
                                                          CALCEXT + "value": condition,
                                                          CALCEXT + "base-cell-address": base_cell})
        conditional_format.insert(0, rule)


RANGE_ADDRESS = re.compile(r"^(?P<sheet>.*?)\.\$?(?P<column>[A-Z]+)\$?(?P<row>\d+)"
                           r"(?::(?P<sheet2>.*?)\.\$?(?P<column2>[A-Z]+)\$?(?P<row2>\d+))?$")


def parse_range(address):
    """'Plantings.B5:Plantings.B427' -> ('Plantings', 5, 427)."""
    match = RANGE_ADDRESS.match(address)
    if not match:
        return None, None, None
    start = int(match.group("row"))
    return match.group("sheet"), start, int(match.group("row2") or start)


def stretch_range(address, first_row, last_row):
    """A range starting on the first data row and ending before last_row (1-based) now ends on last_row."""
    match = RANGE_ADDRESS.match(address)
    if not match or int(match.group("row")) != first_row or not match.group("row2"):
        return address
    if int(match.group("row2")) >= last_row:
        return address
    return "%s.%s%d:%s.%s%d" % (match.group("sheet"), match.group("column"), first_row, match.group("sheet2"),
                                match.group("column2"), last_row)


def write_pair_check(worksheet, table_layout, names, last, range_last):
    """The formula sheet._pair_check writes, in ODF syntax."""
    from .imp_ods import col_letter

    def letter(name):
        return col_letter(names.index(name))

    bags, row_type, planting_id = letter("bags_to_plant"), letter("row_type"), letter("planting_id")
    top, end = table_layout["first"] + 1, max(last, range_last) + 1
    pair_check_column = names.index("pair_check")

    def absolute(column):
        return "[.$%s$%d:.$%s$%d]" % (column, top, column, end)

    for row_number in range(top, last + 2):
        other = "(SUMIFS(%s;%s;[.%s%d])-[.%s%d])" % (absolute(bags), absolute(planting_id), planting_id, row_number,
                                                    bags, row_number)
        here_bags, here_type = "[.%s%d]" % (bags, row_number), "[.%s%d]" % (row_type, row_number)
        formula = ('of:=IF(COUNTIF(%s;[.%s%d])<2;"";IF(%s=%s;"ok";IF(%s<%s;"MISMATCH: raise this row to "&%s&'
                   '" to match the "&IF(%s="start indoors";"starts row";"seed row");"MISMATCH: set the "&IF(%s='
                   '"start indoors";"starts row";"seed row")&" to "&%s)))'
                   % (absolute(planting_id), planting_id, row_number, here_bags, other, here_bags, other, other,
                      here_type, here_type, here_bags))
        cell = worksheet.cell(row_number - 1, pair_check_column)
        cell.set(TABLE + "formula", formula)
        clear_value(cell)


def cell_text(cell):
    return "".join("".join(paragraph.itertext()) for paragraph in cell.findall(TEXT + "p"))


def write_settings(document, connection, report):
    """Settings by line, columns A-C; formula cells stay."""
    settings_sheet = document.sheet("Settings")
    for line, a, b, c, formula_columns in connection.execute("SELECT line, a, b, c, formula_cols FROM settings "
                                                             "ORDER BY line"):
        for column_index, (name, value) in enumerate(zip("abc", (a, b, c))):
            if name in (formula_columns or "") or value is None:
                continue
            cell = settings_sheet.cell(line - 1, column_index)
            if is_formula(cell):
                report.append("WARNING: Settings %s%d is a formula in the template; value %r not written"
                              % ("ABC"[column_index], line, value))
                continue
            write_value(cell, value, date=column_index > 0)


def write_sheet_inputs(document, connection):
    """Hand-entered start dates on the views (Weekly A5, Budget A32 ...)."""
    for sheet_name, reference, value in connection.execute("SELECT sheet, cell, value FROM sheet_inputs "
                                                           "ORDER BY sheet, cell"):
        write_value(document.sheet(sheet_name).cell_by_reference(reference), value, date=True)


def write_plan_texts(document, plan_texts, report):
    """#32: a cell that still holds the template's text gets this plan's text; one someone rewrote is reported."""
    for sheet_name, reference, template_text, plan_text in plan_texts:
        if not document.has_sheet(sheet_name):
            continue
        cell = document.sheet(sheet_name).cell_by_reference(reference)
        current = cell_text(cell)
        if current == plan_text:
            continue
        if current != template_text:
            report.append("plan text %s!%s left as it is (it no longer reads as the template's)" % (sheet_name,
                                                                                                   reference))
            continue
        set_text(cell, plan_text)
