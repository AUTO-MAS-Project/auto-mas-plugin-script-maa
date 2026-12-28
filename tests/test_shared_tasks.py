"""插件收尾必须回收不随请求取消的任务。"""

import asyncio
import threading
from unittest.mock import AsyncMock

import pytest

from maa_adapter.config.user import MaaUserConfig
from maa_adapter.cultivate import copilot_service, source, yituliu
from maa_adapter.plugin import Plugin
from maa_adapter.updates.software import service


@pytest.mark.asyncio
@pytest.mark.parametrize("hook", ["on_disable", "on_teardown", "on_fail_cleanup"])
async def test_shared_tasks_stop_with_plugin(monkeypatch, tmp_path, hook):
    async def pending(*args, **kwargs):
        await asyncio.Event().wait()

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(copilot_service, "_copilot_repository", None)
    monkeypatch.setattr(MaaUserConfig, "activity_stage_reader", pending)
    monkeypatch.setattr(yituliu, "_load_operator_catalog", pending)
    monkeypatch.setattr(yituliu, "_refresh_data", pending)
    repo = copilot_service._get_copilot_repository()
    monkeypatch.setattr(repo, "_sync", pending)
    await repo.load("all", "", refresh=True, proxy=None)
    waiters = [
        asyncio.create_task(yituliu.load_operator_catalog(tmp_path, None)),
        asyncio.create_task(yituliu.refresh_data(tmp_path / "other")),
    ]
    precheck = asyncio.create_task(pending())
    monkeypatch.setattr(service, "_precheck_tasks", {("path", "channel"): precheck})
    await asyncio.sleep(0)
    tasks = [
        *repo.tasks.values(),
        yituliu._operator_catalog_tasks[tmp_path],
        yituliu._refresh_tasks[tmp_path / "other"],
        precheck,
    ]
    for waiter in waiters:
        waiter.cancel()
    await asyncio.gather(*waiters, return_exceptions=True)
    assert all(not task.done() for task in tasks)

    plugin = Plugin()
    args = (None, None, RuntimeError()) if hook == "on_fail_cleanup" else ()
    await getattr(plugin, hook)(*args)
    assert all(task.cancelled() for task in tasks)
    assert not yituliu._operator_catalog_tasks and not yituliu._refresh_tasks
    assert not service._precheck_tasks
    assert MaaUserConfig.activity_stage_reader is None
    assert copilot_service._get_copilot_repository() is not repo
    await plugin.on_teardown()


@pytest.mark.asyncio
async def test_disable_waits_for_snapshot_writer(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(copilot_service, "_copilot_repository", None)
    repo = copilot_service._get_copilot_repository()
    started = asyncio.Event()
    release = threading.Event()
    finished = threading.Event()
    loop = asyncio.get_running_loop()

    def write(*args, **kwargs):
        loop.call_soon_threadsafe(started.set)
        release.wait(timeout=5)
        finished.set()
        return {"count": 1}

    monkeypatch.setattr(source, "fetch_assignments", AsyncMock(return_value=[{}]))
    monkeypatch.setattr(source, "write_snapshot", write)
    await repo.load("all", "", refresh=True, proxy=None)
    task = next(iter(repo.tasks.values()))
    try:
        await asyncio.wait_for(started.wait(), timeout=3)
        stop = asyncio.create_task(Plugin().on_disable())
        async with asyncio.timeout(2):
            while not task.cancelling():
                await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert not task.done() and not stop.done()
    finally:
        release.set()
    await stop
    assert finished.is_set() and task.cancelled()
