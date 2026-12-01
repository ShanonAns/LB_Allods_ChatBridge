-- Official addon APIs only. Display text arrives as hexadecimal CP936.
-- DND signatures and event payloads follow the game's ModdingDocuments.
local ADDON_VERSION="__ADDON_VERSION__"
local data = CBReturnData or {revision="empty",rows={},capture=false,auto=false,channelRevision=0,observedChannels={},hiddenChannels={}}
local function bytes(hex)
  if type(hex)~="string" or #hex>16000 or #hex%2~=0 or hex:find("[^%x]") then return "" end
  return (hex:gsub("%x%x",function(c) return string.char(tonumber(c,16)) end))
end
local function ws(s) return userMods.ToWString(s) end
-- Drafts use the same CP936 contract as reader text. GBK includes Cyrillic;
-- never interpret the same byte string using a guessed CP1251/UTF-8 fallback.
local function draftBytes(hex)
  if type(hex)~="string" or #hex==0 or #hex>10000 or #hex%2~=0 or hex:find("[^%x]") then return nil end
  local raw=(hex:gsub("%x%x",function(c) return string.char(tonumber(c,16)) end))
  if raw:find("[%z\1-\31\127]") or raw:match("^%s*/") then return nil end
  local index=1
  while index<=#raw do
    local lead=raw:byte(index)
    if lead>=128 then
      local trail=raw:byte(index+1)
      if lead<129 or lead>254 or not trail or trail<64 or trail>254 or trail==127 then return nil end
      index=index+2
    else index=index+1 end
  end
  return raw
end
local function log(s) pcall(function() common.LogInfo("common","CBRETURN|"..s) end) end
local function child(name) return mainForm:GetChildUnchecked(name,false) end
local CONFIG_SECTION="LB_Allods_ChatBridgeDisplay"
-- Twice the 80-row history window; IDs only, never private message text.
local MAX_CLEARED_IDS=160
local settings={fontSize=22,showOriginal=true,showNickname=true,showTimestamp=false,showChannel=true,theme="native",displayVersion=3,inlineVersion=1,clearedIds={},partX=0.02,partY=0.12,remoteRevision=0,highlightRevision=0,highlightEnabled=false,highlightKeywords={},highlightColor="gold",view="all",showRoutine=false,showCombat=false,viewVersion=1}
local readingViews={
  {key="all",button="ViewAll",title="D7DBBACF"},
  {key="players",button="ViewPlayers",title="CDE6BCD2"},
  {key="system",button="ViewSystem",title="CFB5CDB3"},
  {key="npc",button="ViewNpc",title="4E5043"},
  {key="combat",button="ViewCombat",title="D5BDB6B7"},
}
local readingButtons,readingKeys={},{}
for _,entry in ipairs(readingViews) do readingButtons[entry.button]=entry.key;readingKeys[entry.key]=true end
local function asciiFold(value)
  return (value:gsub("[A-Z]",function(letter) return string.char(letter:byte()+32) end))
end
local function decodeHighlightKeywords(hex)
  if type(hex)~="string" or #hex>2600 or #hex%2~=0 or hex:find("[^%x]") then return nil end
  local raw=bytes(hex)
  local result,seen={},{}
  for line in (raw.."\n"):gmatch("(.-)\n") do
    local value=line:gsub("^%s+",""):gsub("%s+$","")
    if value~="" then
      if #value>64 then return nil end
      local index=1
      while index<=#value do
        local byte=value:byte(index)
        if byte<32 or byte==127 then return nil end
        if byte>=128 then
          local trail=value:byte(index+1)
          if byte>254 or byte<129 or not trail or trail<64 or trail>254 or trail==127 then return nil end
          index=index+2
        else index=index+1 end
      end
      local folded=asciiFold(value)
      if not seen[folded] then
        result[#result+1]=value;seen[folded]=true
        if #result>20 then return nil end
      end
    end
  end
  return result
end
local DISPLAY_ROWS=12
local themeOrder={
  {key="native",prefix="",button="ThemeNative",title="D4ADB0E6D6F7CCE2",variant=0},
  {key="warm",prefix="Warm",button="ThemeWarm",title="C5AFBDF0D6F7CCE2",variant=1},
  {key="ice",prefix="Ice",button="ThemeIce",title="B1F9C0B6D6F7CCE2",variant=2},
  {key="forest",prefix="Forest",button="ThemeForest",title="C9ADC1D6C2CC",variant=3},
  {key="violet",prefix="Violet",button="ThemeViolet",title="D7CFC2DEC0BC",variant=4},
  {key="wine",prefix="Wine",button="ThemeWine",title="C4BAC9ABBEC6BAEC",variant=5},
  {key="graphite",prefix="Graphite",button="ThemeGraphite",title="CAAFC4ABBBD2",variant=6},
}
local themeButtons={}
for _,theme in ipairs(themeOrder) do themeButtons[theme.button]=theme.key end
local themeUi={
  native={accent="0xFFE6D3A0",muted="0xFFB7B2A8",original="0xFFAAA79F"},
  warm={accent="0xFFFFC766",muted="0xFFE7B979",original="0xFFC7A579",buttonText="0xFF241E19"},
  ice={accent="0xFF7DBDFF",muted="0xFFA9C8E9",original="0xFF9BB3D0",buttonText="0xFF131E2C"},
  forest={accent="0xFF85DCB4",muted="0xFFACC9BC",original="0xFF8EAD9E",text="0xFFE3F1E9",buttonText="0xFF10261F"},
  violet={accent="0xFFD0ADF2",muted="0xFFC4B5D3",original="0xFFAA98BE",text="0xFFF0E5FA",buttonText="0xFF21192C"},
  wine={accent="0xFFDEADBF",muted="0xFFD0B2BD",original="0xFFB89BA7",text="0xFFF6E7EE",buttonText="0xFF2A1D24"},
  graphite={accent="0xFFBCCDE3",muted="0xFFB3BDCA",original="0xFF95A3B5",text="0xFFEDF1F6",buttonText="0xFF181D25"},
}
local function uiColors() return themeUi[settings.theme] or themeUi.native end
local function number(value,fallback,low,high)
  value=tonumber(value)
  if not value or value~=value then return fallback end
  return math.max(low,math.min(high,value))
end
local function fontPreset(value,fallback)
  local font=number(value,fallback or 22,14,30)
  return math.max(14,math.min(30,math.floor(font/2+0.5)*2))
end
local function loadSettings(source)
  if type(source)~="table" then return end
  settings.fontSize=fontPreset(source.fontSize,settings.fontSize)
  if source.inlineVersion==1 and type(source.showOriginal)=="boolean" then settings.showOriginal=source.showOriginal end
  if type(source.showNickname)=="boolean" then settings.showNickname=source.showNickname end
  if type(source.showTimestamp)=="boolean" then settings.showTimestamp=source.showTimestamp end
  if type(source.showChannel)=="boolean" then settings.showChannel=source.showChannel end
  if type(source.theme)=="string" and themeUi[source.theme] then settings.theme=source.theme end
  if source.viewVersion==1 and readingKeys[source.view] then settings.view=source.view end
  if type(source.showRoutine)=="boolean" then settings.showRoutine=source.showRoutine end
  if type(source.showCombat)=="boolean" then settings.showCombat=source.showCombat end
  if type(source.clearedIds)=="table" then
    local seen={}
    settings.clearedIds={}
    for _,id in ipairs(source.clearedIds) do
      if type(id)=="string" and #id<=96 and id:match("^[%w_-]+$") and not seen[id] then
        seen[id]=true;settings.clearedIds[#settings.clearedIds+1]=id
        if #settings.clearedIds>=MAX_CLEARED_IDS then break end
      end
    end
  end
  -- Only persist the player's own frame size, never a temporary settings card
  -- expansion. Missing values retain the old automatic layout on upgrade.
  if type(source.windowWidth)=="number" and type(source.windowHeight)=="number"
    and source.windowWidth==source.windowWidth and source.windowHeight==source.windowHeight then
    settings.windowWidth=number(source.windowWidth,700,240,7680)
    settings.windowHeight=number(source.windowHeight,300,100,4320)
  end
  settings.partX=number(source.partX,settings.partX,0,1)
  settings.partY=number(source.partY,settings.partY,0,1)
  settings.remoteRevision=number(source.remoteRevision,settings.remoteRevision,0,9999999999999)
  settings.highlightRevision=number(source.highlightRevision,settings.highlightRevision,0,9999999999999)
  local savedKeywords=decodeHighlightKeywords(source.highlightKeywordsGbk)
  if savedKeywords then settings.highlightKeywords=savedKeywords;settings.highlightKeywordsGbk=source.highlightKeywordsGbk end
  if type(source.highlightEnabled)=="boolean" then settings.highlightEnabled=source.highlightEnabled end
  if source.highlightColor=="gold" or source.highlightColor=="cyan" or source.highlightColor=="pink" or source.highlightColor=="green" then settings.highlightColor=source.highlightColor end
end
loadSettings(data.settings)
-- Only UI state is kept in memory. Config stores a 128-bit request counter,
-- language and IDs, never the source text. The EXE echoes composeInputGbk for
-- restoring a submitted draft even when a reload creates a fresh Lua VM.
local COMPOSE_SECTION="LB_Allods_ChatBridgeCompose"
local previousMemory=type(_G)=="table" and rawget(_G,"CBReturnComposeMemory")
local memory=type(previousMemory)=="table" and previousMemory or {}
local declareGlobal=type(_G)=="table" and rawget(_G,"Global")
if type(declareGlobal)=="function" then pcall(declareGlobal,"CBReturnComposeMemory",memory) end
local function composeId(value)
  return type(value)=="string" and #value==32 and not value:find("[^%x]")
end
local compose={open=false,language="ru",counter={0,0,0,0},pendingId=nil,lastId=nil,cancelledId=nil,state=nil,elapsed=0}
local composeConfigOk,composeSaved=pcall(userMods.GetGlobalConfigSection,COMPOSE_SECTION)
if composeConfigOk and type(composeSaved)=="table" then
  compose.open=composeSaved.open==true
  if composeSaved.language=="en" then compose.language="en" end
  compose.elapsed=math.floor(number(composeSaved.elapsed,0,0,360))
  if type(composeSaved.counter)=="table" then
    for index=1,4 do
      local value=composeSaved.counter[index]
      if type(value)~="number" or value~=value or value%1~=0 or value<0 or value>4294967295 then composeConfigOk=false;break end
      compose.counter[index]=value
    end
  elseif composeSaved.counter~=nil then composeConfigOk=false end
  for _,name in ipairs({"pendingId","lastId","cancelledId"}) do
    if composeId(composeSaved[name]) then compose[name]=composeSaved[name] end
  end
end
local function saveCompose()
  if not composeConfigOk then return false end
  local record={open=compose.open,language=compose.language,elapsed=compose.elapsed,counter={unpack(compose.counter)},pendingId=compose.pendingId,lastId=compose.lastId,cancelledId=compose.cancelledId}
  local ok,result=pcall(userMods.SetGlobalConfigSection,COMPOSE_SECTION,record)
  local verifyOk,verified=pcall(userMods.GetGlobalConfigSection,COMPOSE_SECTION)
  if not ok or result==false or not verifyOk or type(verified)~="table" or type(verified.counter)~="table" then return false end
  for index=1,4 do if verified.counter[index]~=record.counter[index] then return false end end
  return verified.pendingId==record.pendingId and verified.lastId==record.lastId and verified.cancelledId==record.cancelledId
end
local function reserveComposeId()
  if not composeConfigOk then return nil end
  local nextCounter={unpack(compose.counter)}
  local index=4
  while index>0 and nextCounter[index]==4294967295 do nextCounter[index]=0;index=index-1 end
  if index==0 then return nil end
  nextCounter[index]=nextCounter[index]+1
  compose.counter=nextCounter
  local id=string.format("%08x%08x%08x%08x",unpack(nextCounter))
  compose.pendingId=id;compose.lastId=id
  if not saveCompose() then compose.pendingId=nil;return nil end
  return id
end
local composeStates={queued=true,processing=true,ready=true,complete=true,failed=true,cancelled=true}
if compose.pendingId then compose.state="queued" end
if composeId(data.composeRequestId) and data.composeRequestId==compose.lastId and composeStates[data.composeState] then
  compose.state=data.composeRequestId==compose.cancelledId and "cancelled" or data.composeState
  if memory.text==nil and type(data.composeInputGbk)=="string" then
    local restored=draftBytes(data.composeInputGbk)
    if restored and #restored<=3000 then memory.text=restored end
  end
  if compose.state=="complete" or compose.state=="failed" or compose.state=="cancelled" then compose.pendingId=nil;compose.elapsed=0;saveCompose() end
end
if compose.pendingId and not data.capture then
  compose.cancelledId=compose.pendingId;compose.pendingId=nil;compose.state="cancelled";compose.elapsed=0;saveCompose()
end
local composeInputReady=false
local function readComposeInput()
  local w=child("ComposeInput")
  if not w then return nil end
  -- GetText returns WString. FromWString is the same CP936 conversion contract
  -- as chat capture; do not reinterpret the resulting bytes as UTF-8/CP1251.
  local ok,value=pcall(function() return userMods.FromWString(w:GetText()) end)
  if not ok or type(value)~="string" then return nil end
  return value
end
local function validComposeInput(value)
  if type(value)~="string" or #value==0 or #value>3000 or value:find("[%z\1-\31\127]") then return false end
  local significant=value:gsub(string.char(161,161)," ")
  if significant:match("^%s*$") or significant:match("^%s*/") then return false end
  local at,count=1,0
  while at<=#value do
    local lead=value:byte(at)
    if lead>=128 then
      local trail=value:byte(at+1)
      if lead<129 or lead>254 or not trail or trail<64 or trail>254 or trail==127 then return false end
      at=at+2
    else at=at+1 end
    count=count+1
  end
  return count<=1500
end
local function statusBytes(hex)
  local value=bytes(hex)
  if #value==0 or #value>500 or value:find("[%z\1-\31\127]") then return nil end
  local at=1
  while at<=#value do
    local lead=value:byte(at)
    if lead>=128 then
      local trail=value:byte(at+1)
      if lead<129 or lead>254 or not trail or trail<64 or trail>254 or trail==127 then return nil end
      at=at+2
    else at=at+1 end
  end
  return value
end
local function composeMessage()
  local states={
    queued="D2D1CCE1BDBBA3ACB5C8B4FDB7ADD2EB",
    processing="D5FDD4DAB7ADD2EBA3ACBFC9C8A1CFFBB5C8B4FD",
    ready="D2EBCEC4BECDD0F7A3ACB4F2BFAAD3CECFB7C1C4CCECC0B8BAF3D7D4B6AFCCEEC8EB",
    complete="D2D1CCEEC8EBA3ACC7EBCAD6B6AFB7A2CBCD",
    failed="B7ADD2EBCAA7B0DCA3ACC7EBD6D8CAD4",
    cancelled="D2D1C8A1CFFBB5C8B4FD",
    timeout="B5C8B4FDB3ACCAB1A3ACC7EBC8A1CFFBBAF3D6D8CAD4",
    invalid="C7EBCAE4C8EBD3D0D0A7D6D0CEC4A3ACD7EEB6E0203135303020D7D6",
    inactive="C7EBCFC8D4DA2045584520B5E3BBF7BFAACABCB7ADD2EB",
    unavailable="CAE4C8EBBFF2D4DDB2BBBFC9D3C3",
    savefailed="C7EBC7F3B1A3B4E6CAA7B0DCA3ACCEB4CCE1BDBB",
    enter="C7EBB5E3BBF7A1B0B7ADD2EBB2A2CCEEC8EBA1B1",
  }
  local message=bytes(states[compose.state] or "CAE4C8EBD6D0CEC4A3ACD1A1D4F1D3EFD1D4BAF3B7ADD2EB")
  if data.composeRequestId==compose.lastId and data.composeState==compose.state and composeStates[compose.state] and type(data.composeMessageGbk)=="string" then
    local supplied=statusBytes(data.composeMessageGbk)
    if supplied then message=supplied end
  end
  return message
end
-- Fit plain CP936 status text to its own full-width row. Explicit character
-- boundaries keep service explanations readable without splitting a DBCS byte
-- or relying on a two-line side label to guess the client's wrapping.
local function composeTextLines(value,width,fontSize)
  local columns=math.max(8,math.floor(width/fontSize)-2)
  local lines,current,count={}, {},0
  local at=1
  while at<=#value do
    local byte=value:byte(at)
    local length=byte>=129 and byte<=254 and at<#value and 2 or 1
    if count==columns then lines[#lines+1]=table.concat(current);current={};count=0 end
    current[#current+1]=value:sub(at,at+length-1);count=count+1;at=at+length
  end
  if #current>0 or #lines==0 then lines[#lines+1]=table.concat(current) end
  return table.concat(lines,"\n"),#lines
end
local DRAFT_SECTION="LB_Allods_ChatBridgeDraft"
local draftSeen=nil
local draftConfigOk,savedDraft=pcall(userMods.GetGlobalConfigSection,DRAFT_SECTION)
if draftConfigOk and type(savedDraft)=="table" then draftSeen=savedDraft.revision end
local draftAttempt,draftWaiting=nil,nil
local function nativeChatInput()
  -- Read the native control only. Show/SetFocus would not activate the game's
  -- chatInput object; SCRIPT_START_CHATTING is a toggle that can SEND on close.
  local ok,input=pcall(function()
    local form=common.GetAddonMainForm("ChatInput")
    if not form then return nil end
    local panel=form:GetChildUnchecked("ChatInput",true)
    local field=panel and panel:GetChildUnchecked("Field",false)
    local edit=field and field:GetChildUnchecked("Input",false)
    if edit and edit:IsVisibleEx() then return edit end
  end)
  return ok and input or nil
end
local function verifyDraft()
  local attempt=draftAttempt
  if not attempt then return end
  local ok,matched=pcall(function()
    local edit=nativeChatInput()
    local input=mission.GetChatInput()
    return edit~=nil and type(input)=="table" and input.text==attempt.text and edit:GetText()==attempt.text
  end)
  if ok and matched then
    draftAttempt=nil;log("DRAFT_APPLIED|"..attempt.revision)
  elseif attempt.elapsed>=3 then
    draftAttempt=nil;log("DRAFT_FAILED|"..attempt.revision)
  end
end
local function applyDraft()
  if draftAttempt then
    draftAttempt.elapsed=draftAttempt.elapsed+1;verifyDraft();return
  end
  local revision=data.draftRevision
  if type(revision)~="string" or #revision~=32 or revision:find("[^%x]") or revision==draftSeen then return end
  if data.composeDraftRevision==revision and composeId(data.composeRequestId) and data.composeRequestId==compose.cancelledId then
    -- Consume a cancelled result too, so starting a later request cannot make
    -- this older draft eligible again after the next VM reload.
    draftSeen=revision
    if draftConfigOk then pcall(userMods.SetGlobalConfigSection,DRAFT_SECTION,{revision=revision}) end
    log("DRAFT_FAILED|"..revision);return
  end
  local raw=draftBytes(data.draftGbk)
  if data.gameEncoding~=936 or not draftConfigOk or not raw or type(mission)~="table" or type(mission.SetChatInputText)~="function" or type(mission.GetChatInput)~="function" then draftSeen=revision;log("DRAFT_FAILED|"..revision);return end
  -- The native UpdateStyle copies model text only while its chat input is
  -- active. Wait for the player's normal chat shortcut before changing it.
  -- Hidden/protected forms must never be mistaken for a successful fill.
  local edit=nativeChatInput()
  if not edit then
    if draftWaiting~=revision then draftWaiting=revision;log("DRAFT_WAITING|"..revision) end
    return
  end
  -- Consume before the ONE write. Verification may span a few native frames,
  -- but neither a timer nor VM reload is allowed to overwrite player edits.
  draftSeen=revision
  -- Reserve the ID durably before filling: even a reload after an exception
  -- must not apply this draft twice. Verify the saved ID through the public API.
  local saveOk,saveResult=pcall(userMods.SetGlobalConfigSection,DRAFT_SECTION,{revision=revision})
  local verifyOk,verified=pcall(userMods.GetGlobalConfigSection,DRAFT_SECTION)
  if not saveOk or saveResult==false or not verifyOk or type(verified)~="table" or verified.revision~=revision then log("DRAFT_FAILED|"..revision);return end
  local ok,result=pcall(function()
    local text=ws(raw)
    draftAttempt={revision=revision,text=text,elapsed=0}
    if mission.SetChatInputText(text,0)==false then return false end
    -- Sync the already-active native edit as well: a model-only change need
    -- not emit an UpdateStyle event for ordinary prefix-free text. SetText
    -- follows its normal chat_input_changed/ApplyInput path, never Enter.
    edit:SetText(text)
    return true
  end)
  if not ok or result==false then draftAttempt=nil;log("DRAFT_FAILED|"..revision);return end
  verifyDraft()
end
local settingsMigrated=false
local readOk,saved=pcall(userMods.GetGlobalConfigSection,CONFIG_SECTION)
if readOk and type(saved)=="table" then
  loadSettings(saved);settingsMigrated=saved.displayVersion~=3 or saved.inlineVersion~=1 or saved.showNickname==nil or saved.showTimestamp==nil or saved.showChannel==nil or saved.theme==nil or saved.viewVersion~=1 or not readingKeys[saved.view] or saved.showRoutine==nil or saved.showCombat==nil
  -- Retire the old density/width/channel toggles, retaining a resized frame.
  if saved.density~=nil or saved.wide~=nil or saved.hiddenChannels~=nil or saved.pendingChannels~=nil then settingsMigrated=true end
else
  -- The old display preferences only contain appearance; never copy chat data.
  local oldOk,old=pcall(userMods.GetGlobalConfigSection,"ChatBridgeReturnDisplay")
  if oldOk and type(old)=="table" then loadSettings(old);settingsMigrated=true end
end
-- An EXE preview changes the game font only on an explicit newer choice.
-- Remember its revision so a local in-game font change survives self-reloads.
local remoteRevision=number(data.settingsRevision,0,0,9999999999999)
local remoteChanged=remoteRevision>settings.remoteRevision
if remoteChanged then
  settings.fontSize=fontPreset(type(data.settings)=="table" and data.settings.fontSize,22)
  settings.remoteRevision=remoteRevision
end
local remoteHighlightRevision=number(data.highlightRevision,0,0,9999999999999)
local remoteHighlightChanged=remoteHighlightRevision>settings.highlightRevision
if remoteHighlightChanged then
  local published=type(data.settings)=="table" and data.settings or {}
  local terms=decodeHighlightKeywords(published.highlightKeywordsGbk)
  settings.highlightEnabled=published.highlightEnabled==true
  settings.highlightKeywords=terms or {}
  settings.highlightKeywordsGbk=published.highlightKeywordsGbk
  settings.highlightColor=(published.highlightColor=="gold" or published.highlightColor=="cyan" or published.highlightColor=="pink" or published.highlightColor=="green") and published.highlightColor or "gold"
  settings.highlightRevision=remoteHighlightRevision
end
local saveFailed=false
local function saveSettings()
  -- The game's display section is an allowlisted UI preference store.
  -- Highlight terms are published by the helper and must never leak here.
  local clean={
    fontSize=settings.fontSize,showOriginal=settings.showOriginal,showNickname=settings.showNickname,showTimestamp=settings.showTimestamp,showChannel=settings.showChannel,
    theme=settings.theme,displayVersion=settings.displayVersion,partX=settings.partX,partY=settings.partY,
    view=settings.view,showRoutine=settings.showRoutine,showCombat=settings.showCombat,viewVersion=settings.viewVersion,
    remoteRevision=settings.remoteRevision,inlineVersion=settings.inlineVersion,
    clearedIds=settings.clearedIds,windowWidth=settings.windowWidth,windowHeight=settings.windowHeight,
  }
  saveFailed=not pcall(userMods.SetGlobalConfigSection,CONFIG_SECTION,clean)
  if saveFailed then log("DISPLAY_SAVE_FAILED") end
end
if remoteChanged or remoteHighlightChanged or settingsMigrated then saveSettings() end
local cleared={}
for _,id in ipairs(settings.clearedIds) do cleared[id]=true end
local function rowId(row,index)
  if type(row.id)=="string" and #row.id<=96 and row.id:match("^[%w_-]+$") then return row.id end
  local revision=tostring(data.revision or "empty")
  if #revision<1 or #revision>80 or not revision:match("^[%w_-]+$") then revision="empty" end
  return "legacy-"..revision.."-"..tostring(index)
end
local page,totalPages,settingsOpen,themeMenuOpen=nil,1,false,false
local render,safeInteger
local ticks,refreshElapsed=0,0
local actionFeedback,actionFeedbackUntil=nil,0
local refreshSeconds=math.floor(number(data.refreshSeconds,3,2,60))
local drag,dragId,resizeId,dragAvailable=nil,nil,nil,true
local resizeAvailable=true
local layoutScale=1
local readingHeight=nil
local pageRows=6
local scrollOffset=0 -- 0 is the newest/bottom position; larger values are older.
local maxScrollOffset=0
local renderedPageRows=1
local pageStart=nil -- explicit page-navigation start; wheel/slider use continuous scrolling.
local scrollSlider=nil
local scrollVisible,scrollSyncing=false,false
local scrollPosition=0
local hasInteractivePieces=false
local function formatTimestamp(value)
  value=tonumber(value)
  if not safeInteger(value,0) or value==0 or type(os)~="table" or type(os.date)~="function" then return "" end
  local ok,text=pcall(os.date,"%H:%M",math.floor(value/1000))
  return ok and type(text)=="string" and text or ""
end
local function syncScrollBar(trackHeight,totalRows,position)
  local bar=child("ScrollBar")
  if not bar then scrollSlider=nil;return end
  local ok,slider=pcall(function() return bar:GetChildUnchecked("__Slider",false) end)
  scrollSlider=ok and slider or nil
  if not scrollSlider then return end
  scrollPosition=math.max(0,math.min(maxScrollOffset,position))
  scrollSyncing=true
  pcall(function()
    -- __Slider and __Button are native instances, not sibling form widgets.
    -- The template stretches the track with its parent on both axes. Only
    -- change the thumb size; leave its moving-axis position to the slider.
    local thumb=scrollSlider:GetChildUnchecked("__Button",false)
    if thumb then
      local height=math.max(1,math.floor(trackHeight*layoutScale+0.5))
      local minimum=math.min(math.max(1,math.floor(height/2)),math.max(1,math.floor(24*layoutScale+0.5)))
      local fraction=math.min(1,pageRows/math.max(1,totalRows))
      thumb:SetPlacementPlain{sizeY=math.min(height,math.max(minimum,math.floor(height*fraction+0.5)))}
    end
  end)
  -- Optional thumb customization must not disable native scrolling.
  pcall(scrollSlider.SetStepsCount,scrollSlider,math.max(0,maxScrollOffset))
  pcall(scrollSlider.SetPos,scrollSlider,scrollPosition)
  scrollSyncing=false
end
local function scrollToOffset(value)
  local offset=math.max(0,math.min(maxScrollOffset,math.floor(tonumber(value) or 0)))
  if offset==scrollOffset and pageStart==nil then return end
  scrollOffset=offset
  page=nil;pageStart=nil
  render()
end
local function scrollWheel(delta)
  if maxScrollOffset<=0 or settingsOpen or compose.open then return end
  scrollToOffset(maxScrollOffset-scrollPosition+delta)
end
local function scrollChanged(params)
  if scrollSyncing or not scrollVisible or not scrollSlider or type(params)~="table" or params.widget~=scrollSlider then return end
  local ok,pos=pcall(scrollSlider.GetPos,scrollSlider)
  if ok and type(pos)=="number" and pos==pos then
    pos=math.max(0,math.min(maxScrollOffset,math.floor(pos)))
    -- Ignore redundant or delayed native notifications after layout updates.
    if pos~=scrollPosition then scrollToOffset(maxScrollOffset-pos) end
  end
end
local function screen()
  local ok,value=pcall(common.GetPosConverterParams)
  if ok and type(value)=="table" and tonumber(value.fullVirtualSizeX) and tonumber(value.fullVirtualSizeY)
    and tonumber(value.realSizeX) and tonumber(value.realSizeY) and value.fullVirtualSizeX>0
    and value.fullVirtualSizeY>0 and value.realSizeX>0 and value.realSizeY>0 then return value end
  return {fullVirtualSizeX=1920,fullVirtualSizeY=1080,realSizeX=1920,realSizeY=1080}
end
local function place(w,x,y,width,height)
  if w then
    local scale=w==mainForm and 1 or layoutScale
    pcall(function() w:SetPlacementPlain{
      posX=math.floor(x*scale+0.5),posY=math.floor(y*scale+0.5),
      sizeX=math.max(1,math.floor(width*scale+0.5)),sizeY=math.max(1,math.floor(height*scale+0.5))} end)
  end
end
local function scaledFont(size) return math.max(8,math.floor(size*layoutScale+0.5)) end
local function label(name,text,size,color)
  local w=child(name)
  if not w then return false end
  w:SetFormat(ws("<header color='"..(color or "0xFFE9E3D5").."' alignx='left' fontsize='"..scaledFont(size or 14).."' shadow='1'><r name='value' parsing='no'/></header>"))
  pcall(function() w:SetMultiline(true);w:SetWrapText(true);w:SetEllipsis(false) end)
  w:SetVal("value",ws(text));w:Show(true)
  return true
end
local function button(name,text,visible)
  local w=child(name)
  if not w then return end
  -- Button:SetVariant is the documented zero-based API. Each palette has
  -- real local normal/hover/pressed layers instead of a text-only tint.
  local variant=0
  for _,theme in ipairs(themeOrder) do if theme.key==settings.theme then variant=theme.variant end end
  pcall(function() w:SetVariant(variant) end)
  pcall(function() w:SetTextAttributes(false,ws(""),{[ws("fontsize")]=tostring(scaledFont(15)),[ws("color")]=uiColors().buttonText or "0xFFF4E8D9"}) end)
  if text then
    -- SetVariant loads its TextFileRef into button_label. Apply dynamic text
    -- last, so the engine cannot replace selection marks or pending states.
    local caption=actionFeedback==name and ticks<actionFeedbackUntil and "[x] "..text or text
    pcall(function() w:SetVal("button_label",ws(caption)) end)
  end
  w:Show(visible)
end
-- Text is always passed via widget values, never inserted into rich formats.
-- Each translated chat entry and optional bracketed original share a logical
-- line; two-line pieces paginate without cutting a CP936 character.
local itemOpen=bytes("A1BECEEFC6B7A3BA")
local medalOpen=bytes("A1BEB3C9BECDA3BA")
local objectClose=bytes("A1BF")
-- Links contain captured item identities, never persisted userdata or names.
local MAX_SAFE_INTEGER=9007199254740991
local itemBindings={}
local itemBindingList={}
local itemBindingSerial=0
local itemEventsAvailable=false
local tooltipBinding=nil
local tooltipUntil=0
safeInteger=function(value,minimum)
  return type(value)=="number" and value==value and value>=minimum
    and value<=MAX_SAFE_INTEGER and value%1==0
end
local function decimalInteger(value,minimum)
  if type(value)~="string" or not value:match("^%d+$")
    or (#value>1 and value:sub(1,1)=="0") then return nil end
  local number=tonumber(value)
  if not safeInteger(number,minimum) or string.format("%.0f",number)~=value then return nil end
  return number
end
local function unbracket(value)
  if value:sub(1,1)=="[" and value:sub(-1)=="]" then return value:sub(2,-2) end
  return value
end
local function nativeItem(link)
  if not link or type(mission)~="table" or type(itemLib)~="table"
    or type(mission.GetWorldTimeMs)~="function" or type(mission.GetPlayTimeMs)~="function"
    or type(itemLib.IsItem)~="function" or type(itemLib.GetValuedObject)~="function"
    or type(VAL_OBJ_TYPE_ITEM)~="number" then return false end
  local worldOk,world=pcall(mission.GetWorldTimeMs)
  local playOk,play=pcall(mission.GetPlayTimeMs)
  -- Permit an item to be opened long after capture, but keep the captured
  -- session pair as an identity guard. Both clocks must move forward and the
  -- world/play-time offset must stay within the small runtime tolerance.
  if not worldOk or not playOk or not safeInteger(world,0) or not safeInteger(play,0)
    or world<play or world<link.world or play<link.play
    or math.abs((world-play)-(link.world-link.play))>2000 then return false end
  local itemOk,isItem=pcall(itemLib.IsItem,link.id)
  if not itemOk or isItem~=true then return false end
  local objectOk,object=pcall(itemLib.GetValuedObject,link.id)
  if not objectOk or not object then return false end
  local readOk,kind,id,name=pcall(function()
    return object:GetType(),object:GetId(),userMods.FromWString(object:GetText())
  end)
  return readOk and kind==VAL_OBJ_TYPE_ITEM and id==link.id
    and type(name)=="string" and unbracket(name)==link.name
end
local function hideItemTooltip()
  if tooltipBinding and type(common.CallTooltip)=="function" then pcall(common.CallTooltip,false) end
  tooltipBinding=nil;tooltipUntil=0
end
local function clearItemBindings()
  hideItemTooltip();itemBindings={};itemBindingList={};itemBindingSerial=itemBindingSerial+1
end
local function bindItemRun(widget,run)
  local value=ws(run.text)
  if not itemEventsAvailable or not run.link or type(common.CreateValuedObject)~="function"
    or type(common.CallTooltip)~="function" or type(TOOLTIP_ITEM)~="number"
    or not safeInteger(MOUSE_BUTTON_LEFT,1) or not nativeItem(run.link) then return value end
  itemBindingSerial=itemBindingSerial+1
  local token={cbMarker="LB_Allods_ChatBridge",epoch=itemBindingSerial,slot=#itemBindingList+1}
  -- API: (text, private table ID, click mask, double-click mask). Wrapping
  -- each fragment preserves identity across CP936 wrapping and pagination.
  local ok,object=pcall(common.CreateValuedObject,value,token,MOUSE_BUTTON_LEFT,0)
  if not ok or (type(object)~="userdata" and type(object)~="table") then return value end
  local widgetIdOk,widgetId=pcall(widget.GetId,widget)
  local binding={widget=widget,widgetId=widgetIdOk and widgetId or nil,link=run.link,object=object,token=token,text=run.text,key=tostring(token.epoch)..":"..tostring(token.slot)}
  itemBindings[object]=binding
  itemBindingList[#itemBindingList+1]=binding
  return object
end
local function objectKey(object)
  if not object then return nil end
  local ok,id=pcall(function() return object:GetId() end)
  if ok and type(id)=="table" and id.cbMarker=="LB_Allods_ChatBridge" then
    return tostring(id.epoch)..":"..tostring(id.slot)
  end
  return nil
end
local function eventItemBinding(event)
  if type(event)~="table" or not event.widget or not event.object then return nil end
  local eventWidgetIdOk,eventWidgetId=pcall(event.widget.GetId,event.widget)
  local binding=itemBindings[event.object]
  if binding and ((binding.widget==event.widget) or (eventWidgetIdOk and binding.widgetId~=nil and binding.widgetId==eventWidgetId)) then return binding end
  return nil
end
local function showItemTooltip(binding)
  if not nativeItem(binding.link) or type(common.CallTooltip)~="function"
    or type(TOOLTIP_ITEM)~="number" then hideItemTooltip();return end
  local rectOk,rect=pcall(function() return binding.widget:GetRealRect() end)
  if not rectOk or type(rect)~="table" then hideItemTooltip();return end
  hideItemTooltip()
  local ok,result=pcall(common.CallTooltip,true,{tooltip=TOOLTIP_ITEM,itemId=binding.link.id,rect=rect,tooltipLocker=true})
  if not ok or result==false then ok,result=pcall(common.CallTooltip,true,{tooltip=TOOLTIP_ITEM,itemId=binding.link.id,rect=rect}) end
  if ok and result~=false then tooltipBinding=binding;tooltipUntil=ticks+60 end
end
local function itemMouseover(event)
  local binding=eventItemBinding(event)
  if not binding then return end
  if event.isActive==true and tooltipBinding~=binding then showItemTooltip(binding)
  elseif event.isActive==false and tooltipBinding==binding then hideItemTooltip() end
end
local function itemClicked(event)
  local binding=eventItemBinding(event)
  if binding and (event.mouseButton==MOUSE_BUTTON_LEFT or event.mouseButton==1) then showItemTooltip(binding) end
end
-- Metadata describes only actual captured objects. Never infer a quality from
-- typed brackets, an item name, the channel, or the active theme.
local function translatedSpans(value,metadata)
  if type(metadata)~="string" or metadata=="" then return {{value=value}} end
  if #metadata>4096 then return {{value=value}} end
  local boundaries,index={[1]=true},1
  while index<=#value do
    local lead,trail=value:byte(index),value:byte(index+1)
    if lead>=129 and lead<=254 and trail and trail>=64 and trail<=254 and trail~=127 then index=index+2
    else index=index+1 end
    boundaries[index]=true
  end
  local spans,at,count={},1,0
  for record in (metadata..";"):gmatch("([^;]*);") do
    local first,length,color,itemId,world,play=record:match("^(%d+),(%d+),([A-Fa-f0-9]+),(%d+),(%d+),(%d+)$")
    if not first then first,length,color=record:match("^(%d+),(%d+),([A-Fa-f0-9]+)$") end
    first,length=decimalInteger(first,1),decimalInteger(length,1)
    count=count+1
    if not first or not length or count>32 or not color or #color~=8 then return {{value=value}} end
    local identity=nil
    if itemId then
      itemId,world,play=decimalInteger(itemId,0),decimalInteger(world,0),decimalInteger(play,0)
      if not itemId or not world or not play or world<play
        or (itemId==0 and (world~=0 or play~=0)) then return {{value=value}} end
      if itemId>0 then identity={id=itemId,world=world,play=play} end
    end
    local last=first+length-1
    color=color:upper()
    if first<at or length<10 or last>#value or not boundaries[first] or not boundaries[last+1]
      or (color~="00000000" and color:sub(1,2)~="FF") then return {{value=value}} end
    local object=value:sub(first,last)
    local opening=object:sub(1,#itemOpen)==itemOpen and itemOpen or object:sub(1,#medalOpen)==medalOpen and medalOpen or nil
    if not opening or object:sub(-#objectClose)~=objectClose then return {{value=value}} end
    local label=object:sub(#opening+1,-#objectClose-1)
    if label=="" or (identity and opening~=itemOpen) then return {{value=value}} end
    if identity then identity.name=unbracket(label) end
    if label:sub(1,1)~="[" or label:sub(-1)~="]" then label="["..label.."]" end
    if first>at then spans[#spans+1]={value=value:sub(at,first-1)} end
    spans[#spans+1]={value=label,color=color~="00000000" and ("0x"..color) or nil,noHighlight=true,link=identity}
    at=last+1
  end
  if count==0 then return {{value=value}} end
  if at<=#value then spans[#spans+1]={value=value:sub(at)} end
  return spans
end
local function appendRun(piece,text,color,original,link)
  local runs=original and piece.originalRuns or piece.runs
  local run=runs[#runs]
  if run and run.color==color and run.link==link then run.text=run.text..text
  else runs[#runs+1]={text=text,color=color,link=link} end
  if color or link then
    if original then piece.hasOriginalColor=true else piece.hasTranslationColor=true end
  end
end
-- Byte length is independent of glyph width. Keep conservative columns for
-- CJK/fullwidth forms, while ordinary CP936 alphabet text uses narrower glyphs.
local wideAscii={ [77]=true,[87]=true,[109]=true,[119]=true,[64]=true,[37]=true }
local wideCyrillic={ [168]=true,[174]=true,[182]=true,[186]=true,[187]=true,[189]=true,[192]=true,
  [216]=true,[222]=true,[230]=true,[234]=true,[235]=true,[237]=true,[240]=true }
local function entryCharacter(value,index)
  local lead=value:byte(index)
  if lead<128 then return 1,wideAscii[lead] and 2 or 1,lead~=32 end
  local trail=value:byte(index+1)
  local length=lead>=129 and lead<=254 and trail and 2 or 1
  if length==2 then
    if lead==167 and ((trail>=161 and trail<=193) or (trail>=209 and trail<=241)) then
      return 2,wideCyrillic[trail] and 2 or 1.25,true
    end
    if lead==166 and ((trail>=161 and trail<=184) or (trail>=193 and trail<=216)) then
      return 2,1.5,true
    end
  end
  return length,2,false
end
local highlightColors={gold="0xFFFFD778",cyan="0xFF56D5E4",pink="0xFFE29BCB",green="0xFF69C9B0"}
local function cp936Boundaries(value)
  local boundaries={[1]=true}
  local index=1
  while index<=#value do
    local length=entryCharacter(value,index)
    index=index+length
    boundaries[index]=true
  end
  return boundaries
end
local function asciiWordByte(value)
  return value and ((value>=48 and value<=57) or (value>=65 and value<=90) or (value>=97 and value<=122) or value==95) or false
end
local function keywordMatches(value,at,term,boundaries)
  local finish=at+#term
  if finish>#value+1 or not boundaries[at] or not boundaries[finish] then return false end
  if asciiFold(value:sub(at,finish-1))~=asciiFold(term) then return false end
  if asciiWordByte(term:byte(1)) and at>1 and asciiWordByte(value:byte(at-1)) then return false end
  if asciiWordByte(term:byte(#term)) and finish<=#value and asciiWordByte(value:byte(finish)) then return false end
  return true
end
local function highlightSpans(span)
  if span.color or span.noHighlight or not settings.highlightEnabled or #settings.highlightKeywords==0 or span.value=="" then return {span} end
  local result,at,start={},1,1
  local boundaries=cp936Boundaries(span.value)
  while at<=#span.value do
    local best=nil
    if boundaries[at] then
      for _,term in ipairs(settings.highlightKeywords) do
        if keywordMatches(span.value,at,term,boundaries) and (not best or #term>#best) then best=term end
      end
    end
    if best then
      if at>start then result[#result+1]={value=span.value:sub(start,at-1),original=span.original} end
      result[#result+1]={value=span.value:sub(at,at+#best-1),original=span.original,color=highlightColors[settings.highlightColor] or highlightColors.gold}
      at=at+#best;start=at
    else
      local length=entryCharacter(span.value,at)
      at=at+length
    end
  end
  if start<=#span.value then result[#result+1]={value=span.value:sub(start),original=span.original} end
  return result
end
local function entryPieces(translation,original,columns,color,style,prefix,translationObjects,originalObjects)
  local result,current,used,line={}, {text="",originalText="",runs={},originalRuns={},color=color,style=style},0,1
  local function newline(original)
    local field=original and "originalText" or "text"
    if line==2 then
      current.lines=2;result[#result+1]=current
      current={text="",originalText="",runs={},originalRuns={},color=color,style=style};line=1
    else
      current[field]=current[field].."\n"
      appendRun(current,"\n",nil,original)
      line=2
    end
    used=0
  end
  local sourceSpans={}
  if prefix and prefix~="" then sourceSpans[#sourceSpans+1]={value=prefix,noHighlight=true} end
  for _,span in ipairs(translatedSpans(translation,translationObjects)) do sourceSpans[#sourceSpans+1]=span end
  if original~="" then
    sourceSpans[#sourceSpans+1]={value=" (",original=true,noHighlight=true}
    for _,span in ipairs(translatedSpans(original,originalObjects)) do span.original=true;sourceSpans[#sourceSpans+1]=span end
    sourceSpans[#sourceSpans+1]={value=")",original=true,noHighlight=true}
  end
  local spans={}
  for _,span in ipairs(sourceSpans) do
    for _,part in ipairs(highlightSpans(span)) do spans[#spans+1]=part end
  end
  for _,span in ipairs(spans) do
    local value=span.value:gsub("[\r\n\t]"," ")
    local i=1
    while i<=#value do
      local length,units,word=entryCharacter(value,i)
      local finish=i+length
      if word then
        local wordUnits=units
        while finish<=#value do
          local nextLength,nextUnits,nextWord=entryCharacter(value,finish)
          if not nextWord then break end
          wordUnits=wordUnits+nextUnits;finish=finish+nextLength
        end
        -- Ordinary alphabet words move together. Only an unbroken token
        -- wider than the whole line falls back to character wrapping.
        if wordUnits<=columns and used>0 and used+wordUnits>columns then newline(span.original) end
      end
      while i<finish do
        length,units=entryCharacter(value,i)
        if used>0 and used+units>columns then newline(span.original) end
        local text=value:sub(i,i+length-1)
        local field=span.original and "originalText" or "text"
        current[field]=current[field]..text
        appendRun(current,text,span.color,span.original,span.link)
        used=used+units;i=i+length
      end
    end
  end
  if current.text~="" or current.originalText~="" or #result==0 then current.lines=line;result[#result+1]=current end
  return result
end
-- Native ChatLog: CHAT_TYPE_* -> filter -> LogColor CSS. These bindings and
-- fallback ARGB values come from the installed ScriptCommonMessages and
-- ScriptChatFilterClasses, not numeric channel guesses or object-name styles.
local cssColors={
  LogColorBlack="0xFF999999",LogColorBlue="0xFF327DE1",LogColorBrown="0xFFAA7D55",
  LogColorCian="0xFF55E1E1",LogColorCyan="0xFF00FFD2",LogColorGold="0xFFE1E17D",
  LogColorGreen="0xFF32AA32",LogColorLightGreen="0xFF55E155",LogColorLightRed="0xFFE17D7D",
  LogColorMagenta="0xFFE155E1",LogColorOrange="0xFFE17D32",LogColorPink="0xFFFB5EAD",
  LogColorRed="0xFFE13232",LogColorSlateBlue="0xFF6A5ACD",LogColorViolet="0xFF7D55AA",
  LogColorWhite="0xFFFFFFFF",LogColorYellow="0xFFFFFF00",
}
-- The native client stores optional overrides in this section. Access is not
-- part of the public user-addon contract: read only, whitelist, safe fallback.
local readColorsOk,customColors=pcall(function()
  if type(mission)=="table" and type(mission.GetAvatarRemoteConfigSection)=="function" then
    return mission.GetAvatarRemoteConfigSection("ChatFilterCSS")
  end
end)
if not readColorsOk or type(customColors)~="table" then customColors={} end
local function nativeStyle(filter,default)
  local ok,value=pcall(function() return customColors[filter] end)
  local style=ok and type(value)=="string" and cssColors[value] and value or default
  return {style=style,color=cssColors[style]}
end
local channelStyles,channelLabels,channelGroups={},{},{}
local bindings={
  {"CHAT_TYPE_SAY","players_say","LogColorWhite","C6D5CDA8"},
  {"CHAT_TYPE_PSIONIC","players_psionic","LogColorGold","D0C4C1E9"},
  {"CHAT_TYPE_ZONE","players_zone","LogColorBrown","B5D8C7F8"},
  {"CHAT_TYPE_YELL_ZONE","players_yellzone","LogColorCian","BAB0BBB0"},
  {"CHAT_TYPE_WORLD","players_world","LogColorGold","CAC0BDE7"},
  {"CHAT_TYPE_CROSS_WORLD","players_crossworld","LogColorGold","BFE7B7FE"},
  {"CHAT_TYPE_GUILD","players_guild","LogColorLightGreen","B9ABBBE1"},
  {"CHAT_TYPE_GUILD_OFFICER","players_officer","LogColorGreen","B9D9D4B1"},
  {"CHAT_TYPE_PARTY","players_party","LogColorBlue","B6D3CEE9"},
  {"CHAT_TYPE_RAID","players_raid","LogColorOrange","CDC5B6D3"},
  {"CHAT_TYPE_WHISPER","players_tell","LogColorMagenta","C3DCD3EF"},
  {"CHAT_TYPE_EMOTE","system_emotes","LogColorOrange","B6AFD7F7"},
  {"CHAT_TYPE_NOTICE","system_notice","LogColorYellow","B9ABB8E6"},
}
if type(_G)=="table" then
  for _,entry in ipairs(bindings) do
    -- Direct lookup also handles lazily exported client globals (__index).
    local ok,value=pcall(function() return _G[entry[1]] end)
    if ok and type(value)=="number" and value==value and value%1==0 then
      channelStyles[value]=nativeStyle(entry[2],entry[3])
      channelLabels[value]=bytes(entry[4])
      channelGroups[value]=entry[1]=="CHAT_TYPE_NOTICE" and "system" or "players"
    end
  end
end
local channelColorCount=0
for _ in pairs(channelStyles) do channelColorCount=channelColorCount+1 end
log("CHANNEL_COLORS|"..tostring(channelColorCount))
local internalStyles={
  [-10001]=nativeStyle("system_emotes","LogColorOrange"),
  [-10002]=nativeStyle("system_notice","LogColorYellow"),
  [-10003]=nativeStyle("npc_say","LogColorWhite"),
  [-10004]=nativeStyle("npc_ask","LogColorWhite"),
  [-10005]=nativeStyle("npc_tell","LogColorYellow"),
  [-10006]=nativeStyle("npc_ask","LogColorWhite"),
  [-10100]=nativeStyle("system_message","LogColorWhite"),
  [-10101]=nativeStyle("system_progress_experience","LogColorViolet"),
  [-10102]=nativeStyle("system_items_avatar","LogColorLightGreen"),
  [-10103]=nativeStyle("system_friends","LogColorLightGreen"),
  [-10104]=nativeStyle("system_exchange_notice","LogColorYellow"),
  [-10105]=nativeStyle("system_quests","LogColorGold"),
  [-10106]=nativeStyle("system_party_notice","LogColorWhite"),
  [-10107]=nativeStyle("system_raid_notice","LogColorWhite"),
  [-10108]=nativeStyle("system_guild_notice","LogColorWhite"),
  [-10109]=nativeStyle("system_bank_notice","LogColorWhite"),
  [-10110]=nativeStyle("system_mentor_notice","LogColorViolet"),
  [-10111]=nativeStyle("system_useraddon_message","LogColorWhite"),
  [-10112]=nativeStyle("system_warning","LogColorOrange"),
  [-10113]=nativeStyle("system_error","LogColorRed"),
  [-10200]=nativeStyle("combat_message","LogColorCian"),
  [-10201]=nativeStyle("astral_ship_notice","LogColorYellow"),
}
local function channelColor(channel)
  -- A theme decorates the panel, never the player's channel identity.
  local entry=channelStyles[channel] or internalStyles[channel]
  if entry then return entry.color,entry.style end
  return "0xFFF5F1E7",nil
end
local function chatLine(name,piece,size)
  local w=child(name)
  if not w then return end
  size=scaledFont(size)
  local originalColor=uiColors().original
  local function format(style)
    local translated=style and "<rs class='channel_style'><r name='value' parsing='no'/></rs>"
      or "<span color='"..piece.color.."'><r name='value' parsing='no'/></span>"
    if piece.hasTranslationColor then
      local runs={}
      for index,run in ipairs(piece.runs) do
        local value="<r name='part"..index.."' parsing='no'/>"
        runs[#runs+1]=run.color and ("<span color='"..run.color.."'>"..value.."</span>")
          or (style and ("<rs class='channel_style'>"..value.."</rs>") or ("<span color='"..piece.color.."'>"..value.."</span>"))
      end
      translated=table.concat(runs)
    end
    local original="<span color='"..originalColor.."'><r name='original' parsing='no'/></span>"
    if piece.hasOriginalColor then
      local runs={}
      for index,run in ipairs(piece.originalRuns) do
        local value="<r name='originalPart"..index.."' parsing='no'/>"
        runs[#runs+1]=run.color and ("<span color='"..run.color.."'>"..value.."</span>")
          or ("<span color='"..originalColor.."'>"..value.."</span>")
      end
      original=table.concat(runs)
    end
    return "<header color='"..piece.color.."' alignx='left' fontsize='"..size.."' shadow='1'>"..translated..original.."</header>"
  end
  w:SetFormat(ws(format(piece.style)))
  if piece.style and not pcall(function() w:SetClassVal("channel_style",piece.style) end) then
    w:SetFormat(ws(format(nil)))
  end
  pcall(function() w:SetMultiline(true);w:SetWrapText(true);w:SetEllipsis(false) end)
  w:SetVal("value",ws(piece.text));w:SetVal("original",ws(piece.originalText))
  if piece.hasTranslationColor then for index,run in ipairs(piece.runs) do w:SetVal("part"..index,bindItemRun(w,run)) end end
  if piece.hasOriginalColor then for index,run in ipairs(piece.originalRuns) do w:SetVal("originalPart"..index,bindItemRun(w,run)) end end
  w:Show(true)
end
-- Internal categories are assigned by the capture addon; ordinary/unknown
-- signed CHAT_TYPE values remain player channels except the native notice binding.
-- Filtering never rewrites rows.
local function messageGroup(channel)
  if channelGroups[channel] then return channelGroups[channel] end
  if channel>=-10006 and channel<=-10003 then return "npc" end
  if channel==-10002 or (channel>=-10199 and channel<=-10100) then return "system" end
  if channel>=-10299 and channel<=-10200 then return "combat" end
  return "players"
end
local function include(channel)
  local group=messageGroup(channel)
  if settings.view~="all" then return group==settings.view end
  if group=="combat" then return settings.showCombat end
  if channel==-10101 or channel==-10102 then return settings.showRoutine end
  return true
end
local internalCaptions={
  [-10001]="B6AFD7F7",
  [-10002]="B9ABB8E6",
  [-10003]="4E5043CBB5BBB0",
  [-10004]="4E5043BEE7C7E9",
  [-10005]="4E5043CBBDC1C4",
  [-10006]="4E5043BAF4BAB0",
  [-10100]="CFB5CDB3",
  [-10101]="C8D5B3A3",
  [-10102]="CEEFC6B7",
  [-10103]="BAC3D3D1",
  [-10104]="BDBBD2D7",
  [-10105]="C8CECEF1",
  [-10106]="B6D3CEE9CCE1CABE",
  [-10107]="CDC5B6D3CCE1CABE",
  [-10108]="B9ABBBE1CCE1CABE",
  [-10109]="B9ABBBE1BDF0BFE2",
  [-10110]="D1B5C1B7",
  [-10111]="B2E5BCFE",
  [-10112]="BEAFB8E6",
  [-10113]="B4EDCEF3",
  [-10200]="D5BDB6B7",
  [-10201]="D0C7BDE7D5BDB6B7",
}
local function channelCaption(channel)
  if internalCaptions[channel] then return bytes(internalCaptions[channel]) end
  return channelLabels[channel] or ("#"..tostring(channel))
end
local function filterName()
  for _,entry in ipairs(readingViews) do if entry.key==settings.view then return bytes(entry.title) end end
  return bytes("D7DBBACF")
end
-- A saved capture flag does not prove that the helper is still running.
-- A recent publication must also acknowledge a game-to-helper heartbeat.
local function statusWallMs()
  if common and type(common.GetLocalDateTimeMs)=="function" then
    local ok,value=pcall(common.GetLocalDateTimeMs)
    if ok and safeInteger(value,1) then return value end
  end
  if common and type(common.GetMsFromDateTime)=="function" and type(common.GetLocalDateTime)=="function" then
    local ok,value=pcall(function() return common.GetMsFromDateTime(common.GetLocalDateTime()) end)
    if ok and safeInteger(value,1) then return value end
  end
end
local statusPublishedAt=data.publishedAtMs
-- The game's local Unix-looking clock can carry a timezone offset. Only the
-- helper's explicit acknowledgement may select a same-game-clock anchor;
-- never estimate an offset from loading an arbitrary, possibly old snapshot.
local statusClockPublishedAt=statusPublishedAt
if data.gameClockConfirmed==true then statusClockPublishedAt=data.gamePublishedAtMs end
local statusLoadedWall=statusWallMs()
local statusInitialAge=nil
if safeInteger(statusPublishedAt,1) and safeInteger(statusClockPublishedAt,1)
  and statusLoadedWall and statusClockPublishedAt<=statusLoadedWall+5000 then
  statusInitialAge=math.max(0,statusLoadedWall-statusClockPublishedAt)
end
local statusLastAge=statusInitialAge
local statusLeaseSeconds=math.max(15,refreshSeconds+10)
local function statusAgeMs()
  if not statusInitialAge then return nil end
  -- A wall-clock rollback must not renew a stale snapshot.
  local age=statusInitialAge+ticks*1000
  local now=statusWallMs()
  if now then age=math.max(age,now-statusClockPublishedAt) end
  statusLastAge=math.max(statusLastAge or 0,age)
  return statusLastAge
end
local statusWidth=676
local function statusParts()
  local age=statusAgeMs()
  local fresh=age~=nil and age<=statusLeaseSeconds*1000
  local running=fresh and data.capture==true and data.assistantConnected==true
  local mode=not fresh and bytes("C1ACBDD3CEB4C8B7C8CF")
    or data.capture~=true and bytes("CEB4BFAAC6F4B7ADD2EB")
    or not running and bytes("B5C8B4FDD6FACAD6C1ACBDD3") or bytes("D7D4B6AFB7ADD2EBD6D0")
  local color=running and "0xFF72D5A4" or "0xFFFF8787"
  if saveFailed then mode=bytes("C9E8D6C3B1A3B4E6CAA7B0DC");color="0xFFFFB45C" end
  local state=data.queueState
  if state~="idle" and state~="waiting" and state~="processing" and state~="paused" then state=data.capture and "idle" or "paused" end
  local labels={idle="B6D3C1D03ABFD5CFD0",waiting="B6D3C1D03AB4FDB4A6C0ED",processing="B6D3C1D03AB4A6C0EDD6D0",paused="B6D3C1D03AD2D1D4DDCDA3"}
  local queueText=bytes(labels[state])
  if not fresh then queueText=bytes("B6D3C1D03AD7B4CCACB4FDCBA2D0C2")
  elseif data.capture~=true then queueText=bytes(labels.paused)
  else
    local count=math.floor(number(data.queueCount,0,0,5000))
    local start=data.processingStartedAtMs
    if state=="processing" and safeInteger(start,1) and start<=statusPublishedAt then
      local elapsed=math.min(359999,math.floor((statusPublishedAt-start+age)/1000))
      queueText=queueText..bytes("20D2D1D3C3")..tostring(elapsed)..bytes("C3EB")
    end
    if count>0 then
      local waiting=math.min(359999,math.floor(number(data.oldestWaitSeconds,0,0,359999)+age/1000))
      queueText=queueText..(state=="processing" and (" / "..bytes("B4FD")) or " ")..tostring(count)..bytes("CCF520D7EEBEC3")..tostring(waiting)..bytes("C3EB")
    end
  end
  local hint=bytes(dragAvailable and "416C74CDCFB6AFB1EACCE2" or "B1EACCE2CDCFB6AFD4DDB2BBBFC9D3C3")
  if resizeAvailable then hint=hint.." | "..bytes("D3D2CFC2BDC7C0ADC9EC") end
  local first=composeTextLines(mode.." | "..queueText,statusWidth,12)
  local second=composeTextLines(hint,statusWidth,12)
  return first.."\n"..second,color
end
local lastStatusText,lastStatusColor,lastStatusFont=nil,nil,nil
local function updateStatus()
  local text,color=statusParts()
  local font=scaledFont(12)
  if text~=lastStatusText or color~=lastStatusColor or font~=lastStatusFont then
    label("Status",text,12,color)
    lastStatusText,lastStatusColor,lastStatusFont=text,color,font
  end
end
render=function()
  clearItemBindings()
  local space=screen()
  local customSize=settings.windowWidth~=nil and settings.windowHeight~=nil
  local availableWidth=math.max(1,space.fullVirtualSizeX-12)
  local actualWidth=customSize and number(settings.windowWidth,700,math.min(420,availableWidth),availableWidth)
    or math.min(700,availableWidth)
  -- Work in design units, then scale placement and integer fonts together.
  -- Legacy presets remain unchanged until the player first resizes the frame.
  layoutScale=customSize and number(actualWidth/700,1,0.65,1.25) or 1
  local width=actualWidth/layoutScale
  local availableHeight=space.fullVirtualSizeY/layoutScale
  -- One comfortable spacing, independent of preferences saved by older builds.
  local rowGap=5
  local rowHeight=settings.fontSize+rowGap
  local composeStatus,composeStatusLines=composeTextLines(composeMessage(),width-56,12)
  local composeFooter,composeFooterLines=composeTextLines(bytes("C7EBB0B4D3CECFB7C1C4CCECBFECBDDDBCFCA3A8CDA8B3A320456E746572A3A9B4F2BFAACAE4C8EBC0B8A3BBCCEEC8EBBAF3CAD6B6AFB7A2CBCD"),width-56,12)
  local composeStatusHeight=math.max(20,composeStatusLines*17)
  local composeFooterHeight=math.max(20,composeFooterLines*17)
  local composeCardHeight=146+composeStatusHeight+composeFooterHeight
  local composeReserve=compose.open and composeCardHeight+16 or 0
  local serviceText=(data.serviceState=="error" or data.serviceState=="warning") and statusBytes(data.serviceMessageGbk) or nil
  local serviceLines,serviceCount="",0
  if serviceText then serviceLines,serviceCount=composeTextLines(serviceText,width-32,14) end
  local serviceHeight=serviceText and math.max(24,serviceCount*19) or 0
  statusWidth=width-24
  -- Timing and the complete movement/resize hint use separate rows. Reserve
  -- for the longest bounded values so ticking never relays out the reader.
  local _,statusRows=composeTextLines(bytes("B5C8B4FDD6FACAD6C1ACBDD3207C20B6D3C1D03AB4A6C0EDD6D020D2D1D3C3333539393939C3EB202F20B4FD35303030CCF520D7EEBEC3333539393939C3EB"),statusWidth,12)
  local _,hintRows=composeTextLines(bytes("B1EACCE2CDCFB6AFD4DDB2BBBFC9D3C3207C20D3D2CFC2BDC7C0ADC9EC"),statusWidth,12)
  local statusHeight=(statusRows+hintRows)*16+2
  local statusExtra=math.max(0,statusHeight-22)
  local serviceReserve=statusExtra+(serviceText and serviceHeight+10 or 0)
  local menuVisible=settingsOpen and themeMenuOpen
  local menuHeight=#themeOrder*31+8
  local menuBottom=242+serviceReserve+menuHeight
  local filterReserve=settingsOpen and 0 or 34
  local contentY=(settingsOpen and 334 or 60)+serviceReserve+filterReserve
  local requestedHeight=customSize and number(settings.windowHeight,300,160*layoutScale,space.fullVirtualSizeY)/layoutScale
    or availableHeight
  local minimumHeight=contentY+2*settings.fontSize+48+composeReserve
  if menuVisible then minimumHeight=math.max(minimumHeight,menuBottom+12) end
  local expandedHeight=customSize and math.min(availableHeight,math.max(requestedHeight,minimumHeight)) or availableHeight
  local settingsOnly=(settingsOpen or compose.open) and expandedHeight<minimumHeight-2
  local pieces={}
  local columns=math.max(24,math.floor((width-48)/(settings.fontSize*0.61)))
  local rows=data.rows or {}
  local first,last,step=1,#rows,1
  if data.rowOrder~="oldest-first" then first,last,step=#rows,1,-1 end
  for index=first,last,step do
    local row=rows[index]
    local channel=tonumber(row.channel) or -1
    if include(channel) and not cleared[rowId(row,index)] then
      local who=bytes(row.who or "")
      local timestamp=settings.showTimestamp and formatTimestamp(row.capturedAtMs) or ""
      local prefix=(timestamp~="" and ("["..timestamp.."] ") or "")
        ..(settings.showChannel and ("["..channelCaption(channel).."] ") or "")
        ..(settings.showNickname and who~="" and (who..": ") or "")
      local rawOriginal=bytes(row.orig or "")
      local translated=bytes(row.zh or "")
      local translatedObjects=row.translatedObjects
      -- Localized system/NPC and Chinese player rows use the original as
      -- their display body. Keep object links without echoing identical text.
      if translated=="" then translated=rawOriginal;translatedObjects=row.objects end
      if translated==rawOriginal and (translatedObjects==nil or translatedObjects=="") then translatedObjects=row.objects end
      local original=settings.showOriginal and rawOriginal~=translated and rawOriginal or ""
      local rowColor,rowStyle=channelColor(channel)
      for _,piece in ipairs(entryPieces(translated,original,columns,rowColor,rowStyle,prefix,translatedObjects,row.objects)) do
        pieces[#pieces+1]=piece
      end
    end
  end
  hasInteractivePieces=false
  for _,piece in ipairs(pieces) do
    for _,run in ipairs(piece.runs or {}) do if run.link then hasInteractivePieces=true;break end end
    if hasInteractivePieces then break end
    for _,run in ipairs(piece.originalRuns or {}) do if run.link then hasInteractivePieces=true;break end end
    if hasInteractivePieces then break end
  end
  local function pieceHeight(index)
    local piece=pieces[index]
    return piece and (settings.fontSize*(piece.lines or 1)+rowGap) or rowHeight
  end
  local function segmentHeight(startIndex,count)
    local used=0
    local finish=math.min(#pieces,startIndex+count-1)
    for index=startIndex,finish do used=used+pieceHeight(index) end
    return used
  end
  local maxRows=math.min(DISPLAY_ROWS,math.max(1,#pieces))
  if settingsOnly then
    pageRows=DISPLAY_ROWS
  else
    -- Keep the panel visually compact while selecting the largest safe page.
    -- A page budget prevents long two-line translations from pushing the
    -- navigation below the game area; short messages still use all eight slots.
    local budget=math.max(rowHeight,(customSize and expandedHeight or availableHeight)-contentY-46-composeReserve)
    pageRows=maxRows
    while pageRows>1 do
      local pages=math.max(1,math.ceil(#pieces/pageRows))
      local largest=0
      for segment=1,pages do
        largest=math.max(largest,segmentHeight((segment-1)*pageRows+1,pageRows))
      end
      if largest<=budget then break end
      pageRows=pageRows-1
    end
  end
  pageRows=math.max(1,pageRows)
  renderedPageRows=pageRows
  maxScrollOffset=math.max(0,#pieces-pageRows)
  scrollOffset=math.max(0,math.min(maxScrollOffset,scrollOffset or 0))
  totalPages=math.max(1,math.ceil(#pieces/pageRows))
  local visibleStart
  if pageStart then
    page=math.max(1,math.min(totalPages,math.floor((pageStart-1)/pageRows)+1))
    visibleStart=math.max(1,math.min(#pieces,pageStart))
  else
    page=scrollOffset==0 and totalPages or math.max(1,math.min(totalPages,math.floor((maxScrollOffset-scrollOffset)/pageRows)+1))
    visibleStart=math.max(1,maxScrollOffset-scrollOffset+1)
  end
  local visibleHeight=segmentHeight(visibleStart,pageRows)
  local height=customSize and expandedHeight or settingsOnly and math.min((compose.open and 60+composeReserve or (menuVisible and menuBottom+12-serviceReserve or 278))+serviceReserve,availableHeight)
    or contentY+math.max(rowHeight,visibleHeight)+46+composeReserve
  -- A short final history page still needs room for two arrows, a draggable
  -- track and the footer. Do not collapse those controls onto one another.
  if maxScrollOffset>0 and not settingsOnly and not menuVisible then
    height=math.min(availableHeight,math.max(height,contentY+110+composeReserve))
  end
  if menuVisible then height=math.min(availableHeight,math.max(height,menuBottom+12)) end
  -- A small physical game area still needs every setting/input control to fit.
  -- Scale the entire card once more rather than hiding its bottom actions.
  local cardMinimumHeight=compose.open and 60+composeReserve+serviceReserve+filterReserve or contentY-14
  if menuVisible then cardMinimumHeight=math.max(cardMinimumHeight,menuBottom+12) end
  if (settingsOpen or compose.open) and height<cardMinimumHeight then
    local fit=height/cardMinimumHeight
    layoutScale=layoutScale*fit;width=actualWidth/layoutScale
    height=height/fit
  end
  local actualHeight=math.floor(height*layoutScale+0.5)
  local composeY=height-composeCardHeight-8
  local readerBottom=compose.open and composeY-8 or height
  if not settingsOpen and not compose.open then readingHeight=actualHeight end
  local anchor=drag and drag.kind=="resize" and drag.placement or nil
  local x=math.floor(math.max(0,math.min(space.fullVirtualSizeX-actualWidth,anchor and anchor.posX or settings.partX*space.fullVirtualSizeX)))
  local y=math.floor(math.max(0,math.min(space.fullVirtualSizeY-actualHeight,anchor and anchor.posY or settings.partY*space.fullVirtualSizeY)))
  place(mainForm,x,y,actualWidth,actualHeight)
  -- Keep the native nine-slice frame behind both the reading rows and the
  -- settings card.  The panel is a transparent-input child, so it never
  -- steals clicks from buttons or the Alt-drag handle.
  local function themedPanels(suffix,x,y,w,h,visible)
    for _,theme in ipairs(themeOrder) do
      local panel=child(theme.prefix..suffix)
      if panel then place(panel,x,y,w,h);panel:Show(visible and theme.key==settings.theme) end
    end
  end
  themedPanels("ReaderPanel",0,0,width,height,true)
  place(child("DragHandle"),8,4,width-328,32)
  local colors=uiColors()
  label("Title","LB_Allods_ChatBridge v"..ADDON_VERSION,16,colors.accent)
  place(child("Title"),12,5,width-344,28)
  place(child("Compose"),width-310,4,112,30)
  button("Compose",(compose.open and "[-] " or "")..bytes(compose.open and "CAD5C6F0B7A2D1D4" or "D6D0CEC4B7A2D1D4"),true)
  place(child("Clear"),width-190,4,88,30)
  button("Clear",bytes("C7E5C6C1"),true)
  place(child("Settings"),width-96,4,88,30)
  button("Settings",(settingsOpen and "[-] " or "")..bytes("C9E8D6C3"),true)
  statusWidth=width-24
  updateStatus()
  place(child("Status"),12,34,width-24,statusHeight)
  label("ServiceAlert",serviceLines,14,data.serviceState=="error" and "0xFFFFB4B4" or "0xFFFFD391")
  place(child("ServiceAlert"),16,57+statusExtra,width-32,math.max(1,serviceHeight))
  local alert=child("ServiceAlert");if alert then alert:Show(serviceText~=nil) end
  local filterWidth=math.floor((width-24-4*(#readingViews-1))/#readingViews)
  for index,entry in ipairs(readingViews) do
    place(child(entry.button),12+(index-1)*(filterWidth+4),58+serviceReserve,filterWidth,28)
    button(entry.button,(settings.view==entry.key and "[x] " or "")..bytes(entry.title),not settingsOpen)
  end
  themedPanels("ComposePanel",8,composeY,width-16,composeCardHeight,compose.open)
  themedPanels("ComposeInputPanel",28,composeY+42,width-56,36,compose.open)
  for _,name in ipairs({"ComposeTitle","ComposeState","ComposeFooter","ComposeInput"}) do
    local w=child(name);if w then w:Show(compose.open) end
  end
  for _,name in ipairs({"ComposeRu","ComposeEn","ComposeTranslate","ComposeCancel"}) do button(name,nil,compose.open) end
  if compose.open then
    label("ComposeTitle",bytes("D6D0CEC4B7A2D1D4"),17,colors.accent);place(child("ComposeTitle"),28,composeY+8,width-324,26)
    place(child("ComposeRu"),width-274,composeY+6,116,30);place(child("ComposeEn"),width-150,composeY+6,122,30)
    button("ComposeRu",(compose.language=="ru" and "[x] " or "")..bytes("B6EDD3EF"),true)
    button("ComposeEn",(compose.language=="en" and "[x] " or "")..bytes("D3A2D3EF"),true)
    local input=child("ComposeInput")
    if input then
      place(input,28,composeY+42,width-56,36)
      if not composeInputReady then
        pcall(function() input:SetText(ws(type(memory.text)=="string" and memory.text or "")) end)
        composeInputReady=true
      end
      pcall(function() input:SetTextAttributes(false,ws(""),{[ws("fontsize")]=tostring(scaledFont(20)),[ws("fontname")]="AllodsSystem",[ws("color")]=colors.text or "0xFFF4F0E7"}) end)
      pcall(function() input:Enable(not compose.pendingId) end)
    end
    for _,name in ipairs({"ComposeRu","ComposeEn","ComposeTranslate"}) do local w=child(name);if w then pcall(function() w:Enable(not compose.pendingId) end) end end
    place(child("ComposeTranslate"),28,composeY+88,178,32)
    button("ComposeTranslate",bytes(compose.pendingId and (compose.state=="ready" and "B5C8B4FDCCEEC8EB" or "B7ADD2EBB4A6C0EDD6D0") or "B7ADD2EBB2A2CCEEC8EB"),true)
    place(child("ComposeCancel"),214,composeY+88,124,32);button("ComposeCancel",bytes("C8A1CFFBB5C8B4FD"),compose.pendingId~=nil)
    label("ComposeState",composeStatus,12,(compose.state=="failed" or compose.state=="invalid" or compose.state=="timeout") and "0xFFFFB45C" or colors.muted)
    place(child("ComposeState"),28,composeY+128,width-56,composeStatusHeight)
    label("ComposeFooter",composeFooter,12,colors.muted)
    place(child("ComposeFooter"),28,composeY+136+composeStatusHeight,width-56,composeFooterHeight)
  end
  local settingButtons={"FontDown","FontUp","FontNormal","FontLarge","FontHuge","Original","Nickname","Timestamp","Channel","ThemeSelect","Routine","Combat","Restore","Refresh"}
  for _,name in ipairs(settingButtons) do button(name,nil,settingsOpen) end
  for _,theme in ipairs(themeOrder) do button(theme.button,nil,false) end
  for _,name in ipairs({"SettingsTitle","SettingsHint","FontLabel","FontValue","DisplayLabel","ThemeLabel","SettingsFooter"}) do local w=child(name);if w then w:Show(settingsOpen) end end
  themedPanels("SettingsPanel",8,56+serviceReserve,width-16,260,settingsOpen)
  local controlsX=156
  local selectWidth=width-controlsX-28
  themedPanels("ThemeMenuPanel",controlsX-4,238+serviceReserve,selectWidth+8,menuHeight,menuVisible)
  if settingsOpen then
    label("SettingsTitle",bytes("D4C4B6C1C9E8D6C3"),17,colors.accent);place(child("SettingsTitle"),28,60+serviceReserve,220,26)
    label("SettingsHint",bytes("CFD4CABEC3BF20")..tostring(refreshSeconds)..bytes("20C3EBCBA2D0C2"),12,colors.muted);place(child("SettingsHint"),width-230,62+serviceReserve,202,22)
    local controlWidth=math.floor((width-controlsX-54)/3)
    label("FontLabel",bytes("D7D6BAC5"),13,colors.muted);place(child("FontLabel"),28,96+serviceReserve,112,24)
    label("DisplayLabel",bytes("EAC7B3C6CFD4CABE"),13,colors.muted);place(child("DisplayLabel"),28,133+serviceReserve,112,24)
    label("ThemeLabel",bytes("C5E4C9ABD6F7CCE2"),13,colors.muted);place(child("ThemeLabel"),28,207+serviceReserve,112,24)
    local function choice(name,text,selected,x,y,w,h)
      place(child(name),x,y+serviceReserve,w,h or 32)
      button(name,(selected and "[x] " or "")..text,true)
    end
    choice("FontDown","-",false,controlsX,91,62)
    label("FontValue",tostring(settings.fontSize),15,colors.accent);place(child("FontValue"),controlsX+70,94+serviceReserve,54,24)
    choice("FontUp","+",false,controlsX+132,91,62)
    local twoWidth=math.floor((width-controlsX-42)/2)
    choice("Original",bytes(settings.showOriginal and "D2EBCEC4A3A8D4ADCEC4A3A9" or "D6BBBFB4D2EBCEC4"),settings.showOriginal,controlsX,128,twoWidth)
    choice("Nickname",bytes(settings.showNickname and "CFD4CABEEAC7B3C6" or "D2FEB2D8EAC7B3C6"),settings.showNickname,controlsX+twoWidth+8,128,twoWidth)
    choice("Timestamp",bytes(settings.showTimestamp and "CAB1BCE4B4C1BFAA" or "CAB1BCE4B4C1B9D8"),settings.showTimestamp,controlsX,165,twoWidth)
    choice("Channel",bytes(settings.showChannel and "C6B5B5C0" or "C6B5B5C0B9D8"),settings.showChannel,controlsX+twoWidth+8,165,twoWidth)
    local selectedTheme=themeOrder[1]
    for _,theme in ipairs(themeOrder) do if theme.key==settings.theme then selectedTheme=theme;break end end
    choice("ThemeSelect",bytes(selectedTheme.title).."  "..bytes(themeMenuOpen and "A1F8" or "A88B"),false,controlsX,202,selectWidth)
    if menuVisible then
      for i,theme in ipairs(themeOrder) do
        choice(theme.button,bytes(theme.title),settings.theme==theme.key,controlsX,242+(i-1)*31,selectWidth,29)
      end
    end
    local bottomWidth=math.floor((width-56-24)/4)
    choice("Routine",bytes("D7DBBACFC8D5B3A3"),settings.showRoutine,28,236,bottomWidth)
    choice("Combat",bytes("D7DBBACFD5BDB6B7"),settings.showCombat,28+bottomWidth+8,236,bottomWidth)
    label("SettingsFooter",bytes("D0DEB8C4D7D4B6AFB1A3B4E620A1A420B7D6C0E0BDF6D3B0CFECCFD4CABEA3ACD6D0CEC4D4ADCEC4D6B1BDD3B1A3C1F4"),11,colors.muted);place(child("SettingsFooter"),28,273+serviceReserve,width-56,18)
    place(child("Restore"),28+2*(bottomWidth+8),236+serviceReserve,bottomWidth,32);place(child("Refresh"),28+3*(bottomWidth+8),236+serviceReserve,bottomWidth,32)
    button("Restore",bytes("BBD6B8B4C4ACC8CF"),true);button("Refresh",bytes("CBA2D0C2D2EBCEC4"),true)
  end
  local lineY=contentY
  for i=1,DISPLAY_ROWS do
    local piece=i<=pageRows and pieces[visibleStart+i-1] or nil
    local pieceHeight=piece and (settings.fontSize*(piece.lines or 1)+rowGap) or rowHeight
    place(child("Line"..i),12,lineY,width-44,pieceHeight-2)
    lineY=lineY+pieceHeight
    if piece and not settingsOnly and not menuVisible then chatLine("Line"..i,piece,settings.fontSize)
    else local w=child("Line"..i);if w then w:Show(false) end end
  end
  if #pieces==0 and not settingsOnly and not menuVisible then label("Line1",bytes(#rows==0 and "B5C8B4FDD0C2CFFBCFA2" or "D4DDCEDEB4CBC0E0CFFBCFA2"),settings.fontSize,"0xFFAAA79F") end
  local hasScroll=maxScrollOffset>0 and not settingsOnly and not menuVisible
  local gripSize=math.max(24,24/layoutScale)
  local footerRight=width-12
  if resizeAvailable and not compose.open then footerRight=width-gripSize-4-math.max(10,10/layoutScale) end
  place(child("Previous"),12,readerBottom-30,50,22)
  place(child("Next"),footerRight-60,readerBottom-30,60,22)
  button("Previous",nil,hasScroll);button("Next",nil,hasScroll)
  local barTop=contentY+20
  local barBottom=readerBottom-66
  local barHeight=math.max(1,barBottom-barTop)
  place(child("ScrollBar"),width-30,barTop,18,barHeight)
  local scrollBar=child("ScrollBar");if scrollBar then scrollBar:Show(hasScroll) end
  place(child("ScrollTop"),width-32,contentY-2,22,20);button("ScrollTop","^",hasScroll)
  place(child("ScrollLatest"),width-32,readerBottom-64,22,20);button("ScrollLatest","v",hasScroll)
  label("Page",filterName()..(hasScroll and ("  |  "..tostring(visibleStart).."/"..tostring(#pieces)) or ""),12,colors.muted)
  place(child("Page"),68,readerBottom-30,footerRight-140,22)
  child("Page"):Show(not settingsOnly and not menuVisible)
  scrollVisible=hasScroll
  syncScrollBar(barHeight,#pieces,visibleStart-1)
  themedPanels("ResizePanel",width-gripSize-4,height-gripSize-4,gripSize,gripSize,resizeAvailable)
  place(child("ResizeHandle"),width-gripSize-4,height-gripSize-4,gripSize,gripSize)
  local grip=child("ResizeHandle");if grip then grip:Show(resizeAvailable) end
  label("ResizeGrip","//",18,colors.accent)
  place(child("ResizeGrip"),width-gripSize+1,height-gripSize-3,gripSize-6,gripSize-2)
  local gripText=child("ResizeGrip");if gripText then gripText:Show(resizeAvailable) end
  mainForm:Show(true)
  log("RENDER|"..tostring(data.revision).."|"..tostring(#(data.rows or {})))
end
local busy=false
local function refresh()
  if busy then return end
  clearItemBindings()
  busy=true
  local ok=pcall(function()
    if CBReturnFlushCapture then CBReturnFlushCapture() end
    local name=common.GetAddonSysName()
    local info=common.GetAddonInfo(name)
    if not info or not info.managed then error("unmanaged") end
    common.StateReloadManagedAddon(name)
  end)
  if not ok then busy=false;log("REFRESH_FAILED") end
end
local function submitCompose()
  if compose.pendingId then return end
  if not data.capture then compose.state="inactive";render();return end
  local text=readComposeInput()
  if not text then compose.state="unavailable";render();return end
  memory.text=text
  if not validComposeInput(text) then compose.state="invalid";render();return end
  local revision=data.revision
  if type(revision)~="string" or #revision<1 or #revision>80 or not revision:match("^[%w_-]+$") then compose.state="inactive";render();return end
  compose.elapsed=0
  local id=reserveComposeId()
  if not id then compose.state="savefailed";render();return end
  local hex=(text:gsub(".",function(value) return string.format("%02X",value:byte()) end))
  local ok=pcall(function() common.LogInfo("common","CBRETURN|COMPOSE|"..id.."|"..compose.language.."|"..revision.."|"..hex) end)
  compose.state=ok and "queued" or "failed";compose.elapsed=0
  if not ok then compose.pendingId=nil;saveCompose() end
  local input=child("ComposeInput");if input then pcall(function() input:SetFocus(false) end) end
  render()
end
local function cancelCompose()
  if not compose.pendingId then return end
  local id=compose.pendingId
  compose.cancelledId=id;compose.pendingId=nil;compose.state="cancelled"
  saveCompose()
  local revision=data.revision
  if type(revision)=="string" and #revision>=1 and #revision<=80 and revision:match("^[%w_-]+$") then log("COMPOSE_CANCEL|"..id.."|"..revision) end
  render()
end
local function composeChanged()
  local value=readComposeInput()
  if value then
    if value~=(memory.text or "") and not compose.pendingId then compose.state=nil end
    memory.text=value
  end
  refreshElapsed=0
end
local function composeEnter()
  -- Enter may commit an IME composition. Never translate or send from it.
  if not compose.pendingId then compose.state="enter";render() end
end
local function click(p)
  if not p or not p.widget then return end
  local name=p.widget:GetName()
  refreshElapsed=0
  if name=="Compose" then
    if compose.open then composeChanged() end
    compose.open=not compose.open;settingsOpen=false;themeMenuOpen=false;saveCompose();render();return
  end
  if name=="ComposeTranslate" then submitCompose();return end
  if name=="ComposeCancel" then cancelCompose();return end
  if name=="ComposeRu" or name=="ComposeEn" then
    if not compose.pendingId then compose.language=name=="ComposeEn" and "en" or "ru";compose.state=nil;saveCompose();render() end
    return
  end
  if readingButtons[name] then
    settings.view=readingButtons[name];page=nil;pageStart=nil;scrollOffset=0;refreshElapsed=0
    saveSettings();render();return
  end
  if name=="Settings" then settingsOpen=not settingsOpen;themeMenuOpen=false;compose.open=false;saveCompose();render();return end
  if name=="ThemeSelect" then
    if settingsOpen then themeMenuOpen=not themeMenuOpen;render() end
    return
  end
  if themeButtons[name] then
    if not settingsOpen or not themeMenuOpen then return end
    settings.theme=themeButtons[name];themeMenuOpen=false;saveSettings();render();return
  end
  themeMenuOpen=false
  if name=="Refresh" then refresh();return end
  if name=="Clear" then
    for index,row in ipairs(data.rows or {}) do
      if include(tonumber(row.channel) or -1) then
        local id=rowId(row,index)
        if not cleared[id] then settings.clearedIds[#settings.clearedIds+1]=id;cleared[id]=true end
      end
    end
    while #settings.clearedIds>MAX_CLEARED_IDS do cleared[table.remove(settings.clearedIds,1)]=nil end
    actionFeedback="Clear";actionFeedbackUntil=ticks+2
    page=nil;saveSettings();render();return
  end
  if name=="ScrollTop" then scrollToOffset(maxScrollOffset);return end
  if name=="ScrollLatest" then scrollToOffset(0);return end
  if name=="Previous" then
    local currentPage=page or totalPages
    local targetPage=math.max(1,currentPage-1)
    local start=(targetPage-1)*renderedPageRows+1
    if targetPage>=totalPages and not hasInteractivePieces then start=math.min(start,maxScrollOffset+1) end
    if hasInteractivePieces then pageStart=start;scrollOffset=0 else scrollOffset=maxScrollOffset-(start-1);pageStart=nil end
    page=nil
    render();return
  end
  if name=="Next" then
    local currentPage=page or totalPages
    local targetPage=math.min(totalPages,currentPage+1)
    local start=(targetPage-1)*renderedPageRows+1
    if targetPage>=totalPages and not hasInteractivePieces then start=math.min(start,maxScrollOffset+1) end
    if hasInteractivePieces then pageStart=start;scrollOffset=0 else scrollOffset=maxScrollOffset-(start-1);pageStart=nil end
    page=nil
    render();return
  end
  if name=="FontDown" then settings.fontSize=fontPreset(settings.fontSize-2,22)
  elseif name=="FontUp" then settings.fontSize=fontPreset(settings.fontSize+2,22)
  elseif name=="Original" then settings.showOriginal=not settings.showOriginal
  elseif name=="Nickname" then settings.showNickname=not settings.showNickname
  elseif name=="Timestamp" then settings.showTimestamp=not settings.showTimestamp
  elseif name=="Channel" then settings.showChannel=not settings.showChannel
  elseif name=="Routine" then settings.showRoutine=not settings.showRoutine;pageStart=nil;scrollOffset=0
  elseif name=="Combat" then settings.showCombat=not settings.showCombat;pageStart=nil;scrollOffset=0
  elseif name=="Restore" then
    settings.fontSize=22;settings.showOriginal=true;settings.showNickname=true;settings.showTimestamp=false;settings.showChannel=true;settings.theme="native";settings.view="all";settings.showRoutine=false;settings.showCombat=false
    settings.windowWidth=nil;settings.windowHeight=nil;settings.partX=0.02;settings.partY=0.12
  else return end
  if name=="Restore" then actionFeedback="Restore";actionFeedbackUntil=ticks+2 end
  page=nil;saveSettings();render()
end
local function dragPick(p)
  if not p or drag then return end
  local resizing=resizeId~=nil and p.srcId==resizeId
  if not resizing and (not dragId or p.srcId~=dragId) then return end
  -- Resizing is an explicit corner target; moving the title still needs Alt.
  if not resizing and (type(p.kbFlags)~="number" or type(KBF_ALT)~="number" or bit.band(p.kbFlags,KBF_ALT)==0) then return end
  refreshElapsed=0
  local handle=child(resizing and "ResizeHandle" or "DragHandle")
  local ok,placement=pcall(function() return mainForm:GetPlacementPlain() end)
  if not ok or not placement then return end
  drag={kind=resizing and "resize" or "move",id=p.srcId,handle=handle,
    x=tonumber(p.posX) or 0,y=tonumber(p.posY) or 0,placement=placement,screen=screen(),
    windowWidth=settings.windowWidth,windowHeight=settings.windowHeight,
    baseHeight=settings.windowHeight or readingHeight or placement.sizeY,page=page,totalPages=totalPages}
  handle:DNDConfirmPickAttempt()
end
local function dragTo(p)
  if not drag or not p or p.srcId~=drag.id then return end
  local start=drag.placement
  local dx=((tonumber(p.posX) or drag.x)-drag.x)*drag.screen.fullVirtualSizeX/drag.screen.realSizeX
  local dy=((tonumber(p.posY) or drag.y)-drag.y)*drag.screen.fullVirtualSizeY/drag.screen.realSizeY
  if drag.kind=="resize" then
    local maxWidth=math.max(1,drag.screen.fullVirtualSizeX-start.posX-4)
    local maxHeight=math.max(1,drag.screen.fullVirtualSizeY-start.posY-4)
    settings.windowWidth=math.floor(number(start.sizeX+dx,start.sizeX,math.min(420,maxWidth),maxWidth)+0.5)
    local scale=number(settings.windowWidth/700,1,0.65,1.25)
    settings.windowHeight=math.floor(number(drag.baseHeight+dy,drag.baseHeight,math.min(160*scale,maxHeight),maxHeight)+0.5)
    render()
    return
  end
  local x=start.posX+dx
  local y=start.posY+dy
  x=math.floor(math.max(0,math.min(drag.screen.fullVirtualSizeX-start.sizeX,x)))
  y=math.floor(math.max(0,math.min(drag.screen.fullVirtualSizeY-start.sizeY,y)))
  place(mainForm,x,y,start.sizeX,start.sizeY)
end
local function dragDrop(p)
  if not drag or not p or p.srcId~=drag.id then return end
  drag.handle:DNDConfirmDropAttempt()
  local placement=mainForm:GetPlacementPlain()
  settings.partX=placement.posX/drag.screen.fullVirtualSizeX
  settings.partY=placement.posY/drag.screen.fullVirtualSizeY
  drag=nil;saveSettings();render()
end
local function dragCancel()
  if not drag then return end
  local cancelled=drag
  settings.windowWidth=cancelled.windowWidth;settings.windowHeight=cancelled.windowHeight
  page=cancelled.page;totalPages=cancelled.totalPages
  mainForm:SetPlacementPlain(cancelled.placement);drag=nil
  render()
end
local function resolutionChanged()
  if drag then pcall(function() drag.handle:DNDCancelDrag() end);dragCancel() end
  render()
end
local function enableDragging()
  dragId=child("DragHandle"):DNDRegisterGeneric(true)
  local resizeOk,registered=pcall(function() return child("ResizeHandle"):DNDRegisterGeneric(true) end)
  if resizeOk and registered~=nil and registered~=dragId then resizeId=registered
  else resizeAvailable=false;log("DISPLAY_RESIZE_UNAVAILABLE") end
  common.RegisterEventHandler(dragPick,"EVENT_DND_PICK_ATTEMPT")
  common.RegisterEventHandler(dragTo,"EVENT_DND_DRAG_TO")
  common.RegisterEventHandler(dragDrop,"EVENT_DND_DROP_ATTEMPT")
  common.RegisterEventHandler(dragCancel,"EVENT_DND_DRAG_CANCELLED")
  common.RegisterEventHandler(resolutionChanged,"EVENT_POS_CONVERTER_CHANGED")
end
local function heartbeat()
  local now=statusWallMs()
  log("HEARTBEAT|"..tostring(data.revision).."|"..(data.capture==true and "1" or "0")
    .."|"..(now and string.format("%.0f",now) or "0"))
end
local function timer()
  if CBReturnCaptureTick then CBReturnCaptureTick() end
  applyDraft()
  ticks=ticks+1;refreshElapsed=refreshElapsed+1
  updateStatus()
  if tooltipBinding and (ticks>=tooltipUntil or not nativeItem(tooltipBinding.link)) then hideItemTooltip() end
  if actionFeedback and ticks>=actionFeedbackUntil then actionFeedback=nil;render() end
  if compose.pendingId then
    if compose.elapsed<360 then
      compose.elapsed=compose.elapsed+1
      if compose.elapsed==360 then compose.state="timeout";render() end
    end
  end
  if ticks%5==0 then heartbeat() end
  -- Do not interrupt reading, changing settings, or dragging the window.
  if data.auto and refreshElapsed>=refreshSeconds and pageStart==nil and page==totalPages and not settingsOpen and (not compose.open or compose.pendingId~=nil) and not draftAttempt and not drag and not tooltipBinding then refreshElapsed=0;if compose.pendingId then saveCompose() end;refresh() end
end
local hoverOk=pcall(common.RegisterEventHandler,itemMouseover,"EVENT_VALUED_OBJECT_MOUSEOVER")
local clickOk=pcall(common.RegisterEventHandler,itemClicked,"EVENT_VALUED_OBJECT_CLICKED")
itemEventsAvailable=hoverOk and clickOk
common.RegisterReactionHandler(click,"button_click")
common.RegisterReactionHandler(function() scrollWheel(1) end,"reader_wheel_up")
common.RegisterReactionHandler(function() scrollWheel(-1) end,"reader_wheel_down")
common.RegisterReactionHandler(scrollChanged,"reader_scroll_changed")
common.RegisterReactionHandler(composeChanged,"compose_changed")
common.RegisterReactionHandler(composeEnter,"compose_enter")
common.RegisterReactionHandler(function() local w=child("ComposeInput");if w then pcall(function() w:SetFocus(false) end) end end,"compose_escape")
advEvent.RegisterEventHandler(false,timer,"EVENT_SECOND_TIMER")
local dragOk=pcall(enableDragging)
if not dragOk then dragAvailable=false;resizeAvailable=false;log("DISPLAY_DRAG_UNAVAILABLE") end
local ok=pcall(render)
if not ok then log("RENDER_FAILED") end
applyDraft()
-- Managed reload can happen before the fifth second. A load-time receipt is
-- required so the first clock acknowledgement cannot be starved by reloads.
heartbeat()
