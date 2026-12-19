"""Offline game-side composition protocol, input and resource checks."""
from pathlib import Path
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import build_package
import test_display
import test_support as fixture

HERE = Path(__file__).resolve().parent

HARNESS = r'''
local store={}
local fixtureNow=1800000000000
local fixturePlay,fixtureEpoch=10000,1799999990000
common.GetLocalDateTimeMs=function() return fixtureNow end
local configFail,ignoreWrite,deniedRead,returnFalse=false,false,false,false
local fills,sends=0,0
local nativeFeedReload=common.StateReloadManagedAddon
common.StateReloadManagedAddon=function(name)
  nativeFeedReload(name)
  -- The no-form companion commits into this VM while the editor stays alive.
  deliverFeedSnapshot{publishedAtMs=fixtureNow,gamePublishedAtMs=fixtureNow,gameClockConfirmed=true}
end
local function deep(value)
  if type(value)~='table' then return value end
  local result={};for k,v in pairs(value) do result[k]=deep(v) end;return result
end
Global=function(name,value) _G[name]=value end
userMods.GetGlobalConfigSection=function(name)
  if name=='LB_Allods_ChatBridgeCompose' then
    if deniedRead then error('denied') end
    return deep(store[name])
  end
  return deep(store[name])
end
userMods.SetGlobalConfigSection=function(name,value)
  if name=='LB_Allods_ChatBridgeCompose' then
    local allowed={open=true,language=true,counter=true,elapsed=true,pendingId=true,lastId=true,cancelledId=true,pendingSession=true,acknowledged=true,pendingGameEpoch=true,pendingGamePlay=true}
    for key in pairs(value) do assert(allowed[key],'source text persisted to config') end
    if configFail then error('denied') end
    if returnFalse then return false end
    if not ignoreWrite then store[name]=deep(value) end
  else assert(name~='LB_Allods_ChatBridgeDisplay','compose fixture display saved globally');store[name]=deep(value) end
end
local nativeText,nativeModel='',''
local nativeEdit={IsVisibleEx=function() return true end,GetText=function() return nativeText end}
function nativeEdit:SetText(value) nativeText=value end
local nativeField={GetChildUnchecked=function(_,name) assert(name=='Input');return nativeEdit end}
local nativePanel={GetChildUnchecked=function(_,name) assert(name=='Field');return nativeField end}
local nativeForm={GetChildUnchecked=function(_,name) assert(name=='ChatInput');return nativePanel end}
common.GetAddonMainForm=function(name) assert(name=='ChatInput');return nativeForm end
mission={GetWorldTimeMs=function() return fixtureEpoch+fixturePlay end,GetPlayTimeMs=function() return fixturePlay end,SetChatInputText=function(value) fills=fills+1;nativeModel=value end,GetChatInput=function() return {text=nativeModel} end,SendChatMessage=function() sends=sends+1 end}
local nativeLog=common.LogInfo
common.LogInfo=function(category,value)
  local id=value:match('^CBRETURN|COMPOSE|(%x+)|')
  if id then
    local persisted=store.LB_Allods_ChatBridgeCompose
    assert(persisted and persisted.pendingId==id and persisted.lastId==id,'request emitted before durable ID reservation')
  end
  nativeLog(category,value)
end
local function newForm()
  mainForm=__FORM__
  for _,w in pairs(mainForm.children) do
    function w:Enable(value) self.enabled=value end
    function w:SetFocus(value) self.focus=value end
    function w:GetText() return self.editText or '' end
    function w:SetText(value) self.editText=value end
    function w:SetTextAttributes(_,_,values)
      for key,value in pairs(values) do assert(type(key)=='string' and type(value)=='string','text attributes violate WString/string API') end
    end
  end
end
local function reload(freshVm)
  if freshVm then
    CBReturnComposeMemory=nil
    assert(loadfile(__CONVERSATIONS__))()
    assert(loadfile(__CAPTURE__))()
  end
  newForm();assert(loadfile(__BRIDGE__))()
end
local function click(name) reactions.button_click{widget=mainForm.children[name]} end
local function text(value)
  mainForm.children.ComposeInput.editText=value
  reactions.compose_changed{widget=mainForm.children.ComposeInput}
end
local function ticks(count) for i=1,count do fixtureNow=fixtureNow+1000;fixturePlay=fixturePlay+1000;events.EVENT_SECOND_TIMER() end end
local function requestCount()
  local count=0;for _,value in ipairs(logs) do if value:find('CBRETURN|COMPOSE|',1,true)==1 then count=count+1 end end;return count
end
local function lastRequest()
  for i=#logs,1,-1 do if logs[i]:find('CBRETURN|COMPOSE|',1,true)==1 then return logs[i] end end
end
CBReturnData={revision='active_revision',capture=true,assistantConnected=true,publishedAtMs=fixtureNow,gamePublishedAtMs=fixtureNow,gameClockConfirmed=true,auto=true,refreshSeconds=3,rows={}}
-- Monitor mode defaults to a hidden native editor, including legacy or
-- malformed preferences. Explicit actions may expose it without opting in.
saved=nil
reload(true)
assert(not mainForm.children.ComposePanel.visible and not mainForm.children.ComposeInput.visible,'new role did not default to monitor mode')
for _,invalid in ipairs({'false',1,{}}) do
  saved={showInput=invalid};reload(false)
  assert(saved.showInput==false and not mainForm.children.ComposeInput.visible,'nonboolean input preference enabled the editor')
end
click('Compose');text(__CHINESE__)
local owner=mainForm.children.ComposeInput
owner:SetFocus(true)
assert(owner.visible and saved.showInput==false,'temporary Compose changed the persistent input preference')
click('Compose')
assert(not owner.visible and not owner.focus and owner:GetText()==__CHINESE__ and CBReturnComposeMemory.text==__CHINESE__,'closing temporary input lost its draft or retained keyboard focus')
assert(requestCount()==0 and fills==0 and sends==0,'visibility changes submitted or sent a draft')
saved.windowWidth=700;saved.windowHeight=500;reload(false)
local hiddenFooter=mainForm.children.Page.placement.posY
click('Settings');click('ShowInput')
assert(saved.showInput==true and mainForm.children.ShowInput.values.button_label:sub(1,4)=='[+] ','input toggle did not persist or show its selected state')
click('Settings')
assert(mainForm.children.ComposeInput.visible and mainForm.children.ComposeInput:GetText()==__CHINESE__,'enabling input lost the existing draft')
assert(mainForm.children.Page.placement.posY<hiddenFooter,'enabling input did not reserve space below history')
reload(false)
assert(saved.showInput==true and mainForm.children.ComposeInput.visible and mainForm.children.ComposeInput:GetText()==__CHINESE__,'enabled input preference or temporary draft was lost on reload')
owner=mainForm.children.ComposeInput;owner:SetFocus(true)
click('Settings');click('ShowInput');click('Settings')
assert(saved.showInput==false and not owner.visible and not owner.focus and owner:GetText()==__CHINESE__,'disabling input lost a draft or left an invisible focused editor')
assert(mainForm.children.Page.placement.posY==hiddenFooter,'monitor mode retained empty composer reservation')
reload(false)
assert(saved.showInput==false and not mainForm.children.ComposeInput.visible and mainForm.children.ComposeInput:GetText()==__CHINESE__,'disabled input preference or source was lost on reload')
-- A hidden pending request keeps its identity and is reachable through the
-- explicit temporary editor, without retransmission or opt-in changes.
click('Compose');click('ComposeTranslate')
local hiddenPending=store.LB_Allods_ChatBridgeCompose.pendingId
assert(hiddenPending and requestCount()==1,'temporary editor could not submit its explicit request')
click('Compose')
assert(not mainForm.children.ComposeInput.visible and store.LB_Allods_ChatBridgeCompose.pendingId==hiddenPending,'hiding editor cancelled or replaced a pending request')
click('Compose')
assert(mainForm.children.ComposeInput.visible and not mainForm.children.ComposeInput.enabled and store.LB_Allods_ChatBridgeCompose.pendingId==hiddenPending and requestCount()==1 and saved.showInput==false,'reopening hidden pending request changed identity, retransmitted or enabled the preference')
click('ComposeCancel');click('Compose')
assert(not mainForm.children.ComposeInput.visible and not store.LB_Allods_ChatBridgeCompose.pendingId and fills==0 and sends==0,'temporary pending editor did not return safely to monitor mode')
-- Preserve the established always-on geometry checks as an explicit opt-in.
saved.showInput=true;saved.theme='native';saved.windowWidth=nil;saved.windowHeight=nil
store.LB_Allods_ChatBridgeCompose=nil;logs={}
reload(true)
local baseHeight=mainForm.placement.sizeY
assert(mainForm.children.Compose.visible and mainForm.children.ComposePanel.visible and mainForm.children.ComposeInput.visible and not mainForm.children.ComposeTitle.visible,'opted-in bottom composer is not mounted in compact mode')
assert(mainForm.children.Compose.variantResets,'composition fixture did not apply static variant labels')
assert(mainForm.children.Compose.values.button_label==__COMPOSE_CLOSED__,'collapsed composer label lost after skin selection')
click('Compose')
assert(mainForm.children.ComposePanel.visible and mainForm.children.ComposeInput.visible,'composer did not expand')
assert(mainForm.children.ComposeInput.placement.sizeY>=32,'input height too small')
local w=mainForm.children
local function assertLanguage(language)
  assert((w.ComposeRu.values.button_label:sub(1,4)=='[x] ')==(language=='ru'),'Russian selection marker differs')
  assert((w.ComposeEn.values.button_label:sub(1,4)=='[x] ')==(language=='en'),'English selection marker differs')
end
assert(w.Compose.values.button_label==__COMPOSE_OPEN__,'expanded composer label lost after skin selection')
assertLanguage('ru')
assert(w.ComposeTranslate.values.button_label==__TRANSLATE__,'initial dynamic translate label differs')
for _,name in ipairs({'ComposeInput','ComposeRu','ComposeEn','ComposeTranslate','ComposeFooter','ComposeState'}) do
  local p=w[name].placement;local card=w.ComposePanel.placement
  assert(p.posX>=card.posX and p.posY>=card.posY and p.posX+p.sizeX<=card.posX+card.sizeX and p.posY+p.sizeY<=card.posY+card.sizeY,'composer control outside card: '..name)
end
text(__CHINESE__);w.ComposeInput:SetFocus(true)
local typingForm,typingInput=mainForm,w.ComposeInput
local beforeTyping=reloads;ticks(10)
assert(reloads==beforeTyping+3,'typing blocked the independent three-second feed polls')
assert(mainForm==typingForm and mainForm.children.ComposeInput==typingInput and typingInput.focus==true and typingInput.visible and typingInput:GetText()==__CHINESE__,'feed polling rebuilt, blurred, hid or changed the unsubmitted editor')
assert(requestCount()==0 and fills==0 and sends==0 and store.LB_Allods_ChatBridgeCompose.pendingId==nil,'feed polling submitted, filled or sent an unsubmitted draft')
reactions.compose_enter{widget=w.ComposeInput};reactions.compose_escape{widget=w.ComposeInput}
assert(requestCount()==0 and fills==0 and sends==0,'Enter or Escape submitted game chat')
click('ComposeEn');assertLanguage('en');local firstRevision=CBReturnData.revision;click('ComposeTranslate')
assert(requestCount()==1,'explicit translate did not emit request')
local id=store.LB_Allods_ChatBridgeCompose.pendingId
assert(#id==32 and id:match('^%x+$') and lastRequest()=='CBRETURN|COMPOSE|'..id..'|en|'..firstRevision..'|'..__CHINESE_HEX__,'request ID/language/revision/body contract failed')
assert(w.ComposeInput.enabled==false and w.ComposeTranslate.enabled==false and w.ComposeCancel.visible,'pending request did not lock duplicate submission')
assert(w.ComposeTranslate.values.button_label==__PROCESSING__,'processing label overwritten by static skin label')
assertLanguage('en')
local pendingForm,pendingInput=mainForm,w.ComposeInput
local beforePending=reloads;click('ComposeTranslate');click('ComposeRu');ticks(3)
assert(requestCount()==1 and reloads==beforePending+1 and store.LB_Allods_ChatBridgeCompose.language=='en','duplicate request, target changed while pending or pending feed import blocked')
assert(mainForm==pendingForm and mainForm.children.ComposeInput==pendingInput and pendingInput:GetText()==__CHINESE__ and not pendingInput.enabled and fills==0 and sends==0,'pending feed import rebuilt, unlocked or submitted the draft')
CBReturnData.composeRequestId=id;CBReturnData.composeState='processing';CBReturnData.composeLanguage='en';CBReturnData.composeInputGbk=__CHINESE_HEX__
reload(true);w=mainForm.children
assert(w.ComposeInput.editText==__CHINESE__ and not w.ComposeInput.enabled and requestCount()==1,'fresh VM lost source or replayed request')
assertLanguage('en');assert(w.ComposeTranslate.values.button_label==__PROCESSING__,'fresh VM lost processing label')
CBReturnData.composeState='ready';reload(true);w=mainForm.children
assert(w.ComposeTranslate.values.button_label==__WAITING_FILL__,'ready label overwritten by static skin label')
assertLanguage('en')
CBReturnData.composeState='complete';CBReturnData.composeMessageGbk=__COMPLETE_HEX__
reload(true);w=mainForm.children
assert(w.ComposeInput.editText==__CHINESE__ and w.ComposeInput.enabled and not w.ComposeCancel.visible and w.ComposeState.values.value==__COMPLETE__,'completed reply did not restore editable draft/status')
assert(w.ComposeTranslate.values.button_label==__TRANSLATE__,'terminal result did not restore translate label')
text(__SECOND__);w.ComposeInput:SetFocus(true)
ticks(2);deliverFeedSnapshot({})
assert(w.ComposeState.values.value~=__COMPLETE__,'Q05 edit without another click retained previous complete status')
assert(w.ComposeInput.focus and w.ComposeInput:GetText()==__SECOND__ and requestCount()==1 and fills==0 and sends==0,'Q05 status refresh changed the unsubmitted draft, focus or request count')
click('ComposeRu');assertLanguage('ru');local secondRevision=CBReturnData.revision;click('ComposeTranslate')
local secondId=store.LB_Allods_ChatBridgeCompose.pendingId
assert(secondId~=id and lastRequest():find('|ru|'..secondRevision..'|',1,true),'request counter repeated after fresh VM or Russian target missing')
-- A stale terminal result for an older ID cannot unlock a newer request.
reload(false)
assert(not mainForm.children.ComposeInput.enabled and store.LB_Allods_ChatBridgeCompose.pendingId==secondId,'old reply consumed a newer request')
local cancelRevision=CBReturnData.revision;click('ComposeCancel')
assert(store.LB_Allods_ChatBridgeCompose.pendingId==nil and store.LB_Allods_ChatBridgeCompose.cancelledId==secondId,'cancel did not persist suppression ID')
local sawCancel=false
for _,value in ipairs(logs) do if value=='CBRETURN|COMPOSE_CANCEL|'..secondId..'|'..cancelRevision then sawCancel=true end end
assert(sawCancel and mainForm.children.ComposeInput.enabled,'cancel protocol missing or UI still locked')
-- A result already published before Cancel must never fill on a later reload.
local fixtureDraftUtc=1800000000000;os.time=function() return fixtureDraftUtc/1000 end
CBReturnData.publishedAtMs=fixtureDraftUtc;CBReturnData.draftExpiresAtMs=fixtureDraftUtc+90000
CBReturnData.draftGameExpiresAtMs=0 -- this fixture has a trustworthy UTC clock
CBReturnData.composeRequestId=secondId;CBReturnData.composeState='ready';CBReturnData.gameEncoding=936
CBReturnData.draftRevision=string.rep('a',32);CBReturnData.composeDraftRevision=CBReturnData.draftRevision;CBReturnData.draftGbk=__RUSSIAN_HEX__
reload(true);ticks(5);reload(true)
assert(fills==0 and sends==0,'cancelled request filled or sent a late draft')
assert(store.LB_Allods_ChatBridgeDraft and store.LB_Allods_ChatBridgeDraft.revision==CBReturnData.draftRevision,'cancelled draft not durably consumed')
-- A later EXE draft is independent, even while the previous cancelled
-- compose status remains published. Only an exact draft association suppresses.
CBReturnData.composeState='cancelled';CBReturnData.composeDraftRevision=nil
CBReturnData.draftRevision=string.rep('b',32)
reload(true);ticks(5);reload(true)
assert(fills==1 and sends==0,'old cancelled compose blocked an unrelated EXE draft or repeated it')
CBReturnData.composeDraftRevision=string.rep('a',32);CBReturnData.draftRevision=string.rep('c',32)
nativeModel,nativeText='unsent player text','unsent player text';reload(true);ticks(2)
assert(fills==1 and sends==0 and nativeModel=='unsent player text' and nativeText==nativeModel,'an independent draft replaced player text')
nativeModel,nativeText='','';ticks(1);reload(true)
assert(fills==1 and sends==0,'mismatched compose marker degraded into an unrelated draft')
CBReturnData.composeDraftRevision=nil;CBReturnData.draftRevision=string.rep('d',32)
reload(true)
assert(fills==2 and sends==0,'an explicitly independent manual draft was suppressed')
CBReturnData.draftRevision=nil;CBReturnData.composeDraftRevision=nil;CBReturnData.draftGbk=nil;CBReturnData.composeState='cancelled'
reload(true)
local before=requestCount()
for _,bad in ipairs({'','   ',__FULLWIDTH_SPACE__,__FULLWIDTH_SLASH__,'/quit','  /say hi','hello\nworld','hello\rworld','a\tb','a\0b','a\127b',string.char(128),string.char(129),string.char(129,127),string.rep('a',1501),string.rep(__ONE_CHINESE__,1501)}) do
  text(bad);click('ComposeTranslate');assert(requestCount()==before,'invalid, overlong, command or control input emitted')
end
-- Maximum Chinese payload uses 1500 code points / 3000 bytes, without truncation.
local maximum=string.rep(__ONE_CHINESE__,1500)
text(maximum);click('ComposeTranslate')
assert(requestCount()==before+1 and #lastRequest():match('|([%x]+)$')==6000,'maximum valid source truncated or rejected')
click('ComposeCancel')
-- An explicit rejection, denied write, silent write, and unreadable config
-- cannot emit a request whose ID has not been durably reserved.
for _,mode in ipairs({'throw','silent','false','read'}) do
  CBReturnData.composeRequestId=nil;CBReturnData.composeState=nil;CBReturnData.composeInputGbk=nil
  if mode=='read' then deniedRead=true end
  reload(false)
  configFail=mode=='throw';ignoreWrite=mode=='silent';returnFalse=mode=='false'
  text(__CHINESE__);local count=requestCount();click('ComposeTranslate')
  assert(requestCount()==count,'config failure emitted unreserved request: '..mode)
  configFail=false;ignoreWrite=false;returnFalse=false;deniedRead=false
end
-- Counter carry and exhausted namespace are exact above signed int32 range.
store.LB_Allods_ChatBridgeCompose={open=true,language='en',counter={0,0,3,4294967295}}
reload(true);text(__CHINESE__);click('ComposeTranslate')
assert(store.LB_Allods_ChatBridgeCompose.pendingId=='00000000000000000000000400000000','128-bit carry failed')
click('ComposeCancel')
store.LB_Allods_ChatBridgeCompose={open=true,language='ru',counter={4294967295,4294967295,4294967295,4294967295}}
reload(true);text(__CHINESE__);before=requestCount();click('ComposeTranslate')
assert(requestCount()==before,'counter exhaustion reused an ID')
-- Pause blocks submissions even with an otherwise valid input.
store.LB_Allods_ChatBridgeCompose={open=true,language='ru',counter={0,0,0,100}}
CBReturnData.capture=false;reload(true);text(__CHINESE__);click('ComposeTranslate')
assert(requestCount()==before,'paused addon emitted a translation request')
CBReturnData.capture=true;reload(false);text(__CHINESE__);click('ComposeTranslate');ticks(360)
assert(not mainForm.children.ComposeCancel.visible and mainForm.children.ComposeInput.enabled and store.LB_Allods_ChatBridgeCompose.pendingId==nil and requestCount()==before+1,'timeout failed to release the editor or automatically retried')
click('Compose')
assert(mainForm.children.ComposePanel.visible and mainForm.children.ComposeInput.visible and not mainForm.children.ComposeTitle.visible and mainForm.placement.sizeY==baseHeight,'collapsing details removed the dock or changed the default reader size')
assert(mainForm.children.Compose.values.button_label==__COMPOSE_CLOSED__,'closing composer did not restore its label')
assert(fills==2 and sends==0,'compose controls unexpectedly filled or sent game chat beyond the two explicit EXE drafts')
-- Q03/Q04: ordered, newer packets do not prove ownership after cancelling A/B.
CBReturnData.publicationSession=string.rep('1',32);CBReturnData.publicationSequence=10
CBReturnData.revision='ordered_10';CBReturnData.auto=false
CBReturnData.publishedAtMs=fixtureNow;CBReturnData.gamePublishedAtMs=fixtureNow
CBReturnData.draftRevision=nil;CBReturnData.composeDraftRevision=nil;CBReturnData.composeRequestId=nil
store.LB_Allods_ChatBridgeCompose={open=true,language='ru',counter={0,0,0,500}}
reload(false);text(__CHINESE__);click('ComposeTranslate')
local cancelledA=store.LB_Allods_ChatBridgeCompose.pendingId;click('ComposeCancel')
click('ComposeTranslate');local cancelledB=store.LB_Allods_ChatBridgeCompose.pendingId;click('ComposeCancel')
assert(cancelledA~=cancelledB and not store.LB_Allods_ChatBridgeCompose.pendingId)
nativeModel,nativeText='',''
os.time=function() return math.floor(fixtureNow/1000) end
local late={publicationSequence=11,composeRequestId=cancelledA,composeState='ready',composeLanguage='ru',
  composeDraftRevision=string.rep('e',32),draftRevision=string.rep('e',32),draftGbk=__RUSSIAN_HEX__,
  draftExpiresAtMs=fixtureNow+90000,draftGameExpiresAtMs=fixtureNow+90000,gameEncoding=936}
deliverFeedSnapshot(late);ticks(1)
assert(fills==2 and sends==0 and nativeModel=='' and nativeText=='' and not store.LB_Allods_ChatBridgeCompose.pendingId,'A/B cancelled ordered late draft filled player input')
-- Exact live request is still permitted once and never sends.
click('ComposeTranslate');local current=store.LB_Allods_ChatBridgeCompose.pendingId
late.publicationSequence=12;late.composeRequestId=current;late.composeDraftRevision=string.rep('f',32);late.draftRevision=late.composeDraftRevision
nativeModel,nativeText='existing native draft','existing native draft'
deliverFeedSnapshot(late)
local expectedPreview=(__RUSSIAN_HEX__):gsub('%x%x',function(value) return string.char(tonumber(value,16)) end)
assert(fills==2 and mainForm.children.ReaderDraft.visible and mainForm.children.ComposeState.values.value:find(expectedPreview,1,true),'occupied native input lost current translated preview')
local explicitCount=requestCount();click('ReaderDraft')
assert(mainForm.children.ReaderInput.visible and mainForm.children.ReaderInput:GetText()==expectedPreview and nativeText=='existing native draft' and requestCount()==explicitCount and sends==0,'one-step draft preview altered native input or resubmitted')
click('ReaderClose')
assert(mainForm.children.ComposeInput.visible and mainForm.children.ComposeInput:GetText()==__CHINESE__,'closing translated preview lost compose source or return view')
nativeModel,nativeText='','';ticks(1)
assert(fills==3 and sends==0 and nativeModel==nativeText and nativeText~='','owned ready draft did not fill once')
late.publicationSequence=13;deliverFeedSnapshot(late);assert(fills==3,'repeated ready packet filled twice')
-- Q05/Q06: stale capture=true is not a connection, and recovery never resends.
CBReturnData.draftRevision=nil;CBReturnData.composeDraftRevision=nil;CBReturnData.composeRequestId=nil
local count=requestCount();ticks(16);text(__SECOND__);click('ComposeTranslate')
assert(requestCount()==count and mainForm.children.ComposeInput.enabled and not store.LB_Allods_ChatBridgeCompose.pendingId,'stale capture=true emitted or locked a request')
CBReturnData.publishedAtMs=fixtureNow;CBReturnData.gamePublishedAtMs=fixtureNow;reload(false)
assert(requestCount()==count,'reconnection automatically resubmitted text')
click('ComposeTranslate');local beforeRestart=store.LB_Allods_ChatBridgeCompose.pendingId
assert(beforeRestart and requestCount()==count+1,'explicit recovery retry failed')
deliverFeedSnapshot{publicationSession=string.rep('2',32),publicationSequence=1,publishedAtMs=fixtureNow,gamePublishedAtMs=fixtureNow}
assert(not store.LB_Allods_ChatBridgeCompose.pendingId and mainForm.children.ComposeInput.enabled and mainForm.children.ComposeInput:GetText()==__SECOND__,'new helper retained old pending or discarded editable text')
click('ComposeTranslate');local afterRestart=store.LB_Allods_ChatBridgeCompose.pendingId
assert(afterRestart and afterRestart~=beforeRestart,'new helper did not allow an explicit new request')
click('ComposeCancel')
local actualLog=common.LogInfo
common.LogInfo=function(category,value) if value:find('CBRETURN|COMPOSE|',1,true)==1 then return false end;return actualLog(category,value) end
click('ComposeTranslate');common.LogInfo=actualLog
assert(not store.LB_Allods_ChatBridgeCompose.pendingId and mainForm.children.ComposeInput.enabled,'false-returning log API left a fake queued request')
-- The status lease can expire before the helper's 35-second game lease.
-- End A once so an explicit B is not trapped behind an alive old operation.
CBReturnData.revision='leaseRecovery';CBReturnData.auto=false;CBReturnData.publishedAtMs=fixtureNow;CBReturnData.gamePublishedAtMs=fixtureNow
reload(false);local retryCount=requestCount();click('ComposeTranslate')
local leaseA=store.LB_Allods_ChatBridgeCompose.pendingId
assert(leaseA,'lease recovery fixture failed to submit A')
ticks(16)
local cancelA=0;for _,value in ipairs(logs) do if value=='CBRETURN|COMPOSE_CANCEL|'..leaseA..'|leaseRecovery' then cancelA=cancelA+1 end end
assert(cancelA==1 and requestCount()==retryCount+1 and not store.LB_Allods_ChatBridgeCompose.pendingId,'expired status did not release/cancel A exactly once')
ticks(3);CBReturnData.publishedAtMs=fixtureNow;CBReturnData.gamePublishedAtMs=fixtureNow;reload(false)
assert(requestCount()==retryCount+1,'lease recovery automatically retried')
click('ComposeTranslate');local leaseB=store.LB_Allods_ChatBridgeCompose.pendingId
assert(leaseB and leaseB~=leaseA and requestCount()==retryCount+2,'explicit retry did not get its independent identity')
click('ComposeCancel')
-- A helper generation is independent of the actual game login. Old ready
-- data must not fill a new login before CAPTURE_READY reaches the helper.
CBReturnData.publishedAtMs=fixtureNow;CBReturnData.gamePublishedAtMs=fixtureNow;CBReturnData.draftRevision=nil;CBReturnData.composeDraftRevision=nil
reload(false);text(__CHINESE__);click('ComposeTranslate');local oldLogin=store.LB_Allods_ChatBridgeCompose.pendingId
CBReturnData.composeRequestId=oldLogin;CBReturnData.composeState='ready';CBReturnData.composeLanguage='ru';CBReturnData.composeInputGbk=__CHINESE_HEX__
CBReturnData.draftRevision=string.rep('6',32);CBReturnData.composeDraftRevision=CBReturnData.draftRevision;CBReturnData.draftGbk=__RUSSIAN_HEX__
CBReturnData.draftExpiresAtMs=fixtureNow+90000;CBReturnData.draftGameExpiresAtMs=fixtureNow+90000
nativeModel,nativeText='','';fixtureEpoch=fixtureEpoch+1000000;fixturePlay=0;reload(true)
assert(fills==3 and sends==0 and nativeModel=='' and nativeText=='' and not store.LB_Allods_ChatBridgeCompose.pendingId and mainForm.children.ComposeInput.enabled,'same-helper old ready filled another game login')
CBReturnData.draftRevision=nil;CBReturnData.composeDraftRevision=nil;fixturePlay=100
text(__SECOND__);click('ComposeTranslate');assert(store.LB_Allods_ChatBridgeCompose.pendingId)
fixturePlay=99;ticks(0);reload(false)
assert(not store.LB_Allods_ChatBridgeCompose.pendingId,'same-epoch play rollback retained old pending')
text(__CHINESE__);local beforeLoss=requestCount()
mission.GetWorldTimeMs=nil;mission.GetPlayTimeMs=nil
-- Identity can disappear after typing but before the next timer tick.
click('ComposeTranslate')
assert(requestCount()==beforeLoss and mainForm.children.ComposeInput:GetText()=='' and not store.LB_Allods_ChatBridgeCompose.pendingId,
  'stale draft reached the helper after the login clock was lost')
text(__SECOND__);click('ComposeTranslate');assert(store.LB_Allods_ChatBridgeCompose.pendingId,'current VM could not explicitly submit without optional game clocks')
reload(true);assert(not store.LB_Allods_ChatBridgeCompose.pendingId and mainForm.children.ComposeInput.enabled,'unknown-login fresh VM retained a fill-capable pending')
assert(fills==3 and sends==0,'stale/restart/log failure path filled or sent chat')
print('PASS: default/legacy monitor mode, boolean validation, visibility preference reload, reclaimed history height, transient draft/focus preservation, temporary Compose and pending identity without retransmission or native sends')
print('PASS: Q03-Q06 ordered cancel A/B late fill=0, live fill=1, sends=0; stale connection remains editable; helper replacement releases pending, explicit retry only; log false is failure')
print('PASS: independent live feed polls preserve editor identity/focus and unsubmitted source without translation, fill or send; collapsed native editor, safe CP936 1500/3000 limits, explicit RU/EN request, active revision, durable 128-bit counter/readback, no Enter send, duplicate suppression, fresh-VM source restore, stale reply isolation, cancel/late-draft suppression with precise association and independent EXE drafts, denied config, counter carry/exhaustion, pause and timeout without automatic resend')
'''


def main():
    subprocess.run([str(HERE / 'ChatBridgeReturn.TestHost.exe'), '--compose-tests'],
                   check=True, timeout=30)
    with tempfile.TemporaryDirectory(prefix='cb-compose-') as temporary:
        directory = Path(temporary)
        addon = build_package.generate_addon(directory / 'Addon')
        form = ET.parse(addon / 'MainForm.(WidgetForm).xdb').getroot()
        refs = {node.attrib['href'] for node in form.findall('Children/Item')}
        assert 'ComposeInput.(WidgetEditLine).xdb' in refs
        edit = ET.parse(addon / 'ComposeInput.(WidgetEditLine).xdb').getroot()
        assert edit.findtext('maxSymbolsCount') == '1500'
        assert edit.findtext('canPaste') == 'true'
        assert edit.findtext('globalClassName') == 'EditLineGlobal'
        assert edit.findtext('selectionClassName') == 'EditLineSelection'
        assert edit.findtext('filterAlias') in (None, '')
        assert edit.findtext('ReactionEnter') == 'compose_enter'
        assert edit.findtext('ReactionChanged') == 'compose_changed'
        for tag in ('Cursor1Layer', 'Cursor2Layer', 'selectionLayer', 'BackLayer'):
            assert (addon / edit.find(tag).attrib['href']).is_file()
        for name in ('Compose', 'ComposeRu', 'ComposeEn', 'ComposeTranslate', 'ComposeCancel', 'ShowInput'):
            button = ET.parse(addon / (name + '.(WidgetButton).xdb')).getroot()
            for state in ('StateNormal', 'StatePushed'):
                assert button.find('Variants/Item/' + state + '/LayerMain') is not None
        prefix = test_display.HARNESS.split("CBReturnData={revision='fixture'", 1)[0]
        values = {
            '__FORM__': test_display.widget_expression(addon / 'MainForm.(WidgetForm).xdb'),
            '__CONVERSATIONS__': fixture.literal((addon / 'ChatConversations.lua').as_posix()),
            '__CAPTURE__': fixture.literal((addon / 'ChatCapture.lua').as_posix()),
            '__BRIDGE__': fixture.literal((addon / 'Bridge.lua').as_posix()),
            '__CHINESE__': fixture.lua_bytes('大家好，队伍在哪里？'.encode('gbk')),
            '__CHINESE_HEX__': fixture.literal('大家好，队伍在哪里？'.encode('gbk').hex().upper()),
            '__SECOND__': fixture.lua_bytes('准备出发。'.encode('gbk')),
            '__RUSSIAN_HEX__': fixture.literal('Привет!'.encode('gbk').hex().upper()),
            '__COMPLETE__': fixture.lua_bytes('已填入，请手动发送'.encode('gbk')),
            '__COMPLETE_HEX__': fixture.literal('已填入，请手动发送'.encode('gbk').hex().upper()),
            '__FULLWIDTH_SPACE__': fixture.lua_bytes('　'.encode('gbk')),
            '__FULLWIDTH_SLASH__': fixture.lua_bytes('　/quit'.encode('gbk')),
            '__ONE_CHINESE__': fixture.lua_bytes('中'.encode('gbk')),
            '__TRANSLATE__': fixture.lua_bytes('翻译并填入'.encode('gbk')),
            '__PROCESSING__': fixture.lua_bytes('翻译处理中'.encode('gbk')),
            '__COMPOSE_OPEN__': fixture.lua_bytes('关闭'.encode('gbk')),
            '__COMPOSE_CLOSED__': fixture.lua_bytes('发言'.encode('gbk')),
            '__WAITING_FILL__': fixture.lua_bytes('等待填入'.encode('gbk')),
        }
        text = prefix + HARNESS
        for key, value in values.items():
            text = text.replace(key, value)
        path = directory / 'compose.lua'
        path.write_text(text, encoding='ascii')
        subprocess.run([str(fixture.COMPILER), str(path)], check=True)
    print('PASS: generated native WidgetEditLine, paste, local cursor/selection/input background, explicit reactions and skinned composition controls')


if __name__ == '__main__':
    main()
