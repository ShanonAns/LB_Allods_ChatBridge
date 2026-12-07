# 历史问题与修复经验

整理日期：2026-12-07。代码基线：`3db8dfd`。本页按问题归并多次修复；提交标识可用 `git show <提交>` 查看。记录某次修复不等于宣告后来所有版本没有相同症状。

## 问题目录

| 编号 | 主题 | 涉及阶段 |
| --- | --- | --- |
| [KB-001](#kb-001) | 早期 GUI／聊天正文回归 | 1.3.4～1.3.8 |
| [KB-002](#kb-002) | Lua 5.1 上限、窄窗换行、几何缩放 | 1.4.4 |
| [KB-003](#kb-003) | 图标缺失、错位、多物品、纹理恢复 | 1.3.x～1.5.1 |
| [KB-004](#kb-004) | 隐藏测量文字导致标题闪烁 | 1.4.5 |
| [KB-005](#kb-005) | 周期重载主插件破坏窗口生命周期 | 1.5.2 |
| [KB-006](#kb-006) | 同步中断、服务不更新、会话失效 | 1.5.3 |
| [KB-007](#kb-007) | 启动后旧黄色提示残留 | 1.5.3 后续修复 |
| [KB-008](#kb-008) | 服务恢复后待译／失败未补译 | 1.4.5 起 |
| [KB-009](#kb-009) | 数量、剩余、来源、颜色和官方措辞 | 1.4.6～1.4.8 |
| [KB-010](#kb-010) | 复制本人名字和隐藏原文 | 1.4.8 |
| [KB-011](#kb-011) | 服务切换与错误类别混淆 | 1.4.8～1.5.3 |
| [KB-012](#kb-012) | 未读按钮、收起、筛选、导航 | 1.4.0～1.5.0 |
| [KB-013](#kb-013) | 新旧 EXE／模块混用、版本和功能误判 | 跨版本 |

<a id="kb-001"></a>
## KB-001 · 1.3.3 可用，1.3.4／1.3.5 后 GUI／正文异常

**现象与证据：**用户反馈 1.3.3 可用，1.3.4 开始异常，GitHub 的 1.3.5 包也有问题。历史未保留足以复现所有现场的完整证据，因此没有证明全部异常来自同一个原因。

**历史处理：**`bb05c2e` 发布 1.3.5；`9abed43` 在 1.3.6 尝试恢复正文样式、隔离图标错误，并用 `rawget(_G,"CBReturnCaptureObserver")` 避免严格全局表下访问未声明观察器。`d03af49` 保存的后续状态又恢复官方 `SetTextStyle`，并把一些主块函数归入 `itemIcons` 表以减少活跃局部变量。

**保留经验：**图标只是增强，身份、纹理、测量失败都要回退到可读正文；不能连带停止消息采集。1.3.6 曾使用的临时 setter 回退不是最终 API 规范。图标优化必须同时检查 Lua 5.1 编译、正文渲染及采集。

**验证边界：**当时部分记录明确未运行测试、待游戏内确认；本页不把它们改写为验收通过。当前防线见 [Lua 编译预检](../../native/ChatBridgeReturn/test_lua51_preflight.py)、[显示测试](../../native/ChatBridgeReturn/test_display.py)、[采集测试](../../native/ChatBridgeReturn/test_capture.py)。

<a id="kb-002"></a>
## KB-002 · 界面再次异常，窄窗口不换行

**已定位机制：**主块启动临时变量存活过久，超过参考 Lua 5.1 的 **200 个活跃局部变量上限**；过去 LuaJIT 夹具通过不能证明游戏可以编译。另一个独立问题是同一 TextView 内替换值换行，再叠加原生换行，造成测量行、行高、分页和图标锚点不一致；缩放后沿用旧几何还会裁剪标题和状态。

**处理：**`90efd34`（1.4.4）用 `do … end` 缩短启动变量生命周期；每个物理行独占 TextView，由 `entryPieces` 统一负责换行；状态分行，最终缩放后重算标题几何，保留版本号、顶部清屏及右侧余量。构建新增参考 Lua 5.1 预检：200 可编译，201 必须拒绝；预检失败不替换已有发布产物。

**不可回退的约束：**不能以“LuaJIT 自报 5.1”“Python 语法检查通过”替代游戏脚本编译；不能同时让插件和原生文本控件各自决定同一段换行。优化 UI 前后须检查窄窗、长文、版本号和顶部按钮。

**依据：**[预检实现](../../native/ChatBridgeReturn/lua51_preflight.py)、[预检回归](../../native/ChatBridgeReturn/test_lua51_preflight.py)、[缩放回归](../../native/ChatBridgeReturn/test_resize.py)、[阅读回归](../../native/ChatBridgeReturn/test_reader.py)。离线几何正确仍需游戏字体和实际命中验收。

<a id="kb-003"></a>
## KB-003 · 图标缺失、错位，多物品和缩放后更明显

**用户现象：**最初没有小图标；后来可见但偏移；一两件正常，多件开始位移；无图标物品挤在一起；放大、缩小、拉伸都可能复现。

**已发现的不同原因与处理：**

- 旧复用短路只比较矩形数字，没有比较 `alignX/alignY`，原生控件可能留着旧对齐。`d03af49` 保存的 1.3.8 状态改为完整位置写入。
- 旧历史行缺少捕获 session，纹理控件恢复身份不稳定。`4c84420`（1.3.9）结合稳定行身份和经确认的 world／play 时钟，恢复的控件补绑纹理。
- 测量与显示样式不同、重测时先隐藏图标会引入抖动。`763217f`（1.3.10）使用相同频道样式测量，把样式纳入签名，重测保留旧图标，不变行不重复写入。
- **控件还在、Lua 缓存说绑过纹理，不代表原生纹理仍在。**`b3b9648`（1.5.1）检查 `GetBackgroundTexture()`、`IsVisibleEx()` 和原生 `TextureId.__eq`，在真正缺失／重建／变化时补绑。

**当前约束：**逻辑消息身份、控件身份、实时物品身份、当前纹理状态分别校验。位置比较包含对齐；文本偏移按 CP936 合同，最终锚点按实际行测量；未知／过期对象保留正文与可靠颜色。不要用重复空格、固定每行两个物品或无条件每三秒重绑掩盖问题。

**验证：**[图标回归](../../native/ChatBridgeReturn/test_item_icons.py)覆盖布局与原生状态模拟；[历史调查](../../native/ChatBridgeReturn/ICON_DEBUG_PROGRESS_2026-12-03.md)保留了当时未解决的状态。1.5.1 后仍收到闪烁反馈，因此后续又改为常驻主界面，见下一两项。

<a id="kb-004"></a>
## KB-004 · 有图标时，三秒刷新连标题也闪一下

**已定位机制：**原生 INTERNAL 文字尺寸布局要求测量 probe `Show(true)`，但探针的样式类、文字和阴影也可能一起参与绘制。仅把测量内容当作“不可见用途”，并不能保证不会栅格化。

**处理：**`2970e24`（1.4.5）在测量及基准控件 `Show(true)` **之前**执行 `SetFade(0)`，保留布局测量，隐藏整层绘制。异常测量不影响正文。

**回归约束：**必须核对调用顺序，不能只检查最终透明度；有／无图标、测量异常、纯心跳刷新都检查标题和正文。测试见 [test_item_icons.py](../../native/ChatBridgeReturn/test_item_icons.py) 与 [test_display.py](../../native/ChatBridgeReturn/test_display.py)。

**边界：**该项只解释测量探针污染，不解释全部后续重载闪烁；当前候选包仍要实机观察。

<a id="kb-005"></a>
## KB-005 · 缓存补丁后仍闪：主窗口不能跟着数据重载

**已定位机制：**重载主插件会触及主 Form、采集 Lua VM、原生标题和纹理生命周期。保存缓存标志不能证明这些原生对象保持不变。

**处理：**`4cfac56`（1.5.2）拆出无 Form 的 `LB_Allods_ChatBridgeFeed`；周期刷新只重载同步模块，主插件和采集常驻。快照用 `begin → rows → commit` 完整事务导入；始终原地更新原有共享 `data` 表。

**不可破坏的约束：**纯心跳／revision 更新不能重排正文、重建 Form 或重绑不变图标；不能为同步服务名重新重载主插件。替换整个 `CBReturnData` 表会让捕获／显示闭包引用分叉。

**回归与边界：**[test_data_feed.py](../../native/ChatBridgeReturn/test_data_feed.py)模拟独立 Lua VM、连续六次三秒 Feed 替换，检查主窗口、标题、图标对象及纹理保持。该版随后出现同步停更反馈，说明“消除主窗重载”与“Feed 真正在游戏里可靠传输”须分开验收，见 KB-006。

<a id="kb-006"></a>
## KB-006 · EXE 开着却不同步，重载只好几秒

**已定位机制：**

1. Feed 曾在用户插件 frame callback 中发送跨插件事件，而官方 API 不允许这个上下文发送事件。
2. 设置、历史、输入、搜索、拖动／提示及子回调异常可能阻止轮询，造成状态通道饥饿。
3. 常驻 capture VM 的稳定 session 与不断变化的 publication revision 混用，旧 revision 滑出有界窗口、暂停恢复或 EXE 重启后可能失去绑定。

**处理：**`e67029d`（1.5.3）改用普通启动回调及 `EVENT_SECOND_TIMER`，每批最多 16 个事件，最大 42 事件事务在启动与后两个秒回调内发完。轮询独立于 UI，各回调错误隔离；交互只可推迟重绘，不可停止完整快照、心跳和回执。采集每五秒发送 `SESSION|当前revision|稳定session`，助手按当前 root／epoch 和有效 publication 重新绑定，拒绝退休 generation。管理状态读取实际 enum，不写死数字。

**历史补充：**`2970e24` 已发现管理重载调用被接受不等于实际完成；`busy` 必须有上限和有界恢复，不能永久阻塞。

**覆盖与边界：**[DataFeed.lua](../../native/ChatBridgeReturn/DataFeed.lua)、[Feed 回归](../../native/ChatBridgeReturn/test_data_feed.py)、[capture 回归](../../native/ChatBridgeReturn/test_capture.py)及 C# 合成夹具覆盖 frame 禁止发送、回调连续异常、150 次发布、过期、暂停恢复与 EXE 重启。**1.5.3 尚待真实游戏验证，不能保证所有频道零漏读。**

<a id="kb-007"></a>
## KB-007 · 已正常连接，第一次打开仍有旧黄色提示

**已定位机制：**持久化的 `providerNotice=timeout/failed` 在没有待处理请求、服务已恢复时缺少退休条件；通知本身变化也可能没有触发一次必要重绘。

**处理：**`3db8dfd` 保存经校验的 `providerNoticeContext={requestRevision,snapshotRevision}`。无 pending 请求时，新的健康已连接状态可以清理相应旧通知；旧无上下文残留另作受控迁移。新鲜且精确匹配的迟到 ACK 可清除对应通知。通知变化触发一次布局更新，展开／收起均释放告警空间。

**保护条件：**不能让刚创建的通知被同一份快照擦掉；真正的服务 warning／error 保留；正在进行的服务切换仍要求其准确 ACK，不能凭服务名相同、无关 ACK 或过期状态宣告成功。

**证据：**[服务回归](../../native/ChatBridgeReturn/test_provider.py)、[Bridge.lua](../../native/ChatBridgeReturn/Bridge.lua)及当前 17 套报告。代码与离线已覆盖，启动现场仍待验收。

<a id="kb-008"></a>
## KB-008 · 服务恢复后，之前的待译／失败没有补译

**已定位机制：**持久历史里的 `failed/paused/dropped` 状态不代表内存待译队列仍保留工作；旧终态显示快照还可能覆盖新恢复的 pending 状态。

**处理：**`2970e24` 恢复稳定 ID 去重、按接收顺序重新排队，保留物品元数据；先将恢复所用快照置为 pending，并移除会覆盖它的旧终态显示副本，再统一发布；发布失败保留后续发布重试。失败恢复保留暂停、会话隔离及容量边界。自动恢复采用 30／120 秒退避，持久计数最多两轮；重新点击开始可跳过等待，但不能越过已用尽的轮数，因此服务恢复不保证所有旧失败最终重译。

**约束：**不能降级已 ready 消息，不能重新翻译原文直显／系统消息，不能重复生成新行；不能无限重试。快照发布失败不应消费尚未成功发布的记录；调用恢复和历史恢复分别测试。

**证据：**[Transport.cs](../../native/ChatBridgeReturn/Transport.cs)、[Companion.cs](../../native/ChatBridgeReturn/Companion.cs)、[回传回归](../../native/ChatBridgeReturn/test_return.py)、[核心回归](../../native/ChatBridgeReturn/test_core.py)及[助手集成夹具](../../native/ChatBridgeReturn/test_ui.py)。具体测试通过只覆盖相应构建，游戏中还需复现真实限流后恢复。

<a id="kb-009"></a>
## KB-009 · 数量不完整，措辞／颜色与官方不同

**处理链：**`7b63b9c`（1.4.6）补特殊货币当前量；`b822e09`（1.4.7）核对事件字段、红利与颜色；`8e1ed5d`（1.4.8）细化物品使用、交易、丢弃、到期及放弃任务等动作。

**已确认规则：**

- `GetStackInfo(id).count` 是该物品包的数量，不是全背包剩余库存。特殊货币才有已确认的实时当前数量和玩家有效可见上限，零也是有效值。
- 普通金钱事件没有已确认的总余额字段，不照搬特殊货币逻辑。
- 红利已经包含在本次成长变化中，单列不等于再次相加；有效时显示升级剩余，满级不越界。
- 成长类负向变化使用核对过的原生浅红；品质色、分类色和显式系统色分别处理，不用一种主题色覆盖全部。
- “使用了”依赖事件方向与动作，不能把获得事件也套成使用，不能把任务移除一律叫交付任务。

**未解决／不可声称：**尚未取得全部官方中文私有模板和完整枚举绑定；不保证任意 ValuedText 逐字混色，不保证原生所有事件都覆盖。当前 37 类订阅也不等于完整原生聊天。

**依据：**[字段核对](../../native/ChatBridgeReturn/NATIVE_MESSAGE_ALIGNMENT.md)、[动作与措辞边界](../../native/ChatBridgeReturn/READER_SERVICE_FIXES.md)、[ChatCapture.lua](../../native/ChatBridgeReturn/ChatCapture.lua)、[NativeChatColors.json](../../native/ChatBridgeReturn/NativeChatColors.json)、[采集测试](../../native/ChatBridgeReturn/test_capture.py)。某些历史好友提示策略后续已调整，当前行为以源码为准。

<a id="kb-010"></a>
## KB-010 · 本人名字复制为空，隐藏原文时复制错内容

**名字的直接原因：**复制复用了“会话对方”选择函数。本人公开发言没有收件人，本人私聊的收件人又是对方。`8e1ed5d` 改取发言者 `row.who`；只有可确认的本人回声缺名时才用公开身份 API 补齐。

**原文的证据边界：**源码一直分别保存 `orig` 与 `zh`，没有复现所有旧包／原生文本框现场，因此不能声称已经证明唯一的“原文覆盖”根因。修复把复制绑定到助手保留记录的原文字段，并处理文本框写入失败还标记成功的缺口。

**当前实现：**明确点击后只传消息引用与模式，由 EXE 校验会话／revision／心跳／时间与请求 ID，从保留记录解析。只有系统剪贴板写入成功才确认；回执发布失败只重发回执，不重复覆盖剪贴板。不可用时给手动文本框。

**证据：**[ReadingTools.cs](../../native/ChatBridgeReturn/ReadingTools.cs)、[阅读回归](../../native/ChatBridgeReturn/test_reader.py)、[助手剪贴板夹具](../../native/ChatBridgeReturn/test_ui.py)、[详细历史](../../native/ChatBridgeReturn/READER_SERVICE_FIXES.md)。离线使用注入写入器，不访问真实剪贴板。

<a id="kb-011"></a>
## KB-011 · 切到 DeepSeek 不动，服务限流被看成断连

**现象：**用户曾反馈服务切换到 DeepSeek 后没有反应，以及服务故障时整个插件红色，误以为 EXE 断开。

**当前处理与约束：**服务选择请求和已确认 provider 分开；空闲边界应用新服务，精确 `providerAckRevision` 才解除 pending。DeepSeek 缺有效 Key 给明确提示；服务轮换不能静默卡住。限流、额度、密钥、网络与助手连接分层显示；提醒玩家等待或更换服务，不用远程服务错误冒充本机断连。

**回执防线：**原子发布失败保留选择与 ACK 待重发；旧／无关 ACK 不能确认新请求。恢复旧黄色通知的逻辑见 KB-007，不得顺手屏蔽真实服务错误。

**证据：**`8e1ed5d`、`e67029d`、`3db8dfd`；[test_provider.py](../../native/ChatBridgeReturn/test_provider.py)、[TranslationServices.cs](../../native/ChatBridgeReturn/TranslationServices.cs)、[Companion.cs](../../native/ChatBridgeReturn/Companion.cs)。历史“按不动”的所有现场没有统一唯一根因，不能全部归咎于 Key。

<a id="kb-012"></a>
## KB-012 · 未读按钮、收起和重复导航反复调整

**用户诉求：**按钮加文字、收起后无残留字且更短、显示新消息数量；频道入口直观；滚动条补向下箭头，移除重复的“较旧／较新”和底部通知。

**相关提交：**`e464499`（1.4.0 阅读器）、`4dcea4d`（1.4.1 界面）、`1b67097`（1.4.9 导航与未读）、`3a74128`（1.5.0 顶部数量按钮）。当前顶部常驻“新消息：N”，有未读金色；点击到最新，收起栏保留计数。设置／弹窗／收起时隐藏相应完整阅读控件。

**不变量：**未显示的中间消息不能仅因跳到最后就冒充已读；清屏只影响相应范围；频道筛选不改变采集。零计数点击不误清当前私聊筛选。保存稳定消息 ID 与分段锚点，调整尺寸／取消拖动后仍能恢复。

**证据与边界：**[阅读器](../../native/ChatBridgeReturn/test_reader.py)、[显示](../../native/ChatBridgeReturn/test_display.py)、[缩放](../../native/ChatBridgeReturn/test_resize.py)、[打包](../../native/ChatBridgeReturn/test_package.py)回归覆盖计数、不同宽度、相邻按钮与原生资源。早期私聊不可用反馈不是当前所有私聊均已实机验收的反证或证明，仍需真实收发双方测试。

<a id="kb-013"></a>
## KB-013 · 改了 GUI 却看不到，新旧包／模块混用

**可确认的安装机制：**EXE 单实例会恢复已运行的旧窗口；关闭窗口可能留在托盘。打开新 EXE 不是安装，点击开始才更新游戏插件。EXE 界面与游戏 Form 是独立资源，同一版本号的本地候选也可能来自不同源码。

**处理：**`ee2f289` 把双模块名称与介绍中文化，显示版本并相互提示启用。更新需退出旧助手和游戏、点击新版开始、重启游戏、确认两模块同版及日志开启。候选包用独立目录和 SHA256 辨认，不覆盖已验收附件。

**边界：**这些机制可以造成“没变化”，但不能据此否认真实布局回归。旧功能缺失还需分别检查游戏资源、EXE 导航和源码差异。清理备份时必须核实管理标记与安装记录，不遍历删除名字相似的目录。

**证据：**[AppLifetime.cs](../../native/ChatBridgeReturn/AppLifetime.cs)、[Distribution.cs](../../native/ChatBridgeReturn/Distribution.cs)、[build_package.py](../../native/ChatBridgeReturn/build_package.py)、[安装回归](../../native/ChatBridgeReturn/test_package.py)。

<a id="incident-template"></a>
## 新增／复发事故模板

```text
编号／标题：KB-XXX
影响版本与包 SHA256：
首次反馈及复现条件：
预期／实际行为：
证据状态：用户反馈／代码已定位／离线覆盖／实机验收／待确认
已证明的机制（未知部分明确写出）：
修复提交及源文件：
不能再破坏的约束：
新增回归／执行命令／报告与结果：
游戏内验证范围与结果：
回退点与未解决事项：
后续复发或替代方案：
```
