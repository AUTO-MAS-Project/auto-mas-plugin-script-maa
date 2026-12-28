#   AUTO-MAS: A Multi-Script, Multi-Config Management and Automation Software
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

"""通过 SignFlow 服务读取明日方舟角色和练度。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from auto_mas_core import Plugin
from auto_mas_core.host.utils import get_logger

from maa_adapter.cultivate.providers import parse_player_info_payload
from maa_adapter.cultivate.types import Progression

logger = get_logger("森空岛练度源")


@dataclass(frozen=True)
class SklandAccountRef:
    """账号组 UUID 和明日方舟游戏 UID。"""

    account_uid: str
    game_uid: str


async def fetch_skland_progression(
    ref: SklandAccountRef,
    *,
    force: bool = False,
    fallback_to_cached: bool = False,
) -> tuple[Mapping[str, Progression], int] | None:
    """预览允许复用快照，执行前拉取失败时交给原有养成流程处理。"""

    try:
        fetch = Plugin.services.require("signflow.skland.progression")
        snapshot = await fetch(
            ref.account_uid,
            ref.game_uid,
            force=force,
            fallback_to_cached=fallback_to_cached,
        )
        if snapshot is None:
            logger.warning("SignFlow 未取得森空岛练度，请检查账号绑定和凭据")
            return None
        payload, captured_at = snapshot
        progressions = parse_player_info_payload(payload)
        return (progressions, captured_at) if progressions else None
    except Exception:
        logger.warning("SignFlow 森空岛练度服务暂不可用")
        return None


async def fetch_skland_role_entries() -> list[dict[str, str]]:
    """每次调用都从宿主查找服务，以便插件热更后使用新实例。"""

    try:
        return await Plugin.services.require("signflow.skland.roles")()
    except Exception:
        raise ValueError("无法获取明日方舟角色，请检查 SignFlow 是否可用") from None
