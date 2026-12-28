# 发布 auto-mas-maa-adapter

本仓库发布名为 `auto-mas-maa-adapter`，Python 导入名和插件 ID 均为 `maa_adapter`。
当前开发版面向已完成游戏管理插件迁移的 AUTO-MAS 宿主，Python 为 3.12。
旧 `automas_script_maa` / `script_maa` 来源适配保留在 Git 历史，不与本包同时构建。

## 发布准备

1. 核对 `pyproject.toml` 的 `auto-mas-core` 依赖。CI 从构建后的 wheel 读取并匹配主仓 `sdk/v*` 标签，支持开发版 SDK。市场安装器复用宿主提供的 SDK，独立安装需要提供兼容的 SDK。
2. 在 [PyPI 项目的可信发布者设置](https://pypi.org/manage/project/auto-mas-maa-adapter/settings/publishing/) 核对 GitHub 仓库和发布环境。
   - Owner 为 `AUTO-MAS-Project`
   - Repository 为 `auto-mas-plugin-script-maa`
   - Workflow 为 `publish.yml`
   - Environment 为 `pypi`
3. 确认 GitHub Actions 变量 `PUBLISH_OWNER_ID` 和 `PUBLISH_REPOSITORY_ID` 分别对应组织和仓库的数字 ID。`pypi` 环境仅允许 `v*` 标签部署。上传使用 GitHub OIDC，无需保存 PyPI Token。

## 构建和发布

先按锁文件重建面板，再从仓库根目录构建分发包。

```powershell
cd frontend
npm ci
npm run typecheck
npm run build
npm test
cd ..
uv build
uvx twine check --strict dist/*
```

1. 更新 `pyproject.toml` 的插件版本，在 `CHANGELOG.md` 按 `## [版本] - 日期` 记录改动。已发布的版本和旧标签不可复用。`1.0.0b1` 对应 SDK `5.10.0b2.dev3`，`1.0.0b2` 对应 `5.10.0b2.dev6`。
2. 合并到 `master` 后手动运行 `publish.yml`。演练在 Windows 安装打包后的 wheel，并在 Windows 和 Linux 严格验收，核对报告的 SDK、提交和 wheel SHA-256。演练不上传或验证 PyPI 授权。
3. 确认通过后，为已验收的提交创建与插件版本一致的 `v<版本>` 标签。工作流再次构建并验收，通过后发布至 PyPI 并创建附带 wheel 的 GitHub Release。公测版本须在 GitHub 标记为预发布。
4. 从 PyPI 下载该版本，核对 wheel 和源码包的 SHA-256，并在匹配的宿主中验证安装。预发布包可能不会出现在默认稳定版目录。

## 通过插件市场安装

1. 准备含本轮迁移代码的独立测试宿主，使用新的测试配置环境，仅保留 core。
2. 该环境不能同时通过 `plugins/maa_adapter` 自动发现本地源码。
   本地源码可能覆盖已安装发行版，不能以这种状态证明 PyPI 安装成功。
3. 插件市场选择能查询到新包的 PyPI 源并刷新，找到「MAA 专项」。
   Keywords 包含市场门禁 `auto-mas-plugin` 与唯一 ID `auto-mas-id:maa_adapter`。
   README 开头的 `auto-mas:i18n` HTML 注释统一声明 `display_name_i18n`、`description_i18n` 和 `tags_i18n`；
   PyPI JSON、源码发现和已安装包都读取这份正文，`project.urls` 只声明真实 HTTP/HTTPS 链接。
4. 安装并启用，核对包名 `auto-mas-maa-adapter`、版本、安装来源及插件状态，再新建 MAA 托管。
   若镜像未同步，可暂时选择官方 PyPI，不能把镜像尚未同步误判为发布失败。
5. 核对关卡选项、配置/查看会话、插件禁用与重新启用；真实自动代理另按账号和模拟器验证流程执行。

wheel 包含 Python 代码、面板、预设 JSON、语言资源、类型标记和许可证。源码包另含 `frontend/` 源码和锁文件。

## 本地运行测试

测试复用同版本宿主的真实配置隔离夹具，不附带另一份宿主框架。
默认寻找相邻的 `../AUTO-MAS`，也可显式指定：

```powershell
$env:AUTO_MAS_HOST_SOURCE = "D:/Dev/AUTO-MAS"
& "$env:AUTO_MAS_HOST_SOURCE/.venv/Scripts/python.exe" -m pytest tests -q
```

本地测试优先导入本仓库 `src/maa_adapter`，进程、网络和设备由测试边界替代。
SDK 开发、调试和静态检查跟随同版本主程序及 SDK 源码，不单独交付宿主类型桩。

## 官方参考

- [配置已有 PyPI 项目的可信发布者](https://docs.pypi.org/trusted-publishers/adding-a-publisher/)
- [通过 Trusted Publishing 发布](https://docs.pypi.org/trusted-publishers/using-a-publisher/)
- [Python 包构建与发布](https://packaging.python.org/en/latest/tutorials/packaging-projects/)
