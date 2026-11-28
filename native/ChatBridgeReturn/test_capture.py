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
local milliseconds=10000
local mode=__MODE__
local dateCalls=0
local talking=false
local currentCue=nil
local npcQueries=0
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
    local session,seq,channel,who,body=value:match('^CBRETURN|CHAT2|([^|]+)|(%d+)|(-?%d+)|(%x*)|(%x+)$')
    if session then result[#result+1]={session=session,seq=tonumber(seq),channel=tonumber(channel),who=who,body=body} end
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
assert(count('SEEN2')==1 and count('CHAT2')==0,'disabled capture emitted payload or lost reception statistic')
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
end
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
assert(count('CHAT2')==0 and count('CAPTURE_ERROR')>=1,'oversized input silently truncated/dropped')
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
print('PASS: capture '..mode..' clock, 2500 messages, privacy off, dynamic channels, paired source dedupe, legitimate repeats, zero/sparse object fragments, ordered item/medal labels, emote/notice, localized NPC sources unsubscribed/no API reads, CP936 boundaries, visible errors, timer flush, session reload')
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
