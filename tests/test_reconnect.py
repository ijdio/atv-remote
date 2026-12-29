"""A dropped connection is noticed and replaced, whichever way it ended."""

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest
from pyatv.const import PowerState, Protocol
from pyatv.support.state_producer import StateProducer

from atv_remote import core

TV = "tv"


class Connection(StateProducer):
    """As much of a pyatv connection as the controller touches."""

    def __init__(self) -> None:
        super().__init__()
        self.closed = 0
        self.did: list[str] = []
        self.power = SimpleNamespace(
            power_state=PowerState.Off, get=lambda protocol: None, turn_on=self._on
        )
        self.push_updater = SimpleNamespace(start=lambda: None, stop=lambda: None)
        self.metadata = SimpleNamespace(app=None)

    async def _on(self) -> None:
        self.did.append("on")

    def close(self) -> set[asyncio.Task]:
        self.closed += 1
        self.listener.connection_closed()  # pyatv reports this one as well
        return set()

    def end(self, how: str) -> None:
        if how == "closed":
            self.listener.connection_closed()
        else:
            self.listener.connection_lost(OSError("gone"))


def run(monkeypatch: Any, use: Any) -> None:
    made: list[Connection] = []

    async def connect(*args: Any, **kwargs: Any) -> Connection:
        made.append(Connection())
        return made[-1]

    async def scan(*args: Any, **kwargs: Any) -> list[Any]:
        return []

    monkeypatch.setattr(core.pyatv, "connect", connect)
    monkeypatch.setattr(core.pyatv, "scan", scan)
    monkeypatch.setattr(core, "RECONNECT_AFTER", 0.02)

    service = SimpleNamespace(credentials="secret")
    config = SimpleNamespace(
        name="TV",
        address="192.0.2.1",
        device_info=SimpleNamespace(model_str="Apple TV"),
        get_service=lambda p: service if p == Protocol.Companion else None,
    )

    async def go() -> None:
        ctl = core.Controller(asyncio.get_running_loop())
        ctl.devices, ctl.current_id = {TV: config}, TV  # type: ignore[dict-item]
        await ctl.connect()
        try:
            await use(ctl, made)
        finally:
            await ctl.stop()

    asyncio.run(go())


@pytest.mark.parametrize("how", ["closed", "lost"])
def test_it_says_offline_and_then_reconnects(monkeypatch: Any, how: str) -> None:
    async def use(ctl: core.Controller, made: list[Connection]) -> None:
        ctl.playing = {"title": "A film"}
        made[0].end(how)
        seen = ctl.snapshot()
        assert (seen["status"], seen["power"], seen["playing"]) == (
            "offline",
            None,
            None,
        )
        await asyncio.sleep(0.1)
        assert ctl.snapshot()["status"] == "connected"
        assert ctl.atv is made[1]
        assert (len(made), made[0].closed) == (2, 1)

    run(monkeypatch, use)


def test_the_old_connection_cannot_end_the_new_one(monkeypatch: Any) -> None:
    async def use(ctl: core.Controller, made: list[Connection]) -> None:
        made[0].end("closed")
        made[0].end("lost")  # another protocol of the same connection
        await asyncio.sleep(0.1)
        made[0].end("closed")  # and a late one
        await asyncio.sleep(0.1)
        assert ctl.snapshot()["status"] == "connected"
        assert len(made) == 2

    run(monkeypatch, use)


def test_a_button_pressed_meanwhile_reaches_the_tv(monkeypatch: Any) -> None:
    async def use(ctl: core.Controller, made: list[Connection]) -> None:
        made[0].end("closed")
        await ctl.command("turn_on")
        await asyncio.sleep(0.1)
        assert (made[0].did, made[1].did) == ([], ["on"])
        assert len(made) == 2  # the planned reconnect had nothing left to do

    run(monkeypatch, use)


def test_disconnecting_ourselves_stays_disconnected(monkeypatch: Any) -> None:
    async def use(ctl: core.Controller, made: list[Connection]) -> None:
        await ctl._disconnect()
        await asyncio.sleep(0.1)
        assert ctl.atv is None
        assert (len(made), made[0].closed) == (1, 1)

    run(monkeypatch, use)
