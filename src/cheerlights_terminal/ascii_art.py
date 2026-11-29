"""The CheerLights banner, drawn in CheerLights Pixel, and its true-color Rich rendering."""

from __future__ import annotations

import math

import cheerlights_pixel
from rich.text import Text

from .colors import rgb_to_hex, scale_brightness, tint_rgb

PIXEL = "██"  # one pixel of the font: two cells wide and one line tall is square in most terminals
DARK = "  "
WORDS = ("Cheer", "Lights")


def _word_lines(word: str) -> list[str]:
    """One word as text lines, one per pixel row, without the dark rows above and below it."""
    rows = cheerlights_pixel.rows(word, on=PIXEL, off=DARK)
    while rows and not rows[-1].strip():
        rows.pop()
    while rows and not rows[0].strip():
        rows.pop(0)
    return rows


def _banner() -> tuple[tuple[str, ...], tuple[tuple[int, int], ...]]:
    """The banner lines, each word centered over the other with a blank line between, and for
    each line (word index, row within the word), or (-1, 0) for the blank line."""
    words = [_word_lines(w) for w in WORDS]
    width = max(len(line) for lines in words for line in lines)
    out, where = [], []
    for n, lines in enumerate(words):
        if n:
            out.append("")
            where.append((-1, 0))
        for row, line in enumerate(lines):
            pad = (width - len(line)) // 2
            # Pad by whole pixels, so the shimmer across columns lines up between the words.
            pad -= pad % len(PIXEL)
            out.append((" " * pad + line).rstrip())
            where.append((n, row))
    return tuple(out), tuple(where)


CHEERLIGHTS_LINES, _LINE_PLACES = _banner()
CHEERLIGHTS_ASCII = "\n".join(CHEERLIGHTS_LINES)
_WORD_HEIGHTS = {n: sum(1 for w, _ in _LINE_PLACES if w == n) for n in range(len(WORDS))}


def render_glowing_ascii(
    rgb: tuple[int, int, int],
    phase: float = 0.0,
    shimmer: bool = True,
    flash: float = 0.0,
) -> Text:
    """Render the banner with a true-color vertical gradient and subtle shimmer."""
    text = Text(no_wrap=True)
    total_lines = len(CHEERLIGHTS_LINES)
    # Apply temporary white flash on color change transitions
    base_rgb = tint_rgb(rgb, min(0.85, flash)) if flash > 0.01 else rgb

    for row_idx, line in enumerate(CHEERLIGHTS_LINES):
        word, local_row = _LINE_PLACES[row_idx]
        if word < 0 or not line.strip():
            text.append("\n")
            continue

        # Subtle vertical sheen across each word, brightest a little above its middle
        middle = (_WORD_HEIGHTS[word] - 1) * 0.42
        vertical_curve = 1.18 - 0.14 * abs(local_row - middle) * (6 / max(1, _WORD_HEIGHTS[word]))

        if shimmer:
            # Smooth horizontal wave traveling across the letters
            for col_idx, ch in enumerate(line):
                if ch == " ":
                    text.append(" ")
                    continue
                wave = math.sin(phase * 2.2 - col_idx * 0.14 - row_idx * 0.28)
                factor = vertical_curve + 0.22 * wave
                cell_hex = rgb_to_hex(scale_brightness(base_rgb, factor))
                style = f"bold {cell_hex}" if factor > 1.12 else cell_hex
                text.append(ch, style=style)
        else:
            row_hex = rgb_to_hex(scale_brightness(base_rgb, vertical_curve))
            text.append(line, style=f"bold {row_hex}")

        if row_idx < total_lines - 1:
            text.append("\n")

    return text
