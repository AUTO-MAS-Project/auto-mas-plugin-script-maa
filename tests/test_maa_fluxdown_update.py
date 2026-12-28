"""MAA 启动前更新的隔离验证，不启动 MAA 或访问生产网络。"""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app.services.common.update import transport as update_transport

from maa_adapter.updates import fluxdown as update


@pytest.fixture
def installation(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir()
    (tmp_path / "config/gui.new.json").write_text('{"Update": {}}')
    monkeypatch.setattr(
        update.Config,
        "setting",
        SimpleNamespace(
            Update=SimpleNamespace(
                FluxdownTakeoverAll=True, ProxyAddress="", MirrorChyanCDK=""
            )
        ),
    )
    monkeypatch.setattr(
        update, "read_installed_release", lambda root: ("v6.0.0", "x64")
    )
    release = AsyncMock(
        return_value={
            "version": "v6.1.0",
            "details": {
                "assets": [{"name": "MAAComponent-OTA-v6.0.0_v6.1.0-win-x64.zip"}]
            },
        }
    )
    monkeypatch.setattr(update, "request_maa_release", release)
    mirror_query = AsyncMock(return_value={"data": {"version_name": "v6.1.0"}})
    monkeypatch.setattr(update_transport, "request_mirror_resource", mirror_query)
    update._latest_versions.clear()

    async def download(url, path, **kwargs):
        path.write_bytes(b"opaque official package")
        if kwargs.get("progress"):
            await kwargs["progress"](23, 23, 23)
        return 23

    downloader = AsyncMock(side_effect=download)
    monkeypatch.setattr(update, "download_file", downloader)
    return tmp_path


@pytest.mark.asyncio
async def test_prefetched_ota_is_rejected_after_switching_to_full(
    installation, monkeypatch
):
    root = installation
    monkeypatch.chdir(root.parent)
    config = SimpleNamespace(
        updates=SimpleNamespace(
            takeover_enabled=True,
            channel="stable",
            mirror_chyan_cdk="",
            package_mode="incremental",
        )
    )
    candidate = await update.prepare_maa_fluxdown_update(
        root, config=config, config_dir=root / "config", download_only=True
    )
    assert candidate.package.name == "MAAComponent-OTA-v6.0.0_v6.1.0-win-x64.zip"
    try:
        config.updates.package_mode = "full"
        with pytest.raises(RuntimeError, match="预下载后更新方式已变化"):
            await update.prepare_maa_fluxdown_update(
                root, config=config, config_dir=root / "config", prepared=candidate
            )
        assert update.read_pending_update(root) == ("", "")
    finally:
        update.discard_prepared_update(candidate)
