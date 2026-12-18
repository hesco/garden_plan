"""Playwright looks at the desktop client's pages, as served by `garden serve` (#334). Each command prints what it
found, one item per line, for a .t file to compare; the notes are at the bottom.

    python3 browser.py COMMAND URL [ARGUMENT ...]
"""
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

PAGE_WIDTH = 1200
PAGE_HEIGHT = 900
WAIT_MS = 10_000


def wait(url):
    """Wait up to 10 s for garden serve to answer."""
    deadline = time.time() + 10
    while time.time() < deadline:
        try:
            urllib.request.urlopen(url, timeout=1)
            return 0
        except OSError:
            time.sleep(0.2)
    return 1


def with_page(url, look):
    """Open url in a headless Chromium, run look(page, errors), close it. errors collects script errors."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": PAGE_WIDTH, "height": PAGE_HEIGHT})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
            page.goto(url)
            return look(page, errors)
        finally:
            browser.close()


def page_paths(page):
    """The pages the navigation links to, in its order."""
    return [link.get_attribute("href") for link in page.locator("nav a, body > a, header a").all()
            if (link.get_attribute("href") or "").startswith("/")]


def pages(url):
    """Every page: its path, <title>, heading, and how many script errors it raised."""
    def look(page, errors):
        for path in page_paths(page):
            errors.clear()
            page.goto(url + path)
            page.wait_for_load_state("networkidle")
            print("%s|%s|%s|%d" % (path, page.title(), page.locator("h1").first.inner_text(), len(errors)))
    with_page(url, look)


def plan_rows(url):
    """The Plan page's table: variety, step and bags of each enabled planting step."""
    def look(page, errors):
        for row in page.locator("tr[data-planting-id]").all():
            cells = row.locator("td").all_inner_texts()
            print("%s|%s|%s" % (cells[0], cells[1], cells[2]))
    with_page(url, look)


def enable(url, variety, bags):
    """Add a variety through the Plan page's form, as a person would: Preview, read what it would add, then
    Add to plan, which reloads the page. Prints the preview's first line, the variety's rows after, the errors."""
    def look(page, errors):
        page.select_option("#variety", label=variety)
        page.wait_for_function("document.querySelectorAll('#window option').length > 0", timeout=WAIT_MS)
        page.fill("#bags", bags)

        page.get_by_role("button", name="Preview").click()
        page.wait_for_function("document.getElementById('enable-result').innerText.trim() !== ''", timeout=WAIT_MS)
        print(page.locator("#enable-result").inner_text().strip().splitlines()[0])

        with page.expect_navigation(timeout=WAIT_MS):
            page.get_by_role("button", name="Add to plan").click()
        page.wait_for_load_state("networkidle")
        print("rows: %d" % page.locator("tr[data-planting-id]", has_text=variety).count())
        print("script errors: %d" % len(errors))
    with_page(url, look)


def record(url, variety, status, date):
    """Record progress on the variety's first row through its Save button; print what the row said."""
    def look(page, errors):
        row = page.locator("tr[data-planting-id]", has_text=variety).first
        row.locator("select").select_option(status)
        row.locator("input[type=date]").fill(date)
        row.get_by_role("button", name="Save").click()
        saved = row.locator(".saved")
        page.wait_for_function("(element) => element.innerText.trim() !== ''", arg=saved.element_handle(),
                               timeout=WAIT_MS)
        print(saved.inner_text().strip())
    with_page(url, look)


def unlabelled(url):
    """Form fields a screen reader can't name: no <label> around or for them, no aria-label. One line each."""
    script = """() => [...document.querySelectorAll('input, select, textarea')]
        .filter(field => field.type !== 'hidden')
        .filter(field => !field.closest('label') && !field.getAttribute('aria-label')
                         && !(field.id && document.querySelector('label[for="' + field.id + '"]')))
        .map(field => (field.id || field.name || field.type) + ' in ' + (field.closest('tr, form, div')?.innerText || '').slice(0, 40))"""

    def look(page, errors):
        for path in page_paths(page):
            page.goto(url + path)
            for field in page.evaluate(script):
                print("%s: %s" % (path, " ".join(field.split())))
    with_page(url, look)


def screenshots(url, folder, throwaway_folder=""):
    """A picture of every page, the same size each time, with what changes from run to run hidden: dates, the
    footer, the throwaway garden's folder name, and the Health page's list (it describes this machine)."""
    def look(page, errors):
        for path in page_paths(page):
            page.goto(url + path)
            page.wait_for_load_state("networkidle")
            name = "plan" if path == "/" else path.strip("/").replace("/", "_")
            hidden = [page.locator("footer"), page.locator("input[type=date]")]
            if throwaway_folder:
                hidden.append(page.locator("li, td, p", has_text=throwaway_folder))
            if name == "doctor":
                hidden.append(page.locator("li"))
            page.screenshot(path="%s/%s.png" % (folder, name), full_page=True, mask=hidden, animations="disabled")
            print(name)
    with_page(url, look)


COMMANDS = {"wait": wait, "pages": pages, "plan-rows": plan_rows, "enable": enable, "record": record,
            "unlabelled": unlabelled, "screenshots": screenshots}

if __name__ == "__main__":
    sys.exit(COMMANDS[sys.argv[1]](*sys.argv[2:]) or 0)

# browser.py: what Playwright finds in the desktop client's pages.
#
# The desktop window shows the pages `garden serve` makes (spike-tauri, #101), so a headless Chromium on the same
# URL sees what the window shows. On Linux the window draws with WebKitGTK, on Windows WebView2, on macOS WKWebView:
# the screenshot baselines are kept per platform for that reason, and fonts differ by machine too.
#
# wait URL
#   0 once the server answers, within 10 s.
# pages URL
#   path|title|heading|script errors, for each page the navigation links to.
# plan-rows URL
#   variety|step|bags for each row of the Plan page's table.
# enable URL VARIETY BAGS
#   the Plan form's preview (first line), then after "Add to plan" and the reload, the variety's rows on the page
#   and the count of script errors.
# record URL VARIETY STATUS DATE
#   the row's answer after Save.
# unlabelled URL
#   page: field, for each form field without a label; nothing when every field has one.
# screenshots URL FOLDER [THROWAWAY_FOLDER]
#   FOLDER/NAME.png for each page. Masked, as pink boxes: dates and the footer (they change by the day and the
#   version), anything naming the throwaway garden's folder, and the Health page's list (this machine's details).
