# 原生消息字段核对 · 1.4.7

核对日期：2026-12-07。依据本机官方 `ModdingDocuments.zip` 和此前保存的 ChatLog 静态脚本记录；没有运行原生脚本、读取玩家聊天或扫描背包。此记录区分已确认的字段与尚不可取得的原生文字模板，不代表游戏内验收。

## 本次补齐

| 消息 | 字段与行为 | 原生依据 |
|---|---|---|
| 特殊货币 | 保留本次正负变化；在事件发生时取当前数量，并在未隐藏上限时显示该玩家的 `maxValue`。零也是有效值。 | `EventCurrencyValueChanged`、`CurrencyId`、`FunctionAvatarGetCurrencyValue`；`ScriptCommonMessages` PC30–73 |
| 个人拾取 | 物品名、品质、对象身份、堆叠数量后补已知 `actionType` 来源。未知来源不猜测。 | `EventAvatarItemTaken`、`FunctionItemLibGetStackInfo`；`ScriptTakeItem` PC7–10、`WrapItemObjectLink` |
| 经验、命运 | 本次变化中单列红利部分，不再次加到总量上；保留升级剩余／当前累计值。 | `EventAvatarProgressGained`、`EventAvatarDestinyPointsChanged`、对应公开 getter；`ScriptProgress` |
| 声望 | 使用 `EVENT_AVATAR_PROGRESS_GAINED` 的变化、红利、当前值与阵营；继续遵守进度开关及隐藏标记。取消另一条数值状态事件订阅，避免奖励重复。 | `EnumDevelopmentTrack`、`EventAvatarProgressGained`；`ScriptProgress` PC89–109 及顶层订阅表 |
| 灵魂经验 | 增加官方非零变化事件；在有效等级与上限可用时计算升至下一等级的剩余经验，满级不越界。 | `EventSoulProgressExperienceChanged`、`FunctionSoulProgressLibGetMaxLevel`、`FunctionSoulProgressLibGetExperienceBySoulLevel`；`ScriptProgress` PC1–56 |
| 扣除奖励颜色 | 经验、声望、命运、灵魂经验的负向变化使用 `LogColorLightRed`；分类身份与物品品质色保持独立。 | `ScriptProgress` 的显式 `class` 分支 |
| 好友上线状态 | 区分普通好友与挚友，保留 `Shadow` 的移动端标记。查询不可用时仍显示普通上线通知。 | `EventAvatarFriendOnlineChanged`、`FunctionSocialGetFriendInfo`；`ScriptFriends` PC1–44 |
| 公会成员离开 | 区分自己离开与被他人移出；保留双方名字。缺少操作者时只说明成员已离开。 | `EventGuildMemberKicked`；`ScriptGuild` PC1–39 |

特殊货币上限取自本次 `avatar.GetCurrencyValue(id).maxValue`，不从资源定义的静态上限替补。增量、红利和声望当前值使用公开 `%d` 格式，经验剩余与命运累计使用原生采用的 `%dK5`；格式器失效时回退准确整数。数量只随实时事件取一次，定时刷新不查询或改写旧消息。

## 明确不作推测的部分

- 物品 `GetStackInfo(id).count` 是该物品包的数量；不是总背包库存，也不是自行推算的拾取差值。
- 原生普通金钱事件只使用本次 `money` 与来源，没有已确认的聊天余额字段，因此没有套用特殊货币的余额逻辑。
- 货币 `Custom` 模式只确定会改选私有文字模板；没有单位缩放的依据，不乘除数值、不添加百分号。保留当前数量与有效上限的可读回退，不宣称与未知模板逐字一致。
- ChatLog 私有完整句模板和声望等级本地化名称尚无可跨插件读取的公开路径。已知字段用可读中文表达，不能把枚举数字或猜测的等级名冒充官方文字。
- 目前支持已审计的原生分类颜色、奖励显式整行颜色及物品品质色；不宣称完整保留任意 ValuedText 的逐字混色或已覆盖原生全部事件。

## 去重与兼容

CHAT6 新增可选的 `nativeClass` 尾部字段，分类 `nativeStyle` 继续保留，旧格式仍可读取。17 个已核对的颜色类采用精确白名单，显式整行颜色只作用于系统、NPC、战斗消息。玩家及配偶聊天不采用该覆盖，物品独立品质色不被覆盖。

若带颜色的专用消息先到，其无颜色通用回声仍会被去重；若无颜色的通用消息已经发出，后到的有颜色消息会保留，避免丢失信息。这种完全同文的跨来源情况可能显示两条；要回改此前消息需要另一种更新协议，本次未引入延迟显示。

## 验证

自动验证入口：`python -X utf8 -u native/ChatBridgeReturn/run_tests.py --report build/offline-report-1.4.7.json`。

2026-12-07 已完成构建及全部 **16/16** 套离线回归，耗时 55.811 秒；构建输入与 EXE／ZIP 指纹核对通过。实际 EXE 关于页截图已检查，当前版本和更新内容均正常显示。

回归包括：货币零值／个人上限／隐藏上限／无效上限，安全整数精度，拾取来源与原对象 span，红利不重复相加，声望正负当前值，灵魂经验满级及 getter 失败，好友与公会身份，暂停时不查询资源，显式颜色的传输／历史重启／分片，以及图标和标题的定时刷新稳定性。

游戏内还需确认实际服务器事件到达、官方窗口并排的本地化文字与视觉效果。v1.4.5 正式附件和 v1.4.6 候选包保留，v1.4.7 为独立候选包。
