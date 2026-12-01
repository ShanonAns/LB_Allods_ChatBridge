"""Exercise the actual official-event capture Lua in an isolated LuaJIT fixture.

No game process, installed plugin, credentials, network, or real chat logs are read.
Transport.cs fixtures run separately with ChatBridgeReturn.TestHost.exe --transport-tests.
"""
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
import test_support as fixture

HARNESS = r'''
local logs,events={},{}
local saved=nil
local milliseconds=1793494923004
local mode=__MODE__
local dateCalls=0
local talking=false
local currentCue=nil
local npcQueries=0
local qualityEnums={'JUNK','GOODS','COMMON','UNCOMMON','RARE','EPIC','LEGENDARY','RELIC','DRAGON'}
for index,name in ipairs(qualityEnums) do _G['ITEM_QUALITY_'..name]=index*37 end
local qualityQueries=0
itemLib={GetQuality=function(id) qualityQueries=qualityQueries+1;assert(type(id)=='number','invalid fixture item id');return {quality=id} end}
Global=function(name,value) _G[name]=value end
common={
  LogInfo=function(_,value) logs[#logs+1]=value end,
  GetLocalDateTimeMs=function() if mode=='throw' then error('clock unavailable') end;return milliseconds end,
  GetLocalDateTime=function() dateCalls=dateCalls+1;return {y=2026,m=11,d=27,h=1,min=2,s=3,ms=4} end,
  GetMsFromDateTime=function(value) assert(value.min==2 and value.m==11);return milliseconds end,
}
-- Model only the documented ValuedText surface used by live system capture.
common.CreateValuedText=function()
  local vt={values={}}
  function vt:SetFormat(value) assert(type(value)=='string');self.format=value end
  function vt:SetVal(key,value) self.values[key]=value end
  function vt:ToWString()
    local value=self.format:gsub('<r(%s[^>]*)>',function(attributes)
      local key=attributes:match('name%s*=%s*["\']([^"\']+)["\']')
      return key and tostring(self.values[key] or '') or ''
    end)
    return value:gsub('<[^>]+>','')
  end
  return vt
end
if mode=='date' then common.GetLocalDateTimeMs=nil end
if mode=='timer' then common.GetLocalDateTimeMs=nil;common.GetLocalDateTime=nil;common.GetMsFromDateTime=nil end
advEvent={RegisterEventHandler=function(_,fn,name)
  assert(not events[name],'duplicate registration in capture-only fixture')
  events[name]=fn
end}
userMods={
  FromWString=function(value) assert(type(value)=='string','fixture WString expected');return value end,
  GetGlobalConfigSection=function(name) assert(name=='ChatBridgeReturnCapture');return saved end,
  SetGlobalConfigSection=function(name,value)
    assert(name=='ChatBridgeReturnCapture')
    assert(type(value.generation)=='number')
    for key in pairs(value) do assert(key=='generation','capture persisted anything except the session generation') end
    saved=value
  end,
}
object={GetName=function(id) assert(id==123,'NPC names must not be queried');return 'EmoteSender' end}
avatar={
  IsTalking=function() npcQueries=npcQueries+1;error('must not query NPC conversation state') end,
  GetInteractorCue=function() npcQueries=npcQueries+1;error('must not read localized NPC dialogue') end,
  GetInterlocutor=function() npcQueries=npcQueries+1;error('must not inspect NPC identity') end,
  GetInteractorNextCues=function() error('must not inspect future dialogue replies') end,
  SelectInteractorCue=function() error('must not make dialogue choices') end,
  GetCurrencies=function() error('must not enumerate startup currency balances') end,
  GetCurrencyValue=function() error('must not query balances to infer currency gains') end,
  GetQuestBook=function() error('must not read existing quests as new acceptance') end,
  GetQuestHistory=function() error('must not read quest history') end,
}
CBReturnData={revision='fixture',capture=false}
local function loadCapture()
  events={}
  assert(loadfile(__SOURCE__))()
  for _,name in ipairs({'EVENT_CHAT_MESSAGE','EVENT_CHAT_MESSAGE_WITH_OBJECTS','EVENT_CUSTOM_EMOTE','EVENT_GLOBAL_NOTICE','EVENT_UNIT_MESSAGE','EVENT_CLIENT_MESSAGE','EVENT_AVATAR_ITEM_TAKEN','EVENT_CURRENCY_VALUE_CHANGED','EVENT_QUEST_RECEIVED'}) do
    assert(type(events[name])=='function','official event not registered: '..name)
  end
  for _,name in ipairs({'EVENT_TALK_STARTED','EVENT_INTERACTION_STARTED','EVENT_TALK_STOPPED'}) do
    assert(events[name]==nil,'localized NPC event must not be registered: '..name)
  end
  for _,name in ipairs({'EVENT_AVATAR_ITEM_DROPPED','EVENT_AVATAR_ITEM_TAKEN_BY_GROUPMATE','EVENT_CONTAINER_ITEM_ADDED','EVENT_ITEM_MOVED','EVENT_CURRENCIES_CHANGED','EVENT_AVATAR_MONEY_CHANGED','EVENT_QUEST_BOOK_CHANGED'}) do
    assert(events[name]==nil,'capture added a generic/startup or unrelated event: '..name)
  end
  local registered=0;for _ in pairs(events) do registered=registered+1 end
  assert(registered==9,'capture event subscription scope expanded')
  assert(events.EVENT_SECOND_TIMER==nil,'capture must share the display timer')
  assert(type(CBReturnCaptureTick)=='function','capture tick not exported')
end
local function clear() logs={} end
local function count(kind)
  local n=0
  for _,value in ipairs(logs) do if value:find('CBRETURN|'..kind..'|',1,true)==1 then n=n+1 end end
  return n
end
local function records()
  local result={}
  for _,value in ipairs(logs) do
    local session,seq,channel,capturedAtMs,who,body,spans=value:match('^CBRETURN|CHAT5|([^|]+)|(%d+)|(-?%d+)|(%d+)|(%x*)|(%x+)|([%dA-F,;]*)$')
    if session then
      assert(capturedAtMs=='0' or capturedAtMs:match('^[1-9]%d*$'),'timestamp is not canonical decimal')
      result[#result+1]={session=session,seq=tonumber(seq),channel=tonumber(channel),capturedAtMs=capturedAtMs,who=who,body=body,spans=spans~='' and spans or nil}
    end
  end
  return result
end
local function hex(value) return (value:gsub('.',function(c) return string.format('%02X',string.byte(c)) end)) end
local function plain(body,channel,who,recipient,echo)
  events.EVENT_CHAT_MESSAGE{sender=who or 'Fixture',msg=body,chatType=channel or 2,recipient=recipient,isEcho=echo}
end
local function rich(body,channel,who,recipient,echo)
  events.EVENT_CHAT_MESSAGE_WITH_OBJECTS{sender=who or 'Fixture',chatType=channel or 2,recipient=recipient,isEcho=echo,messages={[0]={text=body}}}
end
local function flush() CBReturnFlushCapture() end
loadCapture()
assert(saved.generation==1,'initial session generation incorrect')
clear()
plain('PRIVATE_FIXTURE_BODY',-2,'PRIVATE_FIXTURE_WHO')
flush()
assert(count('SEEN2')==1 and count('CHAT5')==0 and count('CHAT2')==0 and count('CHAT4')==0,'disabled capture emitted payload or lost reception statistic')
for _,value in ipairs(logs) do
  assert(not value:find('PRIVATE_FIXTURE',1,true) and not value:find(hex('PRIVATE_FIXTURE_BODY'),1,true) and not value:find(hex('PRIVATE_FIXTURE_WHO'),1,true),'disabled capture leaked text/name')
end
clear()
CBReturnData.capture=true
for i=1,2500 do plain('normal repeat',-2) end
flush()
local all=records()
assert(#all==2500,'capture stopped at 120/2000 or removed normal repeated messages')
local identifiers={}
for _,row in ipairs(all) do
  local id=row.session..':'..row.seq
  assert(not identifiers[id],'duplicate message id')
  identifiers[id]=true
  assert(row.channel==-2 and row.body==hex('normal repeat'),'negative channel/body damaged')
  assert(row.capturedAtMs==string.format('%.0f',mode=='timer' and 0 or milliseconds),'capture timestamp lost, invented or rounded')
end
clear()
-- A real-event timestamp is taken once, before delayed pair buffering/formatting.
local function expectedTime(value) return string.format('%.0f',mode=='timer' and 0 or value) end
local eventTime=milliseconds
plain('timestamp-before-flush',77)
milliseconds=milliseconds+1750
flush();all=records()
assert(#all==1 and all[1].capturedAtMs==expectedTime(eventTime),'delayed flush restamped original event time')
clear();eventTime=milliseconds
plain('timestamp-paired',77);milliseconds=milliseconds+100;rich('timestamp-paired',77);flush();all=records()
assert(#all==1 and all[1].capturedAtMs==expectedTime(eventTime),'plain-first event pair lost original capture time')
clear();eventTime=milliseconds
rich('timestamp-rich-first',77);milliseconds=milliseconds+100;plain('timestamp-rich-first',77);flush();all=records()
assert(#all==1 and all[1].capturedAtMs==expectedTime(eventTime),'rich-first event pair restamped already emitted message')
clear();eventTime=milliseconds
local itemTime=string.format('%.0f',mode=='timer' and 0 or eventTime)
events.EVENT_CHAT_MESSAGE_WITH_OBJECTS{sender='TimeFixture',chatType=77,messages={
  [0]={item={GetText=function() milliseconds=milliseconds+2000;return 'Timed item' end}},
}}
flush();all=records()
assert(#all==1 and all[1].capturedAtMs==itemTime and all[1].spans~=nil,'rich formatting changed captured event time')
-- Without a trustworthy wall clock, keep 0 instead of the relative tick clock.
local savedMs,savedDate,savedConvert=common.GetLocalDateTimeMs,common.GetLocalDateTime,common.GetMsFromDateTime
common.GetLocalDateTime=nil;common.GetMsFromDateTime=nil
local function clockSample(sample,expected)
  clear();common.GetLocalDateTimeMs=function() return sample end
  plain('timestamp-sample',77);CBReturnCaptureTick();flush();all=records()
  assert(#all==1 and all[1].capturedAtMs==expected,'unsafe Unix timestamp accepted or relative fallback invented')
end
for _,sample in ipairs({-1,0.5,9007199254740992,math.huge,-math.huge,'1793494923004',false}) do clockSample(sample,'0') end
clockSample(0/0,'0');clockSample(9007199254740991,'9007199254740991');clockSample(0,'0')
clear();common.GetLocalDateTimeMs=function() error('unavailable') end
plain('timestamp-unavailable',77);CBReturnCaptureTick();flush();all=records()
assert(#all==1 and all[1].capturedAtMs=='0','unavailable wall clock fabricated a timestamp')
common.GetLocalDateTimeMs,common.GetLocalDateTime,common.GetMsFromDateTime=savedMs,savedDate,savedConvert
clear()
plain('ordinary',987654321)
flush()
all=records();assert(#all==1 and all[1].channel==987654321,'unknown positive channel lost')
clear()
plain('paired',77);rich('paired',77);flush()
assert(#records()==1,'plain-first pair duplicated')
clear()
rich('paired',77);plain('paired',77);flush()
assert(#records()==1,'rich-first pair duplicated')
clear()
plain('same-source',77);plain('same-source',77);flush()
assert(#records()==2,'same-source plain repeats suppressed')
clear()
rich('same-source',77);rich('same-source',77);flush()
assert(#records()==2,'same-source rich repeats suppressed')
clear()
plain('two-pairs',77);plain('two-pairs',77);rich('two-pairs',77);rich('two-pairs',77);flush()
assert(#records()==2,'pair dedupe consumed multiple same-source messages')
clear()
plain('same-text',-2);rich('same-text',5);flush()
assert(#records()==2,'different channels deduplicated')
clear()
plain('same-text',77,'Alice');rich('same-text',77,'Bob');flush()
assert(#records()==2,'different senders deduplicated')
clear()
plain('same-text',77,'Fixture','Alice');rich('same-text',77,'Fixture','Bob');flush()
assert(#records()==2,'different recipients deduplicated')
clear()
plain('same-text',77,'Fixture',nil,true);rich('same-text',77,'Fixture',nil,false);flush()
assert(#records()==2,'echo/non-echo deduplicated')
clear()
plain('different plain',77);rich('different rich',77);flush()
assert(#records()==2,'different text without objects deduplicated')
clear()
plain('prefix link tail',5)
events.EVENT_CHAT_MESSAGE_WITH_OBJECTS{sender='Fixture',chatType=5,messages={
  [4]={text='tail'},[2]={item={GetText=function() return '[Item]' end}},
  [0]={text='prefix'},[3]={medal={GetText=function() return '[Medal]' end}},
}}
flush()
all=records()
local itemMedalBody=hex('prefix')..'A1BECEEFC6B7A3BA'..hex('[Item]')..'A1BF'..'A1BEB3C9BECDA3BA'..hex('[Medal]')..'A1BF'..hex('tail')
assert(#all==1 and all[1].body==itemMedalBody,'zero-index/sparse parts, object order, or item/medal labels lost')
assert(all[1].spans=='7,16,00000000,0,0,0;23,17,00000000,0,0,0','object byte spans or unknown-quality fallback incorrect')
clear()
local expectedColors={'FF999999','FFDCDCDC','FF00E526','FF2080FF','FFC040FF','FFFF8000','FF00FFD2','FFE0FF40','FFFB5EAD'}
local chinese=string.char(0xD6,0xD0)
local itemName=string.char(0xBD,0xE4,0xD6,0xB8)
for index,name in ipairs(qualityEnums) do
  local itemId=_G['ITEM_QUALITY_'..name]
  events.EVENT_CHAT_MESSAGE_WITH_OBJECTS{sender='QualityFixture',chatType=5,messages={
    [0]={text=chinese..'hi '},
    [1]={item={GetText=function() return itemName end,GetId=function() return itemId end},color='FFFF0000'},
    [2]={text=' tail'},
  }}
end
flush();all=records()
assert(#all==#qualityEnums and qualityQueries==#qualityEnums,'documented quality lookup was not used once per item')
for index,row in ipairs(all) do
  assert(row.spans=='6,14,'..expectedColors[index]..',0,0,0','official quality RGB or 1-based CP936 span damaged')
  assert(row.body==hex(chinese..'hi ')..'A1BECEEFC6B7A3BA'..hex(itemName)..'A1BF'..hex(' tail'),'quality capture changed visible text')
end
clear()
events.EVENT_CHAT_MESSAGE_WITH_OBJECTS{sender='QualityFixture',chatType=5,messages={
  [0]={item={GetText=function() return 'same' end,GetId=function() return ITEM_QUALITY_COMMON end}},
  [1]={text=' + '},
  [2]={item={GetText=function() return 'same' end,GetId=function() return ITEM_QUALITY_RARE end}},
}}
flush();all=records()
assert(#all==1 and all[1].spans=='1,14,FF00E526,0,0,0;18,14,FFC040FF,0,0,0','duplicate names with different real qualities conflated')
clear()
local function fallbackItem(getId)
  events.EVENT_CHAT_MESSAGE_WITH_OBJECTS{sender='FallbackFixture',chatType=5,messages={
    [0]={text='hi guys '},[1]={item={GetText=function() return itemName end,GetId=getId}},
  }}
  flush();local rows=records()
  assert(#rows==1 and rows[1].spans=='9,14,00000000,0,0,0','unavailable quality lost item or invented quality')
  clear()
end
fallbackItem(function() return 999999 end) -- new/unknown quality
fallbackItem(function() error('remote or expired item id') end)
fallbackItem(nil) -- an older object implementation
local savedLib=itemLib;itemLib=nil;fallbackItem(function() return ITEM_QUALITY_COMMON end);itemLib=savedLib
local savedGetQuality=itemLib.GetQuality;itemLib.GetQuality=function() error('quality unavailable') end
fallbackItem(function() return ITEM_QUALITY_COMMON end);itemLib.GetQuality=savedGetQuality
local savedCommon=ITEM_QUALITY_COMMON;ITEM_QUALITY_COMMON=nil
fallbackItem(function() return savedCommon end);ITEM_QUALITY_COMMON=savedCommon
-- Clickable metadata is emitted only for genuine runtime item objects with
-- exact identities and game-session clocks. All other cases remain readable.
VAL_OBJ_TYPE_ITEM=709
local linkWorld,linkPlay=1800000000123,123456
mission={GetWorldTimeMs=function() return linkWorld end,GetPlayTimeMs=function() return linkPlay end}
local function linkedObject(id,kind,getId)
  return {GetText=function() return 'same' end,GetType=function() return kind or VAL_OBJ_TYPE_ITEM end,
    GetId=getId or function() return id end}
end
local function linkRecord(item)
  clear()
  events.EVENT_CHAT_MESSAGE_WITH_OBJECTS{sender='LinkFixture',chatType=5,messages={[0]={item=item}}}
  flush();local rows=records();assert(#rows==1 and rows[1].body=='A1BECEEFC6B7A3BA'..hex('same')..'A1BF','link metadata changed item text')
  assert(#rows[1].spans<=4096,'object metadata exceeds shared bound')
  return rows[1].spans
end
assert(linkRecord(linkedObject(1001))=='1,14,00000000,1001,1800000000123,123456','genuine item identity/session clocks lost')
assert(linkRecord(linkedObject(9007199254740991))=='1,14,00000000,9007199254740991,1800000000123,123456','safe maximum id lost decimal precision')
clear()
events.EVENT_CHAT_MESSAGE_WITH_OBJECTS{sender='LinkFixture',chatType=5,messages={
  [0]={item=linkedObject(1001)},[1]={item=linkedObject(1002)},
}}
flush();all=records()
assert(#all==1 and all[1].spans=='1,14,00000000,1001,1800000000123,123456;15,14,00000000,1002,1800000000123,123456','same-name item identities conflated')
for _,id in ipairs({0,-1,0.5,9007199254740992,math.huge,-math.huge,'1001'}) do
  assert(linkRecord(linkedObject(id))=='1,14,00000000,0,0,0','unsafe/non-integer object id became clickable')
end
assert(linkRecord(linkedObject(0/0))=='1,14,00000000,0,0,0','NaN object id became clickable')
assert(linkRecord(linkedObject(1001,710))=='1,14,00000000,0,0,0','wrong native object type became an item link')
assert(linkRecord(linkedObject(1001,nil,function() error('id unavailable') end))=='1,14,00000000,0,0,0','GetId failure lost colored fallback')
local noType=linkedObject(1001);noType.GetType=nil
assert(linkRecord(noType)=='1,14,00000000,0,0,0','older object without type became clickable')
local savedType=VAL_OBJ_TYPE_ITEM;VAL_OBJ_TYPE_ITEM=nil
assert(linkRecord(linkedObject(1001))=='1,14,00000000,0,0,0','missing runtime item type guessed');VAL_OBJ_TYPE_ITEM=savedType
local savedMission=mission;mission=nil
assert(linkRecord(linkedObject(1001))=='1,14,00000000,0,0,0','missing game clocks guessed');mission=savedMission
local savedWorld=mission.GetWorldTimeMs
mission.GetWorldTimeMs=nil
assert(linkRecord(linkedObject(1001))=='1,14,00000000,0,0,0','missing world clock guessed')
mission.GetWorldTimeMs=function() error('world clock unavailable') end
assert(linkRecord(linkedObject(1001))=='1,14,00000000,0,0,0','clock failure lost readable fallback')
mission.GetWorldTimeMs=savedWorld
for _,sample in ipairs({{-1,0},{1800000000123,-1},{100,101},{1800000000123,1.5},{9007199254740992,1},{'1800000000123',1},{math.huge,1}}) do
  linkWorld,linkPlay=sample[1],sample[2]
  assert(linkRecord(linkedObject(1001))=='1,14,00000000,0,0,0','invalid game clocks accepted')
end
linkWorld,linkPlay=1800000000123,123456
local savedPlay=mission.GetPlayTimeMs;mission.GetPlayTimeMs=nil
assert(linkRecord(linkedObject(1001))=='1,14,00000000,0,0,0','missing play clock guessed');mission.GetPlayTimeMs=savedPlay
clear()
events.EVENT_CHAT_MESSAGE_WITH_OBJECTS{sender='LinkFixture',chatType=5,messages={[0]={medal=linkedObject(1001)}}}
flush();all=records()
assert(#all==1 and all[1].spans=='1,14,00000000,0,0,0','achievement became a clickable item')
clear();mission=nil;VAL_OBJ_TYPE_ITEM=nil
local many={}
for index=0,39 do many[index]={item={GetText=function() return 'X' end,GetId=function() return ITEM_QUALITY_COMMON end}} end
events.EVENT_CHAT_MESSAGE_WITH_OBJECTS{sender='BoundFixture',chatType=5,messages=many}
flush();all=records()
local spanCount=0;for _ in all[1].spans:gmatch('[^;]+') do spanCount=spanCount+1 end
assert(#all==1 and spanCount==32,'object metadata was not bounded to 32 spans')
clear();CBReturnData.capture=false
events.EVENT_CHAT_MESSAGE_WITH_OBJECTS{sender='PRIVATE_FIXTURE_WHO',chatType=5,messages={
  [0]={item={GetText=function() return 'PRIVATE_FIXTURE_BODY' end,GetId=function() return ITEM_QUALITY_COMMON end}},
}}
flush()
assert(count('SEEN2')==1 and count('CHAT5')==0 and count('CHAT2')==0 and count('CHAT4')==0,'disabled rich capture leaked object data')
for _,value in ipairs(logs) do assert(not value:find(hex('PRIVATE_FIXTURE_BODY'),1,true) and not value:find(hex('PRIVATE_FIXTURE_WHO'),1,true),'disabled rich capture leaked object name/sender') end
CBReturnData.capture=true
clear()
events.EVENT_CUSTOM_EMOTE{id=123,text='waves'}
events.EVENT_GLOBAL_NOTICE{msg='Fixture announcement'}
all=records()
assert(#all==2 and all[1].channel==-10001 and all[1].who==hex('EmoteSender') and all[2].channel==-10002,'independent emote/GM notice missing')
clear()
-- NPC speech is a live public event. Conversation windows/choices are never
-- queried, even during the shared timer; no body/fingerprint is persisted.
local function localizedNpcEvents()
  talking=true;currentCue={text='LOCALIZED_NPC_STORY'}
  for _,name in ipairs({'EVENT_UNIT_MESSAGE','EVENT_TALK_STARTED','EVENT_INTERACTION_STARTED','EVENT_TALK_STOPPED'}) do
    if events[name] then events[name]{name='LOCALIZED_NPC',message='LOCALIZED_NPC_BODY'} end
  end
  CBReturnCaptureTick();flush()
  assert(npcQueries==0,'localized NPC APIs were queried by events/timer')
  if CBReturnData.capture then
    assert(#records()==1 and records()[1].channel==-10003 and records()[1].body==hex('LOCALIZED_NPC_BODY'),'live NPC speech missing or misclassified')
  else assert(#records()==0 and count('SEEN2')==1,'paused NPC event emitted body or lost anonymous count') end
  assert(saved.lastCueFingerprint==nil,'localized NPC fingerprint persisted')
end
localizedNpcEvents()
clear();CBReturnData.capture=false;localizedNpcEvents()
for _,value in ipairs(logs) do assert(not value:find('LOCALIZED_',1,true),'localized NPC content leaked in paused logs') end
clear();CBReturnData.capture=true
-- NPC whisper and native ASK are display-only categories, with unknown player
-- channels still unchanged. Identical same-source NPC repetitions survive.
events.EVENT_UNIT_MESSAGE{name='NPC',message='live whisper',isWhisper=true}
events.EVENT_UNIT_MESSAGE{name='NPC',message='live whisper',isWhisper=true}
flush();all=records()
assert(#all==2 and all[1].channel==-10005 and all[2].channel==-10005,'NPC whisper/repeated speech lost')
clear();CHAT_TYPE_ASK=73531;plain('native NPC call',CHAT_TYPE_ASK,'NPC');flush();all=records()
assert(#all==1 and all[1].channel==-10006,'native NPC ASK not classified through runtime constant')
CHAT_TYPE_ASK=nil
-- Native UNIT_MESSAGE and CLIENT_MOB_MESSAGE have separate sender/body fields.
-- Pair only opposite sources once, in either delivery order.
local function mobMessage(body)
  events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MOB_MESSAGE',sysChatChannel='npc_say',objectId=123,text=body}
end
clear();events.EVENT_UNIT_MESSAGE{name='EmoteSender',message='paired NPC'};mobMessage('paired NPC');flush();all=records()
assert(#all==1 and all[1].who==hex('EmoteSender'),'unit/client NPC pair duplicated or lost sender')
clear();mobMessage('reverse NPC');events.EVENT_UNIT_MESSAGE{name='EmoteSender',message='reverse NPC'};flush();all=records()
assert(#all==1,'reverse NPC sources duplicated')
clear()
for i=1,2 do events.EVENT_UNIT_MESSAGE{name='EmoteSender',message='repeated NPC pair'};mobMessage('repeated NPC pair') end
flush();assert(#records()==2,'legitimate repeated NPC pair removed')
-- Every verified native system family stays out of the player/translation
-- namespace. Warnings/errors retain priority over their parent category.
local categories={
  {'system_message',-10100},{'system_notice',-10100},{'system_new_unknown_family',-10100},
  {'system_friends',-10103},{'system_exchange_notice',-10104},{'system_quests',-10105},
  {'system_party_notice',-10106},{'system_matchmaking_notice',-10106},{'system_raid',-10107},
  {'system_guild_notice',-10108},{'system_bank_notice',-10109},{'system_mentor_notice',-10110},
  {'system_useraddon_notice',-10111},{'system_items_avatar',-10102},{'system_items_loot',-10102},
  {'system_money_groupmate',-10101},{'system_progress_experience',-10101},
  {'system_guild_warning',-10112},{'system_quests_warning',-10112},{'system_bank_error',-10113},
  {'combat_damage_outgoing_miss',-10200},{'astral_ship_notice',-10201},
}
clear()
for _,case in ipairs(categories) do events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',sysChatChannel=case[1],text='native '..case[1]} end
all=records();assert(#all==#categories,'supported native system family dropped')
for i,case in ipairs(categories) do assert(all[i].channel==case[2] and all[i].body==hex('native '..case[1]),'system family misclassified: '..case[1]) end
clear()
events.EVENT_CLIENT_MESSAGE{sysId='ENUM_WARNING_MESSAGE_RED',text='visible warning'}
events.EVENT_CLIENT_MESSAGE{sysId='ENUM_ANNOUNCE_MESSAGE',text='visible announcement'}
events.EVENT_CLIENT_MESSAGE{sysId='ENUM_TOOLTIP',text='NOT_CHAT_TOOLTIP'}
events.EVENT_CLIENT_MESSAGE{sysId='ENUM_MODAL_MESSAGE',text='NOT_CHAT_MODAL'}
all=records();assert(#all==2 and all[1].channel==-10112 and all[2].channel==-10002,'warning/announce inclusion or non-chat exclusion failed')
-- Mirror the native generic client-message ignore rule by objectId. It must
-- not suppress the separate NPC/MOB path, and a missing optional API keeps
-- otherwise supported messages readable. Paused events never inspect/format.
clear()
local ignoredCalls,formattedCalls=0,0
local ignoreFormatter=common.CreateValuedText
common.CreateValuedText=function() formattedCalls=formattedCalls+1;return ignoreFormatter() end
social={IsIgnored=function(id) ignoredCalls=ignoredCalls+1;assert(id==123);return true end}
events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',objectId=123,text='IGNORED_BODY_MUST_NOT_APPEAR'}
assert(#records()==0 and ignoredCalls==1 and formattedCalls==0,'ignored generic message was formatted or displayed')
events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MOB_MESSAGE',objectId=123,text='NPC is not a generic ignored player'}
flush();assert(#records()==1 and ignoredCalls==1 and formattedCalls==1,'ignore rule was incorrectly applied to NPC/MOB')
clear();social.IsIgnored=function(id) ignoredCalls=ignoredCalls+1;assert(id==123);return false end
events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',objectId=123,text='visible nonignored generic'}
assert(#records()==1 and ignoredCalls==2 and formattedCalls==2,'nonignored generic message disappeared')
clear();social.IsIgnored=function() error('idless generic must not query ignore') end
events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',text='visible idless generic'}
assert(#records()==1 and formattedCalls==3,'idless generic message queried ignore or disappeared')
clear();social=nil
events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',objectId=123,text='visible without optional ignore API'}
assert(#records()==1 and formattedCalls==4,'missing optional ignore API dropped generic message')
clear();social={IsIgnored=function() error('paused capture must not query ignore') end};CBReturnData.capture=false
common.CreateValuedText=function() error('paused generic must not format body') end
events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',objectId=123,text='PRIVATE_PAUSED_IGNORED_BODY'}
assert(#records()==0 and count('SEEN2')==1 and count('CAPTURE_ERROR')==0,'paused generic checked ignore, formatted or exposed content')
clear();CBReturnData.capture=true;common.CreateValuedText=ignoreFormatter;social=nil
-- Expand text/integer/object-name values through the public native formatter.
clear()
events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',sysChatChannel='system_quests',text='<html><r name="who"/> completed <r name="count"/> quests for <r name="unit"/>.</html>',values={
 [0]={name='who',text='Player'},[1]={name='count',int=2},[2]={name='unit',objectId=123},
}}
all=records();assert(#all==1 and all[1].body==hex('Player completed 2 quests for EmoteSender.'),'official valued-text fields not expanded')
-- Resource-list names are supplied by the SDK already concatenated with the
-- index. Preserve item quality and exact interaction metadata after expansion.
clear();VAL_OBJ_TYPE_ITEM=709;VAL_OBJ_TYPE_MEDAL=87573
mission={GetWorldTimeMs=function() return 1800000000123 end,GetPlayTimeMs=function() return 123456 end}
events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',sysChatChannel='system_items_avatar',text='<html>Received <r name="items0"/> and <r name="items1"/>.</html>',values={
 [0]={name='items',resourceList={
  [0]={name='items0',resourceObject=linkedObject(ITEM_QUALITY_EPIC)},
  [1]={name='items1',resourceObject={GetText=function() return 'Medal' end,GetType=function() return VAL_OBJ_TYPE_MEDAL end}},
 }},
}}
all=records()
local restored=hex('Received ')..'A1BECEEFC6B7A3BA'..hex('same')..'A1BF'..hex(' and ')..'A1BEB3C9BECDA3BA'..hex('Medal')..'A1BF'..hex('.')
assert(#all==1 and all[1].channel==-10102 and all[1].body==restored,'system resource-list text lost')
assert(all[1].spans=='10,14,FFFF8000,'..ITEM_QUALITY_EPIC..',1800000000123,123456;29,15,00000000,0,0,0','system item quality/exact metadata lost')
-- Personal pickup has a canonical official event, separate from loss/container
-- changes. Keep identical legitimate pickups, real identities, quality and time.
clear()
local pickupName=string.char(0xBD,0xE4,0xD6,0xB8)
local pickup=function(id,extra)
  local value=linkedObject(id)
  value.GetText=function() return pickupName end
  for key,entry in pairs(extra or {}) do value[key]=entry end
  return value
end
local pickupTime=milliseconds
local stackQuery=itemLib.GetStackInfo
itemLib.GetStackInfo=function() error('current stack count is not pickup quantity') end
for _,action in ipairs({'ENUM_TakeItemActionType_Loot','ENUM_TakeItemActionType_Quest','ENUM_TakeItemActionType_Vendor','FUTURE_REASON'}) do
  events.EVENT_AVATAR_ITEM_TAKEN{itemObject=pickup(ITEM_QUALITY_EPIC),actionType=action,count=999}
end
all=records()
assert(#all==4,'pickup source reasons or legitimate identical repeats were suppressed')
for _,row in ipairs(all) do
  assert(row.channel==-10102 and row.who=='' and row.body=='C4E3BBF1B5C3C1CB20A1BECEEFC6B7A3BABDE4D6B8A1BF','personal pickup text/category changed or stack count invented')
  assert(row.spans=='10,14,FFFF8000,'..ITEM_QUALITY_EPIC..',1800000000123,123456','personal pickup lost item color/identity/current-session clocks')
  assert(row.capturedAtMs==expectedTime(pickupTime),'pickup event timestamp was invented')
end
assert(all[1].seq~=all[2].seq,'legitimate identical pickup ids conflated')
itemLib.GetStackInfo=stackQuery
clear()
events.EVENT_AVATAR_ITEM_TAKEN{itemObject=pickup(1001)}
events.EVENT_AVATAR_ITEM_TAKEN{itemObject=pickup(1002)}
all=records()
assert(#all==2 and all[1].spans=='10,14,00000000,1001,1800000000123,123456'
  and all[2].spans=='10,14,00000000,1002,1800000000123,123456','pickup guessed identity from duplicate names')
local pickupMission=mission
mission=nil
clear();events.EVENT_AVATAR_ITEM_TAKEN{itemObject=pickup(ITEM_QUALITY_COMMON)}
all=records()
assert(#all==1 and all[1].spans=='10,14,FF00E526,0,0,0','pickup missing session clocks did not degrade to readable noninteractive item')
mission=pickupMission
clear();events.EVENT_AVATAR_ITEM_TAKEN{itemObject=pickup(1001,{GetId=function() error('expired object') end})}
all=records()
assert(#all==1 and all[1].spans=='10,14,00000000,0,0,0','pickup invalid item identity fabricated metadata or dropped readable name')
clear()
for _,sample in ipairs({{},{itemObject=false},{itemObject={}},
  {itemObject=pickup(1001,{GetText=function() error('invalid name') end})},
  {itemObject=pickup(1001,{GetText=function() return '' end})},
  {itemObject=pickup(1001,{GetText=function() return ' \t' end})},
}) do events.EVENT_AVATAR_ITEM_TAKEN(sample) end
events.EVENT_AVATAR_ITEM_TAKEN(nil)
assert(#records()==0,'broken/empty pickup object became a fabricated message')
events.EVENT_AVATAR_ITEM_TAKEN{itemObject=pickup(1001)}
assert(#records()==1,'malformed pickup stopped subsequent good pickup')
-- Alternative currencies keep the signed delta, never infer earned money from
-- balances. Missing isVisible follows the SDK contract, not a login detector.
ENUM_CURRENCY_STORAGE_AVATAR=19481;ENUM_CURRENCY_STORAGE_GUILD=24251;ENUM_CURRENCY_STORAGE_SOUL=33262
local currencyQueries=0
local function currency(info)
  return {GetInfo=function() currencyQueries=currencyQueries+1;return info end}
end
local currencyInfo={name='Token',isCoupon=false,storage=ENUM_CURRENCY_STORAGE_AVATAR}
local token=currency(currencyInfo)
clear()
events.EVENT_CURRENCY_VALUE_CHANGED{id=token,delta=20}
events.EVENT_CURRENCY_VALUE_CHANGED{id=token,delta=-3,isVisible=true}
events.EVENT_CURRENCY_VALUE_CHANGED{id=token,delta=20}
all=records()
assert(#all==3 and all[1].channel==-10101 and all[1].body=='BBF5B1D2B1E4B6AFA3BA'..hex('Token +20')
  and all[2].body=='BBF5B1D2B1E4B6AFA3BA'..hex('Token -3') and all[3].body==all[1].body,'signed currency delta or legal repeats lost')
for _,row in ipairs(all) do assert(row.spans==nil and row.who=='','currency fabricated interactive item data') end
clear();local beforeCurrencyQueries=currencyQueries
for _,value in ipairs({false,'false',0,1,{}}) do
  events.EVENT_CURRENCY_VALUE_CHANGED{id=token,delta=20,isVisible=value}
end
for _,delta in ipairs({0,0.5,-0.5,'20',false,math.huge,-math.huge,9007199254740992}) do
  events.EVENT_CURRENCY_VALUE_CHANGED{id=token,delta=delta}
end
events.EVENT_CURRENCY_VALUE_CHANGED{id=token,delta=0/0}
events.EVENT_CURRENCY_VALUE_CHANGED{id=token}
assert(#records()==0 and currencyQueries==beforeCurrencyQueries,'non-visible/invalid/zero currency queried names or emitted background data')
clear()
events.EVENT_CURRENCY_VALUE_CHANGED{id=currency({name='Coupon',isCoupon=true,storage=ENUM_CURRENCY_STORAGE_AVATAR}),delta=2}
events.EVENT_CURRENCY_VALUE_CHANGED{id=currency({name='Guild',storage=ENUM_CURRENCY_STORAGE_GUILD}),delta=2}
local guildStorage=ENUM_CURRENCY_STORAGE_GUILD;ENUM_CURRENCY_STORAGE_GUILD=nil
events.EVENT_CURRENCY_VALUE_CHANGED{id=currency({name='Guild',sysStorage='ENUM_CURRENCY_STORAGE_GUILD'}),delta=2}
ENUM_CURRENCY_STORAGE_GUILD=guildStorage
assert(#records()==0,'native coupon/guild currency exclusions were lost')
for _,info in ipairs({{},{name=''},{name='  '}}) do
  events.EVENT_CURRENCY_VALUE_CHANGED{id=currency(info),delta=2,sysName='MUST_NOT_INVENT_NAME'}
end
events.EVENT_CURRENCY_VALUE_CHANGED{id={GetInfo=function() error('bad currency resource') end},delta=2}
events.EVENT_CURRENCY_VALUE_CHANGED{id=123,delta=2}
events.EVENT_CURRENCY_VALUE_CHANGED{delta=2}
assert(#records()==0,'missing/bad currency info fabricated a localized name')
-- This live event deliberately has no visibility extension. The official SDK
-- provides no login-sync discriminator; no startup balances are read or replayed.
events.EVENT_CURRENCY_VALUE_CHANGED{id=token,delta=1,sysName='runtime-token'}
assert(#records()==1 and records()[1].body=='BBF5B1D2B1E4B6AFA3BA'..hex('Token +1'),'documented currency contract incorrectly requires unofficial visibility fields')
-- Acceptance comes only from QUEST_RECEIVED. Flatten the documented ValuedText
-- title; never inspect the quest book/history or publish title markup.
local questQueries,questFlattens=0,0
local questId={}
local questInfo={name={ToWString=function() questFlattens=questFlattens+1;return 'Visible quest title' end}}
avatar.GetQuestInfo=function(id) questQueries=questQueries+1;assert(id==questId,'quest resource id changed');return questInfo end
clear()
events.EVENT_QUEST_RECEIVED{questId=questId}
events.EVENT_QUEST_RECEIVED{questId=questId}
all=records()
assert(#all==2 and questQueries==2 and questFlattens==2,'quest acceptance or legitimate repeat was lost')
for _,row in ipairs(all) do
  assert(row.channel==-10105 and row.body=='C4E3D2D1BDD3C8A1D0C2C8CECEF1A3BA'..hex('Visible quest title') and row.spans==nil and row.who=='','quest ValuedText title/category was not flattened safely')
end
clear();local validQuestInfo=questInfo
for _,info in ipairs({{},{name='not a ValuedText'},{name={ToWString=function() return '' end}},
  {name={ToWString=function() return ' \t' end}},{name={ToWString=function() error('bad quest title') end}},
}) do questInfo=info;events.EVENT_QUEST_RECEIVED{questId=questId} end
questInfo=nil;events.EVENT_QUEST_RECEIVED{questId=questId}
events.EVENT_QUEST_RECEIVED{}
assert(#records()==0,'missing/invalid quest name was fabricated')
local questGetter=avatar.GetQuestInfo
avatar.GetQuestInfo=function() error('bad quest resource') end
events.EVENT_QUEST_RECEIVED{questId=questId}
avatar.GetQuestInfo=nil;events.EVENT_QUEST_RECEIVED{questId=questId}
assert(#records()==0,'missing/failed quest API leaked an error as chat')
avatar.GetQuestInfo=questGetter;questInfo=validQuestInfo
events.EVENT_QUEST_RECEIVED{questId=questId}
assert(#records()==1,'invalid quest resource stopped subsequent good event')
-- Paused capture counts these sources anonymously before inspecting any object,
-- cause, name, visibility, currency info, quest info or session identity.
clear();CBReturnData.capture=false
local privateObject=setmetatable({},{__index=function() error('paused item object inspected') end})
local oldQuality=itemLib.GetQuality
itemLib.GetQuality=function() error('paused item quality inspected') end
local oldQuestGetter=avatar.GetQuestInfo
avatar.GetQuestInfo=function() error('paused quest resource queried') end
local oldCurrencyQueries=currencyQueries
local secretPayload=setmetatable({},{__index=function() error('paused event fields inspected') end})
for _,name in ipairs({'EVENT_AVATAR_ITEM_TAKEN','EVENT_CURRENCY_VALUE_CHANGED','EVENT_QUEST_RECEIVED'}) do
  events[name](secretPayload)
end
assert(count('SEEN2')==3 and count('CHAT5')==0 and count('CAPTURE_ERROR')==0 and currencyQueries==oldCurrencyQueries,'paused new source queried or exposed content')
itemLib.GetQuality=oldQuality;avatar.GetQuestInfo=oldQuestGetter;CBReturnData.capture=true
clear()
-- Every exact r reference needs one quoted, nonempty, bound name. Valid
-- single/double quotes, extra quoted attributes, paired closes and rs containers
-- must remain readable; malformed references cannot become partial sentences.
clear()
local malformedReferences={
 '<r/>','<r >','<r name=who/>','<r name=""/>',"<r name=''/>",
 '<r other="who"/>','<r rename="who"/>','<r name="who" name="who"/>',
 '<r name="who" broken/>','<r name="who"/><r/>','<r name="who"></r extra>',
}
for _,reference in ipairs(malformedReferences) do
 events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',text='<html>Before '..reference..' after.</html>',values={[0]={name='who',text='Player'}}}
end
assert(#records()==0,'malformed exact r reference became a partial system sentence')
local validReferences={
 '<r name="who"/>',"<r name='who'/>",'<r parsing="no" name="who"/>',
 '<r name="who"></r>','<rs class="native"><r name="who"/></rs>',
}
for _,reference in ipairs(validReferences) do
 events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',text='<html>Before '..reference..' after.</html>',values={[0]={name='who',text='Player'}}}
end
all=records();assert(#all==#validReferences,'valid r reference/container was rejected')
for _,row in ipairs(all) do assert(row.body==hex('Before Player after.'),'valid r reference text changed') end
-- Unknown special presentation (money/slot), missing substitutions and invalid
-- resources must never publish an XML template or invented partial sentence.
clear();CLIENT_DATA_PARAM_MONEY=8824
local badFormats={
 {text='<html>Missing <r name="missing"/>.</html>',values={}},
 {text='<html>Money <r name="amount"/>.</html>',values={[0]={name='amount',int=123,viewType=CLIENT_DATA_PARAM_MONEY}}},
 {text='<html>Bad <r name="object"/>.</html>',values={[0]={name='object',resourceObject={GetText=function() error('bad fixture resource') end}}}},
 {text='<html>Bad values</html>',values='bad'},
}
for _,case in ipairs(badFormats) do case.sysId='ENUM_CHAT_MESSAGE';events.EVENT_CLIENT_MESSAGE(case) end
assert(#records()==0 and count('CAPTURE_ERROR')>=1,'unresolved system format exposed or silently accepted')
local nativeFormatter=common.CreateValuedText;common.CreateValuedText=nil
events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',text='safe unformatted fallback'}
events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',text='<html>unsafe fallback</html>'}
all=records();assert(#all==1 and all[1].body==hex('safe unformatted fallback'),'formatter fallback leaked tags or lost plain text')
common.CreateValuedText=nativeFormatter
-- Paused capture must not even invoke expensive system formatting, and only
-- emits the anonymous source count. Malformed bodies stay out of logs.
clear();CBReturnData.capture=false
common.CreateValuedText=function() error('paused formatter must not be called') end
events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',sysChatChannel='system_message',text='PRIVATE_PAUSED_SYSTEM'}
assert(#records()==0 and count('SEEN2')==1 and count('CAPTURE_ERROR')==0,'paused system capture leaked or formatted content')
common.CreateValuedText=nativeFormatter;CBReturnData.capture=true
-- Only existing client-text combat events are bounded; no extra high-rate
-- damage/health subscriptions are installed. The summary stays in combat.
CBReturnCaptureTick();clear()
for i=1,23 do events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',sysChatChannel=i%2==0 and 'astral_ship_notice' or 'combat_message',text='combat '..i} end
assert(#records()==8,'client combat rate bound failed')
CBReturnCaptureTick();all=records()
assert(#all==9 and all[9].channel==-10200 and all[9].body:find(hex('15'),1,true),'combat omitted count missing or leaked to general view')
events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',sysChatChannel='combat_message',text='after combat tick'}
assert(#records()==10,'combat budget did not reset')
assert(events.EVENT_UNIT_DAMAGE_RECEIVED==nil and events.EVENT_HEALING_RECEIVED==nil,'capture subscribed to additional high-rate combat events')
clear()
plain('sender boundary',2,string.rep('A',239)..string.char(0xD6,0xD0)..'TAIL');flush()
all=records();assert(#all==1 and all[1].who==hex(string.rep('A',239)),'sender CP936 character cut at byte limit')
clear()
plain(string.rep('X',8001));flush()
assert(count('CHAT5')==0 and count('CAPTURE_ERROR')>=1,'oversized input silently truncated/dropped')
clear()
events.EVENT_CHAT_MESSAGE(nil)
events.EVENT_CHAT_MESSAGE{msg=false}
events.EVENT_CHAT_MESSAGE_WITH_OBJECTS{messages='bad'}
events.EVENT_CHAT_MESSAGE_WITH_OBJECTS{messages={[0]={item={GetText=function() error('fixture invalid object') end},text='remaining'}}}
flush()
assert(#records()==1 and records()[1].body==hex('remaining'),'bad data/object broke subsequent capture')
clear()
plain('timer-flush',2)
assert(#records()==0,'ordinary event did not wait for optional rich pair')
if mode~='timer' then milliseconds=milliseconds+1000 end
CBReturnCaptureTick()
assert(#records()==1,'one-second fallback flush lost message')
if mode~='timer' then
  clear();plain('old-pair',2);milliseconds=milliseconds+600;rich('old-pair',2);flush()
  assert(#records()==2,'expired rich event suppressed separate message')
  clear();plain('before-clock-change',2);milliseconds=milliseconds-5000;plain('after-clock-change',2);flush()
  assert(#records()==2,'backward wall clock lost pending messages')
end
clear();plain('pre-reload',2);flush()
local first=records()[1]
saved.lastCueFingerprint='OLD_NPC_FINGERPRINT' -- legacy 0.9.2 state must be discarded on upgrade
loadCapture()
assert(saved.generation==2,'plugin reload reused session generation')
assert(saved.lastCueFingerprint==nil,'legacy NPC capture state survived the player-chat upgrade')
clear();plain('post-reload',2);flush()
local second=records()[1]
assert(first.session~=second.session,'plugin reload reused transport event ids')
clear();localizedNpcEvents()
if mode=='date' or mode=='throw' then assert(dateCalls>0,'documented date fallback not used') end
print('PASS: capture '..mode..' clock, 2500 messages, privacy off, dynamic channels, paired source dedupe, legitimate repeats, zero/sparse object fragments, ordered item/medal labels, nine official quality colors, CP936 object spans, CHAT5 immutable Unix timestamps and bounded exact item/session metadata, live NPC say/ask/whisper and source pairing without conversation reads, native system families/valued-text/resource-list rendering, native generic-message ignore filtering, three canonical pickup/currency/quest events with signed deltas, valid repeats, no inventory/balance/questbook reads and paused resource privacy, unresolved-template rejection, paused formatter privacy, bounded client combat with omitted-count summary, CP936 boundaries, visible errors, timer flush, session reload')
'''


def main():
    source = HERE / 'ChatCapture.lua'
    source.read_text(encoding='ascii')
    with tempfile.TemporaryDirectory(prefix='cb-capture-') as directory:
        directory = Path(directory)
        # The bundled LuaJIT uses ANSI paths; execute an identical copy in ASCII temp.
        copied = directory / 'ChatCapture.lua'
        copied.write_bytes(source.read_bytes())
        for mode in ('milliseconds', 'date', 'throw', 'timer'):
            text = HARNESS.replace('__SOURCE__', fixture.literal(copied.as_posix()))
            text = text.replace('__MODE__', fixture.literal(mode))
            test = directory / ('capture_' + mode + '.lua')
            test.write_text(text, encoding='ascii')
            subprocess.run([str(fixture.COMPILER), str(test)], check=True)
    print('Capture fixtures passed. This does not prove live-game channel delivery.')


if __name__ == '__main__':
    main()
