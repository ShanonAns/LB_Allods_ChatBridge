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
__frame=nil;__second=nil;__unregistered=0
common={
  GetAddonSysName=function() return 'UserAddon/LB_Allods_ChatBridgeFeed' end,
  SendUserModsEvent=function(name,value) __send(name,value) end,
  RegisterEventHandler=function(fn,name)
    assert(name=='EVENT_SECOND_TIMER' and not __second,'unexpected fallback event')
    __second=fn
  end,
  UnRegisterEventHandler=function(fn,name)
    assert(name=='EVENT_SECOND_TIMER' and __second==fn,'wrong fallback unregister identity')
    __second=nil;__unregistered=__unregistered+1
  end,
}
advEvent={
  RegisterEventHandler=function(context,fn,name,filter,flags)
    assert(type(context)=='table' and type(fn)=='function' and filter==nil
      and flags.frame==true and name=='SCRIPT_LOCAL_LB_CHATBRIDGE_FEED_FRAME','wrong feed frame signature')
    assert(not __frame,'duplicate feed frame handler')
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
        self.max_per_frame = 0
        self.deliver = deliver
        self.runtime.globals()[b'__send'] = self.send
        self.runtime.execute(FEED_HOST.encode('ascii'))
        if not frames:
            self.runtime.execute(b'advEvent=nil')
        self.runtime.globals()[b'CBReturnData'] = lua_table(self.runtime, payload)
        if invalid:
            self.runtime.execute(invalid)
        self.runtime.execute((Path(addon) / 'Feed.lua').read_bytes())

    def send(self, event_name, payload):
        assert event_name == EVENT, 'feed sent an unexpected native event'
        event = plain(payload)
        measure_event(event)
        assert event[b'protocol'] == 1 and event[b'source'] == SOURCE and event[b'target'] == TARGET
        self.messages.append(event)
        if self.deliver:
            self.deliver(event)

    def frame(self):
        before = len(self.messages)
        self.runtime.execute(b'if __frame then __frame.fn(__frame.context,16,1000) end')
        emitted = len(self.messages) - before
        self.max_per_frame = max(self.max_per_frame, emitted)
        assert emitted <= 4, 'feed exceeded four event/row batches in a frame'
        return emitted

    def drain(self):
        for _ in range(12):
            if not self.runtime.eval(b'__frame~=nil'):
                break
            self.frame()
        assert self.runtime.eval(b'__frame==nil'), 'bounded feed did not finish/unregister'
        assert self.runtime.eval(b'__unregistered') == 1, 'completed feed retained a callback'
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
    assert build_package.preflight_addon_lua(addon) == ('Initial.lua', 'ChatCapture.lua', 'Bridge.lua'), 'preflight changed its primary contract'
    assert HERE / 'DataFeed.lua' in build_package.build_dependencies(), 'build fingerprint omitted the actual feed source'

    for count in (0, 1, 16, 17, 640):
        vm = FeedVm(addon, sample(count))
        assert not vm.messages, 'frame transport sent an unbounded startup transaction'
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
    vm = FeedVm(addon, sample(640), frames=False)
    assert len(vm.messages) == 16, 'fallback startup batch is not bounded'
    vm.runtime.execute(b'__second();__second()')
    assert len(vm.messages) == 42 and vm.runtime.eval(b'__second==nil and __unregistered==1'), 'fallback cannot finish before the next three-second reload'

    for invalid in (
        b'CBReturnData.rows[641]={id="too-many"}',
        b'CBReturnData.rows[2]={id="sparse"};CBReturnData.rows[1]=nil',
        b'CBReturnData.bad=function()end',
        b'CBReturnData.rows[1].bad=CBReturnData.rows[1]',
        b'CBReturnData.rows[1].bad=0/0',
        b'CBReturnData.bad=string.rep("x",200001)',
        b'for i=1,901 do CBReturnData.rows[1]["key"..i]=true end',
        b'local t={};CBReturnData.bad=t;for i=1,9 do t.child={};t=t.child end',
    ):
        vm = FeedVm(addon, sample(), invalid=invalid)
        assert not vm.messages and vm.runtime.eval(b'__frame==nil and __second==nil'), 'malformed snapshot published a partial transaction'
    print('PASS: formless feed resources, reference Lua5.1 syntax, full build fingerprint, independent 0/1/16/17/640-row assembly, four-event frame budget, bounded timer fallback and reject-before-begin validation')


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
CBReturnData={revision='primary-initial',capture=true,auto=true,assistantConnected=true,
  provider='mymemory',refreshSeconds=3,historyLimit=80,rowOrder='oldest-first',
  publishedAtMs=nowMs,gameClockConfirmed=true,gamePublishedAtMs=nowMs,
  channelRevision=0,settingsRevision=0,observedChannels={},hiddenChannels={},rows={firstRow}}
local originalData=CBReturnData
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
__advanceSecond=function()
  nowMs=nowMs+1000;worldMs=worldMs+1000;playMs=playMs+1000
  events.EVENT_SECOND_TIMER()
end
__drain=frames
__identity=function() return CBReturnData==originalData and mainForm==originalMain end
__setFeedState=function(value) feedState=value end
__now=function() return nowMs end
__rendered=function() return renderedLine(w.Line1) end
__click=function(name) reactions.button_click{widget=w[name]} end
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
__openMessage=function()
  for index=1,12 do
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
__capture=function()
  local before=#logs
  events.EVENT_CHAT_MESSAGE{sender='Persistent',msg='capture stays in the primary VM',chatType=CHAT_TYPE_PARTY}
  CBReturnFlushCapture()
  local count=0
  for index=before+1,#logs do if logs[index]:find('CBRETURN|CHAT6|',1,true)==1 then count=count+1 end end
  return count
end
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
        # This overwrites and drops the old VM and all of its registered frame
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
    host = TwoAddonHost(addon)
    for sequence in range(1, 7):
        host.heartbeat(('heartbeat-%d' % sequence).encode('ascii'))
    assert host.feed_reloads == 6 and host.feed_loads == 0
    assert host.main.globals()[b'__identity'](), 'separate VM transaction broke primary reference ownership'
    print('PASS: six real three-second feed VM replacements leave primary Form/reference/title/rich text/native icon instances, textures and placements untouched, with zero native writes to those objects')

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
    candidate[b'revision'] = b'capture-resumed'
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
        host.commit(payload)
        state = host.view('__providerView')
        assert state[b'record'][b'provider'] == provider and b'providerRequested' not in state[b'record'] and b'providerRequestRevision' not in state[b'record']
        host.call('__click', b'Settings')
        assert host.view('__providerView')[b'enabled'], 'same-VM provider receipt left selection locked'
        host.call('__click', b'Settings')
    assert host.call('__logCount', b'CBRETURN|PROVIDER|') == 4
    print('PASS: full provider cycle and exact-revision acknowledgements unlock settings in the same primary VM, including DeepSeek-to-first-provider wraparound')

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
    host.call('__startDrag')
    pending = deepcopy(baseline)
    pending[b'publishedAtMs'] += 1
    pending[b'rows'] = sample()[b'rows']
    pending[b'rows'][1][b'zh'] = b'70656E64696E672D41'
    for event in packets(addon, {**pending, b'revision': b'drag-pending-A'}):
        host.deliver(event)
    assert host.snapshot() == baseline, 'feed commit interrupted an active native drag'
    host.call('__dropDrag')
    latest = deepcopy(pending)
    latest[b'publishedAtMs'] += 1
    latest[b'rows'][1][b'zh'] = b'6C61746573742D42'
    host.commit(latest, b'drag-latest-B')
    assert host.call('__rendered').find(b'latest-B') >= 0
    host.call('__advanceSecond')
    assert host.snapshot()[b'revision'] == b'drag-latest-B' and host.call('__rendered').find(b'latest-B') >= 0, 'deferred A rolled back a newer B on the next timer'
    print('PASS: drag defers snapshot A; drop plus direct commit B supersedes A before the next timer, preserving the newer data and UI')


def verify_destructive_reload_regression(addon, folder):
    mutant = Path(folder) / 'PrimaryReloadMutant'
    shutil.copytree(addon, mutant)
    source = mutant / 'Bridge.lua'
    text = source.read_text(encoding='ascii')
    target = 'common.StateReloadManagedAddon(feed.name)'
    assert text.count(target) == 1, 'destructive lifecycle mutation target changed'
    source.write_text(text.replace(target, 'common.StateReloadManagedAddon("UserAddon/LB_Allods_ChatBridge")', 1), encoding='ascii')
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
        verify_control_receipts(addon)
        verify_destructive_reload_regression(addon, folder)
    print('PASS: separate Lua5.1 VM lifecycle contracts only; game raster/engine reload observations remain an explicit live-game validation step.')


if __name__ == '__main__':
    main()
