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
local configFail,ignoreWrite,deniedRead,returnFalse=false,false,false,false
local fills,sends=0,0
local nativeFeedReload=common.StateReloadManagedAddon
common.StateReloadManagedAddon=function(name)
  nativeFeedReload(name)
  -- The no-form companion commits into this VM while the editor stays alive.
  deliverFeedSnapshot()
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
    local allowed={open=true,language=true,counter=true,elapsed=true,pendingId=true,lastId=true,cancelledId=true}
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
mission={SetChatInputText=function(value) fills=fills+1;nativeModel=value end,GetChatInput=function() return {text=nativeModel} end,SendChatMessage=function() sends=sends+1 end}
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
  if freshVm then CBReturnComposeMemory=nil end
  newForm();assert(loadfile(__BRIDGE__))()
end
local function click(name) reactions.button_click{widget=mainForm.children[name]} end
local function text(value)
  mainForm.children.ComposeInput.editText=value
  reactions.compose_changed{widget=mainForm.children.ComposeInput}
end
local function ticks(count) for i=1,count do events.EVENT_SECOND_TIMER() end end
local function requestCount()
  local count=0;for _,value in ipairs(logs) do if value:find('CBRETURN|COMPOSE|',1,true)==1 then count=count+1 end end;return count
end
local function lastRequest()
  for i=#logs,1,-1 do if logs[i]:find('CBRETURN|COMPOSE|',1,true)==1 then return logs[i] end end
end
CBReturnData={revision='active_revision',capture=true,auto=true,refreshSeconds=3,rows={}}
reload(true)
local baseHeight=mainForm.placement.sizeY
assert(mainForm.children.Compose.visible and not mainForm.children.ComposePanel.visible and not mainForm.children.ComposeInput.visible,'composer not collapsed by default')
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
text(__SECOND__);click('ComposeRu');assertLanguage('ru');local secondRevision=CBReturnData.revision;click('ComposeTranslate')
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
reload(true);ticks(5);reload(true)
assert(fills==2 and sends==0,'mismatched compose association blocked an unrelated EXE draft or repeated it')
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
assert(mainForm.children.ComposeCancel.visible and requestCount()==before+1,'timeout silently retried or removed cancel action')
click('ComposeCancel');click('Compose')
assert(not mainForm.children.ComposePanel.visible and mainForm.placement.sizeY==baseHeight,'collapsed composer consumed default reading space')
assert(mainForm.children.Compose.values.button_label==__COMPOSE_CLOSED__,'closing composer did not restore its label')
assert(fills==2 and sends==0,'compose controls unexpectedly filled or sent game chat beyond the two explicit EXE drafts')
print('PASS: independent live feed polls preserve editor identity/focus and unsubmitted source without translation, fill or send; collapsed native editor, safe CP936 1500/3000 limits, explicit RU/EN request, active revision, durable 128-bit counter/readback, no Enter send, duplicate suppression, fresh-VM source restore, stale reply isolation, cancel/late-draft suppression with precise association and independent EXE drafts, denied config, counter carry/exhaustion, pause and timeout without automatic resend')
'''


def main():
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
        for name in ('Compose', 'ComposeRu', 'ComposeEn', 'ComposeTranslate', 'ComposeCancel'):
            button = ET.parse(addon / (name + '.(WidgetButton).xdb')).getroot()
            for state in ('StateNormal', 'StatePushed'):
                assert button.find('Variants/Item/' + state + '/LayerMain') is not None
        prefix = test_display.HARNESS.split("CBReturnData={revision='fixture'", 1)[0]
        values = {
            '__FORM__': test_display.widget_expression(addon / 'MainForm.(WidgetForm).xdb'),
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
            '__COMPOSE_OPEN__': fixture.lua_bytes('收起发言'.encode('gbk')),
            '__COMPOSE_CLOSED__': fixture.lua_bytes('中文发言'.encode('gbk')),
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
