"""通过真实调度守护 MAA 保存结果与每日代理额度，只隔离外部进程和日志。"""

import asyncio
from datetime import datetime, timedelta

import pytest
from app.models.config import QueueConfig, QueueItem
from app.models.task import TaskMode
from app.utils import constants, io
from maa_runtime import dispatch
from maa_runtime import runtime as runtime

from maa_adapter.tasks import auto_proxy, manager, session


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "retry_status",
    ["success", "cancelled", "error", "launch_error", "stop_during_replay"],
)
async def test_retry_waits_for_fresh_logs(runtime, monkeypatch, retry_status):
    """上一轮监控停止前的晚到日志不得让尚无输出的重试被判失败。"""
    from unittest.mock import AsyncMock

    shots = [runtime.install / f"attempt-{i}.jpg" for i in (1, 2)]
    # 两轮设置不同，收尾时不能把最后一次落盘的配置同时附给两条历史。
    configure = auto_proxy.AutoProxyTask._configure_maa_runtime
    rounds = iter((1, 2))
    snapshots = {}

    def configure_attempt(self, gui_new_set, **kwargs):
        configure(self, gui_new_set=gui_new_set, **kwargs)
        gui_new_set["Configurations"]["Default"]["Gui"]["PostActions"] = next(rounds)

    async def archive(record):
        for attachment in record.attachments:
            if attachment.role == "effective_config":
                payload = io.read_dict_file(attachment.path)
                snapshots[record.time] = payload["Configurations"]["Default"]["Gui"][
                    "PostActions"
                ]

    def check_failure(record, attempt):
        image, config = record.attachments
        assert image.path == shots[attempt - 1]
        assert config.role == "effective_config"
        assert snapshots[record.time] == attempt
        assert not config.path.exists()

    monkeypatch.setattr(
        auto_proxy.AutoProxyTask, "_configure_maa_runtime", configure_attempt
    )
    runtime.record_history.side_effect = archive
    take_shot = AsyncMock(side_effect=shots)
    monkeypatch.setattr(auto_proxy.AutoProxyTask, "_capture_failure_shot", take_shot)
    monkeypatch.setattr(
        auto_proxy, "prepare_screenshot_images", AsyncMock(return_value=[])
    )
    replay = AsyncMock(return_value=None)
    stop_during_replay = retry_status == "stop_during_replay"
    if stop_during_replay:
        # 等第二次失败截图采集完成后再停止，此时只剩回放还在等待。
        ready_to_stop = asyncio.Event()
        replay.side_effect = asyncio.Event().wait

        async def kill_process(*args, **kwargs):
            if replay.await_count:
                ready_to_stop.set()
            return True

        monkeypatch.setattr(auto_proxy.process, "kill_process", kill_process)
    lookup = auto_proxy.Plugin.services.get
    monkeypatch.setattr(
        auto_proxy.Plugin.services,
        "get",
        lambda name, *args: (
            replay if name == "obs.save_replay" else lookup(name, *args)
        ),
    )
    runtime.script.run.run_times_limit = 2
    runtime.script.run.failure_replay_enabled = True
    await runtime.script.commit()
    retry_started = asyncio.Event()
    monitors = []

    class Process(runtime.process):
        async def is_running(self):
            """在日志给出结果前保持进程运行。"""
            return True

    class Monitor:
        def __init__(self, interval, fmt, callback, **kwargs):
            """保存外部日志交付入口，模拟旧监控器停止前最后一批输出。"""
            self.callback = callback
            self.round = 0
            monitors.append(self)

        async def start_monitor_file(self, *args, **kwargs):
            """第一轮交付失败，第二轮不产生任何新日志。"""
            self.round += 1
            if self.round == 1:
                await self.callback(["未检测到任何模拟器"], datetime.now().astimezone())
            else:
                retry_started.set()

        async def stop(self):
            """回放分析结束与监控完全停止之间到达的旧日志批次。"""
            if self.round == 1:
                await self.callback(["未检测到任何模拟器"], datetime.now().astimezone())

    monkeypatch.setattr(auto_proxy, "ProcessManager", Process)
    monkeypatch.setattr(auto_proxy, "LogMonitor", Monitor)
    if retry_status == "launch_error":
        runtime.emulator.open.side_effect = [None, RuntimeError("emulator offline")]
    execution = await dispatch(runtime, TaskMode.AUTO_PROXY)
    try:
        if retry_status == "launch_error":
            await asyncio.wait_for(execution.accomplish.wait(), 10)
            first, retry = [
                call.args[0] for call in runtime.record_history.await_args_list
            ]
            assert retry.message == "模拟器启动失败"
            check_failure(first, 1)
            assert not any(a.role == "effective_config" for a in retry.attachments)
            replay.assert_not_awaited()
            return
        await asyncio.wait_for(retry_started.wait(), 10)
        await asyncio.sleep(0.05)
        assert not execution.accomplish.is_set()
        user = execution.task_info.script_list[0].user_list[0]
        assert list(user.logs.values())[-1].status != "MAA 未检测到任何模拟器"
        if retry_status == "cancelled":
            await execution.stop()
        else:
            line = (
                "任务已全部完成！"
                if retry_status == "success"
                else "未检测到任何模拟器"
            )
            await monitors[0].callback(
                ["理智: 5/180", line], datetime.now().astimezone()
            )
            if stop_during_replay:
                await asyncio.wait_for(ready_to_stop.wait(), 5)
                await asyncio.wait_for(execution.stop(), 5)
        await asyncio.wait_for(execution.accomplish.wait(), 5)
        if retry_status == "success":
            assert user.status == "完成"
        first, retry = [call.args[0] for call in runtime.record_history.await_args_list]
        expected = "error" if stop_during_replay else retry_status
        assert (first.status, retry.status) == ("error", expected)
        check_failure(first, 1)
        if expected == "error":
            check_failure(retry, 2)
            assert (
                "未检测到任何模拟器" in first.logs
                and "未检测到任何模拟器" in retry.logs
            )
            assert retry.data["sanity"].value == 5
            replay.assert_awaited_once_with()
        elif expected == "success":
            (config,) = retry.attachments
            assert config.role == "effective_config"
            assert snapshots[retry.time] == 2
            assert not config.path.exists()
            replay.assert_not_awaited()
        else:
            assert not retry.attachments
            replay.assert_not_awaited()
    finally:
        await execution.stop()


@pytest.mark.asyncio
@pytest.mark.parametrize("confirmed", [True, False])
async def test_native_config_save_survives_task_stop(runtime, monkeypatch, confirmed):
    """保存走停止入口时保留 GUI 已确认写盘的修改；未确认保存仍恢复任务前原件。"""
    config_file = runtime.install / "config/gui.new.json"

    class Process(runtime.process):
        opened = False

        async def open_process(self, *args, **kwargs):
            """记录启动并让 GUI 保持运行，直到测试通过真实停止入口请求保存。"""
            await super().open_process(*args, **kwargs)
            self.opened = True
            runtime.started.set()

        async def is_running(self):
            """向配置会话报告受控 GUI 的运行状态。"""
            return self.opened

        async def close(self):
            """模拟 GUI 关闭时写盘；另一场景保持未退出，验证超时不能被误认为保存成功。"""
            if self.opened:
                if not confirmed:
                    await asyncio.Event().wait()
                document = io.read_file(config_file)
                document["Gui"]["MinimizeOnStartup"] = True
                io.write_file(config_file, document)
                self.opened = False

    monkeypatch.setattr(session, "ProcessManager", Process)
    monkeypatch.setattr(session.MaaGuiSession, "GUI_CLOSE_TIMEOUT", 0.05)
    execution = await dispatch(runtime, TaskMode.SCRIPT_CONFIG, account=confirmed)
    await asyncio.wait_for(runtime.started.wait(), 5)
    await asyncio.wait_for(execution.stop(), 5)
    assert execution.task_info.info.status == "cancelled"
    if confirmed:
        assert io.read_file(config_file)["Gui"]["MinimizeOnStartup"] is True
    else:
        assert all(
            (runtime.install / "config" / name).read_bytes() == original
            for name, original in runtime.original.items()
        )
    assert not runtime.script.is_locked and not runtime.user.is_locked


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["limited", "new_day", "manual", "unlimited"])
async def test_daily_quota_is_checked_under_user_lock(runtime, monkeypatch, case):
    """队列遵守当日上限，跨游戏日重置并正常扣天；手动运行和无限次数配置允许继续代理。"""
    current = datetime.now(tz=constants.UTC4)
    runtime.script.run.proxy_times_limit = 0 if case == "unlimited" else 1
    runtime.script.run.run_times_limit = 1
    await runtime.script.commit()
    runtime.user.data.last_proxy_date = (
        current - timedelta(days=1) if case == "new_day" else current
    )
    runtime.user.data.proxy_times = 1
    runtime.user.info.remained_day = 10
    await runtime.user.commit()

    def game_now(server):
        """在读取游戏日期时确认真实调度已经持有账号锁，并提供确定的本轮日期。"""
        assert runtime.user.is_locked
        return current

    monkeypatch.setattr(manager, "game_now", game_now, raising=False)

    class Process(runtime.process):
        async def is_running(self):
            """让实际代理流程等待受控日志给出任务结果。"""
            return True

    class Monitor:
        def __init__(self, interval, fmt, callback, **kwargs):
            """保存真实 MAA 日志处理入口，稍后从日志边界交付成功结果。"""
            self.callback = callback

        async def start_monitor_file(self, *args, **kwargs):
            """提供与现有专项测试一致的 MAA 成功日志，保留真正的次数和剩余天数结算。"""
            await self.callback(["任务已全部完成！"], datetime.now().astimezone())

        async def stop(self):
            """完成受控日志源的关闭，保持代理收尾协议。"""

    monkeypatch.setattr(auto_proxy, "ProcessManager", Process)
    monkeypatch.setattr(auto_proxy, "LogMonitor", Monitor)
    if case == "manual":
        execution = await dispatch(runtime, TaskMode.AUTO_PROXY)
    else:
        queues = manager.Config.QueueConfig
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
    await asyncio.wait_for(execution.accomplish.wait(), 10)
    user = execution.task_info.script_list[0].user_list[0]
    assert execution.task_info.info.status == "success", user.result
    assert user.status == ("跳过" if case == "limited" else "完成")
    assert bool(runtime.opened) is (case != "limited")
    assert runtime.user.data.last_proxy_date.date() == current.date()
    assert runtime.user.data.proxy_times == (
        2 if case in {"manual", "unlimited"} else 1
    )
    assert runtime.user.info.remained_day == (9 if case == "new_day" else 10)
    assert not runtime.script.is_locked and not runtime.user.is_locked


@pytest.mark.asyncio
@pytest.mark.parametrize("inactive", ["disabled", "expired"])
async def test_inactive_shared_account_does_not_require_default_configuration(
    runtime, inactive, monkeypatch
):
    """原生账号仍可运行时，运行树里保留的禁用或到期共享账号不应触发全局配置拦截。"""
    from app.core import Notify

    from maa_adapter.config.user import MaaUserConfig

    class Monitor:
        def __init__(self, interval, fmt, callback, **kwargs):
            """记录真实日志入口，交付上游定义的完成日志。"""
            self.callback = callback

        async def start_monitor_file(self, *args, **kwargs):
            """让实际参与代理的账号正常完成，隔离外部日志源。"""
            await self.callback(["任务已全部完成！"], datetime.now().astimezone())

        async def stop(self):
            """结束受控日志源。"""

    monkeypatch.setattr(auto_proxy, "LogMonitor", Monitor)

    uid = runtime.script.users.add(
        MaaUserConfig,
        payload={
            "info": {
                "name": "inactive shared",
                "mode": "shared",
                "enabled": inactive != "disabled",
                "remained_day": 0 if inactive == "expired" else -1,
            }
        },
    )
    await runtime.script.users.commit()
    runtime.script.run.run_times_limit = 1
    await runtime.script.commit()
    task_id = await runtime.manager.start(
        TaskMode.AUTO_PROXY,
        {
            0: {
                "uid": "-",
                "children": {
                    0: {
                        "uid": str(runtime.sid),
                        "children": {
                            0: {"uid": str(runtime.user_id)},
                            1: {"uid": str(uid)},
                        },
                    }
                },
            }
        },
    )
    execution = runtime.manager.task_handler[task_id]
    await asyncio.wait_for(execution.accomplish.wait(), 10)
    script = execution.task_info.script_list[0]
    assert any(user.info.user_id == str(uid) for user in script.users.values())
    assert runtime.opened, script.info.result
    report = Notify.push_proxy_result.call_args.kwargs["report"]
    assert report.completed_count == 1
    assert report.uncompleted_count == 0
