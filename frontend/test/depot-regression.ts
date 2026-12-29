import assert from "node:assert/strict";
import { computed, createRenderer, defineComponent, h, nextTick, ref } from "vue";
import { createScriptHooksPanel, useMaaUserForm } from "../src/features/pipeline/useMaaUserForm";
import { setCultivateManaged } from "../src/features/cultivation/cultivateManagement";
import { useCultivationState } from "../src/features/cultivation/useCultivationState";
import { useDepotState } from "../src/features/depot/useDepotState";

const renderer = createRenderer<any, any>({
    patchProp() {},
    insert() {},
    remove() {},
    createElement: () => ({}),
    createText: () => ({}),
    createComment: () => ({}),
    setText() {},
    setElementText() {},
    parentNode: () => null,
    nextSibling: () => null,
});
async function check(itemFails: boolean, inventoryFails: boolean) {
    const requests: Array<{ path: string; body: any }> = [];
    let state!: ReturnType<typeof useDepotState>;
    const panel = {
        request: async (_method: string, path: string, body: any) => {
            requests.push({ path, body });
            const failed = path.endsWith("/items") ? itemFails : inventoryFails;
            return failed
                ? { ok: true, status: 200, data: { code: 500, message: "unavailable" } }
                : {
                      ok: true,
                      status: 200,
                      data: path.endsWith("/items")
                          ? { code: 200, data: [{ value: "30012", label: "固源岩" }] }
                          : {
                                code: 200,
                                data: [{ value: "30012", label: "42" }],
                                recognizedAt: "time",
                            },
                  };
        },
    };
    const app = renderer.createApp(
        defineComponent({
            setup() {
                state = useDepotState({
                    panel: panel as any,
                    disabled: computed(() => false),
                    scriptId: computed(() => "script"),
                    userId: computed(() => "user"),
                    formData: {},
                    handleFieldSave: async () => true,
                    withEditors: false,
                });
                return () => h("div");
            },
        }),
    );
    app.mount({});
    await state.loadDepotItemsAndInventory();
    assert.deepEqual(
        state.depotItemOptions.value,
        itemFails ? [] : [{ value: "30012", label: "固源岩" }],
    );
    assert.equal(state.depotItemOptionsError.value, itemFails ? "unavailable" : "");
    assert.deepEqual(state.depotInventory.value, inventoryFails ? {} : { "30012": 42 });
    assert.equal(state.depotInventoryTime.value, inventoryFails ? "" : "time");
    assert.equal(state.depotItemOptionsLoading.value, false);
    assert.deepEqual(requests.find((r) => r.path.endsWith("/items"))?.body, { scriptId: "script" });
    assert.deepEqual(requests.find((r) => r.path.endsWith("/inventory"))?.body, {
        script: { scriptId: "script" },
        userId: "user",
    });
    app.unmount();
}
await check(false, true);
await check(true, false);
await check(false, false);


async function checkCheckpoint() {
    const row = (id: number) => ({ Stage: "1-7", DropId: String(id), DropCount: 1 });
    const values = ref<any>({ task: { depot_maintain_plans: JSON.stringify([row(1), row(2)]) } });
    const calls: any[] = [];
    let stale = false;
    let accept = false;
    let flush!: () => Promise<boolean>;
    let release!: () => void;
    const candidates = new Promise<void>(resolve => { release = resolve; });
    const panel = {
        values,
        target: { scriptId: "s", userId: "u" },
        configRevision: ref(1),
        busy: ref(false),
        locked: ref(false),
        editPhase: "draft",
        t: (key: string) => key,
        notify() {},
        registerBeforeLeave(guard: () => Promise<boolean>, options: { checkpoint?: boolean }) {
            assert.equal(options.checkpoint, true);
            flush = guard;
        },
        async request(_method: string, path: string, body: { itemIds?: string[] }) {
            if (path.endsWith("/candidates/batch") && body.itemIds?.includes("5")) {
                return { ok: true, data: { code: 200, data: { "5": [{ value: "3-5" }] } } };
            }
            if (path.endsWith("/candidates/batch") && body.itemIds?.includes("4")) {
                await candidates;
                return { ok: true, data: { code: 200, data: { "4": [{ value: "2-8" }] } } };
            }
            return { ok: true, data: { code: 200, data: [] } };
        },
        async checkpoint() {
            calls.push("checkpoint");
            return accept;
        },
        async saveConfig(changes: any[], phase: string) {
            calls.push({ changes, phase });
            if (panel.locked.value) return { ok: false, code: "read_only" };
            if (stale) {
                values.value.task.depot_maintain_plans = JSON.stringify([row(1), row(2), row(3)]);
                return { ok: false, code: "stale_config" };
            }
            for (const { group, field, value } of changes) values.value[group][field] = value;
            return { ok: true };
        },
    } as any;
    let form!: ReturnType<typeof useMaaUserForm>;
    let state!: ReturnType<typeof useDepotState>;
    const app = renderer.createApp(defineComponent({
        setup() {
            form = useMaaUserForm(panel);
            state = useDepotState({ ...form, panel, disabled: form.loading });
            return () => h("div");
        },
    }));
    app.mount({});
    try {
        const edit = form.handleFieldSave("task.if_infrast", true);
        assert.equal(form.loading.value, false);
        await edit;
        assert.equal(calls[0].phase, "draft");
        for (const side of ["before", "after"]) {
            const field = `script_${side}_task`;
            const toggle = { group: "info", field: `if_${field}`, value: true };
            const path = { group: "info", field, value: "test.cmd" };
            values.value.info = { [toggle.field]: false, [field]: null };
            const save = createScriptHooksPanel(panel).saveConfig;
            calls.length = 0;
            await save([toggle], "draft");
            await save([path], "draft");
            const off = { ...toggle, value: false };
            await save([off], "draft");
            assert.deepEqual(calls, [
                { changes: [toggle], phase: "commit" },
                { changes: [path], phase: "draft" },
                { changes: [off, path], phase: "commit" },
            ]);
        }
        const failing = createScriptHooksPanel({
            ...panel,
            async saveConfig(changes, phase) {
                await panel.saveConfig(changes, phase);
                return { ok: phase !== "commit" };
            },
        });
        for (const side of ["before", "after"]) {
            const field = `script_${side}_task`;
            const toggle = { group: "info", field: `if_${field}`, value: true };
            values.value.info = { name: "Edited", [toggle.field]: false, [field]: "test.cmd" };
            const result = await failing.saveConfig([toggle], "draft");
            assert.equal(result.ok, false);
            assert.deepEqual(values.value.info, { name: "Edited", [toggle.field]: true, [field]: "test.cmd" });
        }
        const off = { group: "info", field: "if_script_after_task", value: false };
        values.value.info = { if_script_after_task: true, script_after_task: "test.cmd" };
        await failing.saveConfig([off], "draft");
        assert.equal(values.value.info.if_script_after_task, false);
        assert.equal(values.value.info.script_after_task, "test.cmd");

        for (const conflict of [false, true]) {
            values.value.info = { if_script_after_task: true, script_after_task: "draft.cmd" };
            const refreshed = createScriptHooksPanel({
                ...panel,
                async saveConfig(changes, phase) {
                    if (phase === "draft") return panel.saveConfig(changes, phase);
                    if (conflict) values.value.info = { if_script_after_task: true, script_after_task: "server.cmd" };
                    return { ok: false, code: "stale_config" };
                },
            });
            await refreshed.saveConfig([off], "draft");
            assert.equal(values.value.info.if_script_after_task, conflict);
            assert.equal(values.value.info.script_after_task, conflict ? "server.cmd" : "draft.cmd");
        }
        const depot = state.depotPlanEditor!;
        stale = true;
        depot.removePlan(depot.plans.value[1].key);
        await nextTick();
        await nextTick();
        assert.deepEqual(depot.plans.value.map(item => item.DropId), ["1", "2", "3"]);
        stale = false;
        depot.plans.value[0].DropCount = 99;
        depot.queueSave();
        assert.equal(depot.hasPendingEdits(), false);
        assert.deepEqual(JSON.parse(calls.at(-1).changes[0].value), [{ ...row(1), DropCount: 99 }, row(2), row(3)]);
        const current = depot.plans.value[0];
        current.DropId = "4";
        const changing = depot.onItemChange(current);
        const saving = flush().then(() => JSON.parse(values.value.task.depot_maintain_plans));
        await nextTick();
        assert.equal(JSON.parse(values.value.task.depot_maintain_plans)[0].Stage, "");
        release();
        assert.deepEqual((await saving)[0], { ...row(4), Stage: "2-8", DropCount: 99 });
        await changing;
        // 空关卡已被接纳，候选返回时锁住账号。拒收不会更新宿主值或版本号。
        current.DropId = "5";
        const filling = depot.onItemChange(current);
        await nextTick();
        panel.locked.value = true;
        assert.equal(await filling, false);
        assert.equal(JSON.parse(calls.at(-1).changes[0].value)[0].Stage, "3-5");
        panel.locked.value = false;
        await nextTick();
        assert.equal(depot.plans.value[0].Stage, "");
        assert.equal(JSON.parse(values.value.task.depot_maintain_plans)[0].Stage, "");
        const importing = depot.importPreset("all");
        panel.locked.value = true;
        const guard = flush();
        await importing;
        assert.equal(await guard, false);
        panel.locked.value = false;
        await nextTick();
        assert.equal(depot.plans.value.length, 3);
        assert.equal(await flush(), true);
        calls.length = 0;
        assert.equal(await form.changeBinding("account", "uid"), true);
        assert.deepEqual(calls.shift(), {
            phase: "commit",
            changes: [
                { group: "task", field: "cultivate_skland_account", value: "account" },
                { group: "task", field: "cultivate_skland_uid", value: "uid" },
            ],
        });
        await setCultivateManaged(panel, true);
        assert.deepEqual(calls, ["checkpoint"]);
        accept = true;
        await setCultivateManaged(panel, true);
        assert.deepEqual(calls.slice(1), ["checkpoint", {
            phase: "commit",
            changes: [{ group: "task", field: "cultivate_all_owned", value: true }],
        }]);
    } finally {
        app.unmount();
    }
}
await checkCheckpoint();

// 换绑须先落盘，再用当前目标刷新；迟到的旧角色预览不能覆盖新结果。
async function checkBindingPreview() {
    const task = { cultivate_skland_account: "a", cultivate_skland_uid: "old", cultivate_targets: "[1]" };
    const values = ref({ task });
    let persisted = "old";
    let reject = false;
    let releaseCommit!: () => void;
    let releaseOld!: () => void;
    const commit = new Promise<void>(resolve => { releaseCommit = resolve; });
    const oldPreview = new Promise<void>(resolve => { releaseOld = resolve; });
    const requests: string[] = [];
    const panel = {
        values, target: { scriptId: "s", userId: "u" }, configRevision: ref(1),
        locked: ref(false), busy: ref(false), editPhase: "draft", notify() {},
        async saveConfig(changes: any[], phase: string) {
            for (const { field, value } of changes) values.value.task[field] = value;
            if (phase === "commit") {
                await commit;
                if (reject) return { ok: false, message: "rejected" };
                persisted = values.value.task.cultivate_skland_uid;
            }
            return { ok: true };
        },
        async request(_method: string, path: string, body: { targets: string }) {
            if (!path.endsWith("/preview")) return { ok: true, data: { data: [] } };
            const role = persisted;
            requests.push(role + ":" + body.targets);
            if (role === "old") await oldPreview;
            return { ok: true, data: { role } };
        },
    } as any;
    let state!: ReturnType<typeof useCultivationState>;
    const app = renderer.createApp(defineComponent({
        setup() {
            const form = useMaaUserForm(panel);
            state = useCultivationState({
                ...form, panel, disabled: form.loading, saveBinding: form.changeBinding, reloadDepot: async () => {},
            });
            return () => h("div");
        },
    }));
    app.mount({});
    try {
        const old = state.loadCultivatePreview("[0]");
        const switching = state.changeBinding("b", "new");
        await state.loadCultivatePreview("[1]");
        assert.deepEqual(requests, ["old:[0]"]);
        releaseCommit();
        await switching;
        releaseOld();
        await old;
        assert.deepEqual(requests, ["old:[0]", "new:[1]"]);
        assert.equal(state.cultivatePreview.value?.role, "new");
        reject = true;
        await state.changeBinding("c", "failed");
        assert.equal(values.value.task.cultivate_skland_account, "b");
        assert.equal(values.value.task.cultivate_skland_uid, "new");
        assert.equal(values.value.task.cultivate_targets, "[1]");
        assert.equal(requests.length, 2);
        reject = false;
        await state.changeBinding("", "");
        assert.equal(requests.at(-1), ":[1]");
    } finally {
        app.unmount();
    }
}
await checkBindingPreview();

async function checkCultivateTargetProjection() {
    const original = '[{"operator_id":"achieved"}]';
    const remaining = '[]';
    const task = {
        cultivate_targets: original, cultivate_target_revision: '{"revision":0}', cultivate_skland_account: "binding", cultivate_skland_uid: "role"
    };
    const info = { id: "player", server: "Official" };
    const result = { source: original, revision: task.cultivate_target_revision, remaining, server: info.server, player: info.id, account: "binding", role: "role" };
    const originalValues = { info, task, data: { cultivate_target_result: result } };
    const values = ref(originalValues);
    const changes: any[] = [];
    let reject = true;
    const panel = {
        values,
        target: { scriptId: "s", userId: "u" },
        configRevision: ref(1),
        locked: ref(false), busy: ref(false), notify() {},
        async saveConfig(patch: any[], phase: string) {
            changes.push(...patch)
            if (reject) return { ok: false, message: "rejected" }
            values.value = { ...originalValues, task: { ...task, cultivate_targets: patch[0].value, cultivate_target_revision: patch[1].value }, data: { cultivate_target_result: {} as typeof result } }
            return { ok: true }
        }
    } as any;
    let form!: ReturnType<typeof useMaaUserForm>;
    const app = renderer.createApp(defineComponent({
        setup() { form = useMaaUserForm(panel); return () => h("div") }
    }));
    app.mount({});
    try {
        assert.equal(form.formData.task.cultivate_targets, remaining);
        assert.equal(values.value.task.cultivate_targets, original);
        assert.equal(await form.handleFieldSave("task.cultivate_targets", original), false);
        assert.equal(form.formData.task.cultivate_targets, remaining);
        assert.deepEqual(changes, [
            { group: "task", field: "cultivate_targets", value: original },
            { group: "task", field: "cultivate_target_revision", value: '{"revision":1}' }
        ]);
        // Different role and different desired draft never show another plan's result.
        values.value.task.cultivate_skland_uid = "changed";
        await nextTick();
        assert.equal(form.formData.task.cultivate_targets, original);
        values.value.task.cultivate_skland_uid = "role";
        values.value.task.cultivate_targets = '[{"operator_id":"new"}]';
        await nextTick();
        assert.equal(form.formData.task.cultivate_targets, '[{"operator_id":"new"}]');
        values.value.task.cultivate_targets = original;
        await nextTick();
        assert.equal(form.formData.task.cultivate_targets, remaining);
        reject = false;
        assert.equal(await form.handleFieldSave("task.cultivate_targets", remaining), true);
        assert.equal(changes.length, 2);
        assert.equal(await form.handleFieldSave("task.cultivate_targets", original), true);
        await nextTick();
        assert.equal(form.formData.task.cultivate_targets, original);
    } finally {
        app.unmount();
    }
}
await checkCultivateTargetProjection();
