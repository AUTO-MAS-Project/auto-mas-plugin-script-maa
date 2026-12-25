"""Managed-run completion policy through the real host dispatcher."""

import asyncio
import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from app.config import config_manager
from app.core import Config
from app.models.config import QueueConfig, QueueItem
from app.models.config.plugin_emulator import EmulatorDeviceEntry
from app.models.task import TaskMode
from app.utils import io
from maa_runtime import dispatch
from maa_runtime import runtime as runtime

from maa_adapter.config.script import MaaConfig
from maa_adapter.tasks import auto_proxy, manager


@pytest.mark.asyncio
async def test_emulator_finish_option_legacy_default_and_editor(tmp_path):
    path = tmp_path / "legacy-maa.yaml"
    io.write_file(path, {"run": {"task_transition_method": "ExitGame"}})
    script = MaaConfig.build(file=path)
    await script.activate()
    assert script.run.close_emulator_after_finish is True
    hint = next(
        hint
        for hint in script._get_ui_hints()["run"]
        if hint["field"] == "close_emulator_after_finish"
    )
    assert hint["editable"]
    script.run.close_emulator_after_finish = False
    await script.commit()
    await config_manager.flush()
    restored = MaaConfig.build(file=path)
    await restored.activate()
    assert restored.run.close_emulator_after_finish is False
    assert restored.run.task_transition_method == "ExitGame"
    locales = Path(auto_proxy.__file__).parents[1] / "i18n"
    for path in locales.glob("*.json"):
        messages = json.loads(path.read_text("utf-8"))
        prefix = "plugins.maa_adapter.script.config.run.close_emulator_after_finish."
        assert messages[prefix + "label"] and messages[prefix + "tip"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "transition, keep, outcome, accounts, skipped, expected",
    [
        ("NoAction", True, "success", 1, (), ["open"]),
        ("ExitGame", True, "success", 1, (), ["open"]),
        ("ExitEmulator", True, "success", 1, (), ["open"]),
        ("NoAction", False, "success", 1, (), ["open", "close"]),
        ("ExitGame", False, "success", 1, (), ["open", "close"]),
        ("ExitEmulator", False, "success", 1, (), ["open", "close"]),
        ("NoAction", True, "success", 2, (), ["open", "open"]),
        ("ExitGame", True, "success", 2, (), ["open", "open"]),
        ("ExitEmulator", True, "success", 2, (), ["open", "close", "open"]),
        ("ExitEmulator", True, "success", 3, ("middle",), ["open", "close", "open"]),
        ("ExitEmulator", True, "success", 3, ("middle", "last"), ["open"]),
        ("NoAction", True, "error", 1, (), ["open", "close"]),
        ("ExitGame", True, "error", 1, (), ["open", "close"]),
        ("ExitEmulator", True, "error", 1, (), ["open", "close"]),
        ("NoAction", True, "cancelled", 1, (), ["open", "close"]),
        ("ExitGame", True, "cancelled", 1, (), ["open", "close"]),
        ("ExitEmulator", True, "cancelled", 1, (), ["open", "close"]),
        ("ExitEmulator", True, "timeout", 1, (), ["open", "close"]),
        ("ExitEmulator", True, "restore-error", 1, (), ["open", "close"]),
        ("ExitEmulator", True, "retry", 1, (), ["open", "close", "open"]),
        (
            "ExitEmulator",
            True,
            "partial-failure",
            2,
            (),
            ["open", "close", "open", "close"],
        ),
        ("ExitEmulator", True, "close-error", 2, (), ["open", "close-failed", "open"]),
        ("ExitEmulator", True, "quota", 3, ("middle", "last"), ["open"]),
    ],
)
async def test_managed_finish_emulator_policy(
    runtime, monkeypatch, transition, keep, outcome, accounts, skipped, expected
):
    runtime.script.run.close_emulator_after_finish = not keep
    runtime.script.run.task_transition_method = transition
    runtime.script.run.run_times_limit = 2 if outcome == "retry" else 1
    runtime.script.run.if_check_game_update = False
    runtime.script.run.failure_replay_enabled = False
    runtime.script.run.hard_time_limit = 2
    await runtime.script.commit()

    game = Config.GameConfig[runtime.script.game.game_id]
    device = runtime.script.game.device_id
    control = game._control
    if accounts > 1:
        # MAA's current account schema hides device bindings; even an older
        # stored per-account selection must use the actual script-bound device.
        other = game.devices.add(EmulatorDeviceEntry, payload={"info": {"index": "1"}})
        await game.devices.commit()
        for name in ("middle", "last")[: accounts - 1]:
            runtime.script.users.add(
                type(runtime.user),
                payload={
                    "game": {"game_id": str(game.uid), "device_id": str(other)},
                    "info": {
                        "name": name,
                        "mode": "native",
                        "enabled": True,
                        "if_quick_config": False,
                    },
                },
            )
        await runtime.script.users.commit()

    if outcome == "quota":
        for _, user in runtime.script.users.items():
            if user.info.name in skipped:
                user.data.proxy_times = 1
                user.data.last_proxy_date = manager.game_now(user.info.server)
                await user.commit()
        runtime.script.run.proxy_times_limit = 1
        await runtime.script.commit()

    async def maintenance(self, config):
        return (
            SimpleNamespace(reason="fixture maintenance")
            if outcome != "quota" and config.info.name in skipped
            else None
        )

    monkeypatch.setattr(manager.MaaManager, "_maintenance_window", maintenance)
    actions = []
    lifecycle = []
    online = False

    async def opened(uid, package):
        nonlocal online
        assert uid == device
        actions.append("open")
        online = True
        return SimpleNamespace(adb_address="127.0.0.1:5555")

    async def closed(uid):
        nonlocal online
        assert uid == device
        if outcome == "close-error" and "close-failed" not in actions:
            actions.append("close-failed")
            raise RuntimeError("fixture emulator close rejected")
        actions.append("close")
        online = False

    async def subscribe(uid, expect):
        lifecycle.append(("subscribe", uid))

    async def release(uid):
        lifecycle.append(("release", uid))

    runtime.emulator.open.side_effect = opened
    runtime.emulator.close.side_effect = closed
    monkeypatch.setattr(control, "_on_device_subscribed", subscribe)
    monkeypatch.setattr(control, "_on_device_unsubscribed", release)

    stopped = []
    managed_post_actions = []
    original_gui = json.loads(runtime.original["gui.new.json"])
    assert original_gui["Configurations"]["Default"]["Gui"]["PostActions"] == "None"

    class Process(runtime.process):
        async def open_process(self, executable, *args, **kwargs):
            gui = json.loads(
                (runtime.install / "config" / "gui.new.json").read_text("utf-8")
            )
            managed_post_actions.append(
                gui["Configurations"]["Default"]["Gui"]["PostActions"]
            )
            await super().open_process(executable, *args, **kwargs)

        async def is_running(self):
            return True

        async def kill(self):
            if runtime.started.is_set():
                stopped.append(len(runtime.opened))
            await super().kill()

    monkeypatch.setattr(auto_proxy, "ProcessManager", Process)
    deadline = None

    if outcome == "timeout":
        # Keep the production asyncio.Timeout contract; shorten only its
        # deadline after the real worker reaches the external log boundary.
        class ControlledTimeout:
            def __getattr__(self, name):
                return getattr(asyncio, name)

            def timeout(self, delay):
                nonlocal deadline
                created = asyncio.timeout(delay)
                if delay == 120:
                    deadline = created
                return created

        monkeypatch.setattr(auto_proxy, "asyncio", ControlledTimeout())

    restore_failed = []
    if outcome == "restore-error":
        # The same restoration function is also called during prepare. Fail
        # only the final write/read boundary after an actual completed run.
        load = manager.load_deferred_update

        def fail_final_restore(*args, **kwargs):
            if runtime.started.is_set():
                restore_failed.append(True)
                raise RuntimeError("fixture update restore failure")
            return load(*args, **kwargs)

        monkeypatch.setattr(manager, "load_deferred_update", fail_final_restore)

    class Monitor:
        def __init__(self, interval, fmt, callback, **kwargs):
            self.callback = callback

        async def start_monitor_file(self, *args, **kwargs):
            runtime.started.set()
            if outcome in {"cancelled", "timeout"}:
                line = "正在执行任务"
            elif outcome == "error" or (
                outcome in {"retry", "partial-failure"} and len(runtime.opened) == 1
            ):
                line = "未选择任务"
            else:
                line = "任务已全部完成！"
            await self.callback([line], datetime.now().astimezone())
            if outcome == "timeout":
                assert deadline is not None
                deadline.reschedule(asyncio.get_running_loop().time() + 0.05)

        async def stop(self):
            pass

    monkeypatch.setattr(auto_proxy, "LogMonitor", Monitor)
    if outcome == "quota":
        queues = Config.QueueConfig
        uid = queues.add(QueueConfig)
        await queues.commit()
        queues[uid].QueueItem.add(
            QueueItem, payload={"Info": {"ScriptId": str(runtime.sid)}}
        )
        await queues[uid].QueueItem.commit()
        task_id = await runtime.manager.start(
            TaskMode.AUTO_PROXY, {0: {"uid": str(uid)}}
        )
        execution = runtime.manager.task_handler[task_id]
    else:
        execution = await dispatch(runtime, TaskMode.AUTO_PROXY)
    if outcome == "cancelled":
        await asyncio.wait_for(runtime.started.wait(), timeout=10)
        await execution.stop()
    await asyncio.wait_for(execution.accomplish.wait(), timeout=15)
    expected_status = {
        "success": "success",
        "error": "error",
        "cancelled": "cancelled",
        "timeout": "error",
        "restore-error": "error",
        "retry": "success",
        "quota": "success",
        "partial-failure": "error",
        "close-error": "success",
    }[outcome]
    assert execution.task_info.info.status == expected_status, [
        (
            script.info.status,
            script.current.log,
            [(u.info.status, u.info.result) for u in script.users.values()],
        )
        for script in execution.task_info.scripts.values()
    ]
    assert actions == expected
    assert online is (expected[-1] == "open")
    assert stopped  # retaining the emulator does not retain MAA.
    expected_action = 8 if transition == "NoAction" else 9
    assert managed_post_actions == [expected_action] * len(runtime.opened)
    assert lifecycle == [("subscribe", device), ("release", device)]
    assert not control._subs
    assert not runtime.script.is_locked
    assert not runtime.user.is_locked
    assert all(not u.is_locked for _, u in runtime.script.users.items())
    assert {
        name: (runtime.install / "config" / name).read_bytes()
        for name in runtime.original
    } == runtime.original
    if outcome == "retry":
        assert runtime.user.data.proxy_times == 1
    if outcome == "partial-failure":
        assert {
            u.status
            for s in execution.task_info.scripts.values()
            for u in s.users.values()
        } == {"异常", "完成"}
    if outcome == "quota":
        assert sorted(
            u.status
            for s in execution.task_info.scripts.values()
            for u in s.users.values()
        ) == sorted(["完成", "跳过", "跳过"])
    if outcome == "restore-error":
        assert restore_failed == [True]
