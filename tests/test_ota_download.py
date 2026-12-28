"""以官方清单真实包名和地址覆盖 MAA 本体预下载及启动前下载。"""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from app.core import downloads as host_downloads
from app.models.config import GlobalConfig
from tests.config_support import activate_config

from maa_adapter.tasks import manager
from maa_adapter.updates import fluxdown


@pytest.mark.asyncio
@pytest.mark.parametrize("target", ["v6.23.2", None])
@pytest.mark.parametrize("exe_present", [False, True])
async def test_official_update_checks_launcher_before_releasing_first_account(
    monkeypatch, tmp_path, target, exe_present
):
    launcher = tmp_path / "MAA.exe"
    launcher.touch()
    monkeypatch.setattr(
        manager, "read_installed_release", lambda path: ("v6.23.2", "x64")
    )
    monkeypatch.setattr(manager, "has_delegated_update_failure", lambda path: False)

    async def update_maa(path, **kwargs):
        if not exe_present:
            launcher.unlink()

    monkeypatch.setattr(manager, "update_maa", update_maa)
    task = SimpleNamespace(
        maa_set_path=tmp_path / "config",
        temp_path=tmp_path / "backup",
        script_info=SimpleNamespace(
            set_log=AsyncMock(), info=SimpleNamespace(script_id="test-script")
        ),
    )
    if exe_present:
        await manager.MaaManager._install_pending_software_update(task, target=target)
    else:
        with pytest.raises(manager.MaaUpdateUnsafeError, match=r"MAA\.exe"):
            await manager.MaaManager._install_pending_software_update(
                task, target=target
            )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("package_mode", "ota_missing", "preferred_downloader"),
    [
        ("incremental", False, "fluxdown"),
        ("incremental", True, "builtin"),
        ("incremental", True, "fluxdown"),
        ("full", False, "fluxdown"),
    ],
)
async def test_official_package_selection_for_prefetch_and_download(
    monkeypatch, tmp_path, package_mode, ota_missing, preferred_downloader
):
    filename = "MAAComponent-OTA-v6.23.1_v6.23.2-win-x64.zip"
    url = f"https://github.com/MaaAssistantArknights/MaaRelease/releases/download/v6.23.2/{filename}"
    full_name = "MAA-v6.23.2-win-x64.zip"
    full_url = f"https://github.com/MaaAssistantArknights/MaaAssistantArknights/releases/download/v6.23.2/{full_name}"
    monkeypatch.chdir(tmp_path)
    setting = await activate_config(GlobalConfig.build())
    await setting.update(
        GlobalConfig.model_validate(
            {"Update": {"FluxdownTakeoverAll": preferred_downloader == "fluxdown"}}
        ),
        check_visibility=False,
    )
    monkeypatch.setattr(fluxdown.Config, "setting", setting)
    monkeypatch.setattr(
        fluxdown, "read_installed_release", lambda _: ("v6.23.1+4047243", "x64")
    )
    monkeypatch.setattr(
        fluxdown,
        "request_maa_release",
        AsyncMock(
            return_value={
                "version": "v6.23.2",
                "details": {
                    "assets": [{"name": filename, "browser_download_url": url}]
                },
            }
        ),
    )
    monkeypatch.setattr(fluxdown, "use_maa_github_update", lambda *args, **kwargs: True)
    config = SimpleNamespace(
        updates=SimpleNamespace(package_mode=package_mode, channel="beta")
    )
    root = tmp_path / "maa"
    config_dir = root / "config"
    config_dir.mkdir(parents=True)

    calls = []

    async def builtin(download_url, destination, **kwargs):
        calls.append(("builtin", download_url))
        if ota_missing and download_url == url:
            request = httpx.Request("GET", download_url)
            httpx.Response(404, request=request).raise_for_status()
        return destination.write_bytes(b"official package")

    async def fluxdown_transfer(*, url, destination, **kwargs):
        calls.append(("fluxdown", url))
        return destination.write_bytes(b"official package")

    service = host_downloads._service_update_fluxdown
    monkeypatch.setattr(service, "_httpx_download", builtin)
    monkeypatch.setattr(service, "_download_via_fluxdown", fluxdown_transfer)
    monkeypatch.setattr(service, "_find_download_cli", lambda _: tmp_path / "fluxdown")
    monkeypatch.setattr(
        host_downloads._utils_fluxdown_cli,
        "_server_data_dir",
        lambda _: tmp_path / "fluxdown-state",
    )

    [request] = await fluxdown.check_update_download(root, config)
    incremental = package_mode == "incremental"
    assert request.url == (url if incremental else full_url)
    assert request.downloader == ("builtin" if incremental else preferred_downloader)
    assert request.key == "maa:github:software:x64"
    assert request.rid == f"v6.23.2:{filename if incremental else full_name}"

    download = AsyncMock(wraps=fluxdown.download_file)
    monkeypatch.setattr(fluxdown, "download_file", download)
    prepared = await fluxdown.prepare_maa_fluxdown_update(
        root, config=config, config_dir=config_dir, download_only=True
    )
    try:
        assert isinstance(prepared, fluxdown.PreparedUpdate)
        assert prepared.package.name == (
            filename if incremental and not ota_missing else full_name
        )
        expected = [("builtin", url)] if incremental else []
        if ota_missing or not incremental:
            expected.append((preferred_downloader, full_url))
        assert calls == expected
        # OTA 返回 404 后，实际下载必须切换到全量包的标识。
        for call, (_, asset_url) in zip(
            download.await_args_list, expected, strict=True
        ):
            asset = filename if asset_url == url else full_name
            assert call.kwargs["key"] == request.key
            assert call.kwargs["rid"] == f"v6.23.2:{asset}"
    finally:
        if isinstance(prepared, fluxdown.PreparedUpdate):
            fluxdown.discard_prepared_update(prepared)
