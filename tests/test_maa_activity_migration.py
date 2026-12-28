"""活动旧项在真实用户保存入口逐项迁移并持久化，不改前端契约。"""

import importlib
import json
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from app.config import ConfigCollection
from app.core.config.manager import AppConfig

from maa_adapter.config.script import MaaConfig
from maa_adapter.config.user import MaaUserConfig
from maa_adapter.cultivate import Progression

STAGES = [
    {"Value": "TL-9", "Drop": "31113"},
    {"Value": "TL-8", "Drop": "31083"},
    {"Value": "TL-7", "Drop": "31043"},
    {"Value": "TL-4", "Drop": "30012", "DropName": "搓玉"},
]
LEGACY = {
    "StageType": "activity",
    "StageIndex": 1,
    "DropCount": 999,
    "OrundumDropCount": 9999,
    "LegacyActivityFirst": True,
}


@pytest_asyncio.fixture
async def migration_host(monkeypatch):
    stage = importlib.import_module("maa_adapter.stages")

    async def stage_info(kind, *, server):
        # 与关卡服务一致：只有 Info 返回活动视图，其他类型返回选项列表。
        if kind == "Info":
            return {"Activity": STAGES, "ActivityStatus": "ready"}
        return []

    fetch = AsyncMock(side_effect=stage_info)
    monkeypatch.setattr(stage, "get_stage_info", fetch)
    config = AppConfig.__new__(AppConfig)
    config._script_config_handlers = {}
    config.ScriptConfig = ConfigCollection.build([MaaConfig])
    await config.ScriptConfig.activate()
    script_uid = config.ScriptConfig.add(MaaConfig)
    await config.ScriptConfig.commit()
    script = config.ScriptConfig[script_uid]
    user_uid = script.users.add(MaaUserConfig)
    await script.users.commit()
    return config, script, script.users[user_uid]


@pytest.mark.asyncio
async def test_migration_keeps_the_existing_owned_cultivation_commit_guard(
    migration_host, monkeypatch
):
    api = importlib.import_module("maa_adapter.cultivate.editor")
    module = importlib.import_module("maa_adapter.config.user_update")
    monkeypatch.setattr(
        api,
        "get_cultivate_skland_progression",
        AsyncMock(
            return_value=(
                {
                    "owned": Progression(
                        elite=0, level=1, skill_level=1, masteries={}, modules={}
                    )
                },
                1,
            )
        ),
    )
    monkeypatch.setattr(
        module.depot_cultivate_service,
        "operator_catalog",
        AsyncMock(return_value=[{"value": "owned", "maxElite": 2, "maxSkillLevel": 7}]),
    )
    config, script, user = migration_host
    await config.update_user(
        str(script.uid),
        str(user.uid),
        {
            "Task": {
                "CultivateAllOwned": True,
                "EventDepotMaintainPlans": json.dumps([LEGACY]),
            }
        },
    )
    assert "owned" in {
        row["operator_id"] for row in json.loads(user.task.cultivate_targets)
    }
    assert json.loads(user.task.event_depot_maintain_plans) == [
        {"StageType": "material", "StageIndex": 1, "DropCount": 999}
    ]


@pytest.mark.asyncio
async def test_legacy_activity_save_without_fresh_stages_preserves_choice(
    migration_host, monkeypatch
):
    stage = importlib.import_module("maa_adapter.stages")
    fetch = AsyncMock(return_value={"Activity": STAGES, "ActivityStatus": "stale"})
    monkeypatch.setattr(stage, "get_stage_info", fetch)
    config, script, user = migration_host
    await config.update_user(
        str(script.uid),
        str(user.uid),
        {"Task": {"EventDepotMaintainPlans": json.dumps([LEGACY])}},
    )
    fetch.assert_awaited_once_with("Info", server=user.info.server)
    assert json.loads(user.task.event_depot_maintain_plans) == [LEGACY]


@pytest.mark.asyncio
async def test_legacy_save_uses_real_stage_service_contract(
    migration_host, monkeypatch
):
    from datetime import datetime, timezone

    from maa_adapter.stages.service import MaaStageCache, MaaStageService

    now = datetime.now(timezone.utc)
    service = MaaStageService.__new__(MaaStageService)
    service._now = lambda: now
    service._read_cache = lambda: MaaStageCache(
        content=json.dumps({"Official": {"sideStoryStage": {}}}),
        etag="",
        checked_at=now,
    )
    service._stage_refresh_failed_at = None
    service.get_stage = AsyncMock(return_value={"Official": {"Info": STAGES}})
    stage = importlib.import_module("maa_adapter.stages")
    monkeypatch.setattr(stage, "get_stage_info", service.get_stage_info)
    config, script, user = migration_host
    await config.update_user(
        str(script.uid),
        str(user.uid),
        {"Task": {"EventDepotMaintainPlans": json.dumps([LEGACY])}},
    )
    assert json.loads(user.task.event_depot_maintain_plans) == [
        {"StageType": "material", "StageIndex": 1, "DropCount": 999}
    ]
