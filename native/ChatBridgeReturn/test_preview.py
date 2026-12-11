"""Independent B1/Q11/Q12/Q18 real-Lua fixtures; never uses a live game.

The reader suite owns registration in run_tests.py. This module only generates
isolated public addon resources and reuses the existing native widget prefix.
"""
from pathlib import Path
import subprocess
import tempfile

import build_package
import lua51_preflight
import test_display
import test_reader
import test_support as fixture


HARNESS = r'''
local function up(fn,field)
  for index=1,100 do
    local name,value=debug.getupvalue(fn,index)
    if name==field then return value end
    if not name then break end
  end
  error('missing preview fixture upvalue '..field)
end
local function readerState() return up(CBReturnCaptureObserver,'reader') end
local function unhex(value) return (value:gsub('%x%x',function(c) return string.char(tonumber(c,16)) end)) end
local world,play=2000000,0
mission={GetWorldTimeMs=function() return world end,GetPlayTimeMs=function() return play end}
local login='g-2000000-1-1'
local serial=0
local function seed(id,body,order,source)
  local value=row(id,body);value.order=order or 1;value.session=hex(login)
  if source==false then value.sourceId=nil else value.sourceId=hex(source or ('capture:'..id)) end
  return value
end
local function start(history,options)
  CBReturnCaptureTick=nil;CBReturnFlushCapture=nil
  world,play=2000000,0;login='g-2000000-1-1';serial=0
  fresh(history or {},options)
  local r=readerState();r.updateSession(login);r.commitPreview();r.save()
  return r
end
local function observe(id,body,fields)
  local value={protocol=2,encoding='cp936-hex',capture=true,
    publicationSession=CBReturnData.publicationSession,publicationSequence=CBReturnData.publicationSequence,
    id=id,sourceId=hex(id),orig=hex(body),who=hex('PreviewAuthor'),recipient=hex('PreviewPeer'),
    shard=hex('ShardA'),session=hex(login),gameSession=login,
    channel=CHAT_TYPE_PARTY,kind='player',direction='in',capturedAtMs=1000000}
  for key,item in pairs(fields or {}) do value[key]=item end
  CBReturnCaptureObserver(value)
  return value
end
local function packets(rows,fields)
  serial=serial+1
  local meta={};for key,value in pairs(CBReturnData) do if key~='rows' then meta[key]=deep(value) end end
  meta.revision='previewcommit'..serial;meta.publicationSequence=(meta.publicationSequence or 0)+1
  for key,value in pairs(fields or {}) do meta[key]=value end
  local count=#rows;local parts=math.ceil(count/16);local result={}
  local function add(phase,extra)
    local event={protocol=1,source='UserAddon/LB_Allods_ChatBridgeFeed',target='UserAddon/LB_Allods_ChatBridge',
      revision=meta.revision,publicationSession=meta.publicationSession,publicationSequence=meta.publicationSequence,phase=phase}
    for key,value in pairs(extra) do event[key]=value end
    result[#result+1]=event
  end
  add('begin',{meta=meta,rowCount=count,parts=parts})
  for first=1,count,16 do
    local batch={};for index=first,math.min(first+15,count) do batch[#batch+1]=deep(rows[index]) end
    add('rows',{first=first,rows=batch})
  end
  add('commit',{rowCount=count,parts=parts})
  return result
end
local function deliver(batch,first,last)
  for index=first or 1,last or #batch do events.SCRIPT_LB_CHATBRIDGE_DATA(batch[index]) end
end
local function publish(rows,fields)
  local batch=packets(rows,fields);deliver(batch)
  assert(CBReturnData.revision==batch[1].revision,'preview fixture Feed transaction did not commit')
  return batch
end
local function expectIds(r,expected)
  local values=r.rows();assert(#values==#expected,'fused row count differs: '..#values..' / '..#expected)
  for index,id in ipairs(expected) do assert(values[index].id==id,'fused identity/order differs at '..index..': '..tostring(values[index].id)..' / '..id) end
  return values
end
local function firstBodyText()
  local r=readerState()
  for index=1,12 do
    if r.slots[index] and w['Line'..index].visible then return w['Line'..index].values.value or '' end
  end
end
local function privateFree(value,marker)
  if type(value)=='string' then assert(not value:find(marker,1,true) and not value:find(hex(marker),1,true),'preview text or nickname leaked outside memory')
  elseif type(value)=='table' then for key,item in pairs(value) do privateFree(key,marker);privateFree(item,marker) end end
end

-- Q11: A/B first-observation order wins while B's formal result arrives first.
do
  local old=seed('old','retained',1)
  local r=start({old});local authority=CBReturnData.rows
  assert(unreadCount()==0,'first-install retained history became new')
  local a=observe('local:A','A-original');local b=observe('local:B','B-original')
  local pa,pb=r.previewId(a.id),r.previewId(b.id)
  assert(r.previewDirty and #CBReturnData.rows==1 and CBReturnData.rows==authority,'observer mutated or replaced authoritative rows')
  local view=expectIds(r,{'msg-old',pa,pb})
  assert(view[2].local_preview and view[2].translationState=='local_preview' and view[2].objects=='' and view[2].translatedObjects=='','preview invented translation state or clickable objects')
  assert(not text():find('A-original',1,true),'observer rendered synchronously instead of coalescing')
  ticks(1)
  assert(text():find('A-original',1,true) and text():find('B-original',1,true),'local original waited for a Feed instead of the next normal second event')
  assert(text():find(__LOCAL_SYNC__,1,true),'preview lacks original/synchronizing label')
  CBReturnCaptureObserver(a);assert(r.previewState.count==2,'duplicate observer allocated a second source')
  view[1].orig=hex('mutated retained');view[2].orig=hex('mutated preview');view[3]=nil
  assert(CBReturnData.rows[1].orig==old.orig and unhex(r.rows()[2].orig)=='A-original','reader view mutation escaped its defensive snapshot')
  local bb=seed('B1','B-original',30,b.id);bb.zh=hex('B-ready')
  local committed=publish({old,bb})
  expectIds(r,{'msg-old',pa,'msg-B1'})
  assert(r.previewState.count==1 and r.previewState.bytes==#'A-original','formal B did not release only its own preview bytes')
  local aa=seed('A1','A-original',20,a.id);aa.zh=hex('A-ready')
  r.anchors['all:all']={latest=false,id=pa,part=1}
  publish({bb,aa,old,deep(bb)})
  expectIds(r,{'msg-old','msg-A1','msg-B1'})
  assert(r.resolveAnchor(pa)=='msg-A1' and r.resolveAnchor(pb)=='msg-B1','preview anchor did not map to current formal IDs')
  assert(r.anchors['all:all'].id=='msg-A1' and not r.anchors['all:all'].latest,'takeover forced an anchored reader to latest')
  local aa2=seed('A2','later-source-segment',21,a.id)
  committed=publish({bb,aa2,aa,old,deep(aa)})
  expectIds(r,{'msg-old','msg-A1','msg-A2','msg-B1'})
  assert(r.previewState.count==0 and r.previewState.bytes==0,'formal split takeover retained temporary body')
  local owner=CBReturnData;local rawRows=CBReturnData.rows
  deliver(committed);expectIds(r,{'msg-old','msg-A1','msg-A2','msg-B1'})
  assert(CBReturnData==owner and CBReturnData.rows==rawRows,'duplicate valid snapshot changed authority identity')
end

-- Q11: source unread survives replacement once, and an older view does not jump.
do
  local history={};for index=1,30 do history[index]=seed(index,'history-'..index,index) end
  local r=start(history);click('ScrollTop');local before=firstBodyText();local anchor=state().anchors['all:all'].id
  local a=observe('unread:A','unseen-A');local b=observe('unread:B','unseen-B',{kind='whisper',channel=CHAT_TYPE_WHISPER})
  ticks(1)
  assert(unreadCount()==2,'preview unread differs: '..unreadCount())
  assert(firstBodyText()==before,'preview moved older first body: '..tostring(before)..' / '..tostring(firstBodyText()))
  assert(state().anchors['all:all'].id==anchor,'preview moved older saved anchor: '..tostring(anchor)..' / '..tostring(state().anchors['all:all'].id))
  local nextRows=deep(history);nextRows[#nextRows+1]=seed('UB','unseen-B',32,b.id)
  publish(nextRows);assert(unreadCount()==2 and firstBodyText()==before,'B-first takeover changed unread or scroll')
  nextRows[#nextRows+1]=seed('UA1','unseen-A',31,a.id)
  nextRows[#nextRows+1]=seed('UA2','unseen-A-part2',31.5,a.id);nextRows[#nextRows].order=33
  local same=publish(nextRows);deliver(same)
  assert(unreadCount()==2 and firstBodyText()==before and state().anchors['all:all'].id==anchor,'source split/duplicate recounted unread or moved old anchor')
end

-- Q12: legacy/no-source data is displayable, never guessed to be a preview source.
do
  local legacy=seed('legacy','legacy-original',1,false)
  local r=start({legacy});assert(r.confirmedSource(legacy)==nil,'legacy row fallback was accepted as reliable source')
  observe('legacy:source','new-original')
  local formal=seed('legacy-source','same-looking-new-original',2,false)
  publish({legacy,formal})
  assert(#r.rows()==3 and r.previewState.count==1,'source-less authority consumed a same-looking local preview')
  local count=r.previewState.count
  local invalids={
    {protocol=1},{publicationSession=string.rep('b',32)},{publicationSequence=0},{sourceId=hex('other:source')},
    {capture=false},{kind='npc'},{kind='system'},{kind='combat'},{direction='none'},{channel=-10002},
    {orig='81'},{orig=hex(string.rep('x',8001))},{who='0G'},{session=hex('g-500000-1-1')},
  }
  for index,fields in ipairs(invalids) do observe('invalid:'..index,'must-not-preview',fields) end
  CBReturnCaptureObserver{id='old:callback',channel=CHAT_TYPE_PARTY,kind='player',body='raw legacy'}
  assert(r.previewState.count==count,'missing protocol/evidence or invalid CP936 created a preview')
  publish({legacy,formal},{publicationSession=string.rep('c',32),publicationSequence=1})
  assert(r.previewState.count==0,'publisher replacement retained a prior preview')
  CBReturnData.publicationSession=nil;CBReturnData.publicationSequence=nil;r.previewTick()
  observe('missing:publisher','no-evidence')
  assert(r.previewState.count==0,'old protocol publication enabled local preview without current publisher proof')
end

-- Q12/Q18: Clear is precise at preview time and follows all later formal segments.
do
  local r=start({})
  local a=observe('clear:A','clear-target');local b=observe('clear:B','keep-private',{kind='whisper',channel=CHAT_TYPE_WHISPER})
  r.query='clear-target';click('Clear');r.query=''
  assert(r.hiddenSource(a) and not r.hiddenSource(b) and r.previewState.count==1,'filtered preview Clear hid a different source or retained its plaintext')
  expectIds(r,{r.previewId(b.id)})
  local a1=seed('CA1','clear-target',1,a.id);local b1=seed('CB1','keep-private',3,b.id)
  publish({a1,b1});expectIds(r,{'msg-CB1'})
  local a2=seed('CA2','late-clear-segment',2,a.id)
  publish({a2,b1,a1});expectIds(r,{'msg-CB1'})
  assert(#CBReturnData.rows==3 and not text():find('late-clear-segment',1,true),'cleared preview was deleted from authority or resurrected')
  local clearedIds={};for _,id in ipairs(avatarConfigs.LB_Allods_ChatBridgeDisplay.clearedIds) do clearedIds[id]=true end
  assert(clearedIds['msg-CA1'] and clearedIds['msg-CA2'],'preview Clear did not map later authoritative segment IDs')
  assert(not r.hidePreview(b1),'formal row Clear was enlarged to source suppression')
  local c1=seed('CC1','one-segment-target',4,'formal:C');local c2=seed('CC2','keep-other-segment',5,'formal:C')
  c1.zh=c1.orig;c2.zh=c2.orig
  publish({a1,a2,b1,c1,c2});r.query='one-segment-target';click('Clear');click('ViewAll')
  assert(not r.hiddenSource(c2) and text():find('keep-other-segment',1,true) and not text():find('one-segment-target',1,true),'normal formal Clear suppressed an entire source')
  local boundary=packets({b1,c1,c2},{publicationSession=string.rep('d',32),publicationSequence=1})
  deliver(boundary,1,#boundary-1)
  assert(r.hiddenSource(a),'an incomplete new publisher cleared committed privacy state')
  deliver(boundary,#boundary,#boundary)
  assert(#r.previewState.hiddenOrder<=512 and #r.previewState.anchorOrder==0 and next(r.previewState.anchorMap)==nil,
    'new publisher retained obsolete preview anchor metadata or grew the Clear ID ledger')
end

-- Q12/Q18: body destruction also reaches warmed layout/interaction caches,
-- including a deferred paint while a tooltip/drag guard blocks rendering.
do
  local function selectPreview(r,id)
    local values=r.rows();local value=values[1]
    r.selectedId=value.id;r.selectedSource=id;r.selectedSession=value.session
    assert(r.selected() and r.selected().local_preview,'privacy fixture did not select its preview')
    assert(r.layoutCache[value.id] and r.layoutCache[value.id].preview,'privacy fixture never warmed the actual preview cache')
  end
  local function destroyed(r,marker)
    privateFree(r.layoutCache,marker);privateFree(r.slots,marker)
    assert(r.selected()==nil,'expired/evicted/paused preview remained available to message actions')
  end
  local r=start({});observe('privacy:evict','PRIVATE_EVICT_BODY');ticks(1);selectPreview(r,'privacy:evict')
  for index=1,64 do observe('privacy:pressure'..index,'other bounded body') end
  destroyed(r,'PRIVATE_EVICT_BODY')
  r=start({});observe('privacy:expire','PRIVATE_EXPIRE_BODY');ticks(1);selectPreview(r,'privacy:expire')
  local transport=up(events.SCRIPT_LB_CHATBRIDGE_DATA,'feed');local blocked=transport.renderBlocked
  transport.renderBlocked=function() return true end
  ticks(59);destroyed(r,'PRIVATE_EXPIRE_BODY')
  transport.renderBlocked=blocked
  r=start({});observe('privacy:pause','PRIVATE_PAUSE_BODY');ticks(1);selectPreview(r,'privacy:pause')
  transport=up(events.SCRIPT_LB_CHATBRIDGE_DATA,'feed');blocked=transport.renderBlocked
  transport.renderBlocked=function() return true end
  publish({},{capture=false});destroyed(r,'PRIVATE_PAUSE_BODY')
  transport.renderBlocked=blocked
end

-- A preview copy is memory-only too: privacy destruction clears the actual
-- native editline even if a tooltip blocks the next full reader paint.
do
  for _,boundary in ipairs({'expire','capacity','pause','publisher','role'}) do
    local r=start({});local id='copy:'..boundary;local marker='PRIVATE_COPY_'..boundary
    observe(id,marker);ticks(1);r.open('message',r.rows()[1]);click('ReaderCopyOriginal')
    assert(r.dialog=='copy' and r.inputValue==marker and w.ReaderInput:GetText()==marker and w.ReaderInput.visible,'copy privacy fixture did not expose native selected text')
    local transport=up(events.SCRIPT_LB_CHATBRIDGE_DATA,'feed');local blocked=transport.renderBlocked
    transport.renderBlocked=function() return true end
    if boundary=='expire' then ticks(59)
    elseif boundary=='capacity' then for index=1,64 do observe('copy:pressure'..index,'other bounded body') end
    elseif boundary=='pause' then publish({},{capture=false})
    elseif boundary=='publisher' then publish({},{publicationSession=string.rep('f',32),publicationSequence=1})
    else world=3000000;play=0;login='g-3000000-2-1';ticks(1) end
    assert(r.dialog==nil and r.inputValue=='' and w.ReaderInput:GetText()=='' and not w.ReaderInput.visible,'privacy boundary retained temporary native copy text: '..boundary)
    assert(r.selected()==nil,'privacy boundary kept a temporary message action alive: '..boundary)
    privateFree(r.layoutCache,marker);privateFree(r.slots,marker)
    transport.renderBlocked=blocked
  end
  local r=start({});local value=observe('copy:handoff','original-before-authority');ticks(1)
  r.open('message',r.rows()[1])
  local formal=seed('handoff','original-before-authority',1,value.id);formal.zh=hex('latest-authoritative-translation')
  publish({formal})
  assert(r.dialog=='message' and r.selectedId=='msg-handoff' and r.selected().id=='msg-handoff','formal takeover closed the action card or retained a temporary selected ID')
  click('ReaderCopyTranslation')
  assert(w.ReaderInput:GetText()=='latest-authoritative-translation','preview-to-formal card action used stale text')
end

-- Q12/Q18: both independent capacity limits evict the oldest temporary source.
do
  local r=start({})
  for index=1,70 do observe('capacity:'..index,'small-'..index) end
  local values=r.rows()
  assert(r.previewState.count==64 and #values==64 and r.source(values[1])=='capacity:7' and r.source(values[64])=='capacity:70','64-source capacity did not evict exactly the oldest')
  assert(r.previewState.bytes<=65536 and #CBReturnData.rows==0,'capacity pressure mutated Feed or exceeded byte budget')
  r=start({})
  local body=string.rep('x',8000)
  for index=1,9 do observe('bytes:'..index,body) end
  values=r.rows()
  assert(r.previewState.count==8 and r.previewState.bytes==64000 and r.source(values[1])=='bytes:2','64-KiB body budget did not evict oldest independently of row count')
end

-- Q12: expiry uses the configured polling cadence without a Feed dependency.
do
  local r=start({});observe('ttl:fast','short-lived')
  ticks(59);assert(r.previewState.count==1,'default preview expired before the 60-second minimum')
  ticks(1);assert(r.previewState.count==0 and r.previewState.bytes==0 and #r.rows()==0,'default preview survived its bounded lifetime')
  local late=seed('late-after-expiry','late-formal',1,'ttl:fast');publish({late})
  expectIds(r,{'msg-late-after-expiry'})
  r=start({});publish({},{refreshSeconds=60});observe('ttl:slow','slow-refresh')
  assert(r.previewState.slots[1].lifetime==130,'slow refresh did not use 2*refresh+10 lifetime')
  ticks(129);assert(r.previewState.count==1,'slow refresh preview expired before a normal polling cycle')
  ticks(1);assert(r.previewState.count==0,'slow refresh preview lifetime was unbounded')
end

-- Q12/Q18: only complete pause/restart transitions clear previews; role clocks do too.
do
  local r=start({});observe('boundary:one','PRIVATE_BODY_BOUNDARY')
  local paused=packets({},{capture=false});deliver(paused,1,#paused-1)
  assert(r.previewState.count==1,'incomplete pause snapshot removed current content')
  deliver(paused,#paused,#paused)
  assert(r.previewState.count==0 and r.previewState.bytes==0,'committed pause retained temporary body')
  publish({},{capture=true});observe('boundary:two','PRIVATE_BODY_BOUNDARY')
  publish({});assert(r.previewState.count==1,'ordinary revision change was treated as a helper restart')
  publish({},{publicationSession=string.rep('e',32),publicationSequence=1})
  assert(r.previewState.count==0,'committed helper restart retained temporary body')
  observe('boundary:three','PRIVATE_BODY_BOUNDARY')
  world=3000000;play=0;login='g-3000000-2-1';ticks(1)
  assert(r.previewState.count==0,'role/login change did not clear preview before its next second event')
  observe('boundary:new-role','new-role-original')
  assert(r.previewState.count==1 and unhex(r.rows()[1].session)==login,'new login failed to establish its own preview')
  for _,store in ipairs({configs,avatarConfigs,logs}) do privateFree(store,'PRIVATE_BODY_BOUNDARY');privateFree(store,'PreviewAuthor');privateFree(store,'PreviewPeer') end
  r.resetPreview();assert(r.previewState.count==0 and r.previewState.bytes==0 and #r.rows()==0,'explicit privacy reset retained preview text')
end

-- A cold reader can have no session-bearing history. Its first accepted
-- observer must still arm clock-based role cleanup before any Feed arrives.
do
  CBReturnCaptureTick=nil;CBReturnFlushCapture=nil
  world,play=2000000,0;login='g-2000000-1-1';fresh({})
  local r=readerState();assert(r.currentSession=='','cold session fixture unexpectedly has retained login evidence')
  observe('cold:session','COLD_ROLE_PRIVATE');ticks(1)
  assert(r.currentSession==login and r.previewState.count==1,'first live session did not create cold preview')
  world=3000000;play=0;login='g-3000000-2-1';ticks(1)
  assert(r.previewState.count==0,'cold first observation did not arm role/login cleanup')
  privateFree(r.layoutCache,'COLD_ROLE_PRIVATE');privateFree(r.slots,'COLD_ROLE_PRIVATE')
end

-- Q18: continuous traffic/clearing bounds all metadata as well as body storage.
do
  local r=start({})
  for index=1,600 do
    observe('hidden:'..index,'PRIVATE_BODY_STRESS')
    local values=r.rows();assert(#values==1 and r.hidePreview(values[1]),'stress fixture could not hide current preview')
  end
  assert(r.previewState.count==0 and r.previewState.bytes==0 and #r.previewState.hiddenOrder==512 and #r.previewState.slots==0,'continuous Clear retained body or unbounded source metadata')
  for _,store in ipairs({configs,avatarConfigs,logs}) do privateFree(store,'PRIVATE_BODY_STRESS') end
end

-- Audit compositions use real visible buttons and Feed/DND/second handlers.
-- Run each independently so the before-fix snapshot records all regressions.
do
  local failures={}
  local function audit(name,fn)
    local ok,value=pcall(fn)
    if ok then print('PASS audit '..name..': '..(value or 'verified'))
    else failures[#failures+1]=name;print('FAIL audit '..name..': '..tostring(value)) end
    io.flush()
  end
  local function visibleClick(name)
    assert(w[name] and w[name]:IsVisibleEx(),'audit action is unreachable: '..name)
    click(name)
  end
  local function searchButton()
    if not w.ReaderSearch:IsVisibleEx() then visibleClick('ReaderTools') end
    visibleClick('ReaderSearch')
  end
  local function clearButton()
    if not w.Clear:IsVisibleEx() then visibleClick('ReaderTools') end
    visibleClick('Clear')
  end
  local function clearVisiblePreview(r,marker)
    assert(text():find(marker,1,true),'Clear fixture preview was not drawn')
    searchButton();w.ReaderInput:SetText(marker);visibleClick('ReaderApply')
    clearButton();visibleClick('ViewAll')
    assert(not text():find(marker,1,true),'visible Clear did not remove the requested preview')
  end
  local function sourceRow(r,id)
    for _,value in ipairs(r.rows()) do if r.source(value)==id then return value end end
  end
  local function clearIds()
    local ids={};for _,id in ipairs(avatarConfigs.LB_Allods_ChatBridgeDisplay.clearedIds) do ids[id]=true end
    return ids
  end
  for _,boundary in ipairs({'pause','publisher'}) do
    audit('clear-first-formal-and-late-'..boundary,function()
      local keep=seed('clear-control','retain-formal-control',1);keep.zh=keep.orig
      local r=start({keep});local marker='CLEARED_PREVIEW_'..boundary
      local a=observe('audit:clear:'..boundary,marker)
      local retired=observe('audit:retire:'..boundary,'RETIRED_LOCAL_BODY')
      ticks(1);clearVisiblePreview(r,marker)
      assert(r.hiddenSource(a) and r.previewState.count==1 and sourceRow(r,retired.id),'filtered Clear affected an unrelated preview')
      local a1=seed('AUDIT-1','CLEARED_FORMAL_FIRST',2,a.id);a1.zh=a1.orig
      local fields=boundary=='pause' and {capture=false} or {publicationSession=string.rep('b',32),publicationSequence=1}
      local batch=packets({keep,a1},fields);deliver(batch,1,#batch-1)
      assert(r.hiddenSource(a) and r.previewState.count==1 and sourceRow(r,retired.id),'incomplete snapshot retired live preview state')
      deliver(batch,#batch,#batch)
      assert(CBReturnData.revision==batch[1].revision and #CBReturnData.rows==2 and r.previewState.count==0 and r.previewState.bytes==0,
        'completed boundary did not preserve authoritative history and retire preview body')
      assert(next(r.previewState.anchorMap)==nil and not sourceRow(r,retired.id),'boundary retained obsolete preview anchor or interaction')
      privateFree(r.previewState,'RETIRED_LOCAL_BODY');privateFree(r.layoutCache,'RETIRED_LOCAL_BODY')
      local function hidden(row,marker)
        return not sourceRow(r,a.id) and not text():find(marker,1,true) and clearIds()[row.id]==true
      end
      local firstHidden=hidden(a1,'CLEARED_FORMAL_FIRST')
      local a2=seed('AUDIT-2','CLEARED_FORMAL_LATE',3,a.id);a2.zh=a2.orig
      publish({keep,a1,a2});local earlyLateHidden=hidden(a2,'CLEARED_FORMAL_')
      local a3=seed('AUDIT-3','CLEARED_FORMAL_LATEST',4,a.id);a3.zh=a3.orig
      publish({keep,a1,a2,a3},{capture=true});local latestHidden=hidden(a3,'CLEARED_FORMAL_')
      assert(firstHidden and earlyLateHidden and latestHidden,'cleared source resurrected across '..boundary..': firstHidden='..tostring(firstHidden)
        ..', firstLateHidden='..tostring(earlyLateHidden)..', latestHidden='..tostring(latestHidden))
      expectIds(r,{keep.id});assert(#r.previewState.hiddenOrder==1 and r.hiddenSource(a),'bounded source tombstone was discarded before later segments')
      assert(#CBReturnData.rows==4 and text():find('retain-formal-control',1,true),'clearing a preview erased authority or hid the formal control')
      for _,store in ipairs({r.previewState.hidden,r.previewState.hiddenOrder,r.previewState.anchorMap,configs,avatarConfigs,logs}) do
        privateFree(store,marker);privateFree(store,'PreviewAuthor');privateFree(store,'PreviewPeer')
      end
      return 'first and two late formal parts hidden, formal control intact, one ID tombstone'
    end)
  end

  audit('clear-tombstone-login-isolation',function()
    local r=start({});local marker='OLD_LOGIN_PREVIEW';local a=observe('audit:login-source',marker)
    ticks(1);clearVisiblePreview(r,marker)
    local old=seed('OLD-LOGIN','OLD_LOGIN_FORMAL',1,a.id);old.zh=old.orig
    publish({old},{publicationSession=string.rep('b',32),publicationSequence=1})
    local hiddenBefore=not sourceRow(r,a.id) and r.hiddenSource(a)
    world=3000000;play=0;login='g-3000000-2-1';ticks(1)
    local current=seed('NEW-LOGIN','CURRENT_LOGIN_FORMAL',2,a.id);current.zh=current.orig
    publish({old,current});local currentVisible=text():find('CURRENT_LOGIN_FORMAL',1,true)~=nil
    assert(hiddenBefore and currentVisible and not r.hiddenSource(current),
      'same source in new login was suppressed, or original tombstone was lost before login changed: oldHidden='..tostring(hiddenBefore)..', newVisible='..tostring(currentVisible))
    assert(not text():find('OLD_LOGIN_FORMAL',1,true),'cleared old-login formal ID was resurrected by login switch')
    return 'old login stays cleared; same source ID in new login remains visible'
  end)

  audit('dnd-pause-clears-every-native-line',function()
    local keep=seed('dnd-control','FORMAL_DND_CONTROL',1);keep.zh=keep.orig
    local r=start({keep});local marker='DND_TMP_PRIVATE';local pad=string.rep(' DndPadWord',8)
    local a=observe('audit:dnd',marker..' one'..pad..' '..marker..' two'..pad..' '..marker..' tri',{who=hex('N')});ticks(1)
    local preview,formal,firstPreview={},{},nil
    for i=1,12 do
      local line,button=w['Line'..i],w['ReaderRow'..i]
      if button:IsVisibleEx() and r.slots[i] and r.slots[i].id==r.previewId(a.id) then firstPreview=i end
      if line:IsVisibleEx() and (line.values.value or ''):find('FORMAL_DND_CONTROL',1,true) then
        formal[#formal+1]={line=line,button=button,index=i,body=line.values.value,original=line.values.original,format=line.format,shown=button:IsVisibleEx()}
      end
    end
    local before=text()
    assert(firstPreview and #formal==1 and formal[1].index<firstPreview and before:find(marker..' one',1,true)
      and before:find(marker..' two',1,true) and before:find(marker..' tri',1,true),'DND fixture did not paint the full multipart preview/control: '..before)
    -- Our preview is the final source. Enumerate every visible physical row
    -- after its action, including any prefix-only and action-less continuation.
    for i=firstPreview,12 do
      local line=w['Line'..i]
      if line:IsVisibleEx() then preview[#preview+1]={line=line,button=w['ReaderRow'..i],index=i} end
    end
    assert(#preview>=3,'DND fixture failed to draw at least three preview physical lines')
    local grip=w.ResizeHandle;local feed=up(events.SCRIPT_LB_CHATBRIDGE_DATA,'feed')
    assert(grip:IsVisibleEx() and grip.dndId,'DND fixture lacks visible resize grip')
    events.EVENT_DND_PICK_ATTEMPT{srcId=grip.dndId,kbFlags=0,posX=100,posY=100}
    assert(grip.picked and feed.renderBlocked(),'native DND handler did not defer painting')
    local paused=packets({keep},{capture=false});deliver(paused,1,#paused-1)
    for _,part in ipairs(preview) do assert(part.line:IsVisibleEx(),'incomplete pause withdrew a visible preview line') end
    deliver(paused,#paused,#paused)
    assert(CBReturnData.capture==false and r.previewState.count==0 and feed.renderBlocked() and feed.renderPending,
      'complete pause did not retire the source with full repaint still deferred')
    local leaks={}
    for _,part in ipairs(preview) do
      local clean=pcall(function()
        privateFree(part.line.values,marker);privateFree(part.line.classValues,marker)
      end)
      if not clean or part.line:IsVisibleEx() or (part.line.values.value or '')~='' or (part.line.values.original or '')~=''
        or part.button:IsVisibleEx() or r.slots[part.index]~=nil then leaks[#leaks+1]=part.index end
    end
    for _,part in ipairs(formal) do
      assert(part.line:IsVisibleEx() and part.line.values.value==part.body and part.line.values.original==part.original and part.line.format==part.format
        and part.button:IsVisibleEx()==part.shown and r.slots[part.index] and r.slots[part.index].id==keep.id,
        'privacy cleanup changed retained formal body or action during DND')
    end
    events.EVENT_DND_DROP_ATTEMPT{srcId=grip.dndId}
    assert(grip.dropped and not text():find(marker,1,true),'preview stayed visible after DND released')
    assert(#leaks==0,'complete pause left temporary native TextView values or action widgets on physical lines '..table.concat(leaks,','))
    return #preview..' native TextViews blank and hidden before drop; their action retired, formal control unchanged'
  end)

  for _,boundary in ipairs({'expire','pause','capacity'}) do
    audit('search-focus-after-preview-'..boundary,function()
      local r=start({});local a=observe('audit:prior-selection','PRIOR_TEMPORARY_SELECTION');ticks(1)
      local action
      for i=1,12 do
        if r.slots[i] and r.slots[i].id==r.previewId(a.id) and w['ReaderRow'..i]:IsVisibleEx() then action='ReaderRow'..i;break end
      end
      assert(action,'fixture did not present a clickable preview detail')
      visibleClick(action);assert(r.dialog=='message' and r.selected() and r.selected().local_preview,'preview detail click did not select its source')
      visibleClick('ReaderClose');searchButton()
      local native=w.ReaderInput;native:SetText('unsubmitted query');native:SetFocus(true)
      assert(r.dialog=='search' and native:IsVisibleEx() and native.focus==true,'fixture did not arm an unrelated focused search editor')
      if boundary=='expire' then ticks(59)
      elseif boundary=='pause' then publish({},{capture=false})
      else for i=1,64 do observe('audit:focus-pressure:'..i,'other temporary body') end;ticks(1) end
      assert(not sourceRow(r,a.id),'fixture did not retire the previously opened preview on '..boundary)
      assert(r.dialog=='search' and w.ReaderInput==native and native:IsVisibleEx() and native.focus==true and native:GetText()=='unsubmitted query',
        'retiring previous preview cleared or closed the current search editor: dialog='..tostring(r.dialog)..', text='..native:GetText())
      return 'search keeps the original visible editline, focus and unsent text'
    end)
  end

  audit('formal-mixed-source-order-and-anchor',function()
    local old=seed('order-old','retained-order',1);old.zh=old.orig
    local r=start({old});local segments={}
    for i=1,30 do segments[i]='ORDER_SOURCE_A segment '..i end
    local raw=table.concat(segments,'\n');local a=observe('audit:order-A',raw);local pa=r.previewId(a.id);ticks(1)
    expectIds(r,{old.id,pa})
    assert(w.ScrollTop:IsVisibleEx(),'ordering fixture did not make scroll reachable');reactions.reader_wheel_up()
    local key=r.key();local anchored=deep(r.anchors[key]);local visibleBefore=firstBodyText()
    assert(anchored.id==pa and not anchored.latest and anchored.part>1 and text():find('ORDER_SOURCE_A',1,true),'ordering fixture was not browsing within the preview')
    local c=seed('order-C','later-system',3,'audit:order-C');c.channel=-10105;c.kind='system';c.direction='none';c.zh=c.orig
    publish({old,c})
    local held=r.anchors[key]
    assert(held.id==pa and not held.latest and held.part==anchored.part and firstBodyText()==visibleBefore,'unrelated formal insert moved the live source anchor')
    local aa=seed('order-A',raw,2,a.id);aa.zh=aa.orig
    local commit=publish({old,aa,c,deep(aa)});deliver(commit)
    expectIds(r,{old.id,aa.id,c.id})
    local landed=r.anchors[key]
    assert(r.resolveAnchor(pa)==aa.id and landed.id==aa.id and not landed.latest and text():find('ORDER_SOURCE_A',1,true)
      and r.previewState.count==0,'formal takeover lost the source anchor or left a preview duplicate')
    return 'order=old/A/C, replay/dedup exact, viewport still anchored to source A'
  end)

  for _,transition in ipairs({'takeover','eviction'}) do
    audit('one-layout-after-preview-'..transition,function()
      -- A retained formal row fixes the same-login separator to the same ID.
      -- Count *all* wrap calls, not only body hits or newly visible widgets.
      local old=seed('cache-retained','cache-retained-formal',1);old.zh=old.orig
      local r=start({old});local a
      for i=1,64 do a=observe('audit:cache:'..i,'CACHE_WARM_'..i) end;ticks(1)
      assert(r.previewState.count==64,'warm fixture did not reach the capacity limit')
      for i=1,64 do assert(r.layoutCache[r.previewId('audit:cache:'..i)],'preview did not warm layout cache at source '..i) end
      local painter=up(reactions.button_click,'render');local original,slot
      for i=1,150 do local name,value=debug.getupvalue(painter,i);if name=='entryPieces' then original,slot=value,i;break end end
      assert(slot,'fixture could not observe the actual production wrapping closure')
      local calls={};debug.setupvalue(painter,slot,function(body,...)
        calls[#calls+1]=body;return original(body,...)
      end)
      if transition=='takeover' then
        local formal=seed('cache-formal','CACHE_WARM_64',65,a.id);formal.zh=hex('CACHE_FORMAL_TRANSLATION')
        publish({old,formal});assert(r.previewState.count==63 and sourceRow(r,a.id).id==formal.id,'single-source formal takeover did not occur')
      else
        observe('audit:cache:65','CACHE_WARM_65');ticks(1)
        assert(r.previewState.count==64 and not sourceRow(r,'audit:cache:1') and sourceRow(r,'audit:cache:65'),'single-source capacity eviction did not occur')
      end
      debug.setupvalue(painter,slot,original)
      local expected=transition=='takeover' and 'CACHE_FORMAL_TRANSLATION' or 'CACHE_WARM_65'
      assert(#calls==1 and calls[1]==expected,'entryPieces='..#calls..', only changed body '..expected..' should rewrap')
      return 'entryPieces=1, changed body only; remaining 63 warm layouts preserved'
    end)
  end
  audit('real-capture-pairing-window-publisher-switch',function()
    local r=start({});local actual=CBReturnCaptureObserver;local accepted={}
    CBReturnCaptureObserver=function(value) accepted[#accepted+1]=deep(value);return actual(value) end
    assert(loadfile(__CAPTURE__))()
    local previous,nextPublisher=CBReturnData.publicationSession,string.rep('b',32)
    local oldBody,newBody='OLD_QUEUED_PLAIN','NEW_PUBLISHER_PLAIN'
    local function receive(body)
      events.EVENT_CHAT_MESSAGE{sender='PlainAuthor',msg=body,chatType=CHAT_TYPE_PARTY,shard='ShardA'}
    end
    receive(oldBody)
    assert(#accepted==0 and r.previewState.count==0,'old lone plain had already left the capture pairing window')
    publish({},{capture=true,publicationSession=nextPublisher,publicationSequence=1})
    assert(CBReturnData.capture==true and CBReturnData.publicationSession==nextPublisher,'fixture did not commit same-capture publisher replacement')
    ticks(1);local visibleAtTick=text():find(oldBody,1,true)~=nil
    CBReturnFlushCapture();ticks(1)
    local renderedOld=visibleAtTick or text():find(oldBody,1,true)~=nil or r.previewState.count~=0
    receive(newBody);ticks(1)
    local newView=r.rows();local oldUnderNew,oldUnderOld,newUnderNew=0,0,0
    for _,value in ipairs(accepted) do
      if value.orig==hex(oldBody) then
        if value.publicationSession==previous then oldUnderOld=oldUnderOld+1 else oldUnderNew=oldUnderNew+1 end
      elseif value.orig==hex(newBody) and value.publicationSession==nextPublisher and value.publicationSequence==1 then newUnderNew=newUnderNew+1 end
    end
    CBReturnCaptureObserver=actual
    assert(not renderedOld and oldUnderNew==0 and oldUnderOld==1,'old pending plain crossed publication boundary: oldPublisher='..oldUnderOld
      ..', replacementPublisher='..oldUnderNew..', visible='..tostring(renderedOld))
    assert(newUnderNew==1 and #newView==1 and newView[1].local_preview and newView[1].orig==hex(newBody) and text():find(newBody,1,true),
      'new publisher suppressed or duplicated its own lone plain')
    return 'queued plain flushed once under retired publisher, never painted in new publisher; new plain painted once at next tick'
  end)
  assert(#failures==0,'preview audit regressions: '..table.concat(failures,', '))
end

-- Actual ChatCapture publisher: exact CP936 hex metadata and current publisher
-- proof cross the observer, while rich objects remain plain preview text.
do
  local r=start({});local actual=CBReturnCaptureObserver;local captured
  CBReturnCaptureObserver=function(value) captured=deep(value);return actual(value) end
  assert(loadfile(__CAPTURE__))()
  local who,body,peer=__CP936_WHO__,__CP936_BODY__,__CP936_PEER__
  events.EVENT_CHAT_MESSAGE{sender=who,msg=body,chatType=CHAT_TYPE_WHISPER,recipient=peer,shard='ShardA'}
  CBReturnFlushCapture()
  assert(captured and captured.protocol==2 and captured.encoding=='cp936-hex' and captured.capture==true,'capture observer lacks explicit v2 acceptance contract')
  assert(captured.sourceId==hex(captured.id) and captured.who==hex(who) and captured.orig==hex(body)
    and captured.recipient==hex(peer) and captured.shard==hex('ShardA') and captured.session==hex(captured.gameSession),'capture observer mixed raw bytes with Feed-hex display fields')
  assert(captured.publicationSession==CBReturnData.publicationSession and captured.publicationSequence==CBReturnData.publicationSequence,'capture observer has no current publication proof')
  assert(r.previewState.count==1 and r.rows()[1].orig==hex(body),'real ChatCapture did not create a correct local preview')
  local object={GetText=function() return 'ItemLabel' end,GetType=function() return 1 end,GetId=function() return 42 end}
  events.EVENT_CHAT_MESSAGE_WITH_OBJECTS{sender='ObjectAuthor',chatType=CHAT_TYPE_PARTY,messages={[0]={text='item preview ',item=object}}}
  ticks(1)
  local values=r.rows();local last=values[#values]
  assert(r.previewState.count==2 and text():find('ItemLabel',1,true),'real equipment preview missed the next normal second event')
  assert(last.orig:find(hex('ItemLabel'),1,true) and last.objects=='' and last.translatedObjects=='','local object preview created a native clickable object')
  CBReturnCaptureObserver=actual
end
print('PASS: Q11 preview appears by the next normal second event without Feed; A/B observation order, B-first result, exact row.id dedupe, late source segments, source unread and anchored scroll remain stable.')
print('PASS: Q12 legacy/no-source fallback, protocol/current-publisher/CP936 guards, source-specific preview Clear and late authoritative ID mapping, 64 sources/64 KiB, 60/130-second expiry, full-commit pause/restart and login privacy boundaries.')
print('PASS: Q18 600 filtered preview clears keep hidden IDs at 512 and temporary bodies/slots at zero; warmed layout/slot/selection caches and native copy text are destroyed on expiry/eviction/pause/restart/login even with paint blocked; formal takeover keeps fresh card actions. Config/log privacy and actual ChatCapture v2 text-only metadata hold.')
'''


def main():
    with tempfile.TemporaryDirectory(prefix='cb-preview-') as temporary:
        directory = Path(temporary)
        addon = build_package.generate_addon(directory / 'Addon')
        display_prefix = test_display.HARNESS.split("CBReturnData={revision='fixture'", 1)[0]
        reader_prefix = test_reader.HARNESS.split('-- Observe the actual production layout closure', 1)[0]
        reader_prefix = reader_prefix.replace("revision='reader-fixture'", "revision='previewfixture'")
        needle = "gameEncoding=936,rowOrder='oldest-first'"
        assert needle in reader_prefix, 'reader native prefix publication insertion point changed'
        reader_prefix = reader_prefix.replace(needle, "publicationSession=string.rep('a',32),publicationSequence=1," + needle)
        text = display_prefix + reader_prefix + HARNESS
        replacements = {
            '__FORM__': test_display.widget_expression(addon / 'MainForm.(WidgetForm).xdb'),
            '__BRIDGE__': fixture.literal((addon / 'Bridge.lua').as_posix()),
            '__CAPTURE__': fixture.literal((addon / 'ChatCapture.lua').as_posix()),
            '__NEW_BADGE__': fixture.lua_bytes('新消息：0'.encode('gbk')),
            '__NEW_MESSAGES__': fixture.lua_bytes('新消息：'.encode('gbk')),
            '__LOCAL_SYNC__': fixture.lua_bytes('原文·同步中'.encode('gbk')),
            '__CP936_WHO__': fixture.lua_bytes('原文作者'.encode('gbk')),
            '__CP936_BODY__': fixture.lua_bytes('Нужен хил，請來幫忙。'.encode('gbk')),
            '__CP936_PEER__': fixture.lua_bytes('收件人'.encode('gbk')),
        }
        for key, value in replacements.items():
            text = text.replace(key, value)
        test = directory / 'preview.lua'
        test.write_text(text, encoding='ascii')
        lua51_preflight.compile_lua51((addon / 'Bridge.lua', addon / 'ChatCapture.lua', test))
        subprocess.run([str(fixture.COMPILER), str(test)], check=True)
        print('PASS: generated production Lua and independent preview harness compile under reference Lua 5.1.')


if __name__ == '__main__':
    main()
