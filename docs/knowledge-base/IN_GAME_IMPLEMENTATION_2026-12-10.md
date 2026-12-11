# 游戏内聊天翻译实施记录 · 2026-12-10

> 本页冻结首轮实施及其候选，保留作历史对照和实机复测清单；当前应使用[审核修复后的 1.5.3 候选](IN_GAME_AUDIT_FIX_2026-12-10.md)。首轮的 17/17 报告不包含后来发现的组合边界。

本轮在 `codex/status-sync-v1.5.3`、HEAD `9684cfb` 的原工作树继续实现，保留既有未提交修复。产品仍由原生 Lua/XDB 游戏插件与后台翻译助手组成，版本保留为 **1.5.3 候选**。本记录对应当前实施，不把前次 HTML 交互样稿或 WinForms 截图作为游戏渲染证据。

## 构建与交付状态

阶段 A：**7/7 离线套件通过，22.094 秒**，是本轮早期源码快照的证据。阶段 B：**8/8 通过，44.287 秒**（2026-12-10 16:57:25，北京时间），是本轮整合中间快照；后续显式导航和诊断增强由最终全量重新覆盖。

最终从冻结源码先构建再验证：**17/17 全部通过，79.970 秒**；报告起始时间 2026-12-10 **17:34:31（Asia/Shanghai）**，构建 4.109 秒，公开输入／EXE／ZIP SHA256 新鲜度通过。`reader` 套件内同时运行 handoff 与 preview，因此总数保持 17，不把内嵌用例另算为套件。

### 最终候选交付

| 文件 | 字节数 | SHA256 |
|---|---:|---|
| [1.5.3 候选 EXE](../../build/LB_Allods_ChatBridge-v1.5.3-in-game-20261210/LB_Allods_ChatBridge-v1.5.3.exe) | 2,199,040 | `4a1ccd7a3061d7ac3e77e2e121948ebf8239cb0135e1d31f06173f315613b08b` |
| [1.5.3 候选 ZIP](../../build/LB_Allods_ChatBridge-v1.5.3-in-game-20261210/LB_Allods_ChatBridge-v1.5.3.zip) | 796,329 | `33de286ffa7006443c15f93b9d26491ca8bb1b936b8407f893d5fd203325f5c1` |
| [完整 17 套 JSON](../../build/LB_Allods_ChatBridge-v1.5.3-in-game-20261210/6-1sol-final.json) | 52,113 | `6a3704f8f52b5c54f2c8b48aa3806e19c911df280dc318ce3347e65d9fee7381` |

ZIP CRC 检查通过，只有 EXE 一个条目，与独立候选逐字节一致；冻结副本不包含工作目录中的旧 `.new` 或测试文件。另有[构建清单](../../build/LB_Allods_ChatBridge-v1.5.3-in-game-20261210/build-manifest.json)、[SHA256 清单](../../build/LB_Allods_ChatBridge-v1.5.3-in-game-20261210/SHA256SUMS.txt)和[机器可读交付核对](../../build/6-1sol-delivery.json)。交付核对记录测试 Python 输入指纹，避免只根据文件名或版本号认包。

- [阶段 A JSON](../../build/6-1sol-stage-a.json)
- [阶段 B JSON](../../build/6-1sol-stage-b.json)
- [当前构建入口](../../native/ChatBridgeReturn/build_package.py)
- [统一测试入口](../../native/ChatBridgeReturn/run_tests.py)

未执行 git commit、push 或 Release 操作；未安装到真实游戏、未发送游戏消息。原工作树快照与旧候选保留在 [实施前备份目录](../../build/handoff-implementation-baseline/)。

## 实现和修前／修后证据

| 项目 | 实现 | 修前与修后 |
|---|---|---|
| A1：采集配对 | [ChatCapture.lua](../../native/ChatBridgeReturn/ChatCapture.lua) 只合并相同信封、同登录、500ms 内的异源一对一事件；原始正文精确证据优先于对象名称投影，同强度 FIFO。保留原物品跨度、品质、对象身份和首事件时间 | 新增回归先失败；修后 rich/plain 两种顺序、两对交错、同源同文连发均保留正确条数。100ms 后独立 `heal now` 不丢失 |
| A2：草稿所有权 | [Bridge.lua](../../native/ChatBridgeReturn/Bridge.lua) 填入前两次核对当前 pending ID、语言、助手发布代、游戏登录绑定、ready 状态和 draftRevision；[Program.cs](../../native/ChatBridgeReturn/Program.cs) 仅发布匹配的关联草稿 | 旧候选 A、B 均取消后，迟到 A 会填入；新实现填入 0、发送 0。独立手动草稿仍按原条件恰填一次 |
| A3：连接与重试 | [Companion.cs](../../native/ChatBridgeReturn/Companion.cs) 在断线、35 秒过期、捕获代更换时结束旧发言；合法显式 B 可接替旧 A，旧 A 的结果／异常／回执不覆盖 B；游戏端按状态租约释放等待，保存中文，不自动重发 | 旧候选 stale `capture=true` 仍提交并锁住；换助手仍保留旧 pending。新版同输入拒绝提交，恢复后仅显式点击重试。另测游戏 15 秒租约早于助手 35 秒失效的竞态 |
| A4：实际可见才已读 | [Bridge.lua](../../native/ChatBridgeReturn/Bridge.lua) 在正文格式设置与 Show 成功且行实际在阅读区域内后，按来源确认已读 | 旧候选短屏发言卡遮住正文仍清私聊未读；新版轨迹 `0→1→1→0`，频道不匹配时继续保留 1 |
| A5：CP936 搜索与清屏 | [Bridge.lua](../../native/ChatBridgeReturn/Bridge.lua) 按 CP936 字符边界做 ASCII 折叠和匹配，保留多字节字符原样 | 旧候选把“長門”和“閘門”混为命中；新版搜“長”只清正确行，ASCII `L` 不命中汉字尾字节 |
| A6：操作卡取当前行 | [Bridge.lua](../../native/ChatBridgeReturn/Bridge.lua) 保存选中 ID／来源／会话，动作时重新定位当前融合视图；pending 不冒充已有译文，裁剪后明确提示 | 旧候选打开卡后复制旧译文；新版不关卡即可取新译文，裁剪后不取邻行 |
| B1：本地原文预览 | [ChatCapture.lua](../../native/ChatBridgeReturn/ChatCapture.lua) 观察合同 v2／cp936-hex；[Bridge.lua](../../native/ChatBridgeReturn/Bridge.lua) 独立内存视图，完整 commit 才接管正式多段 | 不等 Feed，下一正常 UI 秒事件可见；B 先回不颠倒 A/B，正式行按 row.id 去重、各段按 row.order 接管；临时清屏不复活 |
| B2：原生 GUI | [Bridge.lua](../../native/ChatBridgeReturn/Bridge.lua)、[资源生成器](../../native/ChatBridgeReturn/build_package.py) 实现窄窗单行导航、更多菜单、状态详情、写回复与一步全文译文预览 | 420×337、实际字号 22、显示昵称、仅译文：健康／未确认两组均 **8 个独立短消息 ID**。任务书旧基线为 3 条、首行 y=231 |
| B3：排版缓存 | [Bridge.lua](../../native/ChatBridgeReturn/Bridge.lua) 按行签名与布局代缓存纯数据，会话分隔独立缓存；全遮挡视图跳过历史换行，字体／宽度／主题等变化失效 | 320 条预热后滚一格 `entryPieces=0`；无分隔、单会话、320 会话均为 0。搜索全遮挡更新 1 行 `0`；关闭卡恢复 `1`；单条译文更新 `1`。字号／真实拖宽后重排并再次滚动为 0；裁剪到 40 条后分隔缓存分别为 1／40，无旧键累积 |

实际旧包对照从保存的候选 EXE 中只读提取 Lua，未运行旧 EXE；原内置 Lua SHA256：`a4cd16c37cebf76cb14c713727e41e37a8d2f1952d3fdceae4fb1c11ec405e49`。复现脚本和每个独立用例的 stderr／退出码见 [发言对照](../../build/handoff-implementation-baseline/compose-before-after.json)、[阅读对照](../../build/handoff-implementation-baseline/reader-before-after.json)。A1 的修前失败和四计时模式修后输出另由 [捕获回归](../../native/ChatBridgeReturn/test_capture.py) 固化。

## 阶段 B 收尾的额外回归

| 问题 | 修前证据 | 整合后的证据 |
|---|---|---|
| 矮屏设置／菜单 | 240 高设置卡的刷新按钮出框；490×287、588×320 更多菜单的帮助遮挡关闭 | 设置卡省去冗余分组标题；矮菜单改网格并留退出行；可见按钮边界／非重叠、字≥15、目标≥24 检查通过，比例 1／1.5／2 |
| 全遮挡滚轮 | 700×500 搜索卡关闭后原消息／part 改变；搜索、详情、更多都可复现 | 420×337／700×500 × 三类卡 × 上下滚轮，从同一长消息的非首 part 起，关闭后正文、ID、part、页码、几何和 owner 均相同 |
| 探索返回 | 未应用搜索关闭后残留综合锚点；下一次队伍搜索退出回错视图。重复状态点击丢失发言／设置来源；状态详情显式切到发言并关闭后，后续关闭更多意外重开旧卡 | 搜索有效应用时才保存返回；显式分类重置释放旧锚点；首次状态来源保留，草稿／设置及原几何恢复；显式发言／设置切换退休旧详情返回路由 |
| 会话分隔缓存 | 320 行含单会话滚动 `entryPieces=1`，含 320 会话则为 320 | 新分隔缓存仅含纯文本片段，预热两组均 0；FontUp、原生 700→580 拖宽后先重排再滚动 0；三批 40 行轮换，缓存上限为当前 1／40 |
| C# 发言集成上下文 | 前置失败历史在暂停／恢复时自动入队并推进 `next`，B 正确 queued 被误报旧回执阻塞 | 夹具隔离并 finally 恢复前置历史；显式验证冷却中旧 WAITING／FAILED／APPLIED 不改 B，合成释放后同一 B 仅翻译一次且 ID／期限不变。生产协议保护保持原样 |

发言集成的精确复现、临时独立编译和 HTTP 创建零次的修后证据见[诊断报告](../../build/resume-20261210/compose-ui-fix/REPORT.md)。全量重建仍是最终通过依据。

## 协议、容量与隐私

- 主 Form、主 VM、输入控件与共享 `CBReturnData` 表保留身份。独立无窗 Feed 完整事务提交；半包、乱序、旧发布代均不替换当前视图，纯心跳不写正文／标题／图标。
- 服务请求增加每次显式点击独立的 32 位小写 hex ID，回执必须同时匹配 `providerAckRevision` 与 `providerAckRequestId`。恢复重发保留原身份，旧 A ACK 不消费 B；助手保留最多 512 个现代请求身份。旧格式继续兼容。
- 发言 pending 绑定助手 publicationSession 与官方匿名 game epoch/play。同登录 ±2000ms 容差且 play 不倒退才恢复；新登录、play 回退或 fresh VM 缺少可靠绑定时结束旧等待。中文只在内存／原有日志与快照通道传输，配置新增的仅是匿名 ID 和数字时钟。
- 原生输入可见且模型与可见控件均为空才写入；有字、仅模型有字、输入法文字不同步时保留现有内容。先持久消费 draft ID，再只写一次，模型与可见框双回读确认。期限固定 90 秒，不随心跳续期；发送调用恒为 0。
- 本地预览最多 64 个未确认来源、原文字节合计 64 KiB，先到上限先淘汰最旧；寿命 `min(150,max(60,2*refreshSeconds+10))`，默认实测 60 秒、慢刷新 60 秒档实测 130 秒。缺少来源／当前代证据的旧载荷等待正式 Feed。
- 暂停、换助手、换登录、到期、淘汰会销毁临时正文、缓存、行命中与打开的临时复制框；绘制阻塞时也立即清理。600 次筛选清屏后来源屏蔽保持 512 项，临时槽和正文计数归零。正式单段清屏不扩大到其他段或来源。
- Feed 默认 3 秒，可选 2–60；游戏总发言等待 360 秒；历史 80／160／320，默认 80；队列默认 200；正式快照总预算仍为 200,000 字节。

## Q01–Q18 验收记录

“离线通过”表示合成游戏 API／参考 Lua 5.1／真实 C# 逻辑的可复现结果，真实客户端的字体栅格、输入法与物理命中另见后表。

| 编号 | 离线结论与观察量 | 主要回归 |
|---|---|---|
| Q01 | 两条独立发言各有身份；同人同频装备后 100ms 的急句保留 | [capture](../../native/ChatBridgeReturn/test_capture.py) |
| Q02 | 真实一对一次；rich/plain 对调、两对交错、同源同文均正确 | [capture](../../native/ChatBridgeReturn/test_capture.py) |
| Q03 | 同代 seq10→11，取消 A/B 后迟到 A：填入 0，发送 0 | [compose](../../native/ChatBridgeReturn/test_compose.py) |
| Q04 | 当前合法请求、独立手工各恰填一次；重复包、已有字、隐藏和到期均不重复填 | [draft](../../native/ChatBridgeReturn/test_draft.py)、[compose](../../native/ChatBridgeReturn/test_compose.py) |
| Q05 | 过期连接请求数 0；更换助手释放等待；重连不自动提交；新登录旧 ready 不填 | [compose](../../native/ChatBridgeReturn/test_compose.py) |
| Q06 | 正常处理期间保持；排队／处理中／暂停／等待连接和原生占用分别有提示 | [compose](../../native/ChatBridgeReturn/test_compose.py)、[feed](../../native/ChatBridgeReturn/test_data_feed.py) |
| Q07 | 发言卡全遮挡正文为 0，私聊未读 `0→1→1→0`；筛选不匹配保留 1 | [handoff](../../native/ChatBridgeReturn/test_reader_handoff.py) |
| Q08 | “長／閘”与 ASCII `L` 逐字符对照和精确清屏通过 | [handoff](../../native/ChatBridgeReturn/test_reader_handoff.py) |
| Q09 | 未关卡取最新译文；pending 与已裁剪提示正确，不复制邻行 | [handoff](../../native/ChatBridgeReturn/test_reader_handoff.py) |
| Q10 | 同来源多段未读一次，长文与物品跨度保持；跨登录对象失效 | [reader](../../native/ChatBridgeReturn/test_reader.py)、[icons](../../native/ChatBridgeReturn/test_item_icons.py) |
| Q11 | 无 Feed 下一秒显示；B 先回、后到段、重复包、来源锚点稳定 | [preview](../../native/ChatBridgeReturn/test_preview.py) |
| Q12 | 旧载荷降级、临时清屏回流映射、64／64KiB、60／130 秒、暂停与换角色清理 | [preview](../../native/ChatBridgeReturn/test_preview.py) |
| Q13 | 小窗最终 420×337／font22／8 个独立 ID，更多与各旧功能均由真实可点按钮可达；完整 display／resize 通过，缩放覆盖 1／1.5／2，长文另含 0.75 | [handoff](../../native/ChatBridgeReturn/test_reader_handoff.py)、[display](../../native/ChatBridgeReturn/test_display.py)、[resize](../../native/ChatBridgeReturn/test_resize.py) |
| Q14 | 搜索／此人／详情退出回原消息段；两种尺寸、三类卡、双向滚轮保持文本／ID／part／页码；取消搜索不遗留返回锚点，重复状态点击恢复原卡，显式切卡退休旧返回路由；Feed 保持输入焦点和时间偏好 | [reader](../../native/ChatBridgeReturn/test_reader.py)、[handoff](../../native/ChatBridgeReturn/test_reader_handoff.py) |
| Q15 | 无分隔／1 会话／320 会话的预热滚动均 0，全遮挡更新 0，恢复／单条修改 1；字号／宽度更新重排后滚动 0；裁剪至 40 条分隔缓存 1／40 | [handoff](../../native/ChatBridgeReturn/test_reader_handoff.py) |
| Q16 | 拖动／tooltip 保留 native identity；不完整、过期、乱序无污染；异常后恢复 | [feed](../../native/ChatBridgeReturn/test_data_feed.py)、[icons](../../native/ChatBridgeReturn/test_item_icons.py) |
| Q17 | 合成中文／俄英、Enter、原生开关／占用全部零发送；既有偏好保留 | [compose](../../native/ChatBridgeReturn/test_compose.py)、[reader](../../native/ChatBridgeReturn/test_reader.py)；真实 IME 待测 |
| Q18 | 清屏 600 次内存有界，暂停／换代销毁临时副本，配置与日志未新增正文／昵称 | [preview](../../native/ChatBridgeReturn/test_preview.py)、[reader](../../native/ChatBridgeReturn/test_reader.py) |

## 遗留观察与证据限制

- 首次全量的历史工具窗口在 880×650 报过一次顶层控件越界；原[16/17 失败报告](../../build/resume-20261210/history-ui-fix/final.before.json)保留。三次完整首次显示重放及最终全量都通过，**尚未定位原失败根因**；只在 [ReadingTools.cs](../../native/ChatBridgeReturn/ReadingTools.cs) 原异常中增加控件与几何字段，未放宽任何布局断言。调查见[记录](../../build/resume-20261210/history-ui-fix/REPORT.md)。
- 620×450 的助手历史窗口内部曾观察到筛选容器高 65、会话框底 66 的 1px 溢出；与上述 880 失败尚未建立关联，列为独立测试债。该项不是游戏内阅读器布局证据。
- 显式卡片切换的[修前／修后 JSON](../../build/resume-20261210/explicit-panel-return-before-after.json)记录保存的旧 Bridge 为 exit 1、当前为 exit 0；完整 reader 套件也再次通过。
- 离线结果只覆盖参考 Lua 5.1、合成游戏接口和真实 C# 逻辑；游戏字体、IME、真实物理命中、连续 tooltip 与 FPS 按后表复测。

## 真实客户端复测清单

以下尚未在真实游戏中执行，随候选版交付复测说明。记录候选 SHA256、两个模块版本、分辨率／UI 比例、步骤与截图；截图须来自游戏本身。

| 场景 | 操作和应记录结果 |
|---|---|
| 小窗阅读 | 最终面板 420×337、字号 22、昵称开、仅译文；40 个独立短句，健康与未确认各计真正完整可见消息 ID。再测 700×500、双语、大字号、长俄文、100%／150% 比例和各种主题 |
| 小窗写回复与 IME | 从旧阅读位置打开发言卡，输入中文并用 Enter 选输入法候选，分别选俄语／英语；状态与未读继续变，焦点不跳，输入框不被 Feed 重建。查看全文译文后关闭回中文草稿 |
| 原生输入已有文字 | 原生框关闭／打开且空／打开有字、模型和控件不同步分别验证；已有字保持，显示等待原因，清空后当前未过期稿只填一次；频道和收件人保持，手动发送 |
| 装备提示与拖动 | 多物品、长名、无图标、同名不同对象；打开原生 hover，连续六轮三秒快照，再拖动／缩放；提示实例和文字不闪退，结束后显示最新内容。检查物理点击热区、缩放和 FPS |
| 断线与重登 | 翻译中暂停／退出助手、恢复、切换角色、重新登录，旧 A 迟到；旧稿不填，中文保留，显式 B 可完成，重连不自动增加请求 |

## 更新与回退

1. 退出旧助手的托盘进程并退出游戏，保留旧候选及其哈希；打开本轮候选，点击“开始翻译”安装配套资源后再启动游戏，同时启用两个同版模块和用户插件日志。仅替换 EXE 不会更新游戏资源。
2. 需要回退时先退出助手与游戏，使用保存的旧候选再次点击开始安装，再重启游戏。不要把源码整树覆盖回 HEAD；原有未提交修复已随本轮保留。
3. [实施前候选 ZIP](../../build/handoff-implementation-baseline/LB_Allods_ChatBridge-v1.5.3-before-game-implementation.zip) 是本机回退点；已验收正式版仍以项目发布记录为准。安装器管理的备份保持原位，不按目录通配符清理。
