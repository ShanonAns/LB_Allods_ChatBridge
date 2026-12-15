"""Offline checks for CP936 draft fill-once and safe object label coloring."""
from pathlib import Path
import subprocess
import tempfile
import build_package
import test_display
import test_support as fixture

HERE = Path(__file__).resolve().parent

HARNESS = r'''
local draftSaved=nil
local fillCount,sendCount,draftConversions=0,0,0
local failRead,failSave,ignoreSave,failFill,returnFalse=false,false,false,false,false
local expectedDraft=__RUSSIAN__
local nativeOpen,nativeProtected=true,false
local nativeModel,nativeText='',''
local silentFill,staleWidget,deferredWidget=false,false,false
local nativeEdit={IsVisibleEx=function() return nativeOpen end,GetText=function() return nativeText end}
function nativeEdit:SetText(value)
  assert(nativeOpen and not nativeProtected,'native control written while hidden/protected')
  if not staleWidget and not deferredWidget then nativeText=value end
end
local nativeField={GetChildUnchecked=function(_,name) assert(name=='Input');return nativeEdit end}
local nativePanel={GetChildUnchecked=function(_,name) assert(name=='Field');return nativeField end}
local nativeForm={GetChildUnchecked=function(_,name) assert(name=='ChatInput');return nativePanel end}
common.GetAddonMainForm=function(name) assert(name=='ChatInput');return not nativeProtected and nativeForm end
userMods.ToWString=function(value)
  if value==expectedDraft then draftConversions=draftConversions+1 end
  return value
end
userMods.GetGlobalConfigSection=function(name)
  if name=='LB_Allods_ChatBridgeDraft' then
    if failRead then error('denied draft config read') end
    return draftSaved and copy(draftSaved)
  end
  return globalConfigs[name] and copy(globalConfigs[name]) or nil
end
userMods.SetGlobalConfigSection=function(name,value)
  if name=='LB_Allods_ChatBridgeDraft' then
    assert(type(value.revision)=='string' and #value.revision==32)
    for key in pairs(value) do assert(key=='revision','draft text persisted in config') end
    if failSave then error('denied draft config write') end
    if not ignoreSave then draftSaved=copy(value) end
  else assert(name~='LB_Allods_ChatBridgeDisplay','draft fixture display saved globally');globalConfigs[name]=copy(value) end
end
mission={
  GetChatInput=function() return {text=nativeModel} end,
  SetChatInputText=function(value,cursor)
    assert(draftSaved and draftSaved.revision==CBReturnData.draftRevision,'fill preceded durable reservation')
    fillCount=fillCount+1
    assert(draftConversions==fillCount,"native input bypassed ToWString conversion")
    if returnFalse then return false end
    if failFill then error('simulated unavailable native input') end
    assert(value==expectedDraft,'CP936 Russian bytes changed or were guessed as CP1251/UTF-8')
    assert(cursor==0,'cursor contract changed')
    assert(nativeOpen and not nativeProtected,'native input was written while hidden/protected')
    if not silentFill then nativeModel=value end
    -- Native model changes have no guaranteed text-change/UpdateStyle event.
    -- The active visible edit must be synchronized explicitly by the addon.
  end,
  SendChatMessage=function() sendCount=sendCount+1;error('must not send player messages') end,
}
local fixtureUtc=1800000000000
os.time=function() return math.floor(fixtureUtc/1000) end
common.GetLocalDateTimeMs=function() return fixtureUtc end
CBReturnData={revision='fixture',rows={},auto=false,
  publishedAtMs=fixtureUtc,gameClockConfirmed=true,gamePublishedAtMs=fixtureUtc,
  draftExpiresAtMs=fixtureUtc+90000,draftGameExpiresAtMs=fixtureUtc+90000,
  gameEncoding=936,draftRevision=string.rep('a',32),draftGbk=__RUSSIAN_HEX__}
local function reload() assert(loadfile(__BRIDGE__))() end
local function ticks() for i=1,10 do events.EVENT_SECOND_TIMER() end end
local function lastDraftLog()
  for i=#logs,1,-1 do if logs[i]:find('CBRETURN|DRAFT_',1,true) then return logs[i] end end
end
-- A closed native input must not consume or write a draft. Opening it through
-- the player's normal shortcut allows the SAME revision to fill and verify.
nativeOpen=false
reload();ticks();reload();ticks()
assert(fillCount==0 and draftSaved==nil and lastDraftLog()=='CBRETURN|DRAFT_WAITING|'..CBReturnData.draftRevision,'closed input was consumed, filled or falsely confirmed')
nativeOpen=true
for _,existing in ipairs({{'player-draft','player-draft'},{'model-only',''},{'','IME-only'},{'old model','new edit'},{' ',' '}}) do
  nativeModel,nativeText=existing[1],existing[2];events.EVENT_SECOND_TIMER()
  assert(fillCount==0 and sendCount==0 and draftSaved==nil and nativeModel==existing[1] and nativeText==existing[2],
    'occupied or unsynchronised player input was modified or consumed the pending draft')
end
nativeModel,nativeText='','';events.EVENT_SECOND_TIMER()
assert(fillCount==1 and lastDraftLog()=='CBRETURN|DRAFT_APPLIED|'..CBReturnData.draftRevision,'draft acknowledgement missing')
nativeModel,nativeText='player-edited-after-fill','player-edited-after-fill';ticks();reload();ticks()
assert(fillCount==1 and nativeText=='player-edited-after-fill' and nativeModel==nativeText,'draft overwrote player edits on timer/reload')
nativeModel,nativeText='',''
CBReturnData.draftRevision=string.rep('b',32);failFill=true;reload();ticks();reload()
assert(fillCount==2 and lastDraftLog()=='CBRETURN|DRAFT_FAILED|'..CBReturnData.draftRevision,'failed native input repeated or falsely acknowledged')
failFill=false;failSave=true;CBReturnData.draftRevision=string.rep('c',32);reload();ticks();reload()
assert(fillCount==2 and lastDraftLog()=='CBRETURN|DRAFT_FAILED|'..CBReturnData.draftRevision,'failed reservation filled native input')
failSave=false;ignoreSave=true;CBReturnData.draftRevision=string.rep('d',32);reload();ticks()
assert(fillCount==2 and lastDraftLog()=='CBRETURN|DRAFT_FAILED|'..CBReturnData.draftRevision,'unpersisted reservation filled native input')
ignoreSave=false;failRead=true;CBReturnData.draftRevision=string.rep('e',32);reload();ticks()
assert(fillCount==2 and lastDraftLog()=='CBRETURN|DRAFT_FAILED|'..CBReturnData.draftRevision,'unreadable reservation filled native input')
failRead=false
local invalid={'','0','GG','A8','A87F','0080','0A','2F71756974','20202F71756974'}
for index,value in ipairs(invalid) do
  CBReturnData.draftRevision=string.format('%032x',index)
  CBReturnData.draftGbk=value;reload();ticks()
  assert(fillCount==2 and lastDraftLog()=='CBRETURN|DRAFT_FAILED|'..CBReturnData.draftRevision,'invalid draft accepted')
end
CBReturnData.draftRevision='9007199254740993';CBReturnData.draftGbk=__RUSSIAN_HEX__;reload()
assert(fillCount==2,'legacy imprecise numeric draft ID accepted')
CBReturnData.draftRevision=string.rep('f',32);CBReturnData.draftGbk=__RUSSIAN_HEX__;reload()
assert(fillCount==3 and sendCount==0,'new valid draft did not fill exactly once without sending')
-- Explicit native failure return and WString conversion failure never produce
-- a success acknowledgement, and both consumed IDs survive a reload.
nativeModel,nativeText='',''
CBReturnData.draftRevision=string.rep('1',32);returnFalse=true;reload();ticks();reload()
assert(fillCount==4 and lastDraftLog()=='CBRETURN|DRAFT_FAILED|'..CBReturnData.draftRevision,'explicit native failure return acknowledged as success or retried')
returnFalse=false
local nativeFill=mission.SetChatInputText
mission.SetChatInputText=nil;CBReturnData.draftRevision=string.rep('2',32);reload();ticks()
assert(fillCount==4 and lastDraftLog()=='CBRETURN|DRAFT_FAILED|'..CBReturnData.draftRevision,'missing native input API acknowledged as success')
mission.SetChatInputText=nativeFill
for index,encoding in ipairs({65001,1251,'936',false}) do
  CBReturnData.draftRevision=string.rep(tostring(index+2),32)
  CBReturnData.gameEncoding=encoding;reload();ticks()
  assert(fillCount==4 and lastDraftLog()=='CBRETURN|DRAFT_FAILED|'..CBReturnData.draftRevision,'wrong game encoding filled native input')
end
CBReturnData.draftRevision=string.rep('7',32);CBReturnData.gameEncoding=nil;reload()
assert(fillCount==4 and lastDraftLog()=='CBRETURN|DRAFT_FAILED|'..CBReturnData.draftRevision,'missing game encoding filled native input')
CBReturnData.gameEncoding=936
local convert=userMods.ToWString
userMods.ToWString=function(value) if value==expectedDraft then error('WString conversion failed') end;return value end
CBReturnData.draftRevision=string.rep('8',32);reload();ticks();reload()
assert(fillCount==4 and lastDraftLog()=='CBRETURN|DRAFT_FAILED|'..CBReturnData.draftRevision,'conversion failure acknowledged as success')
userMods.ToWString=convert
-- Returning nil from the setter is normal, including a silent no-op. Both
-- the native model and VISIBLE edit control must contain the expected text.
nativeModel='';nativeText='';silentFill=true
CBReturnData.draftRevision=string.rep('9',32);reload();ticks();reload();ticks()
assert(fillCount==5 and lastDraftLog()=='CBRETURN|DRAFT_FAILED|'..CBReturnData.draftRevision,'silent no-op acknowledged or retried')
silentFill=false;staleWidget=true;nativeModel='';nativeText=''
CBReturnData.draftRevision=string.rep('0',32);reload();ticks();reload()
assert(fillCount==6 and lastDraftLog()=='CBRETURN|DRAFT_FAILED|'..CBReturnData.draftRevision,'model-only write acknowledged as visible fill')
staleWidget=false;deferredWidget=true;nativeModel='';nativeText=''
CBReturnData.draftRevision=string.rep('ab',16);reload()
assert(fillCount==7 and lastDraftLog()~='CBRETURN|DRAFT_APPLIED|'..CBReturnData.draftRevision,'asynchronous native sync confirmed before visible text')
nativeText=expectedDraft;events.EVENT_SECOND_TIMER();ticks();reload()
assert(fillCount==7 and lastDraftLog()=='CBRETURN|DRAFT_APPLIED|'..CBReturnData.draftRevision,'native frame synchronization was lost or setter repeated')
deferredWidget=false;nativeProtected=true
CBReturnData.draftRevision=string.rep('cd',16);reload();ticks()
assert(fillCount==7 and lastDraftLog()=='CBRETURN|DRAFT_WAITING|'..CBReturnData.draftRevision,'protected form filled or falsely confirmed')
nativeModel,nativeText='','';nativeProtected=false;events.EVENT_SECOND_TIMER();ticks();reload()
assert(fillCount==8 and sendCount==0 and lastDraftLog()=='CBRETURN|DRAFT_APPLIED|'..CBReturnData.draftRevision,'unprotected native input could not finish pending draft')

-- Modern drafts have fixed deadlines in distinct clock domains. A closed
-- editor or reloaded VM must not start another allowance from first sight.
do
  local systemTime,gameClock=os.time,common.GetLocalDateTimeMs
  local utc=1800000000000;local game=utc+8*3600000;local nowUtc,nowGame=utc,game
  os.time=function() return math.floor(nowUtc/1000) end
  common.GetLocalDateTimeMs=function() return nowGame end
  CBReturnData.capture=true;CBReturnData.gameClockConfirmed=true
  local function offer(id,remaining)
    nativeModel,nativeText='',''
    CBReturnData.draftRevision=string.rep(id,32);CBReturnData.publishedAtMs=utc
    CBReturnData.gamePublishedAtMs=game;CBReturnData.draftExpiresAtMs=utc+remaining
    CBReturnData.draftGameExpiresAtMs=game+remaining
  end
  local before=fillCount
  nativeOpen=false;offer('a',90000);reload();assert(lastDraftLog()=='CBRETURN|DRAFT_WAITING|'..CBReturnData.draftRevision)
  nowGame=game+90000;nativeOpen=true;reload();assert(fillCount==before and lastDraftLog()=='CBRETURN|DRAFT_FAILED|'..CBReturnData.draftRevision)
  nowGame=game;reload();assert(fillCount==before,'clock rollback revived an expired reserved draft')
  offer('b',90000);nowUtc=utc+90000;reload();assert(fillCount==before and lastDraftLog()=='CBRETURN|DRAFT_FAILED|'..CBReturnData.draftRevision,'expired UTC draft filled through a fresh game clock')
  offer('c',90000);nowUtc=utc;reload();assert(fillCount==before+1,'fresh UTC/game draft rejected at +8h game clock')
  offer('d',90000);os.time=nil;CBReturnData.draftGameExpiresAtMs=0;CBReturnData.gameClockConfirmed=false
  reload();assert(fillCount==before+1 and lastDraftLog()=='CBRETURN|DRAFT_WAITING|'..CBReturnData.draftRevision,'missing UTC and unconfirmed game time invented a new draft lease')
  CBReturnData.gameClockConfirmed=true;CBReturnData.draftGameExpiresAtMs=game+90000
  reload();assert(fillCount==before+2,'same waiting draft did not fill once a trustworthy clock arrived')
  offer('e',90000);CBReturnData.draftGameExpiresAtMs=nil;reload();assert(fillCount==before+2 and lastDraftLog()=='CBRETURN|DRAFT_FAILED|'..CBReturnData.draftRevision,'partial modern deadline downgraded to legacy')
  CBReturnData.draftExpiresAtMs=nil;CBReturnData.publicationSession=string.rep('f',32);CBReturnData.publicationSequence=1
  CBReturnData.draftRevision=string.rep('ab',16);reload();assert(fillCount==before+2 and lastDraftLog()=='CBRETURN|DRAFT_FAILED|'..CBReturnData.draftRevision,'ordered publisher stripped both deadlines and revived a modern draft')
  CBReturnData.publicationSession=nil;CBReturnData.publicationSequence=nil
  nativeModel,nativeText='','';CBReturnData.draftRevision=string.rep('ef',16);reload();ticks();reload()
  assert(fillCount==before+2 and sendCount==0 and nativeText=='' and nativeModel=='' and draftSaved.revision==CBReturnData.draftRevision
    and lastDraftLog()=='CBRETURN|DRAFT_FAILED|'..CBReturnData.draftRevision,'undated legacy Initial auto-filled after upgrade or lost its explicit failure')
  -- A synchronous game callback may introduce new typing during durable ID
  -- reservation or the native model setter. Never copy over the new edit.
  local save=userMods.SetGlobalConfigSection
  offer('f',90000);userMods.SetGlobalConfigSection=function(key,value)
    save(key,value);if key=='LB_Allods_ChatBridgeDraft' then nativeModel,nativeText='typed during save','typed during save' end
  end
  reload();userMods.SetGlobalConfigSection=save
  assert(fillCount==before+2 and nativeModel=='typed during save' and nativeText==nativeModel and lastDraftLog()=='CBRETURN|DRAFT_FAILED|'..CBReturnData.draftRevision,'reservation race overwrote a new edit')
  local setter=mission.SetChatInputText
  offer('1',90000);mission.SetChatInputText=function(value,cursor) setter(value,cursor);nativeText='typed during callback' end
  reload();mission.SetChatInputText=setter
  assert(fillCount==before+3 and nativeText=='typed during callback' and sendCount==0 and lastDraftLog()=='CBRETURN|DRAFT_FAILED|'..CBReturnData.draftRevision,'model setter callback overwrote new widget input')
  os.time=systemTime;common.GetLocalDateTimeMs=gameClock
  CBReturnData.draftExpiresAtMs=nil;CBReturnData.draftGameExpiresAtMs=nil;CBReturnData.gameClockConfirmed=nil;CBReturnData.gamePublishedAtMs=nil
end
-- Object text remains data even when its name resembles markup. Long labels
-- retain their distinct colors across physical rows and pagination. The
-- reader inserts a neutral separator between adjacent object labels, so
-- compare colored label content separately from that UI-only gap.
CBReturnData.draftRevision=nil;CBReturnData.draftGbk=nil
CBReturnData.rowOrder='oldest-first'
CBReturnData.highlightRevision=1
-- These static queue assertions represent a fresh, enabled assistant. The
-- independent display status fixture covers stale and unconnected snapshots.
common.GetLocalDateTimeMs=function() return 1796083200000 end
CBReturnData.capture=true;CBReturnData.assistantConnected=true;CBReturnData.publishedAtMs=1796083200000
CBReturnData.queueState='processing';CBReturnData.queueCount=2;CBReturnData.queueCapacity=200;CBReturnData.oldestWaitSeconds=17
CBReturnData.settings={highlightEnabled=true,highlightKeywordsGbk=__HIGHLIGHTS_HEX__,highlightColor='cyan'}
CBReturnData.rows={{id='linked',channel=77,who='',orig=__ORIGINAL_HEX__,zh=__LINKED_WITH_KEYWORDS_HEX__,objects=__ORIGINAL_OBJECTS__,translatedObjects=__TRANSLATED_OBJECTS__}}
reload()
local colored,originalColored,originalRendered={}, {}, {}
local seenItem,seenMedal,seenOriginalItem,seenOriginalMedal=false,false,false,false
local seenTranslationHighlight,seenOriginalHighlight=false,false
local translationHighlightCount,originalHighlightCount=0,0
-- The final continuous-scroll viewport can overlap the preceding one. Visit
-- every physical row once by its page start and slot, while proving that no
-- middle row is skipped and repeated visible rows retain exactly the same data.
local function forEachHistoryLine(visit)
  local reachedTop=false
  for attempt=1,100 do
    local before=mainForm.children.Page.values.value
    scrollPage(-1)
    if before==mainForm.children.Page.values.value then reachedTop=true;break end
  end
  assert(reachedTop,'colored history never reached its first row')
  local seen,total={},nil
  for attempt=1,100 do
    local caption=mainForm.children.Page.values.value or ''
    local start,reportedTotal=caption:match('(%d+)%s*/%s*(%d+)')
    start,reportedTotal=tonumber(start) or 1,tonumber(reportedTotal)
    local count=0
    for slot=1,12 do
      local line=mainForm.children['Line'..slot]
      if line.visible then
        local signature={line.format or ''}
        for key in (line.format or ''):gmatch("<r name='([^']+)' parsing='no'/>") do
          local value=line.values[key]
          assert(type(value)=='string','active colored row is missing its literal value')
          assert(not value:find('[\r\n]'),'colored body still depends on an internal replacement newline')
          local at=1
          while at<=#value do
            local lead=value:byte(at)
            if lead>=129 and lead<=254 then
              local trail=value:byte(at+1)
              assert(trail and trail>=64 and trail<=254 and trail~=127,'colored row splits a CP936 character')
              at=at+2
            else assert(lead<128,'invalid CP936 colored row byte');at=at+1 end
          end
          signature[#signature+1]=#value..':'..value
        end
        local rowIndex=start+count;count=count+1
        local current=table.concat(signature,'|')
        if seen[rowIndex] then assert(seen[rowIndex]==current,'overlapping history pages changed a colored row')
        else seen[rowIndex]=current;visit(line) end
      end
    end
    assert(count>0,'colored history has no visible physical rows')
    reportedTotal=reportedTotal or count
    assert(not total or total==reportedTotal,'colored history size changed while paging');total=reportedTotal
    assert(start+count-1<=total,'colored viewport escaped its history range')
    scrollPage(1)
    if caption==mainForm.children.Page.values.value then
      assert(start+count-1==total,'colored history stopped before the last row')
      for rowIndex=1,total do assert(seen[rowIndex],'colored history skipped physical row '..rowIndex) end
      return
    end
  end
  error('colored history pagination did not terminate')
end
local function collectLine(line)
  assert(not line.format:find('<rs>danger</rs>',1,true),'object label inserted as markup')
  for color,index in line.format:gmatch("<span color='([^']+)'><r name='part(%d+)' parsing='no'/></span>") do
    local value=line.values['part'..index]
    assert(value,'valued object fragment missing')
    if color=='0xFF00E526' or color=='0xFFFFD778' then colored[#colored+1]=value end
    seenItem=seenItem or color=='0xFF00E526';seenMedal=seenMedal or color=='0xFFFFD778'
    if color=='0xFF56D5E4' then
      assert(value:lower()~='xlfm' and not value:find(__ITEM_LABEL__,1,true),'keyword color overrode object quality color or matched an abbreviation substring')
      assert(value:lower()=='lfm' or value:lower()=='wtb' or value==__COIN__,'unexpected translation keyword highlight')
      seenTranslationHighlight=seenTranslationHighlight or value:lower()=='lfm' or value:lower()=='wtb' or value==__COIN__
      translationHighlightCount=translationHighlightCount+1
    end
  end
  for color,index in line.format:gmatch("<span color='([^']+)'><r name='originalPart(%d+)' parsing='no'/></span>") do
    local value=line.values['originalPart'..index]
    assert(value,'valued original fragment missing')
    if color=='0xFF00E526' or color=='0xFFFFD778' then originalColored[#originalColored+1]=value end
    seenOriginalItem=seenOriginalItem or color=='0xFF00E526';seenOriginalMedal=seenOriginalMedal or color=='0xFFFFD778'
    if color=='0xFF56D5E4' then
      assert(value:lower()=='lfm' or value:lower()=='wtb' or value==__COIN__,'unexpected original keyword highlight')
      seenOriginalHighlight=seenOriginalHighlight or value:lower()=='lfm' or value:lower()=='wtb' or value==__COIN__;originalHighlightCount=originalHighlightCount+1
    end
  end
  for name in line.format:gmatch("<r name='(original[^']*)' parsing='no'/>") do
    local value=line.values[name]
    assert(value~=nil,'original value missing')
    originalRendered[#originalRendered+1]=value
  end
end
local function statusContains(expected)
  local function visibleStatus()
    local values={}
    for index=0,8 do
      local name=index==0 and 'Status' or ('Status'..index)
      local item=mainForm.children[name]
      if item and item:IsVisibleEx() then
        local value=item.values.value
        if type(value)=='string' then values[#values+1]=value end
      end
    end
    return table.concat(values,' | ')
  end
  local text=visibleStatus()
  if text:find(expected,1,true) then return end
  -- Tight chat layout moves verbose queue details behind the persistent
  -- status button; inspect the real visible detail card instead of hidden
  -- legacy Status labels.
  local status=mainForm.children.ReaderStatus
  assert(status and status:IsVisibleEx(),'queue status has no visible summary action')
  reactions.button_click{widget=status}
  local hint=mainForm.children.ReaderHint
  local detail=hint and hint.values.value
  local ok=type(detail)=='string' and detail:find(expected,1,true)~=nil
  if mainForm.children.ReaderClose and mainForm.children.ReaderClose:IsVisibleEx() then
    reactions.button_click{widget=mainForm.children.ReaderClose}
  end
  assert(ok,'queue state was not rendered in the status detail card')
end
statusContains(__QUEUE_PROCESSING__);statusContains(__QUEUE_PENDING__)
forEachHistoryLine(collectLine)
assert(seenItem and seenMedal,'items/achievements did not receive independent colors')
assert(seenOriginalItem and seenOriginalMedal,'original item/achievement labels did not receive object quality colors')
assert(seenTranslationHighlight and seenOriginalHighlight,'user keywords were not highlighted in both translation and original')
assert(translationHighlightCount==3 and originalHighlightCount==3,'ASCII abbreviation matching or CP936 keyword boundaries failed')
assert(table.concat(colored):gsub('\n','')==__LINKED__,'long safe object labels lost text or color at pagination boundary')
assert(table.concat(originalColored):gsub('\n',''):gsub(__OBJECT_GAP__,'')==__LINKED__,'original object labels lost object quality colors at pagination boundary')
local renderedOriginal=' ('..__ORIGINAL__..')'
renderedOriginal=renderedOriginal:gsub('(%])(%[)','%1 %2')
assert(table.concat(originalRendered):gsub('\n','')==renderedOriginal,'original parentheses or text were not preserved')
assert(sendCount==0,'draft test sent player chat')
local function keywordSignatures()
  local translated,original={},{}
  forEachHistoryLine(function(line)
    for index in line.format:gmatch("<span color='0xFF56D5E4'><r name='part(%d+)' parsing='no'/></span>") do
      translated[#translated+1]=line.values['part'..index]:lower()
    end
    for index in line.format:gmatch("<span color='0xFF56D5E4'><r name='originalPart(%d+)' parsing='no'/></span>") do
      original[#original+1]=line.values['originalPart'..index]:lower()
    end
  end)
  return table.concat(translated,'|'),table.concat(original,'|')
end
local highlightedRows=CBReturnData.rows
-- ASCII substrings inside longer words, underscores or numbers must not
-- highlight. The GBK character ending in byte 0x4C followed by "FM" creates
-- literal LFM bytes at a non-character boundary and must also remain plain.
CBReturnData.rows={{id='keyword-boundaries',channel=77,who='',orig='',zh=__KEYWORD_BOUNDARIES_HEX__}}
reload()
local boundaryTranslation,boundaryOriginal=keywordSignatures()
assert(boundaryTranslation=='lfm|wtb|'..__COIN__ and boundaryOriginal=='',
  'ASCII word boundaries or a CP936 trail byte produced a false keyword highlight')
CBReturnData.rows={{id='nickname-keyword',channel=77,who='575442',orig='',zh='68656C6C6F'}}
reload()
local nicknameValues={}
for _,value in pairs(mainForm.children.Line1.values) do if type(value)=='string' then nicknameValues[#nicknameValues+1]=value end end
assert(table.concat(nicknameValues):find('WTB',1,true),'player nickname disappeared from the translation row')
assert(not mainForm.children.Line1.format:find('0xFF56D5E4',1,true),'keyword highlight leaked into player nickname')
CBReturnData.rows=highlightedRows
CBReturnData.queueState='waiting';reload();statusContains(__QUEUE_WAITING__)
local reloadedTranslation,reloadedOriginal=keywordSignatures()
assert(reloadedTranslation=='lfm|'..__COIN__..'|wtb' and reloadedOriginal=='lfm|wtb|'..__COIN__,
  'highlight colors or keyword boundaries changed across physical rows after a managed-addon reload')
CBReturnData.queueState='paused';reload();statusContains(__QUEUE_PAUSED__)
CBReturnData.queueState='idle';CBReturnData.queueCount=0;CBReturnData.oldestWaitSeconds=0;reload();statusContains(__QUEUE_IDLE__)
-- Newly generated theme panels are optional for old installs, but when present
-- the selected reader/card change together and all other panels stay hidden.
for _,name in ipairs({'WarmReaderPanel','IceReaderPanel','WarmSettingsPanel','IceSettingsPanel'}) do
  if not mainForm.children[name] then mainForm.children[name]=widget(name) end
end
reload()
local function click(name) reactions.button_click{widget=mainForm.children[name]} end
click('Settings');click('ThemeSelect');click('ThemeWarm')
local w=mainForm.children
assert(w.WarmReaderPanel.visible and not w.ReaderPanel.visible and not w.IceReaderPanel.visible,'warm theme did not switch reader background')
assert(w.WarmSettingsPanel.visible and not w.SettingsPanel.visible and not w.IceSettingsPanel.visible,'warm theme did not switch settings background')
click('ThemeSelect');click('ThemeIce')
assert(w.IceReaderPanel.visible and not w.ReaderPanel.visible and not w.WarmReaderPanel.visible,'ice theme did not switch reader background')
assert(w.IceSettingsPanel.visible and not w.SettingsPanel.visible and not w.WarmSettingsPanel.visible,'ice theme did not switch settings background')
assert(w.WarmReaderPanel.placement.sizeX==w.IceReaderPanel.placement.sizeX and w.ReaderPanel.placement.sizeY==w.IceReaderPanel.placement.sizeY,'theme backgrounds differ in placement')
click('Settings')
assert(not w.SettingsPanel.visible and not w.WarmSettingsPanel.visible and not w.IceSettingsPanel.visible,'closing settings left a theme card visible')
click('Settings');click('ThemeSelect');click('ThemeNative')
assert(w.ReaderPanel.visible and not w.WarmReaderPanel.visible and not w.IceReaderPanel.visible and w.SettingsPanel.visible,'native theme backgrounds failed to restore')

print('PASS: native input hidden/protected wait without consuming, delayed frame sync, model AND visible text confirmation, silent no-op/model-only failure, strict CP936, GUID IDs, durable single write across timer/reload, config failures, no sending; queue states, persistent literal keyword highlights, original/object quality coloring and parentheses, safe object values and theme backgrounds')
'''


def main():
    subprocess.run([str(HERE / 'ChatBridgeReturn.TestHost.exe'), '--draft-tests'],
                   check=True, timeout=30)
    russian = 'Привет, собираем группу на приключение! Ёжик'
    assert russian.encode('gbk').decode('gbk') == russian
    assert russian.encode('gbk') != russian.encode('cp1251')
    item = '【物品：' + '神秘长剑' * 40 + '<rs>danger</rs>】'
    medal = '【成就：旅行者】'
    linked = item + medal
    visible_linked = '[' + item[4:-1] + ']' + '[' + medal[4:-1] + ']'
    def object_metadata(prefix):
        start = len(prefix.encode('gbk')) + 1
        item_size, medal_size = len(item.encode('gbk')), len(medal.encode('gbk'))
        return f'{start},{item_size},FF00E526;{start + item_size},{medal_size},FFFFD778'
    original = 'LFM ' + linked + ' WTB 金币'
    translated = 'lfm XLFM 金币 ' + linked + ' wTb'
    keyword_boundaries = 'XLFM LFMA _LFM LFM_ 1LFM LFM1 ' + bytes.fromhex('814C').decode('gbk') + 'FM LFM wTb 金币'
    with tempfile.TemporaryDirectory(prefix='cb-draft-') as directory:
        directory = Path(directory)
        addon = build_package.generate_addon(directory / 'Addon')
        prefix = test_display.HARNESS.split("CBReturnData={revision='fixture'", 1)[0]
        text = prefix + HARNESS
        values = {
            '__FORM__': fixture.widget_expression(addon / 'MainForm.(WidgetForm).xdb'),
            '__BRIDGE__': fixture.literal((addon / 'Bridge.lua').as_posix()),
            '__RUSSIAN__': fixture.lua_bytes(russian.encode('gbk')),
            '__RUSSIAN_HEX__': fixture.literal(russian.encode('gbk').hex().upper()),
            '__LINKED__': fixture.lua_bytes(visible_linked.encode('gbk')),
            '__LINKED_HEX__': fixture.literal(linked.encode('gbk').hex().upper()),
            '__ORIGINAL_HEX__': fixture.literal(original.encode('gbk').hex().upper()),
            '__LINKED_WITH_KEYWORDS_HEX__': fixture.literal(translated.encode('gbk').hex().upper()),
            '__HIGHLIGHTS_HEX__': fixture.literal('LFM\nWTB\n物品\n金币'.encode('gbk').hex().upper()),
            '__KEYWORD_BOUNDARIES_HEX__': fixture.literal(keyword_boundaries.encode('gbk').hex().upper()),
            '__ITEM_LABEL__': fixture.lua_bytes('物品'.encode('gbk')),
            '__COIN__': fixture.lua_bytes('金币'.encode('gbk')),
            '__QUEUE_PROCESSING__': fixture.lua_bytes('队列:处理中'.encode('gbk')),
            '__QUEUE_PENDING__': fixture.lua_bytes('待2条 最久17秒'.encode('gbk')),
            '__QUEUE_WAITING__': fixture.lua_bytes('队列:待处理'.encode('gbk')),
            '__QUEUE_PAUSED__': fixture.lua_bytes('队列:已暂停'.encode('gbk')),
            '__QUEUE_IDLE__': fixture.lua_bytes('队列:空闲'.encode('gbk')),
            '__ORIGINAL__': fixture.lua_bytes(('LFM ' + visible_linked + ' WTB 金币').encode('gbk')),
            '__ORIGINAL_OBJECTS__': fixture.literal(object_metadata('LFM ')),
            '__OBJECT_GAP__': fixture.lua_bytes(bytes.fromhex('A1A1')),
            '__TRANSLATED_OBJECTS__': fixture.literal(object_metadata('lfm XLFM 金币 ')),
        }
        for key, value in values.items():
            text = text.replace(key, value)
        path = directory / 'draft.lua'
        path.write_text(text, encoding='ascii')
        subprocess.run([str(fixture.COMPILER), str(path)], check=True)


if __name__ == '__main__':
    main()
