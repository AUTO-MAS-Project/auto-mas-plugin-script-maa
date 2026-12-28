"""养成绑定与 SignFlow 的服务调用契约。"""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from maa_adapter.cultivate import editor, skland
from maa_adapter.plugin import Plugin


def test_skland_binding_options_and_forced_progression(monkeypatch):
    uid = uuid4()
    group = str(uuid4())
    task = SimpleNamespace(cultivate_skland_account=group, cultivate_skland_uid="123")
    config = SimpleNamespace(users={uid: SimpleNamespace(task=task)})
    monkeypatch.setattr(editor, "_maa_script_config", lambda _: config)
    roles = AsyncMock(
        return_value=[
            {"account_uid": group, "game_uid": "123", "name": "A"},
            {"account_uid": "other", "game_uid": "123", "name": "B"},
        ]
    )
    fetch = AsyncMock(
        return_value=({"chars": [{"charId": "char_1", "level": 80}]}, 12345)
    )
    services = {"signflow.skland.roles": roles, "signflow.skland.progression": fetch}
    assert services.keys() <= set(Plugin.requires)
    monkeypatch.setattr(skland.Plugin.services, "require", services.__getitem__)
    assert asyncio.run(editor.get_cultivate_skland_bindings()) == [
        {"label": "A", "value": f"{group}|123"}
    ]
    snapshot, when = asyncio.run(
        editor.get_cultivate_skland_progression("script", str(uid), force=True)
    )
    assert snapshot["char_1"].level == 80 and when == 12345
    fetch.assert_awaited_once_with(group, "123", force=True, fallback_to_cached=False)

    from maa_adapter.cultivate import yituliu

    monkeypatch.setattr(yituliu, "refresh_data", AsyncMock())
    monkeypatch.setattr(editor, "Config", SimpleNamespace(config_path=None, proxy=None))
    asyncio.run(editor.refresh_cultivate_data("script"))
    fetch.assert_awaited_with(group, "123", force=True, fallback_to_cached=True)
    task.cultivate_skland_account = ""
    assert (
        asyncio.run(editor.get_cultivate_skland_progression("script", str(uid))) is None
    )
    assert fetch.await_count == 2


def test_skland_service_interruption(monkeypatch):
    def unavailable(_):
        raise RuntimeError("private")

    monkeypatch.setattr(skland.Plugin.services, "require", unavailable)
    with pytest.raises(ValueError, match="SignFlow") as exc:
        asyncio.run(editor.get_cultivate_skland_bindings())
    assert "private" not in str(exc.value)
    assert (
        asyncio.run(
            skland.fetch_skland_progression(skland.SklandAccountRef("one", "123"))
        )
        is None
    )
