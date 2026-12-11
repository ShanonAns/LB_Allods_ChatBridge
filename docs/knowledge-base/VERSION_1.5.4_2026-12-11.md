# 1.5.4 候选 · 版号与更新说明 · 2026-12-11

用户要求为本轮游戏内阅读和回复更新独立版号，并在程序内说明变化。当前源码从 1.5.3 升为 **1.5.4 候选**；保留原有未提交实现和全部历史候选，真实游戏验收仍待执行。

## 玩家更新内容

- 新聊天先显示本地原文，译文返回后在原位置接管。
- 小窗口采用紧凑导航和“更多”菜单，可查看连接／服务状态详情与完整译文。
- 取消或断线后不填入迟到旧稿，保留中文供手动重试；不覆盖聊天栏已有文字，仍由玩家手动发送。
- 修复装备消息附近的漏句、重复和顺序异常，改进遮挡未读、搜索返回和复制最新译文。
- 减少滚动与刷新时的重复排版；实际游戏流畅度与 FPS 尚待现场验证。

## 版本与代码范围

`Distribution.cs` 与 `build_package.py` 同步为 1.5.4，派生 EXE 文件／程序集版本、游戏主模块与同步模块名称／说明／元数据、游戏标题和 EXE／ZIP 文件名均按该版本生成。EXE“关于项目”的“本次更新”采用以上玩家说明，1.5.3 的连接同步说明移入历史，两个 README 与知识库当前入口同步。

本次版号整理没有更改采集、Feed、草稿、未读或排版算法。功能与修前／修后依据仍见[1.5.3 审核修复](IN_GAME_AUDIT_FIX_2026-12-10.md)及[完整交接](HANDOFF_2026-12-10.md)；旧文档和旧包身份不改写。

分支仍为 `codex/status-sync-v1.5.3`。本轮起始 HEAD 为 `9684cfb1c257742565d9eeb5006113288d4be2d2`，构建包含当时全部工作树实现；后续源码提交不改变冻结包身份。2026-12-11 用户要求提交并推送到 GitHub，最终提交身份以 Git 日志与远端分支为准；未创建版本标签或 Release。

## 构建与验证

**本轮从 1.5.4 源码重新构建，17/17 套件通过，耗时 90.690 秒**；开始时间 2026-12-11 12:34:04（Asia/Shanghai），构建 2.828 秒，全部公开输入及 EXE／ZIP manifest 新鲜度校验通过。

执行命令：

```powershell
python -X utf8 -u native/ChatBridgeReturn/run_tests.py --report build/version-1.5.4-20261211/offline-final.json
```

当前冻结交付独立于普通构建输出：

| 交付 | 字节数 | SHA256 |
| --- | ---: | --- |
| [EXE](../../build/LB_Allods_ChatBridge-v1.5.4-version-20261211/LB_Allods_ChatBridge-v1.5.4.exe) | 2,206,720 | `4115af5686c6507532b85cecef16e7948b2b512c9f3ba9d3759b1fd9bb6de8a2` |
| [ZIP](../../build/LB_Allods_ChatBridge-v1.5.4-version-20261211/LB_Allods_ChatBridge-v1.5.4.zip) | 799,129 | `5dc50b7f59378655c9eda0e5b19d3143c8d12e5ea36f7a7bf211c67a51509cde` |
| [17/17 全量报告](../../build/LB_Allods_ChatBridge-v1.5.4-version-20261211/offline-final.json) | 58,695 | `00f95be1b0f3c455996f8107393bceadc4a2f59dc7dcfb0efc87d21e4c8d3329` |
| [构建清单](../../build/LB_Allods_ChatBridge-v1.5.4-version-20261211/build-manifest.json) | 6,703 | `668f813725eaa4a554b005d3ec4346c7c27bb1207fc4740abd4eef59d30f2fd5` |

另见 [SHA256SUMS](../../build/LB_Allods_ChatBridge-v1.5.4-version-20261211/SHA256SUMS.txt) 和[机器可读交付记录](../../build/version-1.5.4-20261211/delivery.json)。ZIP CRC 正常，仅含同一份 EXE，逐字节一致；旧 1.5.3 冻结包的四项 SHA256 再次核对未变。

已核对文件／产品版本为 `1.5.4.0`，两个模块名称与元数据为 `1.5.4`，Lua 使用参考 Lua 5.1 编译通过。现有 package／ui 套件覆盖内置资源、两个模块、安装恢复与关于页；新关于页的[普通截图](../../build/offline-ui-c2ec174a12d648d395daef43b82aab92/companion-about.png)和[窄窗截图](../../build/offline-ui-c2ec174a12d648d395daef43b82aab92/companion-about-compact.png)已人工检查，五条更新内容可读，窄窗通过滚动查看。离线截图与测试均不替代真实游戏验收。

## 安装与保留项

退出旧助手托盘进程和游戏，打开 1.5.4 EXE 后点击“开始翻译／安装并开始翻译”，再重启游戏并同时启用“巫师之怒聊天翻译 1.5.4”和“巫师之怒翻译同步 1.5.4”。只替换 EXE 不会更新游戏资源。

真实字体、IME、物理热区、连续 tooltip 和 FPS 未验收；历史工具窗口的 880×650 偶发裁剪及 620×450 筛选栏 1px 溢出仍保留，参见[交接待办](HANDOFF_2026-12-10.md#7-尚未完成的工作与优先顺序)。

## 备份与回退

本次修改前的公开文件和工作树差异保存在 [baseline](../../build/version-1.5.4-20261211/baseline/)，与之前未提交实现分别可核对；不要将整个工作树硬重置到 HEAD。

[1.5.3 冻结包与 SHA256](IN_GAME_AUDIT_FIX_2026-12-10.md#修后候选和全量报告)原样保留。整包回退时退出助手与游戏，用匹配旧 EXE 点击开始安装，再重启两个同版模块。受管安装快照保持原路径，不通配符删除插件或玩家数据。
