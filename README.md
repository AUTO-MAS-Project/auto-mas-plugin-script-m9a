<!-- auto-mas:i18n
{"display_name_i18n":{"de_DE":"M9A-Adapter","sv_SE":"M9A-adapter","zh_TW":"M9A 專項","zh_CN":"M9A 专项","en":"M9A Adapter","ja":"M9A アダプター"},"description_i18n":{"de_DE":"Tägliche Aufgaben in Reverse: 1999 mit M9A ausführen.","sv_SE":"Kör dagliga uppgifter i Reverse: 1999 med M9A.","zh_TW":"用 M9A 跑《重返未來：1999》日常。","zh_CN":"用 M9A 跑《重返未来：1999》日常。","en":"Run Reverse: 1999 daily tasks with M9A.","ja":"M9A で『リバース：1999』のデイリーを実行します。"},"tags_i18n":{"de_DE":["Reverse: 1999", "Skriptadapter"],"sv_SE":["Reverse: 1999", "Skriptadapter"],"zh_TW":["重返未來：1999","腳本轉接"],"zh_CN":["重返未来：1999","脚本适配"],"en":["Reverse: 1999","Script adapter"],"ja":["リバース：1999","スクリプト"]}}
-->

<h1 align="center">AUTO-MAS · M9A 专项</h1>

<p align="center">导入 M9A 项目，为《重返未来：1999》的不同账号编排任务。</p>

<p align="center">
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-m9a/stargazers"><img alt="Stars" src="https://img.shields.io/github/stars/AUTO-MAS-Project/auto-mas-plugin-script-m9a?style=flat-square"></a>
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-m9a/forks"><img alt="Forks" src="https://img.shields.io/github/forks/AUTO-MAS-Project/auto-mas-plugin-script-m9a?style=flat-square"></a>
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-m9a/commits/main"><img alt="最近提交" src="https://img.shields.io/github/last-commit/AUTO-MAS-Project/auto-mas-plugin-script-m9a?style=flat-square"></a>
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-m9a/graphs/contributors"><img alt="贡献人数" src="https://img.shields.io/github/contributors/AUTO-MAS-Project/auto-mas-plugin-script-m9a?style=flat-square"></a>
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-m9a/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/AUTO-MAS-Project/auto-mas-plugin-script-m9a/ci.yml?style=flat-square"></a>
  <a href="https://pypi.org/project/auto-mas-m9a-adapter/"><img alt="PyPI" src="https://img.shields.io/pypi/v/auto-mas-m9a-adapter?style=flat-square"></a>
  <a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-m9a/blob/main/LICENSE"><img alt="许可证" src="https://img.shields.io/github/license/AUTO-MAS-Project/auto-mas-plugin-script-m9a?style=flat-square"></a>
</p>

<!-- maintainers:start -->
**主要负责人**　[@qiyinxi](https://github.com/qiyinxi)
<!-- maintainers:end -->

## 功能介绍

在每个账号的任务队列里安排日常，AUTO-MAS 会按顺序补入启动游戏、切换账号和关闭游戏三个步骤。B 服账号可选「由 MAS 登录」。Windows 上可启动绑定设备，也可只连接已有窗口。

## 首次使用

1. 在插件中心安装并启用 M9A 专项，确认 MFW 项目更新服务可用。
2. 新建托管并导入 M9A 项目目录，选择游戏和设备。
3. 在账号页编辑任务队列，手动运行后核对账号历史。

配套宿主需要不再内置 MFW、M9A、MSS；仍内置时加载本插件会报错并提示换分支。由内置 M9A 升级的托管继续使用已有账号：旧配置里的 `UserData` 在加载时改名为 `users`，UID 与顺序不变。

## 问题反馈

遇到问题或有功能建议，请前往 [AUTO-MAS 主仓 Issues](https://github.com/AUTO-MAS-Project/AUTO-MAS/issues) 反馈。

## 参与贡献

先阅读[插件开发与调试](https://doc.auto-mas.top/developer/plugins/fundamentals/develop.html)。插件源码位于 [src](https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-m9a/tree/main/src)，SDK 和第三方依赖见 [pyproject.toml](https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-m9a/blob/main/pyproject.toml)。历次更新见[更新日志](https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-m9a/blob/main/CHANGELOG.md)。

<details>
<summary>开发、测试与发布说明</summary>

`auto-mas-maafw-interface` 提供项目解析、原生库识别与专项共用代码。`auto-mas-maafw-project-update` 统一管理项目视图、更新、环境和执行进程。依赖版本见 [pyproject.toml](pyproject.toml)。

宿主派发账号并管理配置锁和设备订阅。专项通过本轮的设备句柄控制游戏，按账号记录历史。Windows 支持启动绑定设备或仅连接已有窗口，启动参数由游戏适配插件管理。OBS 失败回放默认关闭，只在主桌面按需请求。

开发时把本仓库目录联接到配套宿主的 `plugins/m9a_adapter`，通过插件中心加载。测试时设置 `AUTO_MAS_HOST_SOURCE` 指向宿主源码目录，在装好本插件依赖（基础服务、公共库、SDK）的 Python 3.12 环境里运行 `python -m pytest tests`。

发布由 AUTO-MAS-Project 的 `publish.yml` 使用 `pypi` 环境与同组织的 PyPI Trusted Publisher 完成。只有匹配包版本的发布标签会上传分发包。

</details>

## 关于

### 特别鸣谢

- 感谢 [M9A](https://github.com/MAA1999/M9A) 开发者维护《重返未来：1999》的任务流程和项目资源。
- 感谢 [AUTO-MAS-MaaFW](https://github.com/AUTO-MAS-Project/AUTO-MAS-MaaFW) 开发者维护项目解析库。

### 贡献者

感谢以下贡献者对本项目做出的贡献

<a href="https://github.com/AUTO-MAS-Project/auto-mas-plugin-script-m9a/graphs/contributors">

  <img src="https://contrib.rocks/image?repo=AUTO-MAS-Project/auto-mas-plugin-script-m9a" />

</a>

### Star History

[![仓库 Star 趋势](https://api.star-history.com/chart?repos=AUTO-MAS-Project/auto-mas-plugin-script-m9a&type=date)](https://www.star-history.com/?repos=AUTO-MAS-Project/auto-mas-plugin-script-m9a&type=date)

### 官方社区

欢迎加入 AUTO-MAS 项目组官方社群！

- QQ 交流群：[957750551](https://qm.qq.com/q/bd9fISNoME)
- QQ 开发者交流群：[1094208135](https://qm.qq.com/q/MJYbfjwScM)
- Telegram：[@AUTO_MAS_top](https://t.me/AUTO_MAS_top)
