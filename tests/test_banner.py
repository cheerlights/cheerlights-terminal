"""The banner: CheerLights in CheerLights Pixel, pixel for pixel."""

import cheerlights_pixel

from cheerlights_terminal.ascii_art import (
    CHEERLIGHTS_ASCII,
    CHEERLIGHTS_LINES,
    PIXEL,
    render_glowing_ascii,
)


def lit(line: str) -> list[bool]:
    """Which pixels of a banner line are lit, reading two cells to a pixel."""
    return [line[i : i + 2] == PIXEL for i in range(0, len(line), 2)]


def test_each_word_is_the_font_pixel_for_pixel():
    blank = CHEERLIGHTS_LINES.index("")
    words = (("Cheer", CHEERLIGHTS_LINES[:blank]), ("Lights", CHEERLIGHTS_LINES[blank + 1 :]))
    for word, lines in words:
        columns = cheerlights_pixel.columns(word)
        rows = [y for y in range(cheerlights_pixel.ROWS) if any(c >> y & 1 for c in columns)]
        assert len(lines) == rows[-1] - rows[0] + 1
        indent = min(len(line) - len(line.lstrip()) for line in lines if line.strip())
        for line, y in zip(lines, range(rows[0], rows[-1] + 1), strict=True):
            drawn = lit(line[indent:])
            expected = [bool(c >> y & 1) for c in columns]
            assert drawn == expected[: len(drawn)] and not any(expected[len(drawn) :]), (word, y)


def test_the_banner_fits_an_80_column_terminal_with_its_panel():
    assert max(len(line) for line in CHEERLIGHTS_LINES) + 8 <= 80
    assert CHEERLIGHTS_ASCII.count("\n") == len(CHEERLIGHTS_LINES) - 1


def test_rendering_keeps_every_cell_and_colors_it():
    text = render_glowing_ascii((255, 0, 0), phase=0.5)
    assert text.plain == CHEERLIGHTS_ASCII
    assert all(span.style for span in text.spans)
