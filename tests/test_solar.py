"""Synthetic scheduler tests without a live Home Assistant instance."""
from __future__ import annotations

import asyncio
from datetime import time
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).parents[1] / "custom_components" / "nexus_rgb"
PACKAGE = "nexus_schedule_test"


def load(name):
    spec = importlib.util.spec_from_file_location(f"{PACKAGE}.{name}", ROOT / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class FakeHAError(Exception):
    pass


class FakeHass:
    def __init__(self):
        self.daylight = False
        self.listeners = {}

    def register(self, name, cb):
        self.listeners[name] = cb
        return lambda: self.listeners.pop(name, None)


def stub(name, **kwargs):
    module = types.ModuleType(name)
    module.__dict__.update(kwargs)
    return module


pkg = stub(PACKAGE, __path__=[str(ROOT)])
sys.modules[PACKAGE] = pkg
policy = load("schedule_policy")
modules = {
    "homeassistant": stub("homeassistant", __path__=[]),
    "homeassistant.config_entries": stub("homeassistant.config_entries", ConfigEntry=object),
    "homeassistant.core": stub("homeassistant.core", HomeAssistant=object, callback=lambda fn: fn),
    "homeassistant.exceptions": stub("homeassistant.exceptions", HomeAssistantError=FakeHAError),
    "homeassistant.helpers": stub("homeassistant.helpers", __path__=[]),
    "homeassistant.helpers.event": stub("homeassistant.helpers.event",
        async_track_sunrise=lambda h, cb: h.register("rise", cb),
        async_track_sunset=lambda h, cb: h.register("set", cb)),
    "homeassistant.helpers.sun": stub("homeassistant.helpers.sun", is_up=lambda h: h.daylight),
    f"{PACKAGE}.coordinator": stub(f"{PACKAGE}.coordinator", NexusCoordinator=object),
}
with patch.dict(sys.modules, modules):
    solar = load("solar")


class FakeEntry:
    def async_create_background_task(self, hass, coro, name, eager_start=False):
        return asyncio.create_task(coro, name=name)


class FakeCoordinator:
    def __init__(self):
        self.last_update_success = True
        self.listeners = []
        self.calls = []
        self.reject = False

    def async_add_listener(self, listener):
        self.listeners.append(listener)
        return lambda: self.listeners.remove(listener)

    def poll(self, online=True):
        self.last_update_success = online
        for listener in list(self.listeners):
            listener()

    async def async_select_preset_id(self, preset_id):
        self.calls.append(preset_id)
        if self.reject:
            raise FakeHAError("Preset not found")
        self.poll()


class PolicyTests(unittest.TestCase):
    def test_arbitrary_preset_ids(self):
        p = policy.SolarSchedulePolicy("my-long-day-id", "other-night-id")
        self.assertEqual(p.target(daylight=True), "my-long-day-id")
        self.assertEqual(p.target(daylight=False), "other-night-id")

    def test_connection_transitions(self):
        p = policy.SolarSchedulePolicy("a", "b")
        self.assertEqual([p.observe_connection(v) for v in [False, True, True, False, False, True]], [False, True, False, False, False, True])

    def test_fixed_times_and_midnight_crossing(self):
        p = policy.FixedSchedulePolicy("day", "night", time(7, 30), time(22, 15))
        self.assertEqual(p.target(time(7, 29)), "night")
        self.assertEqual(p.target(time(7, 30)), "day")
        self.assertEqual(p.target(time(22, 14)), "day")
        self.assertEqual(p.target(time(22, 15)), "night")

        overnight = policy.FixedSchedulePolicy("day", "night", time(18), time(6))
        self.assertEqual(overnight.target(time(23)), "day")
        self.assertEqual(overnight.target(time(5, 59)), "day")
        self.assertEqual(overnight.target(time(6)), "night")
        self.assertEqual(overnight.target(time(12)), "night")


class SchedulerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hass = FakeHass()
        self.coordinator = FakeCoordinator()
        self.scheduler = solar.NexusSolarScheduler(self.hass, FakeEntry(), self.coordinator, "day-id", "night-id")
        self.addCleanup(self.scheduler.async_stop)

    async def flush(self):
        await asyncio.sleep(0)
        task = self.scheduler._task
        if task is not None:
            await task

    async def test_initial_night_and_manual_override(self):
        self.scheduler.async_start()
        await self.flush()
        self.assertEqual(self.coordinator.calls, ["night-id"])
        for _ in range(5):
            self.coordinator.poll()
        await self.flush()
        self.assertEqual(self.coordinator.calls, ["night-id"])

    async def test_sunrise_and_sunset(self):
        self.scheduler.async_start()
        await self.flush()
        self.hass.listeners["rise"]()
        await self.flush()
        self.hass.listeners["set"]()
        await self.flush()
        self.assertEqual(self.coordinator.calls, ["night-id", "day-id", "night-id"])

    async def test_offline_transition_and_reconnect(self):
        self.scheduler.async_start()
        await self.flush()
        self.coordinator.poll(False)
        self.hass.daylight = True
        self.hass.listeners["rise"]()
        await self.flush()
        self.assertEqual(self.coordinator.calls, ["night-id"])
        self.coordinator.poll(True)
        await self.flush()
        self.assertEqual(self.coordinator.calls, ["night-id", "day-id"])
        self.coordinator.poll(True)
        await self.flush()
        self.assertEqual(len(self.coordinator.calls), 2)

    async def test_initial_offline_defers(self):
        self.coordinator.last_update_success = False
        self.scheduler.async_start()
        await self.flush()
        self.assertEqual(self.coordinator.calls, [])
        self.hass.daylight = True
        self.coordinator.poll(True)
        await self.flush()
        self.assertEqual(self.coordinator.calls, ["day-id"])

    async def test_deleted_preset_does_not_repeat_at_every_poll(self):
        self.coordinator.reject = True
        with self.assertLogs(solar._LOGGER, level="WARNING"):
            self.scheduler.async_start()
            await self.flush()
        self.coordinator.poll()
        await self.flush()
        self.assertEqual(self.coordinator.calls, ["night-id"])

    async def test_newest_pending_event_wins_and_unload_unsubscribes(self):
        self.scheduler.async_start()
        self.hass.listeners["rise"]()
        self.hass.listeners["set"]()
        await self.flush()
        self.assertEqual(self.coordinator.calls, ["night-id"])
        self.scheduler.async_stop()
        self.assertEqual(self.hass.listeners, {})
        self.assertEqual(self.coordinator.listeners, [])
        self.coordinator.poll()
        await self.flush()
        self.assertEqual(self.coordinator.calls, ["night-id"])
