"""Separate-VM feed lifecycle regression; no game/translation/network access.

The host destroys the old feed Lua VM for each managed refresh. The primary
VM and native form stay alive. This catches polling flicker that replaying
Bridge.lua in one retained-window test environment cannot reproduce.
"""
from copy import deepcopy
from pathlib import Path
import math
import shutil
import tempfile
import xml.etree.ElementTree as ET

import build_package
from lua51_preflight import compile_lua51, new_runtime
import test_display
import test_item_icons
import test_support as fixture

HERE = Path(__file__).resolve().parent
EVENT = b'SCRIPT_LB_CHATBRIDGE_DATA'
SOURCE = b'UserAddon/LB_Allods_ChatBridgeFeed'
TARGET = b'UserAddon/LB_Allods_ChatBridge'


def plain(value, depth=1):
    """Serialize an event across independent Lua VMs, as the engine does."""
    if value is None or isinstance(value, (bytes, bool, int, float)):
        return value
    assert depth <= 12, 'unexpected cyclic/deep transport fixture'
    return {plain(key, depth + 1): plain(item, depth + 1)
            for key, item in value.items()}


def measure_event(event):
    """Count the complete envelope independently of the producer's checks."""
    keys = strings = 0

    def visit(value, depth):
        nonlocal keys, strings
        if isinstance(value, dict):
            assert depth <= 8, 'event exceeds native eight-table depth'
            for key, item in value.items():
                assert (isinstance(key, bytes) and 1 <= len(key) <= 512
                        or type(key) is int and -2147483648 <= key <= 2147483647), 'invalid native event key'
                keys += 1
                if isinstance(key, bytes):
                    strings += len(key)
                visit(item, depth + 1)
        elif isinstance(value, bytes):
            strings += len(value)
        else:
            assert isinstance(value, (bool, int, float)), 'unsupported native event value'
            if not isinstance(value, bool):
                assert math.isfinite(value), 'nonfinite native event number'

    visit(event, 1)
    assert keys <= 900, 'event exceeds bounded key budget'
    assert strings <= 200000, 'event exceeds bounded string budget'
    return keys, strings


def lua_table(runtime, value):
    return runtime.table_from(value, recursive=True)


FEED_HOST = r"""
Global=function(name,value) rawset(_G,name,value) end
__frame=nil;__second=nil;__unregistered=0;__frameRegistrations=0
__inFrame=false;__forbiddenFrameSends=0;__forbiddenFrameLogs=0;__logs={}
common={
  GetAddonSysName=function() return 'UserAddon/LB_Allods_ChatBridgeFeed' end,
  SendUserModsEvent=function(name,value)
    if __inFrame then
      __forbiddenFrameSends=__forbiddenFrameSends+1
      error('official API forbids user-addon event sends from frame callbacks')
    end
    if __sendFailure=='throw' then error('fixture transport failure') end
    if __sendFailure=='false' then return false end
    __send(name,value)
  end,
  LogInfo=function(channel,message)
    if __inFrame then
      __forbiddenFrameLogs=__forbiddenFrameLogs+1
      error('official API forbids user-addon logs from frame callbacks')
    end
    assert(channel=='common' and
      (message=='CBRETURN|FEED_SEND_FAILED' or message=='CBRETURN|FEED_REGISTER_FAILED'
        or message=='CBRETURN|FEED_PREPARE_FAILED'),
      'feed diagnostic leaked data or exception text')
    __logs[#__logs+1]=message
  end,
  RegisterEventHandler=function(fn,name)
    if __registerFailure=='throw' then error('fixture registration failure') end
    if __registerFailure=='false' then return false end
    assert(name=='EVENT_SECOND_TIMER' and not __second,'unexpected feed event')
    __second=fn
  end,
  UnRegisterEventHandler=function(fn,name)
    assert(name=='EVENT_SECOND_TIMER' and __second==fn,'wrong feed unregister identity')
    __second=nil;__unregistered=__unregistered+1
  end,
}
advEvent={
  RegisterEventHandler=function(context,fn,name,filter,flags)
    assert(type(context)=='table' and type(fn)=='function' and filter==nil
      and flags.frame==true and name=='SCRIPT_LOCAL_LB_CHATBRIDGE_FEED_FRAME','wrong feed frame signature')
    assert(not __frame,'duplicate feed frame handler')
    __frameRegistrations=__frameRegistrations+1
    __frame={context=context,fn=fn,name=name}
  end,
  UnRegisterEventHandler=function(context,fn,name,filter,flags)
    assert(__frame and __frame.context==context and __frame.fn==fn
      and __frame.name==name and filter==nil and flags.frame==true,'wrong feed frame unregister identity')
    __frame=nil;__unregistered=__unregistered+1
  end,
}
-- The feed has no Form and no native UI API. Any attempted UI ownership
-- is a fixture failure, rather than a retained widget silently hiding it.
mainForm=nil
"""


class FeedVm:
    def __init__(self, addon, payload, deliver=None, frames=True, invalid=None):
        self.runtime, _ = new_runtime()
        self.messages = []
        self.max_per_tick = 0
        self.deliver = deliver
        self.runtime.globals()[b'__send'] = self.send
        self.runtime.execute(FEED_HOST.encode('ascii'))
        if not frames:
            self.runtime.execute(b'advEvent=nil')
        if isinstance(payload, Path):
            # Only generated Initial.lua snapshots from our isolated installer fixture.
            self.runtime.execute(payload.read_bytes())
        else:
            self.runtime.globals()[b'CBReturnData'] = lua_table(self.runtime, payload)
        if invalid:
            self.runtime.execute(invalid)
        self.runtime.execute((Path(addon) / 'Feed.lua').read_bytes())
        assert len(self.messages) <= 16, 'feed startup batch exceeded its bounded ordinary-context budget'

    def send(self, event_name, payload):
        assert event_name == EVENT, 'feed sent an unexpected native event'
        event = plain(payload)
        measure_event(event)
        assert event[b'protocol'] == 1 and event[b'source'] == SOURCE and event[b'target'] == TARGET
        self.messages.append(event)
        if self.deliver:
            self.deliver(event)

    def second(self):
        before = len(self.messages)
        self.runtime.execute(b'if __second then __second() end')
        emitted = len(self.messages) - before
        self.max_per_tick = max(self.max_per_tick, emitted)
        assert emitted <= 16, 'feed exceeded sixteen event/row batches per ordinary timer tick'
        return emitted

    def frame(self):
        # A negative mutant must encounter the real restriction, rather than
        # a mock which permits otherwise-illegal cross-addon frame sends.
        self.runtime.execute(b"""
          if __frame then
            __inFrame=true
            local ok,reason=pcall(__frame.fn,__frame.context,16,1000)
            __inFrame=false
            if not ok then error(reason) end
          end
        """)

    def drain(self):
        assert self.runtime.eval(b'__frame==nil and __frameRegistrations==0'), 'feed registered an event-sending frame callback'
        for _ in range(2):
            if not self.runtime.eval(b'__second~=nil'):
                break
            self.second()
        assert self.runtime.eval(b'__second==nil'), 'bounded feed did not finish/unregister within two ordinary timer ticks'
        assert self.runtime.eval(b'__unregistered') == 1, 'completed feed retained a callback'
        assert self.runtime.eval(b'__forbiddenFrameSends==0 and __forbiddenFrameLogs==0'), 'feed entered forbidden frame APIs'
        return self.messages


def sample(rows=1, revision=b'feed-fixture'):
    return {b'revision': revision, b'capture': True, b'auto': True,
            b'provider': b'mymemory', b'refreshSeconds': 3,
            b'rowOrder': b'oldest-first', b'rows': {
                index: {b'id': ('row-%d' % index).encode('ascii'), b'channel': 3021,
                        b'who': b'', b'orig': b'6F726967696E616C', b'zh': b'7472616E736C61746564',
                        b'order': index, b'objects': b'', b'translatedObjects': b''}
                for index in range(1, rows + 1)}}


def verify_generation_and_producer(addon):
    addon = Path(addon)
    expected = {'Feed.lua', 'FeedInitial.lua', 'FeedAddonDesc.(UIAddon).xdb',
                'FeedAddonName.txt', 'FeedAddonDescription.txt'}
    assert {path.name for path in addon.glob('Feed*')} == expected
    descriptor = ET.parse(addon / 'FeedAddonDesc.(UIAddon).xdb').getroot()
    assert descriptor.find('Form') is None, 'polling feed owns a native Form'
    assert descriptor.findtext('Name') == 'LB_Allods_ChatBridgeFeed'
    assert [node.get('href') for node in descriptor.findall('ScriptFileRefs/Item')] == ['Initial.lua', 'Feed.lua']
    assert descriptor.findtext('userAddonInfo/useCommonScripts') == 'true'
    assert descriptor.findtext('userAddonInfo/version') == build_package.VERSION
    assert (addon / 'FeedInitial.lua').read_bytes() == (addon / 'Initial.lua').read_bytes()
    assert compile_lua51([addon / 'FeedInitial.lua', addon / 'Feed.lua']) == ('FeedInitial.lua', 'Feed.lua')
    assert build_package.preflight_addon_lua(addon) == ('Initial.lua', 'ChatConversations.lua', 'ChatCapture.lua', 'Bridge.lua'), 'preflight omitted a primary script'
    assert HERE / 'DataFeed.lua' in build_package.build_dependencies(), 'build fingerprint omitted the actual feed source'

    for count in (0, 1, 16, 17, 640):
        vm = FeedVm(addon, sample(count))
        assert len(vm.messages) == min(16, math.ceil(count / 16) + 2), 'ordinary startup batch lost data or exceeded its budget'
        messages = vm.drain()
        parts = math.ceil(count / 16)
        assert len(messages) == parts + 2 and messages[0][b'phase'] == b'begin' and messages[-1][b'phase'] == b'commit'
        assert messages[0][b'rowCount'] == count and messages[0][b'parts'] == parts
        assert b'rows' not in messages[0][b'meta'], 'begin broadcast the whole unbounded row table'
        assembled = {}
        for part, event in enumerate(messages[1:-1]):
            assert event[b'phase'] == b'rows' and event[b'first'] == part * 16 + 1
            batch = event[b'rows']
            assert list(sorted(batch)) == list(range(1, min(16, count - part * 16) + 1))
            assembled.update({event[b'first'] + index - 1: row for index, row in batch.items()})
        assert assembled == sample(count)[b'rows'], 'batched transport lost/reordered source rows'
        assert messages[-1][b'rowCount'] == count and messages[-1][b'parts'] == parts

    large_rows = sample(16, b'large-row-batch')
    for row in large_rows[b'rows'].values():
        row[b'zh'] = b'x' * 14000
    vm = FeedVm(addon, large_rows)
    messages = vm.drain()
    assert messages[0][b'parts'] == 2 and [len(event[b'rows']) for event in messages[1:-1]] == [14, 2], \
        'oversized sixteen-row event was not split into bounded contiguous parts'
    assembled = {}
    for event in messages[1:-1]:
        assembled.update({event[b'first'] + index - 1: row for index, row in event[b'rows'].items()})
    assert assembled == large_rows[b'rows'], 'adaptive row partition lost or reordered large values'
    oversized_parts = sample(41, b'too-many-feed-parts')
    for index, row in oversized_parts[b'rows'].items():
        row.update({('extra-%d' % field).encode('ascii'): True for field in range(450)})
    vm = FeedVm(addon, oversized_parts)
    assert not vm.messages and plain(vm.runtime.globals()[b'__logs']) == {1: b'CBRETURN|FEED_PREPARE_FAILED'}, \
        'over-budget adaptive transaction started a partial snapshot instead of failing with a fixed diagnostic'
    vm = FeedVm(addon, sample(640), frames=False)
    assert len(vm.messages) == 16, 'ordinary startup batch is not bounded'
    assert vm.second() == 16 and vm.second() == 10
    assert len(vm.messages) == 42 and vm.runtime.eval(b'__second==nil and __unregistered==1'), 'ordinary timer cannot finish the largest transaction within two ticks'

    for invalid in (
        b'CBReturnData.publicationSequence=1',
        b'CBReturnData.publicationSession=string.rep("A",32);CBReturnData.publicationSequence=1',
        b'CBReturnData.publicationSession=string.rep("a",32);CBReturnData.publicationSequence=9007199254740992',
        b'CBReturnData.publicationSession=string.rep("b",32);CBReturnData.publicationSequence=1.5',
        b'CBReturnData.rows[641]={id="too-many"}',
        b'CBReturnData.rows[2]={id="sparse"};CBReturnData.rows[1]=nil',
        b'CBReturnData.bad=function()end',
        b'CBReturnData.rows[1].bad=CBReturnData.rows[1]',
        b'CBReturnData.rows[1].bad=0/0',
        b'for i=1,901 do CBReturnData.rows[1]["key"..i]=true end',
        b'local t={};CBReturnData.bad=t;for i=1,9 do t.child={};t=t.child end',
    ):
        vm = FeedVm(addon, sample(), invalid=invalid)
        assert not vm.messages and vm.runtime.eval(b'__frame==nil and __second==nil'), 'malformed snapshot published a partial transaction'
        logs = plain(vm.runtime.globals()[b'__logs'])
        assert logs in ({}, {1: b'CBRETURN|FEED_PREPARE_FAILED'}), 'invalid snapshot emitted an unsafe diagnostic'
    vm = FeedVm(addon, sample(), invalid=b'CBReturnData.bad=string.rep("x",200001)')
    assert not vm.messages and plain(vm.runtime.globals()[b'__logs']) == {1: b'CBRETURN|FEED_PREPARE_FAILED'}, \
        'oversized snapshot was silently dropped or exposed payload data in diagnostics'
    print('PASS: formless feed resources, reference Lua5.1 syntax, full build fingerprint, independent 0/1/16/17/640-row assembly, sixteen-event ordinary startup/timer budget and two-tick completion with frame APIs present or absent and reject-before-begin validation')

    for failure in (b'__sendFailure="throw"', b'__sendFailure="false"'):
        vm = FeedVm(addon, sample(640), invalid=failure)
        assert not vm.messages and vm.runtime.eval(b'__second==nil and __frame==nil and __unregistered==1')
        assert plain(vm.runtime.globals()[b'__logs']) == {1: b'CBRETURN|FEED_SEND_FAILED'}, 'send failure lost its bounded fixed-code diagnostic'
    for failure in (b'__registerFailure="throw"', b'__registerFailure="false"', b'common.RegisterEventHandler=nil'):
        vm = FeedVm(addon, sample(), invalid=failure)
        assert not vm.messages and vm.runtime.eval(b'__second==nil and __frame==nil')
        assert plain(vm.runtime.globals()[b'__logs']) == {1: b'CBRETURN|FEED_REGISTER_FAILED'}, 'registration failure lost its fixed-code diagnostic'
    print('PASS: failed/false send and failed/false/missing timer registration stop cleanly and emit only allowlisted codes without payloads or exception text')



MAIN_ADAPTER = r"""
-- The game exposes bit, while the reference Lua5.1 compiler fixture does not.
bit={band=function(left,right)
  local result,place=0,1
  for index=1,32 do
    if left%2==1 and right%2==1 then result=result+place end
    left=math.floor(left/2);right=math.floor(right/2);place=place*2
  end
  return result
end}
ADDON_STATE_NOT_INITED=4701;ADDON_STATE_NOT_LOADED=4723
ADDON_STATE_LOADING=4739;ADDON_STATE_LOADED=4751
ADDON_STATE_UNLOADING=4783;ADDON_STATE_RELOADING=4799
local feedState=ADDON_STATE_LOADED
local nativeWrites={}
local originalMain=mainForm
local ownerDestroyed=false
for _,control in pairs(w) do function control:Enable(value) self.enabled=value end end
local watched={}
local function watch(item)
  if watched[item] then return end;watched[item]=true
  for _,method in ipairs({'SetPlacementPlain','SetFormat','SetVal','SetTextStyle','Show','SetVariant','SetBackgroundTexture','SetFade'}) do
    local original=item[method]
    if type(original)=='function' then
      item[method]=function(self,...)
        local key=item:GetName()..'.'..method
        nativeWrites[key]=(nativeWrites[key] or 0)+1
        return original(self,...)
      end
    end
  end
end
Global=function(name,value) rawset(_G,name,value) end
local nowMs=1000000
common.GetLocalDateTimeMs=function() return nowMs end
common.GetAddonInfo=function(name)
  assert(name=='UserAddon/LB_Allods_ChatBridgeFeed','refresh queried the main addon instead of the feed')
  return {managed=true,state=feedState}
end
common.StateReloadManagedAddon=function(name)
  if name=='UserAddon/LB_Allods_ChatBridge' then
    -- Model the engine ownership loss immediately, before any later frame
    -- can rescue cached icons or access an idealized retained main Form.
    ownerDestroyed=true;mainForm=nil;__primaryDestroyed();return
  end
  assert(name=='UserAddon/LB_Allods_ChatBridgeFeed','three-second refresh reloaded an unrelated addon')
  assert(feedState==ADDON_STATE_LOADED,'reload requested in a nonloaded state')
  __reloadFeed(name,false)
end
common.StateLoadManagedAddon=function(name)
  assert(name=='UserAddon/LB_Allods_ChatBridgeFeed','load targeted an unrelated addon')
  assert(feedState==ADDON_STATE_NOT_INITED or feedState==ADDON_STATE_NOT_LOADED,'load requested in a transitional state')
  feedState=ADDON_STATE_LOADED;__reloadFeed(name,true)
end
common.StateUnloadManagedAddon=function() error('normal refresh explicitly unloads an addon') end
saved={fontSize=22,showOriginal=false,showNickname=false,showChannel=true,
  theme='native',displayVersion=5,inlineVersion=1,clearedIds={},partX=0.02,partY=0.12}
local firstRow=itemRow(4101,'Sword');firstRow.id='persistent-icon'
CBReturnData={revision='primaryInitial',capture=true,auto=true,assistantConnected=true,
  provider='mymemory',refreshSeconds=3,historyLimit=80,rowOrder='oldest-first',
  publishedAtMs=nowMs,gameClockConfirmed=true,gamePublishedAtMs=nowMs,
  channelRevision=0,settingsRevision=0,observedChannels={},hiddenChannels={},rows={firstRow}}
local originalData=CBReturnData
assert(loadfile(__CONVERSATIONS__))()
assert(loadfile(__CAPTURE__))()
assert(loadfile(__BRIDGE__))()
frames()
assert(type(events.SCRIPT_LB_CHATBRIDGE_DATA)=='function','persistent receiver is not an official cross-addon event handler')
assert(#icons()==1,'primary native icon did not render before the lifecycle check')
for _,entry in ipairs(logs) do assert(entry~='CBRETURN|RENDER_FAILED','primary harness hid a render failure') end
local stableIcons={}
local stableTitle,stableText,stablePlacement
local function checkpoint()
  frames()
  stableIcons={}
  for _,icon in ipairs(icons()) do stableIcons[#stableIcons+1]={object=icon,texture=icon.texture,placement=copy(icon.placement)} end
  stableTitle=w.Title.values.value;stableText=renderedLine(w.Line1);stablePlacement=copy(mainForm.placement)
  watch(mainForm);watch(w.Title)
  for name,item in pairs(w) do
    if name:match('^Line%d+$') or name:match('^ItemIcon') then watch(item) end
  end
  nativeWrites={}
end
__checkpoint=checkpoint
__snapshot=function() return CBReturnData end
__assertOwner=function()
  assert(not ownerDestroyed and mainForm==originalMain,'three-second refresh destroyed the primary native owner before any frame')
end
__assertStable=function()
  __assertOwner()
  assert(mainForm==originalMain,'feed reload recreated the native main form')
  assert(CBReturnData==originalData,'feed commit replaced the capture/display shared data reference')
  assert(w.Title.values.value==stableTitle and renderedLine(w.Line1)==stableText,'heartbeat altered title or rich text')
  for key,value in pairs(stablePlacement) do assert(mainForm.placement[key]==value,'heartbeat moved/resized main window') end
  local current=icons();assert(#current==#stableIcons,'heartbeat removed a native item icon')
  for index,entry in ipairs(stableIcons) do
    assert(current[index]==entry.object and rawequal(current[index].texture,entry.texture),'heartbeat recreated/retextured the native icon')
    for key,value in pairs(entry.placement) do assert(current[index].placement[key]==value,'heartbeat moved a native item icon') end
  end
  for key in pairs(nativeWrites) do error('heartbeat wrote native main/title/text/icon API: '..key) end
end
__receive=function(name,value)
  assert(name=='SCRIPT_LB_CHATBRIDGE_DATA' and events[name],'wrong cross-addon dispatch')
  return events[name](value)
end
__advanceSecond=function(elapsed)
  elapsed=elapsed or 1000
  nowMs=nowMs+elapsed;worldMs=worldMs+elapsed;playMs=playMs+elapsed
  events.EVENT_SECOND_TIMER{elapsedMs=elapsed,timeMs=nowMs}
end
__drain=frames
__identity=function() return CBReturnData==originalData and mainForm==originalMain end
__setFeedState=function(value) feedState=value end
__now=function() return nowMs end
__latencyLabel=function()
  if w.Title.visible then return w.Title.values.value end
  if w.BrandSubtitle.visible then return w.BrandSubtitle.values.value end
end
__rendered=function() return renderedLine(w.Line1) end
__visibleChat=function()
  local lines={}
  for i=1,32 do
    local line=w['Line'..i]
    if line and line.visible then lines[#lines+1]=renderedLine(line) end
  end
  return table.concat(lines,'\n')
end
__statusView=function()
  local values={}
  for index=1,8 do
    local item=w[index==1 and 'Status' or ('Status'..index)]
    if item.visible then values[#values+1]=item.values.value or '' end
  end
  if w.ReaderStatus.visible then return {text=w.ReaderStatus.values.button_label or '',format=(w.ReaderStatus.textAttributes or {}).color or '',compact=true} end
  return {text=table.concat(values,' '),format=w.Status.format or '',compact=false}
end
__useFullStatus=function()
  for i=1,120 do local name,value=debug.getupvalue(reactions.button_click,i);if name=='reader' then value.features.tightLayout=false;break end end
  reactions.button_click{widget=w.Compact};reactions.button_click{widget=w.Compact}
end
local healthyStatusFormat=w.Status.SetFormat
__failStatusFormat=function()
  w.Status.SetFormat=function() error('fixture native status format failure') end
end
__restoreStatusFormat=function() w.Status.SetFormat=healthyStatusFormat end
__readerInputChanged=function()
  local handler=reactions.reader_input_changed
  if handler then handler{widget=w.ReaderInput} end
end
local heldTooltip=nil
__startTooltip=function()
  heldTooltip=visibleLinks()[1];assert(heldTooltip,'persistent tooltip fixture has no visible native link')
  hover(heldTooltip,true);assertTooltip(heldTooltip,4101)
end
__stopTooltip=function() assert(heldTooltip);hover(heldTooltip,false);heldTooltip=nil end
__tooltipView=function()
  return {shown=tooltips[#tooltips] and tooltips[#tooltips].show==true,calls=#tooltips,
    sameLink=heldTooltip~=nil and visibleLinks()[1]~=nil and heldTooltip.object==visibleLinks()[1].object}
end
__click=function(name)
  local menuActions={Settings=true,Clear=true,Compact=true,ReaderSearch=true,ViewPlayers=true,ViewSystem=true,ViewNpc=true,ViewCombat=true}
  if menuActions[name] and not w[name].visible then
    local closingSettings=name=='Settings' and w.FontDown.visible
    assert(w.ReaderTools.visible,'Feed fixture action has no More entry: '..name)
    reactions.button_click{widget=w.ReaderTools};assert(w[name].visible,'More lost action '..name)
    if closingSettings then reactions.button_click{widget=w.ReaderClose};return end
  end
  reactions.button_click{widget=w[name]}
end
__composeInput=function(value)
  w.ComposeInput:SetText(value);reactions.compose_changed{widget=w.ComposeInput}
end
__composeView=function()
  return {record=globalConfigs.LB_Allods_ChatBridgeCompose or {},input=w.ComposeInput:GetText(),
    enabled=w.ComposeInput.enabled,translateEnabled=w.ComposeTranslate.enabled,
    cancel=w.ComposeCancel.visible,label=w.ComposeTranslate.values.button_label,
    message=w.ComposeState.values.value}
end
__providerView=function()
  return {record=saved,label=w.ProviderNext.values.button_label,enabled=w.ProviderNext.enabled,
    warning=w.ServiceAlert.values.value,warningVisible=w.ServiceAlert.visible}
end
__readerView=function()
  return {record=((avatarSections[avatarKey] or {}).LB_Allods_ChatBridgeReader or {}),
    input=w.ReaderInput:GetText(),hint=w.ReaderHint.values.value}
end
__focusDetail=function(focus)
  function w.ReaderInput:IsFocused() return self.focus==true end
  w.ReaderInput:SetFocus(focus)
end
__openMessage=function()
  for index=1,32 do
    if w['ReaderRow'..index].visible then reactions.button_click{widget=w['ReaderRow'..index]};return end
  end
  error('no visible message action target')
end
__logCount=function(prefix)
  local count=0;for _,line in ipairs(logs) do if line:find(prefix,1,true)==1 then count=count+1 end end;return count
end
__startDrag=function()
  events.EVENT_DND_PICK_ATTEMPT{srcId=77,kbFlags=KBF_ALT,posX=100,posY=100}
  events.EVENT_DND_DRAG_TO{srcId=77,kbFlags=KBF_ALT,posX=180,posY=140}
  assert(w.DragHandle.picked,'lifecycle fixture did not begin an actual native drag')
end
__dropDrag=function() events.EVENT_DND_DROP_ATTEMPT{srcId=77} end
__pairAcrossFeed=function(richFirst)
  local before=#logs
  local function plain() events.EVENT_CHAT_MESSAGE{sender='Pair',msg='one line',chatType=CHAT_TYPE_PARTY} end
  local function rich() events.EVENT_CHAT_MESSAGE_WITH_OBJECTS{sender='Pair',messages={[0]={text='one line'}},chatType=CHAT_TYPE_PARTY} end
  if richFirst then rich() else plain() end
  reactions.button_click{widget=w.Refresh}
  nowMs=nowMs+200
  if richFirst then plain() else rich() end
  CBReturnFlushCapture()
  local count=0
  for i=before+1,#logs do if logs[i]:match('^CBRETURN|CHAT6|') then count=count+1 end end
  return count
end
__captureLine=function(body)
  local before=#logs
  events.EVENT_CHAT_MESSAGE{sender='Persistent',msg=body,chatType=CHAT_TYPE_PARTY}
  CBReturnFlushCapture()
  local count,line=0,nil
  for index=before+1,#logs do
    if logs[index]:find('CBRETURN|CHAT6|',1,true)==1 then count=count+1;line=logs[index] end
  end
  return count,line
end
__capture=function() return (__captureLine('capture stays in the primary VM')) end
checkpoint()
"""


class TwoAddonHost:
    def __init__(self, addon):
        self.addon = Path(addon)
        self.main, _ = new_runtime()
        self.feed = None
        self.feed_loads = self.feed_reloads = self.primary_destroyed = 0
        self.delivery_sequence = 0
        self.main.globals()[b'__reloadFeed'] = self.reload_feed
        self.main.globals()[b'__primaryDestroyed'] = self.destroy_primary
        # Reuse actual native descriptors and strict icon/metric contracts,
        # but none of the old tests' same-VM Bridge.lua reload loops.
        text = test_display.HARNESS.split("CBReturnData={revision='fixture'", 1)[0]
        text += test_display.ITEM_HARNESS.split('local function unlinked(', 1)[0]
        text += test_item_icons.ICON_HARNESS.split('-- The earlier sparse layout had no two-item cap', 1)[0]
        text += MAIN_ADAPTER
        text = text.replace('__FORM__', fixture.widget_expression(self.addon / 'MainForm.(WidgetForm).xdb', load_labels=True))
        text = text.replace('__BRIDGE__', fixture.literal((self.addon / 'Bridge.lua').as_posix()))
        text = text.replace('__CONVERSATIONS__', fixture.literal((self.addon / 'ChatConversations.lua').as_posix()))
        text = text.replace('__CAPTURE__', fixture.literal((self.addon / 'ChatCapture.lua').as_posix()))
        self.main.execute(text.encode('ascii'))
        self.published = self.snapshot()

    def destroy_primary(self):
        self.primary_destroyed += 1

    def snapshot(self):
        return plain(self.main.globals()[b'__snapshot']())

    def call(self, name, *arguments):
        return self.main.globals()[name.encode('ascii')](*arguments)

    def view(self, name):
        return plain(self.call(name))

    def commit(self, payload=None, revision=None):
        self.delivery_sequence += 1
        payload = deepcopy(self.snapshot() if payload is None else payload)
        payload[b'revision'] = revision or ('control-%d' % self.delivery_sequence).encode('ascii')
        payload[b'publishedAtMs'] = max(payload.get(b'publishedAtMs', 0), self.call('__now'))
        for event in packets(self.addon, payload):
            self.deliver(event)
        self.call('__drain')
        assert self.snapshot()[b'revision'] == payload[b'revision'], 'control transaction did not commit in the persistent primary VM'
        assert self.call('__identity') and self.primary_destroyed == 0
        return payload

    def deliver(self, event):
        self.main.globals()[b'__receive'](EVENT, lua_table(self.main, event))

    def reload_feed(self, name, first_load):
        assert name == SOURCE
        if first_load:
            self.feed_loads += 1
        else:
            self.feed_reloads += 1
        # This overwrites and drops the old VM and all of its registered timer
        # callbacks. No main Form/context is present or shared in the new VM.
        self.feed = FeedVm(self.addon, self.published, self.deliver)

    def finish_feed(self):
        assert self.feed is not None, 'normal timer did not request a feed refresh'
        self.feed.drain()
        self.main.globals()[b'__drain']()

    def heartbeat(self, revision):
        self.published = self.snapshot()
        self.published[b'revision'] = revision
        self.published[b'publishedAtMs'] = self.main.globals()[b'__now']() + 3000
        self.published[b'gamePublishedAtMs'] = self.published[b'publishedAtMs']
        before = self.feed_reloads
        for _ in range(3):
            self.main.globals()[b'__advanceSecond']()
        assert self.feed_reloads == before + 1, 'three-second polling stopped or reloaded an unexpected addon'
        self.finish_feed()
        assert self.snapshot()[b'revision'] == revision, 'fresh feed transaction was not committed'
        self.main.globals()[b'__assertStable']()


def packets(addon, payload):
    return FeedVm(addon, payload).drain()


def verify_persistent_window(addon):
    for rich_first in (True, False):
        pair_host = TwoAddonHost(addon)
        assert pair_host.call('__pairAcrossFeed', rich_first) == 1, 'feed refresh split one source pair into two capture IDs'
        assert pair_host.feed_reloads == 1, 'pairing regression never crossed an actual feed reload'
    host = TwoAddonHost(addon)
    for sequence in range(1, 7):
        host.heartbeat(('heartbeat-%d' % sequence).encode('ascii'))
    assert host.feed_reloads == 6 and host.feed_loads == 0
    assert host.main.globals()[b'__identity'](), 'separate VM transaction broke primary reference ownership'
    print('PASS: six real three-second feed VM replacements leave primary Form/reference/title/rich text/native icon instances, textures and placements untouched, with zero native writes to those objects')

    large_payload = sample(16, b'large-feed-transaction')
    for row in large_payload[b'rows'].values():
        row[b'zh'] = b'x' * 14000
    large_host = TwoAddonHost(addon)
    large_host.commit(large_payload, b'large-feed-transaction')
    assert large_host.snapshot()[b'rows'] == large_payload[b'rows'], 'receiver rejected a complete adaptively-partitioned snapshot'

    baseline = host.snapshot()
    candidate = deepcopy(baseline)
    candidate[b'revision'] = b'atomic-candidate'
    candidate[b'rows'][1][b'zh'] = b'7265706C61636564'
    events = packets(addon, candidate)
    host.deliver(events[0])
    host.deliver(events[1])
    assert host.snapshot() == baseline, 'uncommitted rows changed visible/source data'
    host.main.globals()[b'__assertStable']()
    host.deliver(events[-1])
    assert host.snapshot()[b'revision'] == b'atomic-candidate' and host.snapshot()[b'rows'][1][b'zh'] == b'7265706C61636564'
    assert host.main.globals()[b'__identity']() and host.main.globals()[b'__rendered']().find(b'replaced') >= 0
    host.main.globals()[b'__checkpoint']()

    # Each case has its own transaction identity and keeps the previous data
    # and native objects intact. Messages cross VM boundaries as copied data.
    baseline = host.snapshot()
    for sequence, mutation in enumerate((
        'missing_rows', 'missing_commit', 'duplicate_rows', 'out_of_order',
        'source', 'target', 'protocol', 'revision', 'wrong_counts', 'nested_row',
        'too_many_keys', 'too_deep', 'oversized_string', 'stale_clock',
    ), 1):
        candidate = deepcopy(baseline)
        candidate[b'revision'] = ('rejected-%d' % sequence).encode('ascii')
        candidate[b'rows'] = sample(17)[b'rows']
        transaction = packets(addon, candidate)
        if mutation == 'missing_rows':
            transaction.pop(1)
        elif mutation == 'missing_commit':
            transaction.pop()
        elif mutation == 'duplicate_rows':
            transaction.insert(2, deepcopy(transaction[1]))
        elif mutation == 'out_of_order':
            transaction[1], transaction[2] = transaction[2], transaction[1]
        elif mutation in ('source', 'target', 'protocol'):
            for event in transaction:
                event[mutation.encode('ascii')] = 999 if mutation == 'protocol' else b'UserAddon/Unrelated'
        elif mutation == 'revision':
            transaction[1][b'revision'] = b'other-transaction'
        elif mutation == 'wrong_counts':
            transaction[-1][b'rowCount'] += 1
        elif mutation == 'nested_row':
            transaction[1][b'rows'][1][b'bad'] = {b'nested': True}
        elif mutation == 'too_many_keys':
            transaction[1][b'padding'] = {index: True for index in range(1, 902)}
        elif mutation == 'too_deep':
            nested = transaction[0]
            for _ in range(9):
                nested[b'padding'] = {}
                nested = nested[b'padding']
        elif mutation == 'oversized_string':
            transaction[0][b'padding'] = b'x' * 200001
        elif mutation == 'stale_clock':
            transaction[0][b'meta'][b'publishedAtMs'] -= 1
        for event in transaction:
            host.deliver(event)
        assert host.snapshot() == baseline, 'malformed/incomplete transaction changed live data: ' + mutation
        host.main.globals()[b'__assertStable']()
    print('PASS: atomic commit, same-table capture/display ownership and unchanged live data for incomplete, duplicate, misordered, spoofed, stale, nested/oversized and mismatched transactions')

    # Recovery after an invalid transaction, actual capture's local reference
    # and unloaded-feed loading are observable through official event paths.
    candidate = deepcopy(baseline)
    candidate[b'revision'] = b'capture-paused'
    candidate[b'capture'] = False
    candidate[b'auto'] = False
    for event in packets(addon, candidate):
        host.deliver(event)
    assert host.main.globals()[b'__capture']() == 0, 'capture still uses stale capture=true after snapshot mutation'
    candidate[b'revision'] = b'captureResumed'
    candidate[b'capture'] = candidate[b'auto'] = True
    for event in packets(addon, candidate):
        host.deliver(event)
    assert host.main.globals()[b'__capture']() >= 1, 'persistent capture did not resume through its original data reference'
    host.main.globals()[b'__checkpoint']()
    host.published = host.snapshot()
    host.published[b'revision'] = b'feed-loaded-again'
    host.main.globals()[b'__setFeedState'](4723)
    for _ in range(3):
        host.main.globals()[b'__advanceSecond']()
    assert host.feed_loads == 1, 'unloaded feed was not loaded through the official managed-addon API'
    host.finish_feed()
    assert host.snapshot()[b'revision'] == b'feed-loaded-again' and host.main.globals()[b'__identity']()
    print('PASS: transaction recovery, real ChatCapture pause/resume through stable shared data, and managed feed load/reload routing with nonstandard runtime enum values')


def verify_publication_order(addon):
    host = TwoAddonHost(addon)
    base = host.snapshot()
    a, b = b'a' * 32, b'b' * 32

    def batch(session, seq, revision, wall):
        candidate = deepcopy(base)
        candidate.update({b'publicationSession': session, b'publicationSequence': seq,
                          b'revision': revision, b'publishedAtMs': wall})
        candidate[b'rows'][1][b'zh'] = revision.hex().upper().encode('ascii')
        result = packets(addon, candidate)
        assert all(p[b'publicationSession'] == session and p[b'publicationSequence'] == seq for p in result)
        return result

    def deliver(items):
        for packet in items:
            host.deliver(packet)

    first = batch(a, 40, b'first', 2000000)
    rolled = batch(a, 41, b'rolled', 1900000)
    deliver(first); deliver(rolled); deliver(first)
    assert host.snapshot()[b'revision'] == b'rolled', 'new sequence was lost to clock rollback or replaced by a replay'
    old = batch(a, 42, b'sameRevision', 2200000)
    new = batch(b, 1, b'sameRevision', 1800000)
    deliver(old[:1]); deliver(new[:1]); deliver(old); deliver(new[1:])
    assert host.snapshot()[b'publicationSession'] == b and host.snapshot()[b'publicationSequence'] == 1
    deliver(batch(a, 99, b'retired', 3000000))
    deliver(packets(addon, {**base, b'revision': b'downgrade', b'publishedAtMs': 4000000}))
    assert host.snapshot()[b'revision'] == b'sameRevision', 'retired or legacy writer replaced a committed ordered publisher'
    next_pub = batch(b, 3, b'next', 1700000)
    deliver(next_pub[:1]); deliver(batch(b, 2, b'olderInFlight', 4000000))
    malformed_begin = deepcopy(first[0]); malformed_begin[b'meta'][b'oversize'] = b'x' * 200001
    host.deliver(malformed_begin); deliver(next_pub[1:])
    assert host.snapshot()[b'revision'] == b'next', 'out-of-order begin or chunks destroyed the newer staged publication'
    repeat = batch(b, 3, b'next', 1600000)
    repeat[0][b'meta'][b'capture'] = False
    deliver(repeat)
    assert host.snapshot()[b'capture'] is True, 'duplicate sequence reapplied mutable content'
    print('PASS: ordered publication accepts UTC rollback, survives helper rollover, rejects old runs/chunks, duplicate content and legacy downgrade')


def verify_control_receipts(addon):
    host = TwoAddonHost(addon)
    host.call('__click', b'Compose')
    original = '准备出发。'.encode('gbk')
    host.call('__composeInput', original)
    host.call('__click', b'ComposeTranslate')
    state = host.view('__composeView')
    first = state[b'record'][b'pendingId']
    assert len(first) == 32 and not state[b'enabled'] and state[b'cancel']
    assert host.call('__logCount', b'CBRETURN|COMPOSE|') == 1
    for phase, label in ((b'queued', '翻译处理中'), (b'processing', '翻译处理中'), (b'ready', '等待填入')):
        payload = host.snapshot()
        payload.update({b'composeRequestId': first, b'composeState': phase,
                        b'composeLanguage': b'ru', b'composeInputGbk': original.hex().upper().encode('ascii')})
        host.commit(payload)
        state = host.view('__composeView')
        assert state[b'record'][b'pendingId'] == first and not state[b'enabled'] and state[b'cancel']
        assert state[b'input'] == original and state[b'label'] == label.encode('gbk'), 'persistent compose lost its phase or source'
        assert host.call('__logCount', b'CBRETURN|COMPOSE|') == 1, 'compose receipt replayed a user request'
    payload = host.snapshot()
    payload.update({b'composeState': b'complete', b'composeMessageGbk': b'446F6E652E'})
    host.commit(payload)
    state = host.view('__composeView')
    assert b'pendingId' not in state[b'record'] and state[b'enabled'] and state[b'translateEnabled'] and not state[b'cancel']
    assert state[b'input'] == original and state[b'message'] == b'Done.' and state[b'label'] == '翻译并填入'.encode('gbk')
    host.call('__composeInput', '请等待队友。'.encode('gbk'))
    host.call('__click', b'ComposeTranslate')
    second = host.view('__composeView')[b'record'][b'pendingId']
    assert second != first
    # An old terminal response must not unlock a newer pending request.
    host.commit(payload)
    assert host.view('__composeView')[b'record'][b'pendingId'] == second
    payload = host.snapshot()
    payload.update({b'composeRequestId': second, b'composeState': b'failed', b'composeMessageGbk': b'4661696C65642E'})
    host.commit(payload)
    state = host.view('__composeView')
    assert b'pendingId' not in state[b'record'] and state[b'enabled'] and not state[b'cancel'] and state[b'message'] == b'Failed.'
    assert host.call('__logCount', b'CBRETURN|COMPOSE|') == 2
    print('PASS: queued/processing/ready/complete/failed compose receipts update one live VM, keep the original draft, clear terminal pending state and reject stale IDs without duplicate requests')

    host = TwoAddonHost(addon)
    for sequence, provider in enumerate((b'google', b'free', b'deepseek', b'mymemory'), 1):
        host.call('__click', b'Settings')
        host.call('__click', b'ProviderNext')
        state = host.view('__providerView')
        request = state[b'record'][b'providerRequestRevision']
        assert state[b'record'][b'providerRequested'] == provider
        payload = host.snapshot()
        payload.update({b'provider': provider, b'providerAckRevision': b'wrong-request'})
        host.commit(payload)
        assert host.view('__providerView')[b'record'][b'providerRequestRevision'] == request, 'unrelated provider acknowledgement cleared the pending switch'
        payload[b'providerAckRevision'] = request
        payload[b'providerAckRequestId'] = state[b'record'][b'providerRequestId']
        host.commit(payload)
        state = host.view('__providerView')
        assert state[b'record'][b'provider'] == provider and b'providerRequested' not in state[b'record'] and b'providerRequestRevision' not in state[b'record']
        host.call('__click', b'Settings')
        assert host.view('__providerView')[b'enabled'], 'same-VM provider receipt left selection locked'
        host.call('__click', b'Settings')
    assert host.call('__logCount', b'CBRETURN|PROVIDER|') == 4
    print('PASS: full provider cycle and exact-revision acknowledgements unlock settings in the same primary VM, including DeepSeek-to-first-provider wraparound')

    # Explicit actions cannot wait for a 60-second history refresh. In
    # particular, the clipboard acknowledgement has a 20-second deadline.
    host = TwoAddonHost(addon)
    payload = host.snapshot()
    payload.update({b'refreshSeconds': 60, b'rows': sample()[b'rows'], b'clipboardSession': b'b' * 32,
                    b'clipboardGamePublishedAtMs': host.call('__now')})
    host.commit(payload, b'longInterval')
    host.call('__click', b'Settings')
    host.call('__click', b'ProviderNext')
    request = host.view('__providerView')[b'record']
    host.published = host.snapshot()
    host.published.update({b'revision': b'newProvider', b'provider': b'google', b'providerAckRevision': b'longInterval',
                           b'providerAckRequestId': request[b'providerRequestId']})
    for _ in range(3):
        host.call('__advanceSecond')
    assert host.feed_reloads == 1 and b'providerRequested' not in host.view('__providerView')[b'record'], 'slow history polling blocked service switch'
    host.call('__openMessage')
    host.call('__click', b'ReaderCopyOriginal')
    request = host.view('__readerView')[b'record'][b'clipboard']
    host.published.update({b'revision': b'copied', b'clipboardRequestId': request[b'id'], b'clipboardState': b'copied'})
    for _ in range(3):
        host.call('__advanceSecond')
    assert host.feed_reloads == 2 and host.view('__readerView')[b'record'][b'clipboard'][b'state'] == b'copied'
    for _ in range(20):
        host.call('__advanceSecond')
    assert host.feed_reloads == 2, 'control requests permanently overrode normal polling'
    assert host.call('__logCount', b'CBRETURN|PROVIDER|') == 1 and host.call('__logCount', b'CBRETURN|CLIPBOARD|') == 1

    host = TwoAddonHost(addon)
    payload = host.snapshot()
    payload.update({b'capture': False, b'auto': False, b'assistantConnected': False,
                    b'gameClockConfirmed': False, b'gamePublishedAtMs': 0})
    payload[b'rows'] = sample()[b'rows']
    host.commit(payload)
    for _ in range(65):
        host.call('__advanceSecond')
    assert host.feed_reloads == 0, 'paused clipboard freshness fixture unexpectedly polled a feed'
    payload = host.snapshot()
    payload.update({b'clipboardSession': b'a' * 32,
                    b'clipboardGamePublishedAtMs': host.call('__now')})
    host.commit(payload)
    host.call('__advanceSecond')
    host.call('__openMessage')
    host.call('__click', b'ReaderCopyOriginal')
    state = host.view('__readerView')
    request = state[b'record'][b'clipboard']
    assert request[b'state'] == b'pending' and request[b'mode'] == b'original'
    assert host.call('__logCount', b'CBRETURN|CLIPBOARD|') == 1, 'fresh receipt after 65 seconds was aged from primary startup'
    payload = host.snapshot()
    payload.update({b'clipboardRequestId': request[b'id'], b'clipboardState': b'copied',
                    b'clipboardGamePublishedAtMs': host.call('__now')})
    host.commit(payload)
    state = host.view('__readerView')
    assert state[b'record'][b'clipboard'][b'state'] == b'copied'
    assert state[b'hint'] == '已复制到剪贴板。'.encode('gbk') and state[b'input'] == b'original'
    assert host.call('__logCount', b'CBRETURN|CLIPBOARD|') == 1, 'clipboard receipt replayed copy'
    print('PASS: fresh clipboard capability after 65-second primary uptime uses its new receipt anchor, permits an explicit request while paused and consumes its response in the same VM')

    host = TwoAddonHost(addon)
    baseline = host.snapshot()
    baseline_text = host.call('__rendered')
    host.call('__startDrag')
    pending = deepcopy(baseline)
    pending[b'publishedAtMs'] += 1
    pending[b'rows'] = sample()[b'rows']
    pending[b'rows'][1][b'zh'] = b'70656E64696E672D41'
    for event in packets(addon, {**pending, b'revision': b'drag-pending-A'}):
        host.deliver(event)
    assert host.snapshot()[b'revision'] == b'drag-pending-A', 'active drag blocked status/data synchronization'
    assert host.call('__rendered') == baseline_text, 'data update interrupted the dragged native content'
    assert host.call('__identity') and host.primary_destroyed == 0
    host.call('__dropDrag')
    latest = deepcopy(pending)
    latest[b'publishedAtMs'] += 1
    latest[b'rows'][1][b'zh'] = b'6C61746573742D42'
    host.commit(latest, b'drag-latest-B')
    assert host.call('__rendered').find(b'latest-B') >= 0
    host.call('__advanceSecond')
    assert host.snapshot()[b'revision'] == b'drag-latest-B' and host.call('__rendered').find(b'latest-B') >= 0, 'deferred A rolled back a newer B on the next timer'
    print('PASS: drag immediately applies snapshot A data while deferring native content; drop plus newer B cannot be rolled back by a deferred snapshot')




def verify_independent_polling(addon):
    def confirmed(host):
        view = host.view('__statusView')
        assert (b'0xFF79D9AE' if view[b'compact'] else b'0xFF72D5A4') in view[b'format'], 'fresh independently-polled status stopped confirming the helper'
        assert '连接未确认'.encode('gbk') not in view[b'text']

    host = TwoAddonHost(addon)
    host.call('__click', b'Settings')
    host.call('__checkpoint')
    for sequence in range(8):
        host.heartbeat(('settings-live-%d' % sequence).encode('ascii'))
        confirmed(host)
    assert host.feed_reloads == 8, 'settings open for 24 seconds suspended status polling'
    host.call('__click', b'Settings')
    print('PASS: settings can stay open for 24 seconds while all eight timed feed transactions refresh genuine clock acknowledgements without repainting native reader content')


    host = TwoAddonHost(addon)
    host.main.execute(b'CBReturnCaptureTick=function() error("fixture persistent capture callback failure") end')
    for sequence in range(6):
        host.heartbeat(('capture-callback-recovery-%d' % sequence).encode('ascii'))
        confirmed(host)
    assert host.feed_reloads == 6 and host.call('__identity'), 'a failing capture callback disabled the independent status/data transport'
    assert host.call('__logCount', b'CBRETURN|TIMER_CAPTURE_FAILED') >= 1, 'isolated capture callback failure lost its fixed diagnostic'
    print('PASS: eighteen consecutive capture-timer exceptions cannot starve six feed polls, renewals of genuine helper receipts, or the retained primary UI owner')


    host = TwoAddonHost(addon)
    payload = host.snapshot()
    payload.update({b'queueState': b'processing', b'queueCount': 2,
                    b'processingStartedAtMs': host.call('__now') - 5000,
                    b'oldestWaitSeconds': 17})
    host.call('__useFullStatus')
    host.commit(payload, b'fault-ui-baseline')
    host.call('__checkpoint')
    host.call('__failStatusFormat')
    for sequence in range(6):
        host.heartbeat(('status-callback-recovery-%d' % sequence).encode('ascii'))
    assert host.feed_reloads == 6 and host.call('__identity'), 'persistent native status formatting failures disabled independent data polls'
    failures = host.call('__logCount', b'CBRETURN|TIMER_UI_FAILED')
    assert 1 <= failures <= 2, 'native UI failure diagnostic was missing or not rate limited'
    host.call('__restoreStatusFormat')
    host.call('__advanceSecond')
    confirmed(host)
    assert '已用'.encode('gbk') + b'24' + '秒'.encode('gbk') in host.view('__statusView')[b'text'], 'native status did not recover its current queue timer after the formatting API recovered'
    print('PASS: eighteen seconds of native status SetFormat exceptions preserve all six polls and the UI owner, limit diagnostics, then restore a genuinely fresh current queue display')

    host = TwoAddonHost(addon)
    # A click or editor reaction every second must not keep moving the
    # transport deadline. Source publications are advanced once per interval.
    for sequence in range(8):
        host.published = host.snapshot()
        host.published.update({b'revision': ('interacting-%d' % sequence).encode('ascii'),
                               b'publishedAtMs': host.call('__now') + 3000,
                               b'gamePublishedAtMs': host.call('__now') + 3000})
        before = host.feed_reloads
        for _ in range(3):
            host.call('__click', b'Settings')
            host.call('__readerInputChanged')
            host.call('__advanceSecond')
        assert host.feed_reloads == before + 1, 'frequent clicks/input postponed the independent polling deadline'
        host.finish_feed()
        confirmed(host)
    assert host.feed_reloads == 8 and host.call('__identity')
    print('PASS: one click and editor reaction every second cannot starve eight consecutive three-second feed polls')

    host = TwoAddonHost(addon)
    host.call('__click', b'Compose')
    original = '不要打断正在输入的中文草稿。'.encode('gbk')
    host.call('__composeInput', original)
    host.call('__checkpoint')
    for sequence in range(6):
        host.heartbeat(('typing-live-%d' % sequence).encode('ascii'))
        assert host.view('__composeView')[b'input'] == original, 'status polling overwrote a draft which was not submitted'
        confirmed(host)
    print('PASS: an open unsubmitted compose editor keeps its exact draft through eighteen seconds of independent data synchronization')

    host = TwoAddonHost(addon)
    host.call('__click', b'Settings')
    host.call('__click', b'ProviderNext')
    request = host.view('__providerView')[b'record'][b'providerRequestRevision']
    # ProviderNext already closes settings and returns to the message links.
    host.call('__startTooltip')
    before = host.view('__tooltipView')
    baseline_text = host.call('__rendered')
    payload = host.snapshot()
    payload.update({b'provider': b'google', b'providerAckRevision': request,
                    b'providerAckRequestId': host.view('__providerView')[b'record'][b'providerRequestId']})
    payload[b'rows'][1][b'zh'] = b'6E6577207472616E736C6174696F6E'
    host.commit(payload, b'tooltip-provider-ack')
    assert host.snapshot()[b'provider'] == b'google', 'tooltip delayed the current provider data'
    assert b'providerRequested' not in host.view('__providerView')[b'record'], 'tooltip delayed a matching provider acknowledgement'
    state = host.view('__tooltipView')
    assert state[b'shown'] and state[b'sameLink'] and state[b'calls'] == before[b'calls'], 'data/receipt synchronization disturbed native tooltip bindings'
    assert host.call('__rendered') == baseline_text and host.call('__identity'), 'tooltip snapshot rebuilt the protected native content'
    host.call('__stopTooltip')
    host.call('__advanceSecond')
    assert b'new translation' in host.call('__rendered'), 'ending tooltip interaction did not render the latest received content'
    print('PASS: active equipment tooltip permits immediate provider data and exact request acknowledgement while retaining its native link and deferring changed content until mouse leave')

    host = TwoAddonHost(addon)
    # Feed transport success alone must not renew an unchanged helper receipt.
    # Repeatedly deliver exactly the initial publication, as if the EXE died.
    for _ in range(6):
        before = host.feed_reloads
        for _ in range(3):
            host.call('__advanceSecond')
        assert host.feed_reloads == before + 1
        host.finish_feed()
    view = host.view('__statusView')
    assert ('未确认' if view[b'compact'] else '连接未确认').encode('gbk') in view[b'text'] and (b'0xFFFF6666' if view[b'compact'] else b'0xFFFF8787') in view[b'format'], 're-reading an unchanged publication falsely kept a dead helper connected'
    assert host.call('__identity')
    print('PASS: successful feed reloads with no new helper publication still expire after the real receipt lease and remain red')


def verify_receipts(addon):
    # A slow transaction still has to acknowledge its publication before the
    # periodic five-second log pulse, and must not add its runtime to every poll.
    host = TwoAddonHost(addon)
    payload = host.snapshot()
    payload.update({b'refreshSeconds': 7, b'publicationSession': b'c' * 32,
                    b'publicationSequence': 1, b'gameHeartbeatAtMs': 0})
    host.published = host.commit(payload, b'handshake')
    host.published.update({b'revision': b'slowArrival', b'publicationSequence': 2})
    receive = host.deliver
    host.deliver = None
    for _ in range(7):
        host.call('__advanceSecond')
    assert host.feed_reloads == 1
    host.deliver = receive
    transaction = host.feed.messages
    for event in transaction[:-1]:
        receive(event)
    for _ in range(2):
        host.call('__advanceSecond')
    receipt = b'CBRETURN|SESSION|slowArrival|'
    assert host.call('__logCount', receipt) == 0, 'a partial Feed transaction was acknowledged'
    receive(transaction[-1])
    assert host.call('__logCount', receipt) == 1, 'complete idle snapshot waited for another timer to acknowledge delivery'
    for event in transaction:
        receive(event)
    assert host.call('__logCount', receipt) == 1, 'duplicate publication produced a second immediate acknowledgement'
    for _ in range(5):
        host.call('__advanceSecond')
    assert host.feed_reloads == 2, 'time spent receiving a slow batch drifted into the next polling interval'

    # The first enabled snapshot after a helper restart may request a long
    # interval. Collect its first echo promptly, then respect that interval.
    host = TwoAddonHost(addon)
    payload = host.snapshot()
    payload.update({b'refreshSeconds': 60, b'publicationSession': b'd' * 32,
                    b'publicationSequence': 1, b'gameHeartbeatAtMs': 0,
                    b'assistantConnected': False, b'gameClockConfirmed': False, b'gamePublishedAtMs': 0})
    host.published = host.commit(payload, b'restarting')
    now = host.call('__now')
    host.published.update({b'revision': b'restarted', b'publicationSequence': 2,
                           b'gameHeartbeatAtMs': now, b'assistantConnected': True,
                           b'gameClockConfirmed': True, b'gamePublishedAtMs': now + 1000})
    for _ in range(3):
        host.call('__advanceSecond')
    assert host.feed_reloads == 1 and b'3000 ms' in host.call('__latencyLabel'), 'first echo delayed by the long refresh setting'
    host.call('__click', b'ReaderStatus')
    original = host.view('__readerView')
    assert b'3000 ms' in original[b'hint'], 'connection detail omitted the measured round trip'
    host.call('__advanceSecond')
    assert '1 秒前测得'.encode('gbk') in host.view('__readerView')[b'hint'], 'sample age froze while reading connection detail'
    for _ in range(58):
        host.call('__advanceSecond')
    assert host.feed_reloads == 1, 'connection handshake shortened the selected steady-state refresh interval'
    host.call('__advanceSecond')
    assert host.feed_reloads == 2
    host.call('__focusDetail', True)
    for _ in range(11):
        host.call('__advanceSecond')
    expired = host.view('__readerView')
    assert '连接未确认'.encode('gbk') in expired[b'hint'] and b'3000 ms' not in expired[b'hint'], 'open detail retained a stale connection'
    assert expired[b'input'] == original[b'input'], 'status updates interrupted a focused copy field'
    host.call('__focusDetail', False)
    host.call('__advanceSecond')
    assert '连接未确认'.encode('gbk') in host.view('__readerView')[b'input'], 'copyable status stayed stale after focus left'
    sent = host.call('__now')
    host.call('__advanceSecond')
    host.published.update({b'publicationSequence': 3, b'gameHeartbeatAtMs': sent,
                           b'gamePublishedAtMs': sent, b'publishedAtMs': sent})
    host.commit(host.published, b'again')
    recovered = host.view('__readerView')
    assert b'1000 ms' in recovered[b'hint'] and '连接未确认'.encode('gbk') not in recovered[b'input'], 'open detail missed a fresh recovery'
    host.call('__click', b'ReaderClose')
    print('PASS: immediate complete-only receipts, slow transfers, prompt restart echo, live detail aging and recovery with copy focus preserved')


def verify_slow_sync(addon):
    # A first part, a lost transaction and the retry can span the normal
    # publication lifetime. Only a complete commit can acknowledge new data.
    for recover in (True, False):
        host = TwoAddonHost(addon)
        base = host.call('__now')
        calls = []
        host.main.globals()[b'__reloadFeed'] = lambda *_: calls.append(host.call('__now') - base)
        current = host.snapshot()
        current.update({b'publicationSession': b'a' * 32, b'publicationSequence': 1,
                        b'gameHeartbeatAtMs': 0, b'refreshSeconds': 7})
        host.commit(current, b'initial')

        def advance(second):
            while host.call('__now') < base + second * 1000:
                host.call('__advanceSecond')

        def transaction(seq, sent, written):
            current.update({b'revision': ('slow%d' % seq).encode(), b'publicationSequence': seq,
                            b'gameHeartbeatAtMs': base + sent * 1000,
                            b'gamePublishedAtMs': base + written * 1000, b'publishedAtMs': base + written * 1000})
            return packets(addon, current)

        advance(7)
        first = transaction(2, 5, 5)
        host.deliver(first[0])
        advance(10)
        for event in first[1:]:
            host.deliver(event)
        assert b'5000 ms' in host.call('__latencyLabel')
        advance(19)
        assert calls == [7000, 14000, 19000], 'the lost poll was not retried once'
        second = transaction(3, 15, 18)
        host.deliver(second[0])
        advance(23)
        assert host.snapshot()[b'revision'] == b'slow2' and not host.call('__logCount', b'CBRETURN|SESSION|slow3|')
        assert '同步中'.encode('gbk') in host.view('__statusView')[b'text'], 'slow retry was shown as a disconnect'
        assert b'5000 ms' in host.call('__latencyLabel'), 'in-progress retry cleared the last measured sample'
        host.call('__click', b'ReaderStatus')
        hint = host.view('__readerView')[b'hint']
        assert '上次'.encode('gbk') in hint and '13 秒前测得'.encode('gbk') in hint, 'old sample not explicitly dated'
        host.call('__click', b'ReaderClose')
        host.call('__click', b'Compact')
        assert b'5000ms' in host.call('__latencyLabel') and '上次'.encode('gbk') in host.call('__latencyLabel')
        host.deliver(second[1])
        if recover:
            host.deliver(second[-1])
            assert b'8000ms' in host.call('__latencyLabel') and '上次'.encode('gbk') not in host.call('__latencyLabel')
            assert host.call('__logCount', b'CBRETURN|SESSION|slow3|') == 1
        else:
            advance(28)
            assert b'5000ms' not in host.call('__latencyLabel'), 'partial data renewed an expired lease'
            host.call('__click', b'Compact')
            assert '未确认'.encode('gbk') in host.view('__statusView')[b'text']
            assert host.snapshot()[b'revision'] == b'slow2'
    print('PASS: delayed retries show a dated sample until commit, without acknowledging partial data or hiding an outage')


def verify_recovery(addon):
    # A loaded client can coalesce several seconds into one event. Counting
    # callbacks would send a pulse every twenty seconds and expire the sample.
    host = TwoAddonHost(addon)
    start = host.call('__logCount', b'CBRETURN|HEARTBEAT|')
    for _ in range(6):
        host.call('__advanceSecond', 4000)
    assert host.call('__logCount', b'CBRETURN|HEARTBEAT|') == start + 3, 'slow timer callbacks starved heartbeat sampling'

    # A real begin packet is progress, even if it arrives near the timeout.
    host = TwoAddonHost(addon)
    receive = host.deliver
    host.deliver = None
    host.published[b'revision'] = b'lateBegin'
    for _ in range(7):
        host.call('__advanceSecond')
    host.deliver = receive
    packets = host.feed.messages
    receive(packets[0])
    host.call('__advanceSecond')
    for event in packets[1:]:
        receive(event)
    assert host.feed_reloads == 1 and host.snapshot()[b'revision'] == b'lateBegin', 'late begin packet was discarded while still making progress'

    # A managed reload returning success does not guarantee that its events
    # reached this VM. Losing even one transaction must not cost another poll
    # interval, especially with the slowest user-selectable refresh.
    for period in (2, 3, 60):
        host = TwoAddonHost(addon)
        payload = host.snapshot()
        payload[b'refreshSeconds'] = period
        host.commit(payload, b'before-loss')
        host.call('__click', b'Compose')
        draft = '保留未发送的草稿'.encode('gbk')
        host.call('__composeInput', draft)
        host.published = host.snapshot()
        host.published[b'revision'] = b'interrupted'
        receive = host.deliver
        host.deliver = None
        for _ in range(period):
            host.call('__advanceSecond')
        host.deliver = receive
        assert host.feed_reloads == 1
        if period == 3:
            # Simulate a transaction cut off after the first packet.
            host.deliver(host.feed.messages[0])
        assert host.snapshot()[b'revision'] == b'before-loss'
        host.published.update({b'revision': b'recovered', b'gamePublishedAtMs': host.call('__now'),
                               b'publishedAtMs': host.call('__now')})
        for _ in range(5):
            host.call('__advanceSecond')
        assert host.feed_reloads == 2, f'no timely recovery after missing Feed commit (period {period})'
        host.finish_feed()
        assert host.snapshot()[b'revision'] == b'recovered' and host.call('__identity')
        assert host.view('__composeView')[b'input'] == draft and host.call('__logCount', b'CBRETURN|COMPOSE|') == 0
        assert b'0xFF79D9AE' in host.view('__statusView')[b'format']
        for _ in range(period - 1):
            host.call('__advanceSecond')
        assert host.feed_reloads == 2, 'recovered feed ignored the configured interval'
        host.call('__advanceSecond')
        assert host.feed_reloads == 3

    host = TwoAddonHost(addon)
    receive = host.deliver
    host.deliver = None
    for _ in range(3):
        host.call('__advanceSecond')
    host.deliver = receive
    before = host.call('__logCount', b'CBRETURN|HEARTBEAT|')
    host.call('__advanceSecond', 42000)
    assert host.feed_reloads == 2 and host.call('__logCount', b'CBRETURN|HEARTBEAT|') == before + 1, \
        'returning from a long loading screen did not request a fresh probe and recover the stalled feed'
    host.finish_feed()
    assert '未确认'.encode('gbk') in host.view('__statusView')[b'text'], 'late old data reopened a stale connection'

    # The installer briefly exposes an inert placeholder before the first
    # helper snapshot. Loading both game modules then must self-bootstrap.
    host = TwoAddonHost(addon)
    active = host.snapshot()
    host.commit({b'capture': False, b'auto': False, b'rows': {}}, b'empty')
    host.published = active
    for _ in range(3):
        host.call('__advanceSecond')
    assert host.feed_reloads == 1, 'empty installer snapshot stranded the game with automatic refresh off'
    host.finish_feed()
    assert host.snapshot()[b'capture'] and host.call('__identity')
    host.commit({b'capture': False, b'auto': False, b'rows': {}}, b'manual')
    for _ in range(15):
        host.call('__advanceSecond')
    assert host.feed_reloads == 1, 'bootstrap changed intentional manual refresh behavior'
    host = TwoAddonHost(addon)
    payload = host.snapshot()
    payload.update({b'refreshSeconds': 60, b'capture': False, b'assistantConnected': False,
                    b'gameClockConfirmed': False, b'gamePublishedAtMs': 0, b'gameHeartbeatAtMs': 0})
    host.commit(payload, b'paused')
    for _ in range(6):
        host.call('__advanceSecond')
    assert host.feed_reloads == 1 and host.snapshot()[b'capture'], 'paused helper waited a full minute to look for resume'
    print('PASS: lost/partial transaction, delayed timer, 42s suspension, paused resume and installer startup order recover without touching the draft or rebuilding the primary VM')


def verify_forbidden_frame_regression(addon, folder):
    mutant = Path(folder) / 'ForbiddenFrameMutant'
    shutil.copytree(addon, mutant)
    source = mutant / 'Feed.lua'
    text = source.read_text(encoding='ascii')
    registration = 'local registered,result=pcall(common.RegisterEventHandler,feed.onSecond,"EVENT_SECOND_TIMER")'
    startup = 'if feed.timerRegistered then feed.pump(16) else report("FEED_REGISTER_FAILED") end'
    assert text.count(registration) == 1 and text.count(startup) == 1, 'forbidden frame mutation target changed'
    text = text.replace(registration,
        'local registered,result=pcall(advEvent.RegisterEventHandler,feed,feed.onSecond,"SCRIPT_LOCAL_LB_CHATBRIDGE_FEED_FRAME",nil,{frame=true})')
    text = text.replace(startup, 'if not feed.timerRegistered then report("FEED_REGISTER_FAILED") end')
    source.write_text(text, encoding='ascii')
    vm = FeedVm(mutant, sample(640))
    assert not vm.messages and vm.runtime.eval(b'__frame~=nil and __second==nil'), 'negative mutant did not restore the old frame-send route'
    vm.frame()
    assert vm.runtime.eval(b'__forbiddenFrameSends==1'), 'fixture did not enforce the official user-addon frame event restriction'
    assert not vm.messages, 'forbidden frame producer published a transaction'
    try:
        vm.drain()
    except AssertionError as error:
        assert 'frame callback' in str(error), str(error)
    else:
        raise AssertionError('forbidden frame-send mutation passed the ordinary-event fixture')
    print('PASS: portable old frame-pump mutation actually hits the official SendUserModsEvent prohibition and cannot deliver a transaction; normal producer never registers a frame callback')


def verify_destructive_reload_regression(addon, folder):
    mutant = Path(folder) / 'PrimaryReloadMutant'
    shutil.copytree(addon, mutant)
    source = mutant / 'Bridge.lua'
    text = source.read_text(encoding='ascii')
    target = 'pcall(operation,feed.name)'
    assert text.count(target) == 1, 'destructive lifecycle mutation target changed'
    source.write_text(text.replace(target, 'pcall(common.StateReloadManagedAddon,"UserAddon/LB_Allods_ChatBridge")', 1), encoding='ascii')
    host = TwoAddonHost(mutant)
    for _ in range(3):
        host.call('__advanceSecond')
    assert host.primary_destroyed == 1 and host.feed_reloads == 0, 'old self-reload mutation did not destroy its primary owner'
    # Fail on native owner loss before draining any feed/icon frame. A cache
    # repair in a surviving old test VM cannot make this regression pass.
    try:
        host.call('__assertOwner')
    except Exception as error:
        assert 'destroyed the primary native owner before any frame' in str(error), str(error)
    else:
        raise AssertionError('destructive primary reload incorrectly passed the lifecycle fixture')
    print('PASS: portable negative mutation restores primary self-reload and is rejected for immediate native owner destruction before any frame/cache repair')


def main():
    with tempfile.TemporaryDirectory(prefix='cb-persistent-feed-') as folder:
        addon = build_package.generate_addon(Path(folder) / 'Addon')
        verify_generation_and_producer(addon)
        verify_persistent_window(addon)
        verify_publication_order(addon)
        verify_control_receipts(addon)
        verify_independent_polling(addon)
        verify_receipts(addon)
        verify_slow_sync(addon)
        verify_recovery(addon)
        verify_destructive_reload_regression(addon, folder)
        verify_forbidden_frame_regression(addon, folder)
    print('PASS: separate Lua5.1 VM lifecycle contracts only; game raster/engine reload observations remain an explicit live-game validation step.')


if __name__ == '__main__':
    main()
