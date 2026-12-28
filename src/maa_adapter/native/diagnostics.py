"""失败历史只留本轮托管的诊断字段，原生配置可能包含账号、通知密钥和命令行。"""

import json
import re
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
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


def runtime_config_snapshot(config: dict) -> bytes:
    """下发成功时立刻序列化，不引用后续尝试会修改或还原的配置对象。"""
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


@contextmanager
def failure_config(record: HistoryWrite, snapshot: bytes | None) -> Iterator[None]:
    """只在历史服务复制附件期间落盘。写附件失败时仍须提交原来的日志和截图。"""
    if record.status != "error" or snapshot is None:
        yield
        return
    with ExitStack() as files:
        try:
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
        except OSError:
            logger.warning("MAA 运行配置附件写入失败，继续保存历史")
        yield
