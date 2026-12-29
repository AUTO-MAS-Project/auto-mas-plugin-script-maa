"""共享计划的代理倍率在下发前按账号区服校验。

共享计划按上游公开范围存 1~10，但外服仍使用旧倍率表（MaaCore 超过 6 直接判系列
非法）。这里覆盖三种组合：外服 + 超限值应跳过本轮理智任务并指名账号与计划，
官服 + 同一份计划应正常下发，外服 + 0/-1 哨兵值应原样透传。
"""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app.core import Config

from maa_adapter import stages as stage_service
from maa_adapter.constants import MAA_TASKS
from maa_adapter.tasks.auto_proxy import AutoProxyTask


def _fake_plan(series: str, name: str = "共享计划"):
    fields = {
        "medicine_numb": 0,
        "series_numb": series,
        "stage": "-",
        "stage_1": "-",
        "stage_2": "-",
        "stage_3": "-",
    }
    plan = SimpleNamespace()
    plan.info = SimpleNamespace(name=name)
    plan.get_current_info = lambda key, server=None: fields[key]
    return plan


def _make_stub(series: str, server: str):
    stub = SimpleNamespace()
    stub.phase = "Routine"
    stub._non_sanity_retry = False
    stub._failed_sanity_tasks = set()
    stub._failed_extra_tasks = set()
    stub._series_over_limit_skipped = False
    stub._cultivate_farming_injected = False
    stub._cultivate_farming_completed = False
    stub._stock_depot_completed = False
    stub._event_depot_completed = False
    stub._stock_depot_completed = False
    stub._event_depot_completed = False
    stub._cultivate_auto_raise_injected = False
    stub._cultivate_progress_synced = False
    stub._infrast_plan_index = None
    stub._infrast_plan_count = 0
    stub.config_base = "shared"
    stub.cur_user_uid = "uid"
    stub.script_info = SimpleNamespace(script_id="sid")
    stub.task_dict = {task: task == "StartUp" for task in MAA_TASKS}
    stub.task_dict["Fight"] = True
    stub.task_dict["EventDepotMaintain"] = False
    stub.task_dict["DepotMaintain"] = False
    stub.cur_user_item = SimpleNamespace(name="日服账号")
    stub.task_info = SimpleNamespace(task_id="task")
    stub.cur_user_config = SimpleNamespace(
        stage=SimpleNamespace(stage_mode="plan-uid"),
        info=SimpleNamespace(server=server),
        task=SimpleNamespace(
            if_depot_maintain=False,
            if_event_depot_maintain=False,
            infrast_mode="Normal",
            cultivate_medicine_numb=0,
            cultivate_stone_numb=0,
            cultivate_skland_account="",
            cultivate_skland_uid="",
            cultivate_skip_during_activity=False,
            cultivate_skip_during_resource_collection=False,
        ),
    )
    stub._prepare_cultivate_injection = AsyncMock(return_value=(None, False, None))
    stub._prepare_auto_cultivate_injection = AsyncMock(return_value=None)
    stub._warn_missing_task_source = AsyncMock()
    # 真实提示方法里会发宿主通知，这里替换掉，只统计调用。
    stub._warn_series_over_limit = AsyncMock()
    return stub


def _fight_task(gui_new_set) -> dict | None:
    queue = gui_new_set["Configurations"]["Default"]["TaskQueue"]
    return next((task for task in queue if task.get("TaskType") == "Fight"), None)


@pytest.fixture
def no_stage_service(monkeypatch):
    monkeypatch.setattr(stage_service, "get_stage_info", AsyncMock(return_value={}))
    monkeypatch.setattr(stage_service, "get_stage", AsyncMock(return_value="{}"))


@pytest.fixture
def plan_registry(monkeypatch):
    """按 SeriesNumb 值注册计划，供 Config.PlanConfig[...] 取用。"""

    def install(series: str, name: str = "共享计划"):
        plan = _fake_plan(series, name)
        monkeypatch.setattr(Config, "PlanConfig", {"plan-uid": plan})
        return plan

    return install


async def _dispatch(stub):
    gui_new_set = {"Configurations": {"Default": {"TaskQueue": []}}, "Gui": {}}
    await AutoProxyTask._apply_maa_quick_config(stub, gui_new_set)
    return gui_new_set


@pytest.mark.asyncio
async def test_foreign_server_skips_over_limit_plan_series(
    no_stage_service, plan_registry
):
    """日服账号 + 7 倍共享计划：跳过本轮理智任务，指名账号与计划。"""

    plan_registry("7")
    stub = _make_stub("7", "YoStarJP")

    gui_new_set = await _dispatch(stub)

    assert stub.task_dict["Fight"] is False
    assert _fight_task(gui_new_set).get("Series") != 7
    args = stub._warn_series_over_limit.await_args
    assert args is not None
    series, limit, source = args.args
    assert (series, limit) == (7, 6)
    assert "日服账号" in source and "共享计划" in source


@pytest.mark.asyncio
async def test_official_server_dispatches_same_plan_series(
    no_stage_service, plan_registry
):
    """官服账号 + 同一份 7 倍共享计划：正常下发。"""

    plan_registry("7")
    stub = _make_stub("7", "Official")

    gui_new_set = await _dispatch(stub)

    assert stub.task_dict["Fight"] is True
    assert _fight_task(gui_new_set)["Series"] == 7
    stub._warn_series_over_limit.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("series", ["0", "-1", "6"])
async def test_foreign_server_passes_through_legal_values(
    no_stage_service, plan_registry, series
):
    """外服 + 0/-1/6：不涉及超限，原样透传。"""

    plan_registry(series)
    stub = _make_stub(series, "YoStarJP")

    gui_new_set = await _dispatch(stub)

    assert stub.task_dict["Fight"] is True
    assert _fight_task(gui_new_set)["Series"] == int(series)
    stub._warn_series_over_limit.assert_not_awaited()


@pytest.mark.asyncio
async def test_over_limit_dispatch_never_writes_back(no_stage_service, plan_registry):
    """超限只影响本次下发：下发路径不调用任何保存接口。

    替身没有 saveConfig/update 之类的写入口，若将来在下发里加回写，
    这里会直接 AttributeError 而不是悄悄改掉共享计划。
    """

    plan_registry("7")
    stub = _make_stub("7", "YoStarJP")

    gui_new_set = await _dispatch(stub)

    assert stub.task_dict["Fight"] is False
    assert _fight_task(gui_new_set).get("Series") != 7


# ── 仅跳过理智时不能算完成代理 ────────────────────────────────────


@pytest.mark.asyncio
async def test_skipped_series_marks_run_as_not_completed(
    no_stage_service, plan_registry
):
    """只选了理智、计划 7 倍、外服：有提示、不发下发，且本轮不算完成代理。

    不算完成是关键：结算只有在 Annihilation 与 Routine 都为真时才加代理次数、
    扣剩余天数。这里断言跳过标记被置位，并走一遍纯判定函数验证结果。
    """

    from maa_adapter.tasks.policy import run_counts_as_proxy

    plan_registry("7")
    stub = _make_stub("7", "YoStarJP")

    await _dispatch(stub)

    assert stub._series_over_limit_skipped is True
    assert stub._warn_series_over_limit.await_count == 1
    # 理智任务没有被下发
    assert stub.task_dict["Fight"] is False
    # 结算判据：没有完成信号时不算完成（次数不增、天数不扣）
    assert (
        run_counts_as_proxy(
            failed_sanity_tasks=stub._failed_sanity_tasks,
            series_skipped=stub._series_over_limit_skipped,
            other_sanity_completed=False,
        )
        is False
    )


def test_run_counts_as_proxy_matrix():
    """完成判据：体力失败不算；倍率跳过只在没有别的理智任务时才算未完成。"""

    from maa_adapter.tasks.policy import run_counts_as_proxy

    def counts(**kwargs):
        params = {
            "failed_sanity_tasks": set(),
            "series_skipped": False,
            "other_sanity_completed": False,
        }
        params.update(kwargs)
        return run_counts_as_proxy(**params)

    assert counts() is True
    assert counts(failed_sanity_tasks={"Fight"}) is False
    assert counts(series_skipped=True) is False
    # 库存保持等确实跑完时，这一天照常算代理过
    assert counts(series_skipped=True, other_sanity_completed=True) is True
    assert (
        counts(
            failed_sanity_tasks={"Fight"},
            series_skipped=True,
            other_sanity_completed=True,
        )
        is False
    )


def test_sanity_ran_requires_completion_signals():
    """完成判据只看完成信号，不看「是否入队」。"""

    from maa_adapter.tasks.policy import sanity_ran

    def ran(stock=False, event=False, cultivate=False):
        return sanity_ran(
            stock_completed=stock,
            event_completed=event,
            cultivate_ran=cultivate,
        )

    assert ran() is False
    assert ran(stock=True) is True
    assert ran(event=True) is True
    assert ran(cultivate=True) is True


def test_cultivate_ran_requires_injection_and_completion_line():
    """养成刷取与库存保持同名：没下发不采信，没完成行也不算。"""

    from maa_adapter.tasks.policy import cultivate_ran

    completed_line = "完成任务: 库存保持与干员养成"
    # 没有下发养成刷取时，即使日志里有同名完成行（那是库存保持）也不采信
    assert cultivate_ran(completed_line, injected=False) is False
    # 下发后被禁用或中途失败：日志里没有该完成行
    assert cultivate_ran("完成任务: 开始唤醒", injected=True) is False
    assert cultivate_ran(completed_line, injected=True) is True


def test_cultivate_ran_accepts_suffix_variants():
    """同名任务可能带序号或仓库识别子链后缀，内嵌在正文里的引用不算完成。"""

    from maa_adapter.tasks.policy import cultivate_ran

    title = "库存保持与干员养成"
    for line in (
        f"完成任务: {title}",
        f"完成任务: {title} #1",
        f"完成任务: {title} (仓库识别)",
        f"完成任务: {title} #2 (仓库识别)",
    ):
        assert cultivate_ran(line, injected=True) is True, line
    # 只出现在行中间（不是独立完成行）时不采信
    assert cultivate_ran(f"任务出错: {title}", injected=True) is False
    assert cultivate_ran(f"已完成任务: {title}", injected=True) is False
    # 带时间戳前缀的日志行仍然认
    assert (
        cultivate_ran(f"2026-12-05 12:00:00 | INFO | 完成任务: {title}", injected=True)
        is True
    )


# ── 养成材料刷取：入队 ≠ 跑完 ──────────────────────────────────────


def _cultivate_task():
    return {"TaskType": "DepotMaintain", "PlanList": [{"DropId": "x"}]}


@pytest.mark.asyncio
async def test_cultivate_farming_completed_counts(no_stage_service, plan_registry):
    """养成刷取确实下发并跑完时，本轮算代理过。"""

    from maa_adapter.tasks.policy import cultivate_ran

    plan_registry("7")
    stub = _make_stub("7", "YoStarJP")
    stub._prepare_cultivate_injection = AsyncMock(
        return_value=(_cultivate_task(), True, None)
    )

    gui_new_set = await _dispatch(stub)

    assert stub._series_over_limit_skipped is True
    assert stub._cultivate_farming_injected is True
    assert any(
        task.get("PlanList")
        for task in gui_new_set["Configurations"]["Default"]["TaskQueue"]
    )
    # 模拟 MAA 日志里出现该任务的完成行
    assert cultivate_ran(
        "完成任务: 库存保持与干员养成", injected=stub._cultivate_farming_injected
    )


@pytest.mark.asyncio
async def test_cultivate_farming_disabled_after_queue_not_counted(
    no_stage_service, plan_registry, monkeypatch
):
    """评论点名的回归：养成已入队但随后被禁用，唤醒成功仍不计代理。

    `_apply_depot_context` 在 `_apply_maa_quick_config` 之后执行，库存缓存覆写
    失败时会把队列里的 DepotMaintain 项禁用，但不会清掉养成标记。结算只看
    日志完成行，因此这种情况必须判为未跑过。
    """

    from maa_adapter.tasks import auto_proxy as auto_module
    from maa_adapter.tasks.policy import cultivate_ran

    plan_registry("7")
    stub = _make_stub("7", "YoStarJP")
    stub._prepare_cultivate_injection = AsyncMock(
        return_value=(_cultivate_task(), True, None)
    )

    gui_new_set = await _dispatch(stub)
    assert stub._cultivate_farming_injected is True

    # 复现禁用：覆写失败时把队列里的 DepotMaintain 全关掉
    for task in gui_new_set["Configurations"]["Default"]["TaskQueue"]:
        if auto_module.task_type_of(task) == "DepotMaintain":
            task["IsEnable"] = False

    # 被禁用的任务不会有完成行
    log = "完成任务: 开始唤醒\n任务已全部完成！"
    assert cultivate_ran(log, injected=stub._cultivate_farming_injected) is False


@pytest.mark.asyncio
async def test_no_cultivate_task_means_not_counted(no_stage_service, plan_registry):
    """养成果都已达成、没材料要刷时不会生成刷取任务，本轮仍只算唤醒。"""

    from maa_adapter.tasks.policy import cultivate_ran

    plan_registry("7")
    stub = _make_stub("7", "YoStarJP")

    await _dispatch(stub)

    assert stub._cultivate_farming_injected is False
    # 即使日志里出现同名完成行，那也是库存保持的，不能算作养成刷取
    assert (
        cultivate_ran(
            "完成任务: 库存保持与干员养成",
            injected=stub._cultivate_farming_injected,
        )
        is False
    )


@pytest.mark.asyncio
async def test_cultivate_completion_survives_non_sanity_retry(
    no_stage_service, plan_registry
):
    """养成刷完、基建失败，补跑基建成功：确认结果跨尝试保留，仍算代理过。"""

    from maa_adapter.tasks.policy import run_counts_as_proxy, sanity_ran

    plan_registry("7")
    stub = _make_stub("7", "YoStarJP")
    stub._prepare_cultivate_injection = AsyncMock(
        return_value=(_cultivate_task(), True, None)
    )

    await _dispatch(stub)
    assert stub._cultivate_farming_injected is True

    # 第一次尝试：养成跑完，基建失败，整次以「部分任务执行失败」收尾
    first_log = (
        "完成任务: 开始唤醒\n"
        "完成任务: 库存保持与干员养成\n"
        "任务出错: 基建换班\n"
        "任务已结束，以下任务出现错误：基建换班"
    )
    AutoProxyTask._record_cultivate_completion(stub, first_log)
    assert stub._cultivate_farming_completed is True

    # 第二次尝试只补跑非体力任务，不再下发养成，日志里没有那条完成行
    second_log = "完成任务: 基建换班\n任务已全部完成！"
    AutoProxyTask._record_cultivate_completion(stub, second_log)
    assert stub._cultivate_farming_completed is True

    # 结算：倍率跳过，但养成确实跑过，这一天照常算代理完成
    assert stub._series_over_limit_skipped is True
    assert (
        run_counts_as_proxy(
            failed_sanity_tasks=stub._failed_sanity_tasks,
            series_skipped=stub._series_over_limit_skipped,
            other_sanity_completed=sanity_ran(
                stock_completed=stub._stock_depot_completed,
                event_completed=stub._event_depot_completed,
                cultivate_ran=stub._cultivate_farming_completed,
            ),
        )
        is True
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("source", ["unbound", "failed", "error", "missing", "synced"])
async def test_cultivation_progress_source_in_routine_queue(
    source, tmp_path, monkeypatch, plan_registry, no_stage_service
):
    """同步失败与未绑定共用本账号档案；收尾只有本轮观测才能确认达成。"""
    from app.config.task_fields import _task_writes

    from maa_adapter.config.user import MaaUserConfig
    from maa_adapter.cultivate.service import DepotCultivateService
    from maa_adapter.cultivate.types import (
        CultivateDataSet,
        DemandEntry,
        DropEntry,
        Progression,
        StageMeta,
    )
    from maa_adapter.tasks import auto_proxy

    plan_registry("1")
    stub = _make_stub("1", "Official")
    user = stub.cur_user_config = MaaUserConfig.build(file=tmp_path / "account.yaml")
    await user.activate()
    user.stage.stage_mode = "plan-uid"
    user.task.if_cultivate = True
    user.task.if_depot_maintain = False
    user.task.if_event_depot_maintain = False
    user.task.cultivate_all_owned = source == "error"
    if source != "unbound":
        user.task.cultivate_skland_account = "group"
        user.task.cultivate_skland_uid = "123"
    elite = {"operator_id": "char_1", "goals": [{"kind": "elite", "to_level": 1}]}
    skill = {"operator_id": "char_2", "goals": [{"kind": "skill", "to_level": 7}]}
    user.task.cultivate_targets = json.dumps([elite, skill])
    await user.commit()
    stub._missing_task_source_warned = set()
    stub._cultivate_achievement_summary = []
    stub._cultivate_collected_oper_box = False
    stub._cultivate_collected_depot = False
    stub._cultivate_archive_dir = lambda: tmp_path
    stub._set_cultivate_notice = AutoProxyTask._set_cultivate_notice.__get__(stub)
    stub._prepare_cultivate_injection = (
        AutoProxyTask._prepare_cultivate_injection.__get__(stub)
    )
    stub._prepare_auto_cultivate_injection = (
        AutoProxyTask._prepare_auto_cultivate_injection.__get__(stub)
    )
    monkeypatch.setattr(auto_proxy.Publisher, "send", AsyncMock())
    fetch = AsyncMock(return_value=None)
    if source == "synced":
        fetch.return_value = ({"char_1": Progression.default()}, 1)
    if source == "error":
        fetch.side_effect = RuntimeError("service unavailable")
    monkeypatch.setattr(auto_proxy.maa_api, "get_cultivate_skland_progression", fetch)
    dataset = CultivateDataSet(
        demands={"char_1": (DemandEntry("elite", "", 1, {"rock": 3}),)},
        drops=(DropEntry("stage", "rock", 1, 0, None),),
        stages={"stage": StageMeta("stage", "1-7", 6, None)},
        recipes=(),
        material_class={"rock": "farmable"},
    )
    monkeypatch.setattr(
        auto_proxy,
        "depot_cultivate_service",
        DepotCultivateService(dataset_loader=AsyncMock(return_value=dataset)),
    )
    (tmp_path / "DepotData.json").write_text('{"data": {}, "syncTime": 1}')
    archive = tmp_path / "OperBoxData.json"
    if source != "missing":
        archive.write_text(
            '{"own_opers": [{"id":"char_1","elite":0},{"id":"char_2","elite":1}]}'
        )

    with _task_writes(user):
        gui = await _dispatch(stub)
    tasks = [t for t in gui["Configurations"]["Default"]["TaskQueue"] if t["IsEnable"]]
    (update,) = [t for t in tasks if t["TaskType"] == "UserDataUpdate"]
    assert update["UpdateOperBox"] is (source != "synced")
    assert update["UpdateDepot"] and _fight_task(gui)["IsEnable"]
    plans = [
        plan
        for t in tasks
        if t["TaskType"] == "DepotMaintain"
        for plan in t["PlanList"]
    ]
    assert [p["DropId"] for p in plans] == ([] if source == "missing" else ["rock"])
    assert json.loads(user.task.cultivate_targets) == [elite, skill]
    assert json.loads(user.effective_cultivate_targets())[1] == skill
    if source == "synced":
        # 首次同步正常且更新数据已完成，补跑公招时同步失败也不得重刷。
        fetch.return_value = None
        stub._non_sanity_retry = True
        stub.task_dict[update["Name"]] = False
        stub.task_dict["Recruit"] = True
        with _task_writes(user):
            retry = await _dispatch(stub)
        enabled = {
            t["TaskType"]
            for t in retry["Configurations"]["Default"]["TaskQueue"]
            if t["IsEnable"]
        }
        assert enabled == {"StartUp", "Recruit"}
        return
    if source == "failed":
        # 下轮恢复后优先使用森空岛，不沿用上一轮的回退状态。
        fetch.return_value = ({"char_1": Progression(1, 1, {}, {})}, 2)
        with _task_writes(user):
            gui = await _dispatch(stub)
        queue = gui["Configurations"]["Default"]["TaskQueue"]
        (update,) = [t for t in queue if t["TaskType"] == "UserDataUpdate"]
        assert not update["UpdateOperBox"]
        assert not any(
            t["TaskType"] == "DepotMaintain" and t["IsEnable"] for t in queue
        )
        assert json.loads(user.task.cultivate_targets) == [elite, skill]
        assert json.loads(user.effective_cultivate_targets()) == [skill]
        assert user.task.cultivate_skland_uid == "123"
        return

    archive.write_text('{"own_opers": [{"id":"char_1","name":"A","elite":1}]}')
    stub._cultivate_collected_depot = True
    with _task_writes(user):
        await AutoProxyTask._finish_cultivate_round(stub)
    assert len(json.loads(user.effective_cultivate_targets())) == 2
    stub._cultivate_collected_oper_box = True
    with _task_writes(user):
        await AutoProxyTask._finish_cultivate_round(stub)
    assert json.loads(user.task.cultivate_targets) == [elite, skill]
    assert json.loads(user.effective_cultivate_targets()) == [skill]
    assert user.task.cultivate_skland_uid == ("" if source == "unbound" else "123")


@pytest.mark.asyncio
async def test_all_owned_targets_are_generated_in_the_result_only(
    tmp_path, monkeypatch, plan_registry, no_stage_service
):
    from app.config.task_fields import _task_writes

    from maa_adapter.config.user import MaaUserConfig
    from maa_adapter.cultivate.service import DepotCultivateService
    from maa_adapter.cultivate.types import (
        CultivateDataSet,
        DemandEntry,
        DropEntry,
        Progression,
        StageMeta,
    )
    from maa_adapter.tasks import auto_proxy

    plan_registry("1")
    stub = _make_stub("1", "Official")
    user = stub.cur_user_config = MaaUserConfig.build(file=tmp_path / "owned.yaml")
    await user.activate()
    user.stage.stage_mode = "plan-uid"
    user.task.if_cultivate = True
    user.task.if_depot_maintain = False
    user.task.if_event_depot_maintain = False
    user.task.cultivate_all_owned = True
    user.task.cultivate_skland_account = "group"
    user.task.cultivate_skland_uid = "123"
    await user.commit()
    original = user.task.cultivate_targets
    stub._missing_task_source_warned = set()
    stub._cultivate_achievement_summary = []
    stub._cultivate_collected_oper_box = False
    stub._cultivate_collected_depot = False
    stub._cultivate_archive_dir = lambda: tmp_path
    stub._set_cultivate_notice = AutoProxyTask._set_cultivate_notice.__get__(stub)
    stub._prepare_cultivate_injection = (
        AutoProxyTask._prepare_cultivate_injection.__get__(stub)
    )
    stub._prepare_auto_cultivate_injection = (
        AutoProxyTask._prepare_auto_cultivate_injection.__get__(stub)
    )
    monkeypatch.setattr(auto_proxy.Publisher, "send", AsyncMock())
    monkeypatch.setattr(
        auto_proxy.maa_api,
        "get_cultivate_skland_progression",
        AsyncMock(return_value=({"char_owned": Progression.default()}, 1)),
    )
    dataset = CultivateDataSet(
        demands={"char_owned": (DemandEntry("elite", "", 1, {"rock": 3}),)},
        drops=(DropEntry("stage", "rock", 1, 0, None),),
        stages={"stage": StageMeta("stage", "1-7", 6, None)},
        recipes=(),
        material_class={"rock": "farmable"},
    )
    service = DepotCultivateService(dataset_loader=AsyncMock(return_value=dataset))
    monkeypatch.setattr(
        service,
        "operator_catalog",
        AsyncMock(
            return_value=[{"value": "char_owned", "maxElite": 1, "maxSkillLevel": 1}]
        ),
    )
    monkeypatch.setattr(auto_proxy, "depot_cultivate_service", service)
    (tmp_path / "DepotData.json").write_text('{"data": {}, "syncTime": 1}')
    with _task_writes(user):
        gui = await _dispatch(stub)
    assert _fight_task(gui)["IsEnable"]
    assert user.task.cultivate_targets == original
    result = json.loads(user.effective_cultivate_targets())
    assert [row["operator_id"] for row in result] == ["char_owned"]
    assert any(
        task.get("TaskType") == "DepotMaintain" and task["IsEnable"]
        for task in gui["Configurations"]["Default"]["TaskQueue"]
    )
    # Disabling automatic additions is a switch, not a request to erase
    # already generated unfinished targets.
    await user.update(
        MaaUserConfig.model_validate({"task": {"cultivate_all_owned": False}})
    )
    assert json.loads(user.effective_cultivate_targets()) == result
    assert user.task.cultivate_targets == original
