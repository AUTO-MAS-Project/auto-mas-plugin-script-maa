"""MAA 原生 ModAVD 连接、专用 ADB 选择和截图增强检查。"""

from pathlib import Path

import pytest

from maa_adapter.native.avd import (
    MAA_MODAVD_CONNECT_CONFIG,
    build_maa_connect_settings,
    detect_screencap_fallback,
    require_native_modavd,
    screencap_fallback_status,
)

# MAA v6.23.2 resource/config.json 的写法：连接配置在 ``connection`` 列表里，文件里还有
# Python json 不认的 ``\.`` 转义（PowerShell / Python 都解析不了，MaaCore 能）。
NATIVE_CONFIG_JSON = r"""{
    "connection": [
        { "configName": "General", "eventId": "a\.b" },
        {
            "configName": "ModAVD",
            "baseConfig": "General"
        }
    ]
}"""
OLD_CONFIG_JSON = """{
    "connection": [
        { "configName": "General" },
        { "configName": "MuMuEmulator12", "baseConfig": "General" }
    ]
}"""


def _maa_root(tmp_path: Path, config_text: str | None) -> Path:
    root = tmp_path / "maa"
    (root / "resource").mkdir(parents=True)
    if config_text is not None:
        (root / "resource" / "config.json").write_text(config_text, encoding="utf-8")
    return root


def _avd_root(tmp_path: Path, *, with_library: bool) -> Path:
    root = tmp_path / "ModAVD"
    root.mkdir()
    if with_library:
        (root / "extras").mkdir()
        (root / "extras" / "modavd_extras.dll").write_bytes(b"MZ")
    return root


def test_native_requires_library_in_modavd_root(tmp_path: Path) -> None:
    maa = _maa_root(tmp_path, NATIVE_CONFIG_JSON)
    with pytest.raises(FileNotFoundError, match="modavd_extras.dll"):
        require_native_modavd(maa, _avd_root(tmp_path, with_library=False))


def test_native_used_when_maa_and_library_ready(tmp_path: Path) -> None:
    maa = _maa_root(tmp_path, NATIVE_CONFIG_JSON)
    require_native_modavd(maa, _avd_root(tmp_path, with_library=True))


@pytest.mark.parametrize(
    ("config", "message"),
    [(OLD_CONFIG_JSON, "请更新 MAA"), (None, "无法读取 MAA 连接配置")],
    ids=["old-maa", "missing-config"],
)
def test_invalid_maa_reports_cause(
    tmp_path: Path, config: str | None, message: str
) -> None:
    root = _avd_root(tmp_path, with_library=True)
    with pytest.raises(RuntimeError, match=message):
        require_native_modavd(_maa_root(tmp_path, config), root)


def test_native_connect_settings(tmp_path: Path) -> None:
    root = tmp_path / "ModAVD"
    current = {
        "Address": "127.0.0.1:20001",
        "AdbPath": r"C:\adb\adb.exe",
        "Config": "General",
        "AutoDetect": True,
        "TouchMode": "MiniTouch",
        "Extras": {
            "MuMuEmulator12": {"IsEnabled": False, "EmulatorPath": r"D:\MuMu"},
            MAA_MODAVD_CONNECT_CONFIG: {"RootPath": "", "Other": 1},
        },
    }
    settings = build_maa_connect_settings(root, current, root / "adb.exe")

    assert settings["Config"] == "ModAVD"
    assert settings["TouchMode"] == "ModAvdExtras"
    assert settings["AutoDetect"] is False
    assert settings["AlwaysAutoDetect"] is False
    assert settings["Extras"]["ModAVD"] == {"RootPath": str(root), "Other": 1}
    # MuMu 那份不动：原生连接用不上它，用户真有 MuMu 时也不该被改
    assert settings["Extras"]["MuMuEmulator12"] == {
        "IsEnabled": False,
        "EmulatorPath": r"D:\MuMu",
    }
    # adb 一律换成 ModAVD 自带的，地址不动
    assert settings["AdbPath"] == str(root / "adb.exe")
    assert settings["Address"] == "127.0.0.1:20001"
    # 不改入参
    assert current["Config"] == "General"
    assert current["Extras"][MAA_MODAVD_CONNECT_CONFIG]["RootPath"] == ""


def test_stale_adb_path_replaced(tmp_path: Path) -> None:
    """用户 MAA 里的 adb 指向已删掉的旧模拟器时，换成 ModAVD 自带的 adb（AUTO-MAS#2338）。"""
    root = tmp_path / "ModAVD"
    adb = root / "sdk" / "platform-tools" / "adb.exe"
    current = {"AdbPath": r"E:\Games\YXArkNights-12.0\shell\adb.exe"}
    settings = build_maa_connect_settings(root, current, adb)

    assert settings["AdbPath"] == str(adb)
    assert current["AdbPath"] == r"E:\Games\YXArkNights-12.0\shell\adb.exe"


# MAA 界面日志的写法（Asst.Connection.FastestWayToScreencap：``最快截图耗时: {0}ms ({1})``）
NATIVE_OK_LOG = (
    "[12:11:50] 正在连接模拟器\n[12:11:50] 最快截图耗时: 1ms (ModAvdExtras)\n"
)
MUMU_LOG = "[12:11:50] 最快截图耗时: 3ms (MumuExtras)\n"
FALLBACK_LOG = "[12:11:50] 最快截图耗时: 168ms (RawByNc)\n"


def test_native_screencap_ok() -> None:
    assert detect_screencap_fallback(NATIVE_OK_LOG) is None
    assert screencap_fallback_status(NATIVE_OK_LOG) is None


def test_native_screencap_fallback_to_adb() -> None:
    assert detect_screencap_fallback(FALLBACK_LOG) == "RawByNc"
    status = screencap_fallback_status(FALLBACK_LOG)
    assert status is not None and "RawByNc" in status


def test_native_expects_modavd_extras_not_mumu() -> None:
    assert detect_screencap_fallback(MUMU_LOG) == "MumuExtras"


def test_native_not_enabled_message() -> None:
    log = "ModAVD 截图增强未生效，请在 ｢设置 - 连接设置 - 连接配置｣ 检查 ModAVD 根目录和连接地址\n"
    assert detect_screencap_fallback(log) == "ModAVD 截图增强未生效"


def test_native_not_enabled_message_other_language() -> None:
    log = "ModAVD screenshot enhancement is not working. Check the ModAVD root\n"
    assert detect_screencap_fallback(log) == "ModAVD 截图增强未生效"


def test_screencap_not_measured_yet() -> None:
    assert detect_screencap_fallback("[12:11:49] 正在连接模拟器\n") is None
