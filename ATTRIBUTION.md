# 来源与声明 / Attribution

## 原始项目

本仓库基于 **[CharlesPikachu/musicdl](https://github.com/CharlesPikachu/musicdl)** 构建。

- 原作者：**Zhenchao Jin（微信公众号：Charles的皮卡丘）**
- 上游仓库：<https://github.com/CharlesPikachu/musicdl>
- 上游版本：`2.14.2`（本仓库同步时的提交：`e204b2e`）
- 许可证：**PolyForm Noncommercial License 1.0.0**，全文见 [LICENSE](LICENSE)

原项目的核心音乐搜索与下载能力（`musicdl/` 目录下的库代码）均来自上游，版权归原作者所有。本仓库完整保留了原始 LICENSE 与版权声明。

## 本仓库的改动

在原始库的基础上，本仓库增加了图形界面及本地化配置：

1. `app/server.py`：基于 Flask 的本地 Web API，封装搜索、下载、任务进度、文件列表与目录配置。
2. `app/index.html`：单页图形界面，支持多音源勾选、搜索结果展示、多选下载、进度显示、下载目录设置。
3. `启动音乐下载器.bat` / `MusicDL 一键启动.bat`：Windows 一键启动脚本。
4. 高速模式：跳过搜索阶段耗时且不稳定的第三方解析接口，依赖官方音源返回可下载地址；可在界面中开关。
5. 音源列表调整：因原项目网易云音源依赖的第三方接口 `api.bileizhen.top` 被安全软件拦截，图形界面中未列出该音源（库代码本身未删改）。

## 使用提醒

- 本项目为**非官方衍生版本**，仅供个人学习与研究使用，请遵守原项目许可证中的非商业条款。
- 使用过程中遇到核心下载能力的问题，请优先向上游项目反馈：<https://github.com/CharlesPikachu/musicdl/issues>
- 界面相关的问题可在本仓库提出。
