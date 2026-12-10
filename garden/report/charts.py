"""Charts as SVG text, drawn with matplotlib from content.Chart series (#56, phase 3).

The report embeds the SVG in its HTML, so the charts stay sharp in the PDF and the text in them stays text.
"""
import io

from ..model.daylight import SHORT_DAY_HOURS

GREEN = "#2f6b3f"
DARK_GREEN = "#1d4d2b"
MUTED = "#44544a"
GRID = "#e1e7e2"
STACK_COLOURS = ["#2f6b3f", "#5e9a6b", "#8fbf98", "#c4ddc8", "#d9a441", "#b5651d", "#7a847d", "#3c5a8a"]
DISABLED_FILL = "#bcd6c2"
DISABLED_EDGE = "#8fb59a"
STALL_FILL = "#dde6ee"              # the winter slow-down: a cool, pale band behind the line
FROST_LINE = "#3c5a8a"


def chart_svg(chart, width_in=7.2, height_in=2.4, totals_text=""):
    """One weekly bar chart (series stacked in order) as an SVG string; a short note when there is nothing to draw."""
    buffer = io.StringIO()
    draw_chart(chart, width_in, height_in, totals_text, lambda figure: figure.savefig(buffer, format="svg"))
    return strip_xml_prologue(buffer.getvalue())


def save_chart(chart, path, width_in=7.2, height_in=2.6, totals_text=""):
    """The same chart as a file: .svg or .png (by the extension)."""
    draw_chart(chart, width_in, height_in, totals_text, lambda figure: figure.savefig(path, dpi=150))
    return path


def draw_chart(chart, width_in, height_in, totals_text, save):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt

    matplotlib.rcParams["svg.fonttype"] = "none"          # keep text as text
    matplotlib.rcParams["font.family"] = "DejaVu Sans"           # ships with matplotlib: same layout everywhere

    figure, axes = plt.subplots(figsize=(width_in, height_in))
    try:
        if not chart.weeks or not any(any(values) for values in chart.series.values()):
            draw_empty(axes)
        else:
            draw_bars(axes, chart, mdates)
            if totals_text:
                axes.text(1, 1.02, totals_text, transform=axes.transAxes, ha="right", va="bottom", fontsize=7,
                          color=MUTED)
        figure.suptitle(chart.title, x=0.01, ha="left", fontsize=9.5, fontweight="bold", color=DARK_GREEN)
        figure.tight_layout(rect=(0, 0, 1, 0.92))
        save(figure)
    finally:
        plt.close(figure)


def daylight_svg(chart, width_in=7.2, height_in=2.3):
    """Day length across the plan (#169) as an SVG string: a line, the winter slow-down shaded, the frosts marked."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt

    matplotlib.rcParams["svg.fonttype"] = "none"
    matplotlib.rcParams["font.family"] = "DejaVu Sans"

    figure, axes = plt.subplots(figsize=(width_in, height_in))
    try:
        draw_daylight(axes, chart, mdates)
        figure.tight_layout()
        buffer = io.StringIO()
        figure.savefig(buffer, format="svg")
    finally:
        plt.close(figure)
    return strip_xml_prologue(buffer.getvalue())


def draw_daylight(axes, chart, mdates):
    for index, (start, end) in enumerate(chart.stalls):
        axes.axvspan(mdates.date2num(start), mdates.date2num(end), color=STALL_FILL, linewidth=0,
                     label="winter slow-down" if index == 0 else None)

    axes.plot(mdates.date2num(chart.days), chart.hours, color=DARK_GREEN, linewidth=1.4, label="hours of daylight")
    axes.axhline(SHORT_DAY_HOURS, color=MUTED, linewidth=0.9, linestyle=":", label="10-hour days")

    lowest = min(chart.hours)
    highest = max(chart.hours)
    for label, day in chart.frosts:
        position = mdates.date2num(day)
        axes.axvline(position, color=FROST_LINE, linewidth=0.8, linestyle="--")
        axes.text(position, highest + 0.45, " %s, %s" % (label, day.strftime("%b %d")), ha="left", va="bottom",
                  fontsize=6, color=MUTED)

    axes.xaxis_date()
    axes.xaxis.set_major_locator(mdates.MonthLocator(interval=2 if len(chart.days) > 400 else 1))
    axes.xaxis.set_major_formatter(mdates.DateFormatter("%b '%y"))
    axes.set_ylabel("hours", fontsize=8)
    axes.tick_params(labelsize=7)
    axes.spines[["top", "right"]].set_visible(False)
    axes.grid(axis="y", color=GRID, linewidth=0.5)
    axes.set_axisbelow(True)
    axes.set_ylim(max(0, min(lowest, SHORT_DAY_HOURS) - 1), min(24, highest + 1.3))
    axes.set_xlim(mdates.date2num(chart.days[0]), mdates.date2num(chart.days[-1]))
    axes.legend(fontsize=6.5, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=3)


def draw_empty(axes):
    axes.text(0.5, 0.5, "No harvest projected (not a harvest crop, or no yield set)", ha="center", va="center",
              fontsize=9, color=MUTED)
    axes.set_axis_off()


def draw_bars(axes, chart, mdates):
    positions = mdates.date2num(chart.weeks)
    base = [0.0] * len(chart.weeks)
    for index, (name, values) in enumerate(chart.series.items()):
        disabled = name.startswith("recommended")
        axes.bar(positions, values, width=6.2, align="edge", bottom=base, label=name, linewidth=0.3,
                 color=DISABLED_FILL if disabled else STACK_COLOURS[index % len(STACK_COLOURS)],
                 edgecolor=DISABLED_EDGE if disabled else "none", hatch="///" if disabled else None)
        base = [low + value for low, value in zip(base, values)]

    axes.xaxis_date()
    month_step = 1 if len(chart.weeks) < 30 else (2 if len(chart.weeks) < 60 else 3)
    axes.xaxis.set_major_locator(mdates.MonthLocator(interval=month_step))
    axes.xaxis.set_major_formatter(mdates.DateFormatter("%b '%y"))
    axes.set_ylabel(chart.y_label, fontsize=8)
    axes.tick_params(labelsize=7)
    axes.spines[["top", "right"]].set_visible(False)
    axes.grid(axis="y", color=GRID, linewidth=0.5)
    axes.set_axisbelow(True)
    axes.set_ylim(0, max(max(base) * 1.2, 0.5))
    if len(chart.series) > 1:
        axes.legend(fontsize=6.5, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.18),
                    ncol=min(len(chart.series), 8))


def strip_xml_prologue(svg):
    """matplotlib writes an XML declaration and a DOCTYPE; inline SVG in HTML starts at <svg."""
    return svg[svg.index("<svg"):]
