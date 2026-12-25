from __future__ import annotations

from copy import deepcopy
from typing import Annotated, ClassVar, Literal
from uuid import UUID

from auto_mas_core import (
    EmulatorEntry,
    EmulatorExpect,
    GameBinding,
    Plugin,
    ScriptEntry,
)
from auto_mas_core.host.config import (
    ConfigCollection,
    ConfigGroup,
    RefDeleteAction,
    UiVisibility,
    collection,
    encrypted,
    legacy,
    ref,
    ui,
    ui_visibility,
    virtual_field,
)
from auto_mas_core.host.config_types import (
    FolderPath,
)
from auto_mas_core.host.models_config_shared import (
    none_as,
)
from pydantic import Field

from maa_adapter.config.user import MaaUserConfig


async def _clear_deleted_emulator(entry: ScriptEntry, _event) -> None:
    await entry.update(
        type(entry).model_validate(
            {"game": {"game_id": "-", "device_id": "-", "unavailable_reason": ""}}
        ),
        check_visibility=False,
    )


class MaaGameBinding(GameBinding):
    game_id: Annotated[
        UUID | Literal["-"],
        ref(
            "games",
            default="-",
            entry_types=(EmulatorEntry,),
            display_field="info.name",
            on_delete=RefDeleteAction.CUSTOM,
            on_delete_callback=_clear_deleted_emulator,
        ),
    ] = Field(default="-", description="模拟器；- 表示未选择")


class MaaConfig(ScriptEntry):
    "MAA配置"

    game: MaaGameBinding = Field(default_factory=MaaGameBinding, description="模拟器")

    @virtual_field("game.expect")
    def _get_game_expect(self) -> EmulatorExpect:
        return EmulatorExpect(
            width=1280,
            height=720,
            keep_alive=True,
            high_frame_rate=False,
            vertical_sync=False,
            display_fps=False,
            auto_rotate=False,
            vram_strategy=("auto", "perf"),
        )

    related_config: ClassVar = {}

    class InfoFields(ScriptEntry.Info):
        name: Annotated[str, legacy(group="Info", name="Name")] = Field(
            default_factory=lambda: "新 MAA 托管", description="MAA 托管名称"
        )

        path: Annotated[FolderPath, legacy(group="Info", name="Path")] = Field(
            default_factory=lambda: None, description="MAA 路径"
        )

    info: InfoFields = Field(default_factory=InfoFields)  # pyright: ignore[reportIncompatibleVariableOverride]

    class RunFields(ConfigGroup):
        task_transition_method: Annotated[
            Literal["NoAction", "ExitGame", "ExitEmulator"],
            ui(span=8),
            legacy(group="Run", name="TaskTransitionMethod"),
        ] = Field(default_factory=lambda: "ExitEmulator", description="任务切换方式")

        close_emulator_after_finish: Annotated[bool, ui(span=8)] = Field(
            default=True, description="托管正常完成后关闭模拟器"
        )

        proxy_times_limit: Annotated[
            int,
            Field(ge=0, le=9999),
            none_as(0),
            ui(span=8),
            legacy(group="Run", name="ProxyTimesLimit"),
        ] = Field(default_factory=lambda: 0, description="代理次数限制")

        hard_time_limit: Annotated[
            int,
            Field(ge=1, le=9999),
            none_as(1),
            ui(span=8),
            legacy(group="Run", name="HardTimeLimit"),
        ] = Field(
            default_factory=lambda: 120,
            description="单账号运行总时限（分钟），包含等待和全部重试",
        )

        annihilation_time_limit: Annotated[
            int,
            Field(ge=1, le=9999),
            none_as(1),
            ui(span=8),
            legacy(group="Run", name="AnnihilationTimeLimit"),
        ] = Field(
            default_factory=lambda: 40,
            description="剿灭时间限制（分钟）",
        )

        routine_time_limit: Annotated[
            int,
            Field(ge=1, le=9999),
            none_as(1),
            ui(span=8),
            legacy(group="Run", name="RoutineTimeLimit"),
        ] = Field(
            default_factory=lambda: 10,
            description="日常时间限制（分钟）",
        )

        run_times_limit: Annotated[
            int,
            Field(ge=1, le=9999),
            none_as(1),
            ui(span=8),
            legacy(group="Run", name="RunTimesLimit"),
        ] = Field(default_factory=lambda: 3, description="运行次数限制")

        failure_replay_enabled: Annotated[bool, ui(span=8)] = Field(
            default=False, description="OBS 失败回放"
        )

        if_check_game_update: Annotated[
            bool, legacy(group="Run", name="IfCheckGameUpdate")
        ] = Field(
            default_factory=lambda: False, description="是否在启动 MAA 前检查游戏更新"
        )

        if_auto_install_game_apk: Annotated[
            bool, legacy(group="Run", name="IfAutoInstallGameApk")
        ] = Field(
            default_factory=lambda: False,
            description="是否允许自动下载并安装游戏安装包（仅官服）",
        )

        game_update_time_limit: Annotated[
            int,
            Field(ge=1, le=9999),
            none_as(1),
            legacy(group="Run", name="GameUpdateTimeLimit"),
        ] = Field(
            default_factory=lambda: 60,
            description="游戏更新时间限制（分钟）",
        )

    run: RunFields = Field(default_factory=RunFields)

    @ui_visibility("run.failure_replay_enabled")
    def _failure_replay_visibility(self) -> UiVisibility:
        return (
            UiVisibility.SHOW
            if Plugin.services.get("obs.save_replay") is not None
            else UiVisibility.HIDE
        )

    class UpdateFields(ConfigGroup):
        package_mode: Annotated[
            Literal["full", "incremental"], legacy(group="Update", name="PackageMode")
        ] = Field(
            default="full",
            description="更新方式：全量或优先增量；增量依赖完整且匹配的基线，必要时回退全量。",
        )
        takeover_migration_version: Annotated[
            int,
            Field(ge=0, le=1),
            ui(visibility=UiVisibility.HIDE),
            legacy(group="Update", name="TakeoverMigrationVersion"),
        ] = Field(default=1, description="更新接管一次性迁移版本")

        mirror_chyan_cdk: Annotated[
            str, encrypted(), legacy(group="Update", name="MirrorChyanCDK")
        ] = Field(
            default_factory=lambda: "",
            description="本托管的 Mirror 酱 CDK（加密存储，留空回退 MAS 全局配置）",
        )
        takeover_enabled: Annotated[
            bool, legacy(group="Update", name="TakeoverEnabled")
        ] = Field(
            default_factory=lambda: False,
            description="是否接管 MAA 本体与资源更新（关=完全由 MAA 自行处理）",
        )
        channel: Annotated[
            Literal["stable", "beta"], legacy(group="Update", name="Channel")
        ] = Field(
            default_factory=lambda: "stable", description="MAA 更新通道：正式版或公测版"
        )
        channel_migration_version: Annotated[
            int,
            Field(ge=0, le=1),
            ui(visibility=UiVisibility.HIDE),
            legacy(group="Update", name="ChannelMigrationVersion"),
        ] = Field(default=1, description="更新通道一次性迁移版本")

    updates: UpdateFields = Field(default_factory=UpdateFields)
    # collection 在运行时将类型域限定为 MaaUserConfig；可变泛型的继承检查不表达该约束。
    users: Annotated[
        ConfigCollection[MaaUserConfig], legacy(group="", name="UserData")
    ] = collection(MaaUserConfig)  # pyright: ignore[reportIncompatibleVariableOverride]

    @classmethod
    def normalize_payload(cls, data):
        """统一历史账号类型标签，集合名由 legacy 处理。"""
        data = deepcopy(data)
        users = data.get("users", data.get("UserData", {}))
        for item in users.get("order", []):
            if item.get("type") == "MaaPluginUserConfig":
                item["type"] = "MaaUserConfig"
        return data

    async def _activate_from_payload(self, payload, *, regenerate_uuids=False):
        """将兼容后的账号集合结构交给配置框架，激活脚本节点及用户集合。"""
        await super()._activate_from_payload(
            type(self).normalize_payload(payload), regenerate_uuids=regenerate_uuids
        )
