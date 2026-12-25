"""Offline real-Lua regression for reader tools; never accesses a live game."""
from pathlib import Path
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import build_package
import test_display
import test_support as fixture

HERE = Path(__file__).resolve().parent

HARNESS = r'''
Global=function(name,value) _G[name]=value end
local configs,avatarConfigs={},{}
local function deep(value)
  if type(value)~='table' then return value end
  local result={};for key,item in pairs(value) do result[key]=deep(item) end;return result
end
userMods.GetGlobalConfigSection=function(name) return deep(configs[name]) end
userMods.SetGlobalConfigSection=function(name,value)
  assert(name~='LB_Allods_ChatBridgeDisplay','DISPLAY must not save to global settings')
  configs[name]=deep(value)
end
userMods.GetAvatarConfigSection=function(name) return deep(avatarConfigs[name]) end
userMods.SetAvatarConfigSection=function(name,value) avatarConfigs[name]=deep(value) end
local w=mainForm.children
assert(not w.Previous and not w.Next,'removed older/newer buttons remain in native resources')
local function hex(value) return (value:gsub('.',function(c) return string.format('%02X',c:byte()) end)) end
local function row(id,text,channel,kind)
  return {id='msg-'..id,sourceId=hex('capture:'..id),channel=channel or CHAT_TYPE_PARTY,
    who=hex('Alice'),orig=hex(text or ('original-'..id)),zh=hex('translated-'..id),
    kind=kind or 'player',direction='in',shard=hex('ShardA'),translationState='ready'}
end
local channelShortcuts={ReaderChannels=true,ReaderSearch=true,ViewPlayers=true,ViewSystem=true,ViewNpc=true,ViewCombat=true,Settings=true,Clear=true,Compact=true}
local function click(name)
  assert(w[name],name)
  if name=='ReaderAllChannels' and not w[name].visible then return click('ViewPlayers') end
  -- Custom channels remain in More; common filters are directly reachable.
  if channelShortcuts[name] and not w[name].visible then
    local closingSettings=name=='Settings' and w.FontDown.visible
    assert(w.ReaderTools.visible,'hidden channel shortcut has no reachable More entry: '..name)
    reactions.button_click{widget=w.ReaderTools}
    assert(w[name].visible,'More did not reveal channel shortcut: '..name)
    if closingSettings then reactions.button_click{widget=w.ReaderClose};assert(not w.FontDown.visible,'More did not close settings');return end
  end
  reactions.button_click{widget=w[name]}
end
local function load()
  local before=#logs;assert(loadfile(__BRIDGE__))()
  for index=before+1,#logs do assert(logs[index]~='CBRETURN|RENDER_FAILED','reader render error') end
end
local function fresh(rows,options)
  options=options or {};configs={};avatarConfigs={};logs={};reloads=0;CBReturnComposeMemory=nil
  avatarConfigs.LB_Allods_ChatBridgeDisplay={showInput=options.showInput~=false,fontSize=22,showOriginal=false,showNickname=true,
    theme='native',displayVersion=3,inlineVersion=1,clearedIds={},partX=.02,partY=.12,
    windowWidth=700,windowHeight=500}
  CBReturnData={revision='reader-fixture',capture=true,auto=options.auto==true,refreshSeconds=2,
    gameEncoding=936,rowOrder='oldest-first',rows=rows,historyLimit=options.historyLimit or 80,observedChannels={CHAT_TYPE_PARTY,CHAT_TYPE_GUILD,CHAT_TYPE_WHISPER}}
  load()
end
local function text()
  local values={}
  for i=1,32 do
    local line=w['Line'..i]
    if line.visible then
      local value=line.values.value or ''
      assert(not value:find('\n',1,true),'reader TextView contains multiple physical lines')
      assert(not line.wrap and not line.ellipsis,'reader line relies on native wrapping or ellipsis')
      values[#values+1]=value
    end
  end
  return table.concat(values,' ')
end
local function flatSelected(name,selected,underline)
  local item=w[name];local caption=item.values.button_label or ''
  local accent=(w.Title.format or ''):match("color='([^']+)'")
  assert(not caption:find('[+]',1,true),'flat tab retained a selection prefix: '..name)
  assert(item.variant==w.Compose.variant+7,'tab does not use the flat theme variant: '..name)
  assert((item.textAttributes.color==accent)==selected,'flat-tab selected color differs: '..name)
  if selected and underline and item.visible then
    local p,q=item.placement,w[underline].placement
    assert(w[underline].visible and q.posX>=p.posX and q.posX+q.sizeX<=p.posX+p.sizeX
      and q.posY>=p.posY and q.posY+q.sizeY<=p.posY+p.sizeY+1,'selected underline is outside its tab: '..name)
  end
end
local function firstText() for i=1,32 do if w['Line'..i].visible then return w['Line'..i].values.value or '' end end end
local function openMessage()
  for i=1,32 do if w['ReaderRow'..i].visible then click('ReaderRow'..i);return end end
  error('no message action target')
end
local function state() return avatarConfigs.LB_Allods_ChatBridgeReader end
local function unreadCount() local n=0;for _ in ipairs(state().unread) do n=n+1 end;return n end
local function unreadNotice(expected)
  assert(not w.UnreadNotice,'removed bottom unread TextView remains in resources')
  local notice=w.ReaderUnread
  assert(notice and notice.resourceType=='WidgetButton','new-message action is not a native button')
  assert(notice:IsVisibleEx() and notice.values.button_label==__NEW_MESSAGES__..expected,'top new-message button lost its exact visible count')
  assert((notice.textAttributes.color=='0xFFFFD166')==(expected>0),'top new-message button attention color differs from its count')
  local p,q=notice.placement,w.Clear.placement
  assert(p.posY==q.posY and p.sizeY==q.sizeY and p.posX+p.sizeX<=q.posX,'new-message button is not independently placed before Clear')
end
local function ticks(n) for i=1,n do events.EVENT_SECOND_TIMER() end end

-- Observe the actual production layout closure, not widget visibility after
-- the work is already done. No debug helpers are installed in the addon.
do
  local history={};for n=1,320 do history[n]=row(n) end
  fresh(history,{historyLimit=320})
  local function up(fn,field)
    for n=1,100 do local key,value=debug.getupvalue(fn,n);if key==field then return value,n end;if not key then break end end
    error('missing layout fixture upvalue '..field)
  end
  local painter=up(reactions.button_click,'render');local wrap,slot=up(painter,'entryPieces');local calls=0
  debug.setupvalue(painter,slot,function(...) calls=calls+1;return wrap(...) end)
  click('Compact');local updated=deep(history);updated[320].zh=hex('newest while collapsed')
  deliverFeedSnapshot{rows=updated}
  assert(CBReturnData.rows[320].zh==updated[320].zh,'compact update did not commit')
  assert(calls==0,'collapsed reader wrapped invisible history')
  click('Compact');assert(calls==1 and text():find('newest while collapsed',1,true),'expanded reader failed its single deferred-row invalidation')
end
-- Stable source IDs dedupe live capture against pending/translated snapshots.
local rows={};for i=1,30 do rows[i]=row(i) end
fresh(rows,{auto=true});assert(unreadCount()==0,'first install marked retained history unread');unreadNotice(0)
click('ScrollTop');assert(firstText():find('translated-1',1,true),'top arrow did not reach the oldest message')
click('ScrollBottom');assert(text():find('translated-30',1,true),'bottom arrow did not reach the latest message')
reactions.reader_wheel_up();local before=firstText();local anchor=state().anchors['all:all'].id
assert(anchor and not state().anchors['all:all'].latest,'older view has no persistent ID anchor')
CBReturnCaptureObserver{id='capture:31',channel=CHAT_TYPE_WHISPER,kind='whisper',direction='in'}
assert(unreadCount()==1 and w.ReaderUnread.values.button_label==__NEW_BADGE__,'unpublished live source became an unclickable unread badge');unreadNotice(0)
CBReturnCaptureObserver{id='capture:31',channel=CHAT_TYPE_WHISPER,kind='whisper',direction='in'}
assert(unreadCount()==1,'duplicate capture callback incremented unread')
rows[#rows+1]=row(31);rows[#rows].translationState='pending';rows[#rows].zh=rows[#rows].orig
ticks(2);assert(reloads==1,'persisted older view suppressed safe managed refresh')
load();assert(firstText()==before and state().anchors['all:all'].id==anchor,'append/reload moved older ID anchor')
assert(unreadCount()==1 and w.ReaderUnread.values.button_label:find('1',1,true),'published snapshot lost its navigable unread badge or recounted live event');unreadNotice(1)
rows[#rows].translationState='ready';rows[#rows].zh=hex('translated-31');load()
assert(firstText()==before and unreadCount()==1,'translation replacement changed anchor/unread count')
click('ReaderUnread');assert(text():find('translated-31',1,true) and unreadCount()==0,'new-message action did not reveal/acknowledge its unread row');unreadNotice(0)
-- Trimming an older anchor is explicit: stay at oldest retained row.
reactions.reader_wheel_up();rows={};for i=50,80 do rows[#rows+1]=row(i) end;CBReturnData.rows=rows;load()
assert(firstText():find('translated-50',1,true),'trimmed anchor jumped to latest instead of oldest retained')
-- A failed anchor save cannot stop the independent Feed or replace the
-- persistent reader VM. A newly published row must retain the live anchor.
click('ScrollBottom')
userMods.SetAvatarConfigSection=function() error('fixture storage unavailable') end
reactions.reader_wheel_up();local reloadBefore=reloads
local anchorText,anchorBefore,readerOwner,dataOwner=firstText(),deep(state().anchors['all:all']),mainForm,CBReturnData
local snapshotRows=deep(CBReturnData.rows);snapshotRows[#snapshotRows+1]=row(81)
local originalFeedReload=common.StateReloadManagedAddon
common.StateReloadManagedAddon=function(name) originalFeedReload(name);deliverFeedSnapshot{rows=snapshotRows} end
ticks(4)
assert(reloads==reloadBefore+2,'failed reader save stopped independent Feed polling')
assert(mainForm==readerOwner and CBReturnData==dataOwner and firstText()==anchorText and state().anchors['all:all'].id==anchorBefore.id and state().anchors['all:all'].part==anchorBefore.part,
  'Feed replaced the reader or moved its in-memory anchor after a save failure')
assert(CBReturnData.rows[#CBReturnData.rows].id=='msg-81','failed anchor save prevented the newest snapshot from committing')
common.StateReloadManagedAddon=originalFeedReload
userMods.SetAvatarConfigSection=function(name,value) avatarConfigs[name]=deep(value) end

-- Clearing a source must acknowledge its unread badge as well as hide its row.
-- Source IDs differ from row IDs and survive delayed translation replacement.
do
  local function pending(channel,kind,id)
    id=id or 31
    CBReturnCaptureObserver{id='capture:'..id,channel=channel or CHAT_TYPE_PARTY,kind=kind or 'player',direction='in'}
    local value=row(id,'clear-unread-'..id,channel,kind);value.translationState='pending';value.zh=value.orig
    CBReturnData.rows[#CBReturnData.rows+1]=value
    return value
  end
  local function olderPlayers()
    local history={};for i=1,30 do history[#history+1]=row(i) end
    fresh(history,{auto=true});click('ViewPlayers');reactions.reader_wheel_up()
  end
  olderPlayers();local value=pending(CHAT_TYPE_WHISPER,'whisper');load()
  assert(unreadCount()==1,'clear-unread fixture already read its new source')
  click('Clear')
  assert(unreadCount()==0 and not text():find('clear-unread-31',1,true),'Clear left an invisible unread source')
  assert(w.ReaderUnread.values.button_label==__NEW_BADGE__,'Clear left the new-message badge caption')
  click('ReaderUnread');load()
  assert(unreadCount()==0,'cleared source unread came back after latest/reload')
  value.translationState='ready';value.zh=hex('replacement-after-clear')
  CBReturnCaptureObserver{id='capture:31',channel=CHAT_TYPE_WHISPER,kind='whisper',direction='in'};load()
  assert(unreadCount()==0 and not text():find('replacement-after-clear',1,true),'translation update or duplicate callback revived cleared unread')
  -- Clearing one category preserves other categories and snapshot-pending live events.
  olderPlayers();pending(CHAT_TYPE_PARTY,'player',31);pending(-10200,'combat',32);pending(-10112,'system',33)
  CBReturnCaptureObserver{id='capture:99',channel=CHAT_TYPE_PARTY,kind='player',direction='in'}
  load();assert(unreadCount()==4,'mixed-category unread fixture differs')
  click('Clear');assert(unreadCount()==3,'Clear acknowledged other categories or unpublished live source')
  local remaining={};for _,entry in ipairs(state().unread) do remaining[entry.id]=true end
  assert(not remaining['capture:31'] and remaining['capture:32'] and remaining['capture:33'] and remaining['capture:99'],'Clear used row IDs or removed unrelated unread')
  load();assert(unreadCount()==3,'reload dropped pending live source or unrelated unread')
  -- An existing 1.2.0 save with a cleared row and stale source unread repairs itself.
  olderPlayers();pending(CHAT_TYPE_PARTY,'player',31);load()
  avatarConfigs.LB_Allods_ChatBridgeDisplay.clearedIds={'msg-31'}
  CBReturnCaptureObserver{id='capture:99',channel=CHAT_TYPE_PARTY,kind='player',direction='in'}
  load();assert(unreadCount()==1 and state().unread[1].id=='capture:99','legacy cleared unread did not repair safely')
  load();assert(unreadCount()==1 and state().unread[1].id=='capture:99','repaired unread was not persisted')
  -- Split display rows share one unread source, just like visible-piece acknowledgement.
  olderPlayers();pending(CHAT_TYPE_PARTY,'player',31)
  local split=row(35,'split-part');split.sourceId=hex('capture:31');CBReturnData.rows[#CBReturnData.rows+1]=split
  load();assert(unreadCount()==1,'split source counted twice');click('Clear');load()
  assert(unreadCount()==0,'Clear left a split source unread')
  -- Settings suppress reader.position, so Clear must persist explicitly.
  olderPlayers();pending(CHAT_TYPE_PARTY,'player',31);load();click('Settings')
  assert(unreadCount()==1,'settings fixture consumed unread')
  click('Clear');assert(unreadCount()==0,'Clear did not save while settings were open')
  load();assert(unreadCount()==0,'settings-open Clear unread survived reload')
end

-- Count only unread sources that can be located in this snapshot and
-- session scope. Live-only pending IDs stay remembered for delayed publish.
do
  local function badge() return w.ReaderUnread.values.button_label end
  local function seed(entries)
    local saved=avatarConfigs.LB_Allods_ChatBridgeReader
    saved.unread=entries
    for _,entry in ipairs(entries) do saved.seen[#saved.seen+1]=entry.id end
    load()
  end
  -- Reproduce the user's first-login screenshot: retained old session plus
  -- a saved orphan, with the current session empty and currentOnly restored.
  mission={GetWorldTimeMs=function() return 2000000 end,GetPlayTimeMs=function() return 0 end}
  local old=row(1);old.session=hex('g-500000-1-1')
  fresh({old},{auto=true})
  avatarConfigs.LB_Allods_ChatBridgeReader.currentOnly=true
  seed({{id='capture:1',channel=CHAT_TYPE_PARTY},{id='orphan:old-login',channel=CHAT_TYPE_WHISPER,private=true}})
  assert(text():find(__SESSION_EMPTY__,1,true) and badge()==__NEW_BADGE__,'empty new login displayed old/orphan unread count')
  assert(unreadCount()==2,'scope filtering discarded retained or snapshot-pending unread state')
  click('ReaderUnread');click('Clear');load();ticks(1)
  assert(state().currentOnly and not text():find('translated-1',1,true) and badge()==__NEW_BADGE__,'latest/Clear/reload revived inaccessible old-login badge or changed session scope')
  -- Switching deliberately to all sessions can still expose retained unread.
  click('ReaderTools');click('ReaderSession')
  assert(text():find('translated-1',1,true) and unreadCount()==1 and badge()==__NEW_BADGE__,'all-session history unavailable or orphan was counted')
  mission=nil
  -- A live ID without a published row never supplies a phantom +1, even
  -- across VM reloads or Clear. Arrival can still be read normally later.
  fresh({},{auto=true})
  CBReturnCaptureObserver{id='capture:7',channel=CHAT_TYPE_PARTY,kind='player',direction='in'}
  assert(unreadCount()==1 and badge()==__NEW_BADGE__,'snapshot-pending source appeared before its body')
  load();click('Clear');assert(unreadCount()==1 and badge()==__NEW_BADGE__,'empty Clear lost pending source or exposed a ghost')
  CBReturnData.rows={row(7)};load()
  assert(text():find('translated-7',1,true) and unreadCount()==0 and badge()==__NEW_BADGE__,'delayed published row lost its normal read acknowledgement')
  -- The default All view hides routine gains and combat. The unread action
  -- must route to an actual row instead of returning to an empty All view.
  for _,sample in ipairs({{-10101,'system','system'}, {-10102,'system','system'}, {-10200,'combat','combat'}}) do
    local value=row(1,nil,sample[1],sample[2]);fresh({value})
    seed({{id='capture:1',channel=sample[1]}})
    assert(unreadCount()==1 and badge():find('1',1,true),'locatable hidden-category source was not counted')
    click('ReaderUnread')
    assert(text():find('translated-1',1,true) and unreadCount()==0 and badge()==__NEW_BADGE__,'hidden-category unread action did not reveal/acknowledge target')
    assert(avatarConfigs.LB_Allods_ChatBridgeDisplay.view==sample[3] and not avatarConfigs.LB_Allods_ChatBridgeDisplay.showRoutine,'unread navigation selected wrong category or changed routine preference')
  end
  -- The first unread determines the dedicated category, even when later
  -- unread sources belong to another category.
  local mixed={};for i=1,30 do mixed[i]=row(i) end
  fresh(mixed);click('ScrollTop')
  mixed[#mixed+1]=row(31,nil,-10200,'combat')
  mixed[#mixed+1]=row(32,nil,-10101,'system');load()
  assert(unreadCount()==2,'mixed latest-category fixture lost unread source')
  click('ReaderUnread')
  assert(text():find('translated-31',1,true) and avatarConfigs.LB_Allods_ChatBridgeDisplay.view=='combat' and unreadCount()==1,'new-message button did not route to the first unread category or preserve later unread')
  -- A click alone is not a read receipt. A hidden or failed body widget
  -- must leave the target available for a second attempt.
  local tail={};for i=1,40 do tail[i]=row(i) end
  fresh(tail,{showInput=false});click('ScrollTop');tail[41]=row(41);load()
  local visible={}
  for i=1,32 do
    local line=w['Line'..i];visible[i]=line.IsVisibleEx
    line.IsVisibleEx=function() return false end
  end
  click('ReaderUnread')
  assert(unreadCount()==1 and badge()==__NEW_MESSAGES__..'1','unread navigation acknowledged a hidden body')
  for i=1,32 do w['Line'..i].IsVisibleEx=visible[i] end
  click('ReaderUnread')
  assert(unreadCount()==0 and text():find('translated-41',1,true),'retry did not reveal and acknowledge the unread body')
  local function lineCount()
    local count=0;for i=1,32 do if w['Line'..i]:IsVisibleEx() then count=count+1 end end;return count
  end
  local normal=lineCount()
  assert(normal>2 and text():find('translated-40',1,true),'a short unread tail left the rest of the reader empty')
  avatarConfigs.LB_Allods_ChatBridgeDisplay.windowHeight=830;load()
  assert(lineCount()>normal and text():find('translated-41',1,true),'growing the window after an unread jump lost the target or left an empty tail')
  reactions.reader_wheel_up()
  assert(not text():find('translated-41',1,true) and text():find('translated-40',1,true),'wheel did not scroll from the displayed tail')
  -- Split rows share one source; navigation targets its first visible row.
  local history={};for i=1,30 do history[#history+1]=row(i) end
  local split=row(35);split.sourceId=hex('capture:1');table.insert(history,2,split)
  fresh(history)
  seed({{id='capture:1',channel=CHAT_TYPE_PARTY}})
  assert(badge():find('1',1,true) and not badge():find('2',1,true) and not text():find('translated-1 ',1,true),'split/older unread fixture was not offscreen or counted twice')
  click('ReaderUnread')
  assert(text():find('translated-1 ',1,true) and unreadCount()==0 and not state().anchors['all:all'].latest,'new-message button did not jump to the first unread split source')
  -- Two new sources with a long first body verify navigation starts at that
  -- unread row while the later source remains unread.
  fresh(history);click('ScrollTop')
  local long=row(36);long.zh=hex(string.rep('long unread body ',100))
  history[#history+1]=long;history[#history+1]=row(37);load()
  assert(unreadCount()==2 and not text():find('translated-37',1,true),'latest-target fixture did not retain two offscreen arrivals')
  click('ReaderUnread')
  assert(text():find('long unread body',1,true) and not text():find('translated-37',1,true)
    and state().anchors['all:all'].id=='msg-36' and not state().anchors['all:all'].latest,
    'new-message button did not position the first unread row')
  -- Legacy newest-first snapshots also target the earliest unread source.
  local newestFirst={};for i=32,1,-1 do
    local value=row(i)
    if i==31 then value.zh=hex(string.rep('first unread long body ',100)) end
    newestFirst[#newestFirst+1]=value
  end
  fresh({});CBReturnData.rowOrder='newest-first';CBReturnData.rows=newestFirst;load()
  click('ScrollTop')
  seed({{id='capture:31',channel=CHAT_TYPE_PARTY},{id='capture:32',channel=CHAT_TYPE_PARTY}})
  assert(unreadCount()==2,'newest-first fixture acknowledged offscreen sources')
  click('ReaderUnread')
  assert(text():find('first unread long body',1,true) and not text():find('translated-32',1,true) and unreadCount()==1,
    'newest-first snapshot selected latest unread or acknowledged an offscreen one')
  -- A source removed by bounded snapshot retention is no longer navigable.
  fresh(history);seed({{id='capture:1',channel=CHAT_TYPE_PARTY}})
  CBReturnData.rows={};load()
  assert(unreadCount()==1 and badge()==__NEW_BADGE__,'trimmed source left a permanent invisible badge')
end

-- A compact panel is not a read receipt. Its title counts published unread
-- sources across managed refreshes, while live-only IDs wait for their body.
do
  local function compactFrame()
    assert(w.Compact.visible and w.Compact.values.button_label==__EXPAND__,'compact panel lost its expand control')
    assert(w.Title.visible and text()=='','compact panel exposed chat rows or hid its title')
    local frame,title,expand=mainForm.placement,w.Title.placement,w.Compact.placement
    assert(frame.sizeX<=360 and frame.sizeY==40,'compact panel retained the expanded dimensions')
    assert(title.sizeX>0 and title.posX+title.sizeX<=expand.posX-7,'compact title overlaps its expand control')
    assert(expand.sizeX>=64 and expand.posX+expand.sizeX<=frame.sizeX-7,'compact expand control escaped its short strip')
    for _,name in ipairs({'ReaderUnread','Page','ScrollTop','ScrollBottom','ScrollBar','ReaderInput','ReaderClose','SettingsTitle','SettingsHint','ProviderNext','ServiceAlert'}) do
      assert(not w[name].visible,'compact panel exposed a hidden reader/settings widget: '..name)
    end
  end
  local function compactCount(expected)
    compactFrame()
    local caption=w.Title.values.value or '';local marker=__NEW_MESSAGES__
    local at=caption:find(marker,1,true)
    local count=at and tonumber(caption:sub(at+#marker):match('^%s*(%d+)')) or nil
    assert(count==expected,'compact title lost its published unread count: expected '..expected)
    if expected>0 then assert((w.Title.format or ''):find("color='0xFFFFD166'",1,true),'compact unread title lost its attention color') end
  end
  fresh({row(1)},{auto=true});click('Compact');compactCount(0)
  assert(unreadCount()==0,'collapsing marked retained history unread')
  for id=2,5 do
    CBReturnCaptureObserver{id='capture:'..id,channel=CHAT_TYPE_PARTY,kind='player',direction='in'}
  end
  compactFrame()
  assert(unreadCount()==4,'hidden live capture lost its unread sources')
  for id=2,5 do CBReturnData.rows[#CBReturnData.rows+1]=row(id) end
  local refreshBefore=reloads;ticks(2)
  assert(reloads==refreshBefore+1,'compact panel suppressed its managed refresh')
  load();compactCount(4)
  assert(unreadCount()==4,'compact refresh acknowledged rows that were never visible')
  -- A published source without a preceding live callback is still counted.
  CBReturnData.rows[#CBReturnData.rows+1]=row(6);load();compactCount(5)
  assert(unreadCount()==5,'snapshot-only arrival was read while compact')
  CBReturnCaptureObserver{id='capture:2',channel=CHAT_TYPE_PARTY,kind='player',direction='in'}
  CBReturnData.rows[2].zh=hex('replacement-2')
  refreshBefore=reloads;ticks(2);assert(reloads==refreshBefore+1,'repeated compact refresh stopped')
  load();load();compactCount(5)
  assert(unreadCount()==5,'duplicate capture, translation replacement or reload changed compact unread count')
  click('Compact')
  assert(w.Line1.visible and text():find('replacement-2',1,true) and text():find('translated-6',1,true),'expanding did not reveal the pending messages')
  assert(unreadCount()==0 and w.ReaderUnread.values.button_label==__NEW_BADGE__,'expanding did not acknowledge the messages actually displayed')

  -- Feed commits continue through settings and modal reader cards without
  -- replacing their native controls or erasing an unsubmitted input value.
  local contexts={
    {name='settings',open=function() click('Settings');assert(w.SettingsTitle.visible,'settings fixture did not open') end},
    {name='tools',open=function() click('ReaderTools');assert(w.ReaderClose.visible,'tools fixture did not open') end},
    {name='search',open=function() click('ReaderSearch');assert(w.ReaderInput.visible,'search fixture did not open') end},
    {name='message',open=function() openMessage();assert(w.ReaderClose.visible,'message fixture did not open') end},
  }
  for _,context in ipairs(contexts) do
    fresh({row(1),row(2)},{auto=true});context.open()
    if context.name=='search' then w.ReaderInput:SetText('unsubmitted-reader-query') end
    local owner,dataOwner,inputOwner=mainForm,CBReturnData,w.ReaderInput
    local inputValue=w.ReaderInput:GetText();local modalVisibility={}
    for _,name in ipairs({'SettingsTitle','ReaderClose','ReaderInput'}) do modalVisibility[name]=w[name].visible end
    local originalReload=common.StateReloadManagedAddon
    common.StateReloadManagedAddon=function(name)
      originalReload(name)
      local snapshot=deep(CBReturnData.rows);snapshot[1].zh=hex('updated-same-reader-source')
      deliverFeedSnapshot{rows=snapshot}
    end
    local before=reloads;ticks(2)
    assert(reloads==before+1,'visible '..context.name..' stopped independent Feed polling')
    assert(mainForm==owner and CBReturnData==dataOwner and w.ReaderInput==inputOwner and w.ReaderInput:GetText()==inputValue,
      'Feed replaced '..context.name..' controls or erased its unsubmitted input')
    for name,visible in pairs(modalVisibility) do assert(w[name].visible==visible,'Feed closed the active '..context.name..' card: '..name) end
    click('Compact');compactFrame()
    CBReturnCaptureObserver{id='capture:3',channel=CHAT_TYPE_PARTY,kind='player',direction='in'}
    CBReturnData.rows[#CBReturnData.rows+1]=row(3)
    ticks(2)
    assert(reloads>before,'collapsing '..context.name..' left automatic refresh blocked')
    load();compactCount(1)
    assert(unreadCount()==1,'collapsed '..context.name..' acknowledged its hidden new row')
    click('Compact')
    assert(w.Line1.visible and not w.ReaderInput.visible and not w.ReaderClose.visible and not w.SettingsTitle.visible,'expanding '..context.name..' restored a stale hidden editor')
    assert(unreadCount()==0,'expanded '..context.name..' left its visible source unread')
    common.StateReloadManagedAddon=originalReload
  end
end

-- The top unread button and paired arrows never draw through settings or a
-- reader modal; closing a card preserves unread state until Bottom reveals it.
do
  local contexts={
    {open=function() click('Settings') end,close=function() click('Settings') end},
    {open=function() click('ReaderTools') end,close=function() click('ReaderClose') end},
    {open=function() click('ReaderSearch') end,close=function() click('ReaderClose') end},
    {open=function() openMessage() end,close=function() click('ReaderClose') end},
  }
  for _,context in ipairs(contexts) do
    local history={};for index=1,30 do history[index]=row(index) end
    fresh(history);click('ScrollTop');history[#history+1]=row(31);load();unreadNotice(1)
    context.open()
    for _,name in ipairs({'ReaderUnread','Page','ScrollTop','ScrollBottom','ScrollBar'}) do
      assert(not w[name]:IsVisibleEx(),'reader navigation leaked into a modal: '..name)
    end
    context.close();unreadNotice(1)
    click('ScrollBottom');assert(text():find('translated-31',1,true) and unreadCount()==0,'bottom arrow did not reveal and acknowledge latest unread source');unreadNotice(0)
  end
end

-- Private views preserve inbound/outbound counterparts and never send.
local inbound=row(1,'inbound',CHAT_TYPE_WHISPER,'whisper')
local outbound=row(2,'outbound',CHAT_TYPE_WHISPER,'whisper');outbound.direction='out';outbound.recipient=hex('Bob')
fresh({row(3,'party'),inbound,outbound,row(4,'guild',CHAT_TYPE_GUILD)},{auto=true})
click('ReaderWhisper')
click('ReaderUnread');assert(state().filter=='whisper' and avatarConfigs.LB_Allods_ChatBridgeDisplay.view=='players' and state().anchors['players:whisper'].latest,'zero-count latest action changed the current channel filter')
assert(text():find('Alice',1,true) and text():find('Bob',1,true) and text():find('->',1,true),'private direction/counterpart lost')
assert(not text():find('translated-3',1,true),'private tab leaked normal player messages')
assert(w.ViewAll.visible and not w.ReaderAllChannels.visible and w.ReaderParty.visible and w.ReaderGuild.visible and w.ReaderWhisper.visible and w.ReaderUnread.visible,'common channel filters or top new-message action are in the wrong place')
click('ReaderTools');assert(not w.ReaderAllChannels.visible and not w.ReaderParty.visible and not w.ReaderGuild.visible and not w.ReaderWhisper.visible and w.ReaderChannels.visible and w.Clear.visible and w.Settings.visible and w.ReaderSearch.visible and not w.ReaderAll,'More did not retain the displaced category/settings actions')
click('ReaderClose');click('ReaderParty');assert(text():find('translated-3',1,true) and not text():find('translated-4',1,true),'party shortcut did not select the party view')
click('ReaderGuild');assert(text():find('translated-4',1,true) and not text():find('translated-3',1,true),'guild shortcut did not select the guild view')
for _,name in ipairs({'ReaderWhisper','ReaderParty','ReaderGuild'}) do
  click(name);click('ReaderAllChannels')
  assert(state().filter=='all' and avatarConfigs.LB_Allods_ChatBridgeDisplay.view=='players','All channels did not restore the complete player view from '..name)
  for id=1,4 do assert(text():find('translated-'..id,1,true),'All channels did not restore retained channel row '..id) end
  assert(w.ViewAll.visible and not w.ReaderAllChannels.visible,'all-channel return did not restore the combined tab')
end
click('ViewPlayers')
click('ReaderChannels');w.ReaderInput:SetText(tostring(CHAT_TYPE_PARTY)..','..tostring(CHAT_TYPE_GUILD));click('ReaderApply')
assert(state().filter=='custom' and text():find('translated-3',1,true) and text():find('translated-4',1,true) and not text():find('translated-1',1,true),'custom combination not applied')
local accepted=state().channels;click('ReaderChannels');w.ReaderInput:SetText('123,not-a-channel');click('ReaderApply')
assert(w.ReaderInput.visible and state().channels==accepted,'invalid channel string mutated saved filters');click('ReaderClose')
click('ViewPlayers');click('ReaderSearch');w.ReaderInput:SetText('outbound');reactions.reader_input_enter()
assert(text():find('translated-2',1,true) and not text():find('translated-1',1,true),'source text search did not filter snapshot')
do
  local originalReload=common.StateReloadManagedAddon
  local owner,dataOwner,searchText,searchPage=mainForm,CBReturnData,text(),w.Page.values.value
  local snapshot=deep(CBReturnData.rows);snapshot[#snapshot+1]=row(5,'outside-the-active-filter')
  common.StateReloadManagedAddon=function(name) originalReload(name);deliverFeedSnapshot{rows=snapshot} end
  reloadBefore=reloads;ticks(5)
  assert(reloads==reloadBefore+2,'active search stopped independent Feed polling')
  assert(mainForm==owner and CBReturnData==dataOwner and text()==searchText and w.Page.values.value==searchPage,
    'Feed replaced the search reader or changed its filtered page')
  assert(CBReturnData.rows[#CBReturnData.rows].id=='msg-5' and not text():find('translated-5',1,true),'new snapshot bypassed the active search filter')
  click('ReaderSearch');assert(w.ReaderInput:GetText()=='outbound','Feed erased the accepted search query');click('ReaderClose')
  common.StateReloadManagedAddon=originalReload
end
click('ReaderUnread');click('ReaderSearch');w.ReaderInput:SetText('Alice');click('ReaderApply');assert(text():find('translated-1',1,true),'player-name search missing')
for _,value in ipairs(logs) do assert(not value:find('CBRETURN|COMPOSE|',1,true),'reader editline emitted compose/send request') end

-- Categories and player shortcuts have distinct meanings. Every category
-- clears transient filters, including another click on the selected Players.
do
  local npc=row(5,'NPCROW',-10003,'npc');npc.zh=npc.orig
  local system=row(6,'SYSTEMROW',-10112,'system');system.zh=system.orig
  local combat=row(7,'COMBATROW',-10200,'combat');combat.zh=combat.orig
  local bob=row(8,'bob party');bob.who=hex('Bob')
  fresh({row(3,'party'),inbound,outbound,bob,npc,system,combat})
  local function shortcut(name,filter)
    click(name)
    assert(avatarConfigs.LB_Allods_ChatBridgeDisplay.view=='players' and state().filter==filter,'shortcut did not select Players: '..name)
    flatSelected('ViewPlayers',true,'ActiveViewTab')
    flatSelected(name,true,'ActiveChannelTab')
  end
  shortcut('ReaderAllChannels','all');shortcut('ReaderWhisper','whisper');click('ViewPlayers')
  assert(state().filter=='all' and text():find('translated-3',1,true) and text():find('translated-8',1,true),'Players did not reset its active channel filter')
  for _,entry in ipairs({{'ViewAll','NPCROW'},{'ViewSystem','SYSTEMROW'},{'ViewNpc','NPCROW'},{'ViewCombat','COMBATROW'}}) do
    shortcut('ReaderWhisper','whisper');click(entry[1])
    assert(state().filter=='all' and text():find(entry[2],1,true),'category retained a hidden private filter: '..entry[1])
    assert(w.ReaderWhisper.values.button_label==__CHANNEL_PRIVATE__,'non-player category changed the private caption');flatSelected('ReaderWhisper',false)
  end
  click('ViewAll');assert(not text():find('COMBATROW',1,true),'combat leaked into Comprehensive')
  click('ReaderChannels');w.ReaderInput:SetText(tostring(CHAT_TYPE_WHISPER));click('ReaderApply');click('ViewSystem')
  assert(text():find('SYSTEMROW',1,true) and state().filter=='all','custom filter blocked a system category')
  click('ViewPlayers');click('ReaderSearch');w.ReaderInput:SetText('not present');click('ReaderApply');click('ViewPlayers')
  assert(text():find('translated-3',1,true),'same-category click did not clear search')
  openMessage();assert(w.ReaderPeer.values.button_label==__CHANNEL_PEER__,'peer action caption is ambiguous');click('ReaderPeer')
  assert(avatarConfigs.LB_Allods_ChatBridgeDisplay.view=='players' and text():find('translated-3',1,true) and not text():find('translated-8',1,true),'peer action did not filter selected player')
  click('ViewPlayers');assert(text():find('translated-8',1,true),'Players did not clear its active peer filter')
  -- Existing non-player category saves must never restore an invisible channel filter.
  for _,view in ipairs({'all','system','npc','combat'}) do
    avatarConfigs.LB_Allods_ChatBridgeDisplay.view=view;state().filter='custom';load()
    assert(state().filter=='all','legacy category restored a hidden player filter: '..view)
  end
  shortcut('ReaderWhisper','whisper');load()
  assert(state().filter=='whisper' and avatarConfigs.LB_Allods_ChatBridgeDisplay.view=='players','player-channel preference did not survive reload')  -- Named NPC/system senders are not player identities. A stale forced
  -- person-action event must not switch them to an empty Players view.
  for _,nonPlayer in ipairs({npc,system,combat}) do
    fresh({nonPlayer});click(nonPlayer==combat and 'ViewCombat' or 'ViewAll');openMessage()
    assert(not w.ReaderPeer.visible,'non-player message offers a person-message action')
    local beforeView=avatarConfigs.LB_Allods_ChatBridgeDisplay.view
    click('ReaderPeer')
    assert(w.ReaderTitle.visible and avatarConfigs.LB_Allods_ChatBridgeDisplay.view==beforeView,'forced non-player person action changed the category')
  end
end

-- Manual fallback always reads the source row, independently of its display.
fresh({row(1,'source body')});openMessage();click('ReaderCopyOriginal')
assert(w.ReaderInput:GetText()=='source body' and w.ReaderInput.visible,'copy original is not selectable exact source')
click('ReaderClose');openMessage();click('ReaderCopyTranslation');assert(w.ReaderInput:GetText()=='translated-1','copy translation differs')
click('ReaderClose');openMessage();click('ReaderCopyBoth');assert(w.ReaderInput:GetText()=='source body | translated-1','copy bilingual differs')
click('ReaderClose');openMessage();click('ReaderCopyName');assert(w.ReaderInput:GetText()=='Alice','copy counterpart differs')
click('ReaderClose');openMessage();click('ReaderPeer');assert(text():find('translated-1',1,true),'peer filter lost selected row')
do
  local source=__COPY_RUSSIAN__..'\nsecond source line'
  local translated=__COPY_CHINESE__..'\r\nsecond translated line'
  local value=row(1,source);value.zh=hex(translated)
  fresh({value});assert(not avatarConfigs.LB_Allods_ChatBridgeDisplay.showOriginal,'copy fixture unexpectedly shows source')
  openMessage();click('ReaderCopyTranslation')
  assert(w.ReaderInput:GetText()==__COPY_CHINESE__..' | second translated line','Cyrillic/Chinese copy translation differs')
  click('ReaderClose');openMessage();click('ReaderCopyOriginal')
  assert(w.ReaderInput:GetText()==__COPY_RUSSIAN__..' | second source line','hidden original reused last translated input')
  click('ReaderClose');value.zh=hex(__COPY_CHINESE__..' changed');CBReturnData.revision='copy-new-translation';load()
  openMessage();click('ReaderCopyOriginal');assert(w.ReaderInput:GetText()==__COPY_RUSSIAN__..' | second source line','same-ID translation refresh replaced copy source')
  click('ReaderClose');click('Settings');click('Original');click('Settings');openMessage();click('ReaderCopyOriginal')
  assert(w.ReaderInput:GetText()==__COPY_RUSSIAN__..' | second source line','source display toggle changed copy value')
  click('ReaderClose');openMessage();click('ReaderCopyTranslation');click('ReaderClose')
  local setText=w.ReaderInput.SetText
  w.ReaderInput.SetText=function(self,text)
    if text==__COPY_RUSSIAN__..' | second source line' then error('synthetic editline conversion failure') end
    return setText(self,text)
  end
  openMessage();click('ReaderCopyOriginal');assert(w.ReaderInput:GetText()=='','failed original field update retained the previous Chinese translation')
  w.ReaderInput.SetText=setText;click('ReaderClose');openMessage();click('ReaderCopyOriginal')
  assert(w.ReaderInput:GetText()==__COPY_RUSSIAN__..' | second source line','original field could not recover after a transient setter failure')
  click('ReaderClose');openMessage();click('ReaderCopyTranslation');click('ReaderClose')
  w.ReaderInput.SetText=function(self,text)
    if text==__COPY_RUSSIAN__..' | second source line' then return false end
    return setText(self,text)
  end
  openMessage();click('ReaderCopyOriginal');assert(w.ReaderInput:GetText()=='','rejected original field update retained the previous Chinese translation')
  w.ReaderInput.SetText=setText;events.EVENT_POS_CONVERTER_CHANGED()
  assert(w.ReaderInput:GetText()==__COPY_RUSSIAN__..' | second source line','false-return setter marked rejected source input as ready')
  -- Name-copy means the actual author, including outgoing party speech and
  -- private echoes. Social/person actions continue to refer to the recipient.
  value=row(1);value.direction='out';value.who=hex('OwnAuthor');value.recipient=hex('OtherPlayer')
  fresh({value});openMessage();click('ReaderCopyName');assert(w.ReaderInput:GetText()=='OwnAuthor','outgoing name copied recipient instead of author')
  value.recipient='';fresh({value});openMessage();click('ReaderCopyName');assert(w.ReaderInput:GetText()=='OwnAuthor','outgoing public-channel author copied empty recipient')
  local previousAvatar,previousObject,previousMission=avatar,object,mission
  avatar={GetId=function() return 42 end};object={GetName=function(id) assert(id==42);return 'VerifiedSelf' end}
  mission={GetWorldTimeMs=function() return 1000000 end,GetPlayTimeMs=function() return 500000 end}
  value.who='';value.session=hex('g-500000-1-1');fresh({value});openMessage();click('ReaderCopyName')
  assert(w.ReaderInput:GetText()=='VerifiedSelf','current-session legacy own row did not use public avatar name')
  value.session=hex('g-400000-1-1');fresh({value});openMessage();click('ReaderCopyName')
  assert(w.ReaderInput:GetText()=='','old-session blank author guessed the current avatar name')
  avatar,object,mission=previousAvatar,previousObject,previousMission
end
-- Only an explicit click emits a bounded IDs-only helper request. Clipboard
-- execution is tested in the EXE suite; this Lua fixture never touches it.
do
  local oldClock=common.GetLocalDateTimeMs;local now=1796600000000
  common.GetLocalDateTimeMs=function() return now end
  local token=string.rep('a',32)
  local function setup()
    fresh({row(1,'private clipboard source')})
    CBReturnData.clipboardSession=token;CBReturnData.clipboardGamePublishedAtMs=now;CBReturnData.publishedAtMs=now
    CBReturnData.assistantConnected=true;load()
  end
  local function requests()
    local values={};for _,line in ipairs(logs) do if line:find('CBRETURN|CLIPBOARD|',1,true) then values[#values+1]=line end end;return values
  end
  setup();assert(#requests()==0,'loading copied without a click');openMessage();click('ReaderCopyOriginal')
  local first=state().clipboard
  assert(first and first.state=='pending' and first.mode=='original' and w.ReaderHint.values.value==__COPY_PENDING__,'copy click did not await helper receipt')
  local allowed={id=true,session=true,rowId=true,mode=true,state=true,elapsed=true,startedAtMs=true,open=true}
  for key,value in pairs(first) do assert(allowed[key] and value~='private clipboard source' and value~='Alice','clipboard preferences persisted message text or an unbounded field') end
  assert(requests()[1]=='CBRETURN|CLIPBOARD|'..first.id..'|'..token..'|reader-fixture|msg-1|original|'..string.format('%.0f',now),'clipboard request changed framing or leaked text')
  ticks(2);assert(reloads>0,'pending copy modal blocked its receipt reload')
  CBReturnData.clipboardRequestId=first.id;CBReturnData.clipboardState='copied';load()
  assert(#requests()==1 and w.ReaderInput:GetText()=='private clipboard source' and w.ReaderHint.values.value==__COPY_DONE__,'matching receipt was not restored or reload resent copy')
  click('ReaderClose');openMessage();click('ReaderCopyTranslation');local second=state().clipboard
  assert(second.id~=first.id and second.mode=='translation' and w.ReaderHint.values.value==__COPY_PENDING__,'new copy reused nonce or stale success receipt')
  load();assert(#requests()==2 and w.ReaderHint.values.value==__COPY_PENDING__,'old receipt overwrote a new request or reload reissued it')
  CBReturnData.clipboardRequestId=second.id;CBReturnData.clipboardState='failed';load()
  assert(w.ReaderInput:GetText()=='translated-1' and w.ReaderHint.values.value==__COPY_FAILED__,'failed helper copy lost manual fallback')
  click('ReaderClose');openMessage();click('ReaderCopyBoth');local third=state().clipboard
  CBReturnData.clipboardRequestId=third.id;CBReturnData.clipboardState='missing';load()
  assert(w.ReaderInput:GetText()=='private clipboard source | translated-1' and w.ReaderHint.values.value==__COPY_MISSING__,'missing retained row hid manual fallback')
  click('ReaderClose');load();assert(not w.ReaderInput.visible,'closed copy modal reopened from saved clipboard metadata')
  setup();CBReturnData.capture=false;CBReturnData.assistantConnected=false;load();openMessage();click('ReaderCopyOriginal')
  assert(#requests()==1,'paused translation blocked an otherwise fresh helper clipboard request')
  local utc=now;now=utc+8*60*60*1000
  setup();CBReturnData.capture=false;CBReturnData.assistantConnected=false;CBReturnData.publishedAtMs=utc
  CBReturnData.gameClockConfirmed=false;CBReturnData.gamePublishedAtMs=0;load();openMessage();click('ReaderCopyOriginal')
  assert(#requests()==1 and state().clipboard.state=='pending','paused clipboard compared local game time to UTC instead of its independent confirmed anchor')
  now=utc
  setup();CBReturnData.clipboardGamePublishedAtMs=0;CBReturnData.gameClockConfirmed=true;CBReturnData.gamePublishedAtMs=now;load();openMessage();click('ReaderCopyOriginal')
  assert(#requests()==1,'confirmed active game clock did not provide a clipboard freshness fallback')
  setup();CBReturnData.clipboardGamePublishedAtMs=0;CBReturnData.gameClockConfirmed=false;load();openMessage();click('ReaderCopyOriginal')
  assert(#requests()==0,'unconfirmed game clock emitted an automatic clipboard request')
  setup();CBReturnData.clipboardGamePublishedAtMs=now+6000;load();openMessage();click('ReaderCopyOriginal')
  assert(#requests()==0,'unconfirmed future clipboard clock anchor emitted a request')
  setup();click('ReaderSearch');w.ReaderInput:SetText('private clipboard source');click('ReaderApply')
  openMessage();click('ReaderCopyOriginal');ticks(2);assert(reloads>0,'search result copy blocked its helper receipt reload')
  local searched=state().clipboard;CBReturnData.clipboardRequestId=searched.id;CBReturnData.clipboardState='copied';load()
  assert(w.ReaderHint.values.value==__COPY_DONE__ and w.ReaderInput:GetText()=='private clipboard source','search copy lost its exact row or receipt')
  setup();openMessage();click('ReaderPeer');openMessage();click('ReaderCopyOriginal');ticks(2)
  assert(reloads>0,'person-filtered copy blocked its helper receipt reload')
  setup();openMessage();click('ReaderCopyOriginal');ticks(20)
  assert(state().clipboard.state=='failed' and w.ReaderHint.values.value==__COPY_FAILED__,'clipboard timeout claimed success or remained pending')
  setup();openMessage();click('ReaderCopyOriginal');CBReturnData.clipboardSession=string.rep('b',32);load()
  assert(state().clipboard.state=='failed' and #requests()==1,'new helper session reused or resent old clipboard request')
  setup();CBReturnData.publishedAtMs=now-120000;CBReturnData.clipboardGamePublishedAtMs=now-120000;load();openMessage();click('ReaderCopyOriginal')
  assert(#requests()==0 and w.ReaderInput:GetText()=='private clipboard source','stale helper emitted clipboard request or lost manual copy')
  setup();CBReturnData.clipboardSession=nil;load();openMessage();click('ReaderCopyOriginal');assert(#requests()==0,'missing helper capability emitted clipboard request')
  for _,line in ipairs(logs) do assert(not line:find('private clipboard source',1,true) and not line:find('Alice',1,true),'copy text or author escaped through logs') end
  common.GetLocalDateTimeMs=oldClock
end
print('PASS: hidden-source and author copy, Cyrillic/Chinese multiline separation, stale editline clearing, explicit ID-only clipboard requests, independent paused game-clock anchor, search/person receipt reloads, nonce/session isolation and manual fallback without clipboard access')
-- Never reinterpret opaque UniqueId text as a live object identity.
local socialCalls={}
avatar={GetId=function() return 100 end};unit={GetPlayerShardName=function() return 'ShardA' end}
social={AddFriend=function(name,description) socialCalls[#socialCalls+1]='friend:'..name;assert(description=='') end,
  AddIgnore=function(name,description) socialCalls[#socialCalls+1]='ignore:'..name;assert(description=='') end}
group={InviteByName=function(name) socialCalls[#socialCalls+1]='invite:'..name end}
fresh({row(1)});openMessage();assert(w.ReaderFriend.visible and w.ReaderIgnore.visible and w.ReaderInvite.visible,'confirmed same-shard actions missing')
click('ReaderFriend');click('ReaderIgnore');click('ReaderInvite');assert(table.concat(socialCalls,',')=='friend:Alice,ignore:Alice,invite:Alice','explicit social action routing mismatch')
do
  local friend,ignore,invite=social.AddFriend,social.AddIgnore,group.InviteByName
  for _,missing in ipairs({'ReaderFriend','ReaderIgnore','ReaderInvite'}) do
    social.AddFriend=friend;social.AddIgnore=ignore;group.InviteByName=invite
    if missing=='ReaderFriend' then social.AddFriend=nil elseif missing=='ReaderIgnore' then social.AddIgnore=nil else group.InviteByName=nil end
    click('ReaderClose');openMessage()
    for _,action in ipairs({'ReaderFriend','ReaderIgnore','ReaderInvite'}) do assert(w[action].visible==(action~=missing),'partial social capability visibility: '..action) end
    click(missing);assert(#socialCalls==3,'missing capability invoked a different social action: '..missing)
  end
  social.AddFriend=friend;social.AddIgnore=ignore;group.InviteByName=invite
end
click('ReaderClose');CBReturnData.rows[1].shard='';load();openMessage()
assert(not w.ReaderFriend.visible,'unknown shard offered ambiguous name-only action')
click('ReaderFriend');assert(#socialCalls==3,'forced stale social button acted without same-shard identity')
click('ReaderClose');CBReturnData.rows[1].direction='out';CBReturnData.rows[1].recipient=hex('Bob');load();openMessage()
assert(not w.ReaderFriend.visible and not w.ReaderIgnore.visible and not w.ReaderInvite.visible,'outgoing unknown counterpart shard offered ambiguous name-only actions')
click('ReaderInvite');assert(#socialCalls==3,'outgoing unknown counterpart shard accepted forced social action')

-- Background opacity belongs to settings and never fades text. More keeps
-- only reading tools, with unlocking reachable after the frame is locked.
fresh({row(1)});assert(not w.ReaderOpacity.visible,'background control leaked onto the reader')
click('ReaderTools');assert(not w.ReaderOpacity.visible and not w.ReaderAll and w.ReaderChannels.visible and w.Clear.visible and w.Settings.visible and not w.ReaderAllChannels.visible and not w.ReaderParty.visible and not w.ReaderGuild.visible and not w.ReaderWhisper.visible,'More did not contain only less-used controls')
click('ReaderClose');click('Settings');assert(w.ReaderOpacity.visible,'background control is absent from settings')
click('ReaderOpacity');assert(math.abs(w.ReaderPanel.fade-.8)<.001 and w.Line1.fade==nil,'opacity faded text or ignored background')
assert(w.ReaderOpacity.visible and w.SettingsTitle.visible,'background setting closed its settings card')
click('Settings');assert(not w.ReaderOpacity.visible,'closing settings left background control visible');click('ReaderTools')
click('ReaderLock');assert(w.BrandSubtitle.visible and w.BrandSubtitle.values.value:find(__LOCKED_HINT__,1,true),'lock did not update move reminder');assert(w.DragHandle.transparentInput and w.ResizeHandle.transparentInput,'lock did not disable movement targets')
click('ReaderClose');assert(w.ReaderTools.visible,'locked window cannot reach unlock control')
local x,y=mainForm.placement.posX,mainForm.placement.posY
events.EVENT_DND_PICK_ATTEMPT{srcId=77,kbFlags=KBF_ALT,posX=0,posY=0};events.EVENT_DND_DRAG_TO{srcId=77,posX=200,posY=100}
assert(mainForm.placement.posX==x and mainForm.placement.posY==y,'locked title accepted drag')
click('ReaderTools');click('ReaderLock');assert(w.BrandSubtitle.visible and not w.BrandSubtitle.values.value:find(__LOCKED_HINT__,1,true),'unlock did not restore move reminder');assert(not w.DragHandle.transparentInput and not w.ResizeHandle.transparentInput,'unlock did not restore movement targets')
click('ReaderClose');load();assert(state().locked==false and math.abs(state().opacity-.8)<.001,'appearance state did not survive VM reload')
-- Session separators require actual capture game-session keys, not generation.
do
  local sessionWorld,sessionPlay=1000000,500000
  local function clocks()
    mission={GetWorldTimeMs=function() return sessionWorld end,GetPlayTimeMs=function() return sessionPlay end}
  end
  local function onlyCurrent()
    if not state().currentOnly then click('ReaderTools');click('ReaderSession') end
  end
  local function emptyCurrent(message,hint)
    assert(state().currentOnly and not text():find('translated-',1,true),message)
    if hint then assert(text():find(hint,1,true),'current-session empty hint missing') end
  end
  clocks()
  local a,b,c=row(1),row(2),row(3)
  a.session=hex('g-300000-1-1');b.session=a.session;c.session=hex('g-500000-2-1')
  fresh({a,b,c});assert(text():find(__SESSION__,1,true),'real game-session separator absent')
  onlyCurrent()
  assert(text():find('translated-3',1,true) and not text():find('translated-1',1,true),'current-session view included prior login history')
  click('ReaderTools');click('ReaderSession')
  assert(not state().currentOnly and text():find('translated-1',1,true),'all-session view did not restore retained history')
  onlyCurrent();load()
  assert(state().currentOnly and text():find('translated-3',1,true),'matching session/current-only preference lost across managed reload')
  -- Both endpoints of the official-clock tolerance are inclusive.
  sessionWorld=1002000;load();assert(text():find('translated-3',1,true),'positive 2000ms tolerance rejected')
  sessionWorld=1002001;ticks(1);emptyCurrent('positive out-of-tolerance snapshot called current',__SESSION_EMPTY__)
  sessionWorld=998000;ticks(1);assert(text():find('translated-3',1,true),'negative 2000ms tolerance rejected')
  sessionWorld=997999;ticks(1);emptyCurrent('negative out-of-tolerance snapshot called current')
  -- Login can happen before any capture event. Retained history stays retained.
  sessionWorld,sessionPlay=2000000,0;ticks(1)
  emptyCurrent('new login without messages exposed previous login history',__SESSION_EMPTY__)
  load();emptyCurrent('managed reload relabeled old snapshot as this login')
  CBReturnCaptureObserver{id='delayed:old',channel=CHAT_TYPE_PARTY,gameSession='g-500000-2-1'}
  emptyCurrent('delayed prior-login live event selected old snapshot')
  local d=row(4);d.session=hex('g-2000000-3-1');CBReturnData.rows[#CBReturnData.rows+1]=d;deliverFeedSnapshot{rows=CBReturnData.rows}
  CBReturnCaptureObserver{id='capture:4',channel=CHAT_TYPE_PARTY,gameSession='g-2000000-3-1'};ticks(1)
  assert(text():find('translated-4',1,true) and not text():find('translated-3',1,true),'matching live game session failed to select new login')
  CBReturnCaptureObserver{id='delayed:old-2',channel=CHAT_TYPE_PARTY,gameSession='g-500000-2-1'}
  assert(text():find('translated-4',1,true) and not text():find('translated-3',1,true),'delayed old live session replaced validated current login')
  -- Unknown/unsafe clocks show no current rows, including after VM reload;
  -- all-history remains available without any clock or session inference.
  mission=nil;ticks(1);emptyCurrent('missing clocks exposed history as current',__SESSION_CLOCK__)
  load();emptyCurrent('missing-clock reload guessed snapshot login',__SESSION_CLOCK__)
  click('ReaderTools');click('ReaderSession')
  assert(text():find('translated-1',1,true),'missing clocks hid all-history view')
  onlyCurrent();emptyCurrent('unknown-clock toggle mislabeled old history')
  for _,pair in ipairs({{0,0},{10,11},{-1,0},{100,-1},{100.5,0},{math.huge,0},{0/0,0}}) do
    sessionWorld,sessionPlay=pair[1],pair[2];clocks();ticks(1)
    emptyCurrent('unsafe official game clock accepted a current session',__SESSION_CLOCK__)
  end
  mission={GetWorldTimeMs=function() error('clock unavailable') end,GetPlayTimeMs=function() return 0 end}
  ticks(1);emptyCurrent('throwing game clock accepted a current session',__SESSION_CLOCK__)
  sessionWorld,sessionPlay=2000000,0;clocks();ticks(1)
  assert(text():find('translated-4',1,true),'restored reliable clocks did not recover matching snapshot')
  -- A play-clock rollback in a running VM requires capture's new identity,
  -- even if the inferred epoch has not moved beyond the normal tolerance.
  sessionWorld,sessionPlay=1000000,500000;fresh({c});onlyCurrent()
  sessionWorld,sessionPlay=999000,499000;ticks(1)
  emptyCurrent('play-clock rollback recycled old same-epoch snapshot')
  CBReturnCaptureObserver{id='delayed:rollback',channel=CHAT_TYPE_PARTY,gameSession='g-500000-2-1'}
  emptyCurrent('delayed old same-epoch callback bypassed rollback invalidation')
  d=row(4);d.session=hex('g-500000-3-1');CBReturnData.rows[#CBReturnData.rows+1]=d;deliverFeedSnapshot{rows=CBReturnData.rows}
  CBReturnCaptureObserver{id='capture:4',channel=CHAT_TYPE_PARTY,gameSession='g-500000-3-1'};ticks(1)
  assert(text():find('translated-4',1,true) and not text():find('translated-3',1,true),'fresh capture ID failed to resolve clock rollback')
  load();assert(text():find('translated-4',1,true) and not text():find('translated-3',1,true),'same-epoch newest snapshot selection changed on reload')
  mission=nil;ticks(1);sessionWorld,sessionPlay=998000,498000;clocks();ticks(1)
  emptyCurrent('clock dropout followed by play rollback reused last accepted login')
  CBReturnCaptureObserver{id='delayed:dropout',channel=CHAT_TYPE_PARTY,gameSession='g-500000-3-1'}
  emptyCurrent('clock dropout forgot the invalidated old same-epoch session')
  local e=row(5);e.session=hex('g-500000-4-1');CBReturnData.rows[#CBReturnData.rows+1]=e;deliverFeedSnapshot{rows=CBReturnData.rows}
  CBReturnCaptureObserver{id='capture:5',channel=CHAT_TYPE_PARTY,gameSession='g-500000-4-1'};ticks(1)
  assert(text():find('translated-5',1,true) and not text():find('translated-4',1,true),'fresh capture ID failed after dropout/rollback')
  mission=nil
end
-- Category tabs retain separate stable row anchors across managed reloads.
rows={};for i=1,40 do rows[#rows+1]=row(i);rows[#rows+1]=row(100+i,'system',-10100,'system') end
fresh(rows);click('ViewPlayers');reactions.reader_wheel_up();local playerAnchor=state().anchors['players:all'].id
click('ViewSystem');reactions.reader_wheel_up();reactions.reader_wheel_up();local systemAnchor=state().anchors['system:all'].id
assert(playerAnchor~=systemAnchor,'test did not produce independent category anchors')
click('ViewPlayers');assert(state().anchors['players:all'].id==playerAnchor,'player tab did not restore its own ID')
load();assert(state().anchors['players:all'].id==playerAnchor,'player ID changed across VM reload')
click('ViewSystem');assert(state().anchors['system:all'].id==systemAnchor,'system tab reused player position')
-- Safe legacy migration excludes IDs/read state, and each avatar owns its state.
local legacy={version=1,filter='whisper',channels='3059',opacity=.6,locked=true,
 seen={'private-other-role'},unread={{id='private-other-role',channel=1}},anchors={['all:all']={id='private-other-role'}}}
fresh({row(1)});avatarConfigs={};configs.LB_Allods_ChatBridgeReader=deep(legacy);load()
assert(state().filter=='all' and state().channels=='3059' and state().locked and state().opacity==.6,'legacy hidden filter was not cleared or appearance/channel choices failed to migrate')
assert(#state().unread==0 and state().seen[1]~='private-other-role' and (not state().anchors['all:all'] or state().anchors['all:all'].id~='private-other-role'),'legacy role-foreign message state migrated')
local roleA=deep(avatarConfigs);avatarConfigs={};configs.LB_Allods_ChatBridgeReader=nil;load()
assert(state().filter=='all' and not state().locked and state().opacity==1,'new avatar inherited prior role preferences')
avatarConfigs=roleA;load();assert(state().filter=='all' and state().locked,'avatar preference restoration failed')
local globalBefore=deep(configs);userMods.GetAvatarConfigSection=nil;userMods.SetAvatarConfigSection=nil;load();click('Settings');click('ReaderOpacity')
assert(configs.LB_Allods_ChatBridgeReader==nil and w.SettingsFooter.values.value:find(__SAVE_FAILED__,1,true),'unsupported avatar API wrote global or hid settings persistence failure')
userMods.GetAvatarConfigSection=function(name) return deep(avatarConfigs[name]) end
userMods.SetAvatarConfigSection=function(name,value) avatarConfigs[name]=deep(value) end
fresh({row(1)})
userMods.SetAvatarConfigSection=function() return false end;click('Settings');click('ReaderOpacity')
assert(w.SettingsFooter.values.value:find(__SAVE_FAILED__,1,true),'explicit false avatar-save result claimed success')
userMods.SetAvatarConfigSection=function(name,value) avatarConfigs[name]=deep(value) end
fresh({row(1)})
for _,value in ipairs(logs) do assert(not value:find('source body',1,true),'private copy text escaped through log transport') end
local function privacy(value)
  if type(value)=='table' then for _,v in pairs(value) do privacy(v) end
  elseif type(value)=='string' then assert(not value:find('Alice',1,true) and not value:find('translated-',1,true),'reader preferences persisted chat content/identity') end
end
privacy(state())
-- Medals have a distinct metadata kind and a guarded details card. They never
-- enter itemLib or the item tooltip path, even when the numeric IDs collide.
local worldMs,playMs=1000000,500000
local medalName,medalDescription='Hero','Finished a difficult trial'
mission={GetWorldTimeMs=function() return worldMs end,GetPlayTimeMs=function() return playMs end}
local itemCalls,tooltipCalls=0,0
itemLib={IsItem=function() itemCalls=itemCalls+1;error('medal reached item API') end,
  GetValuedObject=function() itemCalls=itemCalls+1;error('medal reached item API') end}
medalsLib={GetMedalInfo=function(id) assert(id==101);return {name=medalName,description=medalDescription,progress={title='Progress',value=10}} end}
MOUSE_BUTTON_LEFT=8
common.CreateValuedObject=function(value,token,mask,double)
  assert(mask==8 and double==0)
  local object={text=value,token=token};function object:GetId() return self.token end;return object
end
common.CallTooltip=function() tooltipCalls=tooltipCalls+1;error('medal used item tooltip') end
local function medalRow(kind)
  local value=__MEDAL_OPEN__..'[Hero]'..__OBJECT_CLOSE__
  local valueRow=row(1);valueRow.orig=hex(value);valueRow.zh=hex(value)
  valueRow.objects='1,'..#value..',FFFFD700,101,1000000,500000'..(kind or ',2')
  valueRow.translatedObjects=valueRow.objects;return valueRow
end
local function medalLink()
  for i=1,32 do
    local line=w['Line'..i]
    if line.visible then for key,value in pairs(line.values) do
      if key:match('^part') and type(value)=='table' and value.token then return {widget=line,object=value} end
    end end
  end
end
fresh({medalRow()});local link=medalLink();assert(link,'valid current-session medal did not bind a valued object')
events.EVENT_VALUED_OBJECT_MOUSEOVER{widget=link.widget,object=link.object,isActive=true}
assert(not w.ReaderInput.visible and tooltipCalls==0,'medal hover opened an item tooltip or modal')
events.EVENT_VALUED_OBJECT_CLICKED{widget=link.widget,object=link.object,mouseButton=8}
assert(w.ReaderInput.visible and w.ReaderInput:GetText():find(medalDescription,1,true) and w.ReaderInput:GetText():find('Progress 10',1,true),'medal click did not show verified description/progress')
assert(itemCalls==0 and tooltipCalls==0,'medal reused equipment APIs')
click('ReaderClose');fresh({medalRow()});link=medalLink();medalName='Different medal'
events.EVENT_VALUED_OBJECT_CLICKED{widget=link.widget,object=link.object,mouseButton=8}
assert(not w.ReaderInput.visible,'changed medal identity reopened stale object');medalName='Hero'
worldMs=2000000;playMs=300000;fresh({medalRow()});assert(not medalLink(),'prior-game medal ID was rehydrated')
worldMs,playMs=1000000,500000;fresh({medalRow('')});assert(not medalLink(),'legacy six-field medal identity became an item link')
fresh({medalRow(',3')});assert(not medalLink(),'unknown object kind accepted interactive identity')
assert(itemCalls==0 and tooltipCalls==0,'unsafe medal fallback attempted equipment APIs')
-- Action targets remain usable at the narrowest supported window size and
-- modal controls fit a short game viewport without colliding with each other.
local function modalBounds()
  local buttons={}
  for name,widget in pairs(w) do
    if name:match('^Reader') and widget.resourceType=='WidgetButton' and widget.visible then
      local p=widget.placement
      if name=='ReaderPeer' then
        local font=tonumber((widget.textAttributes or {}).fontsize)
        assert(widget.values.button_label==__CHANNEL_PEER__ and font and font>=15,'peer action lost its exact readable caption')
        assert(p.sizeX>=font*6+8,'peer action clips its six-character caption')
      end
      assert(p.sizeX>=24 and p.sizeY>=24,'reader button target shrank below 24px: '..name)
      assert(p.posX>=0 and p.posY>=0 and p.posX+p.sizeX<=mainForm.placement.sizeX+1 and p.posY+p.sizeY<=mainForm.placement.sizeY+1,'reader modal button outside frame: '..name)
      for _,other in ipairs(buttons) do
        local q=other.placement
        assert(p.posX+p.sizeX<=q.posX or q.posX+q.sizeX<=p.posX or p.posY+p.sizeY<=q.posY or q.posY+q.sizeY<=p.posY,'reader buttons overlap: '..name..'/'..other.name)
      end
      buttons[#buttons+1]=widget
    end
  end
  for _,entry in ipairs({{'ReaderTitle',18},{'ReaderHint',14}}) do
    local item=w[entry[1]]
    if item.visible then
      local font=tonumber((item.format or ''):match("fontsize='([%d.]+)'"));local lines=1
      for _ in (item.values.value or ''):gmatch('\n') do lines=lines+1 end
      assert(font and font>=entry[2],entry[1]..' fell below readable modal font size')
      assert(item.placement.sizeY>=font*lines,entry[1]..' clips its enlarged text vertically')
    end
  end
end
local function uiFont(name)
  return tonumber((w[name].format or ''):match("fontsize='([%d.]+)'"))
end
local function channelBounds()
  modalBounds()
  assert(w.ViewAll.visible and not w.ReaderOpacity.visible,'main reader lost categories or leaked background control')
  assert(uiFont('Title')>=16 and tonumber(w.ReaderStatus.textAttributes.fontsize)>=15,'narrow reader header/status text is too small')
  local tight=w.ReaderStatus.visible
  local categoryBottom=w.ViewAll.placement.posY+w.ViewAll.placement.sizeY
  local tools=tight and {'ViewAll','ReaderParty','ReaderGuild','ReaderWhisper'} or {'ReaderAllChannels','ReaderParty','ReaderGuild','ReaderWhisper','ReaderSearch','ReaderTools'};local toolY,toolBottom=nil,0
  for index,name in ipairs(tools) do
    local item=w[name];local p=item.placement;assert(item.visible and (tight and p.posY==w.ViewAll.placement.posY or not tight and p.posY>=categoryBottom),'reader tools overlap the category row: '..name)
    assert(not toolY or math.abs(p.posY-toolY)<=1,'reader tools do not share their own row');toolY=p.posY
    if index>1 then local previous=w[tools[index-1]].placement;assert(previous.posX+previous.sizeX<=p.posX,'reader tools are out of order or overlap') end
    assert(tonumber(item.textAttributes.fontsize)>=15,'reader tool font is too small: '..name);toolBottom=math.max(toolBottom,p.posY+p.sizeY)
  end
  assert(w.ReaderUnread.visible and not w.ReaderChannels.visible and w.ReaderTools.visible,'top navigation or reachable More entry is missing')
  for index=1,32 do local line=w['Line'..index];if line.visible then assert(line.placement.posY>=toolBottom,'chat text overlaps the reader tool row') end end
end
fresh({row(1),row(2),row(3)});avatarConfigs.LB_Allods_ChatBridgeDisplay.windowWidth=420;load()
channelBounds();assert(not w.ReaderAll and w.ViewAll.visible and not w.ReaderAllChannels.visible,'compact all-channel shortcut is missing or duplicated')
click('ReaderTools');modalBounds()
local channelCard=w.SettingsPanel.placement
local captions={__CHANNEL_PRIVATE__,__CHANNEL_PARTY__,__CHANNEL_GUILD__,__CHANNEL_CUSTOM__}
for _,name in ipairs({'ReaderChannels'}) do
  local item=w[name];local p=item.placement
  assert(item.visible and p.posX>=channelCard.posX and p.posY>=channelCard.posY and p.posX+p.sizeX<=channelCard.posX+channelCard.sizeX and p.posY+p.sizeY<=channelCard.posY+channelCard.sizeY,'More channel action escapes its panel: '..name)
  assert((item.values.button_label or ''):find(captions[4],1,true) and tonumber(item.textAttributes.fontsize)>=15,'More channel action label is missing or too small: '..name)
end
click('ReaderClose');channelBounds()
for _,name in ipairs({'ReaderWhisper','ReaderParty','ReaderGuild','ReaderAllChannels','ViewPlayers'}) do click(name);channelBounds() end
click('ReaderChannels');modalBounds();assert(uiFont('ReaderTitle')>=18 and uiFont('ReaderHint')>=14,'custom-channel title/help is too small');click('ReaderClose')
click('Settings');assert(w.ReaderOpacity.visible and uiFont('SettingsTitle')>=18 and uiFont('SettingsFooter')>=14,'settings background control/title/help is absent or too small');modalBounds();click('Settings')
click('ReaderTools');assert(w.ReaderLock.visible and w.ReaderSession.visible and w.ReaderChannels.visible and w.Clear.visible and w.Settings.visible and w.ReaderSearch.visible and w.Compact.visible and w.ReaderHelp.visible and not w.ReaderOpacity.visible and not w.ReaderAllChannels.visible and not w.ReaderParty.visible and not w.ReaderGuild.visible and not w.ReaderWhisper.visible,'compact More lost old settings/search/Clear/help entry');modalBounds();click('ReaderClose')
openMessage();assert(not w.ViewAll.visible,'category tabs leaked into message card');modalBounds()
click('ReaderCopyBoth');modalBounds()
assert(avatarConfigs.LB_Allods_ChatBridgeDisplay.theme=='graphite','legacy native theme fixture did not migrate to the current graphite theme')
assert(w.GraphiteComposeInputPanel.visible and not w.ComposeInputPanel.visible,'copy input backdrop does not match the migrated graphite theme')
for _,screenSize in ipairs({{1920,240},{480,240},{600,300}}) do
  converter.fullVirtualSizeX=screenSize[1];converter.fullVirtualSizeY=screenSize[2]
  for _,realScale in ipairs({1,2}) do
    converter.realSizeX=screenSize[1]*realScale;converter.realSizeY=screenSize[2]*realScale
    load();openMessage();assert(w.ReaderFriend.visible and w.ReaderPeer.visible,'short message fixture lacks full social actions');modalBounds()
  end
end
converter.fullVirtualSizeX=1920;converter.realSizeX=3840;converter.realSizeY=2160
converter.fullVirtualSizeY=1080
print('PASS: persistent anchored history, trim fallback, live anchor preservation through save failure, live/source dedup unread/private badges, directional private/party/guild/custom/search views, literal native copy field, same-shard explicit social actions, no send/opaque-ID rehydration, background-only fade, lock/unlock, true-session separators and ID-only settings privacy. Offline fixtures only.')
print('PASS: startup current-session/orphan unread badge reconciliation, pending-body deferral, normalized first-unread navigation for oldest/newest snapshots, hidden routine/combat routing and split-source deduplication')
print('PASS: Clear acknowledges exact source unread across split rows and settings, repairs legacy cleared badges, preserves other-category/live-only unread and prevents translation/reload resurrection')
print('PASS: paired first/latest arrows, removed older/newer resources, persistent top count button, bright nonzero unread color, removed bottom unread label and hidden navigation controls in settings and reader modals.')
print('PASS: compact unread survives managed refresh, counts delayed and snapshot-only sources once, never acknowledges hidden rows, keeps independent Feed polling through settings/dialogs, preserves native inputs and acknowledges only after expansion.')
print('PASS: official-clock current-session validation, inclusive +/-2000ms bounds, no-message login, unknown/unsafe clocks, VM reload, delayed old live callbacks and same-epoch play rollback; retained all-history stays available.')
print('PASS: distinct medal kind, same-session clock/name validation, click-only official details/progress, stale/legacy/unknown-kind fallback and zero equipment API calls.')
print('PASS: direct ordered second-row channels, separate reader tools, compact fitting selected labels, settings-only background controls, readable narrow UI fonts and reader row/tool/modal 24px nonoverlapping bounds at 420px width and a short 240px viewport.')
'''


def main():
    with tempfile.TemporaryDirectory(prefix='cb-reader-') as temporary:
        directory = Path(temporary)
        addon = build_package.generate_addon(directory / 'Addon')
        prefix = test_display.HARNESS.split("CBReturnData={revision='fixture'", 1)[0]
        text = prefix + HARNESS
        text = text.replace('__FORM__', test_display.widget_expression(addon / 'MainForm.(WidgetForm).xdb'))
        text = text.replace('__BRIDGE__', fixture.literal((addon / 'Bridge.lua').as_posix()))
        text = text.replace('__SESSION__', fixture.lua_bytes('游戏会话'.encode('gbk')))
        text = text.replace('__SESSION_EMPTY__', fixture.lua_bytes('本次会话尚无消息'.encode('gbk')))
        text = text.replace('__SESSION_CLOCK__', fixture.lua_bytes('游戏时钟不可用'.encode('gbk')))
        text = text.replace('__SAVE_FAILED__', fixture.lua_bytes('保存失败'.encode('gbk')))
        text = text.replace('__LOCKED_HINT__', fixture.lua_bytes('已锁定'.encode('gbk')))
        text = text.replace('__NEW_BADGE__', fixture.lua_bytes('新消息：0'.encode('gbk')))
        text = text.replace('__EXPAND__', fixture.lua_bytes('展开'.encode('gbk')))
        text = text.replace('__NEW_MESSAGES__', fixture.lua_bytes('新消息：'.encode('gbk')))
        for key, caption in {
            'RUSSIAN': 'Привет, путешественник', 'CHINESE': '你好，旅行者',
            'PENDING': '正在复制到剪贴板…', 'DONE': '已复制到剪贴板。',
            'FAILED': '复制未完成，请选中文本后按 Ctrl+C。',
            'MISSING': '消息已不在助手记录中，请选中文本后按 Ctrl+C。',
        }.items():
            text = text.replace('__COPY_' + key + '__', fixture.lua_bytes(caption.encode('gbk')))
        for key, caption in {'PRIVATE': '私聊', 'PARTY': '队伍', 'GUILD': '公会', 'CUSTOM': '自定义', 'PEER': '查看此人消息'}.items():
            text = text.replace('__CHANNEL_' + key + '__', fixture.lua_bytes(caption.encode('gbk')))
        text = text.replace('__MEDAL_OPEN__', fixture.lua_bytes('【成就：'.encode('gbk')))
        text = text.replace('__OBJECT_CLOSE__', fixture.lua_bytes('】'.encode('gbk')))
        test = directory / 'reader.lua'
        test.write_text(text, encoding='ascii')
        subprocess.run([str(fixture.COMPILER), str(test)], check=True)
        edit = ET.parse(addon / 'ReaderInput.(WidgetEditLine).xdb').getroot()
        assert edit.findtext('ReactionEnter') == 'reader_input_enter'
        assert edit.findtext('canPaste') == 'true'
        assert edit.findtext('maxSymbolsCount') == '8000'
        assert edit.find('selectionLayer').get('href') == 'ComposeSelection.(WidgetLayerSimpleTexture).xdb'
        for i in range(1, 33):
            assert (addon / f'ReaderRow{i}.(WidgetButton).xdb').is_file()
        print('PASS: generated reader resources, separate native editline reactions, selection/copy resources and per-message actions.')
        import test_reader_handoff
        test_reader_handoff.run(addon, directory)
        import test_preview
        test_preview.main()
        import test_conversations
        test_conversations.main()
        import test_conversation_ui
        test_conversation_ui.run(addon, directory)
        import test_conversation_boundary
        test_conversation_boundary.run(addon, directory)
        import test_chat_ui
        test_chat_ui.run(addon, directory)


if __name__ == '__main__':
    main()
