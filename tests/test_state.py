"""What the snapshot says of a film and of the on-screen keyboard."""

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest
from pyatv.const import KeyboardFocusState

from atv_remote import core


def snapshot(playing: dict[str, Any] | None, ago: float = 0, tv: Any = None) -> dict:
    async def go() -> dict[str, Any]:
        ctl = core.Controller(asyncio.get_running_loop())
        ctl.playing, ctl.atv = playing, tv
        ctl._played_at = core.time.monotonic() - ago
        return ctl.snapshot()

    return asyncio.run(go())


def film(state: str, position: int | None = 100, total: int | None = 600) -> dict:
    return {"state": state, "title": "T", "position": position, "total": total}


@pytest.mark.parametrize(
    ("playing", "ago", "elapsed"),
    [
        (film("playing"), 30, 130),
        (film("paused"), 30, 100),
        (film("playing"), 9000, 600),
        (film("playing", total=None), 9000, 9100),
        (film("playing", position=None), 30, None),
    ],
)
def test_elapsed_goes_on_while_it_plays(
    playing: dict, ago: float, elapsed: Any
) -> None:
    now = snapshot(playing, ago)["playing"]
    assert now["elapsed"] == elapsed
    assert now["position"] == playing["position"]


def test_nothing_playing_stays_nothing() -> None:
    assert snapshot(None)["playing"] is None


@pytest.mark.parametrize(
    ("state", "typing"),
    [
        (KeyboardFocusState.Focused, True),
        (KeyboardFocusState.Unfocused, False),
        (KeyboardFocusState.Unknown, None),
    ],
)
def test_it_says_whether_the_tv_asks_for_text(state: Any, typing: Any) -> None:
    tv = SimpleNamespace(
        keyboard=SimpleNamespace(text_focus_state=state), power=SimpleNamespace()
    )
    assert snapshot(None, tv=tv)["typing"] is typing


def test_typing_is_unknown_without_a_tv_or_a_keyboard() -> None:
    assert snapshot(None)["typing"] is None
    assert snapshot(None, tv=SimpleNamespace(power=SimpleNamespace()))["typing"] is None
