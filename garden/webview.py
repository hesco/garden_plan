"""Pages for `garden serve` (#25, #102): the garden in a browser, built only on the API endpoints.

Every page is a function that takes the data folder and returns HTML, so the pages can be tested without a server and
a real GUI could reuse the same calls: `doctor.diagnose`, `plant_list.list_plantings`, `shop.shopping_for_garden`.

The pages themselves change nothing. Their forms (#102) send JSON to the API (/api/v1, garden/api.py) from this
server's own origin, the only way serve.py accepts a change; the API applies a change only with "confirm": true, so
each form shows what would change first. Text that comes back from the API (vendor pages included) is put on the page
as text, never as HTML, so a product page cannot inject script into your garden's pages.
"""
import html
import datetime
import json
import time

import os

from .db import GardenError
from . import (ad_feed, codes, db, doctor, feedback, gardens, glossary, history, journal, journal_window, library_view,
               paths, plan_by_week, plant_list, report_window, schema, shop, textio, tour, version, window_gardens)

# Every bags field: whole bags, from 0; the two built in Python below write these attributes out (tests check they match) (#554; @hesco, in chat, 2026-12-24 15:44: "still seeing real numbers in the
# Find a crop selectors ... Lets correct this upstream of the forms, wherever those fields are created").
BAGS_FIELD = "type='number' min='0' step='1' inputmode='numeric'"

STYLE = """
body { font: 15px/1.45 system-ui, sans-serif; margin: 2rem auto; max-width: 64rem; padding: 0 1rem; color: #1d2a1d; }
nav a { margin-right: 1rem; }
header { display: flex; justify-content: space-between; align-items: flex-start; gap: 1rem;
         position: sticky; top: 0; z-index: 20; background: #ffffff; padding: .4rem 0;
         border-bottom: 1px solid #e3e8e1; }
[id] { scroll-margin-top: 7rem; }
.logo-slot { width: 140px; height: 56px; flex: none; border: 1px dashed #c5cec5; border-radius: 6px;
             display: grid; place-items: center; color: #8a958a; font-size: 12px; }
footer { margin-top: 3rem; padding-top: .6rem; border-top: 1px solid #dde3dd; color: #5b665b; font-size: 13px; }
table { border-collapse: collapse; width: 100%; margin: .5rem 0 1.5rem; }
th, td { text-align: left; padding: .25rem .5rem; border-bottom: 1px solid #dde3dd; }
td.number, th.number { text-align: right; font-variant-numeric: tabular-nums; }
td.harvests, th.harvests { text-align: center; white-space: nowrap; }
td.date, .progress-when { white-space: nowrap; }
.ok { color: #2e7d32; } .warn { color: #b26a00; } .fail { color: #c62828; }
ul.health { list-style: none; padding-left: 0; }
ul.health li { padding: .3rem .6rem; margin: .2rem 0; border-left: 4px solid transparent; }
.health-label { display: inline-block; min-width: 6.5rem; font-weight: 600; }
li.finding-ok { color: #3d4a5c; } li.finding-ok .health-label { color: #0072b2; font-weight: 400; }
li.finding-warn { background: #fff4d6; border-left: 4px dashed #8a5a00; color: #1f1f1f; }
li.finding-warn .health-label { color: #6b4500; }
li.finding-fail { background: #fbd9cc; border-left: 8px solid #a33a00; color: #000; font-weight: 600; }
li.finding-fail .health-label { background: #a33a00; color: #fff; padding: 0 .35rem; border-radius: 3px; }
.health-summary { font-weight: 600; font-size: 15px; } .health-fine { color: #0072b2; }
.note { color: #5b665b; }
form, .panel { background: #f4f7f4; border: 1px solid #dde3dd; padding: .6rem .8rem; margin: .5rem 0 1rem; }
label { margin-right: .8rem; } input[type=number] { width: 4.5rem; } input[type=url] { width: 30rem; max-width: 100%; }
button { margin-right: .4rem; } .result { white-space: pre-wrap; margin-top: .4rem; }
button.working { cursor: progress; }
button.working::before { content: ''; display: inline-block; width: .7em; height: .7em; margin-right: .4em;
                         border: 2px solid #2e6b45; border-right-color: transparent; border-radius: 50%;
                         vertical-align: -.05em; animation: garden-spin .8s linear infinite; }
@keyframes garden-spin { to { transform: rotate(360deg); } }
.found { display: flex; gap: .6rem; align-items: center; margin: .25rem 0; }
.found input { width: 4.5rem; }
.weeks { display: flex; align-items: flex-end; gap: 2px; height: 180px; margin: 1rem 0 .3rem;
         border-bottom: 1px solid #b8c2b8; }
.weeks .week { flex: 1; min-width: 3px; background: #6a9f6a; position: relative; }
.weeks .week .perennial { position: absolute; bottom: 0; left: 0; right: 0; background: #2e6b45; }
.weeks .week.gap { background: transparent; border-bottom: 3px solid #c0392b; }
.weeks-axis { display: flex; justify-content: space-between; color: #5b665b; font-size: 12px; }
.legend span { margin-right: 1rem; } .legend i { display: inline-block; width: .8rem; height: .8rem; margin-right: .3rem;
         vertical-align: middle; }
.tour { position: fixed; right: 1.2rem; bottom: 1.2rem; max-width: 28rem; background: #ffffff;
        border: 2px solid #2e6b45; border-radius: 8px; padding: .8rem 1rem; box-shadow: 0 4px 18px rgba(0,0,0,.18);
        z-index: 10; }
.tour h2 { margin: .1rem 0 .4rem; font-size: 1.1rem; } .tour-progress { margin: 0; color: #5b665b; font-size: 12px; }
.tour-buttons { display: flex; gap: .5rem; margin-top: .6rem; }
.tour-target { outline: 3px solid #e0a100; outline-offset: 4px; border-radius: 4px; }
.tour-offer { border: 2px solid #2e6b45; border-radius: 8px; padding: .6rem 1rem; background: #f3f8f3; }
.tour-offer-choices { white-space: nowrap; }
.weeks-chart svg { display: block; width: 100%; height: auto; max-width: 960px; margin: 0 auto; }
.glossary dt { font-weight: 600; margin-top: .7rem; } .glossary dd { margin: .15rem 0 0 1.2rem; }
.feedback li { margin: .5rem 0; } #journal-fields label { display: inline-block; margin: .3rem .8rem .3rem 0; }
.toast { position: fixed; left: 50%; bottom: 1.2rem; transform: translateX(-50%); background: #1d2a1d; color: #fff;
         padding: .5rem 1rem; border-radius: 6px; z-index: 20; max-width: 40rem; }
.toast.fail, .toast.warn { background: #8a3b12; } .toast a { color: #cfe8d6; margin-left: .4rem; }
#choose-garden { margin-top: -.6rem; } .keys { font-size: 12px; margin-top: .3rem; }
dialog { border: 1px solid #b8c2b8; border-radius: 8px; }
.window-profiles { list-style: none; padding-left: 0; } .window-profiles li { margin: .35rem 0; }
button.quiet { font-size: 12px; }
.menu { position: relative; display: inline-block; margin-right: .3rem; }
.menu-title { background: none; border: 1px solid transparent; border-radius: 4px; padding: .25rem .5rem; font: inherit;
              cursor: pointer; }
.menu-title[aria-expanded='true'], .menu-title:hover { border-color: #b8c2b8; background: #f3f6f1; }
.menu-items { position: absolute; left: 0; top: 100%; z-index: 15; list-style: none; margin: .2rem 0 0; padding: .3rem 0;
              min-width: 15rem; background: #ffffff; border: 1px solid #b8c2b8; border-radius: 6px;
              box-shadow: 0 3px 12px rgba(0,0,0,.12); }
.menu-items li { display: flex; justify-content: space-between; align-items: center; gap: 1rem; padding: .25rem .8rem;
                 white-space: nowrap; }
.menu-items li:hover { background: #f3f6f1; }
.menu-items li.menu-active { background: #2e6b45; color: #fff; } .menu-items li.menu-active a { color: #fff; }
.menu-items li.menu-active .soon { color: #e6efe8; }
.menu-items .soon { color: #8a938a; font-style: italic; }
kbd { font: 11px monospace; color: #5b665b; border: 1px solid #c9d1c9; border-radius: 3px; padding: 0 .25rem;
      margin-left: .8rem; }
.today-line td { background: #e6f2ea; border-top: 2px solid #2e6b45; border-bottom: 2px solid #2e6b45;
                 font-weight: 600; color: #1f4d31; padding: .35rem .6rem; }
tr.step-logged td, tr.step-recorded td { color: #8a938a; }
tr.step-logged td s, tr.step-recorded td s { color: #a4aca4; }
.step-note { display: block; white-space: nowrap; margin-top: .15rem; }
.done-note { font-size: 12px; color: #4f7f5f; }
tr.step-not-logged td { background: #fff8e6; }
tr.step-not-logged td:first-child { box-shadow: inset 3px 0 0 #e0a100; }
.unlogged { font-size: 12px; color: #8a5a00; font-style: italic; }
.codes { display: block; font-size: 12px; color: #5b665b; font-family: monospace; }
.library-bar { font-size: 13px; color: #5b665b; }
.library { max-width: 52rem; line-height: 1.5; } .library pre { background: #f3f6f1; padding: .6rem; overflow-x: auto; }
.library table { border-collapse: collapse; } .library td, .library th { border: 1px solid #d5dcd5; padding: .25rem .5rem; }
.hunger-form { text-align: center; }
.gap-candidate .gap-bags { width: 2.5rem; }
.gap-add-all { margin: .3rem 0 .6rem; }
.gap-view-all { text-align: center; margin: .2rem 0 .8rem; }
.gap-runs > li { margin: .3rem 0; }
details.gap-run > summary { cursor: pointer; }
.gap-collapse { text-align: center; margin: 0 0 .6rem; }
.gap-met { color: #2e6b45; }
.gap-standing { display: block; text-align: center; margin: .2rem 0; font-weight: normal; }
/* Each half of the running total stays whole, so a line too wide for the window breaks at the comma. */
.gap-standing-phrase { display: inline-block; }
@keyframes just-changed { 0% { background: #ffe58a; transform: scale(1.04); } 100% { background: transparent; transform: scale(1); } }
.gap-standing.just-changed { animation: just-changed 1.2s ease-out; border-radius: 4px; }
@media (prefers-reduced-motion: reduce) { .gap-standing.just-changed { animation-name: none; outline: 2px solid #e0b400; } }
.gap-bag-size { color: #5b665b; margin-right: .3rem; }
.gap-growing { color: #5b665b; }
.gap-footnote { margin-top: 1rem; }
.footnote-mark a { text-decoration: none; }
.harvest_by_the_week--add_a_crop { margin-top: 1.6rem; padding-top: .8rem; border-top: 1px solid #e3e8e1; }
.hunger-form input { width: 5rem; }
.found-plantings { margin: .1rem 0 .6rem 2.4rem; padding-left: .8rem; border-left: 2px solid #d9e3d6; }
.estimate { color: #b26a00; font-style: italic; }
.card-space { display: flex; flex-direction: column; gap: .6rem; margin: 2rem 0 0; padding: .6rem .8rem;
              border: 1px solid #dde3dd; border-radius: 8px; background: #fbfcfa; }
.card-space > a, .card-space > img { display: block; width: 100%; }
.card-space img { display: block; width: 100%; height: auto; border-radius: 4px; }
.card-space .lines { display: flex; flex-direction: column; gap: .2rem; min-width: 0; }
.card-space .line1 { font-weight: 600; color: #1d2a1d; text-decoration: none; }
.card-space .line2 { color: #2e6b45; }
.card-space .about { color: #5b665b; font-size: 12px; }
"""

# The one script every page shares: send JSON to the API, show the answer as text. No data is built into it.
SCRIPT = r"""
async function call(method, path, body) {
  const request = {method: method, headers: {"Content-Type": "application/json"}};
  if (body !== undefined) request.body = JSON.stringify(body);
  const response = await fetch("/api/v1" + path, request);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || ("HTTP " + response.status));
  return data;
}
function show(id, text, kind) {
  const place = document.getElementById(id);
  place.textContent = text;
  place.className = "result " + (kind || "note");
}
function failed(id) { return function (problem) { show(id, problem.message, "fail"); }; }
function rowLine(row) {
  return [row.species_variety, row.row_type, "#" + row.planting_number, row.anchor + " " + row.offset_days + " d",
          row.bags_to_plant + " bag(s)"].join("  ");
}

/* ---- a click is answered at once: the button says what it's doing, and for how long (@hesco, 2026-12-22 21:13) ---- */
function working(button, label) {
  const original = button.textContent;
  const started = Date.now();
  button.disabled = true;
  button.classList.add("working");
  const tick = function () { button.textContent = label + " " + Math.round((Date.now() - started) / 1000) + "s"; };
  tick();
  const timer = setInterval(tick, 1000);
  return function done() {
    clearInterval(timer);
    button.disabled = false;
    button.classList.remove("working");
    button.textContent = original;
  };
}

/* ---- the report (#356): make the PDF, open it ---- */
async function makeReport(button) {
  if (button && button.disabled) return;
  const done = button ? working(button, "Making the PDF…") : function () {};
  show("report-result", "Making the report: every page of the plan, which takes a minute or so…");
  let made;
  try {
    made = await call("POST", "/report", {});
  } catch (problem) {
    done();
    show("report-result", problem.message.replace(/\.+$/, "") + ". Meanwhile, Read it here works without the PDF.", "fail");
    const latest = document.getElementById("report-latest");
    if (latest) latest.classList.add("warn");
    return;
  }
  const warned = (made.warnings || []).join(" ");
  show("report-result", "Made " + made.pdf + " (" + made.pages + " pages). " + warned + " Handing it to your PDF viewer…", "ok");
  try {
    await call("POST", "/report/open", {});
    show("report-result", "Made " + made.pdf + " (" + made.pages + " pages). " + warned + " It's open in your PDF viewer.", "ok");
  } catch (problem) {
    failed("report-result")(problem);
  }
  done();
  setTimeout(function () { window.location.reload(); }, 6000);
}
function openReport() {
  call("POST", "/report/open", {}).catch(failed("report-result"));
}

/* ---- the calendar (#14, #474): write the .ics, open it in the calendar app ---- */
async function makeCalendar() {
  const harvest = document.getElementById("calendar-harvest").value;
  let made;
  try {
    made = await call("POST", "/calendar", {harvest: harvest});
  } catch (problem) {
    show("calendar-result", problem.message, "fail");
    return;
  }
  if (!made.events) { show("calendar-result", "No events: no planting has bags yet."); return; }
  show("calendar-result", "Made " + made.path + ": " + made.events + " event(s), " + made.first_day + " to " +
       made.last_day + ". Most calendar apps import it from their own menu (Import, or File → Import); " +
       "Show the folder finds it for you.", "ok");
  document.getElementById("calendar-open").hidden = false;
}
function openCalendar() {
  call("POST", "/calendar/open", {}).then(function (done) {
    show("calendar-result", "Opened " + done.opened + " in your calendar app: import it there.", "ok");
  }).catch(failed("calendar-result"));
}
function emailCalendar() {
  call("POST", "/calendar/email", {}).then(function (sent) {
    show("calendar-result", "Your mail program has a new message with " + sent.attached + " attached: address it, and send.", "ok");
  }).catch(failed("calendar-result"));
}
function showCalendarFolder() {
  call("POST", "/calendar/folder", {}).then(function (done) {
    show("calendar-result", "Opened " + done.opened + " in your file manager.", "ok");
  }).catch(failed("calendar-result"));
}

/* ---- the Plan page's checked rows (#479): resize, disable in plan, remove from plan ---- */
function bulkChosen() {
  const chosen = new Map();
  for (const box of document.querySelectorAll("#plan-table .pick:checked, #plan-disabled .pick:checked")) {
    const row = box.closest("tr");
    chosen.set(row.dataset.plantingId + "#" + row.dataset.number,
               {planting_id: row.dataset.plantingId, planting_number: Number(row.dataset.number)});
  }
  return Array.from(chosen.values());
}
function bulkPicked() {
  const chosen = bulkChosen();
  const action = document.getElementById("bulk-action").value;
  document.getElementById("bulk-bags").hidden = action !== "resize";
  document.getElementById("bulk-apply").disabled = chosen.length === 0;
  document.getElementById("bulk-count").textContent = chosen.length ?
    chosen.length + " planting(s) checked." : "Check the rows to act on.";
}
function bulkPickAll(box) {
  for (const each of document.querySelectorAll("#plan-table .pick")) each.checked = box.checked;
  bulkPicked();
}
async function bulkApply() {
  const chosen = bulkChosen();
  const action = document.getElementById("bulk-action").value;
  const bags = Number(document.getElementById("bulk-bags").value);
  if (action === "remove" && !confirm("Remove " + chosen.length + " planting(s) from the plan? History keeps a " +
                                      "snapshot first, and the finder adds them back.")) return;
  try {
    const done = await call("POST", "/plantings/bulk", {action: action, plantings: chosen, bags: bags});
    const said = {resize: done.plantings + " planting(s) resized to " + done.bags + " bag(s)",
                  disable: done.plantings + " planting(s) disabled in the plan (0 bags)",
                  remove: done.plantings + " planting(s) removed from the plan"}[action];
    show("bulk-result", said + ". Reloading…", "ok");
    noticeAfterReload(done.snapshot ? snapshotNotice(done.snapshot, said + ".") : {text: said + ".", kind: "ok"});
    setTimeout(function () { window.location.reload(); }, 600);
  } catch (problem) { failed("bulk-result")(problem); }
}

/* ---- the menu's groups (#489): click, or Alt and a group's letter, then the item's letter ---- */
let openGroup = null;
function toggleMenu(group) {
  if (openGroup === group) { closeMenu(); return; }
  closeMenu();
  openGroup = group;
  group.querySelector(".menu-items").hidden = false;
  group.querySelector(".menu-title").setAttribute("aria-expanded", "true");
}
function closeMenu() {
  if (!openGroup) return;
  const active = openGroup.querySelector("li.menu-active");
  if (active) active.classList.remove("menu-active");
  openGroup.querySelector(".menu-items").hidden = true;
  openGroup.querySelector(".menu-title").setAttribute("aria-expanded", "false");
  openGroup = null;
}
function chooseMenuItem(item) {
  closeMenu();
  if (item.dataset.soon) { toast(item.dataset.soon + " is coming soon."); return; }
  const link = item.querySelector("a");
  if (link) link.click();
}
function openElsewhere(option) {
  closeMenu();
  call("POST", "/feedback/open", {option: option}).then(function (opened) {
    toast("Opened in your browser: " + opened.opened, "ok");
  }).catch(function (problem) { toast(problem.message, "fail"); });
}
/* While a menu is open, the arrow keys move through it: up and down among its items, left and right to the next
   menu; Enter chooses. With no menu open they scroll the page, as always (@hesco, in chat, 2026-12-21 21:14). */
function moveInMenu(step) {
  const items = Array.from(openGroup.querySelectorAll(".menu-items li"));
  const active = openGroup.querySelector("li.menu-active");
  const from = items.indexOf(active);
  const next = from < 0 ? (step > 0 ? 0 : items.length - 1) : (from + step + items.length) % items.length;
  if (active) active.classList.remove("menu-active");
  items[next].classList.add("menu-active");
}
function moveToMenu(step) {
  const groups = Array.from(document.querySelectorAll(".menu"));
  const next = groups[(groups.indexOf(openGroup) + step + groups.length) % groups.length];
  toggleMenu(next);
  moveInMenu(1);
}
/* In the library, Alt-Left goes back to the page you came from, as the bar's Back does; Alt-Right forward again
   (@hesco, in chat, 2026-12-21 22:30). */
const LIBRARY_HISTORY = {arrowleft: function () { history.back(); }, arrowright: function () { history.forward(); }};
const MENU_ARROWS = {arrowdown: function () { moveInMenu(1); }, arrowup: function () { moveInMenu(-1); },
                     arrowright: function () { moveToMenu(1); }, arrowleft: function () { moveToMenu(-1); }};
document.addEventListener("keydown", function (event) {
  if (event.ctrlKey || event.metaKey) return;
  const key = event.key.toLowerCase();
  if (key === "escape") { closeMenu(); return; }
  if (event.altKey && document.getElementById("library-page") && LIBRARY_HISTORY[key]) {
    event.preventDefault();
    LIBRARY_HISTORY[key]();
    return;
  }
  if (openGroup && MENU_ARROWS[key]) { event.preventDefault(); MENU_ARROWS[key](); return; }
  if (openGroup && key === "enter") {
    const active = openGroup.querySelector("li.menu-active");
    if (active) { event.preventDefault(); chooseMenuItem(active); return; }
  }
  if (openGroup && key.length === 1) {
    const item = openGroup.querySelector(".menu-items li[data-key='" + key + "']");
    if (item) { event.preventDefault(); chooseMenuItem(item); return; }
  }
  if (event.altKey && key.length === 1) {
    const group = document.querySelector(".menu[data-key='" + key + "']");
    if (group) { event.preventDefault(); if (openGroup !== group) toggleMenu(group); }
  }
});
document.addEventListener("click", function (event) {
  if (openGroup && !openGroup.contains(event.target)) closeMenu();
});

/* ---- the library in the window (#489): a website link opens in the browser ---- */
document.addEventListener("click", function (event) {
  const link = event.target.closest("#library-page a[data-outside]");
  if (!link) return;
  event.preventDefault();
  const page = document.getElementById("library-page").dataset.page;
  call("POST", "/library/open", {page: page, url: link.getAttribute("href")}).then(function (opened) {
    toast("Opened in your browser: " + opened.opened, "ok");
  }).catch(function (problem) { toast(problem.message, "fail"); });
});

/* ---- the window's keys (#482): Ctrl-Q quit, Ctrl-S save, Ctrl-Shift-S a new garden, Ctrl-P print the report ---- */
function toast(text, kind, link) {
  const box = document.getElementById("toast");
  if (!box) return;
  box.textContent = text;
  if (link) {
    const go = document.createElement("a");
    go.href = link.href;
    go.textContent = link.text;
    box.appendChild(document.createTextNode(" "));
    box.appendChild(go);
  }
  box.className = "toast " + (kind || "");
  box.hidden = false;
  clearTimeout(box.hideLater);
  box.hideLater = setTimeout(function () { box.hidden = true; }, link ? 9000 : 4000);
}
/* a notice that outlives a reload: a snapshot was kept, and History is where to find it (#479) */
function snapshotNotice(snapshot, what) {
  return {text: what + " A snapshot of the plan as it was (" + snapshot.slice(0, 8) + ") is in History.",
          kind: "ok", link: {href: "/history", text: "See History"}};
}
function noticeAfterReload(notice) {
  try { sessionStorage.setItem("garden-notice", JSON.stringify(notice)); } catch (problem) { toast(notice.text, notice.kind, notice.link); }
}
window.addEventListener("load", function () {
  let notice = null;
  try { notice = JSON.parse(sessionStorage.getItem("garden-notice") || "null"); sessionStorage.removeItem("garden-notice"); }
  catch (problem) { notice = null; }
  if (notice) toast(notice.text, notice.kind, notice.link);
});
function saveThePlan() {
  call("POST", "/history/save", {}).then(function (kept) {
    if (kept.id) toast("Saved: snapshot " + kept.id.slice(0, 8) + " is in History.", "ok", {href: "/history", text: "See History"});
    else toast(kept.subject, "ok");
  }).catch(function (problem) { toast(problem.message, "fail"); });
}
async function openNewGarden() {
  const dialog = document.getElementById("new-garden");
  const shown = (document.getElementById("garden-name").textContent.match(/Garden: ([^·]+)/) || [])[1];
  const checked = await call("GET", "/gardens/name?name=" + encodeURIComponent((shown || "my garden").trim()));
  document.getElementById("new-garden-name").value = checked.suggestion;
  dialog.showModal();
  checkGardenName();
}
function closeNewGarden() { document.getElementById("new-garden").close(); }
let nameCheckLater = null;
function checkGardenName() {
  clearTimeout(nameCheckLater);
  nameCheckLater = setTimeout(async function () {
    const name = document.getElementById("new-garden-name").value;
    const checked = await call("GET", "/gardens/name?name=" + encodeURIComponent(name));
    const note = document.getElementById("new-garden-note");
    note.textContent = checked.free ? "A copy of this garden, plan and all, under this name; it becomes your default." :
                       checked.why + ". A free name: " + checked.suggestion;
    note.className = checked.free ? "note" : "warn";
    document.getElementById("new-garden-make").disabled = !checked.free;
  }, 200);
}
async function makeNewGarden() {
  const name = document.getElementById("new-garden-name").value;
  try {
    const made = await call("POST", "/gardens/save-as", {name: name});
    closeNewGarden();
    toast("Saved " + made.copied_from + " as " + made.name + "; opening it…", "ok");
    window.location.href = "/";
  } catch (problem) {
    document.getElementById("new-garden-note").textContent = problem.message;
    document.getElementById("new-garden-note").className = "warn";
  }
}
async function printTheReport() {
  toast("Making the PDF, then the print dialog…");
  try {
    const made = await call("POST", "/report", {});
    toast("Made " + made.pdf + ". Opening the print dialog…", "ok");
  } catch (problem) {
    toast(problem.message + ". Printing the report as read here instead.", "warn");
  }
  window.location.href = "/report/read?print=1";
}
document.addEventListener("keydown", function (event) {
  if (!(event.ctrlKey || event.metaKey) || event.altKey) return;
  const key = event.key.toLowerCase();
  if (key === "q") { event.preventDefault(); window.location.href = "/window/quit"; }
  else if (key === "o") { event.preventDefault(); window.location.href = "/gardens"; }
  else if (key === "s" && event.shiftKey) { event.preventDefault(); openNewGarden(); }
  else if (key === "s") { event.preventDefault(); saveThePlan(); }
  else if (key === "p") { event.preventDefault(); printTheReport(); }
});

/* ---- the window's size and place (#483): offered back once a session, never restored by itself ---- */
function offeredThisSession() {
  try {
    if (sessionStorage.getItem("garden-geometry-offered")) return true;
    sessionStorage.setItem("garden-geometry-offered", "1");
  } catch (problem) { return false; }
  return false;
}
function geometryWords(geometry) {
  const shape = geometry.maximized ? "maximized" : geometry.width + " × " + geometry.height;
  return shape + (geometry.screen ? " on the screen “" + geometry.screen + "”" : "");
}
function restoreGeometry(geometry) {
  document.getElementById("window-geometry").close();
  const asked = new URLSearchParams({x: geometry.x, y: geometry.y, width: geometry.width, height: geometry.height,
                                     maximized: geometry.maximized ? "1" : "0", screen: geometry.screen || ""});
  window.location.href = "/window/restore?" + asked.toString();
}
function restoreDefaultGeometry() {
  document.getElementById("window-geometry").close();
  window.location.href = "/window/restore?default=1";
}
function showWindowProfiles(profiles) {
  const list = document.getElementById("window-profiles");
  list.textContent = "";
  if (!profiles.length) return;
  const heading = document.createElement("p");
  heading.textContent = "Or a size and place you named:";
  list.appendChild(heading);
  const lines = document.createElement("ul");
  lines.className = "window-profiles";
  for (const profile of profiles) {
    const line = document.createElement("li");
    const choose = document.createElement("button");
    const away = profile.screen_connected === false;
    line.appendChild(choose);
    lines.appendChild(line);
    if (profile.application_defaults) {
      choose.textContent = profile.name + ": the window's starting size, centered";
      choose.onclick = restoreDefaultGeometry;
      continue;
    }
    choose.textContent = profile.name + ": " + geometryWords(profile) + (away ? " (size only: not connected)" : "");
    choose.onclick = function () { restoreGeometry(profile); };
    const forget = document.createElement("button");
    forget.textContent = "Delete";
    forget.className = "quiet";
    forget.onclick = function () { deleteWindowProfile(profile.name); };
    line.appendChild(document.createTextNode(" "));
    line.appendChild(forget);
  }
  list.appendChild(lines);
}
async function deleteWindowProfile(name) {
  if (!confirm("Delete the window profile “" + name + "”? Its size and place are forgotten; this can't be undone.")) return;
  try {
    await call("DELETE", "/window/profiles/" + encodeURIComponent(name));
    const offer = await call("GET", "/window/geometry");
    showWindowProfiles(offer.profiles);
  } catch (problem) { toast(problem.message, "fail"); }
}
async function nameWindowProfile() {
  const name = document.getElementById("window-profile-name").value;
  try {
    await call("POST", "/window/profiles", {name: name});
    const offer = await call("GET", "/window/geometry");
    showWindowProfiles(offer.profiles);
    document.getElementById("window-profile-name").value = "";
  } catch (problem) { toast(problem.message, "fail"); }
}
async function offerWindowGeometry() {
  if (document.body.dataset.desktop !== "1" || offeredThisSession()) return;
  const offer = await call("GET", "/window/geometry");
  const last = offer.recorded;
  if (!last && !offer.profiles.length) return;
  const away = offer.screen_connected === false;
  const restore = document.getElementById("window-geometry-restore");
  document.getElementById("window-geometry-text").textContent = !last ? "Restore a size and place you named?" :
    away ? "Last time, the window was " + geometryWords(last) + ", which isn't connected now. Restore its size only?" :
           "Last time, the window was " + geometryWords(last) + ". Restore its size and place?";
  restore.hidden = !last;
  document.getElementById("window-profile-naming").hidden = !last;
  restore.textContent = away ? "Restore the size" : "Restore";
  if (last) restore.onclick = function () { restoreGeometry(last); };
  showWindowProfiles(offer.profiles);
  document.getElementById("window-geometry").showModal();
}
window.addEventListener("load", function () { offerWindowGeometry().catch(function () {}); });

/* ---- the journal (#480): garden log, in the window ---- */
let JOURNAL_TYPES = [];
let JOURNAL_GROUPS = [];
async function loadJournalTypes() {
  const groupChoice = document.getElementById("journal-group");
  if (!groupChoice) return;
  JOURNAL_TYPES = await call("GET", "/journal/types");
  JOURNAL_GROUPS = await call("GET", "/journal/groups");
  for (const group of JOURNAL_GROUPS) {
    const option = document.createElement("option");
    option.value = group.title;
    option.textContent = group.title;
    groupChoice.appendChild(option);
  }
  journalGroupChosen();
}
function journalGroupChosen() {
  const title = document.getElementById("journal-group").value;
  const group = JOURNAL_GROUPS.find(function (each) { return each.title === title; });
  const choice = document.getElementById("journal-type");
  choice.textContent = "";
  for (const name of (group ? group.kinds : [])) {
    const option = document.createElement("option");
    option.value = name;
    option.textContent = name;
    choice.appendChild(option);
  }
  journalFields();
}
function journalFields() {
  const kind = JOURNAL_TYPES.find(function (each) { return each.name === document.getElementById("journal-type").value; });
  document.getElementById("journal-help").textContent = kind ? kind.help + (kind.needs_one_of.length ?
    " Name the " + kind.needs_one_of.join(" or ") + " (its name or short code)." : "") : "";
  detailFields(kind, document.getElementById("journal-fields"), ["note"]);
}
function detailFields(kind, fields, leftOut) {
  fields.textContent = "";
  if (!kind) return;
  for (const detail of kind.details) {
    if (leftOut.includes(detail.name)) continue;
    const label = document.createElement("label");
    label.textContent = detail.ask + (detail.required ? " *" : "") + " ";
    const input = detail.choices ? document.createElement("select") : document.createElement("input");
    if (detail.choices) {
      for (const value of [""].concat(detail.choices)) {
        const option = document.createElement("option");
        option.value = value; option.textContent = value || "choose…";
        input.appendChild(option);
      }
    } else if (detail.kind === "number") { input.type = "number"; input.step = "any"; }
    else if (detail.kind === "date") { input.type = "date"; }
    else if (detail.kind === "flag") { input.type = "checkbox"; }
    input.dataset.detail = detail.name;
    label.appendChild(input);
    fields.appendChild(label);
  }
}
async function recordEntry() {
  const values = {note: document.getElementById("journal-note").value};
  for (const input of document.querySelectorAll("#journal-fields [data-detail]")) {
    values[input.dataset.detail] = input.type === "checkbox" ? input.checked : input.value;
  }
  try {
    const entry = await call("POST", "/journal", {entry_type: document.getElementById("journal-type").value,
                                                  happened_on: document.getElementById("journal-date").value,
                                                  values: values});
    const warned = entry.warnings.length ? " Noted: " + entry.warnings.join("; ") + "." : "";
    show("journal-result", "Recorded " + entry.entry_type + ", " + entry.happened_on + ": " + entry.described +
         "." + warned + " Reloading…", entry.warnings.length ? "warn" : "ok");
    setTimeout(function () { window.location.reload(); }, 1200);
  } catch (problem) { failed("journal-result")(problem); }
}
window.addEventListener("load", function () { loadJournalTypes().catch(failed("journal-result")); });

/* ---- feedback (#480): each option opens in the computer's browser ---- */
function openFeedback(option) {
  call("POST", "/feedback/open", {option: option}).then(function (opened) {
    show("feedback-result", "Opened in your browser: " + opened.opened, "ok");
  }).catch(failed("feedback-result"));
}

function openWorksWithReport() {
  show("health-works-result", "Making the report…", "ok");
  call("POST", "/feedback/works-with-report", {}).then(function () {
    show("health-works-result", "Opened in your browser: the form, with the report in it.", "ok");
  }).catch(failed("health-works-result"));
}

/* ---- undo: the plan's history (#356) ---- */
function keepSnapshot(button) {
  const note = document.getElementById("history-note").value;
  const done = working(button, "Keeping…");
  call("POST", "/history", {note: note}).then(function (kept) {
    if (kept.id) { window.location.reload(); } else { done(); show("history-result", kept.subject); }
  }).catch(function (problem) { done(); failed("history-result")(problem); });
}
/* Restore asks on the page itself, not in a browser dialog the desktop window may not show; then says it's working
   until the plan is back (rule 10; @hesco, in chat, 2026-12-24 06:31). */
function restoreSnapshot(snapshot, button) {
  const cell = button.parentNode;
  const asking = document.createElement("span");
  asking.className = "restore-ask";
  asking.textContent = "Restore the plan to " + snapshot + "? The plan as it is now is kept first. ";
  const yes = document.createElement("button");
  yes.textContent = "Yes, restore";
  const no = document.createElement("button");
  no.textContent = "Cancel";
  asking.append(yes, " ", no);
  button.hidden = true;
  cell.append(asking);
  no.onclick = function () { asking.remove(); button.hidden = false; };
  yes.onclick = function () {
    no.disabled = true;
    const done = working(yes, "Restoring…");
    call("POST", "/history/" + snapshot + "/restore", {confirm: true}).then(function (outcome) {
      if (outcome.now) { window.location.reload(); return; }
      done();
      asking.remove();
      button.hidden = false;
      show("history-result", "Nothing to restore: the plan is already as " + snapshot + " left it.");
      document.getElementById("history-result").scrollIntoView({block: "center"});
    }).catch(function (problem) {
      done();
      no.disabled = false;
      failed("history-result")(problem);
      document.getElementById("history-result").scrollIntoView({block: "center"});
    });
  };
}

/* ---- the guided tour (#459): steps that point at the real pages; its words are in garden/tour.py ---- */
function tourStep() {
  const asked = new URLSearchParams(window.location.search).get("tour");
  return asked === null ? null : Number(asked);
}
/* the tour runs on a sample garden; your own is shown again when it ends (@hesco, in chat, 2026-12-21 16:53) */
async function startTour() {
  try {
    const started = await call("POST", "/tour/start", {});
    if (started.switched && started.from) sessionStorage.setItem("garden-tour-return", started.from);
  } catch (problem) { /* the tour runs on the garden shown */ }
  window.location.href = "/?tour=0";
  return false;
}
async function endTour() {
  let back = null;
  try { back = sessionStorage.getItem("garden-tour-return"); sessionStorage.removeItem("garden-tour-return"); }
  catch (problem) { back = null; }
  if (!back) { window.location.href = window.location.pathname; return; }
  try { await call("POST", "/tour/end", {back_to: back}); } catch (problem) { /* stays on the sample */ }
  window.location.href = "/";
}
function goToStep(number) {
  if (number < 0 || number >= TOUR.steps.length) { endTour(); return; }
  window.location.href = TOUR.steps[number].page + "?tour=" + number;
}
function showTour() {
  const number = tourStep();
  if (number === null || !(number in TOUR.steps)) return;
  const step = TOUR.steps[number];
  if (step.page !== window.location.pathname) { goToStep(number); return; }

  const target = step.target ? document.getElementById(step.target) : null;
  if (target) {
    target.classList.add("tour-target");
    target.scrollIntoView({behavior: "smooth", block: "center"});
  }
  const last = number === TOUR.steps.length - 1;
  const panel = document.createElement("aside");
  panel.className = "tour";
  panel.setAttribute("role", "dialog");
  panel.setAttribute("aria-label", step.title);
  const progress = TOUR.labels.step.replace("{n}", number + 1).replace("{total}", TOUR.steps.length);
  panel.innerHTML = "<p class='tour-progress'></p><h2></h2><p class='tour-text'></p><div class='tour-buttons'></div>";
  panel.querySelector(".tour-progress").textContent = progress;
  panel.querySelector("h2").textContent = step.title;
  panel.querySelector(".tour-text").textContent = step.text;
  const buttons = panel.querySelector(".tour-buttons");
  function button(label, action) {
    const made = document.createElement("button");
    made.textContent = label;
    made.onclick = action;
    buttons.appendChild(made);
    return made;
  }
  function moveTo(next) {
    return function () { moveTour(this, buttons, next); };
  }
  if (number > 0) button(TOUR.labels.back, moveTo(number - 1));
  button(last ? TOUR.labels.done : TOUR.labels.next, moveTo(last ? -1 : number + 1)).focus();
  if (!last) button(TOUR.labels.skip, moveTo(-1));
  document.body.appendChild(panel);
}
/* A tour button answers at once (rule 10; #549; @hesco, in chat, 2026-12-24 14:26: "leaving me inclined to hit that
   button three times"): every button greys out, so the tour moves one step; a step on another page, or the end of
   the tour, says what it is doing, with the seconds counting, until that page shows (Harvest by Week draws a chart). */
function moveTour(clicked, buttons, next) {
  buttons.querySelectorAll("button").forEach(function (each) { each.disabled = true; });
  const ending = next < 0 || next >= TOUR.steps.length;
  if (ending) {
    working(clicked, TOUR.labels.closing);
  } else if (TOUR.steps[next].page !== window.location.pathname) {
    working(clicked, TOUR.labels.opening);
  }
  goToStep(next);
}
window.addEventListener("load", showTour);

/* Offered once per computer, at the top of the page, to someone whose garden was there before the window first
   opened (#546; @hesco, in chat, 2026-12-24 11:28: "(b)"). A first run with no garden starts the tour instead. */
async function offerTour() {
  if (tourStep() !== null || document.getElementById("gardens-page")) return;
  let answer = null;
  try { answer = await call("GET", "/tour/offer"); } catch (problem) { return; }
  if (!answer.offer) return;

  const offer = document.createElement("p");
  offer.id = "tour-offer";
  offer.className = "tour-offer";
  offer.append("New here? A two-minute tour shows what garden is for and where to start, on a sample garden; yours comes back after. ");
  const take = document.createElement("button");
  take.textContent = "Take the tour";
  const decline = document.createElement("button");
  decline.textContent = "No thanks";
  const choices = document.createElement("span");
  choices.className = "tour-offer-choices";
  choices.append(take, " ", decline);
  offer.append(choices);
  document.getElementById("page-title").after(offer);

  take.onclick = function () {
    decline.disabled = true;
    working(take, "Opening the tour…");
    startTour();
  };
  decline.onclick = function () {
    take.disabled = true;
    const done = working(decline, "Saving…");
    call("POST", "/tour/offer", {}).then(function () { offer.remove(); })
      .catch(function (problem) { done(); take.disabled = false; offer.append(" " + problem.message); });
  };
}
window.addEventListener("load", offerTour);

/* ---- gardens: a first run's choices, and switching gardens (#352) ---- */
function firstRun() {
  const page = document.getElementById("gardens-page");
  return Boolean(page && page.dataset.firstRun === "1");
}
function describeSample() {
  const chosen = document.getElementById("sample-kind").selectedOptions[0];
  document.getElementById("sample-purpose").textContent = chosen.dataset.purpose;
}
async function startSample(kind) {
  const button = document.getElementById("sample-start");
  if (button.disabled) return;
  button.disabled = true;
  show("gardens-result", "Planting the sample… this takes a moment.");
  try {
    const made = await call("POST", "/gardens/sample", {kind: kind});
    show("gardens-result", made.name + ": " + made.plantings + " planting(s). Opening it…", "ok");
    if (firstRun()) startTour(); else window.location.href = "/";
  } catch (problem) {
    button.disabled = false;
    failed("gardens-result")(problem);
  }
}
async function makeGarden() {
  const postal = document.getElementById("postal").value.trim();
  const body = postal ? {answers: {"site.postal_code": postal}} : {};
  show("gardens-result", "Making your garden…");
  try {
    const made = await call("POST", "/gardens", body);
    show("gardens-result", made.name + " is made, and is now your default garden. Opening it…", "ok");
    if (firstRun()) startTour(); else window.location.href = "/";
  } catch (problem) { failed("gardens-result")(problem); }
}
async function openGarden(name, makeDefault) {
  try {
    await call("POST", "/gardens/" + encodeURIComponent(name) + "/open", {default: makeDefault});
    window.location.href = "/";
  } catch (problem) { failed("gardens-result")(problem); }
}

/* ---- plan: find a crop or planting by a few letters, and set its bags (#353) ---- */
let findTimer = null;
function findSoon() {
  clearTimeout(findTimer);
  findTimer = setTimeout(findCrops, 250);
}
async function findCrops() {
  const text = document.getElementById("find").value.trim();
  const list = document.getElementById("find-results");
  list.textContent = "";
  if (text.length < 2) return;
  try {
    const found = await call("GET", "/find?kind=variety&limit=12&q=" + encodeURIComponent(text));
    if (!found.length) { list.textContent = "Nothing matches: try fewer letters, or another part of the name."; return; }
    for (const match of found) list.appendChild(foundRow(match));
  } catch (problem) { list.textContent = problem.message; }
}
function foundRow(match) {
  const block = document.createElement("div");
  block.className = "found-variety";
  const row = document.createElement("div");
  row.className = "found";
  const add = document.createElement("button");
  add.textContent = "Add";
  add.onclick = function () { toggleVarietyPlantings(block, match.name, add); };
  row.appendChild(add);
  const name = document.createElement("span");
  name.textContent = (match.code ? match.code + "  " : "") + match.name +
    (match.in_plan ? "  · in the plan, " + match.bags + " bag(s)" : "");
  row.appendChild(name);
  block.appendChild(row);
  return block;
}
async function toggleVarietyPlantings(block, variety, button) {
  const open = block.querySelector(".found-plantings");
  if (open) { open.remove(); return; }
  const list = document.createElement("div");
  list.className = "found-plantings";
  list.textContent = "The plantings recommended for " + variety + "…";
  block.appendChild(list);
  try {
    const offered = await call("GET", "/find/plantings/" + encodeURIComponent(variety));
    list.textContent = "";
    if (!offered.plantings.length) { list.textContent = "No plantings recommended for " + variety + " yet."; return; }
    for (const planting of offered.plantings) list.appendChild(plantingRow(planting, offered));
    const first = list.querySelector("input");
    if (first) first.focus();
  } catch (problem) { list.textContent = problem.message; }
}
/* Today on this computer's calendar, as YYYY-MM-DD. Not a date field's own setter, which writes the date in UTC: from
   7 p.m. in New York it is already tomorrow (#554; @hesco, in chat, 2026-12-24 21:42: "Not yet 10pm here, but
   already says its Christmas Day"). */
function localToday() {
  const now = new Date();
  const twoDigits = function (number) { return String(number).padStart(2, "0"); };
  return now.getFullYear() + "-" + twoDigits(now.getMonth() + 1) + "-" + twoDigits(now.getDate());
}
/* Every bags field the page script makes: whole bags, from 0, as BAGS_FIELD in Python (#554). */
function bagsField() {
  const field = document.createElement("input");
  field.type = "number";
  field.min = "0";
  field.step = "1";
  field.inputMode = "numeric";
  return field;
}
function plantingRow(planting, offered) {
  const row = document.createElement("div");
  row.className = "found found-planting";
  const bags = bagsField();
  bags.value = planting.bags || "";
  bags.placeholder = "bags";
  bags.setAttribute("aria-label", "bags for " + planting.words);
  const set = document.createElement("button");
  set.textContent = "Set bags";
  set.onclick = function () { setBags(planting.planting_id, bags.value || 0, offered.variety); };
  bags.onkeydown = function (event) { if (event.key === "Enter") set.click(); };
  const words = document.createElement("span");
  words.textContent = (planting.code ? planting.code + " " : "") + "for variety " +
    (offered.variety_code || offered.variety) + "  " + planting.words +
    (planting.in_plan ? "  · in the plan, " + planting.bags + " bag(s)" : "");
  row.appendChild(bags);
  row.appendChild(set);
  row.appendChild(words);
  return row;
}
function chooseVariety(variety) {
  const choice = document.getElementById("variety");
  choice.value = variety;
  loadWindows();
  choice.scrollIntoView({behavior: "smooth", block: "center"});
}
/* ---- Harvest by Week (#354): a hungry week's plantings, one at a time or all at once ---- */
function gapBags(input) {
  const inPlan = Number(input.dataset.bagsInPlan || 0);
  const typed = input.value === "" ? null : Number(input.value);
  return {planting_id: input.dataset.plantingId, bags: typed, in_plan: inPlan};
}
async function viewAllCandidates(index, link) {
  const list = document.getElementById("run-" + index);
  const run = list.closest("details.gap-run");
  link.textContent = "Finding every available planting for these weeks…";
  try {
    const all = await call("GET", "/gaps/runs/" + index + "/candidates");
    list.textContent = "";
    for (const candidate of all.candidates) list.appendChild(candidateItem(candidate, all.weeks));
    link.parentElement.innerHTML = "All " + all.candidates.length + " available" + FOOTNOTE_AVAILABLE +
      " planting(s) that harvest in these weeks.";
    if (run.dataset.edited) gapRunStanding(run);
  } catch (problem) { link.textContent = problem.message; }
}
function candidateItem(candidate, weeks) {
  const item = document.createElement("li");
  const pounds = document.createElement("span");
  pounds.className = "estimate";
  pounds.textContent = candidate.pounds_per_bag_in_gap.toFixed(1) + " lb a bag in these weeks";
  if (candidate.too_late) {
    item.append(candidate.variety + ": its sowing date has passed; ", pounds, " next year");
    return item;
  }
  item.className = "gap-candidate";
  const bags = bagsField();
  bags.className = "gap-bags";
  bags.dataset.bagsInPlan = String(candidate.bags_in_plan || 0);
  if (candidate.bags_in_plan) bags.value = String(candidate.bags_in_plan);
  bags.dataset.plantingId = candidate.planting_id;
  bags.dataset.lbPerBagWeek = String(candidate.pounds_per_bag_in_gap / Math.max(weeks, 1));
  bags.setAttribute("aria-label", "bags of " + candidate.variety);
  bags.oninput = function () { gapStanding(bags); };
  const size = document.createElement("span");
  size.className = "gap-bag-size";
  size.textContent = candidate.bag_size_gal ? candidate.bag_size_gal + "g bags" : "bags";
  const label = document.createElement("label");
  label.append(bags, " ", size);
  item.append(label, " " + candidate.variety + ": sow or plant by " + candidate.action_date + "; ", pounds);
  if (candidate.bags_in_plan) {
    const growing = document.createElement("span");
    growing.className = "gap-growing";
    growing.textContent = " (in your plan: " + candidate.bags_in_plan + " bag(s))";
    item.append(growing);
  }
  return item;
}
/* ---- the running total: what the boxes add to the window's weekly harvest, against the hunger threshold ---- */
function gapStanding(input) {
  const run = input.closest("details.gap-run");
  if (!run) return;
  run.dataset.edited = "yes";
  gapRunStanding(run);
}
/* Opening one hungry window closes the one open before (@hesco, in chat, 2026-12-23 07:26); details name= does
   this where the webview knows it, and this listener where it doesn't. */
document.addEventListener("toggle", function (event) {
  const opened = event.target;
  if (!(opened instanceof HTMLDetailsElement) || !opened.matches("details.gap-run") || !opened.open) return;
  for (const other of document.querySelectorAll("details.gap-run[open]")) {
    if (other !== opened) other.open = false;
  }
}, true);
const FOOTNOTE_AVAILABLE = "<sup class='footnote-mark'><a href='#footnote-5'>5</a></sup>";
/* A brief glow on a line whose numbers just changed, so the grower sees what a bag count does to the plan (@hesco,
   in chat, 2026-12-23 09:45); removing the class and reading the width restarts it on every change. */
function drawAttentionTo(element) {
  element.classList.remove("just-changed");
  void element.offsetWidth;
  element.classList.add("just-changed");
}
function standingPhrase(text) {
  const phrase = document.createElement("span");
  phrase.className = "gap-standing-phrase";
  phrase.textContent = text;
  return phrase;
}
function gapRunStanding(run) {
  let added = 0;
  for (const box of run.querySelectorAll(".gap-bags")) {
    const inPlan = Number(box.dataset.bagsInPlan || 0);
    const bags = box.value === "" ? inPlan : Number(box.value);
    added += (bags - inPlan) * Number(box.dataset.lbPerBagWeek || 0);
  }
  const shortWeekly = Number(run.dataset.shortfallLb) / Math.max(Number(run.dataset.weeks), 1);
  const left = shortWeekly - added;
  const standing = run.querySelector(".gap-standing");
  standing.hidden = false;
  const addedWords = "You've added to your weekly projected harvest in this window " + added.toFixed(1) + " lb,";
  const thresholdWords = left > 0.05
    ? "still " + left.toFixed(1) + " lb shy of the hunger threshold set above."
    : "which clears the hunger threshold set above by " + (-left).toFixed(1) + " lb.";
  standing.replaceChildren(standingPhrase(addedWords), " ", standingPhrase(thresholdWords));
  drawAttentionTo(standing);
  standing.classList.toggle("gap-met", left <= 0.05);
}
async function refreshWeeks(button) {
  working(button, "Refreshing…");
  window.location.reload();
}
async function addAllGapBags(button) {
  if (button.disabled) return;
  const wanted = Array.from(document.querySelectorAll(".gap-bags")).map(gapBags).filter(function (item) {
    return item.bags !== null && item.bags >= 0 && item.bags !== item.in_plan;
  }).map(function (item) { return {planting_id: item.planting_id, bags: item.bags}; });
  if (!wanted.length) { show("gap-result", "No box differs from the plan yet: nothing to add.", "warn"); return; }
  const done = working(button, "Adding " + wanted.length + " planting(s)…");
  try {
    const answer = await call("POST", "/plantings/bags", {plantings: wanted});
    show("gap-result", "Set the bags of " + answer.set.length + " planting(s). Recalculating the weeks…", "ok");
    window.location.reload();
  } catch (problem) { done(); failed("find-result")(problem); }
}

/* ---- Harvest by Week (#354): the hunger threshold, then the page again ---- */
async function setHungerThreshold(button) {
  if (button.disabled) return;
  const pounds = Number(document.getElementById("hunger-threshold").value || 0);
  const done = working(button, "Recalculating…");
  show("hunger-result", "Saving " + (pounds ? pounds + " lb a week" : "no threshold (garden's own rule)") + "…");
  try {
    await call("PATCH", "/settings/hunger-threshold", {need_lb_per_week: pounds});
    show("hunger-result", "Saved. Recalculating the chart and the hungry weeks…", "ok");
    window.location.reload();
  } catch (problem) {
    done();
    failed("hunger-result")(problem);
  }
}
async function setBags(plantingId, bags, variety) {
  try {
    const done = await call("PATCH", "/plantings/" + encodeURIComponent(plantingId) + "/bags",
                            {bags: Number(bags), variety: variety || null});
    const said = done.added && done.bags ? " added to the plan with " + done.bags + " bag(s)" :
                 !done.rows.length ? " isn't in the plan; nothing to set" :
                 ": " + done.bags + " bag(s)" + (done.bags ? "" : " (disabled)");
    const onHarvestByWeek = document.getElementById("add-a-crop");
    if (onHarvestByWeek && done.rows.length) {
      afterAddingOnHarvestByWeek((variety || plantingId) + said);
      return;
    }
    show("find-result", plantingId + said + (done.rows.length ? ". Updating the plan…" : "."), "ok");
    if (done.rows.length) setTimeout(function () { window.location.reload(); }, 600);
  } catch (problem) { failed("find-result")(problem); }
}
/* On Harvest by Week, a crop added with Find a crop clears the search and redraws the windows, coming back to Find a
   crop (@hesco, in chat, 2026-12-23 07:31); it waits only while bags typed into the windows are still unsaved, which
   a reload would lose. */
function afterAddingOnHarvestByWeek(said) {
  document.getElementById("find").value = "";
  document.getElementById("find-results").textContent = "";
  const unsaved = Array.from(document.querySelectorAll(".gap-bags")).map(gapBags)
    .filter(function (box) { return box.bags !== null && box.bags !== box.in_plan; });
  if (unsaved.length) {
    show("find-result", said + ". Press Add these Plantings to the Plan above to keep the " + unsaved.length +
         " number(s) you typed there, then Refresh to see this crop in the windows.", "ok");
    return;
  }
  show("find-result", said + ". Updating the windows…", "ok");
  setTimeout(function () {
    window.location.hash = "add-a-crop";
    window.location.reload();
  }, 600);
}

/* ---- plan: add a variety ---- */
async function loadWindows() {
  const variety = document.getElementById("variety").value;
  const choice = document.getElementById("window");
  choice.textContent = "";
  if (!variety) return;
  try {
    const data = await call("GET", "/windows/" + encodeURIComponent(variety));
    for (const window_ of data.windows) {
      const option = document.createElement("option");
      option.value = JSON.stringify([window_.anchor, window_.start_method]);
      option.textContent = window_.label;
      choice.appendChild(option);
    }
    show("enable-result", data.windows.length ? "Templates from: " + data.templates_from
                                             : "No planting windows for " + variety + ".");
  } catch (problem) { failed("enable-result")(problem); }
}
async function enableVariety(confirm) {
  const choice = document.getElementById("window").value;
  if (!choice) { show("enable-result", "Choose a variety and a window first.", "warn"); return; }
  const [anchor, startMethod] = JSON.parse(choice);
  const body = {variety: document.getElementById("variety").value, window: anchor, start_method: startMethod,
                bags: Number(document.getElementById("bags").value || 0), confirm: confirm};
  const successions = document.getElementById("successions").value;
  if (successions) body.successions = Number(successions);
  try {
    const data = await call("POST", "/plantings/enable", body);
    const lines = data.added.map(rowLine);
    const rebagged = data.bags_set.map(function (planting) {
      return planting.planting_id + " #" + planting.planting_number + ": " + planting.bags_before + " → " +
             data.bags + " bag(s)";
    });
    if (data.applied) {
      const done = [];
      if (lines.length) done.push("added " + lines.length + " row(s)");
      if (rebagged.length) done.push("set the bags of " + rebagged.length + " planting(s) already in the plan");
      show("enable-result", done.join("; ") + ". Reloading…", "ok");
      location.reload();
    }
    else if (!lines.length && !rebagged.length) {
      show("enable-result", "Already in the plan with " + data.bags + " bag(s). More successions add more " +
           "plantings; Bags 0 takes it out.");
    }
    else {
      const would = [];
      if (lines.length) would.push("Would add " + lines.length + " row(s):\n" + lines.join("\n"));
      if (rebagged.length) would.push("Already in the plan; would set its bags:\n" + rebagged.join("\n"));
      show("enable-result", would.join("\n") + "\nPress Add to plan to apply.");
    }
  } catch (problem) { failed("enable-result")(problem); }
}
async function disableVariety(variety, confirm) {
  try {
    const data = await call("POST", "/plantings/disable", {variety: variety, confirm: confirm});
    if (data.applied) { location.reload(); return; }
    if (window.confirm("Set " + data.would_disable.length + " row(s) of " + variety + " to 0 bags?"))
      disableVariety(variety, true);
  } catch (problem) { failed("enable-result")(problem); }
}

/* ---- plan: record progress ---- */
async function recordStatus(button) {
  const row = button.closest("tr");
  const status = row.querySelector("select").value;
  const date = row.querySelector("input[type=date]").value;
  const body = {status: status, row_type: row.dataset.rowType, planting_number: Number(row.dataset.number)};
  if (date && status !== "none") body.date = date;
  try {
    await call("PATCH", "/plantings/" + encodeURIComponent(row.dataset.plantingId), body);
    row.querySelector(".saved").textContent = "saved";
  } catch (problem) { row.querySelector(".saved").textContent = problem.message; return; }

  // Progress that completes a step is logged too, as garden plant status does: the pop-over opens with the date
  // saved, for the count and a note; Cancel leaves the progress saved and the step unlogged (#491).
  const completesStep = (row.dataset.doneStatuses || "").split(" ").includes(status);
  if (completesStep && row.dataset.entryType && !row.classList.contains("step-logged")) {
    openLogStepFor(row, date || localToday());
  }
}

/* ---- log a past step from the Plan page (#491) ---- */
let loggingRow = null;
/* Log… on every row (#504): anything that happened to this planting or variety, from the kinds that can name one.
   It opens on the row's own step while that isn't logged yet, otherwise on harvest. */
let PLAN_LOG_GROUPS = null;
async function loadPlanLogChoices() {
  if (PLAN_LOG_GROUPS) return;
  PLAN_LOG_GROUPS = await call("GET", "/journal/groups?for=planting");
  if (!JOURNAL_TYPES.length) JOURNAL_TYPES = await call("GET", "/journal/types");
  const groupChoice = document.getElementById("log-group");
  for (const group of PLAN_LOG_GROUPS) {
    const option = document.createElement("option");
    option.value = group.title;
    option.textContent = group.title;
    groupChoice.appendChild(option);
  }
}
function logGroupChosen(kindWanted) {
  const title = document.getElementById("log-group").value;
  const group = PLAN_LOG_GROUPS.find(function (each) { return each.title === title; });
  const choice = document.getElementById("log-type");
  choice.textContent = "";
  for (const name of (group ? group.kinds : [])) {
    const option = document.createElement("option");
    option.value = name;
    option.textContent = name;
    choice.appendChild(option);
  }
  if (kindWanted) choice.value = kindWanted;
  logFields();
}
function logFields() {
  const kind = JOURNAL_TYPES.find(function (each) { return each.name === document.getElementById("log-type").value; });
  document.getElementById("log-help").textContent = kind ? kind.help : "";
  detailFields(kind, document.getElementById("log-fields"), ["note", "planting", "variety"]);
}
async function openLog(button) {
  await openLogFor(button.closest("tr"), null);
}
function openLogStepFor(row, date) {
  /* Saving Progress that completes a step (#491): the pop-over opens on that step, dated as saved. */
  openLogFor(row, date);
}
async function openLogFor(row, savedDate) {
  loggingRow = row;
  try { await loadPlanLogChoices(); } catch (problem) { toast(problem.message, "fail"); return; }

  const stepWaiting = Boolean(savedDate) || loggingRow.classList.contains("step-not-logged");
  const kindWanted = stepWaiting ? loggingRow.dataset.entryType : "harvest";
  const group = PLAN_LOG_GROUPS.find(function (each) { return each.kinds.includes(kindWanted); });
  document.getElementById("log-group").value = group ? group.title : PLAN_LOG_GROUPS[0].title;
  logGroupChosen(kindWanted);

  document.getElementById("log-step-title").textContent = "Log: " + loggingRow.dataset.variety;
  document.getElementById("log-step-what").textContent =
    "variety " + (loggingRow.dataset.varietyCode || "") + " (" + loggingRow.dataset.variety + ") · planting " +
    (loggingRow.dataset.plantingCode || "") + " (" + loggingRow.dataset.plantingId + "), " + loggingRow.dataset.rowType;
  document.getElementById("log-step-date").value = savedDate ||
    (stepWaiting ? loggingRow.dataset.actionDate : localToday());
  document.getElementById("log-step-note").value = "";
  document.getElementById("log-step-result").textContent = "";
  document.getElementById("log-step").showModal();
}
async function recordLog() {
  const entryType = document.getElementById("log-type").value;
  const kind = JOURNAL_TYPES.find(function (each) { return each.name === entryType; });
  const names = kind ? kind.details.map(function (detail) { return detail.name; }) : [];
  const values = {note: document.getElementById("log-step-note").value};
  for (const input of document.querySelectorAll("#log-fields [data-detail]")) {
    values[input.dataset.detail] = input.type === "checkbox" ? input.checked : input.value;
  }
  if (names.includes("planting")) values.planting = loggingRow.dataset.plantingId;
  if (names.includes("variety")) values.variety = loggingRow.dataset.variety;
  try {
    const entry = await call("POST", "/journal", {entry_type: entryType, values: values,
                                                  happened_on: document.getElementById("log-step-date").value});
    document.getElementById("log-step").close();
    noticeAfterReload({text: "Logged " + entry.entry_type + ", " + entry.happened_on + ": " + entry.described + ".",
                       kind: "ok", link: {href: "/journal", text: "See the journal"}});
    window.location.reload();
  } catch (problem) { document.getElementById("log-step-result").textContent = problem.message; }
}

/* ---- seeds ---- */
let seedRecordFile = null;
async function readSeedPage() {
  const url = document.getElementById("seed-url").value.trim();
  const file = document.getElementById("seed-file").files[0];
  if (!url) { show("seed-result", "Give the product page's address (also for a saved page).", "warn"); return; }
  const body = {url: url};
  if (file) body.html = await file.text();
  show("seed-result", file ? "Reading the saved page…" : "Fetching the page (robots.txt is respected)…");
  try {
    const data = await call("POST", "/seeds/read", body);
    seedRecordFile = data.record_file;
    document.getElementById("seed-name").value = data.suggested_name || "";
    document.getElementById("seed-apply").hidden = false;
    show("seed-result", describeRecord(data.record) + (data.suggested_name ? ""
         : "\nThis listing needs a variety name: Crop 'Cultivar'."));
  } catch (problem) { failed("seed-result")(problem); }
}
function describeRecord(record) {
  const offers = record.offers.map(offer => "  " + offer.label + ": " +
      (offer.price_usd == null ? "no price" : "$" + offer.price_usd.toFixed(2)) +
      (offer.seed_count ? ", " + offer.seed_count + " seeds" + (offer.seed_count_estimated ? " (estimated)" : "") : "") +
      (offer.price_matched_by_range ? "  (price ESTIMATED from the page's range)" : ""));
  return [record.product.name + " — " + record.vendor.name, "Price options:", ...offers,
          "Found: " + (record.found.join(", ") || "nothing"), "Not found: " + (record.missing.join(", ") || "nothing")]
         .join("\n");
}
async function applySeedRecord(confirm) {
  if (!seedRecordFile) return;
  const body = {record_file: seedRecordFile, name: document.getElementById("seed-name").value.trim(),
                update: document.getElementById("seed-update").checked, confirm: confirm};
  try {
    const data = await call("POST", "/seeds/apply", body);
    if (data.applied) show("seed-result", data.lines.join("\n"), "ok");
    else show("seed-result", (data.new_variety ? "Would add the new variety " : "Would add prices to ") +
              data.variety + " (" + data.offers.length + " price option(s))" +
              (data.update ? ", and update its facts from the page" : "") + ". Press Apply to save.");
  } catch (problem) { failed("seed-result")(problem); }
}
"""
STATUS_CHOICES = ["none"] + [status for status in schema.STATUS_ORDER if status != "new"]

PAGES = {}      # path -> (title, function(data_folder) -> body HTML)


def page(path, title):
    def register(function):
        PAGES[path] = (title, function)
        return function
    return register


def render(path, window):
    """(status, HTML) for a path: 200 with the page, or 404. window: the WindowGarden the page shows (a data folder is
    taken as one). With no garden yet, every page is the Gardens page, where a first run starts (#352). Pages for the
    desktop app's window say so, and offer there to restore its size and place (#483)."""
    if not isinstance(window, window_gardens.WindowGarden):
        window = window_gardens.WindowGarden(window)

    status, page_html = render_page(path, window)
    if getattr(window, "desktop", False):
        page_html = page_html.replace("<body>", "<body data-desktop='1'>", 1)
    return status, page_html


def render_page(path, window):
    data_folder = window.data_folder
    footer = footer_line(data_folder) if data_folder else ""

    # the documentation needs no garden: it can be read before the first one is made (rule 9)
    if path.startswith(library_view.ADDRESS_PREFIX):
        return library_page(path[len(library_view.ADDRESS_PREFIX):], footer)

    if path == GARDENS_PATH or not data_folder:
        title = "Welcome to garden-plan" if not data_folder else PAGES[GARDENS_PATH][0]
        return 200, document(title, gardens_page(window), footer)

    if path == REPORT_READ_PATH:
        return 200, report_window.read_here_html(data_folder)


    if path == RESTORE_PATH:
        # the desktop window applies the size and place without loading this (#483); a browser has nothing to do
        return 200, document("Nothing to restore here", "<p>Only the desktop window has a size and place to restore. "
                             "<a href='/'>Back to the plan</a></p>", footer)

    if path == QUIT_PATH:
        # the desktop window exits before this loads (#482); in a browser, garden serve keeps running
        return 200, document("garden is still running", "<p>Close this tab when you're done. garden serve keeps "
                             "running until you stop it: Ctrl-C where you started it.</p>", footer)

    if path not in PAGES:
        return 404, document("Not found", "<p>No page %s.</p>" % escape(path), footer)

    title, body = PAGES[path]
    feed = ad_feed.read_feed(data_folder)
    heading, under_heading = plan_heading(data_folder) if path == "/" else (None, "")
    return 200, document(title, body(data_folder), footer, card_space(feed), shop_link(feed), heading, under_heading)


def bug_page(lines, saved_path=None):
    """The page shown when garden hits a bug while drawing one (#363): the plain message, never a traceback."""
    paragraphs = "".join("<p>%s</p>" % escape(line) for line in lines)
    return document("Something broke", paragraphs + "<p><a href='/'>Back to the plan</a></p>")


def garden_name(data_folder):
    """The garden's name (garden.name in its garden.toml, else its folder's), or None outside a garden."""
    garden_folder = os.path.dirname(os.path.abspath(data_folder))

    if not os.path.isfile(os.path.join(garden_folder, paths.CONFIG_NAME)):
        return None

    return gardens.display_name(garden_folder)


def footer_line(data_folder):
    """"Garden: NAME · garden VERSION", the line at the foot of every page."""
    parts = []

    name = garden_name(data_folder)
    if name:
        parts.append("Garden: %s" % escape(name))

    parts.append("garden %s" % escape(version.describe()))
    return " · ".join(parts)


def card_space(feed):
    """The card space below the page (#444): today's card, its two lines and the feed's disclosure, or "" (nothing at
    all, so no gap) when there is no feed, ads are off, or the feed has a problem."""
    if not feed:
        return ""

    card = feed["card"]
    link = card.get("link") if str(card.get("link") or "").startswith(("https://", "http://")) else None
    picture = "<img src='%s' alt='%s'>" % (card["picture"], escape(card.get("alt") or card.get("line1") or ""))
    line1 = escape(card.get("line1") or "")
    line2 = escape(card.get("line2") or "")

    if link:
        picture = "<a href='%s' target='_blank' rel='noopener'>%s</a>" % (escape(link), picture)
        line1 = "<a class='line1' href='%s' target='_blank' rel='noopener'>%s</a>" % (escape(link), line1)
    else:
        line1 = "<span class='line1'>%s</span>" % line1

    about = escape(feed["disclosure"])
    if feed["turn_off"]:
        about += " · <a href='%s' target='_blank' rel='noopener'>%s</a>" % (
            escape(feed["turn_off"]["link"]), escape(feed["turn_off"]["label"] or "Turn ads off"))

    return ("<aside class='card-space' aria-label='%s'>%s<div class='lines'>%s<span class='line2'>%s</span>"
            "<span class='about'>%s</span></div></aside>" % (escape(feed["disclosure"]), picture, line1, line2, about))


def shop_link(feed):
    """The menu's Shop item, when the feed gives a shop address; "" otherwise."""
    if not feed or not feed["shop"]:
        return ""
    return "<a href='%s' target='_blank' rel='noopener'>%s</a>" % (
        escape(feed["shop"]["link"]), escape(feed["shop"]["label"] or "Shop"))


def document(title, body, footer="", cards="", shop="", heading=None, under_heading=""):
    """A whole page. heading: the page's own heading when it says more than its title (the Plan page names its garden,
    #482); under_heading: a line of HTML just under it."""
    links = menu_html()
    tour_link = ""
    tour_data = "<script>const TOUR = %s;</script>" % json.dumps({"steps": tour.STEPS, "labels": tour.LABELS})
    return ("<!DOCTYPE html><html><head><meta charset='utf-8'><title>%s · garden</title><style>%s</style></head>"
            "<body><header><nav>%s%s%s</nav><div class='logo-slot' aria-hidden='true'>logo</div></header>"
            "<h1 id='page-title'>%s</h1>%s%s%s<footer id='garden-name'>%s</footer>%s%s%s<script>%s</script></body></html>"
            % (escape(title), STYLE, links, shop, tour_link, escape(heading or title), under_heading, body, cards,
               footer, SHORTCUTS_LINE, NEW_GARDEN_DIALOG + WINDOW_GEOMETRY_DIALOG, tour_data, SCRIPT))


# The window's keys (#482), listed under every page; Cmd in place of Ctrl on a Mac.
# The menus and the keys, a line each, for the eye to find (@hesco, in chat, 2027-01-01 20:00)
SHORTCUTS_LINE = ("<p class='keys note'>Menus: Alt-F File · Alt-G Garden · Alt-R Reports · Alt-D Docs · Alt-S Support.<br>"
                  "Keys: Ctrl-O open a garden · Ctrl-S save · Ctrl-Shift-S save as · Ctrl-P print the report · "
                  "Ctrl-Q quit</p><div id='toast' class='toast' role='status' hidden></div>")

# #483: the offer to put the window back where it was; only the desktop window asks (body data-desktop).
WINDOW_GEOMETRY_DIALOG = ("<dialog id='window-geometry'><p id='window-geometry-text'></p>"
                          "<div id='window-profiles'></div>"
                          "<p id='window-profile-naming'>Name last time's size and place, to choose it again: "
                          "<input id='window-profile-name' size='16' placeholder='desk-home, laptop'> "
                          "<button onclick='nameWindowProfile()'>Save the name</button></p>"
                          "<p><button id='window-geometry-restore'>Restore</button> "
                          "<button onclick=\"document.getElementById('window-geometry').close()\">Not now</button></p>"
                          "</dialog>")

# Ctrl-Shift-S: Save As, the garden shown, plan and all, under a name no garden has (#482).
NEW_GARDEN_DIALOG = ("<dialog id='new-garden'><form method='dialog' onsubmit='return false'><b>Save as a new garden</b>"
                     "<p>Its name: <input id='new-garden-name' size='30' oninput='checkGardenName()'></p>"
                     "<p id='new-garden-note' class='note'></p>"
                     "<button id='new-garden-make' onclick='makeNewGarden()'>Make it</button> "
                     "<button onclick='closeNewGarden()'>Cancel</button></form></dialog>")

QUIT_PATH = "/window/quit"
RESTORE_PATH = "/window/restore"


def plan_heading(data_folder):
    """(heading, the line under it): "Plan — NAME" and a link to choose another garden (@hesco, in chat,
    2026-12-21 15:13)."""
    name = garden_name(data_folder)
    heading = "Plan — %s" % name if name else "Plan"
    return heading, "<p id='choose-garden'><a href='%s'>Choose another garden</a></p>" % GARDENS_PATH


# The menu in four groups, with Alt-key shortcuts (@hesco, in chat, 2026-12-21 20:06; #489): Alt and a group's letter
# opens it, the item's letter goes there. An item is a page's path, TOUR, ("library", page, label) for a page of the
# documentation, shown in the window, ("elsewhere", key) for a page on GitHub, or ("soon", label) for one not built yet.
TOUR = "tour"
# File: the window's Ctrl keys, each also in a menu, at the far left where a desktop app keeps them (@hesco, in chat,
# 2027-01-01 20:00). ("action", label, script, ctrl key) runs the script the Ctrl key does.
FILE_MENU = [
    (("action", "Open a Garden", "window.location.href = '/gardens'", "Ctrl-O"), "o"),
    (("action", "Save snapshot", "saveThePlan()", "Ctrl-S"), "s"),
    (("action", "Save snapshot as", "openNewGarden()", "Ctrl-Shift-S"), "a"),
    (("action", "Print Garden Plan", "printTheReport()", "Ctrl-P"), "p"),
    (("action", "Quit Garden", "window.location.href = '/window/quit'", "Ctrl-Q"), "q"),
]
MENUS = [
    ("File", "f", FILE_MENU),
    ("Garden", "g", [("/gardens", "g"), ("/", "p"), ("/journal", "j"), ("/history", "h"),
                     (("soon", "Wish-list"), "w"), ("/seeds", "s"), (("soon", "Upgrade"), "u")]),
    ("Reports", "r", [("/report", "r"), ("/doctor", "h"), ("/weeks", "w"), ("/shop", "s")]),
    ("Docs", "d", [(TOUR, "t"), ("/glossary", "g"), (("library", "docs/app/snapshots.md", "Snapshots"), "n"),
                   (("library", "docs/INDEX.md", "Index"), "i")]),
    ("Support", "s", [("/feedback", "f"), (("library", "docs/CONTRIBUTING.md", "Contribute"), "c"),
                      (("soon", "Subscribe"), "s")]),
]


def library_page(relative, footer):
    """A page of the documentation library, in the window (#489): Back, the library's index, then the page."""
    try:
        title, body = library_view.read_page(relative)
    except GardenError as problem:
        return 404, document("Not in the library", "<p>%s.</p>" % escape(str(problem)), footer)

    bar = ("<p class='library-bar'><a href='#' onclick='history.back(); return false;'>Back</a> <kbd>Alt-←</kbd> · "
           "<a href='%sdocs/INDEX.md'>The library's index</a> · <code>%s</code></p>"
           % (library_view.ADDRESS_PREFIX, escape(relative)))
    return 200, document(title, bar + "<article id='library-page' class='library' data-page='%s'>%s</article>"
                         % (escape(relative), body), footer)


def menu_html():
    """The menu's five groups, each a button that opens its list: the group's letter underlined in its title, and
    each item's whole shortcut beside it, "Alt-G J", once the group is open (@hesco, in chat, 2026-12-23 20:39)."""
    in_menus = {item for _, _, items in MENUS for item, _ in items if isinstance(item, str)}
    groups = []
    for group_label, group_key, items in MENUS:
        if group_label == "Garden":
            # a page not placed in a group yet still has a way in
            items = items + [(path, "") for path in PAGES if path not in in_menus]
        entries = "".join(menu_item(item, key, group_key) for item, key in items)
        groups.append("<div class='menu' data-key='%s'><button type='button' class='menu-title' "
                      "onclick='toggleMenu(this.parentNode)' aria-expanded='false' aria-keyshortcuts='Alt+%s'>%s"
                      "</button><ul class='menu-items' hidden>%s</ul></div>"
                      % (group_key, group_key.upper(), key_underlined(group_label, group_key), entries))
    return "".join(groups)


def key_underlined(label, key):
    """The label with its key's letter underlined: the first letter that matches, whatever its case."""
    place = label.lower().find(key.lower())
    if place < 0:
        return escape(label)
    return "%s<u>%s</u>%s" % (escape(label[:place]), escape(label[place]), escape(label[place + 1:]))


def menu_item(item, key, group_key=""):
    """One item of a group: a link, the tour, a page on GitHub, or one coming soon, with its whole shortcut."""
    shortcut = "<kbd>Alt-%s %s</kbd>" % (group_key.upper(), key.upper()) if key else ""
    if isinstance(item, tuple) and item[0] == "action":
        label, script, ctrl_key = item[1], item[2], item[3]
        link = ('<a href="#" onclick="closeMenu(); %s; return false;">%s</a>' % (escape(script), escape(label)))
        return "<li data-key='%s'>%s<kbd>Alt-%s %s / %s</kbd></li>" % (key, link, group_key.upper(), key.upper(),
                                                                     escape(ctrl_key))
    if item == TOUR:
        link = '<a id="nav-tour" href="/?tour=0" onclick="startTour(); return false;">Take the tour</a>'
    elif isinstance(item, tuple) and item[0] == "library":
        link = '<a id="nav-%s" href="%s%s">%s</a>' % (item[2].lower(), library_view.ADDRESS_PREFIX, item[1],
                                                       escape(item[2]))
    elif isinstance(item, tuple) and item[0] == "elsewhere":
        link = ("<a href='%s' onclick='openElsewhere(%s); return false;'>%s</a>"
                % (escape(feedback.ADDRESSES[item[1]]), escape(json.dumps(item[1])), escape(item[1].capitalize())))
    elif isinstance(item, tuple) and item[0] == "soon":
        return ("<li data-key='%s' data-soon='%s'><span class='soon'>%s (coming soon)</span>%s</li>"
                % (key, escape(item[1]), escape(item[1]), shortcut))
    elif item in PAGES:
        link = '<a id="nav-%s" href="%s">%s</a>' % (nav_id(item), item, escape(PAGES[item][0]))
    else:
        return ""
    return "<li data-key='%s'>%s%s</li>" % (key, link, shortcut)


def nav_id(path):
    """'/' -> 'plan', '/weeks' -> 'weeks': the menu link's id, for the tour to point at."""
    return path.strip("/") or "plan"


def escape(value):
    return html.escape("" if value is None else str(value))


def table(headings, rows, number_columns=()):
    head = "".join("<th%s>%s</th>" % (" class='number'" if index in number_columns else "", escape(heading))
                   for index, heading in enumerate(headings))
    body = ""
    for row in rows:
        cells = "".join("<td%s>%s</td>" % (" class='number'" if index in number_columns else "", escape(value))
                        for index, value in enumerate(row))
        body += "<tr>%s</tr>" % cells
    return "<table><tr>%s</tr>%s</table>" % (head, body)


def by_action_date(plantings):
    """The plan in the order its work comes (@hesco, in chat, 2026-12-21 20:14: "sorted chronologically by Action
    date"): earliest action first; a row with no date yet last; ties by variety, then step."""
    return sorted(plantings, key=lambda planting: (planting.get("action_date") is None or planting.get("action_date") == "",
                                                   str(planting.get("action_date") or ""),
                                                   str(planting.get("species_variety") or ""),
                                                   str(planting.get("row_type") or "")))


@page("/", "Plan")
def plan_page(data_folder):
    """What is enabled, with its dates (`garden plant list --enabled --dates`), and the forms to change it (#102)."""
    connection = db.connect(data_folder)
    try:
        plantings = by_action_date(plant_list.list_plantings(connection, enabled=True, dates=True))
        logged = logged_steps(connection)
        codes.ensure(connection)
        codes_known = {"variety": codes.codes_by_name(connection, "variety"),
                       "planting": codes.codes_by_name(connection, "planting")}
        disabled = [planting for planting in plant_list.list_plantings(connection)
                    if not float(planting["bags_to_plant"] or 0) > 0]
        varieties = [variety for (variety,) in connection.execute("SELECT variety FROM varieties ORDER BY variety")]
    finally:
        connection.close()

    parts = [find_form(), enable_form(varieties)]
    if not plantings:
        parts.append("<p>Nothing enabled yet.</p>")
        if disabled:
            parts.append(bulk_bar())
            parts.append(disabled_section(disabled))
        return "".join(parts)

    parts.append("<p>%d enabled planting step(s). Record progress on any row; the date defaults to today.</p>"
                 % len(plantings))
    parts.append(progress_table(plantings, logged, codes_known=codes_known))
    parts.append(LOG_STEP_DIALOG)
    if disabled:
        parts.append(disabled_section(disabled))
    return "".join(parts)


def disabled_section(plantings):
    """The plan's rows at 0 bags (#479): disabled, not gone, so they stay on the page, folded away under the table.
    Checking them and resizing puts them back; the table's check-all box leaves them alone."""
    rows = []
    for planting in plantings:
        rows.append("<tr data-planting-id='%s' data-row-type='%s' data-number='%s'>"
                    "<td><input type='checkbox' class='pick' onchange='bulkPicked()' aria-label='choose this row'></td>"
                    "<td>%s</td><td>%s</td><td>%s</td></tr>"
                    % (escape(planting["planting_id"]), escape(planting["row_type"]),
                       escape(planting["planting_number"]), escape(planting["species_variety"]),
                       escape(planting["row_type"]), escape(planting["planting_number"])))

    headings = "<tr><th></th><th>Variety</th><th>Step</th><th>Planting</th></tr>"
    summary = ("%d planting step(s) disabled in the plan (0 bags): check them and choose "
               "<i>Resize to … bags</i> to put them back" % len(plantings))
    return ("<details id='plan-disabled' class='panel'><summary>%s</summary><table>%s%s</table></details>"
            % (summary, headings, "".join(rows)))


def find_form():
    """Find a crop or planting by a few letters or its code, and add it or set its bags (#353)."""
    return ("<form onsubmit='return false'><b>Find a crop</b> "
            "<input id='find' size='30' placeholder='a few letters, or a code' oninput='findSoon()' "
            "aria-label='Find a crop'>"
            "<div id='find-results'></div><div id='find-result' class='result note'></div></form>")


def enable_form(varieties):
    """Add a variety in one of its planting windows: preview, then add (POST /plantings/enable)."""
    options = "<option value=''>choose…</option>" + "".join(
        "<option>%s</option>" % escape(variety) for variety in varieties)
    return ("<form onsubmit='return false'><b>Add to the plan</b><br>"
            "<label>Variety <select id='variety' onchange='loadWindows()'>%s</select></label>"
            "<label>Window <select id='window'></select></label>"
            "<label>Bags <input id='bags' type='number' min='0' step='1' inputmode='numeric' value='1' style='width: 5em'></label>"
            "<label>Successions <input id='successions' type='number' min='1' size='4' style='width: 5em' "
            "placeholder='default'></label><br>"
            "<button onclick='enableVariety(false)'>Preview</button>"
            "<button onclick='enableVariety(true)'>Add to plan</button>"
            "<div id='enable-result' class='result note'></div></form>" % options)


# Each step's journal entry, and the statuses that mean the step was done (#491): recording the entry sets them.
STEP_ENTRY = {"start indoors": "seed-start", "direct sow": "direct-sow", "transplant": "plant-out"}
STEP_DONE = {"start indoors": {"seeded", "transplanted", "harvesting", "done"},
             "direct sow": {"direct-sown", "harvesting", "done"},
             "transplant": {"transplanted", "harvesting", "done"}}

# Slips, crowns, tubers and cloves, cuttings ("plant tubers/cloves" …) go into the bag as they are: a plant-out
# (@hesco, in chat, 2026-12-21 23:47: Log it… on garlic cloves had no entry type)
PLANTED_AS_THEY_ARE = "plant "
PLANTED_DONE = {"transplanted", "direct-sown", "harvesting", "done"}


def step_entry(row_type):
    """The journal entry that records a step done: seed-start, direct-sow or plant-out; None for none."""
    if str(row_type or "").startswith(PLANTED_AS_THEY_ARE):
        return "plant-out"
    return STEP_ENTRY.get(row_type)


def step_done_statuses(row_type):
    """The statuses that say a step is behind its planting."""
    if str(row_type or "").startswith(PLANTED_AS_THEY_ARE):
        return PLANTED_DONE
    return STEP_DONE.get(row_type, set())


def logged_steps(connection):
    """{(planting_id, entry type): the date it happened}, from the journal's seed-start, direct-sow and plant-out
    entries that name a planting (retracted ones left out)."""
    logged = {}
    for entry in journal.entries(connection):
        if entry.get("planting") and entry["entry_type"] in STEP_ENTRY.values():
            logged[(entry["planting"], entry["entry_type"])] = entry["happened_on"]
    return logged


def step_state(planting, logged, today):
    """("future", None), ("logged", date), ("recorded", date) or ("not logged", None) for a plan row (#491): a past step
    is logged when the journal has its entry, recorded when only its progress was saved on the row."""
    action_date = planting.get("action_date") or ""
    if not action_date or action_date > today:
        return "future", None

    happened = logged.get((planting["planting_id"], step_entry(planting["row_type"])))
    if happened:
        return "logged", happened
    if (planting.get("status") or "new") in step_done_statuses(planting["row_type"]):
        return "recorded", planting.get("planted_date_actual") or action_date
    return "not logged", None


def action_cell(planting, state, happened):
    """The Action date, with what the past says about it: struck through when done, \"not logged yet\" when not;
    and Log… on every row, for anything that happened to it (#504): Log it… while its own step waits."""
    action_date = escape(planting["action_date"])
    log_any = "<button class='quiet' onclick='openLog(this)'>Log…</button>"
    if state in ("logged", "recorded"):
        return ("<s>%s</s><span class='step-note done-note'>✓ %s %s</span><span class='step-note'>%s</span>"
                % (action_date, state, escape(happened), log_any))
    if state == "not logged" and step_entry(planting["row_type"]):
        return ("%s<span class='step-note'><span class='unlogged'>not logged yet</span> "
                "<button class='quiet' onclick='openLog(this)'>Log it…</button></span>" % action_date)
    if state == "not logged":
        return ("%s<span class='step-note'><span class='unlogged'>not logged yet</span> %s</span>"
                % (action_date, log_any))
    return "%s<span class='step-note'>%s</span>" % (action_date, log_any)


def whole_or_real(value):
    """3 for 3.0, 1.5 for 1.5: a count shows a decimal only when it has one."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value if value is not None else "")
    return "%d" % number if number == int(number) else "%g" % number


def bags_text(planting):
    """How many bags, and their size when known: "3 x 10g" (@hesco, in chat, 2026-12-21 23:51 and 23:53: integers
    unless they aren't, and the bag size in the same column, since the table already crowds the window)."""
    bags = whole_or_real(planting["bags_to_plant"])
    size = planting.get("bag_size_gal")
    if size in (None, "", 0, "0"):
        return bags
    return "%s x %sg" % (bags, whole_or_real(size))


def code_line(planting, codes_known):
    """The variety's and the planting's short codes, to type where a command or the journal wants them (#229)."""
    variety = planting["species_variety"].split(" — ")[0]
    variety_code = codes_known["variety"].get(variety)
    planting_code = codes_known["planting"].get(planting["planting_id"])
    parts = []
    if variety_code:
        parts.append("<span title='this variety: type %s where garden wants it'>variety %s</span>"
                     % (escape(variety_code), escape(variety_code)))
    if planting_code:
        parts.append("<span title='this planting (%s): type %s where garden wants it'>planting %s</span>"
                     % (escape(planting["planting_id"]), escape(planting_code), escape(planting_code)))
    return "<span class='codes'>%s</span>" % " · ".join(parts) if parts else ""


def long_date(iso_date):
    """'Tuesday 22 December 2026', with no leading zero on the day, on every platform.

    The dash flag of strftime, which drops the zero, is glibc's own: Windows raises "Invalid format string" (#366).
    """
    day = datetime.date.fromisoformat(iso_date)

    return "%s %d %s" % (day.strftime("%A"), day.day, day.strftime("%B %Y"))


# The checkbox, Variety, Step, Bags, Action, In bag, Harvests and Progress (#554 made the two harvest columns one).
PLAN_COLUMNS = 8


def today_row(today, columns):
    """The line across the table where today falls among the Action dates (#491)."""
    return ("<tr id='today-line' class='today-line'><td colspan='%d'>Today, %s</td></tr>"
            % (columns, escape(long_date(today))))


def progress_table(plantings, logged=None, today=None, codes_known=None):
    """One row per planting step, with a status picker and date (PATCH /plantings/{planting_id}). Past steps look
    like history, logged or not; a line marks today (#491)."""
    logged = logged or {}
    today = today or datetime.date.today().isoformat()
    codes_known = codes_known or {"variety": {}, "planting": {}}
    choices = "".join("<option>%s</option>" % escape(status) for status in STATUS_CHOICES)
    rows = []
    today_shown = False
    for planting in plantings:
        state, happened = step_state(planting, logged, today)
        if state == "future" and not today_shown:
            rows.append(today_row(today, PLAN_COLUMNS))
            today_shown = True

        status_picker = choices.replace("<option>%s</option>" % escape(planting["status"] or "none"),
                                        "<option selected>%s</option>" % escape(planting["status"] or "none"))
        cells = ["<td>%s</td>" % (escape(planting["species_variety"]) + code_line(planting, codes_known)),
                 "<td>%s</td>" % escape(planting["row_type"]),
                 "<td>%s</td>" % escape(bags_text(planting)),
                 "<td class='date'>%s</td>" % action_cell(planting, state, happened),
                 "<td class='date'>%s</td>" % escape(planting["in_bag_date"]),
                 harvests_cell(planting)]
        rows.append("<tr class='%s' data-planting-id='%s' data-row-type='%s' data-entry-type='%s' data-number='%s' "
                    "data-variety='%s' data-action-date='%s' data-planting-code='%s' data-variety-code='%s' "
                    "data-done-statuses='%s'>"
                    "<td><input type='checkbox' class='pick' onchange='bulkPicked()' aria-label='choose this row'></td>%s"
                    "<td class='progress'><select>%s</select><br>"
                    "<span class='progress-when'><input type='date' value='%s'> "
                    "<button onclick='recordStatus(this)'>Save</button></span> <span class='saved note'></span></td></tr>"
                    % ("step-" + state.replace(" ", "-"), escape(planting["planting_id"]), escape(planting["row_type"]),
                       escape(step_entry(planting["row_type"]) or ""), escape(planting["planting_number"]), escape(planting["species_variety"].split(" — ")[0]),
                       escape(planting["action_date"] or ""),
                       escape(codes_known["planting"].get(planting["planting_id"], "")),
                       escape(codes_known["variety"].get(planting["species_variety"].split(" — ")[0], "")),
                       escape(" ".join(sorted(step_done_statuses(planting["row_type"])))),
                       "".join(cells),
                       status_picker, escape(planting["planted_date_actual"] or "")))
    if not today_shown:
        rows.append(today_row(today, PLAN_COLUMNS))

    headings = ("".join("<th>%s</th>" % heading for heading in ("Variety", "Step", "Bags", "Action", "In bag"))
                + "<th class='harvests'>Harvests</th><th>Progress</th>")
    pick_all = "<th><input type='checkbox' id='pick-all' onchange='bulkPickAll(this)' aria-label='choose every row'></th>"
    return (bulk_bar() + "<table id='plan-table'><tr>%s%s</tr>%s</table>" % (pick_all, headings, "".join(rows))
            + "<script>window.addEventListener(\"DOMContentLoaded\", function () { "
              "for (const field of document.querySelectorAll(\"#plan-table input[type=date]\")) "
              "if (!field.value) field.value = localToday(); });</script>")


# Log a past step without leaving the Plan page (#491): the entry for that step, the planting named, its date.
LOG_STEP_DIALOG = ("<dialog id='log-step'><form method='dialog' onsubmit='return false'><b id='log-step-title'></b>"
                   "<p class='note' id='log-step-what'></p>"
                   "<p><label>Group <select id='log-group' onchange='logGroupChosen()'></select></label> "
                   "<label>What <select id='log-type' onchange='logFields()'></select></label> "
                   "<label>When <input id='log-step-date' type='date'></label></p>"
                   "<div id='log-help' class='note'></div><div id='log-fields'></div>"
                   "<p><label>Note <input id='log-step-note' size='50'></label></p>"
                   "<p><button onclick='recordLog()'>Record</button> "
                   "<button onclick=\"document.getElementById('log-step').close()\">Cancel</button></p>"
                   "<p id='log-step-result' class='note'></p></form></dialog>")


def bulk_bar():
    """Act on the checked rows at once (#479): disable them in the plan, remove them from it, or resize them. It
    replaces the per-variety disable buttons (@hesco, in chat, 2026-12-21 15:52)."""
    return ("<div id='bulk-bar' class='panel'><b>With the checked plantings</b> "
            "<select id='bulk-action' onchange='bulkPicked()'>"
            "<option value='resize'>Resize to … bags</option>"
            "<option value='disable'>Disable in plan (0 bags; the rows stay)</option>"
            "<option value='remove'>Remove from plan (the rows go; the finder adds them back)</option></select> "
            "<input id='bulk-bags' type='number' min='1' step='1' inputmode='numeric' value='2' style='width: 5em' aria-label='bags'> "
            "<button id='bulk-apply' onclick='bulkApply()' disabled>Apply</button> "
            "<span id='bulk-count' class='note'>Check the rows to act on.</span>"
            "<div id='bulk-result' class='result note'></div></div>")


def harvests_cell(planting):
    """When a planting's harvest starts, over when it ends, centered in one Harvests column (#554; @hesco, in chat,
    2026-12-24 15:01)."""
    start = escape(planting["first_harvest_date"])
    end = escape(planting["harvest_window_end"])
    return "<td class='harvests'>%s<br>%s</td>" % (start, end)


def disable_buttons(varieties):
    """Take a variety out of the plan (its rows go to 0 bags; POST /plantings/disable)."""
    buttons = "".join("<button onclick='disableVariety(%s, false)'>%s</button>"
                      % (escape(json.dumps(variety)), escape(variety)) for variety in varieties)
    return "<div class='panel'><b>Disable a variety</b> (its rows go to 0 bags)<br>%s</div>" % buttons


@page("/shop", "Shopping list")
def shopping_page(data_folder):
    """`garden shop`: bags by best size, soil, seed, plants."""
    shopping = shop.shopping_for_garden(data_folder)
    bags = table(["Size (gal)", "Needed", "Owned", "To buy", "Cost"],
                 [("%g" % line.gallons, line.needed, line.owned, line.to_buy, shop.money(line.cost))
                  for line in shopping.bags], number_columns=(0, 1, 2, 3, 4))
    seeds = table(["Variety", "Seeds", "First sown", "Cost"],
                  [(line.variety, line.seeds_needed, line.first_sowing, shop.money(line.cost))
                   for line in shopping.seeds], number_columns=(1, 3))
    plants = table(["Variety", "Quantity", "As", "Needed by"],
                   [(line.variety, line.quantity, line.kind, line.needed_by) for line in shopping.plants],
                   number_columns=(1,))
    soil = table(["Soil", "Cubic feet", "Per cu ft", "Cost", "First needed"],
                 [(line.purpose, "%.1f" % line.cubic_feet, shop.money(line.price_per_cu_ft), shop.money(line.cost),
                   line.first_needed or "") for line in shopping.soil], number_columns=(1, 2, 3))
    return ("<h2>Bags</h2>" + bags + "<h2>Soil</h2>" + soil
            + "<h2>Seed</h2>" + seeds + "<h2>Plants to buy</h2>" + plants
            + "<h2>Budget</h2>" + budget_table(shopping))


def budget_table(shopping):
    """The total by part, so soil is seen beside bags and seed (#495); what has no price is said, not hidden."""
    rows = [("Bags", shop.money(shopping.budget["bags"])), ("Soil", shop.money(shopping.budget["soil"])),
            ("Seed", shop.money(shopping.budget["seed"])), ("<b>Total</b>", "<b>%s</b>" % shop.money(shopping.total_priced))]
    body = "".join("<tr><td>%s</td><td class='num'>%s</td></tr>" % row for row in rows)
    notes = ""
    if shopping.total_estimated:
        notes += ("<p class='estimate'>Plus an estimated %s for seed of varieties still to be decided.</p>"
                  % shop.money(shopping.total_estimated))
    if shopping.missing_prices:
        items = "".join("<li>%s</li>" % escape(line) for line in shopping.missing_prices)
        notes += ("<details class='note'><summary>Not in the total: %d item(s) with no price yet</summary><ul>%s</ul>"
                  "</details>" % (len(shopping.missing_prices), items))
    return "<table id='budget'><tr><th>Part</th><th>With a researched price</th></tr>%s</table>%s" % (body, notes)


@page("/seeds", "Add seeds")
def seeds_page(data_folder):
    """Add a seed packet from a vendor's page: read it, check the record, then apply it (#102; garden seed add)."""
    return ("<form onsubmit='return false'>"
            "<label>Product page <input id='seed-url' type='url' placeholder='https://…'></label><br>"
            "<label>or a page saved from your browser (Webpage, HTML only) "
            "<input id='seed-file' type='file' accept='.html,.htm'></label><br>"
            "<button onclick='readSeedPage()'>Read the page</button>"
            "<div id='seed-apply' hidden><label>Variety name <input id='seed-name' size='40'></label>"
            "<label><input id='seed-update' type='checkbox'> update the variety's facts from the page</label><br>"
            "<button onclick='applySeedRecord(false)'>Preview</button>"
            "<button onclick='applySeedRecord(true)'>Apply</button></div>"
            "<div id='seed-result' class='result note'></div></form>"
            "<p class='note'>A site that refuses automated requests (or whose robots.txt asks tools not to fetch "
            "it) is not worked around: save the page from your browser and choose it above, with its address.</p>")


@page("/doctor", "Health")
def doctor_page(data_folder):
    """`garden doctor --quick`: the installation and the data, as findings, failures first. Each says what it is
    in a word and a symbol, not by color alone (#493), and the page links to the Works on my platform form."""
    findings = doctor.diagnose(data_folder, quick=True)
    in_order = sorted(findings, key=lambda finding: HEALTH_ORDER.index(finding.level))

    items = "".join(health_item(finding) for finding in in_order)
    return health_summary(findings) + "<ul class='health'>%s</ul>" % items + WORKS_LINK


# Failures first, then warnings, then what's fine; each with its symbol and word (#493)
HEALTH_ORDER = ["fail", "warn", "ok"]
HEALTH_LABELS = {"fail": "✗ FAIL", "warn": "⚠ warning", "ok": "✓ ok"}

WORKS_LINK = ("<p id='health-works'><a href='#' onclick='openWorksWithReport(); return false;'>"
              "Tell us it works (or doesn't)</a>: the Works on my platform form opens in your browser with the full "
              "report (garden doctor --report) already in it, your home folder shown as ~. Read it before you send "
              "it.</p>"
              "<p id='health-works-result'></p>")


def health_item(finding):
    """One finding: its symbol and word first, then what it says, then how to fix it."""
    fix = " → <code>%s</code>" % escape(finding.how_to_fix) if finding.how_to_fix else ""
    return ("<li class='finding-%s'><span class='health-label'>%s</span> %s%s</li>"
            % (finding.level, HEALTH_LABELS[finding.level], escape(finding.text), fix))


def health_summary(findings):
    """A line that counts them, so a failure is seen before any list is read."""
    failures = sum(1 for finding in findings if finding.level == "fail")
    warnings = sum(1 for finding in findings if finding.level == "warn")
    if not failures and not warnings:
        return "<p class='health-summary health-fine'>✓ All is well: nothing to fix.</p>"

    counted = ["%d failure%s" % (failures, "" if failures == 1 else "s")] if failures else []
    counted += ["%d warning%s" % (warnings, "" if warnings == 1 else "s")] if warnings else []
    return "<p class='health-summary'>%s, listed first.</p>" % " and ".join(counted)


@page("/history", "History")
def history_page(data_folder):
    """The plan's snapshots, newest first, each with Restore; and a snapshot kept now, with a note (#356)."""
    keep = ("<p id='history-keep'><input id='history-note' placeholder='a note, such as before the fall plan'> "
            "<button onclick='keepSnapshot(this)'>Keep a snapshot now</button></p><p id='history-result'></p>")
    if not history.available():
        return "<p>The plan's history needs the dulwich library (Debian: apt install python3-dulwich).</p>"

    snapshots = history.entries(data_folder, limit=50)
    if not snapshots:
        return keep + "<p>No snapshots yet: one is kept after each change to the plan.</p>"

    rows = "".join("<tr><td>%s</td><td><code>%s</code></td><td>%s</td><td><button onclick='restoreSnapshot(%s, this)'>"
                   "Restore</button></td></tr>"
                   % (escape(time.strftime("%Y-%m-%d %H:%M", time.localtime(entry["when"]))), escape(entry["short"]),
                      escape(entry["subject"]), escape(json.dumps(entry["short"])))
                   for entry in snapshots)
    explained = ("<p>Restoring never loses anything: the plan as it is now is kept first. "
                 "<a href='%sdocs/app/snapshots.md'>What's a snapshot?</a></p>" % library_view.ADDRESS_PREFIX)
    return (keep + explained +
            "<table id='history-table'><tr><th>When</th><th>Snapshot</th><th>What changed</th><th></th></tr>%s</table>"
            % rows)


@page("/journal", "Journal")
def journal_page(data_folder):
    """Record what happened in the garden, as `garden log` does, and see the latest entries (#480)."""
    form = ("<form id='journal-form' onsubmit='return false'><b>Record an entry</b><br>"
            "<label>Group <select id='journal-group' onchange='journalGroupChosen()'></select></label> "
            "<label>What <select id='journal-type' onchange='journalFields()'></select></label> "
            "<label>When <input id='journal-date' type='date' value='%s'></label>"
            "<div id='journal-help' class='note'></div>"
            "<div id='journal-fields'></div>"
            "<label>Note <input id='journal-note' size='60' placeholder='anything worth remembering'></label><br>"
            "<button onclick='recordEntry()'>Record</button>"
            "<div id='journal-result' class='result note'></div></form>" % datetime.date.today().isoformat())

    entries = journal_window.latest_entries(data_folder, limit=30)
    if not entries:
        return form + "<p>No entries yet. Record your first above: a seed order, a sowing, a harvest, a note.</p>"

    rows = "".join("<tr><td>%s</td><td>%s</td><td>%s</td></tr>"
                   % (escape(entry["happened_on"]), escape(entry["entry_type"]), escape(entry["described"]))
                   for entry in entries)
    return (form + "<h2>Latest entries</h2><table id='journal-table'><tr><th>When</th><th>What</th>"
            "<th>Details</th></tr>%s</table>" % rows)


@page("/glossary", "Glossary")
def glossary_page(data_folder):
    """The words garden uses, in plain words (#480)."""
    entries = "".join("<dt id='term-%s'>%s</dt><dd>%s</dd>" % (escape(slug(term)), escape(term), escape(meaning))
                      for term, meaning in glossary.TERMS)
    return ("<p>New to gardening? Here are the words this application uses.</p><dl id='glossary' class='glossary'>%s"
            "</dl>" % entries)


@page("/feedback", "Feedback")
def feedback_page(data_folder):
    """Say it works, ask for a feature, report a bug, and say thanks (#480). Each opens in your browser."""
    items = "".join("<li><b>%s</b> <button onclick='openFeedback(%s)'>%s</button></li>"
                    % (escape(question), escape(json.dumps(key)), escape(action))
                    for key, question, action, _ in feedback.OPTIONS)
    return ("<ul id='feedback-options' class='feedback'>%s</ul>"
            "<p class='note'>Each opens on GitHub, in your web browser. Nothing from your garden is sent unless you "
            "choose to add it.</p><p id='feedback-result' class='result note'></p>" % items)


def slug(text):
    return "".join(character.lower() if character.isalnum() else "-" for character in text).strip("-")


REPORT_READ_PATH = "/report/read"


def last_made_line(freshness):
    """The newest PDF: when it was made, and Open; a PDF older than the plan's last change says so, and its button
    says it opens the older one."""
    if not freshness:
        return "<p id='report-latest'>No PDF made yet.</p>"

    when = freshness["made"].replace("T", " ")
    if freshness["stale"]:
        return ("<p id='report-latest' class='warn'>The last PDF, made %s, is older than your plan's last change: "
                "Make the PDF for one that matches. <button onclick='openReport()'>Open the older PDF</button><br>"
                "<code>%s</code></p>" % (escape(when), escape(freshness["pdf"])))

    return ("<p id='report-latest'>Last made %s: <code>%s</code> <button onclick='openReport()'>Open the PDF</button>"
            "</p>" % (escape(when), escape(freshness["pdf"])))


@page("/report", "Report")
def report_page(data_folder):
    """Make the PDF report and open it, or read the report here (no Chromium needed for that)."""
    made = last_made_line(report_window.pdf_freshness(data_folder))
    return ("<p>The whole plan on paper: what to buy, what it feeds week by week, every planting step, and a page "
            "for each variety.</p>"
            "<p id='report-actions'><button onclick='makeReport(this)'>Make the PDF</button> "
            "<a href='%s'>Read it here</a> (and print it from there)</p>"
            "<p id='report-result'></p>%s"
            "<h2>Calendar</h2>"
            "<p>The plan's tasks as calendar events, one a week with something to do, for your phone or computer's "
            "calendar. Importing a newer file updates the events rather than doubling them.</p>"
            "<p id='calendar-actions'><label>Harvests <select id='calendar-harvest'>"
            "<option value='no'>left out</option><option value='with'>included</option>"
            "<option value='only'>only harvests</option></select></label> "
            "<button onclick='makeCalendar()'>Make the calendar</button></p>"
            "<p id='calendar-result'></p>"
            "<div id='calendar-open' hidden><p><button onclick='emailCalendar()'>Email it</button> "
            "<button onclick='showCalendarFolder()'>Show the folder</button> "
            "<button onclick='openCalendar()'>Open in my calendar app</button></p>"
            "<p class='note'>To a phone: email it to yourself, and tap the attachment there. Coming soon: "
            "<button disabled>Through the garden phone app (coming soon)</button> "
            "<button disabled>A QR code to scan (coming soon)</button> "
            "<button disabled>A subscription that keeps up with the plan (coming soon)</button></p></div>" % (REPORT_READ_PATH, made))


GARDENS_PATH = "/gardens"
PAGES[GARDENS_PATH] = ("Gardens", None)


SAMPLE_INVITATION = ("Try it out, throw it away. These sample gardens are intended as tools for learning the "
                     "application. When you are ready, you can make a real garden to plan what you have in mind "
                     "this year for the back yard, or the back forty.")


def gardens_page(window):
    """Start from a sample, make your own garden, or open one you have (#352). The first page of a first run."""
    parts = ["<div id='gardens-page' data-first-run='%s'></div>" % ("0" if window.data_folder else "1")]
    if not window.data_folder:
        parts.append("<p>garden-plan helps you plan a garden that feeds you: what to plant, when, and how much it "
                     "may give. Try out a sample garden to see it at work, or make your own.</p>")

    parts.append("<section><h2>Try out a sample garden</h2><p>%s</p>%s</section>"
                 % (SAMPLE_INVITATION, sample_selector()))

    parts.append("<section><h2>Make your own garden</h2>"
                 "<form onsubmit='return false'><label>Postal code <input id='postal' size='10' "
                 "placeholder='optional'></label> <button onclick='makeGarden()'>Make my garden</button>"
                 "<p class='note'>A postal code suggests your frost dates.</p></form></section>")

    listed = [garden for garden in window_gardens.gardens_for_window(window) if garden["exists"]]
    if listed:
        rows = "".join(
            "<tr><td>%s%s</td><td>%s</td><td>%s</td><td><button onclick='openGarden(%s, false)'>Open</button> "
            "<button onclick='openGarden(%s, true)'>Make default</button></td></tr>"
            % (escape(garden["display_name"]), " (showing)" if garden["shown"] else "", escape(garden["zone"] or ""),
               "yes" if garden["default"] else "", escape(json.dumps(garden["name"])), escape(json.dumps(garden["name"])))
            for garden in listed)
        parts.append("<section><h2>Your gardens</h2><table><tr><th>Garden</th><th>Zone</th><th>Default</th><th></th>"
                     "</tr>%s</table></section>" % rows)

    parts.append("<div id='gardens-result' class='result note'></div>")
    return "".join(parts)


@page("/weeks", "Harvest by Week")
def weeks_page(data_folder):
    """What the plan feeds and when (#354): a bar for each week's harvest, the weeks with nothing, and what would fill
    them. Every pound is an estimate (rule 8), and the page says so."""
    plan = plan_by_week.plan_view(data_folder)
    gaps = plan_by_week.gaps_view(data_folder, include_growing=True)
    weeks = plan["weeks"]
    if not plan["plantings"]:
        return ("<p>Nothing in the plan yet: add a crop on the Plan page, or start from a sample garden on the Gardens "
                "page, and the weeks fill in here.</p>")

    parts = ["<p class='estimate'>Every pound here is an estimate: %s.</p>" % escape(plan["estimates"]["origin"])]
    chart = plan_by_week.harvest_chart_svg(data_folder)
    if chart:
        parts.append("<div id='weeks-chart' class='weeks-chart'>%s</div>" % chart)
    else:
        parts.append(week_bars(weeks))
        parts.append("<div class='legend'><span><i style='background:#6a9f6a'></i>annuals</span>"
                     "<span><i style='background:#2e6b45'></i>perennials</span>"
                     "<span><i style='border-bottom:3px solid #c0392b'></i>nothing to harvest</span></div>")

    total = sum(week["harvest_lb"] for week in weeks)
    harvest_weeks = sum(1 for week in weeks if week["harvest_lb"] > 0)
    parts.append("<p>About <span class='estimate'>%.0f lb</span> over %d weeks of harvest, from %d planting step(s).</p>"
                 % (total, harvest_weeks, len(plan["plantings"])))

    parts.append(hunger_line(plan_by_week.hunger_threshold(gaps)))
    threshold = plan_by_week.hunger_threshold(gaps)
    parts.append(gap_list(gaps, threshold))
    parts.append(add_a_crop())
    parts.append(footnotes())
    return "".join(parts)


def week_bars(weeks):
    """One bar per week, its height the week's pounds, its darker foot the perennials'; a week with nothing to
    harvest is a red line on the axis."""
    tallest = max([week["harvest_lb"] for week in weeks] + [0.1])
    bars = []
    for week in weeks:
        title = "week of %s: %.1f lb (%.1f lb perennials), %d bag(s) in use" % (
            week["week_start"], week["harvest_lb"], week["perennial_lb"], week["bags_in_use"])
        if week["gap"] or week["harvest_lb"] <= 0:
            bars.append("<div class='week gap' title='%s'></div>" % escape(title))
            continue
        perennial_share = 100.0 * week["perennial_lb"] / week["harvest_lb"]
        bars.append("<div class='week' style='height:%.1f%%' title='%s'><div class='perennial' style='height:%.1f%%'>"
                    "</div></div>" % (100.0 * week["harvest_lb"] / tallest, escape(title), perennial_share))
    axis = ("<div class='weeks-axis'><span>%s</span><span>%s</span></div>"
            % (escape(weeks[0]["week_start"]), escape(weeks[-1]["week_start"])))
    return "<div id='weeks-chart' class='weeks' role='img' aria-label='harvest by week'>%s</div>%s" % ("".join(bars), axis)


def hunger_line(threshold):
    """Under the chart, before the Hungry weeks: the line a week is measured against and how it was chosen, what the
    research says a person eats, and a form to set it, holding the configured value or blank when none is set (#354;
    @hesco, in chat, 2026-12-23 03:57, 16:53)."""
    value = "%g" % threshold["need_lb_per_week"] if threshold["need_lb_per_week"] else ""
    return ("<p id='hunger-line'>%s</p><p id='hunger-form' class='hunger-form'><label>Pounds a week <input "
            "id='hunger-threshold' type='number' min='0' step='0.5' value='%s' onkeydown='if (event.key === \"Enter\") "
            "setHungerThreshold(document.getElementById(\"set-hunger\"))'></label> <button id='set-hunger' "
            "onclick='setHungerThreshold(this)'>Set Hunger Threshold</button></p>"
            "<div id='hunger-result' class='result note hunger-form'></div>" % (hunger_threshold_words(threshold), value))


def hunger_threshold_words(threshold):
    """The threshold in the window's words: set in the configuration, or defaulted from this plan's harvest, its
    number shown as an estimate (orange italic) in the second case."""
    if threshold["source"] == "setting":
        pounds = "%g lb" % threshold["need_lb_per_week"]
        how_it_was_set = ("Your hunger threshold%s has been set in your garden's configuration at %s of produce each "
                          "week. If you zero out that number, we will average your projected harvest over the weeks "
                          "it brings one in, then set your threshold to half of that."
                          % (footnote_mark(HUNGER_THRESHOLD), pounds))
        what_to_do = ("If it takes more or less than %s each week to feed your family, use this form to set the "
                      "threshold somewhere that makes sense in your world." % pounds)
    else:
        pounds = "<span class='estimate'>%.1f lb</span>" % threshold["lean_line_lb"]
        how_it_was_set = ("Your hunger threshold%s is currently not set, so it has defaulted to %s a week. In the "
                          "absence of guidance from you, we average your projected harvest over the weeks your "
                          "current plan is expected to produce one, then set your threshold to half of that."
                          % (footnote_mark(HUNGER_THRESHOLD), pounds))
        what_to_do = ("If it takes more than %s each week to feed your family, use this form to set the threshold at a "
                      "number which makes sense in your world. Then use the hunger windows below to plan for it."
                      % pounds)

    kinds_of_week = "A week with nothing to harvest is hungry, and a week shy of the threshold, we call that lean."
    research = ("The Dietary Guidelines for Americans%s recommend about 2&frac12; cups of vegetables and 2 cups of fruit "
                "a day for an adult eating 2,000 calories: by weight, roughly 4 to 6 pounds of vegetables per person "
                "each week, and nearly as much again in fruit. Homesteaders who aim to grow all their own vegetables "
                "plan on 5 to 6 pounds per person each week." % footnote_mark(RESEARCH))
    return " ".join((how_it_was_set, kinds_of_week, research, what_to_do))


GAP_CANDIDATES_SHOWN = 4


def view_all_text(additional):
    """The link's words, footnote 5 marked on "available" as a plain superscript: a link can't hold the mark's own link
    (@hesco, in chat, 2026-12-23 09:22, 19:43)."""
    return ("View %d additional available%s varieties harvest-able in this window"
            % (additional, footnote_number(AVAILABLE)))


def gap_list(gaps, threshold):
    """The hungry and lean runs, each collapsed like an accordion, opening to the plantings that would fill it: a bags
    box and the best bag size before each ("[  ] 10g bags"), a running total of what the boxes add against the hunger threshold, and a link to
    the rest past the first four (#354; @hesco, in chat, 2026-12-23 04:27, 05:15, 06:07)."""
    if not gaps["runs"]:
        return "<p>No hungry weeks: something is in harvest every week of the plan.</p>"

    items = []
    offered = 0
    for index, run in enumerate(gaps["runs"]):
        shortfall_lb = run.pounds_short if run.kind == "lean" else threshold["lean_line_lb"] * run.weeks
        what = ("nothing%s to harvest" % footnote_mark(NOTHING) if run.kind == "gap" else "less than usual (%.1f lb short, %.1f lb per week)"
                % (run.pounds_short, run.pounds_short / max(run.weeks, 1)))
        shown = run.candidates[:GAP_CANDIDATES_SHOWN]
        offered += sum(1 for candidate in shown if not candidate.too_late)
        lines = "".join(candidate_line(candidate, run.weeks) for candidate in shown)
        additional = len(run.candidates) - len(shown)

        if shown:
            fill = "<ul id='run-%d'>%s</ul>" % (index, lines)
        else:
            fill = ("<p class='note'>None of this garden's available%s plantings harvests then: add one below, and it "
                    "shows here.</p>" % footnote_mark(AVAILABLE))
        view_all = ("<p class='gap-view-all'><a href='#run-%d' onclick='viewAllCandidates(%d, this); return false'>"
                    "%s</a></p>" % (index, index, view_all_text(additional)) if additional else "")
        collapse = ("<p class='gap-collapse'><a href='#gap-run-%d' onclick='this.closest(\"details\").open = false; "
                    "return true'>Collapse this window</a></p>" % index)
        items.append(
            "<li><details class='gap-run' name='gap-runs' id='gap-run-%d' data-weeks='%d' data-shortfall-lb='%.2f'>"
            "<summary><b>%d week(s) from %s</b>: %s."
            "<span class='gap-standing' hidden></span></summary>%s%s%s</details></li>"
            % (index, run.weeks, shortfall_lb, run.weeks, run.first_week, what, fill, view_all, collapse))

    add_all = ("<p class='gap-add-all'><button id='add-all-gap-bags' onclick='addAllGapBags(this)'>"
               "Add these Plantings to the Plan</button></p>" if offered else "")
    return ("<h2>Hungry weeks &mdash; filling the gap</h2>%s<div id='gap-result' class='result note'></div>"
            "<ul class='gap-runs'>%s</ul>"
            % (add_all, "".join(items)))


def candidate_line(candidate, run_weeks):
    """One planting that would fill a hungry run: "[  ] 10g bags" first, the box empty for a switched-off planting
    (#354 Q1) or holding the bags already in the plan, then the variety; or a note when its date has passed (@hesco,
    in chat, 2026-12-23 06:55). The box knows what one bag adds to the run's weekly harvest, for the running total."""
    pounds = "<span class='estimate'>%.1f lb a bag in these weeks</span>" % candidate.pounds_per_bag_in_gap
    if candidate.too_late:
        return "<li>%s: its sowing date has passed; %s next year</li>" % (escape(candidate.variety), pounds)

    weekly_per_bag = candidate.pounds_per_bag_in_gap / max(run_weeks, 1)
    in_plan = candidate.bags_in_plan
    value = "%g" % in_plan if in_plan else ""
    growing = " <span class='gap-growing'>(in your plan: %g bag(s))</span>" % in_plan if in_plan else ""
    return ("<li class='gap-candidate'><label><input class='gap-bags' type='number' min='0' step='1' inputmode='numeric' value='%s' "
            "data-planting-id='%s' data-bags-in-plan='%g' data-lb-per-bag-week='%.4f' aria-label='bags of %s' "
            "oninput='gapStanding(this)'> <span class='gap-bag-size'>%s</span></label> %s: sow or plant by %s; %s%s</li>"
            % (value, escape(candidate.planting_id), in_plan, weekly_per_bag, escape(candidate.variety),
               bag_size_words(candidate.bag_size_gal), escape(candidate.variety), escape(candidate.action_date),
               pounds, growing))


def bag_size_words(gallons):
    """'10g bags', the variety's best bag size; plain 'bags' when it has none."""
    try:
        return "%gg bags" % float(gallons)
    except (TypeError, ValueError):
        return "bags"


# Footnotes on Harvest by Week, numbered in the order the page first uses them, superscript integers (@hesco, in chat,
# 2026-12-23 07:45).
HUNGER_THRESHOLD = 1
RESEARCH = 2
NOTHING = 3
HUNGER_WINDOW = 4
AVAILABLE = 5


def footnote_number(number):
    """A footnote's superscript number alone, for text inside a link."""
    return "<sup class='footnote-mark'>%d</sup>" % number


def footnote_mark(number):
    """A superscript number that jumps to its footnote."""
    return "<sup class='footnote-mark'><a href='#footnote-%d'>%d</a></sup>" % (number, number)


HUNGER_THRESHOLD_WORDS = ("<b>Hunger threshold</b> is a configuration value you may set using the form above. It is "
                          "meant to express your expectations for the harvest, in pounds each week, required to feed "
                          "your household's needs from the garden. It defaults to half this plan's average weekly "
                          "harvest (considering only the weeks in which a harvest is projected). Best to set this value "
                          "in the configuration for the garden. It is represented in the chart above by the horizontal "
                          "line. A week projecting a smaller harvest is called a lean week; one projecting no harvest "
                          "at all has nothing to harvest. Both are hungry weeks, and both are represented in the hunger "
                          "windows outlined above.")

NOTHING_WORDS = ("<strong>Nothing to harvest</strong> means no planting in your plan, annual or perennial, is projected "
                 "to produce anything ready for harvest during the weeks of that <em>hunger window</em>%s. You're left "
                 "to rely on your pantry or the grocery store. The crops that might have filled such a window would "
                 "have had to already be in the ground. But you are none too early to plan now, so your garden feeds "
                 "your family during this window next year." % footnote_mark(HUNGER_WINDOW))

HUNGER_WINDOW_WORDS = ("<b>Hunger window</b>: the weeks when the garden's projected harvest falls below the configured "
                       "or default hunger threshold%s, with nothing%s to harvest or at any rate, less to harvest than "
                       "the hunger threshold. The form above displays your options for increasing the size of "
                       "plantings already in the plan, or for adding new plantings to the harvest projected during "
                       "those hungry weeks." % (footnote_mark(HUNGER_THRESHOLD), footnote_mark(NOTHING)))

AVAILABLE_WORDS = ("<b>Available</b> means a planting in your plan whose harvest would fall in that window: one "
                      "switched off, at 0 bags, with its box empty; or one you're already growing whose sowing or "
                      "planting date is still ahead, with its box showing the bags already in the plan, so you can "
                      "grow more of it (or less). To make another crop available here, add it with Find a crop "
                      "above; a single bag will do, and you can always set it back to 0 on the Plan page. It is "
                      "offered here after Refresh.")

RESEARCH_WORDS = ("<b>Research</b>: the <a href='https://www.dietaryguidelines.gov/sites/default/files/2020-12/"
                  "Dietary_Guidelines_for_Americans_2020-2025.pdf'>Dietary Guidelines for Americans, 2020-2025</a> "
                  "(its Healthy U.S.-Style pattern: 2&frac12; cup-equivalents of vegetables and 2 of fruit a day at "
                  "2,000 calories, a cup-equivalent being 1 cup of raw or cooked vegetables or fruit, or 2 cups of "
                  "leafy greens); the edition that followed it, the <a href='https://www.realfood.gov/documents/DGA.pdf'>"
                  "Dietary Guidelines for Americans, 2025-2030</a> (3 servings of vegetables and 2 of fruit a day at "
                  "2,000 calories); and Homestead Calc's <a href='https://homesteadcalc.com/blog/garden-yield-guide'>"
                  "garden yield guide</a> (about 200 lb of vegetables per person a year, 250 to 300 lb to be "
                  "self-sufficient). The pounds are our conversion: a cup of chopped vegetables weighs roughly a "
                  "quarter to a third of a pound, and a harvest weighs more than what reaches the plate once it is "
                  "trimmed.")

FOOTNOTES = ((HUNGER_THRESHOLD, HUNGER_THRESHOLD_WORDS), (RESEARCH, RESEARCH_WORDS), (NOTHING, NOTHING_WORDS),
             (HUNGER_WINDOW, HUNGER_WINDOW_WORDS), (AVAILABLE, AVAILABLE_WORDS))


def footnotes():
    """The page's footnotes, in number order, each a target for its marks."""
    return "".join("<p class='note gap-footnote' id='footnote-%d'><sup>%d</sup> %s</p>" % (number, number, words)
                   for number, words in FOOTNOTES)


def add_a_crop():
    """At the foot of Harvest by Week: why a favourite may be missing, and the Plan page's finder to add it with a bag
    (@hesco, in chat, 2026-12-23 05:15, 05:24; rewritten 15:18)."""
    return ("<section class='harvest_by_the_week--add_a_crop' id='add-a-crop'><p><strong>Not seeing the varieties you "
            "hoped for?</strong> The suggestions above are drawn from your currently active plan. Because of space "
            "limitations we have collapsed the view. Click on one of the hunger windows. They each expand to show you "
            "what crops in your plan are ready, if planted early enough, to produce a harvest in your garden's "
            "leanest weeks.</p><p>Still not seeing your favorite fruit or vegetable, use the <b>Find a crop</b> form "
            "to add them to the plan. Even adding a single bag to the plan will make a variety visible here. You can "
            "always disable it later if you'd like. When you are done, use the <b>Add these Plantings to the Plan</b> "
            "button to update your plan, which reloads this page, permitting you to continue to plan what might feed "
            "your family three, six or more months from now.</p>%s<p><button id='refresh-weeks' "
            "onclick='refreshWeeks(this)'>Refresh</button></p></section>" % find_form())


# The menu's order: the plan, then what it feeds by week, then the rest (#354).
MENU_ORDER = ["/", "/weeks", "/shop", "/report", "/journal", "/history", "/seeds", "/doctor", GARDENS_PATH,
              "/glossary", "/feedback"]
PAGES = {path: PAGES[path] for path in MENU_ORDER + [path for path in PAGES if path not in MENU_ORDER]}
def sample_selector():
    """The samples in one selector, each saying what it harvests, and one Start button (@hesco, in chat,
    2026-12-21 20:52: "chosen from a selector if we can, rather than a collection of buttons")."""
    samples = window_gardens.samples_offered()
    options = "".join("<option value='%s' data-purpose='%s'%s>%s</option>"
                      % (escape(sample["kind"]), escape(sample["purpose"]),
                         " selected" if sample["kind"] == "four-season" else "",
                         escape(sample["title"].replace("Sample: ", "", 1)))
                      for sample in samples)
    chosen = next((sample for sample in samples if sample["kind"] == "four-season"), samples[0])

    return ("<p><label>Sample <select id='sample-kind' onchange='describeSample()'>%s</select></label> "
            "<button id='sample-start' onclick='startSample(document.getElementById(\"sample-kind\").value)'>"
            "Try out a sample garden</button></p>"
            "<p id='sample-purpose' class='note'>%s</p>" % (options, escape(chosen["purpose"])))
