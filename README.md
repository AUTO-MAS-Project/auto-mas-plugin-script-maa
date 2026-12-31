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

# AUTO-MAS MAA Adapter

以主程序插件迁移合并提交 `a617ddd11bb0e2e3e55ac6980a3cf23d47fdff78` 为核对基准，全量承接 MAA 专项。旧 `app/task/MAA`、宿主内置 MAA 配置类及内置注册已移除，不提供旧导入路径转发。

## 安装与发布

用户可见的改动请在 [changelog.d](changelog.d/README.md) 新增一条碎片，不直接改根更新日志。发版 PR 提升版本后运行 `python scripts/changelog.py collect`；合并后仍由维护者按原办法推送版本标签发布。

发行包名为 **`auto-mas-maa-adapter`**，Python 导入名和插件 ID 为 **`maa_adapter`**。
2.0.5 支持从 5.10.0-beta.4 起的 AUTO-MAS 5.10 系列（`auto-mas-core>=5.10.0b4,<5.11`），使用 Python 3.12。AUTO-MAS 5.10.0-beta.1 可继续使用 0.1.8。
MAA 专项还需要启用 SignFlow 核心插件（`auto-mas-signflow>=1.0.0,<2`）。无需安装便笺、抽卡或登录工具。
插件从市场安装后，不需要单独安装 MAA 适配源码。

PyPI Trusted Publishing、构建、打标签发布及市场安装验证见 [发布说明](docs/PUBLISHING.md)。
wheel 随附本次构建的 MAA 面板和语言资源，由匹配的桌面宿主加载。

历次更新见 [更新日志](CHANGELOG.md)。

## 使用

源码工作区及 Runtime 源码目录发现本插件后，首次按随附插件声明启用；之后尊重插件中心的启用选择。
在托管列表正常新建 MAA，使用原有的托管、账号、养成和计划界面。旧托管、账号与计划的 UID 和配置保持不变。
不再提供“创建测试托管”的临时设置入口。

使用 ModAVD 时，请选择支持原生 ModAVD 连接的 MAA，并确认 ModAVD 安装目录中包含 `extras/modavd_extras.dll`。

## 归属与运行

- `src/maa_adapter` 持有完整模型、专项 API、配置恢复、作业平台、更新、养成、日志观察与执行逻辑。
- `frontend` 持有编辑页、计划表、养成组件、专项组合函数、元数据及图标；发布流程按锁文件安装依赖，重建面板并将产物打入 wheel 和源码包。
- `i18n` 持有 MAA 专属界面词条，公共词条仍使用 core。HTTP 路径和路由名保留原有公开契约，插件停用后专项 HTTP 路径随调用门排空后卸载。
- L2 持有托管锁、预下载会话与本次进程归属，停止前先确认安装停写和配置保存；L3 使用 `UserExpander`，L4 使用 `ModeWorker`，用户锁内完成恢复。
- 自动代理继续复用宿主的模拟器、通知、历史及社区公共服务；没有创建游戏适配插件。
- 统一下载中心提供预下载文件。安装编排整体移入 L2 仍按已确认的后续任务推进；当前复用宿主公共安装执行及恢复入口，不保留旧 MAA manager。

## 源码结构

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

## 关卡数据归属

关卡号、资源关卡和材料名称全部由插件持有。启用时通过插件背景任务组首次获取
MAA 官方资源，以 `MaaPluginConfig.stage_cache` 保存正文、ETag 和检查时间，
由宿主配置框架统一持久化到 `config/plugins/maa_adapter.yaml`。
刷新失败保留已有缓存，停用会结束刷新任务，卸载按插件配置删除语义清理缓存。

插件注册 `/api/plugin/maa_adapter/stages/options` 和 `/stages/overview`，
账号及计划表的主备关卡字段均以 `select(endpoint=...)` 声明选项接口。
当前前端直接使用生成的插件 API 客户端，保留现有编辑器和自定义关卡；
没有接入动态 UI。宿主不再保存关卡缓存，也不保留旧关卡号接口。

## 验证入口

独立仓库复用相邻同版本宿主的隔离夹具：

```powershell
$env:AUTO_MAS_HOST_SOURCE = "D:/Dev/AUTO-MAS"
& "$env:AUTO_MAS_HOST_SOURCE/.venv/Scripts/python.exe" -m pytest tests -q
```

此处覆盖 MAA 的更新、运行额度、原生配置保存和发行包。宿主继续验证插件装载与共享接口。

浏览器通过 `frontend/e2e/run.mjs` 运行 `@plugins|@maa-plan-display|@maa-update`。
进程、网络及设备边界采用隔离替身的检查不代表真实 MAA、游戏或模拟器验收。

## 森空岛练度

在 SignFlow 添加森空岛账号后，可在干员养成中选择绑定的明日方舟角色。原有绑定沿用账号组和游戏 UID。角色列表和练度分别通过 `signflow.skland.roles` 与 `signflow.skland.progression` 获取。预览可复用五分钟内的快照，手动刷新失败时保留旧值。

执行前同步失败时，MAA 会像未绑定森空岛时一样，先用当前账号的本地识别档案规划养成，再随原队列的「更新数据」识别干员。补跑时不重复执行已完成的「更新数据」。档案过期可能导致多刷材料。缺少必要练度的干员本轮暂缓，目标保留。下轮会自动重试森空岛同步。

## OBS 失败回放

安装「OBS 失败回放」插件，在工具箱中完成配置并开启回放。然后编辑需要录制的 MAA 托管，在「运行配置」中打开「OBS 失败回放」并保存。每个托管独立设置，默认关闭。未安装或停用插件时隐藏此项，重新启用插件后保留原设置。

开启后，MAA 仅在账号最终失败时请求 `obs.save_replay`，将返回的视频与失败截图一同归档。服务不可用时照常保存历史。重试过程、手动停止和桌面分身不采集主桌面。
