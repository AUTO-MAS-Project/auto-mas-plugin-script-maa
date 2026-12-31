"""成功与失败历史只留本轮托管的诊断字段，原生配置可能包含账号、通知密钥和命令行。"""

import json
import re
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from auto_mas_core.host.models_schema import HistoryAttachmentInput, HistoryWrite
from auto_mas_core.host.utils import get_logger

from maa_adapter.constants import MAA_TASKS
from maa_adapter.native.task_templates import MAA_GREEN_TICKET_STORE_TASK

logger = get_logger("MAA 运行配置")


def _options(data: dict, *fields: str) -> dict:
    """仅保留已知开关和计数。即使旧配置把字段改成了自由文本也不传出。"""
    return {key: data[key] for key in fields if isinstance(data.get(key), int)}


def _task_options(task: dict) -> dict:
    result = _options(
        task,
        "IsEnable",
        "AccountSwitchEnabled",
        "UseMedicine",
        "MedicineCount",
        "UseStone",
        "StoneCount",
        "EnableTimesLimit",
        "TimesLimit",
        "Series",
        "UseExpiringMedicine",
        "EnableTargetDrop",
        "DropCount",
        "UseWeeklySchedule",
        "IsStageManually",
        "MaxTimes",
        "UpdateDepot",
        "UseAutoSeries",
    )
    kind = task.get("TaskType")
    # 诊断可识别插件注入的固定任务，不扩大托管范围，也不记录用户自定义名称。
    if kind in MAA_TASKS or kind in ("OperProgress", "UserDataUpdate"):
        result["TaskType"] = kind
    elif (
        kind == "Custom"
        and task.get("CustomTaskName") == MAA_GREEN_TICKET_STORE_TASK["CustomTaskName"]
    ):
        result["TaskType"] = "Custom"
        result["CustomTaskName"] = MAA_GREEN_TICKET_STORE_TASK["CustomTaskName"]
    else:
        result["TaskType"] = "***"
    if isinstance(kind, str) and kind in _TASK_TEXT:
        result.update(_task_parameters(task))
    if kind == "Fight" and isinstance(task.get("StagePlan"), list):
        # 自定义关卡和外部文件名不属于诊断信息。
        result["StagePlan"] = [
            stage
            if isinstance(stage, str)
            and re.fullmatch(
                r"Annihilation|LastBattle|(?:[A-Z0-9]{1,5}-){1,3}[0-9]{1,2}", stage
            )
            else "***"
            for stage in task["StagePlan"][:32]
        ]
    return result


# 自由文本只保留这三类任务的业务取值。外部通知、自定义任务、连接配置等
# 不属于这个范围，尤其不能只靠宿主脱敏未知名称的请求头。
_TASK_TEXT = {
    "Infrast": {
        "Mode",
        "UsesOfDrones",
        "Room",
        "FiammettaTarget1",
        "FiammettaTarget2",
        "FiammettaTarget3",
    },
    "Recruit": {"Level3PreferTags", "PreserveTagList"},
    "Mall": {"FirstList", "BlackList"},
}


def _task_parameters(task: dict) -> dict:
    """复制有效任务参数，不在回写基线上删键，嵌套的更新凭据也不落盘。"""
    text_fields = _TASK_TEXT[task["TaskType"]]

    def copy_fields(source: dict) -> dict:
        result = {}
        for key, value in source.items():
            if key.casefold() in {"githubtoken", "mirrorchyancdk"}:
                continue
            if re.search(
                r"account|address|token|password|secret|key|path|filename|notification|webhook|header|remotecontrol",
                key,
                re.I,
            ):
                continue
            if isinstance(value, (bool, int, float)):
                result[key] = value
            elif key == "RoomList" and isinstance(value, list):
                result[key] = [
                    copy_fields(room) for room in value if isinstance(room, dict)
                ]
            elif key in text_fields:
                # 不收录文件位置、网址或带赋值的自由文本。
                items = value if isinstance(value, list) else [value]
                if all(
                    isinstance(item, str)
                    and re.fullmatch(r"[\w ,，;；|、·+\-()（）]*", item)
                    for item in items
                ):
                    result[key] = value
        return result

    return copy_fields(task)


def runtime_config_snapshot(config: dict) -> bytes:
    """从已下发的基线生成独立附件，不在原始配置上修改或删除字段。"""
    active = config["Configurations"]["Default"]
    gui = active["Gui"]
    snapshot = _options(config, "ConfigVersion")
    snapshot["Gui"] = _options(
        config.get("Gui", {}), "UseTray", "MinimizeToTray", "MinimizeOnStartup"
    )
    snapshot["Update"] = _options(
        config.get("Update", {}),
        "CheckOnStartup",
        "CheckOnSchedule",
        "AutoDownloadUpdatePackage",
        "AutoInstallUpdatePackage",
    )
    # 其它方案的名称、账号、推送配置、远程控制及第三方凭据均不进入快照。
    snapshot["Configurations"] = {
        "Default": {
            "Gui": {
                **_options(gui, "PostActions"),
                "ConnectSettings": _options(
                    gui.get("ConnectSettings", {}), "AutoDetect", "AlwaysAutoDetect"
                ),
                "StartUpSettings": _options(
                    gui.get("StartUpSettings", {}), "RunDirectly", "StartEmulator"
                ),
                "RuntimeSettings": _options(
                    gui.get("RuntimeSettings", {}), "StartGame", "ClientType"
                ),
            },
            "TaskQueue": [
                _task_options(task)
                for task in active.get("TaskQueue", [])
                if isinstance(task, dict)
            ],
        }
    }
    return json.dumps(snapshot, ensure_ascii=False, indent=2).encode("utf-8")


def attach_runtime_config(files: ExitStack, record: HistoryWrite, config: dict) -> None:
    """临时文件由本次收尾持有，直至历史服务复制完毕或收尾异常退出。"""
    try:
        snapshot = runtime_config_snapshot(config)
        directory = files.enter_context(
            TemporaryDirectory(prefix="maa-history-", ignore_cleanup_errors=True)
        )
        path = Path(directory) / "gui.new.json"
        path.write_bytes(snapshot)
        record.attachments.append(
            HistoryAttachmentInput(
                path=path,
                kind="diagnostic",
                role="effective_config",
                display_name=path.name,
                archive_mode="copy",
            )
        )
    except (OSError, KeyError, TypeError, ValueError, AttributeError):
        logger.warning("MAA 运行配置附件生成失败，继续保存日志和截图")
