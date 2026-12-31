"""真实配置、运行树和调度入口；仅替换 MAA 进程与模拟器边界。"""

import asyncio
import json
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app.core import Config
from app.models.config.plugin_emulator import EmulatorDeviceEntry
from app.models.task import TaskMode
from maa_runtime import dispatch
from maa_runtime import runtime as runtime

from maa_adapter.native.diagnostics import (
    attach_runtime_config,
    runtime_config_snapshot,
)
from maa_adapter.native.task_templates import MAA_GREEN_TICKET_STORE_TASK


def test_run_snapshot_excludes_accounts_credentials_and_unrelated_profiles():
    task = {
        "TaskType": "Fight",
        "IsEnable": True,
        "TimesLimit": 3,
        "StagePlan": ["1-7", "CE-6", "secret/file.json"],
        "Name": "secret task",
    }
    active = {
        "Gui": {
            "ConnectSettings": {
                "AutoDetect": False,
                "Address": "secret host",
                "AdbPath": "secret path",
            },
            "RemoteControl": {"RemoteControlUserIdentity": "secret user"},
            "ExternalNotification": {"Configs": ["secret webhook"]},
        },
        "TaskQueue": [{"TaskType": "StartUp", "AccountName": "secret login"}, task],
    }
    config = {
        "Configurations": {"Default": active, "secret name": {"TaskQueue": []}},
        "Update": {"MirrorChyanCdk": "secret cdk", "CheckOnStartup": "secret text"},
    }
    snapshot = runtime_config_snapshot(config)
    task["TimesLimit"] = 7
    assert b"secret" not in snapshot
    saved = json.loads(snapshot)["Configurations"]["Default"]
    assert saved["Gui"]["ConnectSettings"] == {"AutoDetect": False}
    assert saved["TaskQueue"][1] == {
        "TaskType": "Fight",
        "IsEnable": True,
        "TimesLimit": 3,
        "StagePlan": ["1-7", "CE-6", "***"],
    }


def test_effective_parameters_exclude_secrets_without_changing_baseline():
    active = {
        "Gui": {
            "ConnectSettings": {"Address": "private-device"},
            "ExternalNotification": {
                "Qmsg": {"Key": "private-key"},
                "Webhook": {"Headers": {"X-Custom": "private-header"}},
            },
        },
        "TaskQueue": [
            {
                "TaskType": "Infrast",
                "PlanSelect": 2,
                "DormThreshold": 35,
                "UsesOfDrones": "Money",
                "Filename": "private-plan",
                "RoomList": [
                    {"Room": 1, "IsEnabled": True, "GitHubTOKEN": "private-token"}
                ],
            },
            {
                "TaskType": "Recruit",
                "Level4Time": 540,
                "RefreshLevel3": False,
                "Level3PreferTags": ["先锋干员", "近战位"],
            },
            {
                "TaskType": "Mall",
                "Shopping": True,
                "CreditFightFormation": 3,
                "FirstList": "招聘许可;龙门币",
                "BlackList": "家具零件",
                "AccountId": 123456,
            },
        ],
    }
    config = {
        "Configurations": {"Default": active, "private-other": {}},
        "Update": {"mirrorchyanCDK": "private-cdk"},
    }
    original = json.dumps(config)
    snapshot = runtime_config_snapshot(config)
    assert json.dumps(config) == original
    assert b"private" not in snapshot
    infra, recruit, mall = json.loads(snapshot)["Configurations"]["Default"][
        "TaskQueue"
    ]
    assert (infra["PlanSelect"], infra["DormThreshold"], infra["UsesOfDrones"]) == (
        2,
        35,
        "Money",
    )
    assert infra["RoomList"] == [{"Room": 1, "IsEnabled": True}]
    assert recruit["Level4Time"] == 540 and recruit["RefreshLevel3"] is False
    assert recruit["Level3PreferTags"] == ["先锋干员", "近战位"]
    assert mall["Shopping"] is True and mall["CreditFightFormation"] == 3
    assert mall["FirstList"] == "招聘许可;龙门币" and mall["BlackList"] == "家具零件"
    assert "AccountId" not in mall


def test_snapshot_identifies_builtin_tasks_without_exposing_custom_names():
    active = {
        "Gui": {},
        "TaskQueue": [
            {"TaskType": "OperProgress", "Name": "secret operator"},
            {"TaskType": "UserDataUpdate"},
            MAA_GREEN_TICKET_STORE_TASK,
            {**MAA_GREEN_TICKET_STORE_TASK, "CustomTaskName": "secret/path.json"},
            {"TaskType": "secret task"},
        ],
    }
    snapshot = runtime_config_snapshot({"Configurations": {"Default": active}})
    assert b"secret" not in snapshot
    tasks = json.loads(snapshot)["Configurations"]["Default"]["TaskQueue"]
    assert [task["TaskType"] for task in tasks] == [
        "OperProgress",
        "UserDataUpdate",
        "Custom",
        "***",
        "***",
    ]
    assert tasks[2]["CustomTaskName"] == "GreenTicket@Store@Begin"
    assert "CustomTaskName" not in tasks[3]


def test_diagnostic_io_failure_still_allows_history(monkeypatch):
    from app.models.schema import HistoryWrite

    def unavailable(**_):
        raise OSError("临时目录不可写")

    monkeypatch.setattr(
        "maa_adapter.native.diagnostics.TemporaryDirectory", unavailable
    )
    record = HistoryWrite(
        time=datetime.now().astimezone(),
        username="user",
        script_name="MAA",
        status="error",
        message="失败",
        logs="original log",
    )
    with ExitStack() as files:
        attach_runtime_config(
            files, record, {"Configurations": {"Default": {"Gui": {}}}}
        )
        assert record.logs == "original log" and not record.attachments


@pytest.mark.asyncio
async def test_account_configuration_directory_follows_maa_source(runtime):
    user, script = runtime.user, runtime.script
    assert Path(user.info.config_path) == runtime.install / "config"

    script.info.path = None
    await script.commit()
    assert user.info.config_path == ""

    user.info.mode = "shared"
    await user.commit()
    assert Path(user.info.config_path) == (
        Config.data_path / str(script.uid) / "Default" / "ConfigFile"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("scenario", ["matched", "old", "candidate", "other_failure"])
async def test_annihilation_without_auto_deploy_still_counts_routine(
    runtime, monkeypatch, scenario
):
    from app.core import Notify

    from maa_adapter.tasks import auto_proxy

    runtime.user.info.if_quick_config = True
    for task, field in auto_proxy.MAA_TASK_ENABLED_FIELDS.items():
        setattr(runtime.user.task, field, task == "StartUp")
    runtime.user.task.if_green_ticket_store = False
    runtime.user.task.annihilation = "Annihilation"
    runtime.user.task.annihilation_start_weekday = "Monday"
    runtime.script.run.run_times_limit = 1
    runtime.script.run.if_check_game_update = False
    await runtime.user.commit()
    await runtime.script.commit()
    debug = runtime.install / "debug"
    debug.mkdir()
    asst_log = debug / "asst.log"
    callback = {
        "subtask": "ProcessTask",
        "taskchain": "Fight",
        "details": {"task": "Annihilation@UnableToAgent2"},
    }
    line = f"Assistant::append_callback | SubTaskStart {json.dumps(callback)}\n"
    if scenario == "old":
        asst_log.write_text(line, encoding="utf-8")

    class Monitor:
        def __init__(self, interval, fmt, callback, **kwargs):
            self.callback = callback

        async def start_monitor_file(self, *args, **kwargs):
            if len(runtime.opened) == 1:
                if scenario != "old":
                    with asst_log.open("a", encoding="utf-8") as log:
                        log.write(
                            'ProcessTask to_be_recognized: ["Annihilation@UnableToAgent2"]\n'
                            if scenario == "candidate"
                            else line
                        )
                logs = ["完成任务: 开始唤醒\n", "任务出错: 理智作战\n"]
                if scenario == "other_failure":
                    logs.append("任务出错: 基建换班\n")
                logs.append("任务已完成，但出现错误！\n")
            else:
                logs = ["完成任务: 开始唤醒\n", "任务已全部完成！\n"]
            await self.callback(logs, datetime.now().astimezone())

        async def stop(self):
            pass

    monkeypatch.setattr(auto_proxy, "LogMonitor", Monitor)
    execution = await dispatch(runtime, TaskMode.AUTO_PROXY)
    await asyncio.wait_for(execution.accomplish.wait(), timeout=10)

    skipped = scenario == "matched"
    assert execution.error is None
    assert len(runtime.opened) == 2
    assert runtime.user.data.proxy_times == int(skipped)
    current_week = auto_proxy._current_week_marker(
        auto_proxy.game_now(runtime.user.info.server)
    )
    assert (runtime.user.data.annihilation_completed_week == current_week) == skipped
    messages = [call.args[0].message for call in Notify.send_notice.await_args_list]
    assert any("未解锁代理指挥" in message for message in messages) == skipped
    if skipped:
        second = await dispatch(runtime, TaskMode.AUTO_PROXY)
        await asyncio.wait_for(second.accomplish.wait(), timeout=10)
        assert second.error is None
        assert len(runtime.opened) == 3
        assert runtime.user.data.proxy_times == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", [TaskMode.SCRIPT_CONFIG, TaskMode.SCRIPT_VIEW])
@pytest.mark.parametrize("account", [True, False])
async def test_session_uses_real_dispatch_and_preserves_native_config(
    runtime, mode, account, monkeypatch
):
    """验证配置与查看会话经过真实 L2 至 L4 调度，并在结束后保留原安装的原生配置。"""
    runtime.user.info.enabled = False
    runtime.user.info.remained_day = 0
    await runtime.user.commit()
    shared = Config.data_path / str(runtime.sid) / "Default" / "ConfigFile"
    shared.mkdir(parents=True, exist_ok=True)
    (shared / "origin.txt").write_text("shared", encoding="utf-8")
    marker = runtime.install / "config" / "origin.txt"
    open_process = runtime.process.open_process

    async def check_source(process, *args, **kwargs):
        if account:
            assert not marker.exists()
        else:
            assert marker.read_text("utf-8") == "shared"
        await open_process(process, *args, **kwargs)

    monkeypatch.setattr(runtime.process, "open_process", check_source)
    execution = await dispatch(runtime, mode, account=account)
    await asyncio.wait_for(execution.accomplish.wait(), timeout=10)
    assert execution.error is None
    assert execution.task_info.info.status == "success", [
        (x.info.status, x.current.log) for x in execution.task_info.scripts.values()
    ]
    runtime.emulator.open.assert_not_awaited()
    runtime.emulator.close.assert_not_awaited()
    assert len(runtime.opened) == 1
    assert not marker.exists()
    assert not runtime.script.is_locked
    assert not runtime.user.is_locked
    assert {
        name: (runtime.install / "config" / name).read_bytes()
        for name in runtime.original
    } == runtime.original


@pytest.mark.asyncio
async def test_auto_proxy_requires_host_emulator(runtime):
    runtime.script.game.game_id = "-"
    await runtime.script.commit()
    execution = await dispatch(runtime, TaskMode.AUTO_PROXY)
    await asyncio.wait_for(execution.accomplish.wait(), timeout=10)
    assert execution.task_info.info.status == "error"
    runtime.emulator.open.assert_not_awaited()
    assert not runtime.opened


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "outcome, check_game_update, transition, failure_replay_enabled",
    [
        ("success", False, "ExitEmulator", True),
        ("error", False, "ExitEmulator", True),
        ("error", False, "ExitEmulator", False),
        ("cancelled", False, "ExitEmulator", True),
        ("success", True, "NoAction", True),
        ("success", True, "ExitGame", True),
    ],
)
async def test_auto_proxy_through_real_dispatch(
    runtime, monkeypatch, outcome, check_game_update, transition, failure_replay_enabled
):
    """使用受控日志驱动自动代理成功、异常或取消结果，验证真实调度及原生配置恢复。"""
    from app.core import Publisher
    from app.core.ws import protocol
    from app.models.emulator import DeviceStatus
    from app.utils.common.game_update import GameUpdateResult

    import maa_adapter.tasks.auto_proxy as auto_module
    import maa_adapter.tasks.manager as manager_module

    replay = AsyncMock(
        return_value=SimpleNamespace(
            path=runtime.install / "example.mp4", archive_mode="copy"
        )
    )
    lookup = auto_module.Plugin.services.get
    monkeypatch.setattr(
        auto_module.Plugin.services,
        "get",
        lambda name, *args: (
            replay if name == "obs.save_replay" else lookup(name, *args)
        ),
    )

    screenshot = runtime.install / "failure.png"
    if outcome == "error":
        monkeypatch.setattr(
            auto_module.AutoProxyTask,
            "_capture_failure_shot",
            AsyncMock(return_value=screenshot),
        )
        monkeypatch.setattr(
            auto_module, "prepare_screenshot_images", AsyncMock(return_value=[])
        )

    diagnostics = []

    async def record_history(record):
        for file in record.attachments:
            if file.role == "effective_config":
                diagnostics.append((file.path, json.loads(file.path.read_bytes())))

    runtime.record_history.side_effect = record_history
    startup_logs = []
    maa_start_logs = []
    monitor_ready_logs = []
    assert runtime.script.run.failure_replay_enabled is False
    runtime.script.run.failure_replay_enabled = failure_replay_enabled
    runtime.script.run.if_check_game_update = check_game_update
    runtime.script.run.task_transition_method = transition
    count = 1
    if outcome == "success":
        # 第二个旧账号曾独立选择其他实例，三种切换方式都必须使用托管实例。
        game = Config.GameConfig[runtime.script.game.game_id]
        other = game.devices.add(EmulatorDeviceEntry, payload={"info": {"index": "1"}})
        await game.devices.commit()
        runtime.script.users.add(
            type(runtime.user),
            payload={
                "game": {"game_id": str(game.uid), "device_id": str(other)},
                "info": {
                    "name": "second",
                    "mode": "native",
                    "enabled": True,
                    "if_quick_config": False,
                },
            },
        )
        await runtime.script.users.commit()
        count = 2
    runtime.emulator.getStatus = AsyncMock(return_value=DeviceStatus.OFFLINE)
    monkeypatch.setattr(
        manager_module,
        "ensure_game_updated",
        AsyncMock(
            return_value=GameUpdateResult(status="UpToDate", message="Game up to date")
        ),
    )

    async def open_emulator(*args, **kwargs):
        """在模拟器启动边界保存当前可见日志，核对启动提示已先于设备等待推送。"""
        snapshot = runtime.manager.get_runtime_snapshot().tasks[0]
        pushed = [
            call.kwargs["data"].log
            for call in Publisher.send.await_args_list
            if call.kwargs["type"] == protocol.TASK_LOG_UPDATED
        ]
        startup_logs.append((snapshot.log, pushed[-1] if pushed else None))
        await asyncio.sleep(0)
        startup_logs.append(
            (
                runtime.manager.get_runtime_snapshot().tasks[0].log,
                pushed[-1] if pushed else None,
            )
        )
        return SimpleNamespace(adb_address="127.0.0.1:5555")

    runtime.emulator.open.side_effect = open_emulator

    replay_at_stop = []

    class Process(runtime.process):
        async def kill(self):
            # set_maa 在启动前也会清理残留进程，只检查本次启动后的停止。
            if runtime.started.is_set():
                replay_at_stop.append(replay.await_count)
            await super().kill()

        async def open_process(self, executable, *args, **kwargs):
            """记录 MAA 启动入口的正文，确认模拟器提示保留到真正启动 MAA。"""
            maa_start_logs.append(runtime.manager.get_runtime_snapshot().tasks[0].log)
            # 模拟 MAA 启动后自行改写磁盘文件，导出仍应是下发当时的配置。
            if outcome == "error":
                (runtime.install / "config" / "gui.new.json").write_bytes(b"{}")
            await super().open_process(executable, *args, **kwargs)

        async def is_running(self):
            """报告模拟 MAA 进程正在运行，允许自动代理进入日志观察流程。"""
            return True

    monkeypatch.setattr(auto_module, "ProcessManager", Process)

    class Monitor:
        def __init__(self, interval, fmt, callback, **kwargs):
            """保存来源日志回调，供测试注入本次运行结果。"""
            self.callback = callback

        async def start_monitor_file(self, *args, **kwargs):
            """标记自动代理已启动，并向实际日志回调注入当前场景的 MAA 输出。"""
            runtime.started.set()
            monitor_ready_logs.append(
                runtime.manager.get_runtime_snapshot().tasks[0].log
            )
            line = {
                "success": "任务已全部完成！",
                "error": "未选择任务",
                "cancelled": "正在执行任务",
            }[outcome]
            await self.callback([line], datetime.now().astimezone())

        async def stop(self):
            """提供测试日志观察器的空停止入口，保持正常收尾协议。"""

    monkeypatch.setattr(auto_module, "LogMonitor", Monitor)
    runtime.script.run.run_times_limit = 1
    await runtime.script.commit()
    execution = await dispatch(runtime, TaskMode.AUTO_PROXY)
    if outcome == "cancelled":
        await asyncio.wait_for(runtime.started.wait(), timeout=10)
        await execution.stop()
    await asyncio.wait_for(execution.accomplish.wait(), timeout=10)
    assert execution.error is None
    assert execution.task_info.info.status == outcome, [
        (
            x.info.status,
            x.current.log,
            [(u.info.status, u.info.result) for u in x.users.values()],
        )
        for x in execution.task_info.scripts.values()
    ]
    starts = count + int(check_game_update)
    assert runtime.emulator.open.await_count == starts
    assert {call.args[0] for call in runtime.emulator.open.await_args_list} == {
        runtime.script.game.device_id
    }
    assert startup_logs == [("正在启动模拟器\n", "正在启动模拟器\n")] * (2 * starts)
    assert maa_start_logs == ["正在启动模拟器\n"] * count
    assert monitor_ready_logs == [""] * count
    native_log = {
        "success": "任务已全部完成！",
        "error": "未选择任务",
        "cancelled": "正在执行任务",
    }[outcome]
    assert any(
        call.kwargs["type"] == protocol.TASK_LOG_UPDATED
        and call.kwargs["data"].log == native_log
        for call in Publisher.send.await_args_list
    )
    assert runtime.emulator.close.await_count == (
        count if transition == "ExitEmulator" else 1
    )
    assert not runtime.script.is_locked
    assert not runtime.user.is_locked
    assert runtime.user.data.proxy_times == (1 if outcome == "success" else 0)
    assert runtime.record_history.await_count == count
    if outcome == "error":
        image, diagnostic, *videos = runtime.record_history.await_args.args[
            0
        ].attachments
        assert (diagnostic.kind, diagnostic.display_name) == (
            "diagnostic",
            "gui.new.json",
        )
        [(source, snapshot)] = diagnostics
        assert not source.exists()
        gui = snapshot["Configurations"]["Default"]["Gui"]
        assert gui["StartUpSettings"]["RunDirectly"] is True
        assert gui["RuntimeSettings"]["StartGame"] is True
        assert (image.role, image.path, image.archive_mode) == (
            "failure_screenshot",
            screenshot,
            "copy",
        )
        if failure_replay_enabled:
            replay.assert_awaited_once_with()
            assert replay_at_stop[0] == 1
            (video,) = videos
            assert (video.kind, video.role, video.path, video.archive_mode) == (
                "video",
                "failure_replay",
                replay.return_value.path,
                "copy",
            )
        else:
            replay.assert_not_awaited()
            assert not videos
    else:
        replay.assert_not_awaited()
        assert len(diagnostics) == (count if outcome == "success" else 0)
        assert all(not source.exists() for source, _ in diagnostics)
    assert all(
        call.args[0].status == outcome
        for call in runtime.record_history.await_args_list
    )
    assert {
        name: (runtime.install / "config" / name).read_bytes()
        for name in runtime.original
    } == runtime.original


@pytest.mark.asyncio
async def test_maintenance_skips_without_opening_device(runtime, monkeypatch):
    """验证处于维护时段的账号直接跳过，不打开模拟器且任务结束后释放配置锁。"""
    from app.core import GameMaintenance

    monkeypatch.setattr(
        GameMaintenance,
        "get_active",
        AsyncMock(return_value=SimpleNamespace(reason="维护中")),
    )
    execution = await dispatch(runtime, TaskMode.AUTO_PROXY)
    await asyncio.wait_for(execution.accomplish.wait(), timeout=10)
    assert execution.task_info.info.status == "success"
    script = next(iter(execution.task_info.scripts.values()))
    assert script.info.status == "跳过"
    assert next(iter(script.users.values())).info.status == "跳过"
    runtime.emulator.open.assert_not_awaited()
    assert not runtime.script.is_locked


@pytest.mark.asyncio
async def test_migrated_maa_keeps_native_notification_policy(runtime):
    """统一后的 notify 分组直接控制用户统计通知。"""
    from app.core.notify.manager import NotificationManager

    runtime.user.notify.enabled = True
    runtime.user.notify.if_send_statistic = True
    await runtime.user.commit()
    assert runtime.user.notify.enabled
    notify = NotificationManager()
    assert len(notify.user_statistic_targets(runtime.user)) == 1
    runtime.user.notify.enabled = False
    await runtime.user.commit()
    assert notify.user_statistic_targets(runtime.user) == []


@pytest.mark.asyncio
async def test_optional_replay_faults_do_not_replace_task_result(monkeypatch):
    import maa_adapter.tasks.auto_proxy as auto

    monkeypatch.setattr(auto.Plugin.services, "get", lambda name: None)
    assert await auto._failure_replay() is None
    save = AsyncMock(
        side_effect=[TimeoutError(), RuntimeError("disabled"), asyncio.CancelledError()]
    )
    monkeypatch.setattr(auto.Plugin.services, "get", lambda name: save)
    assert await auto._failure_replay() is None
    assert await auto._failure_replay() is None
    with pytest.raises(asyncio.CancelledError):
        await auto._failure_replay()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("scenario", "native_log", "expected_status", "expected_attempts", "managed"),
    [
        pytest.param(
            "child-warning",
            "任务出错: 访问好友\n完成任务: 信用收支\n完成任务: 领取奖励\n任务已全部完成！",
            "success",
            1,
            False,
            id="native-child-warning",
        ),
        pytest.param(
            "child-warning",
            "完成任务: 开始唤醒\n任务出错: 访问好友\n完成任务: 信用收支\n完成任务: 领取奖励\n任务已全部完成！",
            "success",
            1,
            True,
            id="managed-child-warning",
        ),
        pytest.param(
            "native-failure",
            "任务出错: 领取奖励\n任务已结束，以下任务出现错误: 领取奖励",
            "error",
            1,
            False,
            id="native-failure",
        ),
        pytest.param(
            "managed-unfinished",
            "完成任务: 开始唤醒\n完成任务: 信用收支\n任务已全部完成！",
            "error",
            2,
            True,
            id="managed-unfinished",
        ),
        pytest.param(
            "connection-failure",
            "未检测到任何模拟器",
            "error",
            2,
            False,
            id="connection-failure",
        ),
    ],
)
async def test_native_result_precedes_child_warnings(
    runtime,
    monkeypatch,
    scenario,
    native_log,
    expected_status,
    expected_attempts,
    managed,
):
    """CNB #300: native success may follow a child warning; keep actual failures."""
    from app.core import Notify

    from maa_adapter.tasks import auto_proxy

    # Same controlled stage-service boundary as test_series_dispatch.
    monkeypatch.setattr(
        auto_proxy.stage_service, "get_stage_info", AsyncMock(return_value={})
    )
    monkeypatch.setattr(
        auto_proxy.stage_service, "get_stage", AsyncMock(return_value="{}")
    )
    runtime.script.run.run_times_limit = 2
    runtime.script.run.if_check_game_update = False
    runtime.script.run.failure_replay_enabled = True
    runtime.script.run.task_transition_method = "ExitEmulator"
    if managed:
        # A real managed shared configuration with three explicitly enabled tasks.
        shared = Config.data_path / str(runtime.sid) / "Default" / "ConfigFile"
        shared.mkdir(parents=True, exist_ok=True)
        for name, contents in runtime.original.items():
            (shared / name).write_bytes(contents)
        runtime.user.info.mode = "shared"
        runtime.user.info.if_quick_config = True
        for task, field in auto_proxy.MAA_TASK_ENABLED_FIELDS.items():
            setattr(runtime.user.task, field, task in {"StartUp", "Mall", "Award"})
        runtime.user.task.if_green_ticket_store = False
        runtime.user.task.annihilation = "Close"
        await runtime.user.commit()
    await runtime.script.commit()

    replay = AsyncMock(
        return_value=SimpleNamespace(
            path=runtime.install / "failure.mp4", archive_mode="copy"
        )
    )
    lookup = auto_proxy.Plugin.services.get
    monkeypatch.setattr(
        auto_proxy.Plugin.services,
        "get",
        lambda name, *args: (
            replay if name == "obs.save_replay" else lookup(name, *args)
        ),
    )
    monkeypatch.setattr(
        auto_proxy.AutoProxyTask,
        "_capture_failure_shot",
        AsyncMock(return_value=runtime.install / "failure.png"),
    )
    monkeypatch.setattr(
        auto_proxy,
        "prepare_screenshot_images",
        AsyncMock(return_value=[]),
    )

    class Process(runtime.process):
        async def is_running(self):
            return True

    class Monitor:
        def __init__(self, interval, fmt, callback, **kwargs):
            self.callback = callback

        async def start_monitor_file(self, *args, **kwargs):
            # LogMonitor callbacks carry the accumulated current-attempt log.
            content = []
            for line in native_log.splitlines(keepends=True):
                content.append(line)
                await self.callback(list(content), datetime.now().astimezone())
            runtime.started.set()

        async def stop(self):
            pass

    monkeypatch.setattr(auto_proxy, "ProcessManager", Process)
    monkeypatch.setattr(auto_proxy, "LogMonitor", Monitor)

    execution = await dispatch(runtime, TaskMode.AUTO_PROXY)
    await asyncio.wait_for(execution.accomplish.wait(), timeout=20)
    assert execution.error is None
    script = next(iter(execution.task_info.scripts.values()))
    user = next(iter(script.users.values()))
    notices = [
        call.args[0]
        for call in Notify.send_notice.await_args_list
        if "出现异常" in call.args[0].title
    ]
    history = [call.args[0] for call in runtime.record_history.await_args_list]
    assert (
        execution.task_info.info.status,
        len(runtime.opened),
        runtime.emulator.open.await_count,
        len(notices),
        replay.await_count,
        runtime.user.data.proxy_times,
    ) == (
        expected_status,
        expected_attempts,
        expected_attempts,
        0 if expected_status == "success" else expected_attempts,
        0 if expected_status == "success" else 1,
        int(expected_status == "success"),
    ), (scenario, user.result, [(r.status, r.message) for r in history])
    assert len(history) == expected_attempts
    assert all(item.status == expected_status for item in history)
    if expected_status == "error":
        assert any(item.role == "failure_replay" for item in history[-1].attachments)
        assert not any(
            item.role == "failure_replay"
            for record in history[:-1]
            for item in record.attachments
        )
    else:
        assert [item.role for item in history[0].attachments] == ["effective_config"]
    report = Notify.push_proxy_result.await_args.kwargs["report"]
    assert (report.completed_count, report.uncompleted_count) == (
        int(expected_status == "success"),
        int(expected_status == "error"),
    )
    assert not runtime.user.is_locked and not runtime.script.is_locked
    assert {
        name: (runtime.install / "config" / name).read_bytes()
        for name in runtime.original
    } == runtime.original
