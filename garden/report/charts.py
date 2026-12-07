"""Charts as SVG text, drawn with matplotlib from content.Chart series (#56, phase 3).

The report embeds the SVG in its HTML, so the charts stay sharp in the PDF and the text in them stays text.
"""
import io

GREEN = "#2f6b3f"
DARK_GREEN = "#1d4d2b"
MUTED = "#44544a"
GRID = "#e1e7e2"
STACK_COLOURS = ["#2f6b3f", "#5e9a6b", "#8fbf98", "#c4ddc8", "#d9a441", "#b5651d", "#7a847d", "#3c5a8a"]
DISABLED_FILL = "#bcd6c2"
DISABLED_EDGE = "#8fb59a"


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
