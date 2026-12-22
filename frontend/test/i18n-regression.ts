import assert from "node:assert/strict";
import { buildCultivateOperatorViews } from "../src/features/cultivation/cultivateGoalLines";
import { labelWeekday, localizeStageOption } from "../src/features/stage/stage";
import { planEditorKey } from "../src/features/stage/planEditorKey";
import { annihilationWeekdays, annihilationStages, infrastModes, summarizeAnnihilation, summarizeFight, summarizeInfrast } from "../src/features/pipeline/taskSummaries";
import { getDefaultMAAUserData } from "../src/features/pipeline/userDefaults";

import en from "../../src/maa_adapter/i18n/en.json";
import zh from "../../src/maa_adapter/i18n/zh_CN.json";
import { DEPOT_MAINTAIN_PRESETS } from "../src/features/depot/depotMaintainPresets";

const catalogT = (messages: Record<string, string>) => (key: string, params: Record<string, unknown> = {}) => {
    const value = messages[key] ?? messages["plugins.maa_adapter.ui." + key];
    assert.ok(value, key);
    return value.replace(/\{(\w+)\}/g, (_, name: string) => {
        assert.ok(name in params, name);
        return String(params[name]);
    });
};
const enT = catalogT(en);
const zhT = catalogT(zh);

assert.equal(labelWeekday("monday", "zh_CN"), "星期一");
assert.equal(labelWeekday("sunday", "en"), "Sunday");

// 剿灭开始日保存的是枚举值，和计划表的小写分组名不同。
const days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
assert.deepEqual(annihilationWeekdays("zh_CN").map(option => option.value), days);
assert.equal(getDefaultMAAUserData().task.annihilation_start_weekday, days[0]);
for (const [index, day] of days.entries()) {
    assert.ok(summarizeAnnihilation("Annihilation", day, false, "zh_CN", zhT).includes("周" + "一二三四五六日"[index] + "起"));
}

assert.deepEqual(annihilationWeekdays("en").map(option => option.value), days);
assert.deepEqual(annihilationStages(enT).map(({ value }) => value), annihilationStages(zhT).map(({ value }) => value));
assert.deepEqual(annihilationStages(enT).map(({ label }) => label),
    ["Off", "Current annihilation mission", "Chernobog", "Lungmen Outskirts", "Lungmen Downtown"]);
assert.equal(summarizeAnnihilation("Annihilation", "Monday", false, "en", enT),
    "Current annihilation mission · Starting Mon · Not completed this week");
assert.equal(summarizeAnnihilation("Close", "Sunday", true, "en", enT), "");
assert.equal(summarizeInfrast(true, "Custom", "夜班 A", enT), "Custom · 夜班 A");
assert.deepEqual(infrastModes(enT).map(o => o.value), ["Normal", "Rotation", "Custom"]);
assert.equal(summarizeFight({ enabled: true, stage: "*", series: "-1", medicine: 2 }, enT),
    "Current/Last · Auto-deploy multiplier: Do not switch · Sanity potions: 2");
assert.equal(summarizeFight({ enabled: true, stage: "1-7", series: "3", medicine: 0 }, zhT),
    "1-7 · 倍率 3 · 理智药 0");
assert.equal(summarizeFight({ enabled: true, stage: "-", series: "1", medicine: 0 }, enT),
    "None · Auto-deploy multiplier: 1 · Sanity potions: 0");
const panelT = (key: string) => enT("plugins.maa_adapter." + key);
assert.equal(localizeStageOption({ value: "CE-6", label: "龙门币-6/5", open_days: [2, 4, 6, 7] }, "en", panelT).label,
    "LMD 6/5 | Tue / Thu / Sat / Sun");
assert.deepEqual(localizeStageOption({ value: "X-1", label: "Custom stage" }, "en", panelT),
    { value: "X-1", label: "Custom stage" });
for (const id of DEPOT_MAINTAIN_PRESETS) assert.ok(enT("plugins.maa_adapter.panel.editor.preset-" + id));

for (const [field, key] of Object.entries({
    medicine_numb: "MedicineNumb",
    series_numb: "SeriesNumb",
    stage: "Stage",
    stage_1: "Stage_1",
    stage_2: "Stage_2",
    stage_3: "Stage_3",
    seriesAuto: "seriesAuto",
}))
    assert.equal(planEditorKey(field), key);
const view = buildCultivateOperatorViews({
    rows: [{ operatorId: "op", rawGoals: [{ kind: "mastery", target_id: "skill", to_level: 5 }] }],
    catalog: [
        {
            value: "op",
            label: "Operator",
            rarity: 6,
            profession: "WARRIOR",
            maxElite: 2,
            maxSkillLevel: 7,
            dataMissing: false,
            skills: [{ value: "skill", label: "Skill", maxLevel: 3, skillIndex: 1 }],
            modules: [],
        },
    ],
    progressions: [],
    showModules: false,
    t: (key, params) =>
        key.endsWith("profession.guard") ? enT(key) : key.endsWith("maaCultivateSkillName")
            ? `${params?.name} (${params?.skill})`
            : key.endsWith("maaCultivateSkill1")
              ? "Skill 1"
              : key.endsWith("maaCultivateGoalLevel2")
                ? "Level 2"
                : key,
})[0];
assert.equal(view.profession, "Guard");
const line = view.groups.find((group) => group.kind === "mastery")!.lines[0];
assert.equal(line.label, "Skill (Skill 1)");
assert.equal(line.options.find((option) => option.value === 2)?.label, "Level 2");
assert.equal(line.options.find((option) => option.value === 5)?.label, "5");
assert.equal(line.levelLabel, "5");
assert.equal(line.overLimit, true);
