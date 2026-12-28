#   AUTO-MAS: A Multi-Script, Multi-Config Management and Automation Software
#   Copyright © 2024-2025 DLmaster361
#   Copyright © 2025-2026 AUTO-MAS Team
#   This file is part of AUTO-MAS.
#   AUTO-MAS is free software: you can redistribute it and/or modify
#   it under the terms of the GNU Affero General Public License as
#   published by the Free Software Foundation, either version 3 of
#   the License, or (at your option) any later version.
#   AUTO-MAS is distributed in the hope that it will be useful,
#   but WITHOUT ANY WARRANTY; without even the implied warranty
#   of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See
#   the GNU Affero General Public License for more details.
#   You should have received a copy of the GNU Affero General Public License
#   along with AUTO-MAS. If not, see <https://www.gnu.org/licenses/>.
#   Contact: DLmaster_361@163.com

import calendar
import re
from datetime import datetime

from auto_mas_core.host.core_notify_task_content import (
    prepare_screenshot_images as prepare_screenshot_images,
)
from auto_mas_core.host.core_notify_task_content import (
    screenshot_entries as screenshot_entries,
)
from auto_mas_core.host.utils import constants as _utils_constants
from auto_mas_core.host.utils import get_logger

from maa_adapter.constants import MAA_DEPOT_TASK_TITLE

logger = get_logger("MAA")


def _current_week_marker(now: datetime) -> str:
    """返回 ISO 周标记。"""

    iso_year, iso_week, _ = now.isocalendar()
    return f"{iso_year:04d}-W{iso_week:02d}"


def _current_month_marker(now: datetime) -> str:
    """按 UTC+4 返回月份标记。"""

    # TODO: 动态时区适配时按账号 Info.Server 的 get_game_day_tz() 判断绿票月份；
    # 同步 GreenTicketStoreMonth 的时区声明及前端完成态，保留完整 UTC 时间存储。
    # 固定 UTC+4 在 EN、JP/KR 的月界存在误判，待上述适配统一处理。
    return now.astimezone(_utils_constants.UTC4).strftime("%Y-%m")


def _should_run_annihilation(
    start_weekday: str,
    completed_week: str,
    now: datetime,
) -> bool:
    """判断当前账号本次是否应执行剿灭。"""

    if completed_week == _current_week_marker(now):
        return False
    return now.weekday() >= getattr(calendar, start_weekday.upper())


#: MAA 在完成行里给同名任务追加的后缀（重复项序号、仓库识别子链）。
_DEPOT_TITLE_SUFFIX = r"(?:\s+#\d+| \(仓库识别\))*"


def cultivate_ran(log: str, *, injected: bool) -> bool:
    """从本轮 MAA 日志判断独立下发的养成材料刷取是否真的跑完。

    它与库存保持同名（``MAA_DEPOT_TASK_TITLE``）：被禁用或中途失败都不会出现
    完成行，所以只认完成行；没有下发过养成刷取时不采信，避免把库存保持自己的
    完成串过来。完成行可能带 ``#N`` 或 `` (仓库识别)`` 后缀，一并接受。
    """

    if not injected:
        return False
    # 行首或空白之后才算独立完成行：避免把「已完成任务: …」这类正文误认成完成。
    return (
        re.search(
            rf"(?:^|\s)完成任务: {MAA_DEPOT_TASK_TITLE}{_DEPOT_TITLE_SUFFIX}\s*$",
            log,
            re.M,
        )
        is not None
    )


def sanity_ran(
    *,
    stock_completed: bool,
    event_completed: bool,
    cultivate_ran: bool,
) -> bool:
    """本轮是否真的跑完过消耗理智的任务。

    只看完成信号，不看「是否入队」：任务入队后可能因库存缓存覆写失败被禁用、
    也可能中途失败，那些轮次实际没花理智，不能算作代理过。

    - ``stock_completed``：库存保持（``DepotMaintain``）在日志里有完成信号；
    - ``event_completed``：活动关均衡理智整段完成；
    - ``cultivate_ran``：独立下发的养成材料刷取完成。它与库存保持同名，
      由调用方仅在确实下发了养成刷取时采信，避免把库存保持的完成串过来。
    """

    return stock_completed or event_completed or cultivate_ran


def run_counts_as_proxy(
    *, failed_sanity_tasks: set[str], series_skipped: bool, other_sanity_completed: bool
) -> bool:
    """本轮理智作战是否算作完成了一次代理。

    有体力任务明确失败时不算。理智任务因代理倍率超出区服上限被跳过时，
    只有「本轮没有别的理智任务真正跑完」才不算——那种情况只是唤醒了游戏，
    理智一点没花，不能加代理次数或扣剩余天数；若库存保持等确实完成了，
    这一天本来就代理过了，照常计数。
    """

    if failed_sanity_tasks:
        return False
    return not (series_skipped and not other_sanity_completed)
