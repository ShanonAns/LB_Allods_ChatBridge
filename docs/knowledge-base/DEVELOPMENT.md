# 开发与发布手册

本手册用于避免已经遇过的问题再次出现。改动前先读[当前进度](CURRENT_STATE.md)与相关 [KB 案例](INCIDENTS.md)，不要从旧截图或单个“测试通过”结论推断现状。

## 开始修改前

1. 核对分支、HEAD、工作树和当前版本；保留他人尚未提交的改动。
2. 明确修改对象是 EXE 窗口、游戏 Form、Feed、采集／翻译，还是安装包；逐项定义验收范围。
3. 修改已有文件前保留可恢复副本；临时备份放在被忽略的 `build/` 等目录，写入使用临时文件再原子替换。不要提交玩家数据。
4. 先找最近稳定提交和相关回归，局部修复；UI 美化不顺手改采集生命周期或协议身份。

<a id="tests"></a>
## 通用测试入口

在仓库根目录运行，环境需满足 Windows／.NET 构建要求及 Python 依赖；参考 Lua 5.1 来自 `lupa==2.8`。

```powershell
python -m pip install lupa==2.8
python -X utf8 -u native/ChatBridgeReturn/run_tests.py --list
python -X utf8 -u native/ChatBridgeReturn/run_tests.py --report build/offline-report.json
```

已有**与当前公开输入相符**的构建后，可定向回归：

```powershell
python -X utf8 -u native/ChatBridgeReturn/run_tests.py --suite feed provider icons display resize reader --no-build
```

`--no-build` 仍核对 manifest 的相对路径、大小和 SHA256；源码或包不匹配时应重新构建，不能跳过新鲜度校验。正常构建目标被运行中的 EXE 占用时，先退出旧助手，或按明确隔离方案生成另一路径，不覆盖／冒充旧包。

不要用 Python `-O` 或 `PYTHONOPTIMIZE`，这些夹具依靠断言。测试运行器拒绝顶层优化、清理子进程优化环境，并为超时终止子进程树。离线测试注入服务响应／剪贴板写入器，不用真实 Key、玩家日志或真实游戏目录做 fixture。

当前共有 17 套：`lua51 runner cache diagnostics core draft compose display icons feed resize provider capture reader return package ui`。这是套件数量，非断言总数或耗时；以 `--list` 实际输出为准。`reader` 包含[交接阅读回归](../../native/ChatBridgeReturn/test_reader_handoff.py)、[本地原文预览回归](../../native/ChatBridgeReturn/test_preview.py)和[会话状态回归](../../native/ChatBridgeReturn/test_conversations.py)。1.6 的 `reader` 还执行[聊天界面](../../native/ChatBridgeReturn/test_chat_ui.py)、[会话界面](../../native/ChatBridgeReturn/test_conversation_ui.py)和[登录边界](../../native/ChatBridgeReturn/test_conversation_boundary.py)回归。

`return` 包含[双模块回传](../../native/ChatBridgeReturn/test_game_roundtrip.py)。它将待交付的 EXE 安装到临时模拟目录，加载其中的 Lua 和 XDB，由游戏事件夹具生成 CHAT6。临时编译的小程序引用同一 EXE 的采集解析器、队列、内置词库、消息合并和发布方法，两个独立 Feed 环境分别导入待译与已译快照。断言译文在原窗口只出现一次，保留来源、顺序、频道和原有草稿。夹具直接交接 CHAT6，不启动真实游戏或远端翻译。

## 改什么，至少检查什么

| 修改范围 | 关键测试／约束 |
| --- | --- |
| Lua 主块、初始化、生成脚本 | `lua51`、`package`；200 可编译／201 拒绝，失败保留旧包 |
| 图标／文字／主题／窗口尺寸 | `icons display resize reader package`；多物品、无纹理、品质色、窄窗、缩放、取消拖动 |
| Feed、心跳、管理重载 | `feed capture provider display resize ui`；独立 VM、禁止 frame 发送、异常隔离、交互期间同步、纯心跳不重绘 |
| 服务切换／黄色通知 | `provider feed ui`；`ui` 覆盖 EXE 服务切换集成夹具；准确 ACK、旧快照、忙边界、发布失败重试及真实错误保留 |
| 采集、协议、数量、颜色 | `capture core return reader`；CHAT 解析、编码、去重、预算、事件方向与字段来源 |
| 未读、筛选、搜索、复制 | `reader display resize core ui`；锚点、清屏范围、未显示不误读、原文字段与剪贴板回执 |
| 术语与短句 | `core package`；本地完整词句、AI 整词提示、歧义上下文、е／ё内置归一化、个人表优先及名字／物品片段保护 |
| 中文发言／会话草稿 | `compose draft return reader core ui`；字符／字节、公共与 A／B／同名异服隔离、pending 拒切、取消后迟到回执、登录清理、配置无正文、模型和可见控件双回读 |
| 安装／版本／分发 | `package core ui`；双模块同版、未知目录哨兵、备份恢复、干净嵌入、ZIP 单 EXE |
| 缓存／诊断／运行器 | 对应 `cache diagnostics runner`，以及受影响的下游套件 |

统一测试会先构建，再跑套件及新鲜度校验。候选程序发布前跑全套；只改 Markdown 时检查链接、事实、Git 白名单和 diff 即可，不据此宣称重新测过程序。

## GUI 和图标回归最低场景

- 窄／宽窗口、1x／2x 缩放、拉伸结束和取消；版本号、标题、清屏、状态、按钮和文字不重叠。
- 0／1／多位数未读，顶部／收起／设置／弹窗分别检查；到最新按钮可点、数量正确。
- 1／2／4 件物品、长短名、数量、无纹理、品质色、原文开关；不能硬限一行只放两件。
- 至少六轮默认三秒纯数据刷新：同一主 Form、标题、文字与图标对象保持，不产生不必要原生写入。
- 打开设置、历史、搜索、输入、tooltip、拖动时持续发布；长时间运行、暂停恢复、重启 EXE 后继续采集。
- 原生纹理丢失模拟与 Lua 缓存命中分开测试；图标失败要回退正文，不能让整个 GUI 失效。

这些既是离线 fixture 清单，也是游戏内复核清单。通过合成几何检查仍不能代替原生渲染和鼠标命中。

1.6 的新增路径按 [G01–G12 矩阵](GUI_1.6_PLAN_2026-12-13.md)逐项记录，不能以沿用主题、已有筛选或一个显示套件代替逐条原文、阅读分界、本人提及、底部编辑和私聊草稿的独立证据。`ChatConversations.lua` 必须在 Bridge 前加载，并出现在公开构建输入、生成资源及 Lua 5.1 预检清单中；同时核验从 EXE 实际安装到临时目录的脚本顺序。

EXE 历史工具应运行实际 WinForms `ReaderWindowFixture`，保留原有客户区、至少三条可见结果和工具栏对齐断言，并递归检查嵌套子控件边界。至少覆盖 **880×650、620×450、740×520、1100×720、620×650、880×450**，最后回到 880×650，保留常规与最小尺寸截图。当前局部探针已证明旧 620×450 筛选栏有 1px 内部越界，新布局通过上述尺寸；历史 880 偶发问题未复现，不能据此宣称根因已定位。本轮还核对了时间列完整显示，统一 `ui` 套件已通过。

会话界面回归应核验：一个持久原生编辑框、公共／A／B 与同名异服草稿隔离、当前登录私聊列表、按具体消息回复、等待中拒切、取消后 B 不接收迟到 A、未知／新登录清理全部临时正文与 pending。验证未提交的草稿不写入配置或日志，会话切换不调用官方开框、写入、发送或路由接口；这不等于真实 IME 或官方发送验收。

## 打包与版本管理

构建入口为 [build_package.py](../../native/ChatBridgeReturn/build_package.py)。它从公开输入白名单生成干净临时插件资源，先做参考 Lua 5.1 预检与 C# 编译，完成 ZIP 后再发布；ZIP 只包含同名 EXE。不要从已经安装的游戏目录反向打包。

版本同步核对：构建常量、EXE 关于页／文件版本、两个模块名称与介绍、内置资源、README、包名和更新记录。若两个候选源码仍用同一版本号，必须保留不同目录、提交与 SHA256，不以文件名证明身份。

开发构建与正式发布产物分别冻结；源码提交、Git 标签、GitHub Release 和附件各自核对。**1.6.0 游戏内聊天窗发布版已完整构建，17 套自动化测试通过，实机待测。发布标记为 `v1.6.0`，1.5.5 保留用于回退。** 1.6 从 `v1.5.5` / `1645e0beb98aa17892cd8124e66ddc57ac28f07a` 开始，当前证据、待测项和产物状态见[1.6 记录](VERSION_1.6.0_2026-12-13.md)。本轮发布冻结目录为 `build/LB_Allods_ChatBridge-v1.6.0-release-20261215/`；此前本地候选目录保持原样。历史 [1.5.5 记录](VERSION_1.5.5_2026-12-13.md)、[词库记录](GLOSSARY_1.5.5_2026-12-13.md)、`build/LB_Allods_ChatBridge-v1.5.5-release-20261213/` 冻结目录与 [1.5.4 记录](VERSION_1.5.4_2026-12-11.md)及其冻结包保持原样；它们的真实游戏验收状态也不由本轮离线测试补齐。

玩家更新记录用简短完整句写“更新了什么”；同类 bug 可合并，但保留有用的旧版本阶段。原因、实验、测试与未解决边界放知识库，不把开发对话塞进“关于”。

## 推送源码前

```powershell
git status --short
git diff --check
git diff --stat
git diff --cached --stat
```

仅暂存确认的公开文件，不用全目录上传代替审查。`.gitignore` 默认忽略全部，只精确放行源码、素材和本知识库 Markdown；不要放开整个 `build/`、研究目录或个人配置。检查当前索引并不等于已审计所有 Git 历史。

推送后确认当前分支远端 SHA 与本地提交一致。网络受环境代理影响时遵循现有本地设置，凭证、代理口令不得写入说明或远端 URL。不要把尚未完成的推送／正式发布报告成成功。

<a id="rollback"></a>
## 回退与旧插件清理

- 优先回到有明确包指纹和验收记录的稳定点；源码用有范围的差异／revert，不直接覆盖未知工作树。
- 回退 EXE 后仍需点击开始安装匹配插件，再重启游戏；只换 EXE 不保证游戏资源回退。
- 保留旧安装包和安装记录。手工备份可放在游戏插件目录外；安装器管理的快照保持原位和名称，不手工移动，交由安装器恢复。受管快照已归档活动描述符以防误启用，移动它们会破坏路径校验和回退。
- 清理前验证目录绝对路径确在目标游戏插件目录内，并核实管理标记及安装记录。未知目录、其他插件与玩家数据不删。
- 不按 `ChatBridge*`、`backup*` 一类名字递归批删；使用安装器识别和可恢复路径。需要手动移除时先停游戏／助手并保留恢复副本。
- 旧 `Initial.lua` 和个人收藏有隐私且可能有恢复价值，不提交 Git，不把它们当代码备份公开。

## 修复完成后的记录

更新 [INCIDENTS.md](INCIDENTS.md) 对应条目和 [CURRENT_STATE.md](CURRENT_STATE.md)：提交、影响版本、测试报告、游戏内结果、未解决项与回退点。若同类问题复发，新增复发证据，不删除以前“离线通过”的事实，也不把它当作驳回反馈的依据。
