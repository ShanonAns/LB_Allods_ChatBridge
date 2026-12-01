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
}
CBReturnData={revision='fixture',capture=false}
local function loadCapture()
  events={}
  assert(loadfile(__SOURCE__))()
  for _,name in ipairs({'EVENT_CHAT_MESSAGE','EVENT_CHAT_MESSAGE_WITH_OBJECTS','EVENT_CUSTOM_EMOTE','EVENT_GLOBAL_NOTICE'}) do
    assert(type(events[name])=='function','official event not registered: '..name)
  end
  for _,name in ipairs({'EVENT_UNIT_MESSAGE','EVENT_TALK_STARTED','EVENT_INTERACTION_STARTED','EVENT_TALK_STOPPED'}) do
    assert(events[name]==nil,'localized NPC event must not be registered: '..name)
  end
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
-- There is no NPC subscriber: simulated dialogue events must not produce a
-- payload, a source-count record, a persisted fingerprint, or any API query.
local function localizedNpcEvents()
  talking=true;currentCue={text='LOCALIZED_NPC_STORY'}
  for _,name in ipairs({'EVENT_UNIT_MESSAGE','EVENT_TALK_STARTED','EVENT_INTERACTION_STARTED','EVENT_TALK_STOPPED'}) do
    if events[name] then events[name]{name='LOCALIZED_NPC',message='LOCALIZED_NPC_BODY'} end
  end
  CBReturnCaptureTick();flush()
  assert(npcQueries==0,'localized NPC APIs were queried by events/timer')
  assert(#records()==0 and count('SEEN2')==0,'localized NPC conversation entered player-chat transport')
  assert(saved.lastCueFingerprint==nil,'localized NPC fingerprint persisted')
end
localizedNpcEvents()
clear();CBReturnData.capture=false;localizedNpcEvents()
for _,value in ipairs(logs) do assert(not value:find('LOCALIZED_',1,true),'localized NPC content leaked in paused logs') end
clear();CBReturnData.capture=true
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
print('PASS: capture '..mode..' clock, 2500 messages, privacy off, dynamic channels, paired source dedupe, legitimate repeats, zero/sparse object fragments, ordered item/medal labels, nine official quality colors, CP936 object spans, CHAT5 immutable Unix event timestamps/unknown-clock fallback and bounded exact item/session metadata, safe unclickable fallback, unavailable quality fallback, 32-object bound, emote/notice, localized NPC sources unsubscribed/no API reads, CP936 boundaries, visible errors, timer flush, session reload')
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
