import json

import pytest
from app.config import ConfigAggregateError, ExportContext, config_manager
from app.config.task_fields import _task_writes

from maa_adapter.config.user import MaaUserConfig
from maa_adapter.native.backup import read_overlay_values

TARGETS = [
    {"operator_id": "achieved", "goals": [{"kind": "elite", "to_level": 1}]},
    {"operator_id": "unobserved", "goals": [{"kind": "skill", "to_level": 7}]},
]


async def make_user(file):
    user = MaaUserConfig.build(file=file)
    await user.activate()
    user.task.if_cultivate = True
    user.task.cultivate_targets = json.dumps(TARGETS)
    user.task.cultivate_skland_account = "binding"
    user.task.cultivate_skland_uid = "role"
    user.info.id = "test-player"
    await user.commit()
    return user


@pytest.mark.asyncio
async def test_result_is_persistent_and_legacy_input_is_unchanged(
    isolated_app_paths, tmp_path, monkeypatch
):
    file = tmp_path / "first.yaml"
    user = await make_user(file)
    assert user.effective_cultivate_targets() == user.task.cultivate_targets
    original = user.task.cultivate_targets
    commit_calls = []
    commit = MaaUserConfig.commit

    async def count(self, *args, **kwargs):
        commit_calls.append(self.uid)
        return await commit(self, *args, **kwargs)

    monkeypatch.setattr(MaaUserConfig, "commit", count)
    with _task_writes(user):
        await user.record_cultivate_targets(TARGETS[1:])
        await user.record_cultivate_targets(TARGETS[1:])
    assert commit_calls == [user.uid]
    assert user.task.cultivate_targets == original
    assert json.loads(user.effective_cultivate_targets()) == TARGETS[1:]
    assert json.loads(read_overlay_values(user)["cultivate_targets"]) == TARGETS[1:]
    api_values = user.model_dump(mode="json", context=ExportContext(audience="api"))
    assert (
        api_values["data"]["cultivate_target_result"]
        == user.data.cultivate_target_result
    )
    hints = user._get_ui_hints()
    assert next(h for h in hints["task"] if h["field"] == "cultivate_target_revision")[
        "editable"
    ]
    assert not next(
        h for h in hints["data"] if h["field"] == "cultivate_target_result"
    )["editable"]
    with pytest.raises(ConfigAggregateError):
        await user.update(
            MaaUserConfig.model_validate({"data": {"cultivate_target_result": {}}})
        )
    assert json.loads(user.effective_cultivate_targets()) == TARGETS[1:]
    await config_manager.flush()
    # Reopen the saved bytes through the real config loader; no model_dump roundtrip.
    restored = tmp_path / "cold.yaml"
    restored.write_bytes(file.read_bytes())
    cold = MaaUserConfig.build(file=restored)
    await cold.activate()
    assert cold.task.cultivate_targets == original
    assert json.loads(cold.effective_cultivate_targets()) == TARGETS[1:]
    other = await make_user(tmp_path / "other.yaml")
    assert json.loads(other.effective_cultivate_targets()) == TARGETS

    # The host still forbids automatic writes to user input.
    with _task_writes(cold), pytest.raises(ConfigAggregateError):
        cold.task.cultivate_targets = "[]"
        await cold.commit()
    assert cold.task.cultivate_targets == original
    assert json.loads(cold.effective_cultivate_targets()) == TARGETS[1:]


@pytest.mark.asyncio
async def test_explicit_target_edit_replaces_old_result(isolated_app_paths, tmp_path):
    user = await make_user(tmp_path / "edit.yaml")
    original = user.task.cultivate_targets
    with _task_writes(user):
        await user.record_cultivate_targets(TARGETS[1:])
    # Same-value edit is intentional: it restores the original plan even
    # though the task input string has not changed.
    await user.update(
        MaaUserConfig.model_validate({"task": {"cultivate_targets": original}})
    )
    assert user.data.cultivate_target_result == {}
    assert json.loads(user.effective_cultivate_targets()) == TARGETS
    with _task_writes(user):
        await user.record_cultivate_targets(TARGETS[1:])
    # A host checkpoint filters out an identical raw target list and sends
    # only the changed edit revision. That still resets the result.
    await user.update(
        MaaUserConfig.model_validate(
            {"task": {"cultivate_target_revision": '{"revision":1}'}}
        )
    )
    assert user.data.cultivate_target_result == {}
    assert json.loads(user.effective_cultivate_targets()) == TARGETS
    with _task_writes(user):
        await user.record_cultivate_targets(TARGETS[1:])
    # Stale revision and task-side attempted edit are both rejected.
    with pytest.raises(ValueError, match="养成目标已经修改"):
        await user.update(
            MaaUserConfig.model_validate(
                {"task": {"cultivate_target_revision": '{"revision":1}'}}
            )
        )
    with _task_writes(user), pytest.raises(ConfigAggregateError):
        user.task.cultivate_target_revision = '{"revision":2}'
        await user.commit()
    assert json.loads(user.effective_cultivate_targets()) == TARGETS[1:]
    assert user.task.cultivate_target_revision == '{"revision":1}'
    # Same binding is not a plan edit, so it does not clear prior progress.
    await user.update(MaaUserConfig.model_validate({"task": {"if_cultivate": True}}))
    assert json.loads(user.effective_cultivate_targets()) == TARGETS[1:]
    # Changing the bound role invalidates the result for the previous role.
    await user.update(
        MaaUserConfig.model_validate({"task": {"cultivate_skland_uid": "other"}})
    )
    assert user.data.cultivate_target_result == {}
    assert json.loads(user.effective_cultivate_targets()) == TARGETS
    with _task_writes(user):
        await user.record_cultivate_targets(TARGETS[1:])
    # Explicit native config backup restoration bypasses UI visibility, but
    # does not revive stale execution result when restoring original inputs.
    await user.update(
        MaaUserConfig.model_validate({"task": {"cultivate_targets": original}}),
        check_visibility=False,
    )
    assert user.data.cultivate_target_result == {}
    assert json.loads(user.effective_cultivate_targets()) == TARGETS
    with _task_writes(user):
        await user.record_cultivate_targets(TARGETS[1:])
    await user.update(
        MaaUserConfig.model_validate({"task": {"cultivate_targets": "[]"}})
    )
    assert user.data.cultivate_target_result == {}
    assert json.loads(user.effective_cultivate_targets()) == []


@pytest.mark.asyncio
async def test_cancelled_transaction_does_not_persist_partial_result(
    isolated_app_paths, tmp_path
):
    user = await make_user(tmp_path / "cancel.yaml")
    with _task_writes(user):
        await user.record_cultivate_targets(TARGETS[1:])
    prior = user.data.cultivate_target_result.copy()
    with pytest.raises(RuntimeError, match="cancel test transaction"):
        async with config_manager.transaction():
            with _task_writes(user):
                await user.record_cultivate_targets([])
            raise RuntimeError("cancel test transaction")
    assert user.data.cultivate_target_result == prior
    assert json.loads(user.effective_cultivate_targets()) == TARGETS[1:]


@pytest.mark.asyncio
async def test_remote_worker_result_round_trip_keeps_task_input(
    isolated_app_paths, tmp_path
):
    from types import SimpleNamespace

    from app.execution_session.changes import RuntimeChanges, apply_patch
    from app.execution_session.projection import runtime_paths, worker_fields

    host = await make_user(tmp_path / "host.yaml")
    sibling = await make_user(tmp_path / "sibling.yaml")
    snapshot = {
        group: worker_fields(host.__dict__[group])
        for group in type(host)._cfg_group_fields
    }
    paths = runtime_paths(host, snapshot)
    assert ("data", "cultivate_target_result") in paths
    assert ("task", "cultivate_targets") not in paths
    assert ("task", "cultivate_target_revision") not in paths
    worker = MaaUserConfig.build(payload=snapshot)
    await worker.activate()
    ticket = await host.lock_x()
    patches = []

    async def call(method, *, uid, patch):
        assert method == "patch_user" and uid == str(host.uid)
        patches.append(patch)
        await apply_patch(host, patch, paths, ticket.token)

    try:
        changes = RuntimeChanges(
            worker, str(host.uid), SimpleNamespace(call=call), snapshot
        )
        with _task_writes(worker):
            await worker.record_cultivate_targets(TARGETS[1:])
        assert changes.failure is None
        assert len(patches) == 1
        assert set(patches[0]) == {"data"}
        assert set(patches[0]["data"]) == {"cultivate_target_result"}
        assert host.task.cultivate_targets == worker.task.cultivate_targets
        assert json.loads(host.effective_cultivate_targets()) == TARGETS[1:]
        assert json.loads(sibling.effective_cultivate_targets()) == TARGETS
    finally:
        await host.unlock(ticket)
