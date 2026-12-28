from __future__ import annotations

from typing import Annotated, Literal

from auto_mas_core.host.config import (
    select,
)
from pydantic import Field

StageCode = Annotated[str, select(endpoint="/api/plugin/maa_adapter/stages/options")]


DepotQuotaNumb = Annotated[int | None, Field(ge=0, le=9999)]


def max_series(server: str = "Official") -> int:
    """该区服当前支持的代理倍率上限。

    官服/B 服是新倍率表，外服仍用旧表（上游超过 6 直接判系列非法）。
    shortcut: 等 MAA 提供倍率能力查询后改为读取上游数据。
    """

    return 10 if server in {"Official", "Bilibili"} else 6


# 保留账号和计划表原有的字符串存储格式：0 为 AUTO，-1 为不切换，1~10 为固定倍率。
# 共享计划与账号都按上游公开范围（1~10）存储，区服差异在下发前校验，见 auto_proxy。
SeriesNumbValue = Literal["0", "10", "9", "8", "7", "6", "5", "4", "3", "2", "1", "-1"]
