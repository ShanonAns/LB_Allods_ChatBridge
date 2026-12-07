# 架构与关键约束

适用基线：1.5.3 候选，`3db8dfd`。本文解释为什么有些改法会重现旧问题；接口常量和预算修改时须同步源码与测试。

## 三部分协作

```text
游戏实时事件
    ↓ ChatCapture.lua：采集、分类、源消息／物品身份
用户插件日志
    ↓ Windows EXE：解析、词库／缓存／翻译、队列与回执
原子发布的数据快照 Initial.lua
    ↓ DataFeed.lua：无窗口同步模块，完整事务传输
Bridge.lua：常驻阅读界面，原地更新内容与状态

游戏内服务切换／复制／中文发言
    → 带会话与请求 ID 的日志请求 → EXE 校验 → 回执／草稿
```

| 部分 | 源文件 | 负责什么 |
| --- | --- | --- |
| 电脑助手 | [Companion.cs](../../native/ChatBridgeReturn/Companion.cs)、[Program.cs](../../native/ChatBridgeReturn/Program.cs)、[AppLifetime.cs](../../native/ChatBridgeReturn/AppLifetime.cs) | 生命周期、安装入口、日志尾读、翻译、原子发布、回执 |
| 持久主插件 | [Bridge.lua](../../native/ChatBridgeReturn/Bridge.lua)、[ChatCapture.lua](../../native/ChatBridgeReturn/ChatCapture.lua) | 原生 Form、采集 VM、阅读锚点、输入、提示与图标 |
| 无窗同步模块 | [DataFeed.lua](../../native/ChatBridgeReturn/DataFeed.lua) | 独立重载，向主插件投递已验证的快照 |
| 安装／生成 | [Distribution.cs](../../native/ChatBridgeReturn/Distribution.cs)、[build_package.py](../../native/ChatBridgeReturn/build_package.py) | 白名单资源、双模块安装、备份恢复和发布包 |

游戏内部标识为 `LB_Allods_ChatBridge` 与 `LB_Allods_ChatBridgeFeed`。面向玩家名称可以中文化，协议身份不能随意改。**默认三秒只刷新 Feed，不能周期性重载主插件。**

## 数据同步不依赖用户正在看哪个页面

- 主界面与捕获持有同一个 `CBReturnData` 表引用；完整快照提交后原地更新，不能改成新表赋值。
- 设置、历史、搜索、输入时仍导入快照和回执。拖动、原生物品提示、草稿填入只可推迟排版，不可饿死连接与状态更新。
- 每个 timer 子回调独立隔离错误；一次采集／UI 异常不能中断之后的同步。
- 只有心跳或 revision 变化且展示内容不变时，不重新布局正文、重建原生 Form 或写入不变图标。

## 时间、租约与身份不是同一个东西

| 项目 | 当前约束 |
| --- | --- |
| EXE Tick | 每秒推进；空闲也至少每五秒发布状态 |
| Feed 检查间隔 | 默认三秒，可设 2～60 秒；不改变远程服务冷却或网络耗时 |
| 游戏心跳与采集重绑 | 约每五秒；主插件加载时先发送心跳 |
| EXE 连接租约 | 35 秒 |
| 游戏快照租约 | `max(15, refreshSeconds + 10)` 秒 |
| 采集身份 | 稳定 capture session，与当前 root／run epoch／有效 publication 绑定 |

重复读取同一份旧发布不能续租；游戏时钟回拨不能冒充新的心跳。游戏本地墙钟与 EXE UTC 不直接相减，只使用当前会话确认过的时钟锚。

发布 revision 变化不代表换了采集 VM。采集每五秒发送 `SESSION|当前revision|稳定session`，跨大量发布后仍能重新绑定；暂停恢复、重新附加或 EXE 重启后，旧运行周期的绑定失效，须以当前发布版本的 SESSION 回执重新确认；同一常驻 Capture VM 可以保留原 session。更换 Capture VM 时退休旧身份，换游戏目录时不沿用旧目录绑定；不用宽松前缀当永久凭据。

## Feed 事务

`begin → rows → commit`，接收方先暂存并校验，只有完整提交才应用。不完整事务丢弃时保留上一个有效画面。

- 最多 640 行，每个 rows 包最多 16 行，最大 42 个事件。
- 每事件最多 900 键、200,000 字符串字节、深度 8；拒绝循环表、不支持值和错误来源／目标／revision。
- 启动与秒 timer 每批最多发送 16 事件。**用户插件 frame callback 不能发送跨插件事件。**
- 暂存超过十秒丢弃；管理重载有界等待、尝试和退避，不无限 busy；管理 enum 从运行时取得，不能硬编码。

这些是传输上限，不是玩家历史容量承诺。当前历史可选 80／160／320 条，日常最多 16、战斗最多 8，`Initial.lua` 总预算 200,000 字节；超限按完整旧记录裁剪。

## 原文、译文、显示与对象分开

- 原始文字与译文分别保存；是否展开原文只影响显示，不影响复制来源。
- 系统／NPC／战斗及无需翻译的消息原文直显；远程服务繁忙不能阻塞直显发布。
- 每个物理行单独 TextView；换行由一套逻辑决定，图标按最终物理行测量。不要固定一行物品数量。
- 逻辑消息 ID、实时物品 ID、捕获 session、原生控件与纹理状态分别校验。过期对象降级文字，不让整条消息消失。
- 物品真实品质色独立保留；显式系统色、频道／分类色和重点词色不能混成同一个字段。
- 历史、收藏不会让旧物品对象重新有效；不持久化原生 userdata。

对象实现见 [ChatObjects.cs](../../native/ChatBridgeReturn/ChatObjects.cs)，颜色表见 [NativeChatColors.json](../../native/ChatBridgeReturn/NativeChatColors.json)。

## 编码与编译边界

游戏文字与对象 span 使用 **CP936** 合同，生成 Lua 保持 ASCII 安全，中文使用字节转义／十六进制；插件名称与介绍 TXT 使用 UTF-16。C#／JSON／XDB 各自显式编码。

字符数、CP936 字节偏移、.NET UTF-16 索引、UTF-8 文件预算是不同单位；不能直接混用。中文发言不支持的字符要明确拒绝，不静默变成问号。

参考 Lua 5.1 有 200 活跃局部变量上限，LuaJIT 不能替代编译门槛；`lupa.lua51` 预检生成后的全部脚本，只编译、不执行。启动临时变量及时离开作用域，功能状态可放入已有表。

## 服务、剪贴板与发言的确认

| 请求 | 必须满足的确认 |
| --- | --- |
| 切换服务 | 精确请求 revision 的 ACK；请求与已生效 provider 分开，空闲边界应用 |
| 复制 | 明确点击；会话、消息引用、时间和去重校验；真正写入系统剪贴板后才确认 |
| 中文发言 | 唯一 ID 和目标语言；原生聊天模型与可见输入控件文字都回读一致才确认填入 |

中文输入上限 1500 字／3000 个 CP936 字节，拒绝控制符和命令；草稿等待有上限，取消／超时／换世代后清理。**翻译只填入聊天框，玩家检查后手动发送。**回执发布失败仅重试发布，不能再次执行已成功的剪贴板副作用。

连接状态描述本机双向通道，服务提醒描述远端限流／额度／密钥／网络。两者分开；清旧提示不能顺带吞掉真正的故障。[相关事故](INCIDENTS.md#kb-006)。

## 不做哪些推断

当前只处理收到的实时事件，不读取服务器／原生聊天历史，不登录扫描背包或余额。物品堆叠数不冒充总库存，没有字段就不估计余额。未知官方中文私有模板不宣称逐字一致。

更详细的隐私与存储边界见[配置、密钥与数据](PRIVACY.md)；测试和变更检查见[开发与发布手册](DEVELOPMENT.md)。
