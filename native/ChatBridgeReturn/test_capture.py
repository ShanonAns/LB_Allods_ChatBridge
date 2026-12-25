"""Exercise the actual official-event capture Lua in an isolated LuaJIT fixture.

No game process, installed plugin, credentials, network, or real chat logs are read.
Transport.cs fixtures run separately with ChatBridgeReturn.TestHost.exe --transport-tests.
"""
from pathlib import Path
import subprocess
import tempfile
import build_package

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
      local bound=key and self.values[key]
      if type(bound)=='table' and type(bound.ToWString)=='function' then return bound:ToWString() end
      return bound~=nil and tostring(bound) or ''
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
    local allowed={generation=true,gameSession=true,gameEpochMs=true,lastPlayMs=true}
    for key,item in pairs(value) do
      assert(allowed[key],'capture persisted a name, body or unrelated state: '..key)
      if key=='gameSession' then assert(type(item)=='string' and #item<=64 and item:match('^g%-%d+%-%d+%-%d+$'),'invalid persisted anonymous game session')
      else assert(type(item)=='number' and item==item and item>=0 and item<=9007199254740991 and item==math.floor(item),'unsafe persisted session clock') end
    end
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
  GetCurrencyValue=function() error('currency balance unavailable in this fixture') end,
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
  for _,name in ipairs({'EVENT_CONTAINER_ITEM_ADDED','EVENT_ITEM_MOVED','EVENT_CURRENCIES_CHANGED','EVENT_AVATAR_MONEY_CHANGED','EVENT_QUEST_BOOK_CHANGED'}) do
    assert(events[name]==nil,'capture added a generic/startup or unrelated event: '..name)
  end
  local registered=0;for _ in pairs(events) do registered=registered+1 end
  assert(registered==37,'capture official subscription set differs: '..registered)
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
    local classBase,nativeClass=value:match('^(.*)|(LogColor%w+)$')
    if nativeClass then value=classBase end
    local base,nativeStyle=value:match('^(.*)|([a-z][a-z0-9_]*)$')
    if nativeStyle then value=base end
    local session,seq,channel,capturedAtMs,who,body,spans,direction,recipient,shard,senderUnique,recipientUnique,kind,gameSession=value:match('^CBRETURN|CHAT6|([^|]+)|(%d+)|(-?%d+)|(%d+)|(%x*)|(%x+)|([%dA-F,;]*)|(%a+)|(%x*)|(%x*)|(%x*)|(%x*)|(%a+)|(%x*)$')
    if session then
      assert(capturedAtMs=='0' or capturedAtMs:match('^[1-9]%d*$'),'timestamp is not canonical decimal')
      result[#result+1]={session=session,seq=tonumber(seq),channel=tonumber(channel),capturedAtMs=capturedAtMs,who=who,body=body,spans=spans~='' and spans or nil,direction=direction,recipient=recipient,shard=shard,senderUnique=senderUnique,recipientUnique=recipientUnique,kind=kind,gameSession=gameSession,nativeStyle=nativeStyle,nativeClass=nativeClass}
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
-- The anonymous Capture session stays fixed while the primary data table is
-- updated. SESSION binds it to each helper run without reloading the VM.
do
  local originalRevision=CBReturnData.revision
  clear();for i=1,10 do CBReturnCaptureTick() end
  assert(count('SESSION')==0,'paused capture published a session binding')
  CBReturnData.capture=true;clear()
  for i=1,4 do CBReturnCaptureTick() end
  assert(count('SESSION')==0,'session binding exceeded the five-second rate')
  CBReturnCaptureTick()
  assert(#logs==1 and logs[1]=='CBRETURN|SESSION|fixture|fixture-1','session binding did not use the exact anonymous startup identity')
  -- No replay is needed after resume/restart: an accepted rich payload may
  -- leave the pair window before the next tick. Its binding must come first.
  CBReturnData.capture=false;clear();for i=1,5 do CBReturnCaptureTick() end
  CBReturnData.revision='newHelper';CBReturnData.capture=true;clear()
  rich('first payload after resume',77);rich('second payload same publication',77);flush()
  assert(count('SESSION')==1 and count('CHAT6')==2 and logs[1]=='CBRETURN|SESSION|newHelper|fixture-1'
    and logs[2]:match('^CBRETURN|CHAT6|fixture%-1|'), 'first payload overtook the new binding or repeated it')
  CBReturnData.revision='nextPublication';clear();rich('new helper still running',77);flush()
  assert(count('SESSION')==1 and count('CHAT6')==1 and logs[1]=='CBRETURN|SESSION|nextPublication|fixture-1',
    'helper restart without an observed capture=false transition lost the first payload binding')
  CBReturnData.publicationSession=string.rep('b',32);clear();rich('same revision on a different publisher',77);flush()
  assert(count('SESSION')==1 and logs[1]=='CBRETURN|SESSION|nextPublication|fixture-1','publisher rollover reused a prior binding')
  flush();CBReturnData.revision='recoverLog';clear()
  local realLog=common.LogInfo;local failOnce=true
  common.LogInfo=function(level,value)
    if failOnce and value:match('^CBRETURN|SESSION|') then failOnce=false;return false end
    return realLog(level,value)
  end
  rich('one message while session log was unavailable',77);flush()
  assert(count('CHAT6')==0,'a transient SESSION write failure permitted an unbound payload')
  CBReturnCaptureTick();assert(count('CHAT6')==1 and logs[1]=='CBRETURN|SESSION|recoverLog|fixture-1','recovered binding did not replay its one pending payload in order')
  CBReturnCaptureTick();assert(count('CHAT6')==1,'binding retry duplicated the pending payload')
  common.LogInfo=realLog;flush();CBReturnData.capture=false;CBReturnData.publicationSession=nil
  for revision=1,150 do
    CBReturnData.capture=true
    CBReturnData.revision='helperRun'..revision;clear()
    for i=1,5 do CBReturnCaptureTick() end
    assert(#logs==1 and logs[1]=='CBRETURN|SESSION|helperRun'..revision..'|fixture-1','persistent capture session expired, changed or retained the prior helper revision')
  end
  for _,invalid in ipairs({'','unsafe_revision','unsafe-revision','unsafe|payload','unsafe\nline',string.rep('a',81),123,true,{}}) do
    CBReturnData.revision=invalid;clear();for i=1,5 do CBReturnCaptureTick() end
    rich('must remain unbound',77);flush()
    assert(count('SESSION')==0 and count('CHAT6')==0,'unsafe/non-string helper revision emitted a binding or unbound body')
  end
  CBReturnData.revision=nil;clear();for i=1,5 do CBReturnCaptureTick() end
  assert(count('SESSION')==0,'missing revision entered the session envelope')
  CBReturnData.revision=originalRevision;CBReturnData.capture=1;clear();for i=1,5 do CBReturnCaptureTick() end
  assert(count('SESSION')==0,'truthy non-boolean capture enabled the session envelope')
  CBReturnData.capture=false;clear();for i=1,10 do CBReturnCaptureTick() end
  assert(count('SESSION')==0,'paused capture retained a periodic session binding')
  print('PASS: fixed anonymous Capture identity across 150 helper revisions, exact five-second periodic SESSION binding, unsafe/missing revisions and paused privacy')
end
clear()
plain('PRIVATE_FIXTURE_BODY',-2,'PRIVATE_FIXTURE_WHO')
flush()
assert(count('SEEN2')==1 and count('CHAT6')==0 and count('CHAT2')==0 and count('CHAT4')==0,'disabled capture emitted payload or lost reception statistic')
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
  assert(row.gameSession=='','unavailable mission clocks fabricated a login session')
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
-- Object pairs need matching text, not merely an object somewhere in the rich
-- event. Exercise both delivery orders, exact rendered/name-only forms and
-- repeats while all identity fields and the 500ms pairing window are shared.
do
  local name='[Equipment]'
  local prefix,suffix='selling ',' now'
  local visible=prefix..name..suffix
  local rendered=prefix..string.char(0xA1,0xBE,0xCE,0xEF,0xC6,0xB7,0xA3,0xBA)..name..string.char(0xA1,0xBF)..suffix
  local function equipment()
    events.EVENT_CHAT_MESSAGE_WITH_OBJECTS{sender='Fixture',chatType=5,recipient='PairPeer',messages={
      [0]={text=prefix},[2]={item={GetText=function() return name end}},[4]={text=suffix},
    }}
  end
  local function equipmentPlain(body) plain(body,5,'Fixture','PairPeer') end
  for _,richFirst in ipairs({false,true}) do
    for _,different in ipairs({'different follow-up',prefix..'[Other equipment]'..suffix}) do
      clear()
      if richFirst then equipment() else equipmentPlain(different) end
      milliseconds=milliseconds+100
      if richFirst then equipmentPlain(different) else equipment() end
      flush();local rows=records()
      assert(#rows==2,'100ms object event swallowed a different plain body')
      local bodies={};for _,row in ipairs(rows) do bodies[row.body]=true end
      assert(bodies[hex(rendered)] and bodies[hex(different)],'different object/plain bodies were changed')
    end
    for _,body in ipairs({visible,rendered}) do
      clear();local firstTime=milliseconds
      if richFirst then equipment() else equipmentPlain(body) end
      milliseconds=milliseconds+100
      if richFirst then equipmentPlain(body) else equipment() end
      flush();local rows=records()
      assert(#rows==1 and rows[1].body==hex(rendered) and rows[1].spans~=nil,'same object sentence did not pair with rich data')
      assert(rows[1].capturedAtMs==expectedTime(firstTime),'object pair lost its first event timestamp')
      equipmentPlain(body);flush();rows=records()
      assert(#rows==2 and rows[2].body==hex(body),'one object pair consumed a second plain event')
    end
    clear()
    if richFirst then equipment();equipment() else equipmentPlain(visible);equipmentPlain(visible) end
    milliseconds=milliseconds+100
    if richFirst then equipmentPlain(visible);equipmentPlain(visible) else equipment();equipment() end
    flush();local rows=records()
    assert(#rows==2 and rows[1].body==hex(rendered) and rows[2].body==hex(rendered)
      and rows[1].seq~=rows[2].seq,'object pairing suppressed consecutive same-source same-text events')
  end
  -- Q01/Q02: compare actual CHAT6 and preview identities, not just row counts.
  -- Run every scenario even when a baseline fails an earlier scenario.
  do
    local failures,observed={},{}
    local previousObserver=CBReturnCaptureObserver
    CBReturnCaptureObserver=function(value) observed[#observed+1]=value end
    local function begin() clear();observed={};return milliseconds end
    local function step(ms) milliseconds=milliseconds+(ms or 100) end
    local function verify(label,wanted,force)
      if force~=false then flush() end
      local rows=records()
      local good=#rows==#wanted and #observed==#wanted
      local result={}
      for index,row in ipairs(rows) do
        local expected,observer=wanted[index],observed[index]
        local kind=row.body==hex(rendered) and 'equipment' or row.body==hex(visible) and 'literal' or row.body
        result[#result+1]=kind..'@'..row.capturedAtMs
        good=good and expected~=nil and row.body==hex(expected[1]) and row.capturedAtMs==expectedTime(expected[2])
          and (row.spans~=nil)==(expected[1]==rendered or expected[3]==true) and (index==1 or row.seq>rows[index-1].seq)
          and observer~=nil and observer.id==row.session..':'..row.seq and observer.sourceId==hex(observer.id) and observer.orig==row.body
          and expectedTime(observer.capturedAtMs)==row.capturedAtMs
      end
      local detail=label..': count='..#rows..', observed='..#observed..', '..table.concat(result,', ')
      print((good and 'PASS ' or 'FAIL ')..detail)
      if not good then failures[#failures+1]=detail end
    end
    for _,who in ipairs({'Fixture','OtherSender'}) do
      local t=begin();equipment();step();plain('heal now',5,who,'PairPeer')
      verify('Q01 urgent sentence, sender='..who,{{rendered,t},{'heal now',t+100}})
    end
    local t=begin();equipment();step();equipmentPlain(visible);step();rich(visible,5,'Fixture','PairPeer');step();equipmentPlain(rendered)
    verify('Q02 future exact partners beat an earlier projection',{{rendered,t},{visible,t+100}})
    t=begin();plain('A',77);step();rich('B',77);step();plain('B',77);step();rich('A',77)
    verify('Q02 interleaved exact pairs follow first observation',{{'A',t},{'B',t+100}})
    if mode~='timer' then
      t=begin();equipment();step(400);equipmentPlain(visible)
      step(100);CBReturnCaptureTick() -- Equipment's window is closed; plain literal's is still open.
      step(100);rich(visible,5,'Fixture','PairPeer')
      verify('Q02 weak evidence waits for both exact windows',{{rendered,t},{visible,t+400}})
    end
    -- A valid exact counterpart is eligible at 499 ms, not at 500 ms.
    if mode~='timer' then
      t=begin();plain('edge-499');step(499);rich('edge-499')
      verify('Q02 exact at 499 ms',{{'edge-499',t}})
      t=begin();rich('edge-500');step(500);plain('edge-500')
      verify('Q02 opposite sources independent at 500 ms',{{'edge-500',t},{'edge-500',t+500}})
    end
    -- Different rich bodies can have one display projection. Without exact
    -- evidence, preserve all the independently observed messages.
    t=begin();equipment();step();equipmentPlain(visible);step()
    events.EVENT_CHAT_MESSAGE_WITH_OBJECTS{sender='Fixture',chatType=5,recipient='PairPeer',messages={
      [0]={text=prefix},[2]={medal={GetText=function() return name end}},[4]={text=suffix},
    }}
    local medal=prefix..string.char(0xA1,0xBE,0xB3,0xC9,0xBE,0xCD,0xA3,0xBA)..name..string.char(0xA1,0xBF)..suffix
    verify('Q02 ambiguous object projection leaves independent events',{{rendered,t},{visible,t+100},{medal,t+200,true}})
    t=begin();plain('before-notice');step();events.EVENT_GLOBAL_NOTICE{msg='middle-notice'};step();rich('before-notice')
    verify('Q02 ready nonpaired notice respects prior chat slot',{{'before-notice',t},{'middle-notice',t+100}})
    -- No explicit flush, Feed, or additional event is needed to approve a
    -- lone rich message once a normal second event closes the pair window.
    t=begin();rich('rich-on-normal-tick');step(1000);CBReturnCaptureTick()
    verify('Q02 normal second event approves waiting rich',{{'rich-on-normal-tick',t}},false)
    CBReturnCaptureObserver=previousObserver
    assert(#failures==0,table.concat(failures,'\n'))
  end
  -- A name projection can also be a separate literal sentence. Prefer its
  -- exact counterpart even when an older projected candidate is waiting.
  local function textEcho() rich(visible,5,'Fixture','PairPeer') end
  for _,objectFirst in ipairs({false,true}) do
    clear()
    if objectFirst then equipment() else textEcho() end
    milliseconds=milliseconds+100
    if objectFirst then textEcho() else equipment() end
    milliseconds=milliseconds+100;equipmentPlain(visible)
    milliseconds=milliseconds+100;equipmentPlain(rendered)
    flush();local rows=records()
    assert(#rows==2,'earlier rich projection stole a later exact-body counterpart')
    assert(rows[objectFirst and 1 or 2].body==hex(rendered) and rows[objectFirst and 2 or 1].body==hex(visible),
      'interleaved rich pairs changed observed message order or bodies')
    clear()
    local firstTime=milliseconds
    equipmentPlain(objectFirst and rendered or visible)
    milliseconds=milliseconds+100;local secondTime=milliseconds
    equipmentPlain(objectFirst and visible or rendered)
    milliseconds=milliseconds+100;equipment()
    milliseconds=milliseconds+100;textEcho()
    flush();rows=records()
    assert(#rows==2,'earlier plain projection stole a later exact-body counterpart')
    assert(rows[objectFirst and 1 or 2].body==hex(rendered) and rows[objectFirst and 2 or 1].body==hex(visible)
      and rows[1].capturedAtMs==expectedTime(firstTime) and rows[2].capturedAtMs==expectedTime(secondTime),
      'exact-body selection lost first-observation order or counterpart timestamps in interleaved pairs')
  end
  -- Equal evidence consumes only the earliest observation, leaving the next
  -- identical source event available for its own exact/projected counterpart.
  for _,body in ipairs({visible,rendered}) do
    clear();local firstTime=milliseconds;equipmentPlain(body)
    milliseconds=milliseconds+100;local secondTime=milliseconds;equipmentPlain(body)
    milliseconds=milliseconds+100;equipment()
    milliseconds=milliseconds+100;equipment()
    flush();local rows=records()
    assert(#rows==2 and rows[1].body==hex(rendered) and rows[2].body==hex(rendered)
      and rows[1].capturedAtMs==expectedTime(firstTime) and rows[2].capturedAtMs==expectedTime(secondTime),
      'equal-strength candidates lost FIFO pairing or independent repeated events')
  end
  print('PASS: exact-body precedence over projections, two interleaved pairs in both source/candidate orders and equal-strength FIFO pairing')
  print('PASS: exact one-to-one object/plain pairing in both orders, 100ms different-body retention, same-source repeats and first-event timestamps')
end
clear()
plain('prefix[Item][Medal]tail',5)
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
assert(count('SEEN2')==1 and count('CHAT6')==0 and count('CHAT2')==0 and count('CHAT4')==0,'disabled rich capture leaked object data')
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
  {'system_message',-10100},{'system_notice',-10002},{'system_notice_detail',-10002},
  {'SYSTEM_NOTICE',-10002},{'system_noticeboard',-10100},{'system_new_unknown_family',-10100},
  {'system_notice_warning',-10112},{'system_notice_error',-10113},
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
for i,case in ipairs(categories) do
  assert(all[i].channel==case[2] and all[i].body==hex('native '..case[1]),'system family misclassified: '..case[1])
  assert(all[i].nativeStyle==case[1]:lower(),'native color key lost: '..case[1])
end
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
itemLib.GetStackInfo=function() error('expired event item stack unavailable') end
for _,action in ipairs({'ENUM_TakeItemActionType_Loot','ENUM_TakeItemActionType_Quest','ENUM_TakeItemActionType_Vendor','FUTURE_REASON'}) do
  events.EVENT_AVATAR_ITEM_TAKEN{itemObject=pickup(ITEM_QUALITY_EPIC),actionType=action,count=999}
end
all=records()
assert(#all==4,'pickup source reasons or legitimate identical repeats were suppressed')
local pickupReasons={hex(" \192\180\212\180\163\186\181\244\194\228"),hex(" \192\180\212\180\163\186\200\206\206\241"),hex(" \192\180\212\180\163\186\201\204\200\203"),hex("")}
for index,row in ipairs(all) do
  local expected=index==3 and hex("\196\227\185\186\194\242\193\203\163\186\161\190\206\239\198\183\163\186\189\228\214\184\161\191\161\163") or 'C4E3BBF1B5C3C1CB20A1BECEEFC6B7A3BABDE4D6B8A1BF'..pickupReasons[index]
  assert(row.channel==-10102 and row.who=='' and row.body==expected,'personal pickup action missing or stack count invented')
  assert(row.spans==(index==3 and '11' or '10')..',14,FFFF8000,'..ITEM_QUALITY_EPIC..',1800000000123,123456','personal pickup lost item color/identity/current-session clocks')
  assert(row.capturedAtMs==expectedTime(pickupTime),'pickup event timestamp was invented')
end
assert(all[1].seq~=all[2].seq,'legitimate identical pickup ids conflated')
itemLib.GetStackInfo=stackQuery
do
  local suffix="\161\1934\188\254"
  local queries=0
  itemLib.GetStackInfo=function(id) queries=queries+1;assert(id==ITEM_QUALITY_EPIC);return {count=4} end
  clear();events.EVENT_AVATAR_ITEM_TAKEN{itemObject=pickup(ITEM_QUALITY_EPIC),count=999}
  events.EVENT_AVATAR_ITEM_TAKEN{itemObject=pickup(ITEM_QUALITY_EPIC)}
  local rows=records()
  local base='C4E3BBF1B5C3C1CB20A1BECEEFC6B7A3BABDE4D6B8A1BF'
  assert(#rows==2 and rows[1].body==base..hex(suffix) and rows[2].body==rows[1].body and queries==2,'event item quantity missing, used undocumented p.count, or legal repeats lost')
  assert(rows[1].spans=='10,14,FFFF8000,'..ITEM_QUALITY_EPIC..',1800000000123,123456','quantity changed item span/identity')
  itemLib.GetStackInfo=function() return {count=12} end
  clear();events.EVENT_AVATAR_ITEM_TAKEN{itemObject=pickup(ITEM_QUALITY_EPIC)}
  assert(#records()==1 and records()[1].body==base..hex("\161\19312\188\254"),'12-item pickup quantity lost')
  for _,invalid in ipairs({1,0,-1,1.5,math.huge,-math.huge,9007199254740992,'4',false,0/0}) do
    itemLib.GetStackInfo=function() return {count=invalid} end
    clear();events.EVENT_AVATAR_ITEM_TAKEN{itemObject=pickup(ITEM_QUALITY_EPIC),count=999}
    assert(#records()==1 and records()[1].body==base,'invalid/single count dropped readable item or invented quantity')
  end
  for _,result in ipairs({false,{},'4'}) do
    itemLib.GetStackInfo=function() return result end
    clear();events.EVENT_AVATAR_ITEM_TAKEN{itemObject=pickup(ITEM_QUALITY_EPIC)}
    assert(#records()==1 and records()[1].body==base,'missing stack data dropped item name')
  end
  itemLib.GetStackInfo=function() return {count=9007199254740991} end
  clear();events.EVENT_AVATAR_ITEM_TAKEN{itemObject=pickup(ITEM_QUALITY_EPIC)}
  assert(records()[1].body==base..hex("\161\1939007199254740991\188\254"),'exact item quantity lost precision')
  itemLib.GetStackInfo=function() return {count=12} end
  CBReturnData.notifications={partyLoot=true};clear()
  events.EVENT_AVATAR_ITEM_DROPPED{itemObject=pickup(ITEM_QUALITY_EPIC)}
  events.EVENT_AVATAR_ITEM_TAKEN_BY_GROUPMATE{itemObject=pickup(ITEM_QUALITY_EPIC)}
  rows=records();assert(#rows==2 and rows[1].body:find(hex("\161\19312\188\254"),1,true) and rows[2].body:find(hex("\161\19312\188\254"),1,true),'personal loss/group pickup quantity lost')
  local disabledQueries=0
  itemLib.GetStackInfo=function() disabledQueries=disabledQueries+1;return {count=12} end
  clear();CBReturnData.notifications=nil
  events.EVENT_AVATAR_ITEM_TAKEN_BY_GROUPMATE{itemObject=pickup(ITEM_QUALITY_EPIC)}
  assert(#records()==0 and disabledQueries==0 and count('CAPTURE_ERROR')==0,'disabled party pickup queried item quantity')
  CBReturnData.capture=false
  events.EVENT_AVATAR_ITEM_TAKEN{itemObject=pickup(ITEM_QUALITY_EPIC)}
  events.EVENT_AVATAR_ITEM_DROPPED{itemObject=pickup(ITEM_QUALITY_EPIC)}
  assert(#records()==0 and disabledQueries==0 and count('CAPTURE_ERROR')==0,'paused item capture queried quantity')
  CBReturnData.capture=true;clear();itemLib.GetStackInfo=stackQuery
end
clear()
events.EVENT_AVATAR_ITEM_TAKEN{itemObject=pickup(1001)}
events.EVENT_AVATAR_ITEM_TAKEN{itemObject=pickup(1002)}
all=records()
assert(#all==2 and all[1].spans=='10,14,00000000,1001,1800000000123,123456'
  and all[2].spans=='10,14,00000000,1002,1800000000123,123456','pickup guessed identity from duplicate names')
-- Native item actions must describe use/sale/discard, not generic losses.
do
  local actions={
    {"Spell","\196\227\202\185\211\195\193\203\163\186"},
    {"Vendor","\196\227\179\246\202\219\193\203\163\186"},
    {"Drop","\196\227\182\170\198\250\193\203\163\186"},
    {"SelfAnnihilation","\206\239\198\183\210\209\181\189\198\218\163\186"},
    {"QuestAbandon","\183\197\198\250\200\206\206\241\163\172\210\198\179\253\193\203\163\186"},
  }
  local stack=itemLib.GetStackInfo
  itemLib.GetStackInfo=function() return {count=4} end
  for _,sample in ipairs(actions) do
    clear();events.EVENT_AVATAR_ITEM_DROPPED{itemObject=pickup(ITEM_QUALITY_EPIC),actionType='ENUM_TakeItemActionType_'..sample[1]}
    local rows=records();local label="\161\190\206\239\198\183\163\186\189\228\214\184\161\191"
    assert(#rows==1 and rows[1].body==hex(sample[2]..label.."\161\1934\188\254\161\163"),'item action wording differs: '..sample[1])
    assert(rows[1].spans==tostring(#sample[2]+1)..',14,FFFF8000,'..ITEM_QUALITY_EPIC..',1800000000123,123456','action prefix moved item identity/color: '..sample[1])
    assert(rows[1].nativeStyle=='system_items_avatar','item action changed native category')
  end
  clear();events.EVENT_AVATAR_ITEM_TAKEN{itemObject=pickup(ITEM_QUALITY_EPIC),actionType='ENUM_TakeItemActionType_Spell'}
  assert(records()[1].body:find(hex("\196\227\187\241\181\195\193\203 "),1,true)==1,'Spell acquisition was mistaken for item use')
  for _,reason in ipairs({'FUTURE_REASON','Spell','ENUM_TakeItemActionType_Spell|junk'}) do
    clear();events.EVENT_AVATAR_ITEM_DROPPED{itemObject=pickup(ITEM_QUALITY_EPIC),actionType=reason}
    assert(records()[1].body:find(hex("\196\227\202\167\200\165\193\203 "),1,true)==1,'unknown item action guessed a use/sale')
  end
  itemLib.GetStackInfo=stack
  print("PASS: direction-specific item use, purchase/sale, discard, expiry and quest abandonment; quantity, quality and identity retained, unknown actions do not guess")
end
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
do
  -- The signed event delta stays authoritative. Snapshot the exact event ID's
  -- current value once; do not invent a balance from payload/name/previous delta.
  local oldGetter=avatar.GetCurrencyValue
  local queried={}
  local current=781165
  local myrrh=currency({name='Myrrh',value=999999,hideMaxValue=true,storage=ENUM_CURRENCY_STORAGE_AVATAR})
  local soul=currency({name='Soul token',hideMaxValue=true,storage=ENUM_CURRENCY_STORAGE_SOUL})
  local suffix="\163\172\207\214\211\208\202\253\193\191\206\170"
  local stop="\161\163"
  local prefix='BBF5B1D2B1E4B6AFA3BA'
  avatar.GetCurrencyValue=function(id)
    assert(id==myrrh or id==soul,'balance lookup changed the exact event CurrencyId')
    queried[#queried+1]=id
    return {value=current,maxValue=9999999}
  end
  clear();events.EVENT_CURRENCY_VALUE_CHANGED{id=myrrh,delta=-185830,value=123,remaining=456}
  local rows=records()
  assert(#rows==1 and rows[1].body==prefix..hex('Myrrh -185830'..suffix..'781165'..stop),'screenshot spending lost the actual remaining amount')
  assert(rows[1].nativeStyle=='system_notice' and rows[1].spans==nil and rows[1].who=='','balance text changed native currency metadata')
  current=0;events.EVENT_CURRENCY_VALUE_CHANGED{id=myrrh,delta=-781165}
  current=9007199254740991;events.EVENT_CURRENCY_VALUE_CHANGED{id=soul,delta=20}
  rows=records()
  assert(#rows==3 and rows[2].body==prefix..hex('Myrrh -781165'..suffix..'0'..stop)
    and rows[3].body==prefix..hex('Soul token +20'..suffix..'9007199254740991'..stop),'zero/max-safe/soul balance was omitted or rounded')
  assert(queried[1]==myrrh and queried[2]==myrrh and queried[3]==soul and #queried==3,'currency balance not queried exactly once per accepted event')
  CBReturnCaptureTick();flush()
  assert(#queried==3 and records()[1].body==rows[1].body,'timer refreshed or rewrote a historical balance')
  current=100;clear()
  events.EVENT_CURRENCY_VALUE_CHANGED{id=myrrh,delta=20}
  events.EVENT_CURRENCY_VALUE_CHANGED{id=myrrh,delta=20}
  assert(#records()==2 and records()[1].body==records()[2].body,'same-source repeated currency messages suppressed')
  local before=#queried
  for _,p in ipairs({{id=myrrh,delta=0},{id=myrrh,delta='20'},{id=myrrh,delta=0.5},
      {id=myrrh,delta=20,isVisible=false},{id=currency({name='Coupon',isCoupon=true}),delta=1},
      {id=currency({name='Guild',storage=ENUM_CURRENCY_STORAGE_GUILD}),delta=1},
      {id=currency({name=''}),delta=1},{delta=1}}) do events.EVENT_CURRENCY_VALUE_CHANGED(p) end
  assert(#queried==before,'filtered/invalid currency event read a balance')
  clear();CBReturnData.capture=false
  events.EVENT_CURRENCY_VALUE_CHANGED{id=myrrh,delta=-10}
  assert(#queried==before and #records()==0 and count('SEEN2')==1,'paused capture queried/exposed a balance')
  CBReturnData.capture=true
  -- Missing/failed/malformed getters keep the useful delta and never fake zero.
  local function fallback(getter)
    avatar.GetCurrencyValue=getter
    clear();events.EVENT_CURRENCY_VALUE_CHANGED{id=myrrh,delta=-10,value=777,remaining=888}
    assert(#records()==1 and records()[1].body==prefix..hex('Myrrh -10') and count('CAPTURE_ERROR')==0,'unavailable balance lost delta or invented a total')
  end
  fallback(nil);fallback(false)
  fallback(function() error('replication not ready') end)
  fallback(function() return nil end)
  for _,answer in ipairs({false,42,'42',{}, {value=-1},{value=0.5},{value='781165'},
      {value=false},{value=math.huge},{value=-math.huge},{value=0/0},{value=9007199254740992}}) do
    fallback(function() return answer end)
  end
  -- A personal runtime limit can differ from the resource definition. Zero
  -- remains a valid limit. Hidden/missing/invalid limits never become a cap.
  local cappedInfo={name='Capped',maxValue=999999,storage=ENUM_CURRENCY_STORAGE_AVATAR}
  local capped=currency(cappedInfo)
  local live={value=7,maxValue=100}
  local limit="\163\172\201\207\207\222\206\170"
  avatar.GetCurrencyValue=function(id) assert(id==capped);return live end
  local function checkLimit(expected)
    clear();events.EVENT_CURRENCY_VALUE_CHANGED{id=capped,delta=-3,maxValue=777}
    local row=records()[1]
    assert(#records()==1 and row.body==prefix..hex('Capped -3'..suffix..'7'..expected..stop),'live/hidden/max-safe currency cap incorrect')
    assert(row.nativeStyle=='system_notice' and row.nativeClass==nil,'currency loss invented a red override')
  end
  checkLimit(limit..'100')
  live.maxValue=0;checkLimit(limit..'0')
  live.maxValue=9007199254740991;checkLimit(limit..'9007199254740991')
  cappedInfo.hideMaxValue=true;checkLimit('')
  cappedInfo.hideMaxValue=false;live.maxValue=nil;checkLimit('')
  for _,bad in ipairs({false,-1,0.5,'100',math.huge,9007199254740992,0/0}) do live.maxValue=bad;checkLimit('') end
  cappedInfo.sysVisualizeMode='ENUM_VisualizeMode_Custom';live.maxValue=100;checkLimit(limit..'100')
  avatar.GetCurrencyValue=oldGetter
  print('PASS: event-specific currency balances, exact zero/max-safe values, signed deltas, screenshot spending, one-time snapshots, excluded/paused privacy and unavailable-API fallback')
end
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
assert(count('SEEN2')==3 and count('CHAT6')==0 and count('CAPTURE_ERROR')==0 and currencyQueries==oldCurrencyQueries,'paused new source queried or exposed content')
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
 {text='<html>Unknown <r name="amount"/>.</html>',values={[0]={name='amount',int=123,viewType=998877}}},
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
assert(count('CHAT6')==0 and count('CAPTURE_ERROR')>=1,'oversized input silently truncated/dropped')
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

-- CHAT6 identity is explicit, bounded and survives plain/rich pairing exactly once.
CHAT_TYPE_WHISPER=803
local observed={}
CBReturnCaptureObserver=function(row) observed[#observed+1]=row end
clear()
events.EVENT_CHAT_MESSAGE{sender='Mine',msg='identity-out',chatType=CHAT_TYPE_WHISPER,isEcho=true,recipient='Peer',shard='ShardA',senderUniqueId='char:abc',recipientUniqueId=12345}
events.EVENT_CHAT_MESSAGE_WITH_OBJECTS{sender='Mine',chatType=CHAT_TYPE_WHISPER,isEcho=true,recipient='Peer',shard='ShardA',senderUniqueId='char:abc',recipientUniqueId=12345,messages={[0]={text='identity-out'}}}
flush();all=records()
assert(#all==1 and all[1].direction=='out' and all[1].kind=='whisper' and all[1].recipient==hex('Peer') and all[1].shard=='','outgoing private echo reused sender shard or lost identity/direction')
assert(all[1].senderUnique==hex('char:abc') and all[1].recipientUnique==hex('12345'),'bounded scalar identity lost')
assert(#observed==1 and observed[1].id==all[1].session..':'..all[1].seq and observed[1].body=='identity-out','observer duplicate or mismatched stable ID')
clear()
local opaque=setmetatable({},{__tostring=function() error('opaque identity converted to an address') end})
events.EVENT_CHAT_MESSAGE_WITH_OBJECTS{sender='Peer',chatType=CHAT_TYPE_WHISPER,shard='ShardB',senderUniqueId=opaque,recipientUniqueId='bad|id',messages={[0]={text='identity-in'}}}
flush();all=records();assert(#all==1 and all[1].direction=='in' and all[1].kind=='whisper' and all[1].senderUnique=='' and all[1].recipientUnique=='' and all[1].shard==hex('ShardB'),'opaque/invalid ID leaked or incoming sender shard/direction lost')
clear()
events.EVENT_CHAT_MESSAGE{sender='Mine',msg='metadata-bound',chatType=2,isEcho=true,recipient=string.rep('A',239)..string.char(0xD6,0xD0)..'TAIL',shard=string.rep('B',250),senderUniqueId=string.rep('C',129)}
flush();all=records();assert(#all==1 and all[1].recipient==hex(string.rep('A',239)) and all[1].shard==hex(string.rep('B',240)) and all[1].senderUnique=='','identity boundary split CP936 or exceeded bounds')
-- Official shard is the sender's server, not the recipient's server. Only a
-- valid live recipient ObjectId confirmed as a player may resolve a whisper peer.
local savedUnit=unit
local peerQueries,playerQueries=0,0
local function outgoingPeer(p,expected)
  clear()
  p.sender='Mine';p.msg='peer-shard';p.chatType=CHAT_TYPE_WHISPER;p.isEcho=true
  p.recipient='Peer';p.shard='SenderShardA'
  events.EVENT_CHAT_MESSAGE(p);flush()
  local rows=records()
  assert(#rows==1 and rows[1].direction=='out' and rows[1].shard==hex(expected),
    'outgoing whisper peer shard guessed, lost or replaced by sender shard')
  assert(count('CAPTURE_ERROR')==0,'unavailable peer shard lost readable chat')
end
unit={IsPlayer=function() playerQueries=playerQueries+1;error('invalid ObjectId reached unit API') end,
  GetPlayerShardName=function() peerQueries=peerQueries+1;error('invalid ObjectId reached shard API') end}
outgoingPeer({},'')
for _,id in ipairs({false,-1,0,1.5,math.huge,9007199254740992,'4242',opaque,{}}) do outgoingPeer({recipientId=id,recipientUniqueId=4242},'') end
assert(playerQueries==0 and peerQueries==0,'missing/unsafe/opaque recipient ID queried live identity')
local function playerKnown(id) playerQueries=playerQueries+1;assert(id==4242);return true end
local function peerKnown(id) peerQueries=peerQueries+1;assert(id==4242);return 'TargetShardB' end
unit={IsPlayer=playerKnown,GetPlayerShardName=peerKnown}
for _,richFirst in ipairs({false,true}) do
  clear()
  local function plainEcho() events.EVENT_CHAT_MESSAGE{sender='Mine',msg='paired-peer-shard',chatType=CHAT_TYPE_WHISPER,isEcho=true,recipient='Peer',shard='SenderShardA'} end
  local function richEcho() events.EVENT_CHAT_MESSAGE_WITH_OBJECTS{sender='Mine',chatType=CHAT_TYPE_WHISPER,isEcho=true,recipient='Peer',recipientId=4242,recipientUniqueId=opaque,shard='SenderShardA',messages={[0]={text='paired-peer-shard'}}} end
  if richFirst then richEcho();plainEcho() else plainEcho();richEcho() end
  flush();local rows=records()
  assert(#rows==1 and rows[1].shard==hex('TargetShardB') and rows[1].recipientUnique=='','rich recipient shard or source pairing lost; opaque UniqueId used')
end
assert(peerQueries==2 and playerQueries==2,'valid rich recipient did not use the exact official ObjectId')
unit=nil;outgoingPeer({recipientId=4242},'')
unit={};outgoingPeer({recipientId=4242},'')
unit={GetPlayerShardName=peerKnown};outgoingPeer({recipientId=4242},'')
unit={IsPlayer=playerKnown};outgoingPeer({recipientId=4242},'')
local beforePeerQueries=peerQueries
for _,answer in ipairs({false,'true',1}) do
  unit={IsPlayer=function() return answer end,GetPlayerShardName=peerKnown};outgoingPeer({recipientId=4242},'')
end
unit={IsPlayer=function() return nil end,GetPlayerShardName=peerKnown};outgoingPeer({recipientId=4242},'')
unit={IsPlayer=function() error('stale player ID') end,GetPlayerShardName=peerKnown};outgoingPeer({recipientId=4242},'')
assert(peerQueries==beforePeerQueries,'unconfirmed/nonplayer/failed recipient queried shard')
for _,answer in ipairs({false,12345,{},''}) do
  unit={IsPlayer=playerKnown,GetPlayerShardName=function() return answer end};outgoingPeer({recipientId=4242},'')
end
unit={IsPlayer=playerKnown,GetPlayerShardName=function() return nil end};outgoingPeer({recipientId=4242},'')
unit={IsPlayer=playerKnown,GetPlayerShardName=function() error('unreplicated recipient') end};outgoingPeer({recipientId=4242},'')
unit={IsPlayer=playerKnown,GetPlayerShardName=function() return string.rep('B',239)..string.char(0xD6,0xD0)..'TAIL' end}
outgoingPeer({recipientId=4242},string.rep('B',239))
-- Public echoes still carry their documented sender shard and never query a peer.
unit={IsPlayer=function() error('public echo queried recipient') end,GetPlayerShardName=function() error('public echo queried peer shard') end}
clear();events.EVENT_CHAT_MESSAGE{sender='Mine',msg='public-sender-shard',chatType=2,isEcho=true,shard='SenderShardA',recipientId=4242};flush()
assert(#records()==1 and records()[1].shard==hex('SenderShardA') and count('CAPTURE_ERROR')==0,'ordinary player echo sender shard changed')
unit=savedUnit
local beforeObserved=#observed
CBReturnData.capture=false;clear();plain('PRIVATE_OBSERVER');flush()
assert(#observed==beforeObserved and count('SEEN2')==1,'paused capture called observer')
CBReturnData.capture=true;CBReturnCaptureObserver=nil
-- Only confirmed own player echoes may fill a missing sender from public identity.
do
  local oldId,oldName=avatar.GetId,object.GetName;local calls=0
  avatar.GetId=function() return 424242 end
  object.GetName=function(id) calls=calls+1;assert(id==424242);return 'SelfFixture' end
  clear();events.EVENT_CHAT_MESSAGE{msg='empty-self-public',sender='',chatType=2,isEcho=true};flush()
  assert(#records()==1 and records()[1].who==hex('SelfFixture') and records()[1].direction=='out','own public echo sender stayed empty')
  clear();events.EVENT_CHAT_MESSAGE{msg='empty-self-private',sender='',chatType=CHAT_TYPE_WHISPER,isEcho=true,recipient='OtherFixture'};flush()
  assert(#records()==1 and records()[1].who==hex('SelfFixture') and records()[1].recipient==hex('OtherFixture'),'own private sender became recipient')
  local before=calls
  clear();events.EVENT_CHAT_MESSAGE{msg='unnamed-incoming',sender='',chatType=2,isEcho=false};flush()
  events.EVENT_CHAT_MESSAGE{msg='named-echo',sender='ConfirmedSender',chatType=2,isEcho=true};flush()
  assert(#records()==2 and records()[1].who=='' and records()[2].who==hex('ConfirmedSender') and calls==before,'incoming/named echo identity was overwritten')
  avatar.GetId=function() error('unavailable during login') end
  clear();events.EVENT_CHAT_MESSAGE{msg='identity-unavailable',sender='',chatType=2,isEcho=true};flush()
  assert(#records()==1 and records()[1].who=='','unavailable identity getter lost chat')
  avatar.GetId,object.GetName=oldId,oldName
end
-- Native money is copper-based (10000 copper = 1 gold, 100 copper = 1 silver).
-- Show denominations in live deltas and template values; no balance query.
local moneyWords={prefix="\199\174\177\210\177\228\182\175\163\186",
  gold="\189\240\177\210",silver="\210\248\177\210",copper="\205\173\177\210",separator="\163\172",join="\186\205\032",
  apprentice="\180\211\209\167\205\189\180\166\187\241\181\195\163\186",stop="\161\163"}
clear()
events.EVENT_AVATAR_MONEY_TAKEN{money=123,actionType='ENUM_TakeItemActionType_Loot'}
events.EVENT_AVATAR_MONEY_DROPPED{money=9,actionType='ENUM_TakeItemActionType_Vendor'}
events.EVENT_AVATAR_MONEY_TAKEN{money=123,actionType='ENUM_TakeItemActionType_Loot'}
all=records();assert(#all==3 and all[1].channel==-10101 and all[1].body:find(hex('+1 '..moneyWords.silver..moneyWords.join..'23 '..moneyWords.copper),1,true) and all[2].body:find(hex('-9 '..moneyWords.copper),1,true) and all[1].body==all[3].body,'money denomination, direction or same-source repetition lost')
for _,row in ipairs(all) do assert(row.nativeStyle=='system_money_avatar','personal money native style lost') end
for _,amount in ipairs({-1,0,0.5,'100',false,math.huge,-math.huge,9007199254740992,0/0}) do events.EVENT_AVATAR_MONEY_TAKEN{money=amount} end
assert(#records()==3,'invalid monetary value emitted')
do
  -- Distinct unit boundaries, zero components and max-safe integer: the final
  -- copper must survive even where intermediate floating operations can round.
  local cases={
    {1,'1 '..moneyWords.copper},{99,'99 '..moneyWords.copper},
    {100,'1 '..moneyWords.silver},{101,'1 '..moneyWords.silver..moneyWords.join..'1 '..moneyWords.copper},
    {9999,'99 '..moneyWords.silver..moneyWords.join..'99 '..moneyWords.copper},
    {10000,'1 '..moneyWords.gold},{10001,'1 '..moneyWords.gold..moneyWords.join..'1 '..moneyWords.copper},
    {10100,'1 '..moneyWords.gold..moneyWords.join..'1 '..moneyWords.silver},
    {10101,'1 '..moneyWords.gold..moneyWords.separator..'1 '..moneyWords.silver..moneyWords.join..'1 '..moneyWords.copper},
    {31897680,'3189 '..moneyWords.gold..moneyWords.separator..'76 '..moneyWords.silver..moneyWords.join..'80 '..moneyWords.copper},
    {41572740,'4157 '..moneyWords.gold..moneyWords.separator..'27 '..moneyWords.silver..moneyWords.join..'40 '..moneyWords.copper},
    {9007199254740991,'900719925474 '..moneyWords.gold..moneyWords.separator..'9 '..moneyWords.silver..moneyWords.join..'91 '..moneyWords.copper},
  }
  for _,sample in ipairs(cases) do
    clear();events.EVENT_AVATAR_MONEY_TAKEN{money=sample[1]}
    events.EVENT_AVATAR_MONEY_DROPPED{money=sample[1]}
    local rows=records()
    assert(#rows==2 and rows[1].body==hex(moneyWords.prefix..'+'..sample[2]) and rows[2].body==hex(moneyWords.prefix..'-'..sample[2]),'exact denomination boundary or direction failed: '..string.format('%.0f',sample[1]))
    assert(rows[1].nativeStyle=='system_money_avatar' and rows[2].nativeStyle=='system_money_avatar','money formatting lost native style')
  end
  -- This exact incoming Mentor wording is confirmed by the user's native UI.
  clear();events.EVENT_AVATAR_MONEY_TAKEN{money=31897680,actionType='ENUM_TakeItemActionType_Mentor'}
  events.EVENT_AVATAR_MONEY_TAKEN{money=31897680,actionType='ENUM_TakeItemActionType_Mentor'}
  local rows=records()
  assert(#rows==2 and rows[1].body==hex(moneyWords.apprentice..'3189 '..moneyWords.gold..moneyWords.separator..'76 '..moneyWords.silver..moneyWords.join..'80 '..moneyWords.copper..moneyWords.stop) and rows[2].body==rows[1].body,'apprentice income wording, amount or true repetition incorrect')
  for _,reason in ipairs({'ENUM_TakeItemActionType_Future','Mentor','ENUM_TakeItemActionType_Mentor|bad'}) do
    clear();events.EVENT_AVATAR_MONEY_TAKEN{money=1,actionType=reason}
    assert(#records()==1 and records()[1].body==hex(moneyWords.prefix..'+1 '..moneyWords.copper),'unknown money reason invented apprentice/source wording')
  end
end
VAL_OBJ_TYPE_ITEM=419;VAL_OBJ_TYPE_MEDAL=619
mission={GetWorldTimeMs=function() return 1800000000123 end,GetPlayTimeMs=function() return 123456 end}
clear()
events.EVENT_AVATAR_ITEM_DROPPED{itemObject=linkedObject(1002),actionType='ENUM_TakeItemActionType_Vendor'}
all=records();assert(#all==1 and all[1].channel==-10102 and all[1].body:find(hex("\196\227\179\246\202\219\193\203\163\186"),1,true)==1 and all[1].spans=='11,14,00000000,1002,1800000000123,123456','item sale direction or identity lost')
assert(all[1].nativeStyle=='system_items_avatar','item loss native style lost')
-- Optional sources are disabled before reading event fields/resources.
CBReturnData.notifications=nil
local forbidden=setmetatable({},{__index=function() error('disabled optional notification inspected') end})
for _,name in ipairs({'EVENT_AVATAR_ITEM_TAKEN_BY_GROUPMATE','EVENT_AVATAR_MONEY_TAKEN_BY_GROUPMATE','EVENT_QUEST_OBJECTIVE_UPDATED','EVENT_QUEST_TIMER_UPDATED','EVENT_MEMBER_MEDAL_FINISHED','EVENT_AVATAR_FRIEND_ONLINE_CHANGED','EVENT_AVATAR_FRIEND_ADDED','EVENT_AVATAR_FRIEND_REMOVED','EVENT_GUILD_MEMBER_ONLINE_STATUS_CHANGED','EVENT_GUILD_MEMBER_ADDED','EVENT_GUILD_MEMBER_KICKED','EVENT_GROUP_MEMBER_ADDED','EVENT_GROUP_MEMBER_REMOVED','EVENT_REPUTATION_LEVEL_CHANGED'}) do events[name](forbidden) end
assert(#records()==1 and count('CAPTURE_ERROR')==0,'disabled opt-in source inspected or emitted')
CBReturnData.notifications={social=true,progress=true,partyLoot=true}
clear()
events.EVENT_AVATAR_ITEM_TAKEN_BY_GROUPMATE{itemObject=linkedObject(1003)}
events.EVENT_AVATAR_MONEY_TAKEN_BY_GROUPMATE{money=21}
all=records();assert(#all==2 and all[1].who~='' and all[2].body:find(hex('+21 '..moneyWords.copper),1,true),'party loot could not fall back when playerId nil')
assert(all[1].nativeStyle=='system_items_groupmate' and all[2].nativeStyle=='system_money_groupmate','party item/money native styles conflated')
-- Task ready is reversible; completion means server-confirmed hand-in.
local newQuest={}
avatar.GetQuestInfo=function(id) assert(id==newQuest);return {name={ToWString=function() return 'New task' end}} end
QUEST_READY_TO_RETURN=817;QUEST_IN_PROGRESS=712
local questCurrent=QUEST_READY_TO_RETURN
avatar.GetQuestProgress=function(id) assert(id==newQuest);return {state=questCurrent} end
clear()
events.EVENT_QUEST_READY_TO_RETURN_CHANGED{questId=newQuest}
questCurrent=QUEST_IN_PROGRESS;events.EVENT_QUEST_READY_TO_RETURN_CHANGED{questId=newQuest}
events.EVENT_QUEST_COMPLETED{questId=newQuest}
events.EVENT_QUEST_FAILED{questId=newQuest}
events.EVENT_QUEST_DISCARDED{name='Discarded task'}
events.EVENT_QUEST_ABANDONED{name='Removed by server'}
all=records();assert(#all==6 and all[1].body:find('C8CECEF1BFC9BDBBB8B6A3BA',1,true)==1 and all[2].body:find('C8CECEF1C9D0CEB4B4EFB1EAA3BA',1,true)==1 and all[3].body:find('C8CECEF1D2D1BDBBB8B6A3BA',1,true)==1,'quest lifecycle conflated ready and submitted')
assert(all[5].body~=all[6].body,'player-discarded and server-abandoned tasks conflated')
assert(all[1].nativeStyle==nil and all[2].nativeStyle==nil,'unconfirmed quest-ready event invented native style')
assert(all[3].nativeStyle=='system_quests_notice','quest completion native style lost')
for i=4,6 do assert(all[i].nativeStyle=='system_quests_warning','quest warning native style lost') end
local objectiveInfo={name='Find things',progress=3,required=10,showCounterValue=true,isInternal=false}
avatar.GetQuestObjectiveInfo=function(id) assert(id==818);return objectiveInfo end
clear();events.EVENT_QUEST_OBJECTIVE_UPDATED{questId=newQuest,objectiveId=818}
events.EVENT_QUEST_OBJECTIVE_UPDATED{questId=newQuest,objectiveId=818}
all=records();assert(#all==1 and all[1].body:find(hex('3/10'),1,true),'quest progress absent or repeated identical progress spammed')
objectiveInfo.progress=10;events.EVENT_QUEST_OBJECTIVE_UPDATED{questId=newQuest,objectiveId=818}
assert(#records()==1,'progress did not coalesce its rapid update')
if mode~='timer' then milliseconds=milliseconds+2000 end
CBReturnCaptureTick();CBReturnCaptureTick()
all=records();assert(#all==2 and all[2].body:find(hex('10/10'),1,true),'rapid final progress never flushed')
objectiveInfo.isInternal=true;events.EVENT_QUEST_OBJECTIVE_UPDATED{questId=newQuest,objectiveId=818}
assert(#records()==2,'internal task counter exposed')
events.EVENT_QUEST_TIMER_UPDATED{questId=newQuest,timeLeftMs=10001,durationMs=12000}
all=records();assert(#all==3 and all[3].body:find(hex('11'),1,true),'task timer milliseconds not converted to remaining seconds')
-- Achievements carry medal kind 2 rather than clickable item identities.
medalsLib={GetMedalInfo=function(id) assert(id==7001);return {name='Real medal',description='Details'} end}
clear();events.EVENT_AVATAR_MEDAL_FINISHED{id=7001}
all=records();assert(#all==1 and all[1].spans:match(',7001,1800000000123,123456,2$'),'achievement event lost typed ID')
clear();events.EVENT_CHAT_MESSAGE_WITH_OBJECTS{sender='MedalPeer',chatType=5,messages={[0]={medal=linkedObject(7001,VAL_OBJ_TYPE_MEDAL)}}}
flush();all=records();assert(#all==1 and all[1].spans:match(',7001,1800000000123,123456,2$'),'linked achievement lost typed ID')
clear();events.EVENT_MEMBER_MEDAL_FINISHED{id=7001,avatarName='Mate'}
assert(#records()==1 and records()[1].who==hex('Mate'),'party achievement attribution lost')
-- Social state notifications only query documented getters. Loaded-list false
-- never becomes an online notification; MEMBER_REMOVED is not a quit event.
social=social or {};social.IsFriendListLoaded=function() return false end
clear();events.EVENT_AVATAR_FRIEND_ONLINE_CHANGED{name='Friend',isOnline=true}
assert(#records()==0,'unloaded friend list generated initial online spam')
social.IsFriendListLoaded=function() return true end
events.EVENT_AVATAR_FRIEND_ONLINE_CHANGED{name='Friend',isOnline=true}
events.EVENT_AVATAR_FRIEND_ONLINE_CHANGED{name='Friend',isOnline=false}
events.EVENT_AVATAR_FRIEND_ADDED{name='NewFriend'}
events.EVENT_AVATAR_FRIEND_REMOVED{name='OldFriend'}
guild={GetMemberInfo=function(id) assert(id==820);return {onlineStatus='ENUM_AvatarOnlineStatus_OnAlt'} end}
events.EVENT_GUILD_MEMBER_ONLINE_STATUS_CHANGED{id=820,name='Guildie'}
events.EVENT_GUILD_MEMBER_ADDED{name='NewGuildie'}
events.EVENT_GUILD_MEMBER_KICKED{kicked='FormerGuildie',kicker='Officer'}
events.EVENT_GROUP_MEMBER_ADDED{name='PartyMate'}
events.EVENT_GROUP_MEMBER_REMOVED{name='PartyMate'}
assert(#records()==9 and events.EVENT_GUILD_MEMBER_REMOVED==nil,'social coverage missing or list refresh mistaken for quitting guild')
all=records()
for i=1,4 do assert(all[i].nativeStyle=='system_friends','friend native style lost') end
assert(all[5].nativeStyle=='system_guild_notice' and all[6].nativeStyle==nil and all[7].nativeStyle=='system_guild_notice','guild style guessed or lost')
assert(all[8].nativeStyle=='system_party_notice' and all[9].nativeStyle=='system_party_notice','party native style lost')
-- Friend metadata remains optional; losing a getter never drops the notice.
do
  local friendQueries=0
  social.GetFriendInfo=function(id) assert(id==991);friendQueries=friendQueries+1;return {isBestFriend=true} end
  clear();events.EVENT_AVATAR_FRIEND_ONLINE_CHANGED{id=991,name='CloseFriend',isOnline=true,sysStatus='ENUM_AvatarOnlineStatus_Shadow'}
  assert(#records()==1 and records()[1].body==hex("\214\191\211\209\201\207\207\223\163\186CloseFriend\163\168\210\198\182\175\182\203\163\169"),'best-friend/mobile label missing')
  social.GetFriendInfo=function() error('friend info not ready') end
  events.EVENT_AVATAR_FRIEND_ONLINE_CHANGED{id=991,name='CloseFriend',isOnline=false,sysStatus='ENUM_AvatarOnlineStatus_Offline'}
  assert(#records()==2 and records()[2].body==hex("\186\195\211\209\207\194\207\223\163\186CloseFriend"),'missing friend info dropped notice')
  CBReturnData.notifications=nil
  social.GetFriendInfo=function() friendQueries=friendQueries+1;return {} end
  events.EVENT_AVATAR_FRIEND_ONLINE_CHANGED{id=991,name='CloseFriend',isOnline=true}
  assert(#records()==2 and friendQueries==1,'disabled social notices queried friend metadata')
  CBReturnData.notifications={social=true,progress=true,partyLoot=true};social.GetFriendInfo=nil
  clear();events.EVENT_GUILD_MEMBER_KICKED{kicked='Leaving',kicker='Leaving'}
  events.EVENT_GUILD_MEMBER_KICKED{kicked='Removed',kicker='Officer'}
  events.EVENT_GUILD_MEMBER_KICKED{kicked='UnknownCause'}
  assert(#records()==3 and records()[1].body==hex("Leaving\192\235\191\170\193\203\185\171\187\225\161\163") and records()[2].body==hex("Removed\177\187Officer\210\198\179\246\185\171\187\225\161\163") and records()[3].body==hex("UnknownCause\210\209\192\235\191\170\185\171\187\225\161\163"),'guild departure cause/actor conflated')
end
-- Factions remain opt-in; actual XP/destiny rewards are basic official events.
local faction={GetInfo=function() return {name='Faction'} end}
clear();events.EVENT_AVATAR_PROGRESS_GAINED{sysType='ENUM_DevelopmentTrack_Reputation',factionId=faction,total=-7,bonus=-2,value=193}
events.EVENT_REPUTATION_LEVEL_CHANGED{factionId=faction}
events.EVENT_AVATAR_PROGRESS_GAINED{sysType='ENUM_DevelopmentTrack_Reputation',factionId={GetInfo=function() return {name='Hidden',hideNotification=true} end},total=4,value=10}
all=records();assert(#all==2 and all[1].body:find(hex('-7'),1,true),'reputation reward policy changed')
assert(all[1].nativeStyle=='system_progress_reputation' and all[1].nativeClass=='LogColorLightRed' and all[2].nativeStyle=='system_notice','reputation native filter/class lost')
assert(all[1].body:find(hex("\198\228\214\208\186\236\192\2512\181\227\161\163"),1,true) and all[1].body:find(hex("\181\177\199\176\201\249\205\251\206\170193\181\227\161\163"),1,true),'reputation bonus or current total omitted')
assert(events.EVENT_REPUTATION_VALUE_CHANGED==nil,'state event can duplicate native reputation rewards')
clear();CBReturnData.notifications=nil
events.EVENT_AVATAR_PROGRESS_GAINED{sysType='ENUM_DevelopmentTrack_Reputation',factionId=setmetatable({},{__index=function() error('disabled faction inspected') end}),total=4,value=10}
assert(#records()==0 and count('CAPTURE_ERROR')==0,'disabled reputation reward queried faction')
CBReturnData.notifications={progress=true}
events.EVENT_AVATAR_PROGRESS_GAINED{sysType='ENUM_DevelopmentTrack_Reputation',factionId=faction,total=4,bonus=0,value=-1}
assert(#records()==1 and records()[1].nativeClass==nil and records()[1].body:find(hex("\181\177\199\176\201\249\205\251\206\170-1\181\227\161\163"),1,true),'signed current reputation value lost')
assert(events.EVENT_AVATAR_EXPERIENCE_CHANGED==nil,'state initialization must not masquerade as earned XP')
ENUM_DevelopmentTrack_Experience=7241
CBReturnData.notifications=nil
clear();events.EVENT_AVATAR_PROGRESS_GAINED{sysType='ENUM_DevelopmentTrack_Experience',total=620,bonus=10,level=10,value=785000}
events.EVENT_AVATAR_DESTINY_POINTS_CHANGED{total=620,bonus=20}
all=records();assert(#all==2,'default reward capture missed first XP or destiny gain')
assert(all[1].body:find(hex('620'),1,true) and not all[1].body:find(hex('630'),1,true),'XP bonus added twice')
assert(all[1].nativeStyle=='system_progress_experience' and all[2].nativeStyle=='system_progress_destiny','reward native styles lost')
CBReturnData.notifications={social=true,progress=true,partyLoot=true}
do
  local savedExp,savedDestiny,savedFormat=avatar.GetExpToLevel,avatar.GetDestinyPoints,common.FormatInt
  local boundary=1000000
  local lookupCount,formatted=0,{}
  avatar.GetExpToLevel=function(level) assert(level==11 or level==12);lookupCount=lookupCount+1;return boundary end
  avatar.GetDestinyPoints=function() lookupCount=lookupCount+1;return {total=113000000,bonus=100} end
  common.FormatInt=function(value,format)
    if format=='%d' then return string.format('%.0f',value) end
    assert(format=='%dK5');formatted[#formatted+1]=value;return 'N'..string.format('%.0f',value)
  end
  CBReturnData.notifications={progress=false};clear()
  events.EVENT_AVATAR_PROGRESS_GAINED{sysType='ENUM_DevelopmentTrack_Experience',total=620,bonus=99,level=10,value=785000}
  boundary=2000000
  events.EVENT_AVATAR_PROGRESS_GAINED{sysType='ENUM_DevelopmentTrack_Experience',total=7620,level=11,value=1000001}
  events.EVENT_AVATAR_DESTINY_POINTS_CHANGED{total=620,bonus=99,current=999}
  local rows=records()
  assert(#rows==3 and rows[1].body==hex("\196\227\187\241\181\195\193\203620\181\227\190\173\209\233\161\163\198\228\214\208\186\236\192\25199\181\227\161\163\201\253\214\193\207\194\210\187\188\182\187\185\208\232N215000\181\227\161\163") and rows[2].body==hex("\196\227\187\241\181\195\193\2037620\181\227\190\173\209\233\161\163\201\253\214\193\207\194\210\187\188\182\187\185\208\232N999999\181\227\161\163"),'first XP/level-up reward, remaining getter or default capture incorrect')
  assert(rows[3].body==hex("\196\227\187\241\181\195\193\203620\195\182\195\252\212\203\181\227\202\253\161\163\198\228\214\208\186\236\192\25199\181\227\161\163\185\178\211\208N113000000\181\227\161\163"),'destiny live total or included bonus misread')
  assert(formatted[1]==215000 and formatted[2]==999999 and formatted[3]==113000000,'native number formatter not used for remaining/current totals')
  boundary=0;clear()
  events.EVENT_AVATAR_PROGRESS_GAINED{sysType='ENUM_DevelopmentTrack_Experience',total=-5,level=10,value=1}
  events.EVENT_AVATAR_DESTINY_POINTS_CHANGED{total=-7}
  rows=records();assert(#rows==2 and rows[1].body:find(hex("\196\227\202\167\200\165\193\2035\181\227\190\173\209\233\161\163\201\253\214\193\207\194\210\187\188\182\187\185\208\232N0\181\227\161\163"),1,true) and rows[2].body:find(hex("\196\227\202\167\200\165\193\2037\195\182\195\252\212\203\181\227\202\253\161\163"),1,true),'negative reward direction or remaining clamp incorrect')
  assert(rows[1].nativeClass=='LogColorLightRed' and rows[2].nativeClass=='LogColorLightRed','negative XP/destiny colors missing')
  local before=lookupCount
  clear()
  for _,value in ipairs({0,0.5,-0.5,'20',false,math.huge,-math.huge,9007199254740992,0/0}) do
    events.EVENT_AVATAR_PROGRESS_GAINED{sysType='ENUM_DevelopmentTrack_Experience',total=value,level=10,value=1}
    events.EVENT_AVATAR_DESTINY_POINTS_CHANGED{total=value}
  end
  for _,kind in ipairs({'ENUM_DevelopmentTrack_Reputation','Future','Experience',ENUM_DevelopmentTrack_Experience,false}) do
    events.EVENT_AVATAR_PROGRESS_GAINED{sysType=kind,total=620,level=10,value=1}
  end
  assert(#records()==0 and lookupCount==before and count('CAPTURE_ERROR')==0,'zero/invalid/other development event emitted or queried totals')
  avatar.GetExpToLevel=function() error('optional boundary unavailable') end
  avatar.GetDestinyPoints=function() error('optional destiny total unavailable') end
  common.FormatInt=function() error('optional formatter unavailable') end
  clear();events.EVENT_AVATAR_PROGRESS_GAINED{sysType='ENUM_DevelopmentTrack_Experience',total=40,level=10,value=1}
  events.EVENT_AVATAR_DESTINY_POINTS_CHANGED{total=25}
  rows=records();assert(#rows==2 and rows[1].body==hex("\196\227\187\241\181\195\193\20340\181\227\190\173\209\233\161\163") and rows[2].body==hex("\196\227\187\241\181\195\193\20325\195\182\195\252\212\203\181\227\202\253\161\163"),'optional getter failure dropped known reward or invented total')
  avatar.GetExpToLevel=function() return 100 end
  avatar.GetDestinyPoints=function() return {total=50} end
  clear();events.EVENT_AVATAR_PROGRESS_GAINED{sysType='ENUM_DevelopmentTrack_Experience',total=40,level=10,value=1}
  events.EVENT_AVATAR_DESTINY_POINTS_CHANGED{total=25}
  rows=records();assert(rows[1].body==hex("\196\227\187\241\181\195\193\20340\181\227\190\173\209\233\161\163\201\253\214\193\207\194\210\187\188\182\187\185\208\23299\181\227\161\163") and rows[2].body==hex("\196\227\187\241\181\195\193\20325\195\182\195\252\212\203\181\227\202\253\161\163\185\178\211\20850\181\227\161\163"),'formatter failure lost exact numeric fallback')
  for _,bad in ipairs({false,{},'100',-1,1.5,math.huge,9007199254740992}) do
    avatar.GetExpToLevel=function() return bad end;avatar.GetDestinyPoints=function() return {total=bad} end
    clear();events.EVENT_AVATAR_PROGRESS_GAINED{sysType='ENUM_DevelopmentTrack_Experience',total=40,level=10,value=1}
    events.EVENT_AVATAR_DESTINY_POINTS_CHANGED{total=25}
    rows=records();assert(#rows==2 and rows[1].body==hex("\196\227\187\241\181\195\193\20340\181\227\190\173\209\233\161\163") and rows[2].body==hex("\196\227\187\241\181\195\193\20325\195\182\195\252\212\203\181\227\202\253\161\163"),'invalid optional totals hid rewards or produced fabricated text')
  end
  avatar.GetExpToLevel=savedExp;avatar.GetDestinyPoints=savedDestiny;common.FormatInt=savedFormat
  CBReturnData.notifications={social=true,progress=true,partyLoot=true}
end
-- Cross-source pairing must not discard a dedicated reward's native class.
do
  local oldExp=avatar.GetExpToLevel;avatar.GetExpToLevel=nil
  local body="\196\227\202\167\200\165\193\2036\181\227\190\173\209\233\161\163"
  clear();events.EVENT_AVATAR_PROGRESS_GAINED{sysType='ENUM_DevelopmentTrack_Experience',total=-6}
  events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',sysChatChannel='system_progress_experience',text=body}
  assert(#records()==1 and records()[1].nativeClass=='LogColorLightRed','plain generic echo displaced richer reward color')
  body="\196\227\202\167\200\165\193\2038\181\227\190\173\209\233\161\163"
  clear();events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',sysChatChannel='system_progress_experience',text=body}
  events.EVENT_AVATAR_PROGRESS_GAINED{sysType='ENUM_DevelopmentTrack_Experience',total=-8}
  assert(#records()==2 and records()[2].nativeClass=='LogColorLightRed','already emitted unstyled generic swallowed later native class')
  avatar.GetExpToLevel=oldExp
end
-- Soul progress is its own documented delta, not a second ordinary XP row.
do
  local old=soulProgressLib
  local queries=0
  soulProgressLib={GetMaxLevel=function() queries=queries+1;return 12 end,
    GetExperienceBySoulLevel=function(level) queries=queries+1;assert(level==11 or level==12);return level==11 and 1000 or 2000 end}
  local observer
  CBReturnCaptureObserver=function(row) observer=row end
  clear();events.EVENT_SOUL_PROGRESS_EXPERIENCE_CHANGED{deltaValue=45,currentValue=800,currentLevel=10,deltaLevel=0}
  local row=records()[1]
  assert(#records()==1 and row.body==hex("\196\227\187\241\181\195\193\20345\181\227\193\233\187\234\190\173\209\233\161\163\201\253\214\193\207\194\210\187\188\182\187\185\208\232200\181\227\161\163") and row.nativeStyle=='system_progress_soulexperience' and row.nativeClass==nil,'soul reward or remaining amount missing')
  events.EVENT_SOUL_PROGRESS_EXPERIENCE_CHANGED{deltaValue=-7,currentValue=2500,currentLevel=12}
  row=records()[2]
  assert(#records()==2 and row.body==hex("\196\227\202\167\200\165\193\2037\181\227\193\233\187\234\190\173\209\233\161\163\201\253\214\193\207\194\210\187\188\182\187\185\208\2320\181\227\161\163") and row.nativeClass=='LogColorLightRed' and observer.nativeClass==row.nativeClass,'soul loss/class/max-level clamp incorrect')
  local before=queries
  for _,bad in ipairs({0,0.5,'7',false,math.huge,-math.huge,9007199254740992,0/0}) do
    events.EVENT_SOUL_PROGRESS_EXPERIENCE_CHANGED{deltaValue=bad,currentValue=0,currentLevel=0}
  end
  assert(#records()==2 and queries==before,'invalid soul delta emitted or queried a total')
  CBReturnData.capture=false;events.EVENT_SOUL_PROGRESS_EXPERIENCE_CHANGED{deltaValue=7,currentValue=100,currentLevel=10}
  assert(#records()==2 and queries==before,'paused soul capture queried progress')
  CBReturnData.capture=true;clear();soulProgressLib.GetMaxLevel=function() error('unavailable soul boundary') end
  events.EVENT_SOUL_PROGRESS_EXPERIENCE_CHANGED{deltaValue=9,currentValue=0,currentLevel=10}
  assert(#records()==1 and records()[1].body==hex("\196\227\187\241\181\195\193\2039\181\227\193\233\187\234\190\173\209\233\161\163"),'optional soul getter failure lost known reward')
  CBReturnCaptureObserver=nil;soulProgressLib=old
end
-- Native send feedback has its own normal-path assertions. Rejected sends
-- never become chat echoes; Mute times are remaining d/h/m/s, not timestamps.
local rejectPrefix="\207\251\207\162\206\180\203\205\180\239\163\186"
local mutedLabel="\189\251\209\212"
local unknownMute="\163\168\206\180\204\225\185\169\202\163\211\224\202\177\179\164\163\169"
clear()
for _,reason in ipairs({'Mute','InternalError','Silence','NoPoints','EnemyFaction','Ignored'}) do
  events.EVENT_CHAT_MESSAGE_REJECTED{sysReason='ENUM_ChatFailedType_'..reason,time={h=23,m=59,s=58}}
end
all=records();assert(#all==6,'normal official rejection reasons lost')
for index,row in ipairs(all) do
  assert(row.channel==-10113 and row.direction=='none' and row.kind=='system' and row.who=='','rejected send became a player echo or wrong category')
  assert(row.nativeStyle=='system_error','rejected-send native style lost')
  if index==1 then assert(row.body==hex(rejectPrefix..mutedLabel..unknownMute),'missing mute duration invented an expiry or permanent restriction')
  else
    local reason=({'InternalError','Silence','NoPoints','EnemyFaction','Ignored'})[index-1]
    assert(row.body==hex(rejectPrefix..reason),'normal rejection reason changed')
  end
end
clear();events.EVENT_CHAT_MESSAGE_REJECTED{sysReason='ENUM_ChatFailedType_Mute',expiredTime={d=2,h=3,m=4,s=5},time={h=23,m=59,s=58}}
all=records()
local expectedMute=rejectPrefix..mutedLabel.."\163\168\202\163\211\224 "..'2'.."\204\236 "..'3'.."\208\161\202\177 "..'4'.."\183\214 "..'5'.."\195\235\163\169"
assert(#all==1 and all[1].body==hex(expectedMute),'Mute remaining duration fields absent, summed incorrectly or confused with send clock')
clear();events.EVENT_CHAT_MESSAGE_REJECTED{sysReason='ENUM_ChatFailedType_Mute',expiredTime={d=0,h=0,m=0,s=0}}
assert(#records()==1 and records()[1].body:find(hex('0')..'C3EBA3A9',1,true),'zero remaining duration omitted or guessed')
for _,invalid in ipairs({false,'remaining',{}, {d=1,h=2,m=3}, {d=-1,h=0,m=0,s=0}, {d=0,h=0.5,m=0,s=0}, {d=0,h=0,m='5',s=0}, {d=0,h=0,m=0,s=math.huge}, {d=0,h=0,m=0,s=9007199254740992}}) do
  clear();events.EVENT_CHAT_MESSAGE_REJECTED{sysReason='ENUM_ChatFailedType_Mute',expiredTime=invalid}
  assert(#records()==1 and records()[1].body==hex(rejectPrefix..mutedLabel..unknownMute),'malformed mute duration invented expiry/permanence or broke rejection feedback')
end
clear();events.EVENT_CHAT_MESSAGE_REJECTED{sysReason='ENUM_ChatFailedType_Ignored',expiredTime=forbidden}
assert(#records()==1 and records()[1].body==hex(rejectPrefix..'Ignored'),'non-mute rejection inspected unrelated expiredTime')
clear()
events.EVENT_CHAT_MESSAGE_REJECTED{sysReason='Mute'}
events.EVENT_CHAT_MESSAGE_REJECTED{sysReason='ENUM_ChatFailedType_Mute|injected'}
events.EVENT_CHAT_MESSAGE_REJECTED{sysReason='ENUM_ChatFailedType_'..string.rep('X',129)}
events.EVENT_CHAT_MESSAGE_REJECTED{sysReason=false}
assert(#records()==0,'invalid/oversized rejection enum emitted')
local altPrefix="\203\189\193\196\215\170\183\162\214\193\189\199\201\171\163\186"
clear();events.EVENT_CHAT_SENT_TO_ALT{altName='ActualReceivingAlt'}
all=records();assert(#all==1 and all[1].channel==-10100 and all[1].kind=='system' and all[1].direction=='none' and all[1].body==hex(altPrefix..'ActualReceivingAlt'),'alternate recipient notification lost actual receiving name or became player chat')
assert(all[1].nativeStyle=='system_warning','alternate-recipient native warning style lost')
events.EVENT_CHAT_SENT_TO_ALT{altName=''}
events.EVENT_CHAT_SENT_TO_ALT{altName=false}
events.EVENT_CHAT_SENT_TO_ALT{}
assert(#records()==1,'invalid alternate recipient emitted a misleading notification')
-- Native template MONEY values use exactly the same denomination formatting.
-- Plain integer fields (including large or signed integers) remain integers.
do
  -- The live client's global lookup increments errorCounter even when the
  -- missing optional constant returns nil inside a protected callback.
  local previousMeta=getmetatable(_G)
  local lookups={}
  CLIENT_DATA_PARAM_MONEY=8824;CLIENT_DATA_DRESS_SLOT=8825;DRESS_SLOT_ARMOR=48
  CLIENT_DATA_MONEY=nil
  setmetatable(_G,{__index=function(_,key)
    if key:match('^CLIENT_DATA_') or key:match('^DRESS_SLOT_') then lookups[#lookups+1]=key end
  end})
  clear()
  events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',sysChatChannel='system_message',
    text='Count <r name="count"/>, <r name="name"/>, <r name="amount"/>, <r name="slot"/>',values={
      {name='count',int=3},{name='name',text='Player'},
      {name='amount',int=10000,viewType=CLIENT_DATA_PARAM_MONEY},
      {name='slot',int=DRESS_SLOT_ARMOR,viewType=CLIENT_DATA_DRESS_SLOT}}}
  setmetatable(_G,previousMeta)
  assert(#lookups==0,'strict client logged undeclared enum reads: '..table.concat(lookups,','))
  local rows=records()
  assert(#rows==1 and rows[1].body:find(hex('Count 3, Player, 1 '..moneyWords.gold),1,true)==1
    and not rows[1].body:find(hex('#48'),1,true) and count('CAPTURE_ERROR')==0,
    'an absent optional enum broke ordinary, money or dress-slot formatting')
  DRESS_SLOT_ARMOR=nil
end
CLIENT_DATA_PARAM_MONEY=8824;CLIENT_DATA_DRESS_SLOT=8825;DRESS_SLOT_HELM=47;CLIENT_DATA_MONEY=8826
clear();events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',text='Paid <r name="amount"/>',values={[0]={name='amount',int=321,viewType=CLIENT_DATA_PARAM_MONEY}}}
events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',text='Slot <r name="slot"/>',values={[0]={name='slot',int=DRESS_SLOT_HELM,viewType=CLIENT_DATA_DRESS_SLOT}}}
all=records();assert(#all==2 and all[1].body==hex('Paid 3 '..moneyWords.silver..moneyWords.join..'21 '..moneyWords.copper) and not all[2].body:find(hex('#47'),1,true),'native money/slot template value display incorrect')
do
  -- Screenshot regression: a system jackpot template must display real gold,
  -- not the copper integer followed by a base-unit warning.
  local jackpot='Attention! <r name="amount"/>!'
  local expected='Attention! 200000 '..moneyWords.gold..moneyWords.separator..'1 '..moneyWords.silver..moneyWords.join..'43 '..moneyWords.copper..'!'
  for _,kind in ipairs({CLIENT_DATA_PARAM_MONEY,CLIENT_DATA_MONEY}) do
    clear();events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',sysChatChannel='system_important',text=jackpot,values={[0]={name='amount',int=2000000143,viewType=kind}}}
    assert(#records()==1 and records()[1].body==hex(expected),'jackpot MONEY template failed denomination conversion')
  end
  clear();events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',text='Zero <r name="amount"/>',values={[0]={name='amount',int=0,viewType=CLIENT_DATA_PARAM_MONEY}}}
  assert(#records()==1 and records()[1].body==hex('Zero 0 '..moneyWords.copper),'valid zero MONEY template missing or invented')
  clear();events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',text='Max <r name="amount"/>',values={[0]={name='amount',int=9007199254740991,viewType=CLIENT_DATA_PARAM_MONEY}}}
  assert(#records()==1 and records()[1].body==hex('Max 900719925474 '..moneyWords.gold..moneyWords.separator..'9 '..moneyWords.silver..moneyWords.join..'91 '..moneyWords.copper),'max-safe template amount lost integer precision')
  clear();events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',text='Count <r name="count"/> / <r name="signed"/>',values={[0]={name='count',int=2000000143},[1]={name='signed',int=-321}}}
  assert(#records()==1 and records()[1].body==hex('Count 2000000143 / -321'),'ordinary template integer incorrectly converted to coins')
  for _,amount in ipairs({0.5,'100',false,math.huge,-math.huge,9007199254740992,-9007199254740992,0/0}) do
    clear();events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',text='Bad <r name="amount"/>',values={[0]={name='amount',int=amount,viewType=CLIENT_DATA_PARAM_MONEY}}}
    assert(#records()==0,'unsafe MONEY template was guessed or rounded')
  end
  clear();events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',text='Debit <r name="amount"/>',values={[0]={name='amount',int=-321,viewType=CLIENT_DATA_PARAM_MONEY}}}
  assert(#records()==1 and records()[1].body==hex('Debit -3 '..moneyWords.silver..moneyWords.join..'21 '..moneyWords.copper),'signed MONEY template lost its negative direction or denomination')
  clear();events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',text='Min <r name="amount"/>',values={[0]={name='amount',int=-9007199254740991,viewType=CLIENT_DATA_PARAM_MONEY}}}
  assert(#records()==1 and records()[1].body==hex('Min -900719925474 '..moneyWords.gold..moneyWords.separator..'9 '..moneyWords.silver..moneyWords.join..'91 '..moneyWords.copper),'minimum safe signed template amount lost precision')
  -- A nested SDK resource list also marks its inner MONEY parameter explicitly.
  clear();events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',text='Nested <r name="amount"/>',values={[0]={resourceList={[0]={name='amount',int=10001,viewType=CLIENT_DATA_PARAM_MONEY}}}}}
  assert(#records()==1 and records()[1].body==hex('Nested 1 '..moneyWords.gold..moneyWords.join..'1 '..moneyWords.copper),'nested MONEY template bypassed shared formatting')
end
-- Cross-family dedupe is exact and one-to-one, preserving real repetitions.
clear();events.EVENT_AVATAR_MONEY_TAKEN{money=765}
local moneyBody=moneyWords.prefix..'+7 '..moneyWords.silver..moneyWords.join..'65 '..moneyWords.copper
events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',sysChatChannel='system_money',text=moneyBody}
events.EVENT_AVATAR_MONEY_TAKEN{money=765}
assert(#records()==2,'cross-source exact duplicate remained or same-source repeated money was suppressed')
-- Paused expanded events are anonymous and do not dereference secret fields.
CBReturnData.capture=false;clear()
local pausedSources={'EVENT_AVATAR_MONEY_TAKEN','EVENT_AVATAR_MONEY_DROPPED','EVENT_AVATAR_ITEM_DROPPED','EVENT_AVATAR_ITEM_TAKEN_BY_GROUPMATE','EVENT_AVATAR_MONEY_TAKEN_BY_GROUPMATE','EVENT_QUEST_READY_TO_RETURN_CHANGED','EVENT_QUEST_COMPLETED','EVENT_QUEST_FAILED','EVENT_QUEST_DISCARDED','EVENT_QUEST_ABANDONED','EVENT_QUEST_OBJECTIVE_UPDATED','EVENT_QUEST_TIMER_UPDATED','EVENT_AVATAR_MEDAL_FINISHED','EVENT_MEMBER_MEDAL_FINISHED','EVENT_AVATAR_FRIEND_ONLINE_CHANGED','EVENT_AVATAR_FRIEND_ADDED','EVENT_AVATAR_FRIEND_REMOVED','EVENT_GUILD_MEMBER_ONLINE_STATUS_CHANGED','EVENT_GUILD_MEMBER_ADDED','EVENT_GUILD_MEMBER_KICKED','EVENT_GROUP_MEMBER_ADDED','EVENT_GROUP_MEMBER_REMOVED','EVENT_REPUTATION_LEVEL_CHANGED','EVENT_AVATAR_PROGRESS_GAINED','EVENT_AVATAR_DESTINY_POINTS_CHANGED','EVENT_SOUL_PROGRESS_EXPERIENCE_CHANGED','EVENT_CHAT_MESSAGE_REJECTED','EVENT_CHAT_SENT_TO_ALT'}
for _,name in ipairs(pausedSources) do events[name](forbidden) end
assert(count('SEEN2')==#pausedSources and count('CHAT6')==0 and count('CAPTURE_ERROR')==0,'paused expanded source dereferenced fields or emitted content')
CBReturnData.capture=true

-- Game sessions are independent of capture reloads. Never group an addon
-- batch as a login, and preserve the event's session while waiting for pairing.
local sessionWorld,sessionPlay=1800001000000,10000
mission={GetWorldTimeMs=function() return sessionWorld end,GetPlayTimeMs=function() return sessionPlay end}
loadCapture();clear();plain('game-session-first');flush()
all=records();local loginA=all[1].gameSession;local batchA=all[1].session
assert(loginA~='' and loginA==hex(saved.gameSession),'validated game session not emitted/persisted')
local sessionEpoch=saved.gameEpochMs
sessionWorld=sessionWorld+1000;sessionPlay=sessionPlay+1000
loadCapture();clear();plain('game-session-reload');flush();all=records()
assert(all[1].session~=batchA and all[1].gameSession==loginA,'addon reload split one real game session or reused capture IDs')
-- Server/play clocks may differ by a small frame/scheduling tolerance. Keep the
-- original anchor, rather than letting repeated drift creep across sessions.
sessionWorld=sessionWorld+2999;sessionPlay=sessionPlay+1000
loadCapture();clear();plain('game-session-tolerance');flush();all=records()
assert(all[1].gameSession==loginA and saved.gameEpochMs==sessionEpoch,'allowed clock tolerance split a session or moved its anchor')
sessionWorld=sessionWorld+1002;sessionPlay=sessionPlay+1000
clear();plain('game-session-new');flush();all=records();local loginB=all[1].gameSession
assert(loginB~=loginA and loginB~='','changed login epoch reused a game session')
-- Elapsed play time going backwards must switch, even when the epoch happens
-- to be identical and the addon itself has not reloaded.
sessionWorld=sessionWorld-1000;sessionPlay=sessionPlay-1000
clear();plain('game-session-backwards');flush();all=records();local loginC=all[1].gameSession
assert(loginC~=loginB and loginC~='','backward elapsed play time reused the prior login')
clear();plain('event-before-session-switch')
sessionWorld=sessionWorld+500000;sessionPlay=200
rich('event-after-session-switch');flush();all=records()
local beforeSwitch,afterSwitch
for _,row in ipairs(all) do
  if row.body==hex('event-before-session-switch') then beforeSwitch=row.gameSession end
  if row.body==hex('event-after-session-switch') then afterSwitch=row.gameSession end
end
assert(beforeSwitch==loginC and afterSwitch and afterSwitch~=loginC,'delayed emission reassigned an earlier event to the next login')
clear();plain('same-text-next-login')
sessionWorld=sessionWorld+100000
rich('same-text-next-login');flush();all=records()
assert(#all==2 and all[1].gameSession~=all[2].gameSession,'pair dedupe consumed an event from a different game session')
clear();events.EVENT_AVATAR_MONEY_TAKEN{money=992}
sessionWorld=sessionWorld+100000
local nextLoginMoney=moneyWords.prefix..'+9 '..moneyWords.silver..moneyWords.join..'92 '..moneyWords.copper
events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',sysChatChannel='system_money',text=nextLoginMoney}
all=records();assert(#all==2 and all[1].gameSession~=all[2].gameSession,'system dedupe consumed an event from a different login')
clear();events.EVENT_AVATAR_PROGRESS_GAINED{sysType='ENUM_DevelopmentTrack_Experience',total=40,level=1,value=700}
sessionWorld=sessionWorld+100000
events.EVENT_AVATAR_PROGRESS_GAINED{sysType='ENUM_DevelopmentTrack_Experience',total=20,level=2,value=1020}
all=records();assert(#all==2 and all[1].gameSession~=all[2].gameSession,'first reward of new login/level was dropped or assigned previous session')
clear();plain('game-session-stable');flush()
local stableMission=mission;local stableLogin=records()[1].gameSession
local function unknownSession()
  clear();plain('unknown-game-session');flush();local rows=records()
  assert(#rows==1 and rows[1].gameSession=='','unavailable/unsafe mission clock fabricated login metadata')
end
mission=nil;unknownSession()
mission={GetWorldTimeMs=function() error('clock unavailable') end,GetPlayTimeMs=function() return 1 end};unknownSession()
mission={GetWorldTimeMs=function() return 1800000000000 end};unknownSession()
for _,sample in ipairs({-1,0.5,9007199254740992,math.huge,-math.huge,'1800000000000',false}) do
  mission={GetWorldTimeMs=function() return sample end,GetPlayTimeMs=function() return 0 end};unknownSession()
end
mission={GetWorldTimeMs=function() return 0/0 end,GetPlayTimeMs=function() return 0 end};unknownSession()
mission={GetWorldTimeMs=function() return 0 end,GetPlayTimeMs=function() return 0 end};unknownSession()
mission={GetWorldTimeMs=function() return 10 end,GetPlayTimeMs=function() return 11 end};unknownSession()
mission={GetWorldTimeMs=function() return sessionWorld end,GetPlayTimeMs=function() return -1 end};unknownSession()
mission=stableMission;clear();plain('game-session-clock-restored');flush();all=records()
assert(all[1].gameSession==stableLogin,'temporary clock failure split a reliable continuing session')
local observerSession
CBReturnCaptureObserver=function(row) observerSession=row.gameSession end
clear();plain('session-observer');flush()
assert(hex(observerSession)==records()[1].gameSession,'observer and transport game session disagreed')
CBReturnCaptureObserver=nil
-- Legacy/corrupt config data cannot become names, message state or an ID.
saved={generation=math.huge,gameSession='PRIVATE|BODY',gameEpochMs=1,lastPlayMs=0,who='PRIVATE_WHO'}
loadCapture();clear();plain('clean-session-config');flush();all=records()
assert(saved.generation==1 and saved.who==nil and all[1].gameSession~='','corrupt legacy capture state survived')

-- Full native catalog: exact style identity crosses capture independently from
-- the coarse channel used for filtering, caps and history. Exercise every
-- nonplayer key without asking for a new subscription or combat event source.
do
  local keys={__NATIVE_NONPLAYER_KEYS__}
  assert(#keys==104,'native nonplayer coverage incomplete')
  for index,key in ipairs(keys) do
    CBReturnCaptureTick();clear()
    local observer
    CBReturnCaptureObserver=function(row) observer=row end
    events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',sysChatChannel=key,text='full-catalog-'..index}
    flush()
    local rows=records()
    assert(#rows==1 and rows[1].nativeStyle==key,'native filter metadata dropped: '..key)
    assert(observer and observer.nativeStyle==key,'observer native filter differs: '..key)
    local group=key:match('^([a-z]+)_')
    assert(rows[1].kind==(group=='npc' and 'npc' or (group=='combat' or group=='astral') and 'combat' or 'system'),
      'native style changed coarse message kind: '..key)
  end
  CBReturnCaptureObserver=nil
  for _,key in ipairs({'','<span color=red>','system_notice|injected','system notice',string.rep('s',81),false,123,{}}) do
    clear();events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',sysChatChannel=key,text='malformed-style'};flush()
    local rows=records()
    assert(#rows==1 and rows[1].nativeStyle==nil and count('CAPTURE_ERROR')==0,'malformed style leaked or destroyed text')
  end
  clear();events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',sysChatChannel='SYSTEM_NOTICE',text='uppercase-native'}
  assert(records()[1].nativeStyle=='system_notice','native key case not normalized')
  clear();events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',sysChatChannel='system_future_key',text='future-native'}
  assert(records()[1].nativeStyle=='system_future_key','valid future key lost in capture')
  clear();events.EVENT_CLIENT_MESSAGE{sysId='ENUM_WARNING_MESSAGE_RED',text='fallback-warning'}
  assert(records()[1].nativeStyle=='system_warning','warning without explicit key lost confirmed fallback')
  clear();events.EVENT_CLIENT_MESSAGE{sysId='ENUM_ANNOUNCE_MESSAGE',text='fallback-notice'}
  assert(records()[1].nativeStyle=='system_notice','notice without explicit key lost confirmed fallback')
end
-- Native players_spouse is a relationship-specific whisper color, never an
-- invented channel number. Missing/failed APIs preserve ordinary whispers.
do
  local savedFamily,savedGetId=family,avatar.GetId
  local queries=0
  avatar.GetId=function() queries=queries+1;return 101 end
  local function spouseFamily()
    return {IsExist=function(id) assert(id==101);return true end,
      GetSpouseName=function(id) assert(id==101);return 'Spouse' end}
  end
  local function check(sender,recipient,echo,expected)
    clear();events.EVENT_CHAT_MESSAGE{sender=sender,recipient=recipient,isEcho=echo,chatType=CHAT_TYPE_WHISPER,msg='spouse-fixture'}
    flush();local rows=records()
    assert(#rows==1 and rows[1].channel==CHAT_TYPE_WHISPER and rows[1].kind=='whisper' and rows[1].nativeStyle==expected,
      'spouse identification guessed, dropped message or changed whisper channel')
    assert(count('CAPTURE_ERROR')==0,'optional family query broke capture')
  end
  family=spouseFamily();check('Spouse','Mine',false,'players_spouse');check('Mine','Spouse',true,'players_spouse')
  check('Other','Mine',false,nil);check('Mine','Other',true,nil)
  family=nil;check('Spouse','Mine',false,nil)
  family={};check('Spouse','Mine',false,nil)
  family={IsExist=function() return false end,GetSpouseName=function() error('no spouse must not query name') end};check('Spouse','Mine',false,nil)
  family={IsExist=function() error('family unavailable') end,GetSpouseName=function() return 'Spouse' end};check('Spouse','Mine',false,nil)
  family={IsExist=function() return true end,GetSpouseName=function() error('name unavailable') end};check('Spouse','Mine',false,nil)
  for _,name in ipairs({'',false,123,{}}) do
    family={IsExist=function() return true end,GetSpouseName=function() return name end};check('Spouse','Mine',false,nil)
  end
  family=spouseFamily();avatar.GetId=nil;check('Spouse','Mine',false,nil)
  avatar.GetId=function() queries=queries+1;error('public/paused message must not inspect relationship') end
  local publicBefore=queries
  clear();plain('public-family-privacy',2,'Spouse');flush()
  assert(#records()==1 and records()[1].nativeStyle==nil and queries==publicBefore and count('CAPTURE_ERROR')==0,'public message inspected spouse')
  local before=queries
  CBReturnData.capture=false;clear();plain('PRIVATE_SPOUSE',CHAT_TYPE_WHISPER,'Spouse');flush()
  assert(#records()==0 and queries==before and count('CAPTURE_ERROR')==0,'paused whisper queried spouse or emitted private payload')
  CBReturnData.capture=true;family=savedFamily;avatar.GetId=savedGetId
end

-- Shared official money resources are public state resources, not another
-- addon's texts. Use deliberately different fixture wording/order to prove
-- the runtime template is used rather than the locally authored fallback.
do
  local previousLookup=common.GetStateRelatedTextGroup
  local previousCreate=common.CreateValuedText
  local lookups,problem=0,nil
  local resources={
    MoneyComplex='<r name="__money_copper"/><r name="__copper_sep"/><r name="__money_silver"/><r name="__silver_sep"/><r name="__money_gold"/>',
    MoneyGold='Gold:<r name="__money_component"/>',
    MoneySilver='Silver:<r name="__money_component"/>',
    MoneyCopper='Copper:<r name="__money_component"/>',
    MoneySilverSeparator=' | ',MoneyCopperSeparator=' / ',
  }
  common.GetStateRelatedTextGroup=function(name,optional)
    lookups=lookups+1
    assert(name=='Common' and optional==true,'queried private ChatLog or guessed resource group')
    if problem=='group-error' then error('optional shared resource unavailable') end
    if problem=='group-missing' then return nil end
    return {
      HasText=function(_,key) return not (problem=='key-missing' and key=='MoneyCopper') and resources[key]~=nil end,
      GetText=function(_,key)
        if problem=='text-error' then error('text unavailable') end
        if key=='MoneyCopper' then
          if problem=='text-nil' then return nil end
          if problem=='empty' then return '' end
          if problem=='blank' then return '   ' end
          if problem=='icons' then return '<r name="__money_component"/><texture name="copper"/>' end
          if problem=='unresolved' then return '<r name="unavailable"/>' end
          if problem=='wrong-number' then return 'Copper:999' end
        end
        if key=='MoneyComplex' then
          if problem=='missing-component' then return '<r name="__money_gold"/>' end
          if problem=='duplicate-component' then return resources.MoneyComplex..'<r name="__money_gold"/>' end
        end
        return resources[key]
      end,
    }
  end
  loadCapture();CBReturnData.capture=true
  local function officialSample(amount,expected)
    clear();events.EVENT_AVATAR_MONEY_TAKEN{money=amount}
    local rows=records()
    assert(#rows==1 and rows[1].body==hex(moneyWords.prefix..'+'..expected),'shared official template wording/order or exact amount lost: '..tostring(amount))
    assert(rows[1].nativeStyle=='system_money_avatar','shared template lost native color metadata')
  end
  officialSample(10101,'Copper:1 / Silver:1 | Gold:1')
  officialSample(10001,'Copper:1 / Gold:1')
  officialSample(10100,'Silver:1 | Gold:1')
  officialSample(101,'Copper:1 / Silver:1')
  officialSample(1,'Copper:1');officialSample(100,'Silver:1');officialSample(10000,'Gold:1')
  officialSample(31897680,'Copper:80 / Silver:76 | Gold:3189')
  officialSample(9007199254740991,'Copper:91 / Silver:9 | Gold:900719925474')
  clear();events.EVENT_AVATAR_MONEY_DROPPED{money=10001}
  assert(#records()==1 and records()[1].body==hex(moneyWords.prefix..'-Copper:1 / Gold:1'),'shared template lost spending direction')
  local function clientAmount(amount,expected)
    clear();events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',text='Official <r name="amount"/>!',values={{name='amount',int=amount,viewType=CLIENT_DATA_PARAM_MONEY}}}
    assert(#records()==1 and records()[1].body==hex('Official '..expected..'!'),'official system sentence or shared MONEY value changed')
  end
  clientAmount(-321,'-Copper:21 / Silver:3')
  clientAmount(2000000143,'Copper:43 / Silver:1 | Gold:200000')
  clientAmount(0,'0 '..moneyWords.copper)
  local before=lookups
  clear();events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',text='Integer <r name="amount"/>',values={{name='amount',int=2000000143}}}
  assert(#records()==1 and records()[1].body==hex('Integer 2000000143') and lookups==before,'ordinary integer was treated as money')
  local fallback='1 '..moneyWords.gold..moneyWords.separator..'1 '..moneyWords.silver..moneyWords.join..'1 '..moneyWords.copper
  for _,issue in ipairs({'group-error','group-missing','text-error','key-missing','text-nil','empty','blank','icons','unresolved','wrong-number','missing-component','duplicate-component'}) do
    problem=issue;officialSample(10101,fallback)
  end
  problem=nil
  common.CreateValuedText=function() error('formatter unavailable') end
  officialSample(10101,fallback);common.CreateValuedText=previousCreate
  common.GetStateRelatedTextGroup=nil;officialSample(10101,fallback)
  common.GetStateRelatedTextGroup=previousLookup
  -- Resource reads are capture-gated, including after a previous success.
  lookups=0;common.GetStateRelatedTextGroup=function() lookups=lookups+1;error('paused capture read a resource') end
  CBReturnData.capture=false;clear()
  events.EVENT_AVATAR_MONEY_TAKEN{money=10101}
  events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',text='Private <r name="amount"/>',values={{name='amount',int=10101,viewType=CLIENT_DATA_PARAM_MONEY}}}
  assert(lookups==0 and #records()==0,'paused capture formatted/read shared money resources')
  CBReturnData.capture=true;common.GetStateRelatedTextGroup=previousLookup
end
print('PASS: official shared-state money templates with nested ValuedText, exact denominations, preserved sentence wording, optional-resource failures/icon-only fallback and paused privacy')

-- Errors while preparing the event's login-session context must be contained
-- at the native callback boundary, just like errors in the message handler.
do
  local previousMission,previousAbs=mission,math.abs
  mission={GetWorldTimeMs=function() return 1800000000123 end,GetPlayTimeMs=function() return 1000 end}
  CBReturnCurrentGameSession()
  mission.GetWorldTimeMs=function() return 1800000005123 end
  math.abs=function() error('synthetic session comparison failure') end
  clear()
  local dispatched=pcall(function()
    events.EVENT_CLIENT_MESSAGE{sysId='ENUM_CHAT_MESSAGE',text='guarded callback'}
  end)
  math.abs=previousAbs;mission=previousMission
  assert(dispatched,'client-message callback allowed session setup error to escape into the game')
  assert(#logs==1 and logs[1]:match('^CBRETURN|CAPTURE_ERROR|EVENT_CLIENT_MESSAGE|%d+$'),
    'contained callback error was not recorded with a bounded event code')
end
print('PASS: client-message callback contains session setup failures before returning to the game event dispatcher')

print('PASS: capture '..mode..' CHAT6 identities/observer with official recipient-only outgoing whisper shards, stable inferred login sessions across reloads with safe-clock omission, 37 official event subscriptions, money/item loss, quest lifecycle/progress/timer, typed medals, opt-in social/party/reputation, default live XP/destiny rewards, special template values, normal rejected-send and alternate-recipient feedback with safe Mute duration, expanded pause privacy; 2500 messages, privacy off, dynamic channels, paired source dedupe, legitimate repeats, zero/sparse object fragments, ordered item/medal labels, nine official quality colors, CP936 object spans, CHAT6 immutable Unix timestamps and bounded exact item/session metadata, live NPC say/ask/whisper and source pairing without conversation reads, native system families/valued-text/resource-list rendering, native generic-message ignore filtering, three canonical pickup/currency/quest events with signed deltas, valid repeats, no startup inventory/balance/questbook scans, live event-specific currency totals/caps, pickup reasons, native bonus/current/remaining reward fields, soul XP, friend/guild details and explicit negative classes with paused resource privacy, unresolved-template rejection, paused formatter privacy, bounded client combat with omitted-count summary, CP936 boundaries, visible errors, timer flush, session reload')
print('PASS: 104 exact native nonplayer style keys, normalized/safe optional metadata, confirmed dedicated-event mappings and verified spouse whisper without paused/public family queries')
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
            keys = sorted(key for key in build_package.native_chat_colors() if not key.startswith('players_'))
            text = text.replace('__NATIVE_NONPLAYER_KEYS__', ','.join(fixture.literal(key) for key in keys))
            test = directory / ('capture_' + mode + '.lua')
            test.write_text(text, encoding='ascii')
            subprocess.run([str(fixture.COMPILER), str(test)], check=True)
    print('Capture fixtures passed. This does not prove live-game channel delivery.')


if __name__ == '__main__':
    main()
