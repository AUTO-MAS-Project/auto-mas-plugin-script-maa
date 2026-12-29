from __future__ import annotations

import json
from copy import deepcopy
from datetime import datetime, tzinfo
from pathlib import Path
from typing import Annotated, Any, ClassVar, Literal, Self, cast
from uuid import UUID

from auto_mas_core import AccountGameBinding, TagItem, UserEntry
from auto_mas_core.host.config import (
    ConfigCollection,
    ConfigEntry,
    ConfigGroup,
    FieldChangeEvent,
    Trigger,
    UiVisibility,
    Virtual,
    collection,
    config_manager,
    encrypted,
    legacy,
    ref,
    trigger,
    trigger_field,
    tz,
    ui,
    ui_visibility,
    virtual_field,
)
from auto_mas_core.host.config_errors import ReportableError
from auto_mas_core.host.config_types import (
    FilePath,
    JsonDictString,
    JsonListString,
    WindowsNameString,
)
from auto_mas_core.host.models_config_queue import Webhook
from auto_mas_core.host.models_config_shared import (
    none_as,
)
from auto_mas_core.host.task_proxy_helpers import (
    CONFIG_BASE_NATIVE,
    CONFIG_BASE_SHARED,
    read_config_base,
)
from auto_mas_core.host.utils import UTC4, is_remote_request, process_platform
from auto_mas_core.host.utils import constants as _utils_constants
from pydantic import AfterValidator, Field, model_validator

from maa_adapter.config.fields import DepotQuotaNumb, SeriesNumbValue, StageCode
from maa_adapter.config.migration import migrate_maa_stamina_pipeline
from maa_adapter.config.plan import MaaPlanConfig
from maa_adapter.constants import (
    MAA_STAGE_KEY,
    RESOURCE_STAGE_INFO,
    get_game_day_tz,
)


# 专项自行生成账号标签，不依赖宿主私有展示函数。
def _tag_notes(config: Any) -> dict:
    """备注标签。"""
    notes = config.info.notes
    return {
        "text": (f"备注：{notes}" if len(notes) <= 20 else f"备注：{notes[:20]}..."),
        "color": "default",
    }


def _tag_proxy(config: Any, label: str = "日常", tz: tzinfo = UTC4) -> dict:
    """上次代理标签（默认使用东4区时间，tz 为游戏日时区），label 区分日常/任务文案。"""
    if (
        config.data.last_proxy_date.astimezone(tz).date() == datetime.now(tz=tz).date()
        and config.data.proxy_times > 0
    ):
        return {"text": f"{label}：已代理{config.data.proxy_times}次", "color": "green"}
    return {"text": f"{label}：未代理", "color": "orange"}


def _tag_remained_days(config: Any) -> dict:
    """剩余天数标签。"""
    remained_day = config.info.remained_day
    if remained_day == -1:
        tag_color = "default"
    elif remained_day == 0:
        tag_color = "red"
    elif remained_day <= 3:
        tag_color = "orange"
    elif remained_day <= 7:
        tag_color = "yellow"
    elif remained_day <= 30:
        tag_color = "blue"
    else:
        tag_color = "green"
    return {
        "text": (
            f"剩余天数：{remained_day}天" if remained_day >= 0 else "剩余天数：无期限"
        ),
        "color": tag_color,
    }


def _cultivate_revision(value: str) -> str:
    revision = json.loads(value).get("revision")
    if type(revision) is not int or revision < 0:
        raise ValueError("养成目标编辑版本必须是非负整数")
    return json.dumps({"revision": revision}, separators=(",", ":"))


class MaaUserConfig(UserEntry):
    """所有账号共用托管的模拟器，旧账号绑定不参与订阅。"""

    game: Annotated[AccountGameBinding, ui(visibility=UiVisibility.HIDE)] = Field(
        default_factory=AccountGameBinding
    )

    @model_validator(mode="before")
    @classmethod
    def _prepare_input(cls, value):
        # 旧小写 info 是框架元数据，来源和覆写的实际值保存在大写 Info。
        if isinstance(value, dict) and any(key in value for key in ("Info", "Notify")):
            value = deepcopy(value)
            metadata = value.get("info")
            if isinstance(metadata, dict) and isinstance(value.get("Info"), dict):
                for old, current in (
                    ("Base", "mode"),
                    ("IfQuickConfig", "if_quick_config"),
                ):
                    if old in value["Info"]:
                        metadata.pop(current, None)
            # 旧基类附带的默认通知配置不参与专项通知，实际设置在旧专项分组中。
            if "Notify" in value:
                value.pop("notify", None)
        return super()._prepare_input(value)

    class Action(ConfigGroup):
        open_config_folder: Annotated[Trigger, ui(action_ref="@config_source")] = (
            trigger(timeout=30, description="打开配置文件夹")
        )

    action: Action = Field(default_factory=Action, description="账号配置操作")

    @ui_visibility("action.open_config_folder")
    def _open_config_folder_visibility(self) -> UiVisibility:
        return (
            UiVisibility.SHOW
            if not is_remote_request() and self.info.config_path
            else UiVisibility.HIDE
        )

    @trigger_field("action.open_config_folder")
    async def open_config_folder(self) -> None:
        directory = self.info.config_path
        if not directory:
            raise ReportableError("账号尚未提供可用的配置目录")
        try:
            folder = Path(directory)
            folder.mkdir(parents=True, exist_ok=True)
            await process_platform.platform_process.open_protocol(str(folder))
        except OSError as error:
            raise ReportableError("无法打开配置目录，请检查路径和访问权限") from error

    @ui_visibility("info.script_before_task")
    def _before_script_visibility(self) -> UiVisibility:
        return (
            UiVisibility.SHOW
            if self.info.if_script_before_task
            else UiVisibility.DISABLE
        )

    @ui_visibility("info.script_after_task")
    def _after_script_visibility(self) -> UiVisibility:
        return (
            UiVisibility.SHOW
            if self.info.if_script_after_task
            else UiVisibility.DISABLE
        )

    @ui_visibility("info.config_path")
    def _config_path_visibility(self) -> UiVisibility:
        """来源路径与运行元数据不作为专项账号的表单设置。"""
        return UiVisibility.HIDE

    @ui_visibility("info.proxy_status")
    def _proxy_status_visibility(self) -> UiVisibility:
        return UiVisibility.HIDE

    @ui_visibility("info.last_result")
    def _last_result_visibility(self) -> UiVisibility:
        return UiVisibility.HIDE

    @ui_visibility("info.plan_id")
    def _plan_id_visibility(self) -> UiVisibility:
        return UiVisibility.HIDE

    related_config: ClassVar = {}
    # 插件启用时注入：按区服只读缓存取当期活动关卡，未启用时没有活动标签。
    activity_stage_reader: ClassVar = None

    class DataFields(ConfigGroup):
        def _game_day_timezone(self):
            """按当前账号服务器读取游戏日时间，不改变保存的 UTC 时刻。"""
            return get_game_day_tz(self.__dict__["_entry"].info.server)

        annihilation_completed_week: Annotated[
            str, none_as(""), legacy(group="Data", name="AnnihilationCompletedWeek")
        ] = Field(
            default_factory=lambda: "2000-W01",
            description='剿灭达到周上限或未解锁代理指挥时的 ISO 周（形如 "2026-W34"）',
        )

        cultivate_notice: Annotated[
            str, legacy(group="Data", name="CultivateNotice")
        ] = Field(
            default_factory=lambda: "",
            description="养成接管提示（注入时写入，供前端展示接管态；空 = 未接管）",
        )

        cultivate_target_result: Annotated[
            dict[str, str], ui(visibility=UiVisibility.DISABLE)
        ] = Field(default_factory=dict, description="执行产生的养成目标同步结果")

        custom_infrast: Annotated[
            JsonDictString,
            ui(visibility=UiVisibility.HIDE),
            legacy(group="Data", name="CustomInfrast"),
        ] = Field(default_factory=lambda: "{ }", description="自定义基建配置")

        green_ticket_store_month: Annotated[
            datetime | None,
            tz(_utils_constants.UTC4),
            ui(widget="datetime", format="hms"),
            legacy(group="Data", name="GreenTicketStoreMonth"),
        ] = Field(
            default=None,
            description="上次完成绿票商店购买的完整时间，按 UTC+4 判断月份；空值表示尚未完成",
        )

        infrast_plan_index: Annotated[
            int,
            Field(ge=0, le=9999),
            ui(visibility=UiVisibility.HIDE),
            legacy(group="Data", name="InfrastPlanIndex"),
        ] = Field(
            default_factory=lambda: 0,
            description="无时段排班表下一班的索引：每账号一份、由 MAS 在基建换班完成后推进； 带时段表交 MAA 按时段选班，不读它",
        )

        last_proxy_date: Annotated[
            datetime,
            tz(_game_day_timezone),
            ui(format="date"),
            ui(visibility=UiVisibility.HIDE),
            legacy(group="Data", name="LastProxyDate"),
        ] = Field(
            default_factory=lambda: datetime(2000, 1, 1, tzinfo=_utils_constants.UTC4),
            description="上次代理日期",
        )

        last_res_version: Annotated[
            str, legacy(group="Data", name="LastResVersion")
        ] = Field(
            default_factory=lambda: "",
            description="上次成功代理时服务端的游戏资源版本，用于识别待下载的资源热更新",
        )

        proxy_times: Annotated[
            int,
            Field(ge=0, le=9999),
            ui(visibility=UiVisibility.HIDE),
            legacy(group="Data", name="ProxyTimes"),
        ] = Field(default_factory=lambda: 0, description="代理次数")

        stamina_pipeline_backup: Annotated[
            JsonDictString, legacy(group="Data", name="StaminaPipelineBackup")
        ] = Field(
            description="理智流程升级前完整账号配置 JSON", default_factory=lambda: "{}"
        )

        stamina_pipeline_version: Annotated[
            int, Field(ge=0, le=1), legacy(group="Data", name="StaminaPipelineVersion")
        ] = Field(
            default_factory=lambda: 1,
            description="理智流程配置迁移版本与升级前完整账号配置（关闭的旧计划仍可找回）",
        )

    data: DataFields = Field(default_factory=DataFields)

    class InfoFields(UserEntry.Info):
        config_path: Virtual[str] = None

        mode: Annotated[
            Literal["shared", "independent", "native"],
            legacy(
                group="Info",
                name="Mode",
                convert=_utils_constants.normalize_base_source,
            ),
            legacy(group="Info", name="Base"),
        ] = Field(
            default_factory=lambda: "shared",
            description="base 来源（shared=共享/independent=独立/native=原生）",
        )

        id: Annotated[str, legacy(group="Info", name="Id")] = Field(
            default_factory=lambda: "", description="账号 ID"
        )

        if_quick_config: Annotated[bool, legacy(group="Info", name="IfQuickConfig")] = (
            Field(
                default_factory=lambda: True,
                description="是否启用覆写常规配置（与配置来源独立，按账号保存）",
            )
        )

        if_script_after_task: Annotated[
            bool, legacy(group="Info", name="IfScriptAfterTask")
        ] = Field(default_factory=lambda: False, description="任务后执行脚本")

        if_script_before_task: Annotated[
            bool, legacy(group="Info", name="IfScriptBeforeTask")
        ] = Field(default_factory=lambda: False, description="任务前执行脚本")

        name: Annotated[WindowsNameString, legacy(group="Info", name="Name")] = Field(
            default_factory=lambda: "新账号", description="账号名称"
        )

        notes: Annotated[
            str, ui(widget="textarea"), legacy(group="Info", name="Notes")
        ] = Field(default_factory=lambda: "无", description="备注")

        password: Annotated[str, encrypted(), legacy(group="Info", name="Password")] = (
            Field(default_factory=lambda: "", description="密码")
        )
        remained_day: Annotated[
            int,
            Field(ge=-1, le=9999),
            none_as(-1),
            legacy(group="Info", name="RemainedDay"),
        ] = Field(default_factory=lambda: -1, description="剩余天数")

        script_after_task: Annotated[
            FilePath, legacy(group="Info", name="ScriptAfterTask")
        ] = Field(description="任务后脚本路径", default_factory=lambda: None)

        script_before_task: Annotated[
            FilePath, legacy(group="Info", name="ScriptBeforeTask")
        ] = Field(description="任务前脚本路径", default_factory=lambda: None)

        server: Annotated[
            Literal["Official", "Bilibili", "YoStarEN", "YoStarJP", "YoStarKR", "txwy"],
            legacy(group="Info", name="Server"),
        ] = Field(default_factory=lambda: "Official", description="游戏服务器")

        enabled: Annotated[bool, legacy(group="Info", name="Status")] = Field(
            default_factory=lambda: True, description="是否启用"
        )

        tags: Annotated[Virtual[list[TagItem]], legacy(group="Info", name="Tag")] = (
            Field(
                default_factory=lambda: None,
                description="账号标签信息（虚拟字段，供前端显示）",
            )
        )

    info: InfoFields = Field(default_factory=InfoFields)  # pyright: ignore[reportIncompatibleVariableOverride]

    class NotifyFields(UserEntry.Notify):
        if_send_statistic: Annotated[
            bool,
            legacy(group="Notify", name="IfSendStatistic"),
            ui(visibility=lambda entry: entry._notify_visibility()),
        ] = Field(default=False, description="是否发送统计信息")

        if_send_six_star: Annotated[
            bool,
            legacy(group="Notify", name="IfSendSixStar"),
            ui(visibility=lambda entry: entry._notify_visibility()),
        ] = Field(default=False, description="是否发送六星通知")

    notify: NotifyFields = Field(default_factory=NotifyFields)  # pyright: ignore[reportIncompatibleVariableOverride]

    class StageFields(ConfigGroup):
        medicine_numb: Annotated[
            int,
            Field(ge=0, le=9999),
            legacy(group="Info", name="MedicineNumb"),
            none_as(0),
            legacy(group="Stage", name="MedicineNumb"),
        ] = Field(default_factory=lambda: 0, description="理智药数量")

        series_numb: Annotated[
            SeriesNumbValue,
            legacy(group="Info", name="SeriesNumb"),
            legacy(group="Stage", name="SeriesNumb"),
        ] = Field(default_factory=lambda: "0", description="代理倍率")

        stage: Annotated[
            StageCode,
            legacy(group="Info", name="Stage"),
            legacy(group="Stage", name="Stage"),
        ] = Field(default_factory=lambda: "-", description="主关卡")

        stage_mode: Annotated[
            UUID | str,
            ref(
                "PlanConfig",
                default="Fixed",
                allow_values=("Fixed",),
                entry_types=(MaaPlanConfig,),
                display_field="info.name",
            ),
            legacy(group="Info", name="StageMode"),
            legacy(group="Stage", name="StageMode"),
        ] = Field(
            default_factory=lambda: "Fixed",
            description="关卡模式（Fixed 或关卡计划表 UUID）",
        )

        stage_1: Annotated[
            StageCode,
            legacy(group="Info", name="Stage_1"),
            legacy(group="Stage", name="Stage_1"),
        ] = Field(default_factory=lambda: "-", description="备选关卡 1")

        stage_2: Annotated[
            StageCode,
            legacy(group="Info", name="Stage_2"),
            legacy(group="Stage", name="Stage_2"),
        ] = Field(default_factory=lambda: "-", description="备选关卡 2")

        stage_3: Annotated[
            StageCode,
            legacy(group="Info", name="Stage_3"),
            legacy(group="Stage", name="Stage_3"),
        ] = Field(default_factory=lambda: "-", description="备选关卡 3")

    stage: StageFields = Field(default_factory=StageFields)

    class TaskFields(ConfigGroup):
        activity_medicine_numb: Annotated[
            int,
            Field(ge=0, le=9999),
            legacy(group="Info", name="MedicineNumb"),
            none_as(0),
            legacy(group="Task", name="ActivityMedicineNumb"),
        ] = Field(
            default_factory=lambda: 0,
            description="活动关优先任务吃理智药数量",
        )

        activity_stage_index: Annotated[
            int,
            Field(ge=1, le=9999),
            none_as(1),
            legacy(group="Task", name="ActivityStageIndex"),
        ] = Field(
            default_factory=lambda: 1,
            description="优先刷取的活动关卡序号",
        )

        annihilation: Annotated[
            Literal[
                "Close",
                "Annihilation",
                "Chernobog@Annihilation",
                "LungmenOutskirts@Annihilation",
                "LungmenDowntown@Annihilation",
            ],
            legacy(group="Info", name="Annihilation"),
            legacy(group="Task", name="Annihilation"),
        ] = Field(default_factory=lambda: "Annihilation", description="剿灭模式")

        annihilation_start_weekday: Annotated[
            Literal[
                "Monday",
                "Tuesday",
                "Wednesday",
                "Thursday",
                "Friday",
                "Saturday",
                "Sunday",
            ],
            legacy(group="Info", name="AnnihilationStartWeekday"),
            legacy(group="Task", name="AnnihilationStartWeekday"),
        ] = Field(default_factory=lambda: "Monday", description="剿灭开始星期")

        cultivate_auto_raise: Annotated[
            bool, legacy(group="Task", name="CultivateAutoRaise")
        ] = Field(
            default_factory=lambda: False, description="是否注入 MAA 原生干员培养任务"
        )

        cultivate_all_owned: Annotated[
            bool, legacy(group="Task", name="CultivateAllOwned")
        ] = Field(
            default_factory=lambda: False,
            description="是否托管全部已有干员，按森空岛练度补充精二与技能七级目标",
        )

        cultivate_skip_during_activity: Annotated[
            bool, legacy(group="Task", name="CultivateSkipDuringActivity")
        ] = Field(default_factory=lambda: False, description="活动期间是否跳过养成计划")

        cultivate_skip_during_resource_collection: Annotated[
            bool, legacy(group="Task", name="CultivateSkipDuringResourceCollection")
        ] = Field(
            default_factory=lambda: False, description="资源收集期是否跳过养成计划"
        )

        cultivate_monthly_card: Annotated[
            bool, legacy(group="Task", name="CultivateMonthlyCard")
        ] = Field(
            default_factory=lambda: False,
            description="预计材料时间是否计入月卡每日额外 80 理智，仅用于估算",
        )

        cultivate_skland_account: Annotated[
            str, legacy(group="Task", name="CultivateSklandAccount")
        ] = Field(
            default_factory=lambda: "",
            description="森空岛绑定：签到账号组 UUID（凭据引用，凭据本体只存签到域）",
        )

        cultivate_skland_uid: Annotated[
            str, legacy(group="Task", name="CultivateSklandUid")
        ] = Field(
            default_factory=lambda: "",
            description="森空岛绑定：绑定角色的游戏 uid（非森空岛 userId）",
        )

        depot_maintain_medicine_numb: Annotated[
            DepotQuotaNumb, legacy(group="Task", name="DepotMaintainMedicineNumb")
        ] = Field(
            default_factory=lambda: None,
            description="普通库存保持每条计划使用理智药数量；留空沿用 MAA 配置",
        )

        depot_maintain_stone_numb: Annotated[
            DepotQuotaNumb, legacy(group="Task", name="DepotMaintainStoneNumb")
        ] = Field(
            default_factory=lambda: None,
            description="普通库存保持每条计划使用源石数量；留空沿用 MAA 配置",
        )

        cultivate_medicine_numb: Annotated[
            DepotQuotaNumb, legacy(group="Task", name="CultivateMedicineNumb")
        ] = Field(
            default_factory=lambda: None,
            description="干员养成每条计划使用理智药数量；留空沿用 MAA 配置",
        )

        cultivate_stone_numb: Annotated[
            DepotQuotaNumb, legacy(group="Task", name="CultivateStoneNumb")
        ] = Field(
            default_factory=lambda: None,
            description="干员养成每条计划使用源石数量；留空沿用 MAA 配置",
        )

        cultivate_targets: Annotated[
            JsonListString, legacy(group="Task", name="CultivateTargets")
        ] = Field(default_factory=lambda: "[]", description="干员养成目标")

        # Like cultivate_targets, this is user-owned JSON input, not a task
        # result. It changes only when the target editor makes a real edit.
        cultivate_target_revision: Annotated[
            JsonDictString, AfterValidator(_cultivate_revision)
        ] = Field(
            default_factory=lambda: '{"revision":0}', description="养成目标编辑版本"
        )

        depot_maintain_plans: Annotated[
            JsonListString, legacy(group="Task", name="DepotMaintainPlans")
        ] = Field(
            default_factory=lambda: (
                '[{"Stage":"PR-A-1","DropId":"3261","DropCount":20},{"Stage":"PR-A-1","DropId":"3231","DropCount":20},{"Stage":"PR-B-1","DropId":"3251","DropCount":20},{"Stage":"PR-B-1","DropId":"3241","DropCount":20},{"Stage":"PR-C-1","DropId":"3211","DropCount":20},{"Stage":"PR-C-1","DropId":"3271","DropCount":20},{"Stage":"PR-D-1","DropId":"3221","DropCount":20},{"Stage":"PR-D-1","DropId":"3281","DropCount":20},{"Stage":"PR-A-2","DropId":"3262","DropCount":20},{"Stage":"PR-A-2","DropId":"3232","DropCount":20},{"Stage":"PR-B-2","DropId":"3252","DropCount":20},{"Stage":"PR-B-2","DropId":"3242","DropCount":20},{"Stage":"PR-C-2","DropId":"3212","DropCount":20},{"Stage":"PR-C-2","DropId":"3272","DropCount":20},{"Stage":"PR-D-2","DropId":"3222","DropCount":20},{"Stage":"PR-D-2","DropId":"3282","DropCount":20},{"Stage":"CE-6","DropId":"4001","DropCount":2000000},{"Stage":"AP-5","DropId":"4006","DropCount":5000},{"Stage":"CA-5","DropId":"3303","DropCount":200}]'
            ),
            description="库存保持计划（覆写常规配置面板维护；MAA 侧同名 PlanList 为透传载体）",
        )

        event_depot_maintain_plans: Annotated[
            JsonListString, legacy(group="Task", name="EventDepotMaintainPlans")
        ] = Field(
            default_factory=lambda: (
                '[{"StageType":"all","DropCount":999,"OrundumDropCount":9999}]'
            ),
            description="活动库存保持计划，保存材料关序号及目标库存，运行时解析当前活动",
        )

        event_depot_maintain_medicine_numb: Annotated[
            DepotQuotaNumb, legacy(group="Task", name="EventDepotMaintainMedicineNumb")
        ] = Field(
            default_factory=lambda: None,
            description="活动库存保持每条计划使用理智药数量；留空沿用 MAA 配置",
        )

        event_depot_maintain_stone_numb: Annotated[
            DepotQuotaNumb, legacy(group="Task", name="EventDepotMaintainStoneNumb")
        ] = Field(
            default_factory=lambda: None,
            description="活动库存保持每条计划使用源石数量；留空沿用 MAA 配置",
        )

        if_activity_first: Annotated[
            bool, legacy(group="Task", name="IfActivityFirst")
        ] = Field(default_factory=lambda: False, description="活动期间是否优先刷活动关")

        if_award: Annotated[bool, legacy(group="Task", name="IfAward")] = Field(
            default_factory=lambda: True, description="是否领取奖励"
        )

        if_cultivate: Annotated[bool, legacy(group="Task", name="IfCultivate")] = Field(
            default_factory=lambda: False, description="是否干员养成"
        )

        if_depot_maintain: Annotated[
            bool, legacy(group="Task", name="IfDepotMaintain")
        ] = Field(default_factory=lambda: True, description="是否库存保持")

        if_event_depot_maintain: Annotated[
            bool, legacy(group="Task", name="IfEventDepotMaintain")
        ] = Field(default_factory=lambda: True, description="是否启用活动关均衡理智")

        if_fight: Annotated[bool, legacy(group="Task", name="IfFight")] = Field(
            default_factory=lambda: True, description="是否理智作战"
        )

        if_green_ticket_store: Annotated[
            bool, legacy(group="Task", name="IfGreenTicketStore")
        ] = Field(
            default_factory=lambda: False, description="是否每月自动购买一次绿票商店"
        )

        if_infrast: Annotated[bool, legacy(group="Task", name="IfInfrast")] = Field(
            default_factory=lambda: True, description="是否基建换班"
        )

        if_mall: Annotated[bool, legacy(group="Task", name="IfMall")] = Field(
            default_factory=lambda: True, description="是否信用收支"
        )

        if_recruit: Annotated[bool, legacy(group="Task", name="IfRecruit")] = Field(
            default_factory=lambda: True, description="是否公开招募"
        )

        if_start_up: Annotated[bool, legacy(group="Task", name="IfStartUp")] = Field(
            default_factory=lambda: True, description="是否自动唤醒"
        )

        if_switch_theme: Annotated[bool, legacy(group="Task", name="IfSwitchTheme")] = (
            Field(
                default_factory=lambda: False,
                description="是否更换主题（主题名称在 MAA 侧配置，MAS 仅透传）",
            )
        )

        infrast_mode: Annotated[
            Literal["Normal", "Rotation", "Custom"],
            legacy(group="Info", name="InfrastMode"),
            legacy(group="Task", name="InfrastMode"),
        ] = Field(default_factory=lambda: "Normal", description="基建模式")

        infrast_name: Annotated[
            Virtual[str],
            legacy(group="Info", name="InfrastName"),
            legacy(group="Task", name="InfrastName"),
        ] = Field(default_factory=lambda: None, description="基建配置名称")

    task: TaskFields = Field(default_factory=TaskFields)
    custom_webhooks: Annotated[
        ConfigCollection[Webhook], legacy(group="", name="Notify_CustomWebhooks")
    ] = collection(Webhook)

    def getInfrastName(self) -> str:
        """从当前基建模式和已保存的原生基建资料提取可展示名称，无配置时返回对应提示。"""
        if self.task.infrast_mode != "Custom":
            return "未使用自定义基建模式"
        infrast_data = json.loads(self.data.custom_infrast)
        if (
            infrast_data.get("title", "文件标题") != "文件标题"
            and infrast_data.get("description", "文件描述") != "文件描述"
        ):
            return f"{infrast_data['title']} - {infrast_data['description']}"
        elif infrast_data.get("title", "文件标题") != "文件标题":
            return str(infrast_data["title"])
        elif infrast_data.get("id", None):
            return str(infrast_data["id"])
        else:
            return "未命名自定义基建"

    def getTags(self) -> list[dict[str, str]]:
        """生成账号摘要标签。"""
        tags = []
        tags.append(_tag_proxy(self, tz=get_game_day_tz(self.info.server)))
        tags.append(_tag_remained_days(self))
        if not self.info.if_quick_config:
            tags.append(_tag_notes(self))
            return tags

        infrast_mode = self.task.infrast_mode
        if self.task.if_infrast:
            if infrast_mode == "Normal":
                infrast_text = "基建：常规"
            elif infrast_mode == "Rotation":
                infrast_text = "基建：轮换"
            elif infrast_mode == "Custom":
                infrast_text = f"基建：{(self.getInfrastName() if len(self.getInfrastName()) < 10 else self.getInfrastName()[:10] + '...')}"
            else:
                infrast_text = "基建：开启"
            tags.append({"text": infrast_text, "color": "purple"})
        else:
            tags.append({"text": "基建：关闭", "color": "red"})
        plan_data = {
            stage_key: self.get_stage_zh(getattr(self.stage, stage_key))
            for stage_key in MAA_STAGE_KEY[2:]
        }
        tag_color = "blue"
        if self.stage.stage_mode != "Fixed":
            plan = self.related_config["PlanConfig"][self.stage.stage_mode]
            if isinstance(plan, MaaPlanConfig):
                plan_data = {
                    stage_key: self.get_stage_zh(
                        plan.get_current_info(stage_key, server=self.info.server)
                    )
                    for stage_key in MAA_STAGE_KEY[2:]
                }
                tag_color = "green"
        activity_first = self._activity_first_stage()
        if activity_first:
            tags.append({"text": f"活动优先：{activity_first}", "color": "orange"})
        tags.append({"text": f"主关卡：{plan_data['stage']}", "color": tag_color})
        backup_stages = [
            plan_data[f"stage_{i}"]
            for i in range(1, 4)
            if plan_data[f"stage_{i}"] != "禁用"
        ]
        if backup_stages:
            tags.append(
                {"text": f"备选：{', '.join(backup_stages)}", "color": tag_color}
            )
        tags.append(_tag_notes(self))
        return tags

    def _activity_first_stage(self) -> str | None:
        """活动关均衡理智开启时，返回当期勾选的最上面一个活动关；无活动或全未勾选时为空。"""
        reader = type(self).activity_stage_reader
        if not self.task.if_event_depot_maintain or reader is None:
            return None
        from maa_adapter.cultivate.activity_inventory import (
            resolve_activity_inventory_plans,
        )

        try:
            plans, _ = resolve_activity_inventory_plans(
                self.task.event_depot_maintain_plans, reader(self.info.server)
            )
        except Exception:
            # 标签只作提示，缓存或计划异常时不显示，不影响其它标签。
            return None
        return plans[0]["Stage"] if plans else None

    @staticmethod
    def get_stage_zh(stage: str) -> str:
        """将资源关卡标识转换为简短中文名称，未找到对应条目时保留原标识。"""
        for stage_info in RESOURCE_STAGE_INFO:
            if stage_info.get("value") == stage:
                return (
                    stage_info.get("text", stage)
                    .replace("经验-6/5", "经验")
                    .replace("龙门币-6/5", "龙门币")
                    .replace("红票-5", "红票")
                    .replace("技能-5", "技能")
                    .replace("碳-5", "碳")
                )
        return stage

    @classmethod
    def normalize_payload(cls, data):
        """复制用户配置输入并执行已有体力管线迁移，避免激活过程修改调用方原始数据。"""
        data = cls._prepare_input(deepcopy(data))
        migrated_data, migrated = migrate_maa_stamina_pipeline(data)
        return migrated_data

    @virtual_field("info.tags")
    def compute_tags(self) -> list[TagItem]:
        """计算账号展示标签，生成失败时以错误文本保留诊断信息。"""
        try:
            return [TagItem(**item) for item in self.getTags()]
        except Exception as exc:
            return [TagItem(text=str(exc), color="red")]

    @virtual_field("task.infrast_name")
    def compute_Task_InfrastName(self):
        """计算基建配置展示名称，读取失败时返回错误文本供界面诊断。"""
        try:
            return self.getInfrastName()
        except Exception as exc:
            return [TagItem(text=str(exc), color="red")]

    @virtual_field("info.config_path")
    def plugin_config_path(self) -> str:
        """通过已有目录字段提供生效配置位置，不向宿主登记专项目录解析回调。"""
        from auto_mas_core import Config

        from maa_adapter.config.script import MaaConfig
        from maa_adapter.config.user_update import resolve_user_config_dir

        collection = self.parent
        script = collection.parent if collection is not None else None
        if not isinstance(script, MaaConfig):
            return ""
        if (
            read_config_base(self, CONFIG_BASE_SHARED) == CONFIG_BASE_NATIVE
            and script.info.path is None
        ):
            return ""
        return str(resolve_user_config_dir(script, self, data_path=Config.data_path))

    def _cultivate_target_basis(self) -> dict[str, str]:
        """Bind the remaining-target result to the original settings and account."""
        return {
            "source": self.task.cultivate_targets,
            "revision": self.task.cultivate_target_revision,
            "server": self.info.server,
            "player": self.info.id,
            "account": self.task.cultivate_skland_account,
            "role": self.task.cultivate_skland_uid,
        }

    def effective_cultivate_targets(self) -> str:
        result = self.data.cultivate_target_result
        if all(
            result.get(key) == value
            for key, value in self._cultivate_target_basis().items()
        ):
            return result.get("remaining", self.task.cultivate_targets)
        return self.task.cultivate_targets

    async def record_cultivate_targets(self, remaining: list[dict]) -> None:
        """Task execution updates only the result; the user's Task input stays intact."""
        result = {
            **self._cultivate_target_basis(),
            "remaining": json.dumps(remaining, ensure_ascii=False),
        }
        if self.data.cultivate_target_result == result:
            return
        self.data.cultivate_target_result = result
        await self.commit()

    async def _update_user_inputs(self, other: Self, *, check_visibility: bool) -> None:
        # An explicit target save (even equal to the original) or a change of
        # account identity starts a new plan. Full trusted restores may supply
        # their own matching result; ordinary user edits cannot write it.
        revision_edited = "cultivate_target_revision" in other.task.model_fields_set
        if (
            revision_edited
            and check_visibility
            and (
                json.loads(other.task.cultivate_target_revision)["revision"]
                <= json.loads(self.task.cultivate_target_revision)["revision"]
            )
        ):
            raise ValueError("养成目标已经修改，请重新读取后再编辑")
        reset = (
            revision_edited
            or "cultivate_targets" in other.task.model_fields_set
            or any(
                getattr(other.__dict__[group], field)
                != getattr(self.__dict__[group], field)
                for group, field in (
                    ("info", "server"),
                    ("info", "id"),
                    ("task", "cultivate_skland_account"),
                    ("task", "cultivate_skland_uid"),
                )
                if group in other.model_fields_set
                and field in other.__dict__[group].model_fields_set
            )
        )
        await super().update(other, check_visibility=check_visibility)
        if (
            reset
            and self.data.cultivate_target_result
            and "cultivate_target_result" not in other.data.model_fields_set
        ):
            self.data.cultivate_target_result = {}
            await self.commit()

    async def update(
        self, other: ConfigEntry, *, check_visibility: bool = True
    ) -> None:
        """在插件内准备用户保存所需数据，再通过既有配置更新入口提交并执行信号联动。"""
        if not check_visibility or "task" not in other.model_fields_set:
            async with config_manager.transaction():
                await self._update_user_inputs(
                    cast(Self, other), check_visibility=check_visibility
                )
            return
        from maa_adapter.config.script import MaaConfig
        from maa_adapter.config.user_update import prepare_user_update

        collection = self.parent
        script = collection.parent if collection is not None else None
        # Entry 导出是完整配置视图；保存补丁只读取明确传入的组与字段，避免默认值覆盖绑定。
        data = {
            group: {field: values.__dict__[field] for field in values.model_fields_set}
            for group in other.model_fields_set
            if isinstance(values := other.__dict__[group], ConfigGroup)
        }
        guard = await prepare_user_update(cast(MaaConfig, script), self, data=data)
        async with config_manager.transaction():
            if guard is not None:
                guard()
            await self._update_user_inputs(
                type(self).model_validate(data), check_visibility=check_visibility
            )

    @staticmethod
    async def check_native_source(sender: object, event: FieldChangeEvent) -> None:
        """原生来源变更时检查同托管其他账号，冲突由配置事务回退本次字段写入。"""
        user = cast(MaaUserConfig, sender)
        users = user.parent
        if event.value != _utils_constants.BASE_NATIVE or users is None:
            return
        if any(
            sibling.uid != user.uid
            and sibling.info.mode == _utils_constants.BASE_NATIVE
            for sibling in cast(ConfigCollection[MaaUserConfig], users).values()
        ):
            raise ValueError(
                "每个托管仅允许一个原生来源账号, 多账号请在该账号的实例管理中配置"
            )

    async def _activate_from_payload(self, payload, *, regenerate_uuids=False):
        """先迁移来源账号配置，再交给配置框架激活节点及处理标识重建。"""
        await super()._activate_from_payload(
            type(self).normalize_payload(payload), regenerate_uuids=regenerate_uuids
        )


MaaUserConfig.connect(
    MaaUserConfig.check_native_source, phase="runtime", group="info", field="mode"
)
