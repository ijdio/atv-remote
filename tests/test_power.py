"""Power state against a stand-in Apple TV that never says that it changed."""

import asyncio
from types import SimpleNamespace
from typing import Any

from pyatv.const import PowerState, Protocol
from pyatv.protocols.companion.api import SystemStatus

from atv_remote import core


class QuietTv:
    """Its attention state is right when asked; pyatv's own view stays Off."""

    def __init__(self, status: SystemStatus, answers: bool = True) -> None:
        self.status, self.answers, self.did = status, answers, []
        self.power = SimpleNamespace(
            power_state=PowerState.Off,
            get=lambda protocol: self if protocol == Protocol.Companion else None,
            turn_on=lambda: self._turn("on", SystemStatus.Awake),
            turn_off=lambda: self._turn("off", SystemStatus.Asleep),
        )
        self.api = self

    async def _turn(self, what: str, status: SystemStatus) -> None:
        self.did.append(what)
        self.status = status

    async def fetch_attention_state(self) -> SystemStatus:
        if not self.answers:
            raise RuntimeError("No request handler")
        return self.status


def run(tv: QuietTv, use: Any) -> Any:
    async def go() -> Any:
        ctl = core.Controller(asyncio.get_running_loop())
        ctl.atv = tv  # type: ignore[assignment]
        return await use(ctl)

    return asyncio.run(go())


def test_power_turns_it_off_when_it_was_turned_on_unnoticed() -> None:
    tv = QuietTv(SystemStatus.Awake)
    run(tv, lambda ctl: ctl.command("power"))
    assert tv.did == ["off"]


def test_power_twice_is_on_and_off_again() -> None:
    tv = QuietTv(SystemStatus.Asleep)

    async def twice(ctl: core.Controller) -> None:
        await ctl.command("power")
        await ctl.command("power")

    run(tv, twice)
    assert tv.did == ["on", "off"]


def test_state_follows_while_somebody_looks(monkeypatch: Any) -> None:
    monkeypatch.setattr(core, "POWER_EVERY", 0.01)
    tv = QuietTv(SystemStatus.Asleep)

    async def look(ctl: core.Controller) -> list[str | None]:
        watch = asyncio.create_task(ctl._watch_power())
        seen = [ctl.snapshot()["power"]]
        tv.status = SystemStatus.Awake
        await asyncio.sleep(0.1)
        seen.append(ctl.snapshot()["power"])
        watch.cancel()
        return seen

    assert run(tv, look) == ["off", "on"]


def test_without_an_answer_pyatv_is_believed() -> None:
    tv = QuietTv(SystemStatus.Awake, answers=False)

    async def look(ctl: core.Controller) -> str | None:
        await ctl.refresh_power()
        return ctl.snapshot()["power"]

    assert run(tv, look) == "off"
