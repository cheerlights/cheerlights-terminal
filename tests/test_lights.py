"""The string-of-lights mode: opening, bulb colors, a new color, fitting the terminal."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from textual.geometry import Region

from cheerlights_terminal.app import CheerLightsApp
from cheerlights_terminal.colors import ColorEvent, hex_to_rgb
from cheerlights_terminal.main import build_parser
from cheerlights_terminal.widgets import StringLightsScreen, ZenLampScreen
from cheerlights_terminal.widgets.string_lights import (
    BULB_WIDTH,
    PIXEL_CELLS,
    STRAND_HEIGHT,
    StringLightsCanvas,
    StringLightsHint,
    lights_layout,
)


def _history() -> list[ColorEvent]:
    now = datetime.now(UTC)
    names = [
        ("cyan", "#00ffff"),
        ("magenta", "#ff00ff"),
        ("cyan", "#00ffff"),
        ("orange", "#ffa500"),
    ]
    return [
        ColorEvent(n, h, now - timedelta(minutes=i), "history") for i, (n, h) in enumerate(names)
    ]


def _app(**kwargs) -> CheerLightsApp:
    history = _history()
    return CheerLightsApp(
        initial_event=history[0],
        initial_history=history,
        offline_mode=True,
        animate=False,
        **kwargs,
    )


def _rgb(event_or_hex) -> tuple[int, int, int]:
    if isinstance(event_or_hex, ColorEvent):
        return hex_to_rgb(event_or_hex.display_hex)
    return hex_to_rgb(ColorEvent("x", event_or_hex).display_hex)


async def test_s_opens_and_closes_the_lights_and_swaps_with_zen() -> None:
    app = _app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        await pilot.press("s")
        await pilot.pause()
        assert isinstance(app.screen, StringLightsScreen)
        await pilot.press("s")
        await pilot.pause()
        assert not isinstance(app.screen, StringLightsScreen)

        # z from the lights replaces them with Zen, and s from Zen replaces Zen with the lights.
        await pilot.press("s")
        await pilot.press("z")
        await pilot.pause()
        assert isinstance(app.screen, ZenLampScreen)
        assert len(app.screen_stack) == 2
        await pilot.press("s")
        await pilot.pause()
        assert isinstance(app.screen, StringLightsScreen)
        assert len(app.screen_stack) == 2
        await pilot.press("escape")
        await pilot.pause()
        assert len(app.screen_stack) == 1


async def test_bulbs_show_the_newest_color_first_and_a_new_color_lights_the_first() -> None:
    app = _app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        await pilot.press("s")
        await pilot.pause()
        canvas = app.screen.query_one(StringLightsCanvas)
        # The color shown now, then the history before it, without repeating the shown color.
        assert canvas.shown_colors(4) == [
            _rgb("#00ffff"),
            _rgb("#ff00ff"),
            _rgb("#00ffff"),
            _rgb("#ffa500"),
        ]
        # More bulbs than colors: the history repeats.
        assert canvas.shown_colors(6)[4:] == [_rgb("#00ffff"), _rgb("#ff00ff")]

        app._offline_mode = False
        app.demo_mode = False
        app._handle_incoming_live_event(ColorEvent("red", "#ff0000", datetime.now(UTC), "mqtt"))
        await pilot.pause()
        assert canvas.shown_colors(3) == [_rgb("#ff0000"), _rgb("#00ffff"), _rgb("#ff00ff")]
        hint = app.screen.query_one(StringLightsHint).render().plain
        assert hint.startswith("RED #FF0000") and "DEMO" not in hint


async def test_a_demo_color_says_demo() -> None:
    app = _app()
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        await pilot.press("s")
        await pilot.press("d")
        await pilot.pause()
        hint = app.screen.query_one(StringLightsHint).render().plain
        assert hint.startswith("DEMO PREVIEW")
        canvas = app.screen.query_one(StringLightsCanvas)
        assert canvas.shown_colors(1) == [_rgb(app.active_event)]


async def test_lights_flag_starts_in_the_lights() -> None:
    assert build_parser().parse_args(["--lights"]).lights
    app = _app(start_lights=True)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        assert isinstance(app.screen, StringLightsScreen)


def test_a_new_color_runs_down_the_string() -> None:
    first = _history()
    canvas = StringLightsCanvas(first, animate=True)
    red = ColorEvent("red", "#ff0000", datetime.now(UTC), "mqtt")
    canvas.set_events([red, *first])
    old = [_rgb(e) for e in first] * 3
    new = [_rgb(e) for e in [red, *first]] * 3
    assert canvas.shown_colors(12) == old[:12]  # nothing has moved yet
    canvas._travel = 0.5
    halfway = canvas.shown_colors(12)
    assert halfway[:3] == new[:3] and halfway[-3:] == old[9:12]
    canvas._travel = 1.0
    assert canvas.shown_colors(12) == new[:12]


async def test_whole_bulbs_fit_every_terminal_size() -> None:
    for cols, rows in ((40, 10), (80, 24), (120, 34), (157, 41), (220, 60)):
        app = _app()
        async with app.run_test(size=(cols, rows)) as pilot:
            await pilot.pause()
            await pilot.press("s")
            await pilot.pause()
            canvas = app.screen.query_one(StringLightsCanvas)
            width, height = canvas.size.width, canvas.size.height
            layout = lights_layout(width, height)
            assert layout.bulbs_per_strand * BULB_WIDTH * PIXEL_CELLS <= width
            assert layout.strands * STRAND_HEIGHT <= height or layout.strands == 1
            lines = canvas.render_lines(Region(0, 0, width, height))
            assert len(lines) == height
            assert all(line.cell_length == width for line in lines)
            text = canvas.render()
            assert text.plain.count("\n") + 1 <= height, (cols, rows)
