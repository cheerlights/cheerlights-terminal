"""Headless Textual Pilot integration tests for CheerLightsApp."""

from __future__ import annotations

import asyncio
from collections import Counter
from datetime import UTC, datetime, timedelta

from cheerlights_terminal.app import CheerLightsApp
from cheerlights_terminal.colors import ColorEvent
from cheerlights_terminal.widgets import (
    CheerLightsHero,
    ColorHistoryPanel,
    ColorInspector,
    ColorStatsPanel,
    VirtualLEDStrip,
    ZenLampScreen,
)


def _sample_history() -> list[ColorEvent]:
    now = datetime.now(UTC)
    return [
        ColorEvent("cyan", "#00ffff", now - timedelta(minutes=1), "history"),
        ColorEvent("magenta", "#ff00ff", now - timedelta(minutes=5), "history"),
        ColorEvent("cyan", "#00ffff", now - timedelta(minutes=12), "history"),
        ColorEvent("orange", "#ffa500", now - timedelta(minutes=30), "history"),
    ]


async def test_dashboard_mount_and_widgets() -> None:
    history = _sample_history()
    app = CheerLightsApp(
        initial_event=history[0],
        initial_history=history,
        offline_mode=True,
        animate=False,
    )
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        assert app.active_event.color == "cyan"
        assert app.theme == "cheerlights-cyan"
        assert app.query_one("#hero", CheerLightsHero).color_name == "cyan"
        assert app.query_one("#led-top", VirtualLEDStrip).effect_mode == "breathe"
        assert app.query_one("#inspector", ColorInspector).hex_code == "#00ffff"
        assert app.query_one("#history", ColorHistoryPanel) is not None
        assert app.query_one("#stats", ColorStatsPanel) is not None


async def test_cycle_led_effect_and_demo_palette() -> None:
    history = _sample_history()
    app = CheerLightsApp(
        initial_event=history[0],
        initial_history=history,
        offline_mode=True,
        animate=False,
    )
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()

        # Cycle LED effect with 'e'
        await pilot.press("e")
        assert app.led_effect == "chase"
        assert app.query_one("#led-top", VirtualLEDStrip).effect_mode == "chase"

        # Click a palette swatch to preview pink
        await pilot.click("#swatch-pink")
        await pilot.pause()
        assert app.demo_mode is True
        assert app.active_event.color == "pink"
        assert app.theme == "cheerlights-pink"


async def test_zen_lamp_mode_push_and_exit() -> None:
    history = _sample_history()
    app = CheerLightsApp(
        initial_event=history[0],
        initial_history=history,
        offline_mode=True,
        animate=False,
    )
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        assert not isinstance(app.screen, ZenLampScreen)

        await pilot.press("z")
        await pilot.pause()
        assert isinstance(app.screen, ZenLampScreen)

        # Toggle logo inside Zen mode and cycle LED effect
        await pilot.press("a")
        await pilot.press("e")
        await pilot.pause()
        assert app.led_effect == "chase"

        # Exit Zen mode via Escape
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, ZenLampScreen)


async def test_live_mqtt_event_updates_dashboard_and_demo_isolation() -> None:
    history = _sample_history()
    app = CheerLightsApp(
        initial_event=history[0],
        initial_history=history,
        offline_mode=True,
        animate=False,
    )
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        # Simulate live mode receiving an incoming MQTT update
        app._offline_mode = False
        app.demo_mode = False

        incoming = ColorEvent("purple", "#800080", datetime.now(UTC), "mqtt")
        app._handle_incoming_live_event(incoming, announce=True)
        await pilot.pause()

        assert app.active_event.color == "purple"
        assert app.theme == "cheerlights-purple"
        assert app.history[0].color == "purple"

        # Enter demo mode, ensure live update does not overwrite preview until 'l'
        app.enter_demo_color("yellow")
        await pilot.pause()
        assert app.active_event.color == "yellow"

        next_live = ColorEvent("red", "#ff0000", datetime.now(UTC), "mqtt")
        app._handle_incoming_live_event(next_live, announce=True)
        await pilot.pause()
        assert app.active_event.color == "yellow"
        assert app.live_event.color == "red"

        # Return to Live mode with 'l'
        await pilot.press("l")
        await pilot.pause()
        assert app.demo_mode is False
        assert app.active_event.color == "red"
        assert app.theme == "cheerlights-red"


async def test_shutdown_while_live_feed_runs(monkeypatch) -> None:
    """Closing the app while the MQTT stream is open must not touch the removed widgets."""
    from cheerlights_terminal import app as app_module

    history = _sample_history()

    async def fake_history(_count: int) -> list[ColorEvent]:
        return history

    async def fake_stream(on_connected=None):
        if on_connected is not None:
            on_connected(True)
        try:
            yield ColorEvent("red", "#ff0000", datetime.now(UTC), "mqtt")
            await asyncio.Event().wait()
        finally:
            # The real client reports the disconnect from its cleanup.
            if on_connected is not None:
                on_connected(False)

    monkeypatch.setattr(app_module, "fetch_color_history", fake_history)
    monkeypatch.setattr(app_module, "stream_mqtt_events", fake_stream)

    app = CheerLightsApp(animate=False)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        assert app.transport_status == "MQTT LIVE"
        assert app.live_event.color == "red"
    assert app.return_code in (0, None)


async def test_stats_rows_fit_on_one_line() -> None:
    """Every stats row keeps its name, bar, and full count on one line at any width."""
    from textual.geometry import Region

    from cheerlights_terminal.colors import OFFICIAL_COLORS

    now = datetime.now(UTC)
    names = list(OFFICIAL_COLORS)
    weights = [17, 14, 12, 11, 10, 9, 8, 7, 6, 4, 2]
    colors = [name for name, weight in zip(names, weights, strict=True) for _ in range(weight)]
    events = [
        ColorEvent(c, OFFICIAL_COLORS[c], now - timedelta(minutes=i), "history")
        for i, c in enumerate(colors)
    ]
    for width in (80, 100, 120, 140, 148, 156, 200):
        app = CheerLightsApp(
            initial_event=events[0],
            initial_history=events,
            offline_mode=True,
            animate=False,
        )
        async with app.run_test(size=(width, 50)) as pilot:
            await pilot.pause()
            stats = app.query_one("#stats", ColorStatsPanel)
            outer = stats.outer_size
            lines = [
                strip.text.rstrip()
                for strip in stats.render_lines(Region(0, 0, outer.width, outer.height))
            ]
            lines = [line for line in lines if line.strip()]
            assert len(lines) == 8, (width, lines)
            for line, (name, count) in zip(lines[1:], Counter(colors).most_common(7), strict=True):
                assert line.strip().startswith(name.upper()), (width, line)
                assert line.endswith(f"{count} ({count:.0f}%)"), (width, line)
