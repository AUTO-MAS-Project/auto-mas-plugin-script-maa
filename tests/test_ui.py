"""验证 MAA 的宿主编辑块、原生面板产物和插件 API。"""

import json
import os
from email.parser import BytesParser
from pathlib import Path
from shutil import copy2, copytree
from urllib.parse import urlsplit
from zipfile import ZipFile

import pytest
from app.api import plugin_router
from app.api._config_editors import config_editor_context
from app.api.plan import router as plan_router
from app.api.scripts import router as scripts_router
from app.config import ConfigCollection, config_manager
from app.config.errors import ConfigAggregateError
from app.core import Config, Plugin
from app.core.i18n import I18nManager
from app.models.config import (
    EmulatorEntry,
    GameEntry,
    PluginRecord,
    PluginRegistryCollection,
)
from app.plugin.calls import CallGate
from app.plugin.frontend import MountedFrontend
from app.plugin.http import HttpRegistry
from app.plugin.types import PluginState
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

import maa_adapter
from maa_adapter.config.plan import MaaPlanConfig
from maa_adapter.config.script import MaaConfig
from maa_adapter.config.user import MaaUserConfig
from maa_adapter.plugin import Plugin as Adapter

NAME = "maa_adapter"
SOURCE = Path(__file__).resolve().parents[1]
PACKAGE = Path(maa_adapter.__file__).resolve().parent
LOCALES = ("zh-CN", "en-US", "ja-JP")


@pytest.mark.asyncio
async def test_legacy_account_and_reused_plan_groups_keep_saved_values(tmp_path):
    from app.utils import io as config_io

    account_path = tmp_path / "account.yaml"
    config_io.write_file(
        account_path,
        {
            "info": {"mode": "脚本", "if_quick_config": True},
            "Info": {
                "Name": "旧账号",
                "Base": "independent",
                "IfQuickConfig": False,
                "Password": "fixture-password",
                "Notes": "第一行\n第二行",
            },
            "Data": {"StaminaPipelineVersion": 1, "ProxyTimes": 5},
            "notify": {"enabled": False},
            "Notify": {"Enabled": True, "IfSendStatistic": True},
            "Stage": {"SeriesNumb": "7", "Stage": "CUSTOM-42"},
        },
    )
    user = MaaUserConfig.build(file=account_path)
    await user.activate()
    await config_manager.flush()
    assert (user.info.mode, user.info.if_quick_config, user.info.password) == (
        "independent",
        False,
        "fixture-password",
    )
    assert (user.stage.series_numb, user.stage.stage, user.data.proxy_times) == (
        "7",
        "CUSTOM-42",
        5,
    )
    assert user.notify.enabled and user.notify.if_send_statistic
    assert [(tag.text, tag.color) for tag in user.info.tags] == [
        ("日常：未代理", "orange"),
        ("剩余天数：无期限", "default"),
        ("备注：第一行\n第二行", "default"),
    ]
    assert "Info" not in config_io.read_dict_file(account_path)
    config_manager.unregister_root(user)
    restored = MaaUserConfig.build(file=account_path)
    await restored.activate()
    assert restored.notify.enabled and restored.notify.if_send_statistic
    assert (restored.info.password, restored.info.notes) == (
        "fixture-password",
        "第一行\n第二行",
    )

    plan_path = tmp_path / "plan.yaml"
    config_io.write_file(
        plan_path,
        {
            "Info": {"Name": "旧计划"},
            "ALL": {"Stage": "ALL-1"},
            "Day1": {"Stage": "FIRST"},
            "Day2": {"Stage": "SECOND"},
        },
    )
    plan = MaaPlanConfig.build(file=plan_path)
    await plan.activate()
    await config_manager.flush()
    assert (plan.info.name, plan.all.stage, plan.day1.stage, plan.day2.stage) == (
        "旧计划",
        "ALL-1",
        "FIRST",
        "SECOND",
    )
    saved = config_io.read_dict_file(plan_path)
    assert "Info" not in saved and "ALL" not in saved and "Day1" not in saved


async def mount_frontend(monkeypatch, *routers):
    registry = PluginRegistryCollection.build()
    await registry.activate()
    record_id = registry.add(
        PluginRecord,
        payload={"info": {"plugin_name": NAME, "state": PluginState.ENABLED}},
    )
    await registry.commit()
    record = registry[record_id]
    record._plugin_cls = Adapter
    monkeypatch.setattr(Config, "plugin_registry", registry)
    monkeypatch.setattr(Plugin, "script_types", {record.uid: Adapter.decl})

    gate = CallGate()
    monkeypatch.setitem(Plugin._calls, record.uid, gate)
    frontend = MountedFrontend.load(PACKAGE, NAME, "MAA", "MaaPlanConfig", gate)
    assert frontend is not None
    assert frontend.diagnostics == []
    assert frontend.block_pages == frozenset()
    assert [
        (item.surface, item.scriptType, item.planType, item.page)
        for item in frontend.bindings
    ] == [
        ("script", "MAA", None, "script"),
        ("user", "MAA", None, "user"),
        ("extra", "MAA", None, "cultivation"),
        ("plan", None, "MaaPlanConfig", "plan"),
    ]
    app = FastAPI()
    app.include_router(plugin_router)
    for router in routers:
        app.include_router(router)
    http = HttpRegistry()
    monkeypatch.setattr(Plugin, "http", http)
    http.bind_app(app)
    http.mount(NAME, [], router=Adapter.api_router, frontend=frontend, gate=gate)
    return app, frontend


@pytest.mark.asyncio
async def test_built_panels_served_for_native_mount(monkeypatch):
    app, frontend = await mount_frontend(monkeypatch)
    root = f"/api/plugin/{NAME}/ui/{frontend.revision}"
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        for page in ("script", "user", "cultivation", "plan"):
            page_info = frontend.pages[page]["web"]
            assert page_info.panelApi == 2
            assert page_info.entry == f"{page}.js"
            assert page_info.styles == [f"{page}.css"]

            js_resp = await client.get(f"{root}/{page}.js")
            assert js_resp.status_code == 200
            assert js_resp.headers["Content-Type"].startswith("text/javascript")
            assert js_resp.headers["X-Content-Type-Options"] == "nosniff"
            assert "__AUTO_MAS_PLUGIN_MODULE__" in js_resp.text
            assert "__AUTO_MAS_HOST__" in js_resp.text

            css_resp = await client.get(f"{root}/{page}.css")
            assert css_resp.status_code == 200
            assert css_resp.headers["Content-Type"].startswith("text/css")
            assert css_resp.headers["X-Content-Type-Options"] == "nosniff"

    manager = I18nManager(Config.resource_path / "i18n")
    manager.set_package_roots({NAME: PACKAGE})
    for locale in LOCALES:
        messages, _ = await manager.get_messages(locale)
        labels = messages["plugins"][NAME]["panel"]["editor"]
        assert labels["IfCultivate"] and labels["pipeline"] and labels["plan"]
        ui_labels = messages["plugins"][NAME]["ui"]
        assert ui_labels["core"]["maaCopilot"]["pageTitle"]


@pytest.mark.asyncio
async def test_editor_blocks_and_scoped_routes(monkeypatch, isolated_app_paths):
    scripts = ConfigCollection.build([MaaConfig])
    plans = ConfigCollection.build([MaaPlanConfig])
    for collection in (scripts, plans):
        await collection.activate()

    monkeypatch.setattr(Config, "ScriptConfig", scripts)
    monkeypatch.setitem(config_manager._collections, "ScriptConfig", scripts)
    monkeypatch.setattr(Config, "PlanConfig", plans)
    monkeypatch.setitem(config_manager._collections, "PlanConfig", plans)
    app, frontend = await mount_frontend(monkeypatch, scripts_router, plan_router)

    await Adapter().pre_enable()
    script_uid, script = await Config.add_script("MAA")
    script_id = str(script_uid)
    script_ui = config_editor_context(script)
    assert script_ui.blocks is None
    assert script_ui.frontendSurfaces["script"] == frontend.surface_mount(
        name=NAME, page="script"
    )

    # The mounted script panel renders the full run group, including this
    # persisted opt-out. Exercise the same get/update routes as the editor.
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post("/api/scripts/get", json={"scriptId": script_id})
        assert response.status_code == response.json()["code"] == 200
        document = response.json()["data"][script_id]
        assert document["run"]["close_emulator_after_finish"] is True
        assert any(
            hint["field"] == "close_emulator_after_finish" and hint["editable"]
            for hint in document["ui"]["hints"]["run"]
        )
        response = await client.post(
            "/api/scripts/update",
            json={
                "scriptId": script_id,
                "data": {"run": {"close_emulator_after_finish": False}},
            },
        )
        assert response.status_code == response.json()["code"] == 200
        fetched = await client.post("/api/scripts/get", json={"scriptId": script_id})
        assert (
            fetched.json()["data"][script_id]["run"]["close_emulator_after_finish"]
            is False
        )
        assert script.run.close_emulator_after_finish is False

    user_uid, user = await Config.add_user(script_id)
    user_id = str(user_uid)
    _, documents = await Config.get_user(script_id, user_id)
    ui = config_editor_context(user)
    assert ui.blocks is None
    assert ui.frontendSurfaces["user"] == frontend.surface_mount(name=NAME, page="user")
    assert ui.extraPages["cultivation"] == frontend.surface_mount(
        name=NAME, page="cultivation"
    )
    assert [(pool.key, pool.kind) for pool in ui.backupTargets] == [
        ("mas", "user"),
        ("native", "script"),
    ]
    assert user.info.supported_modes == script.info.supported_modes
    assert {"ScriptConfig", "ScriptView"} <= set(user.info.supported_modes)
    await Config.update_user(script_id, user_id, {"info": {"mode": "independent"}})
    (folder,) = user._get_ui_hints()["action"]
    assert folder["field"] == "open_config_folder"
    assert folder["action_ref"] == "@config_source" and folder["editable"]
    from unittest.mock import AsyncMock

    from app.utils.remote_origin import remote_request
    from auto_mas_core.host.utils import process_platform

    with remote_request():
        assert not user._get_ui_hints().get("action")
    opened = AsyncMock()
    monkeypatch.setattr(process_platform.platform_process, "open_protocol", opened)
    await user.open_config_folder()
    opened.assert_awaited_once_with(
        str(Config.data_path / script_id / user_id / "ConfigFile")
    )
    task_hints = documents[user_id]["ui"]["hints"]["task"]
    assert {
        "cultivate_targets",
        "depot_maintain_plans",
        "event_depot_maintain_plans",
    } <= {hint["field"] for hint in task_hints if hint["editable"]}
    for pool in ui.backupTargets:
        assert (await Config.list_config_backups(script_id, user_id, pool.key))[
            "items"
        ] == []

    plan_uid, plan = await Config.add_plan("MaaPlanConfig")
    plan_id = str(plan_uid)
    assert config_editor_context(plan).frontendSurfaces["plan"] == (
        frontend.surface_mount(name=NAME, page="plan")
    )

    headers = {
        "X-Plugin-Ui-Provider": NAME,
        "X-Plugin-Ui-Activation": frontend.activation_id,
        "X-Plugin-Ui-Page": "user",
    }
    ids = {"scriptId": script_id, "userId": user_id}
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        prefix = f"/api/plugin/{NAME}"
        result = await client.post(f"{prefix}/user/combox/infrastructure", json=ids)
        assert result.status_code == result.json()["code"] == 200
        context = await client.get(
            f"{prefix}/editor/user/{script_id}/{user_id}", headers=headers
        )
        assert context.json() == {
            "server": "Official",
            "quickConfig": True,
            "plans": [{"label": plan.info.name, "value": plan_id}],
        }

        user_save = await client.post(
            "/api/scripts/user/update",
            json={
                **ids,
                "data": {
                    "stage": {"stage_mode": plan_id},
                    "task": {"if_cultivate": True},
                },
            },
            headers=headers,
        )
        assert user_save.status_code == user_save.json()["code"] == 200, user_save.text
        assert str(user.stage.stage_mode) == plan_id
        assert user.task.if_cultivate is True

        plan_save = await client.post(
            "/api/plan/update",
            json={"planId": plan_id, "data": {"all": {"stage": "CUSTOM-42"}}},
            headers={**headers, "X-Plugin-Ui-Page": "plan"},
        )
        assert plan_save.status_code == plan_save.json()["code"] == 200, plan_save.text
        stage = await client.get(
            f"{prefix}/editor/plan/{plan_id}/active?server=Official"
        )
        assert stage.json()["stage"] == "CUSTOM-42"


@pytest.mark.asyncio
async def test_binding_checkpoint_precedes_owned_operator_sync(
    monkeypatch, isolated_app_paths
):
    from unittest.mock import AsyncMock

    from maa_adapter.config import user_update
    from maa_adapter.cultivate import editor

    scripts = ConfigCollection.build([MaaConfig])
    await scripts.activate()
    monkeypatch.setattr(Config, "ScriptConfig", scripts)
    monkeypatch.setitem(config_manager._collections, "ScriptConfig", scripts)
    script_uid = scripts.add(MaaConfig)
    await scripts.commit()
    users = scripts[script_uid].users
    user_uid = users.add(MaaUserConfig)
    await users.commit()
    user = users[user_uid]
    ids = str(script_uid), str(user_uid)
    binding = {"cultivate_skland_account": "account", "cultivate_skland_uid": "role"}

    async def load_progress(*args, **kwargs):
        assert not config_manager.in_transaction
        assert user.info.name == "已换绑"
        assert user.task.cultivate_skland_account == "account"
        assert user.task.cultivate_skland_uid == "role"
        return ({"owned": object()},)

    sync = AsyncMock(side_effect=load_progress)
    monkeypatch.setattr(editor, "get_cultivate_skland_progression", sync)
    monkeypatch.setattr(
        user_update.depot_cultivate_service,
        "operator_catalog",
        AsyncMock(return_value=[]),
    )
    with pytest.raises(ValueError, match="先保存森空岛绑定"):
        await Config.update_user(
            *ids,
            {
                "info": {"name": "未提交"},
                "task": {**binding, "cultivate_all_owned": True},
            },
        )
    sync.assert_not_awaited()
    assert user.info.name != "未提交"
    assert user.task.cultivate_skland_uid == ""
    await Config.update_user(*ids, {"info": {"name": "已换绑"}, "task": binding})
    sync.assert_not_awaited()
    await Config.update_user(*ids, {"task": {"cultivate_all_owned": True}})
    sync.assert_awaited_once_with(*ids, force=True)
    assert user.task.cultivate_all_owned


@pytest.mark.asyncio
async def test_shared_config_backup_preserves_original_and_respects_script_lock(
    monkeypatch, isolated_app_paths
):
    monkeypatch.chdir(isolated_app_paths.work_path)
    scripts = ConfigCollection.build([MaaConfig])
    await scripts.activate()
    monkeypatch.setattr(Config, "ScriptConfig", scripts)
    monkeypatch.setitem(config_manager._collections, "ScriptConfig", scripts)
    app, _ = await mount_frontend(monkeypatch)
    await Adapter().pre_enable()
    script_id, script = await Config.add_script("MAA")
    user_id, account = await Config.add_user(str(script_id))
    account.info.mode = "shared"
    await account.commit()
    directory = Config.data_path / str(script_id) / "Default" / "ConfigFile"
    directory.mkdir(parents=True)
    source = directory / "gui.new.json"
    original = '{"Update":{"VersionType":"Stable"}}'
    changed = '{"Update":{"VersionType":"Beta"}}'
    source.write_text(original, encoding="utf-8")
    context = {"scriptId": str(script_id), "userId": str(user_id), "target": "mas"}
    prefix = f"/api/plugin/{NAME}/backup"

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        saved = (await client.post(f"{prefix}/ensure", json=context)).json()
        assert saved["code"] == 200 and saved["created"], saved
        timestamp = saved["time"]
        listed = (await client.get(f"{prefix}/list", params=context)).json()
        assert timestamp in [item["time"] for item in listed["data"]]
        selected = {**context, "time": timestamp}
        preview = (await client.get(f"{prefix}/preview", params=selected)).json()
        assert preview["code"] == 200 and preview["data"]["fileCards"]

        refused = (
            await client.get(
                f"{prefix}/file", params={**selected, "path": "../outside.json"}
            )
        ).json()
        assert refused["code"] == 400

        source.write_text(changed, encoding="utf-8")
        ticket = await script.lock_s()
        try:
            blocked = (await client.post(f"{prefix}/restore", json=selected)).json()
            assert blocked["code"] != 200
            assert source.read_text(encoding="utf-8") == changed
        finally:
            await script.unlock(ticket)

        restored = (await client.post(f"{prefix}/restore", json=selected)).json()
        assert restored["code"] == 200, restored
        assert json.loads(source.read_text(encoding="utf-8")) == json.loads(original)


def test_wheel_contains_ui_and_locales(monkeypatch, tmp_path):
    if os.environ.get("GITHUB_ACTIONS") == "true":
        [wheel] = (SOURCE / "dist").glob("*.whl")
        assert not PACKAGE.is_relative_to(SOURCE / "src")
    else:
        from setuptools.build_meta import build_wheel

        sources = tmp_path / "sources"
        sources.mkdir()
        for filename in (
            "pyproject.toml",
            "README.md",
            "LICENSE",
            "MANIFEST.in",
            "CHANGELOG.md",
        ):
            copy2(SOURCE / filename, sources)
        copytree(SOURCE / "src" / NAME, sources / "src" / NAME)
        with monkeypatch.context() as patch:
            patch.chdir(sources)
            wheel = tmp_path / build_wheel(str(tmp_path))

    required = {
        "ui/manifest.json",
        *(
            f"ui/{panel}.{ext}"
            for panel in ("script", "user", "cultivation", "plan")
            for ext in ("js", "css")
        ),
        *(f"i18n/{locale}.json" for locale in ("zh_CN", "en", "ja")),
    }
    with ZipFile(wheel) as archive:
        [meta] = [p for p in archive.namelist() if p.endswith(".dist-info/METADATA")]
        metadata = BytesParser().parsebytes(archive.read(meta))
        urls = metadata.get_all("Project-URL")
        assert urls
        for item in urls:
            _, url = item.split(",", 1)
            parsed = urlsplit(url.strip())
            assert parsed.scheme in {"http", "https"} and parsed.netloc
        files = {
            path.relative_to(PACKAGE).as_posix()
            for folder in ("ui", "i18n")
            for path in (PACKAGE / folder).rglob("*")
            if path.is_file()
        }
        required.update(
            f"i18n/{locale.name}"
            for locale in (SOURCE / "src" / NAME / "i18n").glob("*.json")
        )
        assert required <= files
        for path in files:
            assert archive.read(f"{NAME}/{path}") == (PACKAGE / path).read_bytes()


@pytest.mark.asyncio
async def test_only_script_selects_an_emulator(monkeypatch):
    games = ConfigCollection.build([GameEntry, EmulatorEntry])
    monkeypatch.setitem(config_manager._collections, "games", games)
    monkeypatch.setattr(Config, "GameConfig", games)
    await games.activate()
    emulator = games.add(EmulatorEntry)
    client = games.add(GameEntry)
    await games.commit()
    script = MaaConfig.build()
    await script.activate()
    hint = next(h for h in script._get_ui_hints()["game"] if h["field"] == "game_id")
    values = {str(option["value"]) for option in hint["options"]}
    assert str(emulator) in values
    assert str(client) not in values
    with pytest.raises(ConfigAggregateError, match="类型不符合"):
        await script.update(MaaConfig.model_validate({"game": {"game_id": client}}))
    await script.update(MaaConfig.model_validate({"game": {"game_id": emulator}}))
    games.remove(emulator)
    await games.commit()
    assert script.game.game_id == script.game.device_id == "-"


@pytest.mark.asyncio
async def test_replay_field_tracks_optional_service(monkeypatch):
    """服务离线时隐藏开关，恢复时保留原托管的选择。"""
    services = {}
    monkeypatch.setattr(Plugin.services, "get", services.get)
    script = MaaConfig.build()
    await script.activate()

    def visible():
        return any(
            hint["field"] == "failure_replay_enabled"
            for hint in script._get_ui_hints()["run"]
        )

    assert not visible()
    services["obs.save_replay"] = object()
    assert visible()
    script.run.failure_replay_enabled = True
    await script.commit()
    del services["obs.save_replay"]
    assert not visible()
    services["obs.save_replay"] = object()
    assert visible() and script.run.failure_replay_enabled


@pytest.mark.asyncio
async def test_plugin_owns_non_base_ui_semantics():
    user = MaaUserConfig.build()
    await user.activate()
    assert "game" not in user._get_ui_hints()
    hints = {hint["field"]: hint for hint in user._get_ui_hints()["info"]}
    assert hints["notes"].get("widget") == "textarea"
    assert hints["password"]["secret"]
    assert hints["script_before_task"]["path_kind"] == "file"
    assert not hints["script_before_task"]["editable"]
    user.info.if_script_before_task = True
    await user.commit()
    hints = {hint["field"]: hint for hint in user._get_ui_hints()["info"]}
    assert hints["script_before_task"]["editable"]
    notify = {hint["field"]: hint for hint in user._get_ui_hints()["notify"]}
    assert "if_send_statistic" in notify
    assert ("if_send_six_star" in notify) is True
    assert notify["enabled"]["editable"]
    assert all(
        not hint["editable"] for field, hint in notify.items() if field != "enabled"
    )
    assert [
        notify[field]["span"]
        for field in ("if_send_mail", "to_address", "if_server_chan", "server_chan_key")
    ] == [6, 18, 6, 18]
    user.notify.enabled = True
    await user.commit()
    assert all(hint["editable"] for hint in user._get_ui_hints()["notify"])
    manager = I18nManager(Config.resource_path / "i18n")
    manager.set_package_roots({"maa_adapter": PACKAGE})
    for locale in LOCALES:
        messages, _ = await manager.get_messages(locale)
        plugin = messages["plugins"]["maa_adapter"]
        game = plugin["config"]["game"]
        assert game["label"] and game["game_id"]["label"]
        assert game["device_id"]["label"] and game["device_id"]["placeholder"]
        run = plugin["script"]["config"]["run"]
        assert run["proxy_times_limit"]["valueLabels"]["0"]
        assert run["proxy_times_limit"]["unit"]
        assert run["hard_time_limit"]["label"]
        for field in ("annihilation_time_limit", "routine_time_limit"):
            assert run[field]["label"] and run[field]["unit"] and run[field]["tip"]
        assert run["failure_replay_enabled"]["label"]
        assert run["failure_replay_enabled"]["tip"]
        assert plugin["user"]["config"]["notify"]["if_send_statistic"]["label"]
        info = plugin["user"]["config"]["info"]
        assert info["remained_day"]["unit"]
        assert info["remained_day"]["valueLabels"]["-1"]
        for field in ("id", "password", "notes", "server", "remained_day"):
            assert info[field]["label"]
