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

"""MAA 的原生 ModAVD 连接与截图增强检查。

MaaCore 从 ModAVD 根目录加载 extras/modavd_extras.dll，并按 ADB 地址选择实例。
任务结束时由原生配置快照恢复用户的连接设置。
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

MAA_MODAVD_CONNECT_CONFIG = "ModAVD"
MAA_MODAVD_EXTRAS_METHOD = "ModAvdExtras"


def require_native_modavd(maa_root: Path, avd_root: Path) -> None:
    """启动前分别检查 MAA 的连接配置和 ModAVD 自带的截图库。"""
    config = maa_root / "resource" / "config.json"
    try:
        text = config.read_text(encoding="utf-8-sig", errors="replace")
    except OSError as error:
        raise RuntimeError(
            f"无法读取 MAA 连接配置，请检查 MAA 安装目录：{config}"
        ) from error
    # MAA 的配置可能含有标准 JSON 不接受的转义，沿用连接名称检测。
    if not re.search(r'"configName"\s*:\s*"ModAVD"', text):
        raise RuntimeError("当前 MAA 未提供 ModAVD 原生连接，请更新 MAA")
    library = avd_root / "extras" / "modavd_extras.dll"
    if not library.is_file():
        raise FileNotFoundError(f"缺少 ModAVD 截图库，请更新或修复 ModAVD：{library}")


def build_maa_connect_settings(
    root: Path,
    current: dict[str, Any] | None,
    adb_path: str | Path,
) -> dict[str, Any]:
    """保留连接地址、其他模拟器配置和用户扩展项，只替换本轮连接参数。"""
    settings = dict(current or {})
    extras = dict(settings.get("Extras") or {})
    modavd = dict(extras.get(MAA_MODAVD_CONNECT_CONFIG) or {})
    modavd["RootPath"] = str(root)
    extras[MAA_MODAVD_CONNECT_CONFIG] = modavd
    settings.update(
        {
            # 原配置可能仍指向已删除的模拟器，始终使用当前安装自带的 ADB。
            "AdbPath": str(adb_path),
            "AutoDetect": False,
            "AlwaysAutoDetect": False,
            "Config": MAA_MODAVD_CONNECT_CONFIG,
            "Extras": extras,
            "TouchMode": MAA_MODAVD_EXTRAS_METHOD,
        }
    )
    return settings


def screencap_fallback_status(log: str) -> str | None:
    """将截图增强失败原因交给任务结果，未发现回落时返回 None。"""
    method = detect_screencap_fallback(log)
    if method is None:
        return None
    return (
        f"MAA 在 ModAVD 上没用上截图增强（{method}），截图回落到普通 adb 会很慢，"
        "本次判失败；请检查 MAA 的连接设置是否被改动，或 MAA 版本是否过旧"
    )


# MAA 多语言界面日志在截图耗时后的括号中记录实际选用的方式。
MAA_FASTEST_SCREENCAP_PREFIXES = (
    "最快截图耗时",
    "最快截圖耗時",
    "Screenshot test tasks",
    "スクリーンショット テストには",
    "스크린샷 캡처 속도",
)
#: MAA 提示「ModAVD 截图增强未生效」的各语言开头（取自 MAA v6.23.2 的
#: ``Connection.ModAVD.ExtrasNotEnabledMessage``，顺序同上）。
MAA_MODAVD_NOT_ENABLED_MARKERS = (
    "ModAVD 截图增强未生效",
    "ModAVD 截圖增強未生效",
    "ModAVD screenshot enhancement is not working",
    "ModAVD スクリーンショットの強化が有効になっていません",
    "ModAVD 스크린샷 강화 기능이 활성화되지 않았습니다",
)


def detect_screencap_fallback(log: str) -> str | None:
    """返回偏离原生 ModAVD 截图的实际方式，尚未测速或正常时返回 None。"""
    if any(marker in log for marker in MAA_MODAVD_NOT_ENABLED_MARKERS):
        return "ModAVD 截图增强未生效"
    for line in reversed(log.splitlines()):
        if not any(prefix in line for prefix in MAA_FASTEST_SCREENCAP_PREFIXES):
            continue
        _, sep, tail = line.rpartition("(")
        method = tail.rstrip(") \r\n") if sep else ""
        if method and method != MAA_MODAVD_EXTRAS_METHOD:
            return method
        return None
    return None
