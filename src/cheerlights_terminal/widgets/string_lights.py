"""String-of-lights mode: strands of CheerLights Pixel bulbs in the recent CheerLights colors."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

import cheerlights_pixel
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.screen import Screen
from textual.widget import Widget

from ..colors import ColorEvent, hex_to_rgb, lerp_rgb, rgb_to_hex

BULB = ""  # the font's string-of-lights glyph; neighbouring bulbs join into one wire
PIXEL_CELLS = 2  # a pixel is two cells wide and one line tall, square in most terminals
BACKGROUND = (11, 14, 20)
WIRE = (46, 104, 62)
SOCKET = (92, 99, 112)
STRAND_GAP = 2  # dark lines between strands
SIDE_MARGIN = 1  # dark pixels left and right of each strand
TRAVEL_SECONDS = 1.6  # how long a new color takes to run the length of the lights
TWINKLE_SECONDS = 3.2  # one slow bulb's twinkle cycle


def _bulb_rows() -> tuple[str, ...]:
    """The glyph's rows with the empty rows under the bulb trimmed."""
    rows = cheerlights_pixel.rows(BULB, on="#", off=".")
    while rows and "#" not in rows[-1]:
        rows.pop()
    return tuple(rows)


BULB_ROWS = _bulb_rows()
BULB_WIDTH = len(BULB_ROWS[0])
STRAND_HEIGHT = len(BULB_ROWS)
WIRE_ROWS = 2  # the rows above the socket
SOCKET_ROW = 2
GLINT_X = BULB_WIDTH // 2  # the top middle pixel of the bulb catches a glint


@dataclass(frozen=True)
class LightsLayout:
    """How many strands and bulbs fit, and where the first strand starts."""

    strands: int
    bulbs_per_strand: int
    top: int

    @property
    def bulbs(self) -> int:
        return self.strands * self.bulbs_per_strand


def lights_layout(width: int, height: int) -> LightsLayout:
    """Fit whole bulbs across and whole strands down, centered vertically, at least one of each."""
    pixels_across = max(BULB_WIDTH, width // PIXEL_CELLS - 2 * SIDE_MARGIN)
    per_strand = max(1, pixels_across // BULB_WIDTH)
    strands = max(1, (height + STRAND_GAP) // (STRAND_HEIGHT + STRAND_GAP))
    used = strands * STRAND_HEIGHT + (strands - 1) * STRAND_GAP
    return LightsLayout(strands, per_strand, max(0, (height - used) // 2))


def _key(event: ColorEvent) -> tuple[str, str]:
    return event.color, event.hex_code


def bulb_colors(events: list[ColorEvent], count: int) -> list[tuple[int, int, int]]:
    """Each bulb's color, newest first; the history repeats when bulbs outnumber colors."""
    colors = [hex_to_rgb(e.display_hex) for e in events] or [hex_to_rgb("#00ffff")]
    return [colors[i % len(colors)] for i in range(count)]


class StringLightsCanvas(Widget):
    """Strands of twinkling bulbs; a new color lights the first bulb and runs along the string."""

    DEFAULT_CSS = """
    StringLightsCanvas {
        width: 100%;
        height: 1fr;
        background: #0b0e14;
    }
    """

    def __init__(
        self, events: list[ColorEvent], *, animate: bool = True, id: str | None = None
    ) -> None:
        super().__init__(id=id)
        self._events = list(events)
        self._previous: list[ColorEvent] = list(events)
        self._travel = 1.0  # 0 when a new color starts down the string, 1 when it has arrived
        self._seconds = 0.0
        self._animate = animate
        rng = random.Random(2011)  # the same twinkle every run; CheerLights started in 2011
        # One or two cycles per TWINKLE_SECONDS, so the whole string repeats every TWINKLE_SECONDS.
        self._twinkle = [(rng.choice((1, 1, 2)), rng.random()) for _ in range(512)]

    def on_mount(self) -> None:
        if self._animate:
            self.set_interval(1 / 15, self._tick)

    def set_events(self, events: list[ColorEvent]) -> None:
        """Take the latest colors, newest first; a new newest color runs down the string."""
        events = list(events)
        if events and self._events and _key(events[0]) != _key(self._events[0]) and self._animate:
            self._previous = self._shown_events()
            self._travel = 0.0
        else:
            self._previous = events
        self._events = events
        self.refresh()

    def _shown_events(self) -> list[ColorEvent]:
        return self._events if self._travel >= 1.0 else self._previous

    def _tick(self) -> None:
        self._seconds += 1 / 15
        if self._travel < 1.0:
            self._travel = min(1.0, self._travel + (1 / 15) / TRAVEL_SECONDS)
        self.refresh()

    def shown_colors(self, count: int) -> list[tuple[int, int, int]]:
        """Each bulb's color now, without the twinkle; mid-travel, the front blends old into new."""
        new = bulb_colors(self._events, count)
        if self._travel >= 1.0:
            return new
        old = bulb_colors(self._previous, count)
        front = self._travel * (count + 3)
        return [
            lerp_rgb(o, n, min(1.0, max(0.0, front - i)))
            for i, (o, n) in enumerate(zip(old, new, strict=True))
        ]

    def _brightness(self, index: int) -> tuple[float, float]:
        """The bulb's brightness and glint now: mostly lit, short dips, a glint at each peak."""
        if not self._animate:
            return 1.0, 0.0
        speed, phase = self._twinkle[index % len(self._twinkle)]
        cycle = self._seconds * speed / TWINKLE_SECONDS + phase
        dip = (0.5 + 0.5 * math.cos(2 * math.pi * cycle)) ** 8
        glint = max(0.0, (0.5 - 0.5 * math.cos(2 * math.pi * cycle) - 0.8) / 0.2)
        return 1 - 0.7 * dip, glint

    def render(self) -> Text:
        width = self.size.width or 80
        height = self.size.height or 24
        layout = lights_layout(width, height)
        colors = self.shown_colors(layout.bulbs)
        strand_pixels = layout.bulbs_per_strand * BULB_WIDTH
        left_cells = (width - strand_pixels * PIXEL_CELLS) // 2

        text = Text(no_wrap=True, overflow="crop")
        background = f"on {rgb_to_hex(BACKGROUND)}"
        for _ in range(layout.top):
            text.append(" " * width + "\n", style=background)
        for strand in range(layout.strands):
            if strand:
                for _ in range(STRAND_GAP):
                    text.append(" " * width + "\n", style=background)
            for y, row in enumerate(BULB_ROWS):
                text.append(" " * left_cells, style=background)
                run_rgb: tuple[int, int, int] | None = None
                run = 0
                for bulb in range(layout.bulbs_per_strand):
                    index = strand * layout.bulbs_per_strand + bulb
                    for x, on in enumerate(row):
                        rgb = self._pixel(y, x, on == "#", colors[index], index)
                        if rgb != run_rgb and run:
                            text.append(" " * run * PIXEL_CELLS, style=f"on {rgb_to_hex(run_rgb)}")
                            run = 0
                        run_rgb = rgb
                        run += 1
                if run:
                    text.append(" " * run * PIXEL_CELLS, style=f"on {rgb_to_hex(run_rgb)}")
                text.append(
                    " " * max(0, width - left_cells - strand_pixels * PIXEL_CELLS) + "\n",
                    style=background,
                )
        if text.plain.endswith("\n"):
            text.right_crop(
                1
            )  # every pixel is a colored space, so strip() would erase the last row
        return text

    def _pixel(
        self, y: int, x: int, on: bool, color: tuple[int, int, int], index: int
    ) -> tuple[int, int, int]:
        if not on:
            return BACKGROUND
        if y < WIRE_ROWS:
            return WIRE
        if y == SOCKET_ROW:
            return SOCKET
        brightness, glint = self._brightness(index)
        rgb = lerp_rgb(BACKGROUND, color, brightness)
        if y == SOCKET_ROW + 1 and x == GLINT_X and glint:
            rgb = lerp_rgb(rgb, (255, 255, 255), 0.8 * glint)
        return rgb


class StringLightsHint(Widget):
    """What the lights show and how to leave."""

    DEFAULT_CSS = """
    StringLightsHint {
        height: 1;
        width: 100%;
        content-align: center middle;
        background: #0b0e14;
    }
    """

    def __init__(self, event: ColorEvent, *, demo: bool = False) -> None:
        super().__init__()
        self._event = event
        self._demo = demo

    def set_event(self, event: ColorEvent, *, demo: bool = False) -> None:
        self._event = event
        self._demo = demo
        self.refresh()

    def render(self) -> Text:
        hint = Text(justify="center", no_wrap=True, overflow="ellipsis")
        if self._demo:
            hint.append("DEMO PREVIEW  ", style="bold")
        hint.append(
            f"{self._event.color.upper()} {self._event.hex_code.upper()}",
            style=f"bold {self._event.display_hex}",
        )
        hint.append("  •  newest color first  •  [s / esc] exit", style="dim")
        return hint


class StringLightsScreen(Screen[None]):
    """Full-screen strands of lights in the recent CheerLights colors."""

    BINDINGS = [
        Binding("s", "exit_lights", "Exit lights", show=False),
        Binding("escape", "exit_lights", "Exit lights", show=False),
    ]

    DEFAULT_CSS = """
    StringLightsScreen {
        layout: vertical;
        background: #0b0e14;
    }
    """

    def __init__(
        self, events: list[ColorEvent], *, demo: bool = False, animate: bool = True
    ) -> None:
        super().__init__()
        self._events = list(events)
        self._demo = demo
        self._animate = animate

    def compose(self) -> ComposeResult:
        yield StringLightsCanvas(self._events, animate=self._animate, id="lights-canvas")
        first = self._events[0] if self._events else ColorEvent("cyan", "#00ffff")
        yield StringLightsHint(first, demo=self._demo)

    def update_events(self, events: list[ColorEvent], *, demo: bool = False) -> None:
        """The newest colors first; demo when the first is a local preview, not the shared color."""
        self._events = list(events)
        self._demo = demo
        if not self.is_mounted or not events:
            return
        self.query_one("#lights-canvas", StringLightsCanvas).set_events(events)
        self.query_one(StringLightsHint).set_event(events[0], demo=demo)

    def action_exit_lights(self) -> None:
        self.dismiss(None)
