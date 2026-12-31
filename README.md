<!-- auto-mas:i18n
{"display_name_i18n":{"de_DE":"M9A-Adapter","sv_SE":"M9A-adapter","zh_TW":"M9A 專項","zh_CN":"M9A 专项","en":"M9A Adapter","ja":"M9A アダプター"},"description_i18n":{"de_DE":"Tägliche Aufgaben in Reverse: 1999 mit M9A ausführen.","sv_SE":"Kör dagliga uppgifter i Reverse: 1999 med M9A.","zh_TW":"用 M9A 跑《重返未來：1999》日常。","zh_CN":"用 M9A 跑《重返未来：1999》日常。","en":"Run Reverse: 1999 daily tasks with M9A.","ja":"M9A で『リバース：1999』のデイリーを実行します。"},"tags_i18n":{"de_DE":["Reverse: 1999", "Skriptadapter"],"sv_SE":["Reverse: 1999", "Skriptadapter"],"zh_TW":["重返未來：1999","腳本轉接"],"zh_CN":["重返未来：1999","脚本适配"],"en":["Reverse: 1999","Script adapter"],"ja":["リバース：1999","スクリプト"]}}
-->

# AUTO-MAS M9A Adapter

从 AUTO-MAS 插件中心安装并启用 M9A 专项。新建托管时导入 M9A 项目目录，在账号页编辑任务队列。启动游戏、切换账号、关闭游戏这三项由 MAS 按固定顺序补进队列；B 服可以选「由 MAS 登录」。

本轮面向 `auto-mas-core==5.10.0b2.dev6`。`auto-mas-maafw-interface` 提供项目解析、原生库识别与专项共用代码。`auto-mas-maafw-project-update` 统一管理项目视图、更新、环境和执行进程。依赖版本见 [pyproject.toml](pyproject.toml)。

宿主派发账号并管理配置锁和设备订阅。专项通过本轮的设备句柄控制游戏，按账号记录历史。Windows 支持启动绑定设备或仅连接已有窗口，启动参数由游戏适配插件管理。OBS 失败回放默认关闭，只在主桌面按需请求。

配套宿主需要不再内置 MFW、M9A、MSS；仍内置时加载本插件会报错并提示换分支。由内置 M9A 升级的托管继续使用已有账号：旧配置里的 `UserData` 在加载时改名为 `users`，UID 与顺序不变。

开发时把本仓库目录联接到配套宿主的 `plugins/m9a_adapter`，通过插件中心加载。测试时设置 `AUTO_MAS_HOST_SOURCE` 指向宿主源码目录，在装好本插件依赖（基础服务、公共库、SDK）的 Python 3.12 环境里运行 `python -m pytest tests`。

发布由 AUTO-MAS-Project 的 `publish.yml` 使用 `pypi` 环境与同组织的 PyPI Trusted Publisher 完成。只有匹配包版本的发布标签会上传分发包。

## 更新日志

用户可见的改动请在 [changelog.d](changelog.d/README.md) 新增一条碎片，不直接改根更新日志。发版 PR 提升版本后运行 `python scripts/changelog.py collect`；合并后仍由维护者按原办法推送版本标签发布。
