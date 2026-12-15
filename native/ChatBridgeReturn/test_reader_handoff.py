"""Handoff A4/A5/A6, compact-reader and layout-cache regressions in real Lua."""
from pathlib import Path
import subprocess
import tempfile
import build_package
import test_display
import test_support as fixture

HARNESS = r'''
local function up(fn,field)
  for n=1,150 do local key,value=debug.getupvalue(fn,n);if key==field then return value,n end;if not key then break end end
  error('missing handoff fixture upvalue '..field)
end
local function runtime() return up(reactions.button_click,'reader'),up(reactions.button_click,'render') end
local function counts()
  local values={};local r=runtime()
  for i=1,12 do if w['Line'..i].visible and r.slots[i] then values[r.slots[i].id]=true end end
  local n=0;for _ in pairs(values) do n=n+1 end;return n
end
local function small(history)
  converter.fullVirtualSizeX=1280;converter.fullVirtualSizeY=720
  converter.realSizeX=1280;converter.realSizeY=720
  fresh(history)
  avatarConfigs.LB_Allods_ChatBridgeDisplay.windowWidth=420
  avatarConfigs.LB_Allods_ChatBridgeDisplay.windowHeight=337
  load()
end
local function visibleClick(name)
  assert(w[name] and w[name]:IsVisibleEx(),'handoff action is not visibly reachable: '..name)
  reactions.button_click{widget=w[name]}
end
local function openSettings()
  if not w.Settings:IsVisibleEx() then visibleClick('ReaderTools') end
  visibleClick('Settings')
end
local function closeSettings()
  if w.Settings:IsVisibleEx() then visibleClick('Settings')
  else visibleClick('ReaderTools');visibleClick('ReaderClose') end
end
-- Q08: CP936 trail bytes are not independent ASCII letters, even after folding.
do
  local a,b,c=row(1),row(2),row(3)
  for _,v in ipairs({a,b,c}) do v.who=hex(__AUTHOR__);v.zh=hex(__BODY__) end
  a.orig=hex(__LONG__);b.orig=hex(__GATE__);c.orig=hex(__OTHER__)
  fresh({a,b,c});click('ReaderSearch');w.ReaderInput:SetText(__LONG_CHAR__);click('ReaderApply')
  local r=runtime();assert(r.matches(a) and not r.matches(b) and not r.matches(c),'CP936 folding conflated LONG/GATE')
  click('Clear');assert(#avatarConfigs.LB_Allods_ChatBridgeDisplay.clearedIds==1 and avatarConfigs.LB_Allods_ChatBridgeDisplay.clearedIds[1]=='msg-1','CP936 Clear hid a different character')
  click('ReaderSearch');w.ReaderInput:SetText('L');click('ReaderApply')
  assert(not r.matches(a) and not r.matches(b) and not r.matches(c),'ASCII L matched a CP936 trail byte')
end
-- Q07: compose only acknowledges a successfully rendered body above its dock.
do
  local sawHidden=false
  for _,viewportHeight in ipairs({240,337}) do
    local history={};for i=1,40 do history[i]=row(i,'short') end
    small(history);converter.fullVirtualSizeY=viewportHeight;converter.realSizeY=viewportHeight;load();click('Compose')
    CBReturnCaptureObserver{id='capture:41',channel=CHAT_TYPE_WHISPER,kind='whisper',direction='in'}
    local v=row(41,'private',CHAT_TYPE_WHISPER,'whisper');v.zh=hex('private visible')
    local updated=deep(history);updated[#updated+1]=v
    deliverFeedSnapshot{rows=updated}
    local shown=text():find('private visible',1,true)~=nil
    if shown then
      assert(unreadCount()==0,'successfully rendered private body was not acknowledged')
      for i=1,12 do local line=w['Line'..i];if line.visible then assert(line.placement.posY+line.placement.sizeY<=w.ComposePanel.placement.posY,'compose acknowledged an overlapping body') end end
    else
      sawHidden=true;assert(unreadCount()==1,'occluded compose acknowledged private body')
      assert(w.ReaderUnread.visible and w.ReaderUnread.values.button_label==__NEW_MESSAGES__..'1','occluded published unread lost clickable badge')
    end
    click('Compose');converter.fullVirtualSizeY=720;converter.realSizeY=720;load()
    assert(text():find('private visible',1,true) and unreadCount()==0,'visible private body was not acknowledged')
    click('ReaderParty');click('Compose')
    CBReturnCaptureObserver{id='capture:42',channel=CHAT_TYPE_WHISPER,kind='whisper',direction='in'}
    updated[#updated+1]=row(42,'hidden private',CHAT_TYPE_WHISPER,'whisper');deliverFeedSnapshot{rows=updated}
    click('Compose');assert(unreadCount()==1,'closing compose acknowledged a channel-filtered private body')
    click('ReaderUnread');assert(unreadCount()==0,'unread action did not reveal filtered private body')
  end
  assert(sawHidden,'short viewport fixture failed to exercise an occluded body')
end
-- Q09: actions re-resolve the current stable row; pending never claims a translation.
do
  fresh({row(1,'hello')});CBReturnData.rows[1].translationState='pending';CBReturnData.rows[1].zh=CBReturnData.rows[1].orig;load()
  openMessage();click('ReaderCopyTranslation')
  assert(w.ReaderInput.visible and w.ReaderInput:GetText()=='' and w.ReaderHint.values.value:find(__PENDING_COPY__,1,true),'pending original masqueraded as translated copy')
  click('ReaderClose');openMessage()
  local v=deep(CBReturnData.rows[1]);v.translationState='ready';v.zh=hex('latest translation')
  deliverFeedSnapshot{rows={v}}
  click('ReaderCopyTranslation');assert(w.ReaderInput.visible and w.ReaderInput:GetText()=='latest translation','open card copied stale row table')
  click('ReaderClose');openMessage();deliverFeedSnapshot{rows={row(2,'neighbor')}};click('ReaderCopyBoth')
  assert(w.ReaderInput:GetText()=='' and w.ReaderHint.values.value:find(__TRIMMED__,1,true),'trimmed selection copied adjacent row')
end
-- Q14: filtered exploration has a return anchor, and ordinary details preserve it.
do
  local history={};for i=1,40 do history[i]=row(i,'message '..i);history[i].who=hex(i%2==0 and 'Bob' or 'Alice') end
  fresh(history);click('ScrollTop');reactions.reader_wheel_down();local before=firstText();local saved=deep(state().anchors['all:all'])
  openMessage();click('ReaderClose');assert(firstText()==before,'message detail moved historical part')
  click('ReaderSearch');w.ReaderInput:SetText('message 1');click('ReaderApply')
  local r=runtime();assert(state().anchors['all:all'].id==saved.id and state().anchors['all:all'].part==saved.part,'search replaced return anchor')
  click('ViewAll');assert(firstText()==before,'search exit did not return to historical message/part')
  openMessage();click('ReaderPeer');assert(r.peer,'person action did not enter a filter')
  click('ViewAll');assert(firstText()==before,'person exit did not restore historical part')
  click('ReaderSearch');w.ReaderInput:SetText('draft query');w.ReaderInput:SetFocus(true)
  local owner=w.ReaderInput;local changed=deep(history);changed[40].zh=hex('updated outside the search card')
  deliverFeedSnapshot{rows=changed}
  assert(w.ReaderInput==owner and w.ReaderInput:GetText()=='draft query' and w.ReaderInput.focus,'Feed interrupted native search selection/focus')
  click('ReaderClose');assert(firstText()==before,'unsubmitted search close moved old part')
  local party,private=row(1,'party'),row(2,'private',CHAT_TYPE_WHISPER,'whisper');party.capturedAtMs=1760000000000;private.capturedAtMs=party.capturedAtMs
  fresh({party,private});click('Settings');click('Timestamp');click('Settings')
  local p=w.Line1.values.value or '';local q=w.Line2.values.value or ''
  assert(p:match('^%[%d%d:%d%d%] ') and q:match('^%[%d%d:%d%d%] ') and p:sub(1,8)==q:sub(1,8),'private direction replaced timestamp preference')
end
-- Q14: blank Apply is a cancel, or restores the view before exploration.
do
  local history={};for i=1,40 do history[i]=row(i,'message '..i) end
  for _,narrow in ipairs({false,true}) do
    if narrow then small(history) else fresh(history) end
    visibleClick('ScrollTop');reactions.reader_wheel_down()
    local before=firstText();local old=deep(state().anchors['all:all']);local r=runtime()
    assert(old.id and old.id~='msg-40','blank search did not start in history')
    local function search(value)
      if not w.ReaderSearch:IsVisibleEx() then visibleClick('ReaderTools') end
      visibleClick('ReaderSearch');w.ReaderInput:SetText(value);visibleClick('ReaderApply')
    end
    search('')
    assert(firstText()==before and r.returnView==nil,'Q14 empty Apply moved history or retained a return view')
    search('message 2');assert(r.query~='' and r.returnView,'search failed to begin exploration')
    search('')
    local restored=state().anchors['all:all']
    assert(firstText()==before and r.returnView==nil and restored.id==old.id and restored.part==old.part,'Q14 clearing an active query failed to restore original message/part')
  end
end
-- Q13/Q18: the native resize label/row geometry must not oscillate at a one-pixel seam.
for _,axis in ipairs({'width','height'}) do
  fresh({row(1,'short')});local r=runtime();local start=deep(mainForm.placement)
  assert(r.tight and w.ResizeHandle:IsVisibleEx(),'unified chat fixture did not start with a visible resize target')
  local id=w.ResizeHandle.dndId
  events.EVENT_DND_PICK_ATTEMPT{srcId=id,kbFlags=0,posX=100,posY=100}
  local function drag(value)
    events.EVENT_DND_DRAG_TO{srcId=id,
      posX=100+(axis=='width' and value-start.sizeX or 0)*converter.realSizeX/converter.fullVirtualSizeX,
      posY=100+(axis=='height' and value-500 or 0)*converter.realSizeY/converter.fullVirtualSizeY}
    return r.tight
  end
  local seam=axis=='width' and 540 or 400
  assert(drag(seam-1),'narrow layout was not reached')
  for i=1,3 do assert(drag(seam) and drag(seam-1),'Q13/Q18 layout oscillated at the native '..axis..' seam') end
  assert(drag(seam+20) and drag(seam-1),'unified chat layout changed at an obsolete breakpoint')
  events.EVENT_DND_DROP_ATTEMPT{srcId=id}
  assert(r.tight,'layout switched again on drop at the same size')
end
-- Q14: root forceWheel events must not browse the hidden reader behind cards.
-- Start within a split message so returning to the same ID alone is insufficient.
do
  local history={};for index=1,40 do history[index]=row(index,'message '..index) end
  local words={};for index=1,24 do words[index]=string.format('p%02d',index) end
  history[1].zh=hex(table.concat(words,' '))
  local function covered(context)
    local r=runtime();local message=r.dialog=='message'
    for index=1,12 do
      for _,prefix in ipairs({'Line','ReaderRow','MessageRule'}) do
        local item=w[prefix..index]
        if message and prefix~='ReaderRow' and item:IsVisibleEx() then
          assert(r.messageSheetTop and r.messageSheetBottom and r.messageSheetBottom>r.messageSheetTop and
            (item.placement.posY+item.placement.sizeY<=r.messageSheetTop or item.placement.posY>=r.messageSheetBottom),
            'message sheet overlaps a retained reading line')
        else assert(not item:IsVisibleEx(),context..': covered card retained '..prefix..index) end
      end
    end
    for _,name in ipairs({'Page','ScrollTop','ScrollBottom','ScrollBar'}) do
      assert(not w[name]:IsVisibleEx(),context..': covered card retained '..name)
    end
    assert(w.ReaderClose:IsVisibleEx(),context..': card lost its visible close action')
  end
  for _,narrow in ipairs({false,true}) do
    for _,card in ipairs({'search','message','more'}) do
      for _,direction in ipairs({'up','down'}) do
        if narrow then small(history) else fresh(history) end
        visibleClick('ScrollTop');reactions.reader_wheel_down()
        local before=firstText();local anchor=deep(state().anchors['all:all'])
        local pageBefore=w.Page.values.value;local geometry=deep(mainForm.placement)
        local owner,dataOwner=mainForm,CBReturnData
        local context=(narrow and '420x337' or '700x500')..' '..card..' wheel '..direction
        assert(anchor.id=='msg-1' and anchor.part>1,context..': fixture did not start inside a split message')
        if card=='search' then
          if not w.ReaderSearch:IsVisibleEx() then visibleClick('ReaderTools');covered(context..' More entry') end
          visibleClick('ReaderSearch');w.ReaderInput:SetText('unsubmitted modal-wheel query');w.ReaderInput:SetFocus(true)
        elseif card=='more' then visibleClick('ReaderTools')
        else
          local action
          for index=1,12 do if w['ReaderRow'..index]:IsVisibleEx() then action='ReaderRow'..index;break end end
          assert(action,context..': split-message viewport has no visible message action')
          visibleClick(action)
        end
        covered(context)
        reactions['reader_wheel_'..direction]()
        covered(context..' after wheel')
        if card=='search' then
          assert(w.ReaderInput:IsVisibleEx() and w.ReaderInput:GetText()=='unsubmitted modal-wheel query' and w.ReaderInput.focus==true,context..': root wheel disturbed the native search editor')
        end
        visibleClick('ReaderClose')
        local restored=state().anchors['all:all']
        assert(firstText()==before and restored.id==anchor.id and restored.part==anchor.part,context..': closing moved first='..tostring(firstText())..' expected='..tostring(before)..' anchor='..tostring(restored.id)..':'..tostring(restored.part)..' expected='..tostring(anchor.id)..':'..tostring(anchor.part)..' page='..tostring(w.Page.values.value)..' was='..tostring(pageBefore))
        assert(w.Page.values.value==pageBefore,context..': closing the card changed the history page')
        assert(mainForm==owner and CBReturnData==dataOwner,context..': wheel replaced a native/data owner')
        for _,key in ipairs({'posX','posY','sizeX','sizeY'}) do assert(mainForm.placement[key]==geometry[key],context..': closing the card changed reader '..key) end
      end
    end
  end
end
-- Q14: abandoning an unsubmitted search must not become a later return target.
do
  local history={};for index=1,40 do history[index]=row(index,'message '..index) end
  for _,narrow in ipairs({false,true}) do
    if narrow then small(history) else fresh(history) end
    local function search()
      if not w.ReaderSearch:IsVisibleEx() then visibleClick('ReaderTools') end
      visibleClick('ReaderSearch')
    end
    local initial=firstText()
    search();w.ReaderInput:SetText('cancelled search draft');visibleClick('ReaderClose')
    assert(firstText()==initial,'closing an unsubmitted search moved the original view')
    visibleClick('ReaderParty');visibleClick('ScrollTop');reactions.reader_wheel_down()
    local before=firstText();local anchor=deep(state().anchors['players:party'])
    assert(state().filter=='party' and anchor and not anchor.latest,'cancelled-search fixture did not establish a historical party view')
    search();w.ReaderInput:SetText('message 1');visibleClick('ReaderApply')
    assert(text():find('translated-1',1,true),'search Apply did not expose its actual matching messages')
    visibleClick('ViewAll')
    local restored=state().anchors['players:party']
    assert(state().filter=='party' and avatarConfigs.LB_Allods_ChatBridgeDisplay.view=='players' and firstText()==before
      and restored.id==anchor.id and restored.part==anchor.part,'cancelled search left a stale return target for later party search')
  end
end
-- Q14: repeated status clicks keep the original compose/settings return card.
do
  for _,returnCard in ipairs({'compose','settings'}) do
    small({row(1,'status return')})
    if returnCard=='compose' then
      visibleClick('Compose');w.ComposeInput:SetText('unsubmitted status-return draft');reactions.compose_changed()
    else visibleClick('ReaderTools');visibleClick('Settings') end
    local input=w.ComposeInput;local owner,dataOwner=mainForm,CBReturnData
    local geometry=deep(mainForm.placement)
    visibleClick('ReaderStatus')
    assert(w.ReaderInput:IsVisibleEx() and not w.ComposeInput:IsVisibleEx() and not w.FontDown:IsVisibleEx(),'status did not fully replace its prior card')
    visibleClick('ReaderStatus')
    assert(w.ReaderInput:IsVisibleEx() and w.ReaderClose:IsVisibleEx(),'repeated status click lost detail/close actions')
    visibleClick('ReaderClose')
    if returnCard=='compose' then
      assert(w.ComposeInput==input and input:IsVisibleEx() and input:GetText()=='unsubmitted status-return draft','repeated status click lost the original composer return/text')
    else assert(w.SettingsTitle:IsVisibleEx() and w.FontDown:IsVisibleEx(),'repeated status click lost the original settings return') end
    assert(mainForm==owner and CBReturnData==dataOwner,'repeated status click replaced a native/data owner')
    for _,key in ipairs({'posX','posY','sizeX','sizeY'}) do assert(mainForm.placement[key]==geometry[key],'repeated status close changed original card '..key) end
  end
end
-- Q14: an explicit card switch retires the previous status return route.
do
  for _,origin in ipairs({'compose','settings'}) do
    small({row(1,'explicit status exit')})
    if origin=='compose' then
      visibleClick('Compose');w.ComposeInput:SetText('retained explicit-navigation draft');reactions.compose_changed()
    else visibleClick('ReaderTools');visibleClick('Settings') end
    local input=w.ComposeInput;local owner,dataOwner=mainForm,CBReturnData
    visibleClick('ReaderStatus');assert(w.ReaderInput:IsVisibleEx(),'explicit-exit fixture did not open status')
    visibleClick('Compose');assert(input:IsVisibleEx(),'explicit status exit did not open compose')
    visibleClick('Compose');assert(input:IsVisibleEx(),'collapsing compose details hid the persistent editor')
    assert(not w.ComposeTitle:IsVisibleEx() and not w.ComposeFooter:IsVisibleEx(),'compose details did not collapse independently of the editor')
    visibleClick('ReaderTools');visibleClick('ReaderClose')
    assert(input:IsVisibleEx() and not w.ComposeTitle:IsVisibleEx() and not w.SettingsTitle:IsVisibleEx(),
      'old status return reopened details or hid the persistent editor after explicit navigation')
    assert(w.Line1:IsVisibleEx(),'closing More after explicit navigation did not restore the reader')
    assert(mainForm==owner and CBReturnData==dataOwner and w.ComposeInput==input,'explicit navigation replaced a persistent owner')
    if origin=='compose' then
      visibleClick('Compose');assert(input:IsVisibleEx() and input:GetText()=='retained explicit-navigation draft','explicit navigation lost the persistent editor or its unsubmitted source')
      visibleClick('Compose');assert(input:IsVisibleEx() and not w.ComposeTitle:IsVisibleEx(),'collapsing reopened compose details hid the persistent editor')
    end
  end
end
local function allButtonBounds()
  local visible={}
  for name,item in pairs(w) do
    if item.resourceType=='WidgetButton' and item:IsVisibleEx() then
      local p=item.placement;local font=tonumber(item.textAttributes.fontsize)
      assert(font and font>=15 and p.sizeX>=24 and p.sizeY>=24,'unreadable native button '..name)
      assert(p.posX>=0 and p.posY>=0 and p.posX+p.sizeX<=mainForm.placement.sizeX+1 and p.posY+p.sizeY<=mainForm.placement.sizeY+1,'button escaped frame '..name)
      for _,other in ipairs(visible) do local q=other.placement
        assert(p.posX+p.sizeX<=q.posX+1 or q.posX+q.sizeX<=p.posX+1 or p.posY+p.sizeY<=q.posY+1 or q.posY+q.sizeY<=p.posY+1,'button overlap '..name..'/'..other.name)
      end
      visible[#visible+1]=item
    end
  end
end
-- Every old entry remains reachable in at most two clicks; failure text is one click away.
do
  small({row(1,'short')});allButtonBounds();click('ReaderTools');allButtonBounds()
  for _,name in ipairs({'ViewAll','ViewPlayers','ViewSystem','ViewNpc','ViewCombat','ReaderSearch','Settings','Clear','Compact','ReaderChannels','ReaderLock','ReaderSession','ReaderHelp'}) do assert(w[name].visible,'compact More lost old entry '..name) end
  click('ReaderClose')
  local reason=string.rep(__SERVICE_REASON__,5)
  deliverFeedSnapshot{serviceState='error',serviceMessageGbk=hex(reason)}
  for _,mode in ipairs({'reader','settings','compose'}) do
    if mode=='settings' then click('Settings') elseif mode=='compose' then click('Compose') end
    assert(w.ReaderStatus.visible and w.ReaderStatus.values.button_label==__SERVICE_HINT__,'fault summary missing from '..mode)
    click('ReaderStatus');allButtonBounds()
    assert(w.ReaderInput.visible and w.ReaderInput:GetText():find(reason,1,true),'one-click fault detail lost full reason in '..mode)
    click('ReaderClose')
    if mode=='settings' then assert(w.SettingsTitle.visible,'fault details lost settings return');click('Settings') elseif mode=='compose' then assert(w.ComposeInput.visible,'fault details lost compose return');click('Compose') end
  end
end
-- Q13/Q15: actual final size/font/ID count and production entryPieces calls.
do
  local history={};for i=1,40 do history[i]=row(i,'ok');history[i].zh=hex('ok') end
  for _,healthy in ipairs({false,true}) do
    small(history)
    if healthy then
      common.GetLocalDateTimeMs=function() return 1000000 end
      deliverFeedSnapshot{assistantConnected=true,provider='mymemory',gameClockConfirmed=true,gamePublishedAtMs=1000000,publishedAtMs=1000000}
    end
    assert(mainForm.placement.sizeX==420 and mainForm.placement.sizeY==337,'compact reader changed requested final size')
    local n=counts();local font=tonumber((w.Line1.format or ''):match("fontsize='([%d.]+)'"))
    assert(font==22 and n>=5,'420x337 reader lacks five distinct IDs at actual font 22: '..n..' font '..tostring(font))
    print('EVIDENCE compact final=420x337 font='..font..' independentIDs='..n..' assistant='..tostring(healthy))
  end
  history={};for i=1,320 do history[i]=row(i,'short') end
  fresh(history,{historyLimit=320});local r,painter=runtime();local wrap,slot=up(painter,'entryPieces');local calls=0
  debug.setupvalue(painter,slot,function(...) calls=calls+1;return wrap(...) end)
  reactions.reader_wheel_up();assert(calls==0,'warm scroll rewrapped unchanged history: '..calls);print('EVIDENCE warmScroll entryPieces='..calls)
  click('ReaderSearch');assert(calls==0,'occluding search rewrapped history')
  local changed=deep(history);changed[320].zh=hex('changed while hidden');deliverFeedSnapshot{rows=changed}
  assert(calls==0,'hidden update rewrapped history');print('EVIDENCE hiddenSearchUpdate entryPieces='..calls)
  click('ReaderClose');assert(calls==1,'resume did not rewrap only changed row: '..calls)
  calls=0;changed=deep(changed);changed[319].zh=hex('single changed visible');deliverFeedSnapshot{rows=changed}
  assert(calls==1,'single translation invalidated unrelated history: '..calls);print('EVIDENCE singleTranslation entryPieces='..calls)
  local entries=0;for _ in pairs(r.layoutCache or {}) do entries=entries+1 end
  assert(entries<=320,'layout cache escaped retained-row bound')
end
-- Q15: session separators share warmed layout reuse and retained-history bounds.
do
  local function retainedHistory(first,count,sessions)
    local history={}
    for index=1,count do
      local id=first+index
      history[index]=row(id,'session message '..id)
      history[index].session=hex('g-'..(500000+(sessions==1 and first or id)*10000)..'-1-1')
    end
    return history
  end
  local function entries(values)
    local count=0;for _ in pairs(values or {}) do count=count+1 end;return count
  end
  for _,sessions in ipairs({1,320}) do
    converter.fullVirtualSizeX=1280;converter.fullVirtualSizeY=720
    converter.realSizeX=1280;converter.realSizeY=720
    fresh(retainedHistory(0,320,sessions),{historyLimit=320})
    local r,painter=runtime();local original,slot=up(painter,'entryPieces');local calls=0
    debug.setupvalue(painter,slot,function(...) calls=calls+1;return original(...) end)
    local function bounded(rows,sessionCount,context)
      assert(entries(r.layoutCache)<=rows,context..': row layout cache exceeded retained rows')
      assert(type(r.separatorCache)=='table' and entries(r.separatorCache)>0 and entries(r.separatorCache)<=sessionCount,context..': separator cache exceeded retained sessions or was not populated')
    end
    local function warmed(context)
      local before=w.Page.values.value
      calls=0;reactions.reader_wheel_up()
      if w.Page.values.value==before then reactions.reader_wheel_down() end
      assert(w.Page.values.value~=before,context..': warmed-cache probe did not actually scroll')
      assert(calls==0,context..': warmed session history rewrapped '..calls..' entries')
    end
    local context='nonempty sessions='..sessions..' rows=320'
    warmed(context);bounded(320,sessions,context)
    print('EVIDENCE '..context..' warmScroll entryPieces='..calls)
    local fontBefore=tonumber(w.Line1.format:match("fontsize='([%d.]+)'"))
    calls=0;openSettings()
    visibleClick('FontUp')
    closeSettings()
    local fontAfter=tonumber(w.Line1.format:match("fontsize='([%d.]+)'"))
    assert(fontAfter>fontBefore and calls>0,context..': real font change reused stale session layout before='..tostring(fontBefore)..' after='..tostring(fontAfter)..' calls='..calls)
    warmed(context..' after font change');bounded(320,sessions,context..' after font change')
    local start=deep(mainForm.placement);local owner,dataOwner=mainForm,CBReturnData
    local handle=w.ResizeHandle;assert(handle:IsVisibleEx() and handle.dndId==78,context..': resize action is not reachable')
    calls=0;handle.picked=false;events.EVENT_DND_PICK_ATTEMPT{srcId=78,kbFlags=0,posX=100,posY=120}
    assert(handle.picked,context..': native resize pick was not confirmed')
    events.EVENT_DND_DRAG_TO{srcId=78,posX=100+(580-start.sizeX)*converter.realSizeX/converter.fullVirtualSizeX,posY=120}
    events.EVENT_DND_DROP_ATTEMPT{srcId=78}
    assert(mainForm.placement.sizeX==580 and calls>0,context..': real width change reused stale session layout')
    assert(mainForm==owner and CBReturnData==dataOwner and w.ResizeHandle==handle,context..': resize replaced a persistent owner')
    warmed(context..' after width change');bounded(320,sessions,context..' after width change')
    for batch=1,3 do
      deliverFeedSnapshot{rows=retainedHistory(batch*1000,40,sessions)}
      local retainedSessions=sessions==1 and 1 or 40
      bounded(40,retainedSessions,context..' trim batch '..batch)
      warmed(context..' trim batch '..batch)
    end
    print('EVIDENCE '..context..' fontAndWidthReflow=observed finalRows=40 separatorCache='..entries(r.separatorCache))
  end
end
print('PASS: handoff A4/A5/A6; CP936 boundary Clear, occluded unread, stable latest copy, compact actual-font distinct IDs and bounded layout cache')
'''


ROLLBACK_HARNESS = r'''
fresh({row(1,'before rollback')})
local configured=avatarConfigs.LB_Allods_ChatBridgeDisplay
configured.windowWidth=420;configured.windowHeight=337;configured.displayVersion=5
configured.fontSize=24;configured.theme='native';configured.showOriginal=false;configured.showNickname=true
CBReturnData.publicationSession=string.rep('a',32);CBReturnData.publicationSequence=1
load()
local r
for i=1,120 do
  local name,value=debug.getupvalue(reactions.button_click,i)
  if name=='reader' then r=value;break end
end
assert(r and r.tight==__TIGHT__ and text():find('translated-1',1,true),'rollback did not restore active Feed reading geometry')
local id='rollback:2'
CBReturnCaptureObserver{protocol=2,encoding='cp936-hex',capture=true,publicationSession=CBReturnData.publicationSession,
  publicationSequence=CBReturnData.publicationSequence,id=id,sourceId=hex(id),orig=hex('rollback unconfirmed private'),who=hex('Alice'),
  recipient=hex('Player'),shard=hex('ShardA'),session='',gameSession='',kind='whisper',direction='in',channel=CHAT_TYPE_WHISPER}
assert((r.previewState.count==1)==__PREVIEW__,'rollback preview switch did not exclusively control temporary rows')
if not w.ReaderSearch:IsVisibleEx() then assert(w.ReaderTools:IsVisibleEx());click('ReaderTools') end
assert(w.ReaderSearch:IsVisibleEx());click('ReaderSearch')
local owner,form,shared=w.ReaderInput,mainForm,CBReturnData
owner:SetText('draft query');owner:SetFocus(true)
local formal=row(2,'rollback private',CHAT_TYPE_WHISPER,'whisper');formal.sourceId=hex(id)
deliverFeedSnapshot{publicationSequence=2,rows={row(1,'before rollback'),formal}}
assert(r.unread[id] and owner:IsVisibleEx() and owner.focus and owner:GetText()=='draft query','rollback broke A4 or reset the current editor')
assert(w.ReaderClose:IsVisibleEx());click('ReaderClose')
assert(text():find('translated-2',1,true) and not r.unread[id] and r.previewState.count==0,'rollback did not present/acknowledge authoritative rows')
assert((next(r.layoutCache)~=nil)==__CACHE__,'rollback cache switch did not control layout retention')
local prefs=avatarConfigs.LB_Allods_ChatBridgeDisplay
assert(prefs.fontSize==24 and prefs.showNickname and not prefs.showOriginal and prefs.theme=='native'
  and prefs.windowWidth==420 and prefs.windowHeight==337,'B rollback reset saved preferences')
assert(w.ReaderInput==owner and mainForm==form and CBReturnData==shared,'rollback replaced a persistent Form, editor or data table')
print('PASS B rollback '..__PROFILE__..': switch isolation, formal Feed, A4 unread, stable editor and preferences')
'''


def replay_rollback(addon, directory, prefix, helpers):
    from lua51_preflight import compile_lua51
    original = (addon / 'Bridge.lua').read_bytes()
    switch = b'reader.features={preview=true,tightLayout=true,layoutCache=true}'
    assert original.count(switch) == 1, 'Stage B rollback source switch not found'
    for label, modes in {'B1-off': (False, True, True), 'B2-off': (True, False, True),
                         'B3-off': (True, True, False), 'A-only': (False, False, False)}.items():
        preview, tight, cache = (str(value).lower() for value in modes)
        bridge = directory / ('Bridge-' + label + '.lua')
        bridge.write_bytes(original.replace(switch,
            f'reader.features={{preview={preview},tightLayout={tight},layoutCache={cache}}}'.encode('ascii')))
        harness = prefix + helpers + ROLLBACK_HARNESS
        for key, value in {'FORM': test_display.widget_expression(addon / 'MainForm.(WidgetForm).xdb'),
                           'BRIDGE': fixture.literal(bridge.as_posix()), 'PREVIEW': preview, 'TIGHT': tight,
                           'CACHE': cache, 'PROFILE': fixture.literal(label),
                           'NEW_MESSAGES': fixture.lua_bytes('新消息：'.encode('gbk'))}.items():
            harness = harness.replace('__' + key + '__', value)
        probe = directory / ('reader-rollback-' + label + '.lua')
        probe.write_text(harness, encoding='ascii')
        compile_lua51((bridge, probe))
        subprocess.run([str(fixture.COMPILER), str(probe)], check=True)


def run(addon, directory):
    import test_reader
    prefix = test_display.HARNESS.split("CBReturnData={revision='fixture'", 1)[0]
    helpers = test_reader.HARNESS.split('-- Observe the actual production layout closure', 1)[0]
    text = prefix + helpers + HARNESS
    text = text.replace('__FORM__', test_display.widget_expression(addon / 'MainForm.(WidgetForm).xdb'))
    text = text.replace('__BRIDGE__', fixture.literal((addon / 'Bridge.lua').as_posix()))
    for key, value in {'AUTHOR': '中文', 'BODY': '正文', 'LONG': '長門', 'GATE': '閘門',
                       'OTHER': '别字', 'LONG_CHAR': '長', 'PENDING_COPY': '译文尚未到达',
                       'TRIMMED': '此条已不在保留记录中', 'NEW_MESSAGES': '新消息：',
                       'SERVICE_REASON': '翻译服务额度受限，请稍后重试。', 'SERVICE_HINT': '服务提醒'}.items():
        text = text.replace('__' + key + '__', fixture.lua_bytes(value.encode('gbk')))
    path = directory / 'reader_handoff.lua'
    path.write_text(text, encoding='ascii')
    subprocess.run([str(fixture.COMPILER), str(path)], check=True)
    replay_rollback(addon, directory, prefix, helpers)


def main():
    with tempfile.TemporaryDirectory(prefix='cb-reader-handoff-') as temporary:
        directory = Path(temporary)
        run(build_package.generate_addon(directory / 'Addon'), directory)


if __name__ == '__main__':
    main()
