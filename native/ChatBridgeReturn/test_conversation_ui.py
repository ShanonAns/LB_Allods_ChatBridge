"""Production-Lua conversation/editor integration using isolated fixture rows.

No game, player logs, API keys, network, or live addon files are accessed.
The pure module limits belong to test_conversations; these tests prove that
the reader wires those limits and session identities to the actual editline.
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
  for index=1,150 do
    local name,value=debug.getupvalue(fn,index)
    if name==field then return value end
    if not name then break end
  end
  error('missing conversation fixture upvalue '..field)
end
local world,play,wall=2000000,0,1800000000000
local login='g-2000000-1-1'
local fills,sends,nativeOpens,nativeRoutes=0,0,0,0
local nativeText,nativeModel='',''
local nativeEdit={IsVisibleEx=function() return true end,GetText=function() return nativeText end}
function nativeEdit:SetText(value) nativeText=value end
function nativeEdit:SetFocus() nativeOpens=nativeOpens+1 end
function nativeEdit:Show() nativeOpens=nativeOpens+1 end
local nativeField={GetChildUnchecked=function(_,name) assert(name=='Input');return nativeEdit end}
local nativePanel={GetChildUnchecked=function(_,name) assert(name=='Field');return nativeField end}
local nativeForm={GetChildUnchecked=function(_,name) assert(name=='ChatInput');return nativePanel end}
common.GetAddonMainForm=function(name) assert(name=='ChatInput');return nativeForm end
common.GetLocalDateTimeMs=function() return wall end
mission={GetWorldTimeMs=function() return world end,GetPlayTimeMs=function() return play end,
  SetChatInputText=function(value) fills=fills+1;nativeModel=value end,
  GetChatInput=function() return {text=nativeModel} end,
  SendChatMessage=function() sends=sends+1 end,
  SetChatChannel=function() nativeRoutes=nativeRoutes+1 end,
  SetChatRecipient=function() nativeRoutes=nativeRoutes+1 end}
os.time=function() return wall/1000 end
for _,name in ipairs({'ComposeInput','ComposeTranslate','ComposeRu','ComposeEn'}) do
  w[name].Enable=function(self,value) self.enabled=value end
end
local function runtime()
  local r=up(reactions.button_click,'reader')
  for _,name in ipairs({'switchConversation','replySelected','conversationList','syncConversationBoundary'}) do
    assert(type(r[name])=='function','conversation integration API missing: '..name)
  end
  return r,up(reactions.compose_changed,'compose')
end
local function seed(id,name,shard,session,channel,direction)
  local value=row(id,'body-'..id,channel or CHAT_TYPE_WHISPER,'whisper')
  value.who=hex(direction=='out' and 'Self' or name)
  value.recipient=hex(direction=='out' and name or 'Self')
  value.shard=hex(shard or '');value.session=hex(session or 'g-2000000-1-1')
  value.direction=direction or 'in';return value
end
local function start(history)
  world,play,wall=2000000,0,1800000000000;login='g-2000000-1-1'
  fills,sends,nativeOpens,nativeRoutes=0,0,0,0;nativeText,nativeModel='',''
  CBReturnCaptureTick=nil;CBReturnFlushCapture=nil
  fresh(history or {seed('a','Alice','ShardA')})
  local r,c=runtime();r.updateSession(login);r.syncConversationBoundary()
  assert(r.currentSession==login and CBReturnConversations.session()==login,'fixture has no trustworthy current game session')
  return r,c
end
local function typeDraft(value)
  w.ComposeInput:SetText(value);reactions.compose_changed{widget=w.ComposeInput}
  assert(CBReturnComposeMemory.text==value,'actual compose_changed lost typed text')
end
local function peer(name,shard) return {name=name,shard=shard or '',session=login} end
local function expectPeer(name,shard)
  local selected=CBReturnConversations.current()
  if name==nil then assert(selected==nil,'public composer retained a private recipient')
  else assert(selected and selected.name==name and selected.shard==(shard or '') and selected.session==login,'conversation recipient identity differs') end
end
local function expectDraft(value,language,c)
  local saved,savedLanguage=CBReturnConversations.restoreDraft()
  assert(w.ComposeInput:GetText()==value and CBReturnComposeMemory.text==value,'native editor and transient memory differ from selected draft')
  assert(c.language==language and saved==value and savedLanguage==language,'draft text/language did not follow selected conversation')
end
local function noNativeSideEffects()
  assert(fills==0 and sends==0 and nativeOpens==0 and nativeRoutes==0 and nativeText=='' and nativeModel=='',
    'conversation UI filled, sent, opened or routed official chat')
end
local function visibleTextContains(marker)
  for _,item in pairs(w) do
    if item.IsVisibleEx and item:IsVisibleEx() then
      for _,value in pairs(item.values or {}) do
        if type(value)=='string' and value:gsub('\n',' '):find(marker,1,true) then return true end
      end
    end
  end
  return false
end
local function labelFits(name)
  local item=w[name];local value=item.values.button_label or '';local units,at=0,1
  while at<=#value do
    local byte=value:byte(at)
    if byte>=128 then
      local trail=value:byte(at+1)
      assert(byte>=129 and byte<=254 and trail and trail>=64 and trail<=254 and trail~=127,
        'caption truncation split or corrupted CP936 bytes: '..name)
      units=units+1;at=at+2
    else units=units+.7;at=at+1 end
  end
  local size=tonumber(item.textAttributes.fontsize) or 14
  assert(units*size*.6<=item.placement.sizeX-6,'conversation caption overflows native target: '..name..' bytes='..#value)
end
local function privateFree(value,marker)
  if type(value)=='string' then
    assert(not value:find(marker,1,true) and not value:find(hex(marker),1,true),'conversation body leaked into config/log state')
  elseif type(value)=='table' then
    for key,item in pairs(value) do privateFree(key,marker);privateFree(item,marker) end
  end
end
local function publish(fields)
  fields=fields or {};fields.publicationSequence=(CBReturnData.publicationSequence or 0)+1
  fields.publishedAtMs=wall;fields.gamePublishedAtMs=wall
  deliverFeedSnapshot(fields)
end

-- Monitor mode initializes the native editor while hidden. Explicit
-- conversation selection and exact-row reply expose it only temporarily.
do
  local a=seed('monitor-reply','Alice','ShardA')
  start({a})
  avatarConfigs.LB_Allods_ChatBridgeDisplay.showInput=false;load()
  local r,c=runtime();r.updateSession(login);r.syncConversationBoundary()
  local owner=w.ComposeInput
  assert(not owner:IsVisibleEx(),'disabled input preference still shows the editor')
  assert(r.switchConversation(peer('Alice','ShardA'))~=false,'first hidden-editor conversation switch failed')
  assert(owner:IsVisibleEx() and avatarConfigs.LB_Allods_ChatBridgeDisplay.showInput==false,'conversation selection failed to open a temporary editor or changed the preference')
  typeDraft('MONITOR_ALICE_PRIVATE');click('Compose')
  assert(not owner:IsVisibleEx() and not owner.focus,'closing temporary conversation editor retained visibility or focus')
  r.selectRow(a);r.replySelected();expectPeer('Alice','ShardA')
  assert(owner:IsVisibleEx() and owner:GetText()=='MONITOR_ALICE_PRIVATE' and avatarConfigs.LB_Allods_ChatBridgeDisplay.showInput==false,'reply failed to restore temporary source or enabled the persistent input preference')
  privateFree(logs,'MONITOR_ALICE_PRIVATE')
  click('ComposeTranslate');local id=c.pendingId;assert(id)
  click('Compose');assert(not owner:IsVisibleEx() and c.pendingId==id,'hiding temporary reply changed its pending identity')
  click('Compose')
  assert(owner:IsVisibleEx() and not owner.enabled and c.pendingId==id and avatarConfigs.LB_Allods_ChatBridgeDisplay.showInput==false,'reopening pending reply changed state or persistent preference')
  click('ComposeCancel');click('Compose')
  assert(not owner:IsVisibleEx() and not c.pendingId,'cancelled temporary reply did not return to monitor mode')
  privateFree(configs,'MONITOR_ALICE_PRIVATE');privateFree(avatarConfigs,'MONITOR_ALICE_PRIVATE');noNativeSideEffects()
end

-- G07/G08: one native editline preserves public/A/B drafts and languages.
do
  local r,c=start();local owner=w.ComposeInput;local form=mainForm
  typeDraft('PUBLIC_PRIVATE_MARKER');click('ComposeEn')
  assert(r.switchConversation(peer('Alice','ShardA'))~=false,'valid A selection refused')
  expectPeer('Alice','ShardA');expectDraft('','ru',c)
  typeDraft('ALICE_PRIVATE_MARKER');click('ComposeRu')
  assert(r.switchConversation(peer('Bob','ShardB'))~=false,'valid B selection refused')
  expectPeer('Bob','ShardB');expectDraft('','ru',c)
  typeDraft('BOB_PRIVATE_MARKER');click('ComposeEn')
  r.switchConversation(peer('Alice','ShardA'));expectDraft('ALICE_PRIVATE_MARKER','ru',c)
  r.switchConversation(nil);expectPeer(nil);expectDraft('PUBLIC_PRIVATE_MARKER','en',c)
  r.switchConversation(peer('Bob','ShardB'));expectDraft('BOB_PRIVATE_MARKER','en',c)
  assert(w.ComposeInput==owner and mainForm==form and owner:IsVisibleEx(),'conversation switching rebuilt or hid native editor')
  owner:SetFocus(true)
  local setText=owner.SetText;owner.selection={2,6}
  owner.SetText=function(self,value) self.selection=nil;return setText(self,value) end
  for index=1,6 do
    wall=wall+3000;world=world+3000;play=play+3000;publish{};ticks(3)
    assert(w.ComposeInput==owner and mainForm==form and owner.focus and owner:GetText()=='BOB_PRIVATE_MARKER',
      'one of six independent Feed rounds interrupted conversation typing')
  end
  owner.SetText=setText
  assert(owner.selection and owner.selection[1]==2 and owner.selection[2]==6,'Feed reset the editor selection by rewriting text')
  for _,marker in ipairs({'PUBLIC_PRIVATE_MARKER','ALICE_PRIVATE_MARKER','BOB_PRIVATE_MARKER'}) do
    privateFree(configs,marker);privateFree(avatarConfigs,marker);privateFree(logs,marker)
  end
  noNativeSideEffects()
end

-- G08/G09: a reply to a transient local preview expires with its source;
-- the independently typed conversation draft and editor survive unchanged.
do
  local r,c=start({})
  CBReturnCaptureObserver{protocol=2,encoding='cp936-hex',capture=true,
    publicationSession=CBReturnData.publicationSession,publicationSequence=CBReturnData.publicationSequence,
    id='reply:preview',sourceId=hex('reply:preview'),orig=hex('preview-reply-body'),who=hex('Alice'),recipient=hex('Self'),
    shard=hex('ShardA'),session=hex(login),gameSession=login,channel=CHAT_TYPE_WHISPER,kind='whisper',direction='in',capturedAtMs=1000000}
  ticks(1);local preview=r.rows()[1];assert(preview and preview.local_preview,'reply expiration fixture lacks local preview')
  r.selectRow(preview);r.replySelected();expectPeer('Alice','ShardA');typeDraft('keep-own-draft-after-preview-expiry')
  local owner=w.ComposeInput
  ticks(61)
  assert(r.previewState.count==0 and r.replyContext==nil and not visibleTextContains(__REPLY_PREFIX__),
    'expired local preview retained actionable reply context')
  expectPeer('Alice','ShardA');expectDraft('keep-own-draft-after-preview-expiry','ru',c)
  assert(w.ComposeInput==owner,'preview reply expiration replaced native draft editor')
  noNativeSideEffects()
end

-- G07: same name on different/unknown shards is three distinct identities.
do
  local r,c=start();r.switchConversation(peer('Alice','ShardA'));typeDraft('A-shard')
  r.switchConversation(peer('Alice','ShardB'));expectDraft('','ru',c);typeDraft('B-shard')
  r.switchConversation(peer('Alice',''));expectDraft('','ru',c);typeDraft('unknown-shard')
  r.switchConversation(peer('Alice','ShardA'));expectDraft('A-shard','ru',c)
  r.switchConversation(peer('Alice','ShardB'));expectDraft('B-shard','ru',c)
  r.switchConversation(peer('Alice',''));expectDraft('unknown-shard','ru',c)
  noNativeSideEffects()
end

-- G07: only reliable current-session whispers populate the conversation list.
do
  local a=seed('a1','Alice','ShardA');local split=seed('a2','Alice','ShardA');split.sourceId=a.sourceId
  local b=seed('b','Alice','ShardB');local old=seed('old','OldPeer','ShardA','g-1000000-1-1')
  local public=seed('public','PublicPeer','ShardA',login,CHAT_TYPE_PARTY);public.kind='player'
  local unknown=seed('unknown','UnknownSession','ShardA');unknown.session=nil
  local outgoing=seed('out','Bob','ShardC',login,CHAT_TYPE_WHISPER,'out')
  local r=start({a,split,b,old,public,unknown,outgoing})
  local list=r.conversationList();assert(#list==3,'list admitted an old/unknown-session or public-channel row')
  assert(list[1].name=='Bob' and list[1].shard=='ShardC' and list[1].outgoing==1,'outgoing peer/list recency differs')
  assert(list[2].name=='Alice' and list[2].shard=='ShardB','same-name other shard was merged')
  assert(list[3].name=='Alice' and list[3].shard=='ShardA' and list[3].count==1,'one source split was counted as multiple conversation messages')
  list[1].name='mutated';assert(r.conversationList()[1].name=='Bob','UI list exposes module state by reference')
  r.unread[r.source(a)]=true;r.unread[r.source(b)]=true
  list=r.conversationList()
  assert(list[1].unread==0 and list[2].unread==1 and list[3].unread==1,'conversation badges invented unread or counted one source split twice')
  noNativeSideEffects()
end

-- G08/G09: reply derives the exact selected row and never routes game chat.
do
  local a=seed('reply','Alice','ShardA');local r=start({a})
  r.selectRow(a);r.replySelected();expectPeer('Alice','ShardA')
  assert(w.ComposeInput:IsVisibleEx(),'reply did not expose the bottom native editor')
  assert(type(r.replyContext)=='table' and r.replyContext.source==r.source(a)
    and r.replyContext.session==login and r.replyContext.name=='Alice' and r.replyContext.shard=='ShardA',
    'reply context did not retain the exact source/session/peer identity')
  assert(visibleTextContains(__REPLY_PREFIX__) and visibleTextContains('Alice'),'reply context has no visible bottom-composer recipient')
  noNativeSideEffects()
  local old=seed('old-reply','OldPeer','ShardA','g-1000000-1-1')
  publish{rows={a,old}};r.selectRow(old);r.replySelected();expectPeer('Alice','ShardA')
  publish{rows={old}}
  assert(r.replyContext==nil and not visibleTextContains(__REPLY_PREFIX__),'trimmed replied source retained actionable reply context')
  noNativeSideEffects()
end

-- G07/G08: actual visible context/list buttons page all retained peers,
-- select the displayed exact peer, and restore public draft through the UI.
do
  local history={};for index=1,14 do history[index]=seed('page-'..index,'Peer'..index,'ShardA') end
  local r,c=start(history);typeDraft('public-through-buttons');local owner=w.ComposeInput
  local function visible(name)
    assert(w[name]:IsVisibleEx(),'conversation action has no visible native entry: '..name);click(name)
  end
  visible('ComposeContext');assert(r.dialog=='conversations' and r.conversationPage==1,'context entry did not open first list page')
  assert(r.conversationSlots[1].name=='Peer14' and r.conversationSlots[6].name=='Peer9','first page order differs')
  visible('ReaderConversationsNext');assert(r.conversationPage==2 and r.conversationSlots[1].name=='Peer8','second list page is unreachable')
  visible('ReaderConversationsNext');assert(r.conversationPage==3 and r.conversationSlots[1].name=='Peer2','third list page is unreachable')
  assert(w.ReaderConversation1:IsVisibleEx() and w.ReaderConversation2:IsVisibleEx() and not w.ReaderConversation3:IsVisibleEx(),'final page exposes stale peer slots')
  visible('ReaderConversationsNext');assert(r.conversationPage==3,'next page exceeded retained peers')
  visible('ReaderConversationsPrev');assert(r.conversationPage==2,'previous list page is unreachable')
  visible('ReaderConversation1');expectPeer('Peer8','ShardA');expectDraft('','ru',c)
  typeDraft('peer8-through-buttons');visible('ComposeContext');visible('ReaderPublicDraft')
  expectPeer(nil);expectDraft('public-through-buttons','ru',c)
  assert(w.ComposeInput==owner,'button path replaced persistent native editline')
  noNativeSideEffects()
end

-- A public-message reply has no private history yet. A retained draft must
-- remain reachable by name even after all its source messages are gone.
do
  local public=seed('reply-only','Lena','ShardA',login,CHAT_TYPE_PARTY);public.kind='player'
  local r,c=start({public});r.selectRow(public);assert(r.replySelected());typeDraft('save-reply');click('ComposeEn')
  click('ViewAll');publish{rows={}};click('ComposeContext')
  assert(r.conversationSlots[1] and r.conversationSlots[1].name=='Lena' and r.conversationSlots[1].draft,
    'trimmed history stranded a nonempty private draft')
  click('ReaderConversation1');expectPeer('Lena','ShardA');expectDraft('save-reply','en',c)
  typeDraft('');click('ViewAll');click('ComposeContext');assert(not w.ReaderConversation1:IsVisibleEx(),'empty draft invented a recent whisper')
  noNativeSideEffects()
end

-- G08: a full bounded draft set refuses the visible 17th peer without
-- discarding text, switching identity, or silently reclaiming a typed draft.
do
  local r,c=start()
  for index=1,16 do assert(r.switchConversation(peer('Full'..index,'ShardA')));typeDraft('keep-full-'..index) end
  publish{rows={seed('overflow','Overflow','ShardB')}}
  click('ComposeContext');assert(r.dialog=='conversations' and r.conversationSlots[1].name=='Overflow','full-list fixture did not expose new peer')
  local owner=w.ComposeInput;owner:SetFocus(true)
  assert(w.ReaderConversation1:IsVisibleEx(),'new peer native button is hidden');click('ReaderConversation1')
  expectPeer('Full16','ShardA');expectDraft('keep-full-16','ru',c)
  assert(r.dialog=='conversations' and owner==w.ComposeInput and owner.focus and r.notice~='','failed list switch changed control/focus or omitted explanation')
  assert(#r.conversationList()==17,'full draft list lost an editable peer while trying to open a new one')
  for index=1,16 do
    assert(r.switchConversation(peer('Full'..index,'ShardA')));expectDraft('keep-full-'..index,'ru',c)
  end
  noNativeSideEffects()
end

local function targets(names)
  local seen={};local frame=mainForm.placement
  for _,name in ipairs(names) do
    local item=w[name];local p=item.placement
    assert(item:IsVisibleEx() and p.posX>=0 and p.posY>=0 and p.sizeX>=24 and p.sizeY>=24 and
      p.posX+p.sizeX<=frame.sizeX+1 and p.posY+p.sizeY<=frame.sizeY+1,'inaccessible control: '..name)
    for other,q in pairs(seen) do
      assert(p.posX+p.sizeX<=q.posX or q.posX+q.sizeX<=p.posX or p.posY+p.sizeY<=q.posY or q.posY+q.sizeY<=p.posY,
        'overlapping native targets: '..name..' and '..other)
    end
    seen[name]=p
  end
end
-- In the collapsed dock a ready result must be readable and cancellable
-- at the same time. Neither operation may replace the player's native text.
for _,width in ipairs({420,490,700,900}) do
  start();avatarConfigs.LB_Allods_ChatBridgeDisplay.windowWidth=width;load()
  local r,c=runtime();nativeText,nativeModel='keep native','keep native'
  local baseHeight=mainForm.placement.sizeY;local baseY=w.ComposeInput.placement.posY
  typeDraft('draft-for-preview');click('ComposeTranslate');local id=c.pendingId;assert(id)
  local draft=string.rep('b',32);local result=string.rep('preview-word ',12)..'end'
  publish{composeRequestId=id,composeState='ready',composeLanguage='ru',composeInputGbk=hex('draft-for-preview'),
    draftRevision=draft,composeDraftRevision=draft,draftGbk=hex(result),draftExpiresAtMs=wall+90000,draftGameExpiresAtMs=wall+90000}
  ticks(1);assert(c.waitingReason=='occupied','fixture lacks an occupied native editline')
  targets({'ComposeRu','ComposeEn','ComposeTranslate','ComposeCancel','ReaderDraft','ComposeContext','ComposeInput'})
  assert(visibleTextContains(__OCCUPIED__),'compact dock hides occupied reason')
  assert(mainForm.placement.sizeY==baseHeight and w.ComposeInput.placement.posY==baseY,'status moved compact editor')
  local footer,page=w.ComposeFooter.placement,w.Page.placement
  assert(footer.posX>=page.posX+page.sizeX and footer.posX+footer.sizeX<=mainForm.placement.sizeX,'status overlaps page or leaves frame')
  assert(not w.ResizeHandle:IsVisibleEx() or w.ComposeContext.placement.posX+w.ComposeContext.placement.sizeX<=w.ResizeHandle.placement.posX,'context overlaps resize handle')
  click('ReaderDraft');assert(w.ReaderInput:IsVisibleEx() and w.ReaderInput:GetText()==result,'preview is not complete')
  click('ReaderClose');assert(w.ComposeCancel:IsVisibleEx() and not c.open and c.pendingId==id,'preview lost compact return state')
  click('ComposeCancel');assert(visibleTextContains(__CANCELLED__) and not w.ReaderDraft:IsVisibleEx(),'compact cancel result hidden')
  assert(nativeText=='keep native' and nativeModel=='keep native' and w.ComposeInput:GetText()=='draft-for-preview')
  nativeText,nativeModel='','';noNativeSideEffects()
  assert(r.switchConversation(peer('Alice','ShardA')));typeDraft('failed-translation');click('ComposeTranslate')
  local second=c.pendingId;assert(second and second~=id);click('ReaderParty')
  publish{composeRequestId=second,composeState='failed',composeLanguage='ru'};ticks(1)
  assert(not c.pendingId and not c.contextNotice and visibleTextContains(__FAILED__) and not w.ComposeCancel:IsVisibleEx(),
    'terminal response retained switch rejection or hid failure')
  expectDraft('failed-translation','ru',c);noNativeSideEffects()
end
-- The smallest viewport must still expose six peers, paging and full identity.
for _,scale in ipairs({1,2}) do
  converter.fullVirtualSizeX,converter.fullVirtualSizeY=432,240
  converter.realSizeX,converter.realSizeY=432*scale,240*scale
  local history={};for index=1,8 do history[index]=seed('small-'..index,'Peer'..index,'ShardA') end
  local r=start(history);click('ComposeContext')
  targets({'ReaderConversation1','ReaderConversation2','ReaderConversation3','ReaderConversation4','ReaderConversation5',
    'ReaderConversation6','ReaderPublicDraft','ReaderConversationsPrev','ReaderConversationsNext','ReaderClose','ReaderCopyName'})
  assert(mainForm.placement.sizeY<=240 and mainForm.placement.sizeX<=420)
  click('ReaderConversationsNext');click('ReaderConversation2');expectPeer('Peer1','ShardA')
  click('ComposeContext');click('ReaderCopyName');assert(w.ReaderInput:GetText():find('Peer1 @ ShardA',1,true))
  noNativeSideEffects()
end
converter.fullVirtualSizeX,converter.fullVirtualSizeY=1920,1080
converter.realSizeX,converter.realSizeY=1920,1080

-- G07: the native list still fits the narrow supported reader sizes; an
-- obsolete visible slot cannot select a peer after its login is retired.
for _,width in ipairs({420,490,700}) do
  local history={};for index=1,7 do history[index]=seed('bounds-'..index,'Peer'..index,'ShardA') end
  local r=start(history);avatarConfigs.LB_Allods_ChatBridgeDisplay.windowWidth=width
  avatarConfigs.LB_Allods_ChatBridgeDisplay.windowHeight=337;load();r=runtime()
  click('ComposeContext')
  local frame=mainForm.placement
  for _,name in ipairs({'ReaderTitle','ReaderHint','ReaderConversation1','ReaderConversation6','ReaderPublicDraft','ReaderConversationsPrev','ReaderConversationsNext','ReaderClose'}) do
    local item=w[name];local p=item.placement
    assert(item:IsVisibleEx() and p.posX>=0 and p.posY>=0 and p.posX+p.sizeX<=frame.sizeX+1 and p.posY+p.sizeY<=frame.sizeY+1,
      'conversation control escapes '..width..'x337 native frame: '..name)
  end
  world,play=3000000,0;login='g-3000000-2-1';r.updateSession(login);r.syncConversationBoundary()
  click('ReaderConversation1');expectPeer(nil)
  assert(CBReturnConversations.stats().conversations==0,'retired list slot selected a peer from the prior login')
  noNativeSideEffects()
end

do
  local name=string.rep(__LONG_NAME_UNIT__,40)
  local r=start({seed('la',name,'ShardA'),seed('lb',name,'ShardB')})
  avatarConfigs.LB_Allods_ChatBridgeDisplay.windowWidth=420;load();click('ComposeContext')
  assert(w.ReaderConversation1.values.button_label~=w.ReaderConversation2.values.button_label,
    'two long same-name entries hide both shard identifiers')
  labelFits('ReaderConversation1');labelFits('ReaderConversation2');noNativeSideEffects()
end

-- G07/G08: bounded CP936 identities remain exact internally while captions
-- fit the narrow native targets. A failed native SetText cannot change peer.
do
  local name=string.rep(__LONG_NAME_UNIT__,50);local shard=string.rep(__LONG_SHARD_UNIT__,50)
  local r,c=start({seed('long',name,shard)});avatarConfigs.LB_Allods_ChatBridgeDisplay.windowWidth=420
  avatarConfigs.LB_Allods_ChatBridgeDisplay.windowHeight=337;load();r,c=runtime()
  click('ComposeContext');assert(r.conversationSlots[1].name==name and r.conversationSlots[1].shard==shard,'caption path truncated stable peer identity')
  labelFits('ReaderConversation1');click('ReaderConversation1');expectPeer(name,shard);labelFits('ComposeContext')
  typeDraft('preserve-when-native-setter-fails');local owner=w.ComposeInput;owner:SetFocus(true)
  local actual=owner.SetText
  owner.SetText=function(self,value) if value=='' then return false end;return actual(self,value) end
  local ok,reason=r.switchConversation(peer('Other','ShardB'))
  owner.SetText=actual
  assert(ok==false and reason=='input','native setter failure was treated as successful conversation switch')
  expectPeer(name,shard);expectDraft('preserve-when-native-setter-fails','ru',c)
  assert(w.ComposeInput==owner and owner.focus,'native write failure replaced or blurred original editor')
  noNativeSideEffects()
end

-- G08: changing the reading channel must also restore the public editor.
for _,action in ipairs({'ViewAll','ReaderParty','ReaderGuild','ReaderWhisper','ViewSystem','ReaderUnread'}) do
  local a=seed('nav-private','Alice','ShardA')
  local public=seed('nav-public','Public','ShardA',login,CHAT_TYPE_PARTY);public.kind='player'
  local r,c=start({a,public});typeDraft('shared-draft');click('ComposeEn')
  click('ComposeContext');click('ReaderConversation1');expectPeer('Alice','ShardA');typeDraft('private-A')
  if action=='ReaderUnread' then
    r.unread[r.source(public)]={channel=CHAT_TYPE_PARTY,private=false};r.badge()
  elseif action=='ViewSystem' then click('ReaderTools') end
  assert(w[action]:IsVisibleEx(),'unreachable public navigation: '..action)
  click(action);expectPeer(nil);expectDraft('shared-draft','en',c)
  assert(not r.peer and not r.conversationPeer and not r.replyContext,'private filter survived '..action)
  click('ComposeContext');click('ReaderConversation1');expectDraft('private-A','ru',c)
  if action=='ViewAll' then
    click('ReaderTools');click('Settings');click('ProviderNext')
    expectPeer('Alice','ShardA');expectDraft('private-A','ru',c)
    assert(r.peer and r.peer.name=='Alice' and r.conversationPeer,'service change detached private reading from composer')
  end
  noNativeSideEffects()
end

-- G08: pending keeps A and the actual control stable; cancel permits B.
-- A late result cannot claim B's source text or fill the official input.
do
  local a=seed('pending-a','Alice','ShardA');local r,c=start({a})
  r.switchConversation(peer('Alice','ShardA'));typeDraft('pending-A');click('ComposeTranslate')
  local id=c.pendingId;assert(type(id)=='string' and #id==32,'explicit compose did not become pending')
  local owner=w.ComposeInput;owner:SetFocus(true)
  for _,name in ipairs({'ViewAll','ReaderParty','ReaderGuild'}) do
    assert(w[name]:IsVisibleEx());click(name);expectPeer('Alice','ShardA');expectDraft('pending-A','ru',c)
    assert(w.ComposeCancel:IsVisibleEx() and visibleTextContains(__PENDING_CANCEL_HINT__) and c.pendingId==id,
      'pending channel navigation lost cancel or request identity: '..name)
  end
  assert(r.switchConversation(peer('Bob','ShardB'))==false,'pending allowed a different conversation')
  assert(r.switchConversation(nil)==false,'pending allowed public composer to replace the source conversation')
  up(reactions.button_click,'render')()
  assert(w.ComposeInput:IsVisibleEx() and visibleTextContains(__PENDING_CANCEL_HINT__),
    'compact pending rejection has no visible reason/cancel guidance')
  expectPeer('Alice','ShardA')
  assert(owner==w.ComposeInput and owner:GetText()=='pending-A' and owner.focus and c.pendingId==id,'pending rejection changed text, focus, widget or request')
  click('ComposeCancel');assert(c.pendingId==nil,'cancel did not release request')
  r.switchConversation(peer('Bob','ShardB'));typeDraft('current-B')
  local draft=string.rep('d',32)
  publish{composeRequestId=id,composeState='ready',composeLanguage='ru',composeInputGbk=hex('pending-A'),
    draftRevision=draft,composeDraftRevision=draft,draftGbk=hex('late-A-result'),
    draftExpiresAtMs=wall+90000,draftGameExpiresAtMs=wall+90000}
  ticks(2);expectPeer('Bob','ShardB');expectDraft('current-B','ru',c)
  assert(c.pendingId==nil and w.ComposeInput.enabled,'late cancelled ACK reactivated pending state')
  noNativeSideEffects()
end

-- G08 privacy: loss/replacement of a reliable login clears every draft, the
-- selected peer, and the actual native control before any later Feed paint.
for _,boundary in ipairs({'unknown','new-session'}) do
  local r,c=start();typeDraft('PUBLIC_BOUNDARY_SECRET')
  r.switchConversation(peer('Alice','ShardA'));typeDraft('ALICE_BOUNDARY_SECRET')
  click('ComposeTranslate');local oldId=c.pendingId;assert(oldId,'boundary fixture did not reserve request')
  if boundary=='unknown' then
    mission.GetWorldTimeMs=function() return nil end
    r.updateSession()
  else
    world,play=3000000,0;login='g-3000000-2-1'
    r.updateSession(login)
  end
  r.syncConversationBoundary();expectPeer(nil)
  assert(w.ComposeInput:GetText()=='' and CBReturnComposeMemory.text=='' and c.pendingId==nil,'session boundary retained editor source or a fill-capable pending request: '..boundary)
  assert(CBReturnConversations.stats().bytes==0 and CBReturnConversations.stats().conversations==0,'session boundary retained another conversation draft: '..boundary)
  if boundary=='unknown' then
    assert(#r.conversationList()==0 and r.switchConversation(peer('Bob','ShardB'))==false,'unknown login offered or selected a private recipient')
    mission.GetWorldTimeMs=function() return world end
  end
  publish{composeRequestId=oldId,composeState='ready',composeLanguage='ru',composeInputGbk=hex('ALICE_BOUNDARY_SECRET'),
    draftRevision=string.rep('e',32),composeDraftRevision=string.rep('e',32),draftGbk=hex('old-login-result'),
    draftExpiresAtMs=wall+90000,draftGameExpiresAtMs=wall+90000}
  assert(w.ComposeInput:GetText()=='' and CBReturnComposeMemory.text=='' and c.pendingId==nil,'old-login ACK restored retired source')
  noNativeSideEffects()
end
print('PASS: G06 compact dock preview, cancel, terminal status and occupied-input protection at four widths, six Feed rounds without SetText; G07 six peers + identity details on 420x240 at 1x and 2x.')
print('PASS: G07/G08 production reader conversations keep public/A/B and same-name shards isolated; current-session whisper list and exact-row reply use one persistent native editor.')
print('PASS: G08 pending refuses conversation changes without losing focus/text; cancel then B ignores late A ACK; unknown/new login destroys all transient drafts, pending identity and native editline content; config/log body=0 and native chat writes/send/route=0.')
'''


def run(addon, directory):
    prefix = test_display.HARNESS.split("CBReturnData={revision='fixture'", 1)[0]
    helpers = test_reader.HARNESS.split('-- Observe the actual production layout closure', 1)[0]
    helpers = helpers.replace("local before=#logs;assert(loadfile(__BRIDGE__))()",
        "local before=#logs;assert(loadfile(__CONVERSATIONS__))();assert(loadfile(__BRIDGE__))()")
    needle = "gameEncoding=936,rowOrder='oldest-first'"
    assert needle in helpers, 'conversation fixture data insertion point changed'
    helpers = helpers.replace(needle, "publicationSession=string.rep('a',32),publicationSequence=1,"
        "assistantConnected=true,publishedAtMs=1800000000000,gamePublishedAtMs=1800000000000,gameClockConfirmed=true," + needle)
    text = prefix + helpers + HARNESS
    for key, value in {
        '__FORM__': test_display.widget_expression(addon / 'MainForm.(WidgetForm).xdb'),
        '__BRIDGE__': fixture.literal((addon / 'Bridge.lua').as_posix()),
        '__CONVERSATIONS__': fixture.literal((addon / 'ChatConversations.lua').as_posix()),
        '__NEW_MESSAGES__': fixture.lua_bytes('新消息：'.encode('gbk')),
        '__REPLY_PREFIX__': fixture.lua_bytes('回复：'.encode('gbk')),
        '__PENDING_CANCEL_HINT__': fixture.lua_bytes('取消等待'.encode('gbk')),
        '__OCCUPIED__': fixture.lua_bytes('原生输入框已有内容'.encode('gbk')),
        '__CANCELLED__': fixture.lua_bytes('已取消等待'.encode('gbk')),
        '__FAILED__': fixture.lua_bytes('翻译失败'.encode('gbk')),
        '__LONG_NAME_UNIT__': fixture.lua_bytes('名'.encode('gbk')),
        '__LONG_SHARD_UNIT__': fixture.lua_bytes('服'.encode('gbk')),
    }.items():
        text = text.replace(key, value)
    probe = directory / 'conversation-ui.lua'
    probe.write_text(text, encoding='ascii')
    lua51_preflight.compile_lua51((addon / 'Bridge.lua', addon / 'ChatConversations.lua', probe))
    subprocess.run([str(fixture.COMPILER), str(probe)], check=True)


def main():
    with tempfile.TemporaryDirectory(prefix='cb-conversation-ui-') as temporary:
        directory = Path(temporary)
        run(build_package.generate_addon(directory / 'Addon'), directory)


if __name__ == '__main__':
    main()
