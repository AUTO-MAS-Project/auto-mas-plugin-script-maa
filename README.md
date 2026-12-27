<!-- auto-mas:i18n
{
  "display_name_i18n": {
    "ja": "MAA アダプター",
    "de_DE": "MAA-Adapter",
    "sv_SE": "MAA-adapter",
    "zh_TW": "MAA 專項",
    "zh_CN": "MAA 专项",
    "en": "MAA Adapter"
  },
  "description_i18n": {
    "ja": "MAA 専用のスクリプトアダプター。",
    "de_DE": "Spezialisierter Skriptadapter für MAA.",
    "sv_SE": "Specialanpassad skriptadapter för MAA.",
    "zh_TW": "MAA 專項適配外掛",
    "zh_CN": "MAA 专项适配插件",
    "en": "MAA specialized script adapter"
  },
  "tags_i18n": {
    "ja": ["スクリプトアダプター", "アークナイツ"],
    "de_DE": ["Skriptadapter", "Arknights"],
    "sv_SE": ["Skriptadapter", "Arknights"],
    "zh_TW": ["專項適配","明日方舟"],
    "zh_CN": [
      "专项适配",
      "明日方舟"
    ],
    "en": [
      "Script adapter",
      "Arknights"
    ]
  }
}
-->

<h1 align="center">AUTO-MAS · MAA 专项</h1>

<p align="center">让 MAA 执行《明日方舟》日常，在 AUTO-MAS 中管理账号、计划和任务报告。</p>

<p align="center">
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-maa/stargazers"><img alt="Stars" src="https://img.shields.io/github/stars/AUTO-MAS-Project/auto-mas-plugin-script-maa?style=flat-square"></a>
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-maa/forks"><img alt="Forks" src="https://img.shields.io/github/forks/AUTO-MAS-Project/auto-mas-plugin-script-maa?style=flat-square"></a>
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-maa/commits/main"><img alt="最近提交" src="https://img.shields.io/github/last-commit/AUTO-MAS-Project/auto-mas-plugin-script-maa?style=flat-square"></a>
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-maa/graphs/contributors"><img alt="贡献人数" src="https://img.shields.io/github/contributors/AUTO-MAS-Project/auto-mas-plugin-script-maa?style=flat-square"></a>
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-maa/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/AUTO-MAS-Project/auto-mas-plugin-script-maa/ci.yml?style=flat-square"></a>
  <a href="https://pypi.org/project/auto-mas-maa-adapter/"><img alt="PyPI" src="https://img.shields.io/pypi/v/auto-mas-maa-adapter?style=flat-square"></a>
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-maa/blob/main/LICENSE"><img alt="许可证" src="https://img.shields.io/github/license/AUTO-MAS-Project/auto-mas-plugin-script-maa?style=flat-square"></a>
</p>

<!-- maintainers:start -->
**主要负责人**　待组织确认
<!-- maintainers:end -->

## 功能介绍

你可以为每个《明日方舟》账号分别设置日常任务、主备关卡和执行时间，由 MAA 按计划完成游戏内操作。调整配置后，也可以从备份恢复之前的设置。

在 SignFlow 中添加森空岛账号后，就能在「干员养成」中选择绑定的角色，查看干员练度。任务失败时，可以在运行历史中查看报告和截图。如果启用了 OBS 失败回放，还可以回看出错前的画面。

## 首次使用

1. 准备好 [MAA](https://github.com/MaaAssistantArknights/MaaAssistantArknights) 和可以连接的模拟器。先确认 MAA 能连接目标设备。
2. 在 [AUTO-MAS](https://github.com/AUTO-MAS-Project/AUTO-MAS) 插件中心确认已安装并启用 [SignFlow 核心插件](https://github.com/AUTO-MAS-Project/auto-mas-plugin-suite-signflow/tree/main/packages/signflow) 和「MAA 专项」。只使用 MAA 时，无需安装日常便笺、抽卡记录或 Token 获取插件。
3. 在托管列表中新建 MAA 托管，选择 MAA 和设备，添加账号并设置任务。已有托管可直接打开原配置。
4. 先手动执行一次，在运行历史里核对账号、任务结果和报告。确认无误后再加入定时调度。

当前源码的 SDK 和 SignFlow 版本要求见 [pyproject.toml](https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-maa/blob/main/pyproject.toml)。已安装版本请以对应发行包的依赖声明为准。

使用 ModAVD 时，选择支持原生 ModAVD 连接的 MAA，并确认安装目录中有 `extras/modavd_extras.dll`。

### 森空岛练度

预览可复用五分钟内的快照。手动刷新失败时保留旧值，执行前强制刷新失败时不会使用旧快照。

### 可选的失败回放

安装 [OBS 失败回放](https://github.com/AUTO-MAS-Project/auto-mas-plugin-tool-obs-replay)，在工具箱完成配置并开启回放。编辑需要录制的 MAA 托管，在「运行配置」中打开「OBS 失败回放」并保存。每个托管独立设置，默认关闭。

只有账号最终失败时才请求保存回放。重试过程、手动停止和桌面分身不会触发主桌面录制。回放服务不可用时，任务历史仍会保存。

## 问题反馈

遇到问题或有功能建议，请前往 [AUTO-MAS 主仓 Issues](https://github.com/AUTO-MAS-Project/AUTO-MAS/issues) 反馈。

## 参与贡献

先阅读[插件开发与调试](https://doc.auto-mas.top/developer/plugins/fundamentals/develop.html)。后端代码位于 [src/maa_adapter](https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-maa/tree/main/src/maa_adapter)，设置面板、账号编辑和计划组件位于 [frontend](https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-maa/tree/main/frontend)。插件 PR 提交到本仓，涉及宿主通用能力时请先在主仓讨论。历次更新见[更新日志](CHANGELOG.md)。

<details>
<summary>开发、测试与发布说明</summary>

### 归属与运行

- `src/maa_adapter` 持有完整模型、专项 API、配置恢复、作业平台、更新、养成、日志观察与执行逻辑。
- `frontend` 持有编辑页、计划表、养成组件、专项组合函数、元数据及图标；发布流程按锁文件安装依赖，重建面板并将产物打入 wheel 和源码包。
- `i18n` 持有 MAA 专属界面词条，公共词条仍使用 core。HTTP 路径和路由名保留原有公开契约，插件停用后专项 HTTP 路径随调用门排空后卸载。
- L2 持有托管锁、预下载会话与本次进程归属，停止前先确认安装停写和配置保存；L3 使用 `UserExpander`，L4 使用 `ModeWorker`，用户锁内完成恢复。
- 自动代理继续复用宿主的模拟器、通知、历史及社区公共服务；没有创建游戏适配插件。
- 统一下载中心提供预下载文件。安装编排整体移入 L2 仍按已确认的后续任务推进；当前复用宿主公共安装执行及恢复入口，不保留旧 MAA manager。

### 源码结构

```text
src/maa_adapter/
  plugin.py          插件声明、启用预热与公共服务接线
  config/            托管、用户、计划、插件缓存及配置迁移
  tasks/             L3/L4 编排、配置入口、查看入口和共用 GUI 会话
  native/            MAA 配置下发、预设、快照、恢复与基建设置
  updates/           本体、资源、游戏更新及预下载需求
  cultivate/         养成、库存、作业来源和编辑业务
  stages/            关卡解释、缓存访问及活动时段判断
  logs/              MAA 输出解析、统计和截图
  api/               按业务拆分的 HTTP 端点及端点专用模型
  notifications.py   MAA 专属报告内容，投递仍直接使用宿主 Notify
frontend/
  entry.ts           唯一前端能力声明
  plan/              计划表数据协调
  script/            托管编辑
  user/              账号编辑与养成组件
  composables/       插件 API 与编辑会话调用
```

配置和查看分别由 `tasks/config_session.py`、`tasks/view_session.py` 提供入口，
两者共享 `tasks/session.py` 的 GUI 运行与保存确认能力，查看不继承配置入口。
任务执行顺序仍集中在 `tasks/manager.py` 与 `tasks/auto_proxy.py`，
配置转换、养成任务构造和日志解析通过明确调用接入，不引入任务 mixin。

### 关卡数据归属

关卡号、资源关卡和材料名称全部由插件持有。启用时通过插件背景任务组首次获取
MAA 官方资源，以 `MaaPluginConfig.stage_cache` 保存正文、ETag 和检查时间，
由宿主配置框架统一持久化到 `config/plugins/maa_adapter.yaml`。
刷新失败保留已有缓存，停用会结束刷新任务，卸载按插件配置删除语义清理缓存。

插件注册 `/api/plugin/maa_adapter/stages/options` 和 `/stages/overview`，
账号及计划表的主备关卡字段均以 `select(endpoint=...)` 声明选项接口。
当前前端直接使用生成的插件 API 客户端，保留现有编辑器和自定义关卡；
没有接入动态 UI。宿主不再保存关卡缓存，也不保留旧关卡号接口。

### 验证入口

独立仓库复用相邻同版本宿主的隔离夹具：

```powershell
$env:AUTO_MAS_HOST_SOURCE = "D:/Dev/AUTO-MAS"
& "$env:AUTO_MAS_HOST_SOURCE/.venv/Scripts/python.exe" -m pytest tests -q
```

此处覆盖 MAA 的更新、运行额度、原生配置保存和发行包。宿主继续验证插件装载与共享接口。

浏览器通过 `frontend/e2e/run.mjs` 运行 `@plugins|@maa-plan-display|@maa-update`。
进程、网络及设备边界采用隔离替身的检查不代表真实 MAA、游戏或模拟器验收。

打包和发行见[发布说明](docs/PUBLISHING.md)。

</details>

## 关于

### 特别鸣谢

- 感谢 [MaaAssistantArknights](https://github.com/MaaAssistantArknights/MaaAssistantArknights) 社区持续维护《明日方舟》自动化工具 MAA。
- 感谢 [SignFlow](https://github.com/AUTO-MAS-Project/auto-mas-plugin-suite-signflow) 开发者提供森空岛角色与干员练度查询服务。

### 贡献者

感谢以下贡献者对本项目做出的贡献

<a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-maa/graphs/contributors">

  <img src="https://contrib.rocks/image?repo=AUTO-MAS-Project/auto-mas-plugin-script-maa" />

</a>

### Star History

[![仓库 Star 趋势](https://api.star-history.com/chart?repos=AUTO-MAS-Project/auto-mas-plugin-script-maa&type=date)](https://www.star-history.com/?repos=AUTO-MAS-Project/auto-mas-plugin-script-maa&type=date)

### 官方社区

欢迎加入 AUTO-MAS 项目组官方社群！

- QQ 交流群：[957750551](https://qm.qq.com/q/bd9fISNoME)
- QQ 开发者交流群：[1094208135](https://qm.qq.com/q/MJYbfjwScM)
- Telegram：[@AUTO_MAS_top](https://t.me/AUTO_MAS_top)
