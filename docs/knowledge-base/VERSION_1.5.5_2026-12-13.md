# 1.5.5 正式版 · 游戏术语与短句翻译 · 2026-12-13

本轮根据用户要求，将俄语游戏术语调研落实为 **1.5.5 正式版**，补充职业简称、副本指令、组队交易、装备属性与活动语境。已完成构建和离线全量测试，真实游戏验收待执行。

## 玩家能看到的变化

| 原文示例 | 新版处理 |
| --- | --- |
| `стоим кучно` | 集中站 |
| `Разойтись` | 分散站开 |
| `стянуть мобов` | 把怪拉到一起 |
| `отхилиться на фулл` | 把血抬满 |
| `на перезарядке` | 冷却中 |
| `цена выкупа`／`нет ставок` | 一口价／无人出价 |
| `некр`／`разведчик` | 死灵法师／游侠（社区语境拟译） |
| `нужен сап`／`в сап` | 缺辅助／长控；完整招募短句本地命中，长句中的不同搭配向 AI 分别提示 |

内置本地词库由 164 个完整词句键调整为 **251 个**：增加 89 个写法，移出 `сап`、`торг` 两个有歧义的孤词。所有翻译服务均在完整消息命中时直接本地返回，不发请求、不消耗请求间隔或额度。

AI 服务另有 **231 组、263 种写法的上下文提示**，包括原有提示，与本地词库存在重叠，不能相加为独立术语数。174 条调研候选最终采用 206 种写法，其中 82 条目有本地匹配、92 条目仅用于上下文。Google／MyMemory 不读取 AI 提示；这部分长句优化只作用于 Pollinations／DeepSeek 的入站翻译。

同一位置优先匹配较具体的短语，避免长控与辅助互相干扰；俄语实际变格使用明确别名，内置匹配兼容 е／ё。只归一化匹配副本，不修改原消息；个人术语仍以自己的完整键优先。玩家名、物品链接和原有对象保护流程保留。

中文名称为社区语境拟译，尚未核对官方中文客户端；旧攻略只用于词义，不导入历史数值、职业平衡或固定战术。来源与全部候选见[词库记录](GLOSSARY_1.5.5_2026-12-13.md)。

## 版本与代码范围

起始 HEAD 为 `43585c803cec68f530bedbb6ae7c411044a9b4aa`，分支仍为 `codex/status-sync-v1.5.3`；正式版源码以 `v1.5.5` 标签固定，安装包入口为 [GitHub Release](https://github.com/ShanonAns/LB_Allods_ChatBridge/releases/tag/v1.5.5)。`Distribution.cs` 与 `build_package.py` 同步为 1.5.5，派生 EXE、程序集、主插件、Feed、游戏标题和包名；EXE 关于页与文档显示本次更新，1.5.4 说明移入历史。

功能修改集中于 `GameGlossary.cs`；`TranslationServices.cs` 增加全服务本地命中回归并修正测试输出。没有修改采集、Feed、草稿或 Lua 排版算法。既有字形、IME、tooltip、FPS 及历史工具窗口问题继续见[完整交接](HANDOFF_2026-12-10.md)。

## 构建与验证

**正式版标识更新后重新构建，17/17 套件全部通过，耗时 124.198 秒**；开始于 2026-12-13 09:47:12（Asia/Shanghai），构建 3.518 秒。公开输入与 EXE／ZIP SHA256 manifest 校验通过，参考 Lua 5.1 编译通过。

```powershell
python -X utf8 -u native/ChatBridgeReturn/run_tests.py --report build/LB_Allods_ChatBridge-v1.5.5-release-20261213/offline-final.json
```

新增回归覆盖完整短句、大小写、空白、标点、实际变格、е／ё、歧义词不强行本地翻译、不同长短搭配、玩家名和物品包装不做片段替换、个人词表覆盖，以及四个服务本地命中无需密钥且不预留请求间隔。每日或每周的复合表达不作为“每日任务”别名；装备品质修饰不压成通用效能词。

此前单独 provider 报告只是中间的服务切换验证；本次全量包含实际执行 `GameGlossary.RunTests` 的 C# core 套件。全部使用合成离线数据，没有联系翻译服务、发送游戏消息或读取玩家日志、个人配置与密钥。

EXE 文件／产品版本均为 `1.5.5.0`；package 套件验证两个模块同版及干净内嵌资源。已检查[关于页普通截图](../../build/offline-ui-e176a7652f064ee5bae19294608aeac7/companion-about.png)与[窄窗截图](../../build/offline-ui-e176a7652f064ee5bae19294608aeac7/companion-about-compact.png)：更新说明可读，窄窗可滚动查看。离线截图不替代真实游戏验收。

## 冻结交付

| 交付 | 字节数 | SHA256 |
| --- | ---: | --- |
| [EXE](../../build/LB_Allods_ChatBridge-v1.5.5-release-20261213/LB_Allods_ChatBridge-v1.5.5.exe) | 2,224,640 | `164a8e56167190937375dd429eaaa93b9133f5f1993c59af4207f05d95d0d04d` |
| [ZIP](../../build/LB_Allods_ChatBridge-v1.5.5-release-20261213/LB_Allods_ChatBridge-v1.5.5.zip) | 806,805 | `b5257ebac974d020f7e4756d305373e8269a502f2fd7593229361c05718a9fce` |
| [17/17 全量报告](../../build/LB_Allods_ChatBridge-v1.5.5-release-20261213/offline-final.json) | 58,705 | `63437c293cc4dd0549d95740a9423b18f63b1550c6309f112fdf81885b12edc7` |
| [构建清单](../../build/LB_Allods_ChatBridge-v1.5.5-release-20261213/build-manifest.json) | 6,703 | `2e6b73b44cf204117375a776fed37c9b39d3b762f727fd870a53a2d755b79c97` |

另见 [SHA256SUMS](../../build/LB_Allods_ChatBridge-v1.5.5-release-20261213/SHA256SUMS.txt) 与[机器交付记录](../../build/LB_Allods_ChatBridge-v1.5.5-release-20261213/delivery.json)。ZIP CRC 正常且仅含一份同名 EXE，与独立 EXE 逐字节一致；1.5.4 冻结 EXE、ZIP、报告和 manifest 四项指纹与历史记录一致。

`build/` 为本机忽略产物，干净克隆不会自动获得这些文件。正式版使用独立 `v1.5.5` 标签和 [GitHub Release](https://github.com/ShanonAns/LB_Allods_ChatBridge/releases/tag/v1.5.5)，附件为本表对应 EXE 与 ZIP；1.5.4 与更早候选及已发布附件保持原样。

## 安装、验收与回退

退出旧助手托盘进程与游戏，打开本版 EXE 并点击“开始翻译／安装并开始翻译”，随后重启游戏，同时启用“巫师之怒聊天翻译 1.5.5”和“巫师之怒翻译同步 1.5.5”。只打开 EXE 不会更新游戏资源。

重点核对上述短句的实际译文、长句中的辅助与长控／议价与交易、职业中文习惯、物品链接和玩家名保留、个人词表覆盖，以及原有连续同步和回复流程。仍需自己核对译文、频道与收件人并手动发送。

1.5.5 功能修改前公开文件备份在 [source-backup](../../build/LB_Allods_ChatBridge-v1.5.5-glossary-20261213/source-backup/)，本轮功能开发起始工作树为空差异；正式版标识修改前的文档与界面另存于 [source-backup-pre-official](../../build/LB_Allods_ChatBridge-v1.5.5-release-20261213/source-backup-pre-official/)。源代码回退只恢复本轮相关文件，不整体硬重置或触碰私人数据。整包回退时退出游戏和助手，使用[1.5.4 冻结包](VERSION_1.5.4_2026-12-11.md)点击开始安装，再重启两个同版本模块。
