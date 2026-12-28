from __future__ import annotations

import calendar
from copy import deepcopy
from datetime import datetime
from typing import Annotated, Literal

from auto_mas_core import PlanEntry
from auto_mas_core.host.config import (
    ConfigGroup,
    legacy,
)
from auto_mas_core.host.models_config_shared import (
    none_as,
    schema_model,
)
from pydantic import Field, model_validator

from maa_adapter.config.fields import SeriesNumbValue, StageCode
from maa_adapter.constants import (
    game_now,
)


# Pydantic 子类重新声明并收窄字段，沿用配置模型的逐字段继承豁免。
class PlanDaysConfig(PlanEntry):
    """计划槽位以星期和 DayN 配置分组保存，按当前模式选择生效槽位。"""

    @staticmethod
    def day_group_of(day: str) -> str | None:
        """将星期名称或合法轮换天数转换为计划分组名，不支持的输入返回空值。"""
        if day.lower() in {name.lower() for name in calendar.day_name}:
            return day.lower()
        if day.isdigit() and 1 <= int(day) <= schema_model.PLAN_ROTATE_DAYS_MAX:
            return f"day{int(day)}"
        return None

    def rotate_days(self) -> int:
        """读取计划配置设定的轮换周期天数。"""
        return self.info.rotate_days

    def rotate_group(self, now: datetime) -> str:
        """按给定日期和轮换周期计算当前应采用的 Day 分组。"""
        return f"day{now.date().toordinal() % self.rotate_days() + 1}"

    def current_group(self, now: datetime) -> str:
        """按统一、每周或轮换模式选择给定时间对应的计划分组。"""
        mode = self.info.mode
        if mode == "ALL":
            return "all"
        if mode == "Weekly":
            return now.strftime("%A").lower()
        if mode == "Rotate":
            return self.rotate_group(now)
        raise ValueError("非法的计划表模式")


class MaaPlanConfig(PlanDaysConfig):
    """MAA 计划配置，由插件的 plan 页面绑定编辑。"""

    @classmethod
    def normalize_payload(cls, data):
        """展开旧 Days。ALL 和 DayN 共用字段类型，按各自槽位读取历史字段。"""
        data = deepcopy(data)
        days = data.pop("Days", None)
        if isinstance(days, dict):
            for day, values in days.items():
                group = cls.day_group_of(str(day))
                if group is not None:
                    data.setdefault(group.capitalize(), values)
        for old in (
            "ALL",
            *(f"Day{i}" for i in range(1, schema_model.PLAN_ROTATE_DAYS_MAX + 1)),
        ):
            if old not in data:
                continue
            values = data.pop(old)
            target = data.setdefault(old.lower(), {})
            for key, field in (
                ("MedicineNumb", "medicine_numb"),
                ("SeriesNumb", "series_numb"),
                ("Stage", "stage"),
                ("Stage_1", "stage_1"),
                ("Stage_2", "stage_2"),
                ("Stage_3", "stage_3"),
            ):
                if key in values:
                    target.setdefault(field, values[key])
        return data

    @model_validator(mode="before")
    @classmethod
    def _prepare_input(cls, value):
        return super()._prepare_input(
            cls.normalize_payload(value) if isinstance(value, dict) else value
        )

    async def _activate_from_payload(self, payload, *, regenerate_uuids=False):
        await super()._activate_from_payload(
            type(self).normalize_payload(payload), regenerate_uuids=regenerate_uuids
        )

    def current_game_group(self, server: str | None = None) -> str:
        """按服务器游戏日定位当前生效的计划分组。"""
        return self.current_group(game_now(server))

    def get_current_info(self, name: str, server: str | None = None):
        """按服务器游戏时间选择当前计划分组，并返回调用方指定的计划字段。"""
        group = self.current_game_group(server)
        return getattr(getattr(self, group), name)

    class ALLFields(ConfigGroup):
        medicine_numb: Annotated[int, Field(ge=0, le=9999), none_as(0)] = Field(
            description="吃理智药", default_factory=lambda: 0
        )

        series_numb: SeriesNumbValue = Field(
            description="代理倍率", default_factory=lambda: "0"
        )

        stage: StageCode = Field(description="关卡选择", default_factory=lambda: "-")

        stage_1: StageCode = Field(
            description="备选关卡 - 1", default_factory=lambda: "-"
        )

        stage_2: StageCode = Field(
            description="备选关卡 - 2", default_factory=lambda: "-"
        )

        stage_3: StageCode = Field(
            description="备选关卡 - 3", default_factory=lambda: "-"
        )

    all: ALLFields = Field(default_factory=ALLFields)

    class FridayFields(ConfigGroup):
        medicine_numb: Annotated[
            int,
            Field(ge=0, le=9999),
            none_as(0),
            legacy(group="Friday", name="MedicineNumb"),
        ] = Field(description="吃理智药", default_factory=lambda: 0)

        series_numb: Annotated[
            SeriesNumbValue, legacy(group="Friday", name="SeriesNumb")
        ] = Field(description="代理倍率", default_factory=lambda: "0")

        stage: Annotated[StageCode, legacy(group="Friday", name="Stage")] = Field(
            description="关卡选择", default_factory=lambda: "-"
        )

        stage_1: Annotated[StageCode, legacy(group="Friday", name="Stage_1")] = Field(
            description="备选关卡 - 1", default_factory=lambda: "-"
        )

        stage_2: Annotated[StageCode, legacy(group="Friday", name="Stage_2")] = Field(
            description="备选关卡 - 2", default_factory=lambda: "-"
        )

        stage_3: Annotated[StageCode, legacy(group="Friday", name="Stage_3")] = Field(
            description="备选关卡 - 3", default_factory=lambda: "-"
        )

    friday: FridayFields = Field(default_factory=FridayFields)

    day1: ALLFields = Field(default_factory=ALLFields)
    day2: ALLFields = Field(default_factory=ALLFields)
    day3: ALLFields = Field(default_factory=ALLFields)
    day4: ALLFields = Field(default_factory=ALLFields)
    day5: ALLFields = Field(default_factory=ALLFields)
    day6: ALLFields = Field(default_factory=ALLFields)
    day7: ALLFields = Field(default_factory=ALLFields)
    day8: ALLFields = Field(default_factory=ALLFields)
    day9: ALLFields = Field(default_factory=ALLFields)
    day10: ALLFields = Field(default_factory=ALLFields)
    day11: ALLFields = Field(default_factory=ALLFields)
    day12: ALLFields = Field(default_factory=ALLFields)
    day13: ALLFields = Field(default_factory=ALLFields)
    day14: ALLFields = Field(default_factory=ALLFields)
    day15: ALLFields = Field(default_factory=ALLFields)
    day16: ALLFields = Field(default_factory=ALLFields)
    day17: ALLFields = Field(default_factory=ALLFields)
    day18: ALLFields = Field(default_factory=ALLFields)
    day19: ALLFields = Field(default_factory=ALLFields)
    day20: ALLFields = Field(default_factory=ALLFields)
    day21: ALLFields = Field(default_factory=ALLFields)
    day22: ALLFields = Field(default_factory=ALLFields)
    day23: ALLFields = Field(default_factory=ALLFields)
    day24: ALLFields = Field(default_factory=ALLFields)
    day25: ALLFields = Field(default_factory=ALLFields)
    day26: ALLFields = Field(default_factory=ALLFields)
    day27: ALLFields = Field(default_factory=ALLFields)
    day28: ALLFields = Field(default_factory=ALLFields)
    day29: ALLFields = Field(default_factory=ALLFields)
    day30: ALLFields = Field(default_factory=ALLFields)
    day31: ALLFields = Field(default_factory=ALLFields)

    class InfoFields(PlanEntry.Info):
        rotate_days: Annotated[
            int, Field(ge=1, le=31), legacy(group="Info", name="RotateDays")
        ] = Field(default=7, description="多天轮换天数")
        mode: Annotated[
            Literal["ALL", "Weekly", "Rotate"], legacy(group="Info", name="Mode")
        ] = Field(default_factory=lambda: "ALL", description="计划表模式")

        name: Annotated[str, legacy(group="Info", name="Name")] = Field(
            default_factory=lambda: "新 MAA 计划表", description="计划表名称"
        )

    info: InfoFields = Field(default_factory=InfoFields)  # pyright: ignore[reportIncompatibleVariableOverride]

    class MondayFields(ConfigGroup):
        medicine_numb: Annotated[
            int,
            Field(ge=0, le=9999),
            none_as(0),
            legacy(group="Monday", name="MedicineNumb"),
        ] = Field(description="吃理智药", default_factory=lambda: 0)

        series_numb: Annotated[
            SeriesNumbValue, legacy(group="Monday", name="SeriesNumb")
        ] = Field(description="代理倍率", default_factory=lambda: "0")

        stage: Annotated[StageCode, legacy(group="Monday", name="Stage")] = Field(
            description="关卡选择", default_factory=lambda: "-"
        )

        stage_1: Annotated[StageCode, legacy(group="Monday", name="Stage_1")] = Field(
            description="备选关卡 - 1", default_factory=lambda: "-"
        )

        stage_2: Annotated[StageCode, legacy(group="Monday", name="Stage_2")] = Field(
            description="备选关卡 - 2", default_factory=lambda: "-"
        )

        stage_3: Annotated[StageCode, legacy(group="Monday", name="Stage_3")] = Field(
            description="备选关卡 - 3", default_factory=lambda: "-"
        )

    monday: MondayFields = Field(default_factory=MondayFields)

    class SaturdayFields(ConfigGroup):
        medicine_numb: Annotated[
            int,
            Field(ge=0, le=9999),
            none_as(0),
            legacy(group="Saturday", name="MedicineNumb"),
        ] = Field(description="吃理智药", default_factory=lambda: 0)

        series_numb: Annotated[
            SeriesNumbValue, legacy(group="Saturday", name="SeriesNumb")
        ] = Field(description="代理倍率", default_factory=lambda: "0")

        stage: Annotated[StageCode, legacy(group="Saturday", name="Stage")] = Field(
            description="关卡选择", default_factory=lambda: "-"
        )

        stage_1: Annotated[StageCode, legacy(group="Saturday", name="Stage_1")] = Field(
            description="备选关卡 - 1", default_factory=lambda: "-"
        )

        stage_2: Annotated[StageCode, legacy(group="Saturday", name="Stage_2")] = Field(
            description="备选关卡 - 2", default_factory=lambda: "-"
        )

        stage_3: Annotated[StageCode, legacy(group="Saturday", name="Stage_3")] = Field(
            description="备选关卡 - 3", default_factory=lambda: "-"
        )

    saturday: SaturdayFields = Field(default_factory=SaturdayFields)

    class SundayFields(ConfigGroup):
        medicine_numb: Annotated[
            int,
            Field(ge=0, le=9999),
            none_as(0),
            legacy(group="Sunday", name="MedicineNumb"),
        ] = Field(description="吃理智药", default_factory=lambda: 0)

        series_numb: Annotated[
            SeriesNumbValue, legacy(group="Sunday", name="SeriesNumb")
        ] = Field(description="代理倍率", default_factory=lambda: "0")

        stage: Annotated[StageCode, legacy(group="Sunday", name="Stage")] = Field(
            description="关卡选择", default_factory=lambda: "-"
        )

        stage_1: Annotated[StageCode, legacy(group="Sunday", name="Stage_1")] = Field(
            description="备选关卡 - 1", default_factory=lambda: "-"
        )

        stage_2: Annotated[StageCode, legacy(group="Sunday", name="Stage_2")] = Field(
            description="备选关卡 - 2", default_factory=lambda: "-"
        )

        stage_3: Annotated[StageCode, legacy(group="Sunday", name="Stage_3")] = Field(
            description="备选关卡 - 3", default_factory=lambda: "-"
        )

    sunday: SundayFields = Field(default_factory=SundayFields)

    class ThursdayFields(ConfigGroup):
        medicine_numb: Annotated[
            int,
            Field(ge=0, le=9999),
            none_as(0),
            legacy(group="Thursday", name="MedicineNumb"),
        ] = Field(description="吃理智药", default_factory=lambda: 0)

        series_numb: Annotated[
            SeriesNumbValue, legacy(group="Thursday", name="SeriesNumb")
        ] = Field(description="代理倍率", default_factory=lambda: "0")

        stage: Annotated[StageCode, legacy(group="Thursday", name="Stage")] = Field(
            description="关卡选择", default_factory=lambda: "-"
        )

        stage_1: Annotated[StageCode, legacy(group="Thursday", name="Stage_1")] = Field(
            description="备选关卡 - 1", default_factory=lambda: "-"
        )

        stage_2: Annotated[StageCode, legacy(group="Thursday", name="Stage_2")] = Field(
            description="备选关卡 - 2", default_factory=lambda: "-"
        )

        stage_3: Annotated[StageCode, legacy(group="Thursday", name="Stage_3")] = Field(
            description="备选关卡 - 3", default_factory=lambda: "-"
        )

    thursday: ThursdayFields = Field(default_factory=ThursdayFields)

    class TuesdayFields(ConfigGroup):
        medicine_numb: Annotated[
            int,
            Field(ge=0, le=9999),
            none_as(0),
            legacy(group="Tuesday", name="MedicineNumb"),
        ] = Field(description="吃理智药", default_factory=lambda: 0)

        series_numb: Annotated[
            SeriesNumbValue, legacy(group="Tuesday", name="SeriesNumb")
        ] = Field(description="代理倍率", default_factory=lambda: "0")

        stage: Annotated[StageCode, legacy(group="Tuesday", name="Stage")] = Field(
            description="关卡选择", default_factory=lambda: "-"
        )

        stage_1: Annotated[StageCode, legacy(group="Tuesday", name="Stage_1")] = Field(
            description="备选关卡 - 1", default_factory=lambda: "-"
        )

        stage_2: Annotated[StageCode, legacy(group="Tuesday", name="Stage_2")] = Field(
            description="备选关卡 - 2", default_factory=lambda: "-"
        )

        stage_3: Annotated[StageCode, legacy(group="Tuesday", name="Stage_3")] = Field(
            description="备选关卡 - 3", default_factory=lambda: "-"
        )

    tuesday: TuesdayFields = Field(default_factory=TuesdayFields)

    class WednesdayFields(ConfigGroup):
        medicine_numb: Annotated[
            int,
            Field(ge=0, le=9999),
            none_as(0),
            legacy(group="Wednesday", name="MedicineNumb"),
        ] = Field(description="吃理智药", default_factory=lambda: 0)

        series_numb: Annotated[
            SeriesNumbValue, legacy(group="Wednesday", name="SeriesNumb")
        ] = Field(description="代理倍率", default_factory=lambda: "0")

        stage: Annotated[StageCode, legacy(group="Wednesday", name="Stage")] = Field(
            description="关卡选择", default_factory=lambda: "-"
        )

        stage_1: Annotated[StageCode, legacy(group="Wednesday", name="Stage_1")] = (
            Field(description="备选关卡 - 1", default_factory=lambda: "-")
        )

        stage_2: Annotated[StageCode, legacy(group="Wednesday", name="Stage_2")] = (
            Field(description="备选关卡 - 2", default_factory=lambda: "-")
        )

        stage_3: Annotated[StageCode, legacy(group="Wednesday", name="Stage_3")] = (
            Field(description="备选关卡 - 3", default_factory=lambda: "-")
        )

    wednesday: WednesdayFields = Field(default_factory=WednesdayFields)
