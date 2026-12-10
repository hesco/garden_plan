# Choosing your own colors (`GARDEN_COLORS`)

On a terminal, garden colors its status lines so a problem stands out. This page explains the defaults, how to try
other colors, and how to keep the ones that suit your eyes. (#134)

## The defaults, and why

| Line | Color | RGB |
|---|---|---|
| `ok …` | sky blue | 86, 180, 233 |
| `WARN …` (also `WARNING`, `NOTE`) | orange | 230, 159, 0 |
| `FAIL …`, `ERROR …`, and error messages | **bold** vermillion | 213, 94, 0 |

These come from the **Okabe–Ito palette** (Masataka Okabe and Kei Ito, *Color Universal Design*, 2002), the
best-known color-blind-safe set, widely recommended for scientific figures. Its colors stay
distinct for red-blind, green-blind and blue-blind eyes, and they differ in brightness too. Blue for success and
orange for warnings keep off the red–green axis that most color-blind eyes can't separate.

**Color is never the only cue:** each line also starts with its word, `ok`, `WARN` or `FAIL`.

If your terminal says it can show 24-bit color, garden uses these exact colors; otherwise the nearest of the 256
standard ones. To see which, run `echo $COLORTERM`: `truecolor` or `24bit` means exact colors.

## See them before you choose

This prints the three defaults side by side, so you don't need to wait for a real warning:

```
printf '\e[38;2;86;180;233mok    sky blue\e[0m\n\e[38;2;230;159;0mWARN  orange\e[0m\n\e[1;38;2;213;94;0mFAIL  bold vermillion\e[0m\n'
```

To preview your own choice, put its codes between `\e[` and `m` in the same way (see **The codes** below):

```
printf '\e[1;7;38;2;213;94;0mFAIL  a reversed block\e[0m\n'
```

## Try a color for one command

Put `GARDEN_COLORS=…` in front of any garden command. Name one or more of `ok`, `warn` and `fail`, separated by
`:`. Anything you leave out keeps its default.

```
GARDEN_COLORS="ok=1;38;2;0;114;178" garden doctor --quick                     # ok in Okabe–Ito's darker blue, bold
GARDEN_COLORS="fail=1;7" garden plant status 'no|such|planting' --set done    # failures as a solid reversed block
```

A typo is ignored and the default is used, so a mistake never stops a command:

```
GARDEN_COLORS="warn=banana" garden doctor --quick                             # warn stays orange
```

## Keep it

Add one line to the end of `~/.bashrc`, then open a new terminal:

```
export GARDEN_COLORS="fail=1;7;38;2;213;94;0"
```

That applies to every garden on your computer, since colors suit a person's eyes rather than a garden. It also
applies in `scripts/garden-try` shells, which read your `~/.bashrc`.

## The codes

The codes are standard terminal ones (*SGR* codes, as used by `GREP_COLORS` and `LS_COLORS`). Join several with `;`.

| Code | Means |
|---|---|
| `1` | bold |
| `4` | underlined |
| `7` | reversed: the color becomes a solid block behind the text |
| `38;2;R;G;B` | an exact text color, each of R, G and B from 0 to 255 |
| `48;2;R;G;B` | an exact background color |
| `38;5;N` | one of the 256 standard colors (N from 0 to 255) |
| `30`–`37`, `90`–`97` | the 8 basic text colors, and their bright versions (black, red, green, yellow, blue, magenta, cyan, white) |
| `40`–`47` | the 8 basic background colors |

## Ready-made choices

Paste one of these into `~/.bashrc`:

```
# The defaults, written out (the same as having no GARDEN_COLORS at all)
export GARDEN_COLORS="ok=38;2;86;180;233:warn=38;2;230;159;0:fail=1;38;2;213;94;0"

# Higher contrast: everything bold, failures a solid reversed block
export GARDEN_COLORS="ok=1;38;2;86;180;233:warn=1;38;2;230;159;0:fail=1;7;38;2;213;94;0"

# For a light (white) terminal background: Okabe–Ito's darker blue and reddish purple, failures reversed
export GARDEN_COLORS="ok=1;38;2;0;114;178:warn=1;38;2;204;121;167:fail=1;7;38;2;213;94;0"
```

**No color at all:** `export NO_COLOR=1` (the [no-color.org](https://no-color.org) convention, which many programs
follow), or `--no-color` on one command. Output into a pipe or a file is never colored.
