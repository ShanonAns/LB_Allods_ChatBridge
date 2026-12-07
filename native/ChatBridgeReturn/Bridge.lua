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
-- Current-avatar preferences never downgrade a failed save to global state.
local preferenceConfig={available=type(userMods.GetAvatarConfigSection)=="function" and type(userMods.SetAvatarConfigSection)=="function"}
function preferenceConfig.read(section)
  if not preferenceConfig.available then return false,nil end
  return pcall(userMods.GetAvatarConfigSection,section)
end
function preferenceConfig.write(section,value)
  if not preferenceConfig.available then return false end
  local ok,result=pcall(userMods.SetAvatarConfigSection,section,value)
  return ok and result~=false
end
-- Twice the 80-row history window; IDs only, never private message text.
local MAX_CLEARED_IDS=math.max(160,math.min(640,(tonumber(data.historyLimit) or 80)*2))
local settings={fontSize=22,showOriginal=true,showNickname=true,showTimestamp=false,showChannel=true,theme="graphite",displayVersion=5,inlineVersion=1,clearedIds={},partX=0.02,partY=0.12,remoteRevision=0,highlightRevision=0,highlightEnabled=false,highlightKeywords={},highlightColor="gold",view="all",showRoutine=false,viewVersion=1,compact=false,provider="mymemory"}
local providerIds={"mymemory","google","free","deepseek"}
local providerNames={mymemory="MyMemory",google="Google",free="Pollinations AI",deepseek="DeepSeek"}
local function validProvider(value) return type(value)=="string" and providerNames[value]~=nil end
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
  graphite={accent="0xFF8BC6FF",muted="0xFFB1C4D6",original="0xFF95A6B8",text="0xFFEDF5FC",buttonText="0xFF172A3A"},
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
  if type(source.compact)=="boolean" then settings.compact=source.compact end
  if validProvider(source.provider) then settings.provider=source.provider end
  if validProvider(source.providerCycleCursor) then settings.providerCycleCursor=source.providerCycleCursor end
  if validProvider(source.providerRequested) and type(source.providerRequestRevision)=="string"
    and #source.providerRequestRevision<=80 and source.providerRequestRevision:match("^[%w_-]+$") then
    settings.providerRequested=source.providerRequested;settings.providerRequestRevision=source.providerRequestRevision
    settings.providerRequestElapsed=math.floor(number(source.providerRequestElapsed,0,0,90))
    settings.providerRequestStartedAtMs=number(source.providerRequestStartedAtMs,0,0,9007199254740991)
  end
  if source.providerNotice=="timeout" or source.providerNotice=="failed" then
    settings.providerNotice=source.providerNotice;settings.providerNoticeContext=nil
    local context=source.providerNoticeContext
    if type(context)=="table" and type(context.requestRevision)=="string" and #context.requestRevision>=1
      and #context.requestRevision<=80 and context.requestRevision:match("^[%w_-]+$")
      and type(context.snapshotRevision)=="string" and #context.snapshotRevision>=1
      and #context.snapshotRevision<=80 and context.snapshotRevision:match("^[%w_-]+$") then
      settings.providerNoticeContext={requestRevision=context.requestRevision,snapshotRevision=context.snapshotRevision}
    end
  end
  if type(source.theme)=="string" and themeUi[source.theme] then
    settings.theme=source.theme=="native" and source.displayVersion~=5 and "graphite" or source.theme
  end
  if source.viewVersion==1 and readingKeys[source.view] then settings.view=source.view end
  if type(source.showRoutine)=="boolean" then settings.showRoutine=source.showRoutine end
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
-- A managed reload can replace the Lua VM while retaining native widgets.
-- Restore bounded UI identities/geometry from avatar preferences in that case;
-- neither this snapshot nor the transient global contains text or textures.
local itemIconMemory=type(_G)=="table" and rawget(_G,"CBReturnItemIconMemory") or nil
if type(itemIconMemory)~="table" or itemIconMemory.schema~=1 or type(itemIconMemory.items)~="table" then
  local ok,saved=preferenceConfig.read("LB_Allods_ChatBridgeItemIcons")
  itemIconMemory=ok and type(saved)=="table" and saved or {schema=1,session="",items={}}
end
if itemIconMemory.schema~=1 or type(itemIconMemory.items)~="table" then
  itemIconMemory={schema=1,session="",items={}}
end
if type(declareGlobal)=="function" then pcall(declareGlobal,"CBReturnItemIconMemory",itemIconMemory) end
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
function compose.sync()
  local previousState,previousPending=compose.state,compose.pendingId
  if composeId(data.composeRequestId) and data.composeRequestId==compose.lastId and composeStates[data.composeState] then
    compose.state=data.composeRequestId==compose.cancelledId and "cancelled" or data.composeState
    if memory.text==nil and type(data.composeInputGbk)=="string" then
      local restored=draftBytes(data.composeInputGbk)
      if restored and #restored<=3000 then memory.text=restored end
    end
    if compose.state=="complete" or compose.state=="failed" or compose.state=="cancelled" then compose.pendingId=nil;compose.elapsed=0 end
  end
  if compose.pendingId and not data.capture then
    compose.cancelledId=compose.pendingId;compose.pendingId=nil;compose.state="cancelled";compose.elapsed=0
  end
  local changed=previousState~=compose.state or previousPending~=compose.pendingId
  if changed then saveCompose() end
  return changed
end
compose.sync()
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
    -- CP936 glyphs occupy a full cell; ordinary Latin letters and digits do
    -- not. Keep wide ASCII glyphs conservative while avoiding phantom rows.
    local units=length==2 and 1 or ((byte==77 or byte==87 or byte==109 or byte==119 or byte==64) and 1 or 0.7)
    if count>0 and count+units>columns then lines[#lines+1]=table.concat(current);current={};count=0 end
    current[#current+1]=value:sub(at,at+length-1);count=count+units;at=at+length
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
local readOk,saved=preferenceConfig.read(CONFIG_SECTION)
if readOk and saved==nil then
  -- Migrate appearance once into the current avatar's separate namespace.
  -- Never carry another avatar's hidden IDs, revisions, or message state.
  for _,section in ipairs({CONFIG_SECTION,"ChatBridgeReturnDisplay"}) do
    local oldOk,old=pcall(userMods.GetGlobalConfigSection,section)
    if oldOk and type(old)=="table" then
      saved={}
      for _,name in ipairs({"fontSize","showOriginal","showNickname","showTimestamp","showChannel","theme","displayVersion","inlineVersion","partX","partY","view","showRoutine","viewVersion","windowWidth","windowHeight"}) do saved[name]=old[name] end
      settingsMigrated=true;break
    end
  end
end
if readOk and type(saved)=="table" then
  loadSettings(saved);settingsMigrated=settingsMigrated or saved.displayVersion~=5 or saved.inlineVersion~=1 or saved.showNickname==nil or saved.showTimestamp==nil or saved.showChannel==nil or saved.theme==nil or saved.viewVersion~=1 or not readingKeys[saved.view] or saved.showRoutine==nil or saved.showCombat~=nil
  if saved.density~=nil or saved.wide~=nil or saved.hiddenChannels~=nil or saved.pendingChannels~=nil then settingsMigrated=true end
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
    compact=settings.compact,provider=settings.provider,providerCycleCursor=settings.providerCycleCursor,providerRequested=settings.providerRequested,
    providerRequestRevision=settings.providerRequestRevision,providerRequestElapsed=settings.providerRequestElapsed,
    providerRequestStartedAtMs=settings.providerRequestStartedAtMs,providerNotice=settings.providerNotice,providerNoticeContext=settings.providerNoticeContext,
    view=settings.view,showRoutine=settings.showRoutine,viewVersion=settings.viewVersion,
    remoteRevision=settings.remoteRevision,inlineVersion=settings.inlineVersion,
    clearedIds=settings.clearedIds,windowWidth=settings.windowWidth,windowHeight=settings.windowHeight,
  }
  saveFailed=not preferenceConfig.write(CONFIG_SECTION,clean)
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
local providerControl={timeout=90}
providerControl.request=validProvider(settings.providerRequested) and type(settings.providerRequestRevision)=="string"
  and {provider=settings.providerRequested,revision=settings.providerRequestRevision,
    elapsed=settings.providerRequestElapsed or 0,startedAtMs=settings.providerRequestStartedAtMs} or nil
function providerControl.clear(notice)
  local request=providerControl.request
  -- An expired request is unlocked, but retain its receipt identity so a late
  -- acknowledgement can remove its warning without another provider change.
  settings.providerNoticeContext=notice and request and {requestRevision=request.revision,snapshotRevision=data.revision} or nil
  providerControl.request=nil;settings.providerRequested=nil;settings.providerRequestRevision=nil
  settings.providerRequestElapsed=nil;settings.providerRequestStartedAtMs=nil;settings.providerNotice=notice
  saveSettings()
end
function providerControl.nextProvider()
  -- Cycle through choices, including a rejected choice, without changing the
  -- separately displayed helper-confirmed service until its receipt arrives.
  local cursor=validProvider(settings.providerCycleCursor) and settings.providerCycleCursor or settings.provider
  local index=1;for position,value in ipairs(providerIds) do if value==cursor then index=position;break end end
  return providerIds[index%#providerIds+1]
end
local function sendProviderRequest(request)
  if type(request)~="table" or not validProvider(request.provider) or type(request.revision)~="string"
    or #request.revision<1 or #request.revision>80 or not request.revision:match("^[%w_-]+$") then return false end
  return pcall(function() common.LogInfo("common","CBRETURN|PROVIDER|"..request.revision.."|"..request.provider) end)
end
if providerControl.request then sendProviderRequest(providerControl.request) end
local actionFeedback,actionFeedbackUntil=nil,0
local refreshSeconds=math.floor(number(data.refreshSeconds,3,2,60))
local drag,dragId,resizeId,dragAvailable=nil,nil,nil,true
local resizeAvailable=true
local layoutScale=1
local readingHeight=nil
local pageRows=6
local scrollOffset=0 -- 0 is the newest/bottom position; larger values are older.
local maxScrollOffset=0
local pageStart=nil -- restored reader anchor; wheel/slider use continuous scrolling.
local scrollSlider=nil
local scrollVisible,scrollSyncing=false,false
local scrollPosition=0

local reader
local function formatTimestamp(value)
  value=tonumber(value)
  local osLib=rawget(_G,"os")
  if not safeInteger(value,0) or value==0 or type(osLib)~="table" or type(osLib.date)~="function" then return "" end
  local ok,text=pcall(osLib.date,"%H:%M",math.floor(value/1000))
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
  if reader then reader.restore=false end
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
-- Interface labels remain readable when the player narrows the reader. Chat
-- text keeps its own saved font preset and proportional resizing behavior.
local function uiFont(size,minimum) return math.max(minimum or 14,scaledFont(size+2)) end
local function uiTextSize(size,minimum) return uiFont(size,minimum)/layoutScale end
local function label(name,text,size,color)
  local w=child(name)
  if not w then return false end
  local minimum=(name=="ReaderTitle" or name=="SettingsTitle" or name=="ComposeTitle") and 18 or name=="Title" and 16 or name=="BrandGlyph" and 18 or name=="BrandSubtitle" and 11 or 14
  local font=name:match("^Line%d+$") and scaledFont(size or 14) or uiFont(size or 14,minimum)
  pcall(function() w:SetTextStyle{multiline=true,wrapText=not (name:match("^Line%d+$") or name:match("^Status%d*$")),ellipsis=false} end)
  w:SetFormat(ws("<header color='"..(color or "0xFFE9E3D5").."' alignx='left' fontsize='"..font.."' shadow='1'><r name='value' parsing='no'/></header>"))
  w:SetVal("value",ws(text));w:Show(true)
  return true
end
local function button(name,text,visible,color)
  local w=child(name)
  if not w then return end
  local flatTabs={ViewAll=true,ViewPlayers=true,ViewSystem=true,ViewNpc=true,ViewCombat=true,
    ReaderAllChannels=true,ReaderParty=true,ReaderGuild=true,ReaderWhisper=true,ReaderSearch=true,ReaderTools=true}
  local flat=flatTabs[name]==true
  local selected=flat and (readingButtons[name] and settings.view==readingButtons[name]
    or name=="ReaderAllChannels" and reader.filter=="all"
    or name=="ReaderParty" and reader.filter=="party"
    or name=="ReaderGuild" and reader.filter=="guild"
    or name=="ReaderWhisper" and reader.filter=="whisper"
    or name=="ReaderSearch" and reader.query~="")
  -- Button:SetVariant is the documented zero-based API. Each palette has
  -- real local normal/hover/pressed layers instead of a text-only tint.
  local variant=0
  for _,theme in ipairs(themeOrder) do if theme.key==settings.theme then variant=theme.variant end end
  if flat then variant=7+variant end
  -- The notification keeps a dark pill so gold remains readable in every palette.
  if name=="ReaderUnread" then variant=6 end
  pcall(function() w:SetVariant(variant) end)
  local colors=uiColors()
  local textColor=color or (flat and (selected and colors.accent or colors.muted) or colors.buttonText or "0xFFF4E8D9")
  local fontSize=(flat or name=="ReaderUnread") and math.max(15,scaledFont(15)) or math.max(15,scaledFont(17))
  pcall(function() w:SetTextAttributes(false,ws(""),{[ws("fontsize")]=tostring(fontSize),[ws("color")]=textColor}) end)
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
local itemIcons={pool={},poolCount=0,pending={},images={},styles={},liveByKey={},
  marker=bytes("BFDA"),gap=bytes("A1A1")}
local ITEM_ICON_FRAME_EVENT="SCRIPT_LOCAL_CHATBRIDGE_ITEM_ICON_FRAME"
local itemDiag={lastGate="",identityFails=0,textureFails=0,registerFails=0,createFails=0,queueFails=0,stageSeen={},frameCalls=0,frameProcessed=0,frameDrawn=0,frameMetricSkip=0,frameHiddenSkip=0,frameIdentitySkip=0,frameBoundsSkip=0,frameErrors=0,frameReportPending=false,geometrySamples=0,geometryKey=nil,geometryForKey=0}
local function iconDiag(key)
  if key~=itemDiag.lastGate then itemDiag.lastGate=key;log("ICON_PIPE|"..key) end
end
-- Emit each fixed pipeline milestone at most once per script load. Arguments
-- are internal stage constants only; never include item IDs, names or text.
local function iconStage(stage)
  if not itemDiag.stageSeen[stage] then itemDiag.stageSeen[stage]=true;log("ICON_PIPE|"..stage) end
end
function itemIcons.safeCall(stage,callback,...)
  local ok,result=pcall(callback,...)
  if not ok then
    local field="guard_"..stage
    itemDiag[field]=(itemDiag[field] or 0)+1
    if itemDiag[field]<=3 then log("ICON_PIPE|"..stage.."_failed") end
  end
  return ok,result
end
local function unregisterItemIconFrame()
  if not itemIcons.registered then return end
  -- The core advEvent dispatcher owns the native frame callback. Remove only
  -- this handler; UnRegisterFrameHandler is global and can stop other addons.
  pcall(function()
    advEvent.UnRegisterEventHandler(itemIcons,itemIcons.onFrame,ITEM_ICON_FRAME_EVENT,nil,{frame=true})
  end)
  itemIcons.registered=false
end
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
local function nativeItem(link,clocks)
  if link and link.kind==2 then return reader and reader.medal and reader.medal(link) or false end
  if not link or type(mission)~="table" or type(itemLib)~="table"
    or type(mission.GetWorldTimeMs)~="function" or type(mission.GetPlayTimeMs)~="function"
    or type(itemLib.IsItem)~="function" or type(itemLib.GetValuedObject)~="function"
    or type(VAL_OBJ_TYPE_ITEM)~="number" then return false end
  local worldOk,playOk,world,play
  if clocks then worldOk,playOk,world,play=true,true,clocks.world,clocks.play
  else worldOk,world=pcall(mission.GetWorldTimeMs);playOk,play=pcall(mission.GetPlayTimeMs) end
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
  if readOk and kind==VAL_OBJ_TYPE_ITEM and id==link.id
    and type(name)=="string" and unbracket(name)==link.name then return object end
  return false
end
-- Icon measurement widgets use TextViewSafe's partial style table. The reader
-- has already inserted explicit line breaks using its own column layout, and
-- icon placement counts those breaks. Disable a second native auto-wrap pass
-- so the renderer cannot move glyphs to an untracked physical line. Apply the
-- style before binding values because changing it recreates valued text.
-- Native resources default to top alignment; avoid rebuilding probes per frame.
function itemIcons.setTextStyle(widget,multiline,size)
  local previous=itemIcons.styles[widget]
  if previous and previous.multiline==multiline and previous.size==size then return end
  local style={multiline=multiline,wrapText=false,ellipsis=false}
  if multiline then style.lineSpacing=size end
  widget:SetTextStyle(style)
  itemIcons.styles[widget]={multiline=multiline,size=size}
end
function itemIcons.lineStep(size,converter)
  -- WidgetTextStyle.lineSpacing is documented in real pixels, whereas
  -- WidgetPlacement and INTERNAL smart dimensions use virtual coordinates.
  local value=converter or screen()
  return size*value.fullVirtualSizeY/value.realSizeY
end
-- Official TextureId -> SimpleTexture widgets. The fullwidth gap participates
-- in wrapping; a native text probe measures its prefix after a rendered frame.
-- Only opaque row/item identities and numeric geometry survive managed reloads.
function itemIcons.stableGameSession(value)
  if type(value)~="string" or #value>64 then return false end
  local epoch,generation,serial=value:match("^g%-(%d+)%-(%d+)%-(%d+)$")
  return decimalInteger(epoch,0)~=nil and decimalInteger(generation,1)~=nil and decimalInteger(serial,1)~=nil
end
function itemIcons.validIconKey(value)
  return type(value)=="string" and #value>0 and #value<=1024
    and not value:find("[^%w_:|%-]")
end
function itemIcons.validSignature(value)
  if type(value)~="table" or type(value.prefixHash)~="string" or #value.prefixHash>48
    or not value.prefixHash:match("^[%d:]+$") then return false end
  for _,field in ipairs({"x","y","w","h","font","line"}) do
    local number=value[field]
    if type(number)~="number" or number~=number or math.abs(number)>10000 then return false end
  end
  return value.w>0 and value.h>0 and value.font>=8 and value.font<=64
    and value.line>=1 and value.line<=32 and value.line%1==0
end
function itemIcons.prefixFingerprint(value,style)
  -- Two bounded rolling hashes retain no chat text while detecting changed
  -- line prefixes or channel styles that would move a still-visible icon.
  local first,second=17,29
  for index=1,#value do
    local byte=value:byte(index)
    first=(first*65599+byte)%4294967291
    second=(second*131+byte)%4294967279
  end
  style=type(style)=="string" and style or ""
  for index=1,#style do
    local byte=style:byte(index)
    first=(first*65599+byte)%4294967291
    second=(second*131+byte)%4294967279
  end
  return #value..":"..#style..":"..string.format("%.0f",first)..":"..string.format("%.0f",second)
end
function itemIcons.signature(widget,prefix,physicalLine,size,style)
  -- Signatures and frame placement both use the resolved line rectangle. The
  -- plain placement may still contain requested/alignment values that differ
  -- from the rectangle the text renderer actually laid out.
  local p=widget:GetSmartPlacementPlain()
  if type(p)~="table" or type(p.posX)~="number" or type(p.posY)~="number"
    or type(p.sizeX)~="number" or type(p.sizeY)~="number" then return nil end
  local value={x=p.posX,y=p.posY,w=p.sizeX,h=p.sizeY,font=size,line=physicalLine,
    prefixHash=itemIcons.prefixFingerprint(prefix,style)}
  return itemIcons.validSignature(value) and value or nil
end
function itemIcons.sameSignature(left,right)
  if not itemIcons.validSignature(left) or not itemIcons.validSignature(right) then return false end
  return left.prefixHash==right.prefixHash and left.font==right.font and left.line==right.line
    and math.abs(left.x-right.x)<0.01 and math.abs(left.y-right.y)<0.01
    and math.abs(left.w-right.w)<0.01 and math.abs(left.h-right.h)<0.01
end
function itemIcons.identity(piece,side,ordinal,link)
  local row=piece and piece.readerRow
  if type(row)~="table" or (side~="translated" and side~="original")
    or type(ordinal)~="number" or ordinal<1 or ordinal%1~=0 or type(link)~="table"
    or not safeInteger(link.kind,1) or not safeInteger(link.id,0)
    or not safeInteger(link.world,0) or not safeInteger(link.play,0) then return nil end
  local sourceId=row.sourceId
  if type(sourceId)~="string" or #sourceId<1 or #sourceId>100 or not sourceId:match("^[%w_:%-]+$") then
    sourceId=type(row.id)=="string" and #row.id>=1 and #row.id<=96
      and row.id:match("^[%w_:%-]+$") and row.id or nil
  end
  if not sourceId then return nil end
  local rowId=type(row.id)=="string" and #row.id>=1 and #row.id<=96
    and row.id:match("^[%w_:%-]+$") and row.id or sourceId
  -- Older retained rows can lack the capture's game-session field. The item
  -- link's validated world/play clock pair still scopes this opaque key to the
  -- same live game epoch, while sourceId/rowId stay stable across refreshes.
  local session=itemIcons.stableGameSession(row.session) and row.session
    or "clock-"..tostring(link.world-link.play)
  local fields={session,sourceId,rowId,tostring(piece.readerPart or 1),side,
    tostring(link.first or ordinal),tostring(link.kind),tostring(link.id),tostring(link.world),tostring(link.play)}
  local encoded={}
  for index,value in ipairs(fields) do encoded[index]=#value..":"..value end
  local key=table.concat(encoded,"|")
  return itemIcons.validIconKey(key) and key or nil
end
function itemIcons.iconChildrenReset()
  for index=1,768 do
    local icon,measure=child("ItemIcon"..index),child("ItemIconMeasure"..index)
    if not icon and not measure then break end
    if icon then pcall(function() icon:Show(false);icon:SetBackgroundTexture(nil) end) end
    if measure then pcall(function() measure:Show(false) end) end
  end
end
function itemIcons.snapshot()
  local items={}
  if itemIcons.stableGameSession(itemIcons.currentSession or "") then
    for index=1,itemIcons.poolCount do
      local slot=itemIcons.pool[index]
      if slot and slot.visible and itemIcons.validIconKey(slot.liveKey) and itemIcons.validSignature(slot.signature) then
        local sig=slot.signature
        items[index]={index=index,key=slot.liveKey,signature={x=sig.x,y=sig.y,w=sig.w,h=sig.h,
          font=sig.font,line=sig.line,prefixHash=sig.prefixHash}}
      end
    end
  end
  itemIconMemory.schema=1
  itemIconMemory.session=itemIcons.stableGameSession(itemIcons.currentSession or "") and itemIcons.currentSession or ""
  itemIconMemory.items=items
end
function itemIcons.persist()
  -- Called only at the reload boundary, never from the bounded frame callback.
  -- snapshot() constructs an allowlisted, userdata-free table; do not persist
  -- native texture handles or the queues that also reference chat text.
  itemIcons.snapshot()
  return preferenceConfig.write("LB_Allods_ChatBridgeItemIcons",
    {schema=1,session=itemIconMemory.session,items=itemIconMemory.items})
end
function itemIcons.restore(session)
  if itemIcons.restored and itemIcons.restoredSession==session then return end
  itemIcons.restored=true;itemIcons.restoredSession=session or ""
  itemIcons.pool={};itemIcons.poolCount=0;itemIcons.liveByKey={}
  local saved=itemIconMemory.items
  local cacheValid=itemIcons.stableGameSession(session or "") and itemIconMemory.schema==1
    and itemIconMemory.session==session and type(saved)=="table"
  local savedCount,savedMax=0,0
  if cacheValid then
    for index in pairs(saved) do
      if type(index)~="number" or index<1 or index>768 or index%1~=0 then cacheValid=false;break end
      savedCount=savedCount+1;savedMax=math.max(savedMax,index)
    end
  end
  local accepted={}
  if cacheValid then
    for index,entry in pairs(saved) do
      if type(entry)~="table" or type(entry.index)~="number" or entry.index~=index
        or entry.index<1 or entry.index>768 or entry.index%1~=0
        or not itemIcons.validIconKey(entry.key) or not itemIcons.validSignature(entry.signature) or accepted[entry.key] then
        cacheValid=false;break
      end
      accepted[entry.key]=index
    end
  end
  if not cacheValid then
    itemIconMemory.session=itemIcons.stableGameSession(session or "") and session or ""
    itemIconMemory.items={}
    itemIcons.iconChildrenReset()
  end
  for index=1,768 do
    local icon,measure=child("ItemIcon"..index),child("ItemIconMeasure"..index)
    if not icon and not measure then break end
    if icon and measure then
      local slot={icon=icon,measure=measure,index=index}
      itemIcons.pool[index]=slot;itemIcons.poolCount=index
      local entry=cacheValid and saved[index] or nil
      if entry and entry.index==index then
        -- A name/cache hit alone cannot prove that the native form survived.
        -- Check the real layer too: recreated children start without a texture.
        local textureOk,texture=pcall(function() return icon:GetBackgroundTexture() end)
        local visibleOk,visible=pcall(function() return icon:IsVisibleEx() end)
        slot.liveKey=entry.key;slot.signature=entry.signature
        slot.visible=textureOk and texture~=nil and visibleOk and visible==true
        slot.needsTextureBind=not textureOk or texture==nil
        itemIcons.liveByKey[entry.key]=slot
      else
        pcall(function() icon:Show(false);measure:Show(false);icon:SetBackgroundTexture(nil) end)
      end
    else
      if icon then pcall(function() icon:Show(false);icon:SetBackgroundTexture(nil) end) end
      if measure then pcall(function() measure:Show(false) end) end
    end
  end
end
function itemIcons.clear()
  unregisterItemIconFrame()
  itemIcons.wait=1;itemIcons.next=1
  itemIcons.pending={};itemIcons.images={};itemIcons.used=0;itemIcons.nextSlot=1
  itemIcons.expected={};itemIcons.claimed={};itemIcons.claimedKeys={}
  itemIcons.enabled=false;itemIcons.clocks=nil
  itemDiag.frameCalls=0;itemDiag.frameProcessed=0;itemDiag.frameDrawn=0
  itemDiag.frameMetricSkip=0;itemDiag.frameHiddenSkip=0;itemDiag.frameIdentitySkip=0
  itemDiag.frameBoundsSkip=0;itemDiag.frameErrors=0;itemDiag.frameReportPending=false
  -- Texture rendering only needs the official frame dispatcher; hover/click
  -- registration is optional and must not suppress visible item icons.
  local advTable=type(advEvent)=="table"
  local frameRegister=advTable and type(advEvent.RegisterEventHandler)=="function"
  local frameUnregister=advTable and type(advEvent.UnRegisterEventHandler)=="function"
  local canCreate=type(mainForm.CreateChildByDesc)=="function"
  local metric,template=child("ItemIconMetric"),child("ItemIconTemplate")
  local clockOk,world,play=pcall(function() return mission.GetWorldTimeMs(),mission.GetPlayTimeMs() end)
  if frameRegister and canCreate then
    local metricOk=metric and type(metric.GetSmartPlacementPlain)=="function"
    if metricOk and template and clockOk and safeInteger(world,0) and safeInteger(play,0) and world>=play then
      itemIcons.enabled=true;itemIcons.clocks={world=world,play=play}
    end
  end
  iconDiag("GATE|events="..(itemEventsAvailable and "1" or "0")..
    "|advR="..(frameRegister and "1" or "0")..
    "|advU="..(frameUnregister and "1" or "0")..
    "|create="..(canCreate and "1" or "0")..
    "|metric="..(metric and "1" or "0")..
    "|template="..(template and "1" or "0")..
    "|clock="..(clockOk and "1" or "0")..
    "|enabled="..(itemIcons.enabled and "1" or "0"))
  for _,slot in ipairs(itemIcons.pool) do
    pcall(function() slot.measure:Show(false) end)
    if not slot.liveKey then pcall(function() slot.icon:Show(false);slot.icon:SetBackgroundTexture(nil) end) end
  end
  local base=child("ItemIconMetric");if base then base:Show(false) end
end
function itemIcons.drop(slot)
  local key=slot.liveKey
  if key and itemIcons.liveByKey[key]==slot then itemIcons.liveByKey[key]=nil end
  slot.liveKey=nil;slot.signature=nil;slot.needsTextureBind=false
end
function itemIcons.retire(slot,skipSnapshot)
  itemIcons.drop(slot)
  pcall(function() slot.icon:Show(false);slot.icon:SetBackgroundTexture(nil);slot.measure:Show(false) end)
  if not skipSnapshot then itemIcons.snapshot() end
end
function itemIcons.reset(session)
  -- A managed reload starts with an empty reader session. Keep the current
  -- slot snapshot only when session discovery confirms it belongs to that
  -- same game session; a real rollover still clears every old child.
  local preserve=itemIcons.stableGameSession(session or "") and itemIconMemory.schema==1
    and itemIconMemory.session==session and type(itemIconMemory.items)=="table"
  itemIcons.clear()
  if not preserve then itemIcons.iconChildrenReset() end
  itemIcons.pool={};itemIcons.poolCount=0;itemIcons.liveByKey={}
  itemIcons.expected={};itemIcons.claimed={};itemIcons.claimedKeys={}
  itemIcons.restored=false;itemIcons.restoredSession=nil
  itemIcons.currentSession=preserve and session or ""
  if not preserve then itemIconMemory.session="";itemIconMemory.items={} end
end
function itemIcons.setExpected(pieces,startIndex,count,enabled)
  itemIcons.expected={}
  if not enabled then return end
  local finish=math.min(#pieces,startIndex+count-1)
  for index=startIndex,finish do
    local piece=pieces[index]
    for _,entry in ipairs({{"translated",piece.runs or {}},{"original",piece.originalRuns or {}}}) do
      local ordinal=0
      for _,run in ipairs(entry[2]) do
        if run.icon==true and run.link then
          ordinal=ordinal+1
          local key=itemIcons.identity(piece,entry[1],ordinal,run.link)
          if key then itemIcons.expected[key]=true end
        end
      end
    end
  end
end
function itemIcons.iconChildrenCreate(index)
  local ok,result=pcall(function()
    -- Official WidgetCore indexes a new child under its resource name.
    -- Name the clone during creation, before WidgetCore registers it.
    local iconName,measureName="ItemIcon"..index,"ItemIconMeasure"..index
    local icon=child(iconName) or mainForm:CreateChildByDesc(child("ItemIconTemplate"):GetWidgetDesc(),false,iconName)
    local measure=child(measureName) or mainForm:CreateChildByDesc(child("ItemIconMetric"):GetWidgetDesc(),false,measureName)
    return {icon=icon,measure=measure,index=index}
  end)
  if not ok then return nil end
  result.index=index;itemIcons.pool[index]=result;itemIcons.poolCount=math.max(itemIcons.poolCount,index)
  return result
end
function itemIcons.allocate()
  for index=1,itemIcons.poolCount do
    local slot=itemIcons.pool[index]
    if slot and not itemIcons.claimed[slot] and not slot.liveKey then
      itemIcons.claimed[slot]=true;return slot
    end
  end
  for index=1,itemIcons.poolCount do
    local slot=itemIcons.pool[index]
    if slot and not itemIcons.claimed[slot] and not itemIcons.expected[slot.liveKey or ""] then
      itemIcons.claimed[slot]=true;itemIcons.retire(slot);return slot
    end
  end
  local index=itemIcons.poolCount+1
  if index>768 then return nil end
  local slot=itemIcons.iconChildrenCreate(index)
  if slot then itemIcons.claimed[slot]=true end
  return slot
end
function itemIcons.finishRender()
  for _,slot in ipairs(itemIcons.pool) do
    if not itemIcons.claimed[slot] then itemIcons.retire(slot) end
  end
  itemIcons.snapshot()
end
function itemIcons.onFrame()
  itemDiag.frameCalls=itemDiag.frameCalls+1
  if itemIcons.wait>0 then itemIcons.wait=itemIcons.wait-1;return end
  local base=child("ItemIconMetric")
  local baseOk,baseRect=pcall(function() return base:GetSmartPlacementPlain() end)
  -- Resolve queued probes in a bounded batch after that frame's text layout
  -- settles. Reused icons stay visible until their fresh placement is ready.
  if not itemIcons.pending[itemIcons.next] then
    if base then pcall(function() base:Show(false) end) end
    unregisterItemIconFrame();itemIcons.pending={};return
  end
  local converter=screen()
  local processed=0
  -- Each record performs native text and item queries. Keep a small bounded
  -- batch for the SDK's 3ms frame-handler budget, even for item-heavy rows.
  while processed<8 and itemIcons.pending[itemIcons.next] do
    local record=itemIcons.pending[itemIcons.next]
    itemIcons.next=itemIcons.next+1
    processed=processed+1
    itemDiag.frameProcessed=itemDiag.frameProcessed+1
    local slot=record.slot
    local placed=false
    local failure=""
    local ok=pcall(function()
      local rect=slot.measure:GetSmartPlacementPlain()
      local plain=record.widget:GetPlacementPlain()
      local p=record.widget:GetSmartPlacementPlain()
      if not baseOk or type(baseRect)~="table" or type(rect)~="table"
        or type(rect.sizeX)~="number" or type(baseRect.sizeX)~="number" or type(baseRect.sizeY)~="number"
        or type(p)~="table" or type(p.posX)~="number" or type(p.posY)~="number"
        or type(p.sizeX)~="number" or type(p.sizeY)~="number"
        or type(plain)~="table" or type(plain.posX)~="number" or type(plain.posY)~="number"
        or type(plain.sizeX)~="number" or type(plain.sizeY)~="number"
        or baseRect.sizeX<4 then
        itemDiag.frameMetricSkip=itemDiag.frameMetricSkip+1;failure="metric";return
      end
      if not itemIcons.expected[record.key] then failure="stale";return end
      if not record.widget:IsVisibleEx() then itemDiag.frameHiddenSkip=itemDiag.frameHiddenSkip+1;failure="hidden";return end
      if not nativeItem(record.link) then itemDiag.frameIdentitySkip=itemDiag.frameIdentitySkip+1;failure="identity";return end
      local advance=rect.sizeX-baseRect.sizeX
      local lineStep=itemIcons.lineStep(record.size,converter)
      local gap=math.max(1,math.floor(math.min(baseRect.sizeX,lineStep)*0.06+0.5))
      local size=math.floor(math.min(lineStep*0.88,baseRect.sizeX-2*gap)+0.5)
      -- Smart placement describes the widget, not the text's ink origin.
      -- The probe has INTERNAL X but DEFAULT Y: its smart height is the
      -- deliberately generous measuring container, never a glyph height.
      -- Center within the fixed text line after converting its pixel step.
      local x=math.floor((p.posX-plain.posX)+advance+gap+0.5)
      local rowOffsetY=p.posY-plain.posY
      local y=math.floor(rowOffsetY+(record.physicalLine-1)*lineStep+(lineStep-size)/2+0.5)
      if advance~=advance or size<2 or x<0 or x+size>plain.sizeX or y<0 or y+size>plain.sizeY then
        itemDiag.frameBoundsSkip=itemDiag.frameBoundsSkip+1;failure="bounds";return
      end
      local target={alignX=WIDGET_ALIGN_LOW,alignY=WIDGET_ALIGN_LOW,
        posX=plain.posX+x,posY=plain.posY+y,sizeX=size,sizeY=size}
      -- Avoid redundant native placement writes, while including both anchors
      -- in the comparison. Older pooling compared only numeric geometry and
      -- could keep a stale alignment that displaced a reused icon.
      local current=slot.icon:GetPlacementPlain()
      if type(current)~="table" or current.alignX~=target.alignX or current.alignY~=target.alignY
        or current.posX~=target.posX or current.posY~=target.posY
        or current.sizeX~=target.sizeX or current.sizeY~=target.sizeY then
        slot.icon:SetPlacementPlain(target)
      end
      -- Keep a small, privacy-safe sample of resolved geometry for live scale
      -- diagnosis. No chat text, item names, IDs, or link keys are emitted.
      if itemDiag.geometrySamples<12 then
        local deviceX=converter.realSizeX/converter.fullVirtualSizeX
        local deviceY=converter.realSizeY/converter.fullVirtualSizeY
        local geometryKey=table.concat({
          string.format("%.3f",layoutScale),string.format("%.3f",deviceX),
          string.format("%.3f",deviceY),string.format("%.2f",p.sizeX),
          string.format("%.2f",p.sizeY)},":")
        if itemDiag.geometryKey~=geometryKey then
          itemDiag.geometryKey=geometryKey;itemDiag.geometryForKey=0
        end
        if itemDiag.geometryForKey<2 then
          local function number(value)
            return type(value)=="number" and string.format("%.2f",value) or "na"
          end
          itemDiag.geometryLines=itemDiag.geometryLines or {}
          itemDiag.geometryLines[#itemDiag.geometryLines+1]="ICON_PIPE|GEOM|layout="..number(layoutScale)..
            "|device="..number(deviceX)..","..number(deviceY)..
            "|side="..(record.side=="original" and "original" or "translated")..
            "|line="..record.physicalLine.."|font="..record.size..
            "|plain="..number(plain.posX)..","..number(plain.posY)..","..
              number(plain.sizeX)..","..number(plain.sizeY)..
            "|smart="..number(p.posX)..","..number(p.posY)..","..
              number(p.sizeX)..","..number(p.sizeY)..
            "|probe="..number(rect.posX)..","..number(rect.posY)..","..
              number(rect.sizeX)..","..number(rect.sizeY)..
            "|rowOffsetY="..number(rowOffsetY).."|lineStep="..number(lineStep)..
            "|base="..number(baseRect.posX)..","..number(baseRect.posY)..","..
              number(baseRect.sizeX)..","..number(baseRect.sizeY)..
            "|advance="..number(advance).."|lineY="..number(y)..
            "|target="..number(target.posX)..","..number(target.posY)..","..number(size)
          itemDiag.geometryForKey=itemDiag.geometryForKey+1
          itemDiag.geometrySamples=itemDiag.geometrySamples+1
        end
      end
      local visibleOk,visible=pcall(function() return slot.icon:IsVisibleEx() end)
      if not visibleOk or not visible then slot.icon:Show(true) end
      slot.visible=true;placed=true
    end)
    pcall(function() slot.measure:Show(false) end)
    if not ok then itemDiag.frameErrors=itemDiag.frameErrors+1;failure="error" end
    if placed then
      local signatureOk,resolvedSignature=pcall(itemIcons.signature,record.widget,record.prefix,record.physicalLine,record.size,record.style)
      slot.liveKey=record.key
      slot.signature=signatureOk and itemIcons.validSignature(resolvedSignature) and resolvedSignature or record.signature
      slot.visible=true
      if record.key then itemIcons.liveByKey[record.key]=slot end
      itemDiag.frameDrawn=itemDiag.frameDrawn+1
    else
      itemIcons.retire(slot,true)
    end
  end
  itemIcons.snapshot()
  if not itemIcons.pending[itemIcons.next] then
    if base then pcall(function() base:Show(false) end) end
    unregisterItemIconFrame();itemIcons.pending={}
  end
end
-- Layout considers metadata only; native item/texture lookups happen after
-- pagination, for visible runs only. A render-local cache shares identities
-- across messages without keeping userdata or trusting a prior login.
function itemIcons.candidate(link)
  local clocks=itemIcons.clocks
  return itemIcons.enabled and clocks and link and link.kind==1
    and clocks.world>=link.world and clocks.play>=link.play
    and math.abs((clocks.world-clocks.play)-(link.world-link.play))<=2000
end
function itemIcons.image(link)
  if not itemIcons.candidate(link) then return nil end
  iconStage("candidate=1")
  local key=tostring(link.id)..":"..link.name
  if itemIcons.images[key]~=nil then return itemIcons.images[key] or nil end
  local object=nativeItem(link,itemIcons.clocks)
  if not object then
    iconStage("identity=0")
    itemDiag.identityFails=itemDiag.identityFails+1
    if itemDiag.identityFails<=3 then log("ICON_PIPE|identity=0|n="..itemDiag.identityFails) end
    itemIcons.images[key]=false;return nil
  end
  iconStage("identity=1")
  local ok,texture=pcall(function() return object:GetImage() end)
  if not ok or not texture then
    iconStage("texture=0")
    itemDiag.textureFails=itemDiag.textureFails+1
    if itemDiag.textureFails<=3 then log("ICON_PIPE|texture=0|n="..itemDiag.textureFails) end
    itemIcons.images[key]=false;return nil
  end
  iconStage("texture=1")
  if not itemIcons.registered then
    local registered=pcall(function()
      advEvent.RegisterEventHandler(itemIcons,itemIcons.onFrame,ITEM_ICON_FRAME_EVENT,nil,{frame=true})
    end)
    if not registered then
      iconStage("frame_register=0")
      itemDiag.registerFails=itemDiag.registerFails+1
      if itemDiag.registerFails<=3 then log("ICON_PIPE|frame_register=0|n="..itemDiag.registerFails) end
      itemIcons.images[key]=false;return nil
    end
    itemIcons.registered=true
  end
  iconStage("frame_register=1")
  itemIcons.images[key]=texture;return texture
end
function itemIcons.queue(widget,run,prefix,physicalLine,size,key,signature,style,side)
  if not itemIcons.validIconKey(key) or not itemIcons.validSignature(signature) or itemIcons.claimedKeys[key] then return false end
  -- Metadata bound: 32 objects x original/translation x 12 visible pieces.
  if itemIcons.used>=768 then return false end
  itemIcons.used=itemIcons.used+1
  itemIcons.claimedKeys[key]=true
  local slot=itemIcons.liveByKey[key]
  if slot and itemIcons.claimed[slot] then slot=nil end
  if slot then
    itemIcons.claimed[slot]=true
    -- Re-measure after each managed refresh so the frame callback sees the
    -- final native layout, even when the pre-frame signature still looks old.
    -- Keep the existing texture bound; only the callback may move/show it.
    if slot.liveKey==key and not slot.needsTextureBind then
      local visibleOk,visible=pcall(function() return slot.icon:IsVisibleEx() end)
      if visibleOk and not visible then slot.visible=false end
    end
  else
    slot=itemIcons.allocate()
    if not slot then itemIcons.claimedKeys[key]=nil;return false end
  end
  iconStage("widget=1")
  local queueStep="texture"
  local ok=pcall(function()
    -- TextureId implements ResourceId.__eq in the official API. Compare the
    -- native resource, not a Lua wrapper address or a saved "already bound" flag.
    -- Unchanged layers stay attached; recreated/cleared/changed layers recover.
    local textureOk,texture=pcall(function() return slot.icon:GetBackgroundTexture() end)
    if not textureOk or texture~=run.icon then slot.icon:SetBackgroundTexture(run.icon) end
    slot.needsTextureBind=false
    local metricValue="<r name='value' parsing='no'/>"
    if style then metricValue="<rs class='channel_style'>"..metricValue.."</rs>" end
    local formatText="<header color='0x00FFFFFF' alignx='left' fontsize='"..size.."' shadow='1'>"..metricValue.."</header>"
    local plainFormatText="<header color='0x00FFFFFF' alignx='left' fontsize='"..size.."' shadow='1'><r name='value' parsing='no'/></header>"
    queueStep="measure_placement"
    -- The resource owns INTERNAL X sizing; only place the probe and size Y.
    -- An allocated row width must never be used as the prefix text width.
    slot.measure:SetPlacementPlain({alignX=WIDGET_ALIGN_LOW,alignY=WIDGET_ALIGN_LOW,posX=0,posY=0,sizeY=size*2+8})
    queueStep="measure_style"
    itemIcons.setTextStyle(slot.measure,false)
    queueStep="measure_format"
    slot.measure:SetFormat(ws(formatText))
    local metricClassOk=not style or pcall(function() slot.measure:SetClassVal("channel_style",style) end)
    queueStep="measure_value"
    -- The probe is intentionally single-line (wrapText=false). Measure only
    -- the current explicit line; carrying earlier lines into its width makes
    -- the horizontal delta include text that is above the item link.
    local linePrefix=prefix:match(".*\n(.*)$") or prefix
    slot.measure:SetVal("value",ws(linePrefix..itemIcons.marker))
    -- Keep this widget in the layout tree for native INTERNAL sizing, but
    -- suppress its entire raster (including shadows and channel_style text)
    -- before Show(true). SetFade is the official Widget opacity API. The
    -- probe still follows the same Show/Reposition measurement path.
    queueStep="measure_fade"
    slot.measure:SetFade(0)
    queueStep="measure_show"
    slot.measure:Show(true)
    queueStep="measure_reposition"
    slot.measure:Reposition()
    local base=child("ItemIconMetric")
    queueStep="base_placement"
    base:SetPlacementPlain({alignX=WIDGET_ALIGN_LOW,alignY=WIDGET_ALIGN_LOW,posX=0,posY=0,sizeY=size*2+8})
    queueStep="base_style"
    itemIcons.setTextStyle(base,false)
    queueStep="base_format"
    base:SetFormat(ws(formatText))
    local baseClassOk=not style or pcall(function() base:SetClassVal("channel_style",style) end)
    if not metricClassOk or not baseClassOk then
      -- This matches chatLine's own fallback when channel classes are denied.
      slot.measure:SetFormat(ws(plainFormatText));base:SetFormat(ws(plainFormatText))
    end
    queueStep="base_value"
    base:SetVal("value",ws(itemIcons.marker))
    queueStep="base_fade"
    base:SetFade(0)
    queueStep="base_show"
    base:Show(true)
    queueStep="base_reposition"
    base:Reposition()
  end)
  if ok then
    iconStage("queue=1")
    itemDiag.frameReportPending=true
    itemIcons.pending[#itemIcons.pending+1]={slot=slot,widget=widget,link=run.link,prefix=prefix,style=style,physicalLine=physicalLine,
      size=size,key=key,signature=signature,side=side}
  else
    iconStage("queue=0")
    itemDiag.queueFails=itemDiag.queueFails+1
    itemDiag.queueStepFails=itemDiag.queueStepFails or {}
    local failedAt=itemDiag.queueStepFails[queueStep] or 0
    itemDiag.queueStepFails[queueStep]=failedAt+1
    if failedAt<3 then log("ICON_PIPE|queue=0|step="..queueStep.."|n="..(failedAt+1)) end
    itemIcons.retire(slot)
  end
  return ok
end
local function hideItemTooltip()
  if tooltipBinding and type(common.CallTooltip)=="function" then pcall(common.CallTooltip,false) end
  tooltipBinding=nil;tooltipUntil=0
end
local function clearItemBindings()
  hideItemTooltip();itemIcons.clear();itemBindings={};itemBindingList={};itemBindingSerial=itemBindingSerial+1
end
local function bindItemRun(widget,run)
  local value=ws(run.text)
  if not itemEventsAvailable or not run.link or type(common.CreateValuedObject)~="function"
    or (run.link.kind~=2 and (type(common.CallTooltip)~="function" or type(TOOLTIP_ITEM)~="number"))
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
  if binding.link.kind==2 then return end
  if event.isActive==true and tooltipBinding~=binding then showItemTooltip(binding)
  elseif event.isActive==false and tooltipBinding==binding then hideItemTooltip() end
end
local function itemClicked(event)
  local binding=eventItemBinding(event)
  if binding and (event.mouseButton==MOUSE_BUTTON_LEFT or event.mouseButton==1) then
    if binding.link.kind==2 and reader then reader.openMedal(binding.link) else showItemTooltip(binding) end
  end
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
    local first,length,color,itemId,world,play,kind=record:match("^(%d+),(%d+),([A-Fa-f0-9]+),(%d+),(%d+),(%d+),(2)$")
    if not first then first,length,color,itemId,world,play=record:match("^(%d+),(%d+),([A-Fa-f0-9]+),(%d+),(%d+),(%d+)$") end
    if not first then first,length,color=record:match("^(%d+),(%d+),([A-Fa-f0-9]+)$") end
    first,length=decimalInteger(first,1),decimalInteger(length,1)
    count=count+1
    if not first or not length or count>32 or not color or #color~=8 then return {{value=value}} end
    local identity=nil
    if itemId then
      itemId,world,play=decimalInteger(itemId,0),decimalInteger(world,0),decimalInteger(play,0)
      if not itemId or not world or not play or world<play
        or (itemId==0 and (world~=0 or play~=0)) then return {{value=value}} end
      if itemId>0 then identity={id=itemId,world=world,play=play,kind=kind=="2" and 2 or 1} end
    end
    local last=first+length-1
    color=color:upper()
    if first<at or length<10 or last>#value or not boundaries[first] or not boundaries[last+1]
      or (color~="00000000" and color:sub(1,2)~="FF") then return {{value=value}} end
    local object=value:sub(first,last)
    local opening=object:sub(1,#itemOpen)==itemOpen and itemOpen or object:sub(1,#medalOpen)==medalOpen and medalOpen or nil
    if not opening or object:sub(-#objectClose)~=objectClose then return {{value=value}} end
    local label=object:sub(#opening+1,-#objectClose-1)
    if label=="" or (identity and opening~=(identity.kind==2 and medalOpen or itemOpen)) then return {{value=value}} end
    if identity then identity.name=unbracket(label);identity.first=first end
    if label:sub(1,1)~="[" or label:sub(-1)~="]" then label="["..label.."]" end
    if first>at then spans[#spans+1]={value=value:sub(at,first-1)} end
    spans[#spans+1]={value=label,color=color~="00000000" and ("0x"..color) or nil,
      noHighlight=true,link=identity,object=true}
    at=last+1
  end
  if count==0 then return {{value=value}} end
  if at<=#value then spans[#spans+1]={value=value:sub(at)} end
  return spans
end
local function appendRun(piece,text,color,original,link,icon)
  local runs=original and piece.originalRuns or piece.runs
  local run=runs[#runs]
  if run and not icon and not run.icon and run.color==color and run.link==link then run.text=run.text..text
  else runs[#runs+1]={text=text,color=color,link=link,icon=icon} end
  if color or link then
    if original then piece.hasOriginalColor=true else piece.hasTranslationColor=true end
  end
end
-- Byte length is independent of glyph width. One layout unit is 0.61 em:
-- retain headroom for alphabet text, while a CJK/fullwidth glyph needs about
-- one em rather than two alphabet advances. Brackets and ordinary spaces are
-- narrower still; over-reserving all three made short item links wrap early.
itemIcons.entryWidth={em=0.61,full=1.7,space=0.55,bracket=0.6}
function itemIcons.textColumns(width,fontEm)
  return math.max(1,width/(fontEm*itemIcons.entryWidth.em))
end
local wideAscii={ [77]=true,[87]=true,[109]=true,[119]=true,[64]=true,[37]=true }
local wideCyrillic={ [168]=true,[174]=true,[182]=true,[186]=true,[187]=true,[189]=true,[192]=true,
  [216]=true,[222]=true,[230]=true,[234]=true,[235]=true,[237]=true,[240]=true }
local function entryCharacter(value,index)
  local lead=value:byte(index)
  if lead<128 then
    local width=lead==32 and itemIcons.entryWidth.space
      or (lead==91 or lead==93) and itemIcons.entryWidth.bracket or wideAscii[lead] and 2 or 1
    return 1,width,lead~=32
  end
  local trail=value:byte(index+1)
  local length=lead>=129 and lead<=254 and trail and 2 or 1
  if length==2 then
    if lead==167 and ((trail>=161 and trail<=193) or (trail>=209 and trail<=241)) then
      return 2,wideCyrillic[trail] and itemIcons.entryWidth.full or 1.25,true
    end
    if lead==166 and ((trail>=161 and trail<=184) or (trail>=193 and trail<=216)) then
      return 2,1.5,true
    end
  end
  return length,itemIcons.entryWidth.full,false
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
  -- Each physical row owns a TextView. Newlines inside replacement values
  -- are not reliable native row anchors, even for uncolored plain messages.
  -- Share the same one-row layout for text and item links so row height,
  -- pagination and icon positions always describe what the game draws.
  local function newline(original)
    current.lines=1;result[#result+1]=current
    current={text="",originalText="",runs={},originalRuns={},color=color,style=style};line=1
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
  local function separateObjects(span)
    local field=span.original and "originalText" or "text"
    current[field]=current[field].." "
    -- This is a layout separator, not part of either item's quality-colored
    -- name. Keep it neutral so adjacent item labels retain clean color runs.
    appendRun(current," ",nil,span.original)
    used=used+itemIcons.entryWidth.space
  end
  for spanIndex,span in ipairs(spans) do
    local value=span.value:gsub("[\r\n\t]"," ")
    local hasIcon=itemIcons.candidate(span.link)
    local previous=spans[spanIndex-1]
    local betweenObjects=span.object==true and previous and previous.object==true
      and span.original==previous.original
    local units=0
    if hasIcon or betweenObjects then
      local index=1
      while index<=#value do
        local length,width=entryCharacter(value,index)
        units=units+width;index=index+length
      end
    end
    if hasIcon then
      local need=units+itemIcons.entryWidth.full<=columns and units+itemIcons.entryWidth.full or math.min(columns,6)
      if betweenObjects and used>0 and used+need+itemIcons.entryWidth.space>columns then newline(span.original);betweenObjects=false end
      if betweenObjects and used>0 then separateObjects(span) end
      if used>0 and used+need>columns then newline(span.original) end
      -- Match native chat: [icon name], not icon [name]. The opening bracket
      -- stays literal and is counted once in plain/copy text; only the gap and
      -- name bind the live item. Missing textures can remove just the gap.
      if value:sub(1,1)=="[" and value:sub(-1)=="]" then
        local field=span.original and "originalText" or "text"
        current[field]=current[field].."["
        appendRun(current,"[",span.color,span.original)
        local _,openingWidth=entryCharacter(value,1)
        value=value:sub(2);used=used+openingWidth
      end
      appendRun(current,itemIcons.gap,span.color,span.original,span.link,true)
      used=used+itemIcons.entryWidth.full
    elseif betweenObjects and used>0 then
      -- Keep adjacent captured objects distinct even when native item identity
      -- or texture is unavailable. Move a complete fitting name to a fresh row
      -- rather than leaving its separator stranded at the end of this row.
      local _,firstUnits=entryCharacter(value,1)
      local required=units<=columns and units or firstUnits
      if used+itemIcons.entryWidth.space+required>columns then newline(span.original)
      else separateObjects(span) end
    end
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
        -- Do not move the first word away from its reserved icon. A name
        -- that cannot fit together with the icon may split at characters.
        if wordUnits<=columns and used>0 and used+wordUnits>columns
          and not (hasIcon and i==1) then newline(span.original) end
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
-- Expanded from the audited native catalog during packaging. Only these
-- exact filter keys can select a CSS class; message text never becomes markup.
local nativeChatColors={
-- __NATIVE_CHAT_COLORS__
}
-- The native client stores optional overrides in this section. Access is not
-- part of the public user-addon contract: read only, whitelist, safe fallback.
local customColors=select(2,pcall(function()
  if type(mission)=="table" and type(mission.GetAvatarRemoteConfigSection)=="function" then
    return mission.GetAvatarRemoteConfigSection("ChatFilterCSS")
  end
end))
if type(customColors)~="table" then customColors={} end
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
local function channelColor(channel,filter,explicitClass)
  -- A verified native template class overrides its filter (for example,
  -- experience losses are light red). Player chat never consumes this field.
  if type(explicitClass)=="string" and cssColors[explicitClass]
    and (channel>=-10199 and channel<=-10100 or channel==-10002
      or channel>=-10299 and channel<=-10200 or channel>=-10006 and channel<=-10003) then
    return cssColors[explicitClass],explicitClass
  end
  -- A theme decorates the panel, never the player's channel identity.
  local default=type(filter)=="string" and nativeChatColors[filter] or nil
  local compatible=default and (
    ((channel>=-10199 and channel<=-10100 or channel==-10002) and filter:match("^system_"))
    or (channel>=-10299 and channel<=-10200 and (filter:match("^combat_") or filter:match("^astral_")))
    or (channel>=-10006 and channel<=-10003 and filter:match("^npc_"))
    or (filter=="players_spouse" and type(_G)=="table" and channel==_G.CHAT_TYPE_WHISPER))
  if compatible then
    local entry=nativeStyle(filter,default)
    return entry.color,entry.style
  end
  local entry=channelStyles[channel] or internalStyles[channel]
  if entry then return entry.color,entry.style end
  return "0xFFF5F1E7",nil
end
local function chatLine(name,piece,size)
  local w=child(name)
  if not w then return end
  size=scaledFont(size)
  local originalColor=uiColors().original
  local appliedStyle=piece.style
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
  -- Only entryPieces may wrap the message; a second native wrap pass would
  -- create a row that the reader height and item anchors cannot account for.
  local fixedLines=pcall(itemIcons.setTextStyle,w,true,size)
  w:SetFormat(ws(format(appliedStyle)))
  if appliedStyle and not pcall(function() w:SetClassVal("channel_style",appliedStyle) end) then
    appliedStyle=nil
    w:SetFormat(ws(format(nil)))
  end
  w:SetVal("value",ws(piece.text));w:SetVal("original",ws(piece.originalText))
  local function values(runs,tag,active,side,prefix,physicalLine)
    prefix=prefix or "";physicalLine=physicalLine or 1
    local measureStyle=side=="translated" and appliedStyle or nil
    local ordinal=0
    for index,run in ipairs(runs) do
      if run.icon then
        ordinal=ordinal+1
        local iconOk,queued=pcall(function()
          iconStage("metadata=1")
          if not fixedLines then iconStage("layout=0|step=legacy_style")
          elseif not itemIcons.candidate(run.link) then iconStage("candidate=0") end
          run.icon=fixedLines and itemIcons.image(run.link) or nil
          local key=itemIcons.identity(piece,side,ordinal,run.link)
          iconStage(key and "row_key=1" or "row_key=0")
          local signature
          if run.icon and key then
            local signatureOk,value=pcall(itemIcons.signature,w,prefix,physicalLine,size,measureStyle)
            if signatureOk then signature=value else iconStage("signature_call=0") end
            iconStage(signature and "signature=1" or "signature=0")
          end
          if not run.icon or not key or not signature then return false end
          return itemIcons.queue(w,run,prefix,physicalLine,size,key,signature,measureStyle,side)
        end)
        if not iconOk or not queued then
          -- Icon layout is optional: always keep the message text renderable.
          -- The text reserved for an inline texture is only a visual gap;
          -- retaining it after a failed lookup produces an empty square slot.
          run.text="";run.link=nil;run.icon=nil
          if not iconOk then iconStage("row_fallback=1") end
        end
      end
      if active then w:SetVal(tag..index,bindItemRun(w,run)) end
      local last=0
      for at in run.text:gmatch("()\n") do physicalLine=physicalLine+1;last=at end
      prefix=last>0 and run.text:sub(last+1) or (prefix..run.text)
    end
    return prefix,physicalLine
  end
  local prefix,physicalLine=values(piece.runs,"part",piece.hasTranslationColor,"translated")
  values(piece.originalRuns,"originalPart",piece.hasOriginalColor,"original",prefix,physicalLine)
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
  if group=="combat" then return false end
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
-- Native row headings are separate from both colors and reading categories.
-- Match the exact filter and its confirmed capture channel; legacy/unknown
-- rows retain safe fallbacks. Routine is a reading group, not a row heading.
local nativeCaptions={
  system_progress_destiny={-10101,"C3FCD4CBD3A1BCC7"},
  system_progress_experience={-10101,"BEADD1E9"},
  system_money_avatar={-10101,"B8F6C8CB"},
  system_progress_spells={-10101,"BCBCC4DC"},
  system_items_avatar={-10102,"B8F6C8CB"},
  system_quests_notice={-10105,"CDA8D6AA"},
  system_message={-10100,"CFFBCFA2"},
}
local function channelCaption(channel,filter,forMessage)
  local entry=type(filter)=="string" and nativeCaptions[filter] or nil
  if entry and channel==entry[1] then return bytes(entry[2]) end
  if forMessage and channel==-10101 then return bytes("CFFBCFA2") end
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
function providerControl.age()
  local request=providerControl.request;if not request then return 0 end
  local age=request.elapsed or 0;local now=statusWallMs();local started=request.startedAtMs
  if now and started and started>0 and now>=started then age=math.max(age,(now-started)/1000) end
  return age
end
function providerControl.sync()
  -- A requested choice is separate from the helper's acknowledged provider.
  local confirmedChanged=validProvider(data.provider) and settings.provider~=data.provider
  if confirmedChanged then settings.provider=data.provider end
  local request=providerControl.request
  if not request then
    local noticeCleared=settings.providerNotice~=nil and providerControl.noticeResolved()
    if noticeCleared then settings.providerNotice=nil;settings.providerNoticeContext=nil end
    if confirmedChanged then settings.providerCycleCursor=data.provider end
    if confirmedChanged or noticeCleared then saveSettings() end
    return confirmedChanged or noticeCleared
  end
  if data.providerAckRevision==request.revision and validProvider(data.provider) then providerControl.clear();return true
  elseif providerControl.age()>=providerControl.timeout then providerControl.clear("timeout");return true end
  if confirmedChanged then saveSettings() end
  return confirmedChanged
end
function providerControl.caption()
  return bytes("B5B1C7B0B7ADD2EBA3BA")..(providerNames[settings.provider] or providerNames.mymemory).."  >"
end
function providerControl.message()
  local current=providerNames[settings.provider] or providerNames.mymemory
  if providerControl.request then
    return bytes("B5B1C7B0B7ADD2EBA3BA")..current.." | "..bytes("D5FDD4DAC7D0BBBBD6C1").." "..providerNames[providerControl.request.provider]..bytes("A3ACB5C8B4FDD6FACAD6C8B7C8CF")
  end
  if settings.providerNotice=="timeout" then return bytes("B7FECEF1C7D0BBBBC9D0CEB4C8B7C8CFA3ACB5B1C7B0CFD4CABECEAA").." "..current..bytes("A3ACC7EBB2E9BFB4D6FACAD6D7B4CCACBAF3D6D8CAD4") end
  if settings.providerNotice=="failed" then return bytes("CEDEB7A8CCE1BDBBC7D0BBBBC7EBC7F3A3ACC7EBD6D8CAD4") end
end
local statusPublishedAt,statusClockPublishedAt,statusLoadedWall,statusInitialAge,statusLastAge
local statusLoadedTick=ticks
local statusLeaseSeconds=math.max(15,refreshSeconds+10)
function providerControl.anchorStatus()
  local previousPublished,previousClock,previousAge=statusPublishedAt,statusClockPublishedAt,statusLastAge
  statusPublishedAt=data.publishedAtMs
  -- Use only an explicit acknowledgement of the game clock.
  statusClockPublishedAt=statusPublishedAt
  if data.gameClockConfirmed==true then statusClockPublishedAt=data.gamePublishedAtMs
  elseif data.capture~=true and composeId(data.clipboardSession)
    and safeInteger(data.clipboardGamePublishedAtMs,1) then
    statusClockPublishedAt=data.clipboardGamePublishedAtMs
  end
  statusLoadedWall=statusWallMs();statusLoadedTick=ticks;statusInitialAge=nil
  if safeInteger(statusPublishedAt,1) and safeInteger(statusClockPublishedAt,1)
    and statusLoadedWall and statusClockPublishedAt<=statusLoadedWall+5000 then
    statusInitialAge=math.max(0,statusLoadedWall-statusClockPublishedAt)
    -- Re-reading one publication or a clock rollback cannot renew its lease.
    if previousPublished==statusPublishedAt and previousClock==statusClockPublishedAt then
      statusInitialAge=math.max(statusInitialAge,previousAge or 0)
    end
  end
  statusLastAge=statusInitialAge
  statusLeaseSeconds=math.max(15,refreshSeconds+10)
end
providerControl.anchorStatus()
local function statusAgeMs()
  if not statusInitialAge then return nil end
  local age=statusInitialAge+(ticks-statusLoadedTick)*1000
  local now=statusWallMs()
  if now then age=math.max(age,now-statusClockPublishedAt) end
  statusLastAge=math.max(statusLastAge or 0,age)
  return statusLastAge
end
function providerControl.noticeResolved()
  local age=statusAgeMs()
  if age==nil or age>statusLeaseSeconds*1000 or not validProvider(data.provider) then return false end
  local context=settings.providerNoticeContext
  if context and data.providerAckRevision==context.requestRevision then return true end
  -- Saved warnings describe a past action, not a permanent connection fault.
  -- Only a fresh, connected and healthy helper can retire an orphan notice;
  -- a newly created notice must first observe a different publication.
  return data.capture==true and data.assistantConnected==true
    and data.serviceState~="warning" and data.serviceState~="error"
    and (not context or data.revision~=context.snapshotRevision)
end
local statusWidth=676
local compactStatus=false
local function statusParts()
  local age=statusAgeMs()
  local fresh=age~=nil and age<=statusLeaseSeconds*1000
  -- Data polling is independent of UI work. A stale receipt is genuinely
  -- unconfirmed even while a settings card, editor or tooltip is open.
  local running=fresh and data.capture==true and data.assistantConnected==true
  -- A current service failure can pause capture without losing the helper's
  -- ability to publish. It is not a failed game connection. Never promote a
  -- paused publication into an acknowledged connection, or hide stale data.
  local serviceNotice=(data.serviceState=="error" or data.serviceState=="warning") and statusBytes(data.serviceMessageGbk)~=nil
  local mode=not fresh and bytes("C1ACBDD3CEB4C8B7C8CF")
    or data.capture~=true and serviceNotice and bytes("B7ADD2EBD2D1D4DDCDA320A1A420B2E9BFB4B7FECEF1CCE1D0D1")
    or data.capture~=true and bytes("CEB4BFAAC6F4B7ADD2EB")
    or not running and bytes("B5C8B4FDD6FACAD6C1ACBDD3")
    or serviceNotice and bytes("D6FACAD6D2D1C1ACBDD320A1A420B7ADD2EBB7FECEF1CCE1D0D1") or bytes("D7D4B6AFB7ADD2EBD6D0")
  local color=(fresh and serviceNotice and (data.capture~=true or running)) and "0xFFFFB45C" or running and "0xFF72D5A4" or "0xFFFF8787"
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
  local providerLabel=bytes("B5B1C7B0B7ADD2EBA3BA")..(providerNames[settings.provider] or providerNames.mymemory)
  local hint=bytes(dragAvailable and "416C74CDCFB6AFB1EACCE2" or "B1EACCE2CDCFB6AFD4DDB2BBBFC9D3C3")
  if resizeAvailable then hint=hint.." | "..bytes("D3D2CFC2BDC7C0ADC9EC") end
  local first,firstRows=composeTextLines(mode.." | "..queueText.." | "..providerLabel,statusWidth,uiTextSize(12))
  local second,secondRows=composeTextLines(hint,statusWidth,uiTextSize(12))
  local showHint=not compactStatus or firstRows<=1
  return first,firstRows,showHint and second or "",showHint and secondRows or 0,color
end
local lastStatusText,lastStatusColor,lastStatusFont=nil,nil,nil
local function updateStatus()
  local function splitTextLines(value)
    local lines={}
    for line in (value.."\n"):gmatch("(.-)\n") do lines[#lines+1]=line end
    return lines
  end
  local first,firstRows,hint,hintRows,color=statusParts()
  local firstLines=splitTextLines(first)
  local hintLines=hint~="" and splitTextLines(hint) or {}
  local lines={}
  for _,line in ipairs(firstLines) do lines[#lines+1]=line end
  for _,line in ipairs(hintLines) do lines[#lines+1]=line end
  local text=table.concat(lines,"\n")
  local font=uiFont(12)
  local changed=text~=lastStatusText or color~=lastStatusColor or font~=lastStatusFont
  local names={"Status","Status2","Status3","Status4","Status5","Status6","Status7","Status8"}
  for index,name in ipairs(names) do
    local widget=child(name)
    local value=lines[index]
    if value and value~="" then
      if changed then label(name,value,12,color) end
      if widget then widget:Show(not settings.compact) end
    elseif widget then widget:Show(false) end
  end
  if changed then lastStatusText,lastStatusColor,lastStatusFont=text,color,font end
end
-- IDs-only state survives managed reloads without persisting private message text.
reader={unreadColor="0xFFFFD166",section="LB_Allods_ChatBridgeReader",seen={},seenOrder={},unread={},anchors={},filter="all",channelSet={},dialog=nil,selected=nil,query="",peer=nil,slots={},opacity=1,locked=false,restore=true,inputReady=false,notice="",currentOnly=false,currentSession=""}
function reader.source(row,index)
  local id=bytes(row.sourceId or "")
  if type(id)=="string" and #id>0 and #id<=100 and id:match("^[%w_:%-]+$") then return id end
  return rowId(row,index)
end
function reader.validId(id) return type(id)=="string" and #id>0 and #id<=100 and id:match("^[%w_:%-]+$")~=nil end
function reader.save()
  local unread={}
  for id,value in pairs(reader.unread) do if #unread<512 and reader.validId(id) then unread[#unread+1]={id=id,channel=value.channel,private=value.private==true} end end
  reader.storageOk=preferenceConfig.write(reader.section,{version=1,seen=reader.seenOrder,unread=unread,anchors=reader.anchors,filter=reader.filter,channels=reader.channels or "",opacity=reader.opacity,locked=reader.locked,currentOnly=reader.currentOnly,clipboard=reader.clipboard})
end
function reader.remember(id)
  if not reader.validId(id) or reader.seen[id] then return false end
  reader.seen[id]=true;reader.seenOrder[#reader.seenOrder+1]=id
  while #reader.seenOrder>512 do local old=table.remove(reader.seenOrder,1);reader.seen[old]=nil;reader.unread[old]=nil end
  return true
end
function reader.setChannels(value)
  local channels,ids={},{}
  if type(value)~="string" or #value>512 or value:find("[^%d,%s%-]") then return false end
  for token in value:gmatch("[^,%s]+") do
    local n=tonumber(token)
    if not n or n%1~=0 or math.abs(n)>999999999 or #ids>=32 then return false end
    if not channels[n] then channels[n]=true;ids[#ids+1]=tostring(n) end
  end
  reader.channelSet=channels;reader.channels=table.concat(ids,",");return true
end
do
  local ok,value=preferenceConfig.read(reader.section)
  reader.restored=ok and type(value)=="table" and value.version==1
  if ok and value==nil and preferenceConfig.available then
    local legacyOk,legacy=pcall(userMods.GetGlobalConfigSection,reader.section)
    if legacyOk and type(legacy)=="table" then
      -- Migrate choices only, never another role's seen IDs/unread/anchors.
      value={filter=legacy.filter,channels=legacy.channels,opacity=legacy.opacity,locked=legacy.locked}
    end
  end
  if type(value)=="table" then
    if value.filter=="whisper" or value.filter=="party" or value.filter=="guild" or value.filter=="custom" then reader.filter=value.filter end
    reader.setChannels(value.channels or "");reader.opacity=number(value.opacity,1,0.2,1);reader.locked=value.locked==true
    reader.currentOnly=reader.restored and value.currentOnly==true
    -- Channel shortcuts belong only to player messages, including old saves.
    if settings.view~="players" then reader.filter="all" end
  end
  if reader.restored then
    local request=value.clipboard
    if type(request)=="table" and composeId(request.id) and reader.validId(request.rowId)
      and (request.mode=="original" or request.mode=="translation" or request.mode=="both" or request.mode=="name")
      and (request.state=="pending" or request.state=="copied" or request.state=="failed" or request.state=="missing") then
      reader.clipboard={id=request.id,session=composeId(request.session) and request.session or "",rowId=request.rowId,mode=request.mode,state=request.state,
        elapsed=number(request.elapsed,0,0,20),startedAtMs=number(request.startedAtMs,0,0,9007199254740991),open=request.open==true}
      reader.restoreClipboard=true
    end
    for _,id in ipairs(type(value.seen)=="table" and value.seen or {}) do reader.remember(id) end
    for _,entry in ipairs(type(value.unread)=="table" and value.unread or {}) do if type(entry)=="table" and reader.seen[entry.id] and type(entry.channel)=="number" then reader.unread[entry.id]={channel=entry.channel,private=entry.private==true} end end
    for key,entry in pairs(type(value.anchors)=="table" and value.anchors or {}) do
      if type(key)=="string" and #key<64 and type(entry)=="table" and (entry.latest==true or reader.validId(entry.id)) then reader.anchors[key]={latest=entry.latest==true,id=entry.id,part=math.floor(number(entry.part,1,1,1000))} end
    end
  end
  local repaired=false
  for index,row in ipairs(data.rows or {}) do
    local id=reader.source(row,index)
    if reader.remember(id) and reader.restored then
      reader.unread[id]={channel=tonumber(row.channel) or -1,private=row.kind=="whisper" and row.direction~="out"};repaired=true
    end
  end
  -- Older builds hid rows without acknowledging their source unread IDs.
  -- Repair only confirmed cleared rows, never live events awaiting a snapshot.
  for index,row in ipairs(data.rows or {}) do
    local id=reader.source(row,index)
    if cleared[rowId(row,index)] and reader.unread[id] then reader.unread[id]=nil;repaired=true end
  end
  if repaired then reader.save() end
end
-- A retained snapshot never proves this login. Compare its capture-provided
-- game-session epoch with the official current world/play clocks each time.
function reader.sessionEpoch(value)
  if type(value)~="string" or #value>64 then return nil end
  local epoch,generation,serial=value:match("^g%-(%d+)%-(%d+)%-(%d+)$")
  if not decimalInteger(generation,1) or not decimalInteger(serial,1) then return nil end
  return decimalInteger(epoch,0)
end
function reader.updateSession(candidate)
  local previous,known=reader.currentSession,reader.sessionClockKnown
  local ok,world,play=pcall(function()
    if type(mission)~="table" or type(mission.GetWorldTimeMs)~="function" or type(mission.GetPlayTimeMs)~="function" then return nil end
    return mission.GetWorldTimeMs(),mission.GetPlayTimeMs()
  end)
  if not ok or not safeInteger(world,1) or not safeInteger(play,0) or world<play then
    reader.currentSession="";reader.sessionClockKnown=false
    return previous~="" or known~=false
  end
  local epoch=world-play
  if reader.sessionPlay and play<reader.sessionPlay then
    -- Rollback invalidates the accepted ID even inside epoch tolerance. Wait
    -- for capture's fresh ID instead of recycling a prior snapshot identity.
    reader.rejectedSession=reader.currentSession~="" and reader.currentSession or reader.lastSession;reader.awaitSession=true;reader.currentSession=""
  end
  reader.sessionPlay=play;reader.sessionClockKnown=true
  local currentEpoch=reader.sessionEpoch(reader.currentSession)
  if not currentEpoch or math.abs(epoch-currentEpoch)>2000 then reader.currentSession="" end
  local candidateEpoch=reader.sessionEpoch(candidate)
  if reader.currentSession=="" and candidateEpoch and math.abs(epoch-candidateEpoch)<=2000 and candidate~=reader.rejectedSession then
    reader.currentSession=candidate;reader.awaitSession=false
  end
  if reader.currentSession=="" and not reader.awaitSession then
    for _,row in ipairs(data.rows or {}) do
      local session=bytes(row.session or "");local rowEpoch=reader.sessionEpoch(session)
      if rowEpoch and math.abs(epoch-rowEpoch)<=2000 and session~=reader.rejectedSession then
        reader.currentSession=session;if data.rowOrder~="oldest-first" then break end
      end
    end
  end
  if reader.currentSession~="" then reader.lastSession=reader.currentSession end
  return previous~=reader.currentSession or known~=true
end
function reader.key() return settings.view..":"..reader.filter..(reader.currentOnly and ":current" or "") end
function reader.matches(row)
  local channel=tonumber(row.channel) or -1
  if reader.currentOnly and (reader.currentSession=="" or bytes(row.session or "")~=reader.currentSession) then return false end
  if reader.filter=="whisper" and row.kind~="whisper" and channel~=_G.CHAT_TYPE_WHISPER then return false end
  if reader.filter=="party" and channel~=_G.CHAT_TYPE_PARTY and channel~=_G.CHAT_TYPE_RAID then return false end
  if reader.filter=="guild" and channel~=_G.CHAT_TYPE_GUILD and channel~=_G.CHAT_TYPE_GUILD_OFFICER then return false end
  if reader.filter=="custom" and not reader.channelSet[channel] then return false end
  local peer=row.direction=="out" and bytes(row.recipient or "") or bytes(row.who or "")
  if reader.peer and (peer~=reader.peer.name or bytes(row.shard or "")~=reader.peer.shard) then return false end
  if reader.query~="" then
    local corpus=asciiFold(bytes(row.who or "").." "..bytes(row.recipient or "").." "..bytes(row.orig or "").." "..bytes(row.zh or ""))
    if not corpus:find(asciiFold(reader.query),1,true) then return false end
  end
  return true
end
-- Pending capture IDs can precede their published body, and retained IDs
-- can outlive the snapshot/login they came from. Keep them for deduplication
-- but only advertise messages that the unread action can actually reveal.
function reader.availableUnread()
  local result,seen={},{}
  local rows=data.rows or {};local first,last,step=1,#rows,1
  if data.rowOrder~="oldest-first" then first,last,step=#rows,1,-1 end
  for index=first,last,step do
    local row=rows[index];local id=reader.source(row,index)
    local value=reader.unread[id]
    if value and not seen[id] and not cleared[rowId(row,index)]
      and (not reader.currentOnly or reader.currentSession~="" and bytes(row.session or "")==reader.currentSession)
      and (bytes(row.orig or "")~="" or bytes(row.zh or "")~="") then
      result[#result+1]={row=row,index=index,private=value.private==true};seen[id]=true
    end
  end
  return result
end
function reader.compactTitle(count)
  local state=data.serviceState
  local hasError=state=="error"
  local hasWarning=hasError or state=="warning" or settings.providerNotice~=nil
  if count>0 then
    local text=bytes("D0C2CFFBCFA2A3BA")..count
    if hasError then text=text.." | "..bytes("B7FECEF1D0E8B4A6C0ED")
    elseif hasWarning then text=text.." | "..bytes("B7FECEF1CCE1D0D1") end
    return text,hasWarning and "0xFFFFD391" or reader.unreadColor
  end
  if hasError then return bytes("B7ADD2EBB7FECEF1D0E8B4A6C0ED"),"0xFFFFD391" end
  if hasWarning then return bytes("B7ADD2EBB7FECEF1CCE1D0D1"),"0xFFFFD391" end
  if providerControl.request then return bytes("B7ADD2EBC7D0BBBBD6D0"),uiColors().accent end
  return bytes("D0C2CFFBCFA2A3BA").."0",uiColors().accent
end
function reader.badge()
  local available=reader.availableUnread();local count,private=#available,0
  for _,value in ipairs(available) do if value.private then private=private+1 end end
  local text=bytes("D0C2CFFBCFA2A3BA")..count
  button("ReaderUnread",text,not settingsOpen and not reader.dialog and not settings.compact,
    count>0 and reader.unreadColor or "0xFFB1C4D6")
  if settings.compact then local compactText,compactColor=reader.compactTitle(count);label("Title",compactText,16,compactColor) end
  return count,private
end
function reader.live(value)
  if type(value)~="table" or not reader.validId(value.id) then return end
  local sessionChanged=reader.updateSession(value.gameSession)
  if reader.remember(value.id) then reader.unread[value.id]={channel=tonumber(value.channel) or -1,private=value.kind=="whisper" and value.direction~="out"};reader.save();reader.badge() end
  if sessionChanged then itemIcons.safeCall("reset",itemIcons.reset,reader.currentSession);if reader.currentOnly then render() end end
end
if type(declareGlobal)=="function" then pcall(declareGlobal,"CBReturnCaptureObserver",reader.live) end
function reader.position(pieces,startIndex,count)
  local piece=pieces[startIndex]
  if piece and not piece.readerId then piece=pieces[startIndex+1] end
  reader.anchors[reader.key()]={latest=scrollOffset==0 and pageStart==nil,id=piece and piece.readerId or nil,part=piece and piece.readerPart or 1}
  for i=startIndex,math.min(#pieces,startIndex+count-1) do local item=pieces[i];if item and item.readerSource then reader.unread[item.readerSource]=nil end end
  reader.save()
end
function reader.restorePosition(pieces)
  if not reader.restore then return end
  reader.restore=false;local anchor=reader.anchors[reader.key()]
  if anchor and not anchor.latest and reader.validId(anchor.id) then
    for index,piece in ipairs(pieces) do if piece.readerId==anchor.id and (piece.readerPart or 1)>=(anchor.part or 1) then pageStart=index;scrollOffset=0;return end end
    if #pieces>0 then pageStart=1;scrollOffset=0 end
  end
end


function reader.input()
  local w=child("ReaderInput");if not w then return nil end
  local ok,value=pcall(function() return userMods.FromWString(w:GetText()) end)
  if ok and type(value)=="string" and #value<=16000 and not value:find("[%z\1-\8\11\12\14-\31\127]") then return value end
  return nil
end
function reader.open(mode,row,value)
  if reader.clipboard and mode~="copy" then reader.clipboard.open=false;reader.save() end
  reader.dialog=mode;reader.selected=row or reader.selected;reader.inputReady=false;reader.notice=""
  reader.inputValue=value or (mode=="search" and reader.query or mode=="channels" and reader.channels or "")
  settingsOpen=false;themeMenuOpen=false;compose.open=false;saveCompose();render()
end
function reader.reset(filter)
  reader.filter=filter or "all";reader.query="";reader.peer=nil;reader.dialog=nil;reader.restore=true
  settings.view="players";page=nil;pageStart=nil;scrollOffset=0;reader.save();saveSettings();render()
end
function reader.peerInfo(row)
  row=row or {};local name=row.direction=="out" and bytes(row.recipient or "") or bytes(row.who or "")
  local shard=bytes(row.shard or "")
  if #name==0 or #name>100 or name:find("[%z\1-\31\127]") then return nil,shard end
  return name,shard
end
function reader.canPeer(row)
  return row and messageGroup(tonumber(row.channel) or -1)=="players" and reader.peerInfo(row)~=nil
end
function reader.canSocial(row)
  local name,shard=reader.peerInfo(row)
  if not name or shard=="" or not row or (row.kind~="player" and row.kind~="whisper")
    or type(avatar)~="table" or type(unit)~="table" or type(avatar.GetId)~="function" or type(unit.GetPlayerShardName)~="function" then return false end
  local ok,localShard=pcall(function() return userMods.FromWString(unit.GetPlayerShardName(avatar.GetId())) end)
  return ok and type(localShard)=="string" and localShard~="" and localShard==shard
end
function reader.copyValue(row,mode)
  row=row or {};local original=bytes(row.orig or "");local translated=bytes(row.zh or "")
  if translated=="" then translated=original end
  if mode=="original" then return original
  elseif mode=="translation" then return translated
  elseif mode=="name" then
    -- Copy the author. Counterpart selection is only for person/social tools;
    -- an outgoing public-channel message normally has no recipient at all.
    local author=bytes(row.who or "")
    if author~="" then return author end
    if row.direction=="out" and reader.currentSession~="" and bytes(row.session or "")==reader.currentSession
      and type(avatar)=="table" and type(avatar.GetId)=="function" and type(object)=="table" and type(object.GetName)=="function" then
      local ok,name=pcall(function() return userMods.FromWString(object.GetName(avatar.GetId())) end)
      if ok and type(name)=="string" and #name<=240 and not name:find("[%z\1-\31\127]") then return name end
    end
    return ""
  end
  return original..(original~=translated and (" | "..translated) or "")
end
function reader.clipboardNotice()
  local request=reader.clipboard
  if not request then return bytes("D6FACAD6D4DDB2BBBFC9D3C3A3ACC7EBD1A1D6D0CEC4B1BEBAF3B0B4204374726C2B43A1A3") end
  if request.state=="copied" then return bytes("D2D1B8B4D6C6B5BDBCF4CCF9B0E5A1A3") end
  if request.state=="pending" then return bytes("D5FDD4DAB8B4D6C6B5BDBCF4CCF9B0E5A1AD") end
  if request.state=="missing" then return bytes("CFFBCFA2D2D1B2BBD4DAD6FACAD6BCC7C2BCD6D0A3ACC7EBD1A1D6D0CEC4B1BEBAF3B0B4204374726C2B43A1A3") end
  return bytes("B8B4D6C6CEB4CDEAB3C9A3ACC7EBD1A1D6D0CEC4B1BEBAF3B0B4204374726C2B43A1A3")
end
function reader.clipboardAge()
  -- This helper-confirmed anchor uses the game's clock even while online
  -- translation is paused. Its timezone need not match the EXE's UTC clock.
  local sample=data.clipboardGamePublishedAtMs;local now=statusWallMs()
  if composeId(data.clipboardSession) and safeInteger(sample,1) and now and sample<=now+5000 then
    local loadedAge=statusLoadedWall and math.max(0,statusLoadedWall-sample) or 0
    return math.max(0,now-sample,loadedAge+(ticks-statusLoadedTick)*1000)
  end
  if data.gameClockConfirmed==true then return statusAgeMs() end
end
function reader.syncClipboard()
  local request=reader.clipboard;if not request then return end
  local previous=reader.notice
  if request.session~=data.clipboardSession then
    local changed=request.state~="failed" or request.open
    request.state="failed";request.open=false;reader.restoreClipboard=false;if changed then reader.save() end;return false
  end
  if request.state=="pending" then
    local receipt=data.clipboardRequestId==request.id and data.clipboardState or nil
    local now=statusWallMs();local age=request.elapsed or 0
    if now and request.startedAtMs>0 and now>=request.startedAtMs then age=math.max(age,(now-request.startedAtMs)/1000) end
    if receipt=="copied" or receipt=="failed" or receipt=="missing" then request.state=receipt;reader.save()
    elseif age>=20 then request.state="failed";reader.save() end
  end
  if reader.restoreClipboard then
    reader.restoreClipboard=false
    if request.open and not settings.compact then
      for _,row in ipairs(data.rows or {}) do
        if row.id==request.rowId then
          reader.selected=row;reader.dialog="copy";reader.inputReady=false
          reader.inputValue=reader.copyValue(row,request.mode):gsub("[\r\n]+"," | "):sub(1,15000)
          settingsOpen=false;themeMenuOpen=false;compose.open=false;break
        end
      end
    end
  end
  if not reader.restoreClipboard and reader.dialog~="copy" and request.open then request.open=false;reader.save() end
  if reader.dialog=="copy" and request.open then reader.notice=reader.clipboardNotice() end
  return previous~=reader.notice
end
function reader.copy(mode)
  local row=reader.selected or {};local value=reader.copyValue(row,mode)
  reader.clipboard=nil;reader.save()
  reader.open("copy",row,value:gsub("[\r\n]+"," | "):sub(1,15000))
  if value=="" then reader.notice=bytes(mode=="name" and "B4CBCFFBCFA2C3BBD3D0BFC9B8B4D6C6B5C4C3FBD7D6A1A3" or "B4CBCFFBCFA2C3BBD3D0BFC9B8B4D6C6B5C4C4DAC8DDA1A3");reader.save();render();return end
  local revision=data.revision;local age=reader.clipboardAge();local now=statusWallMs()
  local available=composeId(data.clipboardSession) and now~=nil and age~=nil and age<=statusLeaseSeconds*1000
    and reader.validId(row.id) and type(revision)=="string" and #revision>=1 and #revision<=80 and revision:match("^[%w_-]+$")
    and (mode~="name" or bytes(row.who or "")~="")
  if available and composeConfigOk then
    -- Reuse the persisted 128-bit monotonic counter without changing the
    -- compose request. Only IDs and the chosen copy mode enter the log.
    local counter={unpack(compose.counter)};local index=4
    while index>0 and counter[index]==4294967295 do counter[index]=0;index=index-1 end
    if index>0 then
      counter[index]=counter[index]+1;compose.counter=counter
      if saveCompose() then
        local id=string.format("%08x%08x%08x%08x",unpack(counter))
        reader.clipboard={id=id,session=data.clipboardSession,rowId=row.id,mode=mode,state="pending",elapsed=0,startedAtMs=now,open=true}
        reader.save();local ok,saved=preferenceConfig.read(reader.section)
        if reader.storageOk and ok and type(saved)=="table" and type(saved.clipboard)=="table" and saved.clipboard.id==id then
          local sent=pcall(function() common.LogInfo("common","CBRETURN|CLIPBOARD|"..id.."|"..data.clipboardSession.."|"..revision.."|"..row.id.."|"..mode.."|"..string.format("%.0f",now)) end)
          if not sent then reader.clipboard.state="failed";reader.save() end
        else reader.clipboard=nil end
      end
    end
  end
  reader.notice=reader.clipboardNotice();render()
end
function reader.medal(link)
  if not link or link.kind~=2 or type(mission)~="table" or type(medalsLib)~="table"
    or type(mission.GetWorldTimeMs)~="function" or type(mission.GetPlayTimeMs)~="function" or type(medalsLib.GetMedalInfo)~="function" then return false end
  local ok,world,play=pcall(function() return mission.GetWorldTimeMs(),mission.GetPlayTimeMs() end)
  if not ok or not safeInteger(world,0) or not safeInteger(play,0) or world<play
    or world<link.world or play<link.play or math.abs((world-play)-(link.world-link.play))>2000 then return false end
  local infoOk,info=pcall(medalsLib.GetMedalInfo,link.id)
  if not infoOk or type(info)~="table" then return false end
  local nameOk,name=pcall(userMods.FromWString,info.name)
  if not nameOk or type(name)~="string" or unbracket(name)~=link.name then return false end
  return true,info
end
function reader.openMedal(link)
  local ok,info=reader.medal(link);if not ok then return end
  local function text(value) local valid,result=pcall(userMods.FromWString,value);return valid and type(result)=="string" and result or "" end
  local detail=text(info.name).." | "..text(info.description)
  if type(info.progress)=="table" then detail=detail.." | "..text(info.progress.title).." "..tostring(tonumber(info.progress.value) or 0) end
  reader.open("medal",nil,detail:gsub("[\r\n]+"," | "):sub(1,15000))
end
function reader.handle(name)
  local slot=tonumber(name:match("^ReaderRow(%d+)$"))
  if slot then if reader.slots[slot] then reader.open("message",reader.slots[slot]) end;return true end
  if name=="ReaderUnread" then
    reader.updateSession()
    local available=reader.availableUnread();local target=available[#available]
    if target then
      reader.dialog=nil;reader.query="";reader.peer=nil;reader.filter="all";settings.view="all"
      local channel=tonumber(target.row.channel) or -1
      -- Reveal the newest unread category, including routine/combat views.
      if not include(channel) then settings.view=messageGroup(channel) end
    end
    -- This is always a latest-message action, never a first-unread anchor.
    reader.restore=false;page=nil;pageStart=nil;scrollOffset=0
    reader.save();saveSettings();render();return true
  end
  if name=="ReaderWhisper" then reader.reset(reader.filter=="whisper" and "all" or "whisper");return true end
  if name=="ReaderAllChannels" then reader.reset("all");return true end
  if name=="ReaderChannels" then reader.open("channels");return true end
  if name=="ReaderSearch" then reader.open("search");return true end
  if name=="ReaderTools" then reader.open("tools");return true end
  if name=="ReaderClose" then reader.dialog=nil;local w=child("ReaderInput");if w then pcall(function() w:SetFocus(false) end) end;render();return true end
  if name=="ReaderParty" or name=="ReaderGuild" then
    local filter=name=="ReaderParty" and "party" or "guild"
    reader.reset(reader.filter==filter and "all" or filter);return true
  end
  if name=="ReaderApply" and reader.dialog=="channels" then
    local value=reader.input();if not value or not reader.setChannels(value) then reader.notice=bytes("C6B5B5C0B8F1CABDCEDED0A7A3ACC7EBCCEED0B4CAFDD7D6A3ACCAB9D3C3B6BABAC5B7D6B8F4");render();return true end
    reader.reset("custom");return true
  end
  if name=="ReaderApply" and reader.dialog=="search" then
    local value=reader.input();if not value or #value>200 then reader.notice=bytes("B9D8BCFCB4CACCABB3A4A3ACD7EEB6E0323030D7D6BDDA");render();return true end
    reader.query=value;reader.peer=nil;reader.dialog=nil;reader.restore=false;page=nil;pageStart=nil;scrollOffset=0;render();return true
  end
  if name=="ReaderCopyOriginal" then reader.copy("original");return true end
  if name=="ReaderCopyTranslation" then reader.copy("translation");return true end
  if name=="ReaderCopyBoth" then reader.copy("both");return true end
  if name=="ReaderCopyName" then reader.copy("name");return true end
  if name=="ReaderPeer" then
    local peer,shard=reader.peerInfo(reader.selected);if peer and reader.canPeer(reader.selected) then reader.peer={name=peer,shard=shard};reader.query="";reader.filter="all";settings.view="players";reader.dialog=nil;reader.restore=false;page=nil;pageStart=nil;scrollOffset=0;reader.save();saveSettings();render() end;return true
  end
  if name=="ReaderFriend" or name=="ReaderIgnore" or name=="ReaderInvite" then
    if not reader.canSocial(reader.selected) then reader.notice=bytes("CEDEB7A8C8B7C8CFCDACB7FEBDC7C9ABA3ACCEB4D6B4D0D0B2D9D7F7");render();return true end
    local peer=reader.peerInfo(reader.selected);local fn=name=="ReaderInvite" and type(group)=="table" and group.InviteByName or type(social)=="table" and (name=="ReaderFriend" and social.AddFriend or social.AddIgnore)
    local ok=false;if type(fn)=="function" then ok=pcall(function() if name=="ReaderInvite" then fn(ws(peer)) else fn(ws(peer),ws("")) end end) end
    reader.notice=ok and bytes("D2D1CCE1BDBBD3CECFB7B4A6C0EDA3ACC7EBB2E9BFB4D3CECFB7CCE1CABE") or bytes("B5B1C7B0D3CECFB7BDD3BFDAB2BBBFC9D3C3");render();return true
  end
  if name=="ReaderOpacity" then reader.opacity=reader.opacity-0.2;if reader.opacity<0.19 then reader.opacity=1 end;reader.save();render();return true end
  if name=="ReaderLock" then reader.locked=not reader.locked;reader.save();render();return true end
  if name=="ReaderSession" then
    reader.currentOnly=not reader.currentOnly;reader.dialog=nil;reader.restore=true;page=nil;pageStart=nil;scrollOffset=0;reader.save();render();return true
  end
  return name:match("^Reader")~=nil
end
function reader.draw(width,height,serviceReserve,contentY,themedPanels,colors)
  local visible=not settingsOpen and not reader.dialog and not settings.compact
  local gap=(compactStatus and 4 or 6)/layoutScale;local rowHeight=math.max(30,30/layoutScale)
  local toolY=58+serviceReserve+rowHeight+gap
  -- Keep lightweight channel tabs at the left, with search and More at the right.
  reader.badge()
  button("ReaderChannels",nil,false)
  local shortcuts={"ReaderAllChannels","ReaderParty","ReaderGuild","ReaderWhisper"}
  local font=math.max(15,scaledFont(15))/layoutScale
  local shortcutX,shortcutWidths={},{}
  local x=12
  for index,name in ipairs(shortcuts) do
    local cell=math.max(index==1 and 74 or 58,(font*(index==1 and 4 or 2)+12/layoutScale))
    shortcutX[index]=x;shortcutWidths[index]=cell
    place(child(name),x,toolY,cell,rowHeight)
    button(name,nil,visible);x=x+cell+gap
  end
  local utilityWidth=math.max(70,font*2+12/layoutScale)
  local moreX=width-12-utilityWidth
  local searchX=moreX-gap-utilityWidth
  place(child("ReaderSearch"),searchX,toolY,utilityWidth,rowHeight);button("ReaderSearch",nil,visible)
  place(child("ReaderTools"),moreX,toolY,utilityWidth,rowHeight);button("ReaderTools",nil,visible)
  if visible then
    button("ReaderAllChannels",bytes("C8ABB2BFC6B5B5C0"),true)
    button("ReaderParty",bytes("B6D3CEE9"),true)
    button("ReaderGuild",bytes("B9ABBBE1"),true)
    button("ReaderWhisper",bytes("CBBDC1C4"),true)
    button("ReaderSearch",bytes("CBD1CBF7"),true)
    button("ReaderTools",reader.storageOk==false and bytes("CEB4B1A3B4E6") or bytes("B8FCB6E0"),true)
  end
  local selectedChannel=reader.filter=="whisper" and 4 or reader.filter=="guild" and 3 or reader.filter=="party" and 2 or 1
  local activeChannel=child("ActiveChannelTab")
  place(activeChannel,shortcutX[selectedChannel]+8,toolY+rowHeight-2,shortcutWidths[selectedChannel]-16,2)
  if activeChannel then activeChannel:Show(visible) end
  for _,theme in ipairs(themeOrder) do local w=child(theme.prefix.."ReaderPanel");if w then pcall(function() w:SetFade(reader.opacity) end) end end
  for _,name in ipairs({"DragHandle","ResizeHandle"}) do local w=child(name);if w then pcall(function() w:SetTransparentInput(reader.locked) end) end end
  local modalNames={"ReaderTitle","ReaderHint","ReaderInput","ReaderApply","ReaderClose","ReaderCopyOriginal","ReaderCopyTranslation","ReaderCopyBoth","ReaderCopyName","ReaderPeer","ReaderFriend","ReaderIgnore","ReaderInvite","ReaderLock","ReaderSession"}
  for _,name in ipairs(modalNames) do local w=child(name);if w then w:Show(false) end end
  if not reader.dialog then return end
  local scale=layoutScale
  local statusPlacement=child("Status"):GetPlacementPlain()
  local y=math.max(68+serviceReserve,(statusPlacement.posY+statusPlacement.sizeY+10)/scale)
  themedPanels("SettingsPanel",8,y-8/scale,width-16,height-y-4/scale,true)
  local titles={message=bytes("CFFBCFA2B2D9D7F7"),copy=bytes("B8B4D6C6CEC4B1BE"),search=bytes("CBD1CBF7B1A3C1F4B5C4C1C4CCEC"),channels=bytes("D7D4B6A8D2E5C6B5B5C0D7E9BACF"),tools=bytes("B8FCB6E0"),medal=bytes("B3C9BECDCFEAC7E9")}
  local titleHeight=(uiFont(17,18)+6)/scale
  label("ReaderTitle",titles[reader.dialog] or "",17,colors.accent);place(child("ReaderTitle"),28,y,width-56,titleHeight)
  local hint=reader.notice~="" and reader.notice or reader.storageOk==false and bytes("BDC7C9ABC6ABBAC3B1A3B4E6CAA7B0DCA3ACB1BEB4CEC9E8D6C3BDF6D4DAC4DAB4E6D6D0B1A3C1F4") or reader.dialog=="message" and bytes("B8B4D6C6BBF2B2E9BFB4B4CBC8CBCFFBCFA2A3BBBAC3D3D1A1A2C6C1B1CEA1A2D7E9B6D3BDF6D6A7B3D6BFC9C8B7C8CFB5C4CDACB7FEBDC7C9AB")
    or reader.dialog=="search" and bytes("CBD1CBF7D4ADCEC4A1A2D2EBCEC4BBF2CDE6BCD2C3FBA3BBBDF6B2E9D1AFB5B1C7B0B1A3C1F4BCC7C2BCA3ACB2BBB7A2CBCDCFFBCFA2")
    or reader.dialog=="channels" and bytes("CAE4C8EBC6B5B5C0B1E0BAC5A3ACD2D4B6BABAC5B7D6B8F4A1A3C1F4BFD5B1EDCABEB2BBCFD4CABEC8CEBACEC6B5B5C0")
    or (reader.dialog=="copy" or reader.dialog=="medal") and bytes("B5E3BBF7CEC4B1BEBFF2BAF3B0B4204374726C2B41A1A24374726C2B4320B8B4D6C6A3BBB2BBBBE1B7A2CBCDC1C4CCEC")
    or bytes("CBF8B6A8BAF3B1EACCE2BACDD3D2CFC2BDC7B2BBBFC9CDCFB6AFA3BBC8D4BFC9B4D3B8FCB6E0D6D0BDE2CBF8A1A3")
  if reader.dialog=="channels" then
    local values={};for _,id in ipairs(data.observedChannels or {}) do values[#values+1]=tostring(id)..":"..channelCaption(id) end
    if #values>0 then hint=hint.." | "..table.concat(values," / ") end
  end
  local actions={}
  local function action(name,text) actions[#actions+1]={name=name,text=text} end
  local hasInput=reader.dialog=="search" or reader.dialog=="channels" or reader.dialog=="copy" or reader.dialog=="medal"
  if reader.dialog=="search" or reader.dialog=="channels" then action("ReaderApply",bytes("D3A6D3C3"))
  elseif reader.dialog=="message" then
    action("ReaderCopyOriginal",bytes("B8B4D6C6D4ADCEC4"));action("ReaderCopyTranslation",bytes("B8B4D6C6D2EBCEC4"));action("ReaderCopyBoth",bytes("B8B4D6C6C8ABB2BF"))
    action("ReaderCopyName",bytes("B8B4D6C6C3FBD7D6"))
    if reader.canPeer(reader.selected) then
      action("ReaderPeer",bytes("B2E9BFB4B4CBC8CBCFFBCFA2"))
    end
    if reader.canSocial(reader.selected) then action("ReaderFriend",bytes("BCD3BAC3D3D1"));action("ReaderIgnore",bytes("C6C1B1CE"));action("ReaderInvite",bytes("D1FBC7EBD7E9B6D3")) end
  elseif reader.dialog=="tools" then
    action("ReaderChannels",(reader.filter=="custom" and "[+] " or "")..bytes("D7D4B6A8D2E5"))
    action("ReaderLock",reader.locked and bytes("BDE2CBF8B4B0BFDA") or bytes("CBF8B6A8B4B0BFDA"))
    action("ReaderSession",reader.currentOnly and bytes("BDF6B1BEB4CEBBE1BBB0") or bytes("C8ABB2BFBBE1BBB0"))
  end
  local shortViewport=height*scale<280
  local gap=(shortViewport and 4 or 8)/scale
  local controlHeight=(shortViewport and 24 or 30)/scale
  local cols=reader.dialog=="tools" and 2 or reader.dialog=="message" and height*scale<360 and 4 or 3
  local rows=math.ceil(#actions/cols)
  local closeInset=(shortViewport and 8 or 12)/scale
  local closeY=height-closeInset-controlHeight
  local inputHeight=hasInput and 38/scale or 0
  local reserved=inputHeight+(hasInput and gap or 0)+rows*(controlHeight+gap)+(hasInput and #actions>0 and 0 or controlHeight+gap)
  local hintTop=y+titleHeight+gap
  local hintLineHeight=(uiFont(12)+4)/scale
  local maxHintRows=math.max(1,math.floor((height-closeInset-hintTop-reserved)/hintLineHeight))
  local wrapped,hintRows=composeTextLines(hint,width-56,uiTextSize(12))
  if hintRows>maxHintRows then
    local lines={};for line in (wrapped.."\n"):gmatch("(.-)\n") do if #lines<maxHintRows then lines[#lines+1]=line end end
    lines[#lines]=lines[#lines].."...";wrapped=table.concat(lines,"\n");hintRows=maxHintRows
  end
  label("ReaderHint",wrapped,12,reader.notice~="" and "0xFFFFCF89" or colors.muted);place(child("ReaderHint"),28,hintTop,width-56,hintRows*hintLineHeight)
  local actionY=hintTop+hintRows*hintLineHeight+gap
  if hasInput then
    local input=child("ReaderInput")
    themedPanels("ComposeInputPanel",28,actionY,width-56,inputHeight,true)
    if input then
      place(input,28,actionY,width-56,inputHeight);input:Show(true)
      pcall(function() input:SetTextAttributes(false,ws(""),{[ws("fontsize")]=tostring(uiFont(16,16)),[ws("color")]="0xFFFFFFFF"}) end)
      if not reader.inputReady then
        local ok,result=pcall(function() return input:SetText(ws(reader.inputValue or "")) end)
        reader.inputReady=ok and result~=false
        if not reader.inputReady then
          pcall(function() input:SetText(ws("")) end)
          reader.notice=bytes("CEC4B1BEBFF2D4DDB2BBBFC9D3C3A3ACC7EBB9D8B1D5BAF3D6D8CAD4A1A3")
        end
      end
    end
    actionY=actionY+inputHeight+gap
  end
  -- Size each row by its actual captions so the six-character peer action
  -- remains readable even in the four-column short-screen message card.
  for row=0,rows-1 do
    local first=row*cols+1;local count=math.min(cols,#actions-row*cols)
    local minima,total={},0
    for col=1,count do
      local text=actions[first+col-1].text;local units,at=0,1
      while at<=#text do
        local wide=text:byte(at)>=129 and text:byte(at)<=254 and at<#text
        units=units+(wide and 1 or 0.7);at=at+(wide and 2 or 1)
      end
      minima[col]=units*math.max(15,scaledFont(17))/scale+16/scale;total=total+minima[col]
    end
    local extra=(width-56-(count-1)*gap-total)/count;local x=28
    for col=1,count do
      local entry=actions[first+col-1];local cell=minima[col]+extra
      place(child(entry.name),x,actionY+row*(controlHeight+gap),cell,controlHeight);button(entry.name,entry.text,true)
      x=x+cell+gap
    end
  end
  -- Search/apply and close may share the bottom row; message actions reserve
  -- their own close row, including in a short 240px offline viewport.
  place(child("ReaderClose"),width-28-96/scale,closeY,96/scale,controlHeight);button("ReaderClose",bytes("B9D8B1D5"),true)
end

-- Settings use clear groups and generous hit targets while preserving compact mode.
local function settingsGeometry(width,reserve,availableHeight,menuVisible)
  local px=1/layoutScale
  local g={left=28,right=width-28,gap=10,top=56+reserve,compact=false}
  g.titleY=60+reserve;g.titleH=math.max(26,24*px);g.hintH=math.max(22,18*px)
  g.rowH=math.max(34,25*px);g.stride=math.max(38,30*px)
  g.rowY=math.max(92+reserve,g.titleY+g.titleH+7*px)
  g.labelH=math.max(24,(uiFont(15)+4)*px)
  g.controlsX=28+math.max(112,68*px)+16
  g.selectWidth=width-g.controlsX-28
  g.footer=reader.storageOk==false and bytes("BDC7C9ABC6ABBAC3B1A3B4E6CAA7B0DCA3ACB1BEB4CEC9E8D6C3BDF6D4DAC4DAB4E6D6D0B1A3C1F4") or bytes("D0DEB8C4D7D4B6AFB1A3B4E620A1A420B7D6C0E0BDF6D3B0CFECCFD4CABEA3ACD6D0CEC4D4ADCEC4D6B1BDD3B1A3C1F4")
  local count
  g.footer,count=composeTextLines(g.footer,width-56,uiTextSize(11))
  g.footerH=math.max(22,count*(uiTextSize(11)+4))
  g.fontY=g.rowY
  g.providerY=g.fontY+g.stride
  g.displayTitleY=g.providerY+g.stride+3*px
  g.displayY=g.displayTitleY+20*px
  g.themeTitleY=g.displayY+2*g.stride+3*px
  g.themeY=g.themeTitleY+20*px
  g.bottomY=g.themeY+g.stride+4*px
  g.footerY=g.bottomY+g.stride+4*px
  g.bottom=math.max(374+reserve,g.footerY+g.footerH+10*px)
  local normalMenuBottom=g.themeY+g.rowH+4*px+#themeOrder*(math.max(29,24*px)+3)+10
  if g.bottom+8*px>availableHeight or menuVisible and normalMenuBottom>availableHeight then
    g.compact=true;g.gap=5*px;g.titleY=g.top+4*px
    g.titleH=(uiFont(17,18)+4)*px;g.hintH=(uiFont(12)+3)*px
    g.rowH=math.max(28*px,22*px);g.stride=29*px;g.rowY=g.titleY+g.titleH+3*px
    g.labelH=(uiFont(15)+3)*px
    g.fontY=g.rowY;g.providerY=g.fontY+g.stride
    g.displayTitleY=g.providerY+g.stride+2*px
    g.displayY=g.displayTitleY+17*px
    g.themeTitleY=g.displayY+g.stride+3*px
    g.themeY=g.themeTitleY+17*px
    g.bottomY=g.themeY+g.stride+3*px
    g.footer=reader.storageOk==false and bytes("C9E8D6C3B1A3B4E6CAA7B0DCA3ACB1BEB4CED4DDB4E6") or bytes("D0DEB8C4D7D4B6AFB1A3B4E6")
    g.footerH=(uiFont(11)+3)*px;g.footerY=g.bottomY+g.stride+3*px
    g.bottom=g.footerY+g.footerH+5*px
  end
  g.menuCols=g.compact and (availableHeight*layoutScale<=280 and 3 or 2) or 1
  g.menuX=g.compact and g.left-4*px or g.controlsX-4
  g.menuY=g.compact and g.rowY-2*px or g.themeY+g.rowH+4*px
  g.menuW=g.compact and width-56+8*px or g.selectWidth+8
  g.menuRowH=g.compact and 26*px or math.max(29,24*px);g.menuGap=g.compact and 5*px or 3
  g.menuH=math.ceil(#themeOrder/g.menuCols)*(g.menuRowH+g.menuGap)-g.menuGap+8*px
  g.menuBottom=g.menuY+g.menuH
  g.contentY=g.bottom+18*px
  return g
end

render=function()
  providerControl.sync()
  local sessionChanged=reader.updateSession()
  reader.syncClipboard()
  if sessionChanged then itemIcons.safeCall("reset",itemIcons.reset,reader.currentSession) end
  clearItemBindings()
  itemIcons.currentSession=reader.currentSession
  itemIcons.safeCall("restore",itemIcons.restore,reader.currentSession)
  local space=screen()
  local customSize=settings.windowWidth~=nil and settings.windowHeight~=nil
  local availableWidth=math.max(1,space.fullVirtualSizeX-12)
  local actualWidth=customSize and number(settings.windowWidth,700,math.min(420,availableWidth),availableWidth)
    or math.min(700,availableWidth)
  -- Work in design units, then scale placement and integer fonts together.
  -- Legacy presets remain unchanged until the player first resizes the frame.
  layoutScale=(customSize or actualWidth<700) and number(actualWidth/700,1,0.65,1.25) or 1
  local width=actualWidth/layoutScale
  local availableHeight=space.fullVirtualSizeY/layoutScale
  -- One comfortable spacing, independent of preferences saved by older builds.
  -- Preserve comfortable spacing, but reserve enough virtual height for a
  -- fixed pixel line step when the device-to-interface ratio is below one.
  local textLineHeight=math.max(settings.fontSize,itemIcons.lineStep(scaledFont(settings.fontSize),space)/layoutScale)
  local rowGap=math.max(5,26/layoutScale-textLineHeight)
  local rowHeight=textLineHeight+rowGap
  local composeStatus,composeStatusLines=composeTextLines(composeMessage(),width-56,uiTextSize(12))
  local composeFooter,composeFooterLines=composeTextLines(bytes("C7EBB0B4D3CECFB7C1C4CCECBFECBDDDBCFCA3A8CDA8B3A320456E746572A3A9B4F2BFAACAE4C8EBC0B8A3BBCCEEC8EBBAF3CAD6B6AFB7A2CBCD"),width-56,uiTextSize(12))
  local composeStatusHeight=math.max(20,composeStatusLines*(uiTextSize(12)+5))
  local composeFooterHeight=math.max(20,composeFooterLines*(uiTextSize(12)+5))
  local composeCardHeight=146+composeStatusHeight+composeFooterHeight
  local composeReserve=compose.open and composeCardHeight+16 or 0
  local serviceText=(data.serviceState=="error" or data.serviceState=="warning") and statusBytes(data.serviceMessageGbk) or nil
  local providerText=providerControl.message()
  if providerText then serviceText=serviceText and serviceText.." | "..providerText or providerText end
  local serviceLines,serviceCount="",0
  if serviceText then serviceLines,serviceCount=composeTextLines(serviceText,width-32,uiTextSize(14)) end
  local serviceHeight=serviceText and math.max(24,serviceCount*(uiTextSize(14)+5)) or 0
  statusWidth=width-24
  compactStatus=space.fullVirtualSizeY<420
  -- Timing and the complete movement/resize hint use separate rows. Reserve
  -- for the longest bounded values so ticking never relays out the reader.
  local statusCapacity=bytes("B5C8B4FDD6FACAD6C1ACBDD3207C20B6D3C1D03AB4A6C0EDD6D020D2D1D3C3333539393939C3EB202F20B4FD35303030CCF520D7EEBEC3333539393939C3EB").." | "..bytes("B5B1C7B0B7ADD2EBA3BA").."Pollinations AI"
  local _,statusRows=composeTextLines(statusCapacity,statusWidth,uiTextSize(12))
  local _,hintRows=composeTextLines(bytes("B1EACCE2CDCFB6AFD4DDB2BBBFC9D3C3207C20D3D2CFC2BDC7C0ADC9EC"),statusWidth,uiTextSize(12))
  -- A single readable status line replaces the former page-button row.
  local footerReserve=math.max(28,(uiFont(12)+12)/layoutScale)
  local scrollArrowSize=math.max(22,24/layoutScale)
  -- This geometry is reused after short cards choose their final scale. Fonts
  -- have physical minimum sizes, so scaling previously calculated boxes again
  -- would crop the brand and shrink the action targets below those minima.
  local header={}
  function header.reflow()
    local scale=layoutScale
    local actionFont=math.max(15,scaledFont(17))
    header.gap=6/scale;header.height=math.max(30,30/scale)
    header.shortCaption=actualWidth<560
    header.compactWidth=math.max(76,(2*actionFont+12)/scale)
    header.settingsWidth=math.max(82,((settingsOpen and not header.shortCaption and 4.8 or 2)*actionFont+12)/scale)
    header.composeWidth=math.max(header.shortCaption and 80 or 100,((header.shortCaption and 2 or 4)*actionFont+12)/scale)
    header.clearWidth=math.max(64,(2*actionFont+12)/scale)
    -- Reserve a stable three-digit count (the source ledger is capped at 512).
    header.unreadWidth=math.max(114,(6*math.max(15,scaledFont(15))+12)/scale)
    header.unreadVisible=not settingsOpen and not reader.dialog and not settings.compact
    header.actionsWidth=header.compactWidth+header.settingsWidth+header.composeWidth+header.clearWidth+3*header.gap
      +(header.unreadVisible and header.unreadWidth+header.gap or 0)
    header.glyphSize=math.max(30,(uiFont(17,18)+4)/scale)
    header.titleX=math.max(52,12+header.glyphSize+8/scale)
    header.narrow=width-header.titleX-24-header.actionsWidth<((4+0.7*(#ADDON_VERSION+2))*uiFont(16,16)+2)/scale
    header.titleHeight=math.max(20,(uiFont(16,16)+4)/scale)
    header.subtitleY=4+header.titleHeight+2/scale
    header.subtitleHeight=math.max(14,(uiFont(10,11)+3)/scale)
    header.subtitleWidth=math.max(132,(8*uiFont(10,11)+6)/scale)
    header.actionY=header.narrow and header.subtitleY+header.subtitleHeight+4/scale or 4
    header.statusY=header.narrow and header.actionY+header.height+6/scale or header.subtitleY+header.subtitleHeight+4/scale
    -- Integer pixel advances prevent separately rounded sibling rows from
    -- overlapping by one pixel at fractional window scales.
    header.statusLineHeight=math.ceil(uiFont(12)+4*scale)/scale
    header.statusHeight=(compactStatus and math.max(2,statusRows) or statusRows+hintRows)*header.statusLineHeight+2
    header.statusExtra=math.max(0,header.statusHeight-22)
    header.brandReserve=math.max(0,header.statusY-34)
    header.extra=math.max(0,5+(uiFont(16,16)+6)/scale-header.statusY)
    header.reserve=header.brandReserve+header.extra+header.statusExtra+(serviceText and serviceHeight+10 or 0)
  end
  header.reflow()
  local serviceReserve=header.reserve
  local menuVisible=settingsOpen and themeMenuOpen
  local settingsLayout=settingsGeometry(width,serviceReserve,availableHeight,menuVisible)
  local menuBottom=settingsLayout.menuBottom
  local barRowHeight=math.max(30,30/layoutScale)
  local filterReserve=settingsOpen and 0 or 2*barRowHeight+(compactStatus and 14 or 22)/layoutScale-2
  local contentY=settingsOpen and settingsLayout.contentY or 60+serviceReserve+filterReserve
  local requestedHeight=customSize and number(settings.windowHeight,300,160*layoutScale,space.fullVirtualSizeY)/layoutScale
    or availableHeight
  local minimumHeight=contentY+2*textLineHeight+footerReserve+composeReserve
  if customSize and not settingsOpen and not reader.dialog and not compose.open then
    -- A saved reader size must fit its navigation before history overflows,
    -- otherwise incoming messages can grow the window after compact restore.
    minimumHeight=math.max(minimumHeight,contentY+2*scrollArrowSize+32/layoutScale+footerReserve)
  end
  if reader.dialog then minimumHeight=math.max(minimumHeight,410+serviceReserve) end
  if menuVisible then minimumHeight=math.max(minimumHeight,menuBottom+12) end
  local expandedHeight=customSize and math.min(availableHeight,math.max(requestedHeight,minimumHeight)) or availableHeight
  local settingsOnly=reader.dialog~=nil or (settingsOpen or compose.open) and expandedHeight<minimumHeight-2
  local pieces={}
  local actionWidth=math.max(24,24/layoutScale)
  -- Horizontal glyph advances use the rendered font in virtual design units.
  -- Pixel lineSpacing converts on Y only; using that taller step for X wasted
  -- another fraction of each row on lower device/interface scale ratios.
  -- Keep a small pixel margin at the right edge. All widths use the same
  -- font/coordinate conversion at every size; there is no narrow-only cutoff.
  local columns=itemIcons.textColumns(width-54-actionWidth-6/layoutScale,scaledFont(settings.fontSize)/layoutScale)
  local rows=data.rows or {}
  local first,last,step=1,#rows,1
  local previousSession,sessionNumber=nil,0
  if data.rowOrder~="oldest-first" then first,last,step=#rows,1,-1 end
  for index=first,last,step do
    local row=rows[index]
    local channel=tonumber(row.channel) or -1
    if include(channel) and reader.matches(row) and not cleared[rowId(row,index)] then
      local session=bytes(row.session or "")
      if session~="" and session~=previousSession then
        sessionNumber=sessionNumber+1;previousSession=session
        for _,separator in ipairs(entryPieces(bytes("A1AAD3CECFB7BBE1BBB020")..tostring(sessionNumber)..bytes("A1AA"),"",columns,"0xFF989898","LogColorBlack","",nil,nil)) do pieces[#pieces+1]=separator end
      end
      local who=bytes(row.who or "")
      local timestamp=settings.showTimestamp and formatTimestamp(row.capturedAtMs) or ""
      local prefix=(timestamp~="" and ("["..timestamp.."] ") or "")
        ..(settings.showChannel and ("["..channelCaption(channel,row.nativeStyle,true).."] ") or "")
        ..(settings.showNickname and who~="" and (who..": ") or "")
      if row.kind=="whisper" then
        local shard=bytes(row.shard or "");local suffix=shard~="" and ("@"..shard) or ""
        prefix=(row.direction=="out" and (bytes("5BCED2202D3E20")..bytes(row.recipient or "")..suffix.."] ") or ("["..who..suffix..bytes("202D3E20CED25D20")))
      end
      if row.translationState=="pending" then prefix=prefix..bytes("5BB4FDD2EB5D20") elseif row.translationState=="failed" then prefix=prefix..bytes("5BD2EBCEC4CAA7B0DC5D20") elseif row.translationState=="paused" then prefix=prefix..bytes("5BD2D1D4DDCDA35D20") elseif row.translationState=="dropped" then prefix=prefix..bytes("5BD2D1CCF8B9FD5D20") end

      local rawOriginal=bytes(row.orig or "")
      local translated=bytes(row.zh or "")
      local translatedObjects=row.translatedObjects
      -- Localized system/NPC and Chinese player rows use the original as
      -- their display body. Keep object links without echoing identical text.
      if translated=="" then translated=rawOriginal;translatedObjects=row.objects end
      if translated==rawOriginal and (translatedObjects==nil or translatedObjects=="") then translatedObjects=row.objects end
      local original=settings.showOriginal and rawOriginal~=translated and rawOriginal or ""
      local rowColor,rowStyle=channelColor(channel,row.nativeStyle,row.nativeClass)
      for part,piece in ipairs(entryPieces(translated,original,columns,rowColor,rowStyle,prefix,translatedObjects,row.objects)) do
        piece.readerId=rowId(row,index);piece.readerSource=reader.source(row,index);piece.readerPart=part;piece.readerRow=row
        pieces[#pieces+1]=piece
      end
    end
  end
  local function pieceHeight(index)
    local piece=pieces[index]
    return piece and (textLineHeight*(piece.lines or 1)+rowGap) or rowHeight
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
    local budget=math.max(rowHeight,(customSize and expandedHeight or availableHeight)-contentY-footerReserve-composeReserve)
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
  maxScrollOffset=math.max(0,#pieces-pageRows)
  scrollOffset=math.max(0,math.min(maxScrollOffset,scrollOffset or 0))
  totalPages=math.max(1,math.ceil(#pieces/pageRows))
  reader.restorePosition(pieces)
  local visibleStart
  if pageStart then
    page=math.max(1,math.min(totalPages,math.floor((pageStart-1)/pageRows)+1))
    visibleStart=math.max(1,math.min(#pieces,pageStart))
  else
    page=scrollOffset==0 and totalPages or math.max(1,math.min(totalPages,math.floor((maxScrollOffset-scrollOffset)/pageRows)+1))
    visibleStart=math.max(1,maxScrollOffset-scrollOffset+1)
  end
  itemIcons.safeCall("expected",itemIcons.setExpected,pieces,visibleStart,pageRows,not settingsOnly and not menuVisible and not settings.compact)
  if not settings.compact and not reader.dialog and not settingsOpen then reader.position(pieces,visibleStart,pageRows) end
  local visibleHeight=segmentHeight(visibleStart,pageRows)
  local height=reader.dialog and math.min(410+serviceReserve,availableHeight) or customSize and expandedHeight or settingsOnly and math.min((compose.open and 60+composeReserve or (menuVisible and menuBottom+12-serviceReserve or 278))+serviceReserve,availableHeight)
    or contentY+math.max(rowHeight,visibleHeight)+footerReserve+composeReserve
  if settings.compact then height=40 end
  -- A short final history page still needs room for two arrows, a draggable
  -- track and the footer. Do not collapse those controls onto one another.
  if not settings.compact and maxScrollOffset>0 and not settingsOnly and not menuVisible then
    height=math.min(availableHeight,math.max(height,contentY+2*scrollArrowSize+32/layoutScale+footerReserve+composeReserve))
  end
  if not settings.compact and settingsOpen and settingsOnly then height=math.min(availableHeight,math.max(height,settingsLayout.bottom+4/layoutScale)) end
  if not settings.compact and menuVisible then height=math.min(availableHeight,math.max(height,menuBottom+12)) end
  -- A small physical game area still needs every setting/input control to fit.
  -- Scale the entire card once more rather than hiding its bottom actions.
  local cardMinimumHeight=compose.open and 60+composeReserve+serviceReserve+filterReserve or settingsOpen and settingsLayout.bottom+4/layoutScale or contentY-14
  if menuVisible then cardMinimumHeight=math.max(cardMinimumHeight,menuBottom+12) end
  if reader.dialog then cardMinimumHeight=410+serviceReserve end
  if not settings.compact and (compose.open or reader.dialog) and height<cardMinimumHeight then
    local fit=height/cardMinimumHeight
    layoutScale=layoutScale*fit;width=actualWidth/layoutScale
    height=height/fit
    header.reflow();serviceReserve=header.reserve
    contentY=60+serviceReserve+filterReserve
  end
  if settings.compact then
    -- The collapsed strip has its own readable, content-sized geometry.
    -- Keep the expanded dimensions in settings for the next restore.
    layoutScale=1
    local caption=reader.compactTitle(#reader.availableUnread())
    local units,index=0,1
    while index<=#caption do
      local length,advance=entryCharacter(caption,index)
      units=units+advance;index=index+length
    end
    width=math.min(availableWidth,math.max(208,math.ceil(units*uiFont(16)*0.6)+108))
    actualWidth=width;height=40
  end
  local actualHeight=math.floor(height*layoutScale+0.5)
  local composeY=height-composeCardHeight-8
  local readerBottom=compose.open and composeY-8 or height
  if not settings.compact and not settingsOpen and not compose.open then readingHeight=actualHeight end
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
  themedPanels("HeaderPanel",8,2,width-16,settings.compact and 36 or 56+header.brandReserve+header.extra+header.statusExtra,true)
  themedPanels("BrandPanel",8,4,header.glyphSize+8,header.glyphSize+2,not settings.compact)
  themedPanels("FilterPanel",8,56+serviceReserve-3,width-16,filterReserve+6,not settings.compact)
  local headerGap=header.gap
  local compactWidth,settingsWidth,composeWidth,clearWidth=header.compactWidth,header.settingsWidth,header.composeWidth,header.clearWidth
  local compactX=width-12-compactWidth
  local settingsX=compactX-headerGap-settingsWidth
  local composeX=settingsX-headerGap-composeWidth
  local clearX=composeX-headerGap-clearWidth
  local unreadX=header.unreadVisible and clearX-headerGap-header.unreadWidth or clearX
  place(child("DragHandle"),8,4,math.max(1,(header.narrow and width-20 or unreadX-20)),header.titleHeight+header.subtitleHeight+2/layoutScale)
  place(child("Compact"),compactX,header.actionY,compactWidth,header.height);button("Compact",settings.compact and bytes("D5B9BFAA") or bytes("CAD5C6F0"),true)
  local colors=uiColors()
  local titleText=bytes("C1C4CCECB7ADD2EB").." v"..ADDON_VERSION;local titleColor=colors.accent
  if settings.compact then titleText,titleColor=reader.compactTitle(#reader.availableUnread()) end
  label("Title",titleText,16,titleColor)
  place(child("Title"),header.titleX,4,math.max(1,(header.narrow and width-12 or unreadX-12)-header.titleX),header.titleHeight)
  label("BrandGlyph",bytes("D2EB"),17,colors.accent)
  place(child("BrandGlyph"),12,5,header.glyphSize,header.glyphSize)
  label("BrandSubtitle",bytes("4C4220A1A420414C4C4F4453"),10,colors.muted)
  place(child("BrandSubtitle"),header.titleX,header.subtitleY,header.subtitleWidth,header.subtitleHeight)
  if settings.compact then
    place(child("DragHandle"),8,4,width-88,32)
    place(child("Title"),12,5,width-100,28)
    place(child("Compact"),width-80,4,72,30)
  end
  place(child("Compose"),composeX,header.actionY,composeWidth,header.height)
  button("Compose",bytes(header.shortCaption and (compose.open and "B9D8B1D5" or "B7A2D1D4") or (compose.open and "CAD5C6F0B7A2D1D4" or "D6D0CEC4B7A2D1D4")),true)
  place(child("ReaderUnread"),unreadX,header.actionY,header.unreadWidth,header.height)
  place(child("Clear"),clearX,header.actionY,clearWidth,header.height)
  button("Clear",bytes("C7E5C6C1"),not settings.compact and not reader.dialog)
  place(child("Settings"),settingsX,header.actionY,settingsWidth,header.height)
  button("Settings",(settingsOpen and not header.shortCaption and "[-] " or "")..bytes("C9E8D6C3"),not settings.compact and not reader.dialog)
  statusWidth=width-24
  updateStatus()
  local statusY=header.statusY+header.extra
  local statusLineHeight=header.statusLineHeight
  for index,name in ipairs({"Status","Status2","Status3","Status4","Status5","Status6","Status7","Status8"}) do
    place(child(name),12,statusY+(index-1)*statusLineHeight,width-24,statusLineHeight)
  end
  label("ServiceAlert",serviceLines,14,"0xFFFFD391")
  place(child("ServiceAlert"),16,57+header.brandReserve+header.statusExtra+header.extra,width-32,math.max(1,serviceHeight))
  local alert=child("ServiceAlert");if alert then alert:Show(serviceText~=nil) end
  local filterWidth=math.floor((width-24-4*(#readingViews-1))/#readingViews)
  for index,entry in ipairs(readingViews) do
    place(child(entry.button),12+(index-1)*(filterWidth+4),58+serviceReserve,filterWidth,barRowHeight)
    button(entry.button,bytes(entry.title),not settingsOpen and not reader.dialog and not settings.compact)
  end
  local activeView=child("ActiveViewTab")
  local activeViewIndex=1
  for index,entry in ipairs(readingViews) do if settings.view==entry.key then activeViewIndex=index;break end end
  place(activeView,12+(activeViewIndex-1)*(filterWidth+4)+filterWidth*0.22,58+serviceReserve+barRowHeight-2,filterWidth*0.56,2)
  if activeView then activeView:Show(not settingsOpen and not reader.dialog and not settings.compact) end
  themedPanels("ComposePanel",8,composeY,width-16,composeCardHeight,compose.open)
  themedPanels("ComposeInputPanel",28,composeY+42,width-56,36,compose.open)
  for _,name in ipairs({"ComposeTitle","ComposeState","ComposeFooter","ComposeInput"}) do
    local w=child(name);if w then w:Show(compose.open) end
  end
  for _,name in ipairs({"ComposeRu","ComposeEn","ComposeTranslate","ComposeCancel"}) do button(name,nil,compose.open) end
  if compose.open then
    label("ComposeTitle",bytes("D6D0CEC4B7A2D1D4"),17,colors.accent);place(child("ComposeTitle"),28,composeY+8,width-324,math.max(26,24/layoutScale))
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
  local settingButtons={"FontDown","FontUp","FontNormal","FontLarge","FontHuge","Original","Nickname","Timestamp","Channel","ThemeSelect","Routine","Restore","Refresh","ReaderOpacity","ProviderNext"}
  for _,name in ipairs(settingButtons) do button(name,nil,settingsOpen) end
  for _,theme in ipairs(themeOrder) do button(theme.button,nil,false) end
  for _,name in ipairs({"SettingsTitle","SettingsHint","FontLabel","FontValue","DisplayLabel","ThemeLabel","SettingsFooter"}) do local w=child(name);if w then w:Show(settingsOpen) end end
  local g=settingsLayout
  themedPanels("SettingsPanel",8,g.top,width-16,g.bottom-g.top,settingsOpen)
  themedPanels("ThemeMenuPanel",g.menuX,g.menuY,g.menuW,g.menuH,menuVisible)
  if settingsOpen then
    local px=1/layoutScale
    local controlsX=g.controlsX
    local function choice(name,text,selected,x,y,w,h)
      place(child(name),x,y,w,h or g.rowH)
      button(name,(selected and "[+] " or "")..text,true)
    end
    local function settingLabel(name,text,x,y,w,h,size,color)
      label(name,text,size or 13,color or colors.muted);place(child(name),x,y,w,h or g.labelH)
    end
    settingLabel("SettingsTitle",bytes("D4C4B6C1C9E8D6C3"),28,g.titleY,180*px,g.titleH,17,colors.accent)
    settingLabel("SettingsHint",bytes("CFD4CABEC3BF20")..tostring(refreshSeconds)..bytes("20C3EBCBA2D0C2"),width-28-180*px,g.titleY+2*px,180*px,g.hintH,12)
    local fontY=g.fontY
    local fontX=g.compact and 28+60*px or controlsX
    local fontStep=g.compact and 40*px or 70
    local fontButton=g.compact and 36*px or 62
    settingLabel("FontLabel",bytes("D7D6BAC5"),28,fontY+2*px,fontX-28-8*px,g.labelH)
    choice("FontDown","-",false,fontX,fontY,fontButton,g.rowH)
    settingLabel("FontValue",tostring(settings.fontSize),fontX+fontStep,fontY+2*px,g.compact and 34*px or 54,g.labelH,15,colors.accent)
    choice("FontUp","+",false,fontX+(g.compact and 80*px or 132),fontY,fontButton,g.rowH)
    choice("ProviderNext",providerControl.caption(),false,28,g.providerY,width-56,g.rowH)
    local providerButton=child("ProviderNext");if providerButton then pcall(function() providerButton:Enable(providerControl.request==nil) end) end
    settingLabel("DisplayLabel",bytes("EAC7B3C6CFD4CABE"),28,g.displayTitleY,width-56,18*px,12,colors.accent)
    local names={"Original","Nickname","Timestamp","Channel"}
    local texts={bytes("D4ADCEC4"),bytes("EAC7B3C6"),bytes("CAB1BCE4"),bytes("C6B5B5C0")}
    local selected={settings.showOriginal,settings.showNickname,settings.showTimestamp,settings.showChannel}
    if g.compact then
      local cell=(width-56-3*g.gap)/4
      for i,name in ipairs(names) do choice(name,texts[i],selected[i],28+(i-1)*(cell+g.gap),g.displayY,cell,g.rowH) end
    else
      local half=(width-56-g.gap)/2
      for i,name in ipairs(names) do
        local row=math.floor((i-1)/2);local col=(i-1)%2
        choice(name,texts[i],selected[i],28+col*(half+g.gap),g.displayY+row*g.stride,half,g.rowH)
      end
    end
    local selectedTheme=themeOrder[1]
    for _,theme in ipairs(themeOrder) do if theme.key==settings.theme then selectedTheme=theme;break end end
    local themeCaption=bytes(selectedTheme.title).."  "..bytes(themeMenuOpen and "A1F8" or "A88B")
    settingLabel("ThemeLabel",bytes("C5E4C9ABD6F7CCE2"),28,g.themeTitleY,width-56,18*px,12,colors.accent)
    local themeHalf=(width-56-g.gap)/2
    choice("ThemeSelect",themeCaption,false,28,g.themeY,themeHalf,g.rowH)
    choice("ReaderOpacity",bytes("B1B3BEB0")..math.floor(reader.opacity*100+0.5).."%",false,28+themeHalf+g.gap,g.themeY,themeHalf,g.rowH)
    local bottomWidth=(width-56-2*g.gap)/4
    choice("Routine",bytes("D7DBBACFCFD4CABEC8D5B3A3"),settings.showRoutine,28,g.bottomY,2*bottomWidth+g.gap,g.rowH)
    choice("Restore",bytes("BBD6B8B4C4ACC8CF"),false,28+2*bottomWidth+2*g.gap,g.bottomY,bottomWidth,g.rowH)
    choice("Refresh",bytes("CBA2D0C2D2EBCEC4"),false,28+3*bottomWidth+3*g.gap,g.bottomY,bottomWidth,g.rowH)
    settingLabel("SettingsFooter",g.footer,28,g.footerY,width-56,g.footerH,11,reader.storageOk==false and "0xFFFFCF89" or colors.muted)
    if menuVisible then
      for _,name in ipairs({"FontLabel","FontValue","FontDown","FontUp","ProviderNext","Original","Nickname","Timestamp","Channel","ReaderOpacity","Routine","Restore","Refresh","SettingsHint","DisplayLabel","ThemeLabel","SettingsFooter"}) do child(name):Show(false) end
      if g.compact then place(child("ThemeSelect"),width-28-180*px,g.titleY,180*px,g.rowH) end
      local cell=(g.menuW-8*px-(g.menuCols-1)*g.menuGap)/g.menuCols
      for i,theme in ipairs(themeOrder) do
        local col=(i-1)%g.menuCols;local row=math.floor((i-1)/g.menuCols)
        choice(theme.button,bytes(theme.title),settings.theme==theme.key,g.menuX+4*px+col*(cell+g.menuGap),g.menuY+4*px+row*(g.menuRowH+g.menuGap),cell,g.menuRowH)
      end
    end
  end
  local lineY=contentY
  for i=1,DISPLAY_ROWS do
    local piece=i<=pageRows and pieces[visibleStart+i-1] or nil
    local pieceHeight=piece and (textLineHeight*(piece.lines or 1)+rowGap) or rowHeight
    place(child("Line"..i),12,lineY,width-54-actionWidth,pieceHeight-2)
    local rule=child("MessageRule"..i)
    if rule then
      place(rule,22,lineY+pieceHeight-1,width-66-actionWidth,1.5)
      local nextPiece=pieces[visibleStart+i]
      rule:Show(piece~=nil and piece.readerId~=nil and nextPiece~=nil and nextPiece.readerId~=nil
        and piece.readerId~=nextPiece.readerId
        and not settingsOnly and not menuVisible and not settings.compact)
    end
    local actionName="ReaderRow"..i;local showAction=piece and piece.readerRow and (piece.readerPart or 1)==1 and not settingsOnly and not menuVisible
    reader.slots[i]=showAction and piece.readerRow or nil
    place(child(actionName),width-36-actionWidth,lineY,actionWidth,math.max(24/layoutScale,math.min(28,pieceHeight-2)));button(actionName,"...",showAction)
    lineY=lineY+pieceHeight
    if piece and not settingsOnly and not menuVisible and not settings.compact then chatLine("Line"..i,piece,settings.fontSize)
    else local w=child("Line"..i);if w then w:Show(false) end end
  end
  itemIcons.safeCall("finalize",itemIcons.finishRender)
  if #pieces==0 and not settingsOnly and not menuVisible and not settings.compact then
    local empty=reader.currentOnly and (reader.sessionClockKnown and "B1BEB4CEBBE1BBB0C9D0CEDECFFBCFA2" or "D3CECFB7CAB1D6D3B2BBBFC9D3C3A3ACD4DDB2BBCFD4CABEB1BEB4CEBBE1BBB0")
      or (#rows==0 and "B5C8B4FDD0C2CFFBCFA2" or "D4DDCEDEB4CBC0E0CFFBCFA2")
    label("Line1",bytes(empty),settings.fontSize,"0xFFAAA79F")
  end
  local showReaderFooter=not settingsOnly and not menuVisible and not settingsOpen and not settings.compact
  local hasScroll=maxScrollOffset>0 and showReaderFooter
  local gripSize=math.max(24,24/layoutScale)
  local footerRight=width-12
  if resizeAvailable and not compose.open then footerRight=width-gripSize-4-math.max(10,10/layoutScale) end
  local barTop=contentY+scrollArrowSize+2/layoutScale
  local barBottom=readerBottom-footerReserve-scrollArrowSize-4/layoutScale
  local barHeight=math.max(1,barBottom-barTop)
  place(child("ScrollBar"),width-30,barTop,18,barHeight)
  local scrollBar=child("ScrollBar");if scrollBar then scrollBar:Show(hasScroll) end
  place(child("ScrollTop"),width-32,contentY,22,scrollArrowSize);button("ScrollTop","^",hasScroll)
  place(child("ScrollBottom"),width-32,readerBottom-footerReserve-scrollArrowSize-2/layoutScale,22,scrollArrowSize);button("ScrollBottom","v",hasScroll)
  local pageText=filterName()..(hasScroll and ("  |  "..tostring(visibleStart).."/"..tostring(#pieces)) or "")
  local footerY=readerBottom-footerReserve+4/layoutScale
  local footerHeight=footerReserve-8/layoutScale
  label("Page",pageText,12,colors.muted)
  place(child("Page"),12,footerY,footerRight-12,footerHeight)
  child("Page"):Show(showReaderFooter)
  scrollVisible=hasScroll
  syncScrollBar(barHeight,#pieces,visibleStart-1)
  themedPanels("ResizePanel",width-gripSize-4,height-gripSize-4,gripSize,gripSize,resizeAvailable)
  place(child("ResizeHandle"),width-gripSize-4,height-gripSize-4,gripSize,gripSize)
  local grip=child("ResizeHandle");if grip then grip:Show(resizeAvailable) end
  label("ResizeGrip","//",18,colors.accent)
  place(child("ResizeGrip"),width-gripSize+1,height-gripSize-3,gripSize-6,gripSize-2)
  local gripText=child("ResizeGrip");if gripText then gripText:Show(resizeAvailable) end
  reader.draw(width,height,serviceReserve,contentY,themedPanels,colors)
  mainForm:Show(true)
  if settings.compact then
    -- Some game widgets draw beyond a shortened parent frame. Keep only the
    -- title, drag area and restore button visible in compact mode.
    local hidden={"Status","Status2","Status3","Status4","Status5","Status6","Status7","Status8","BrandGlyph","BrandSubtitle","ServiceAlert","Compose","Clear","Settings","Page","SettingsTitle","SettingsHint",
      "FontLabel","FontValue","DisplayLabel","ThemeLabel","SettingsFooter","ComposeTitle","ComposeState",
      "ComposeFooter","ComposeInput","ComposeRu","ComposeEn","ComposeTranslate","ComposeCancel",
      "ReaderTitle","ReaderHint","ReaderInput","ReaderApply","ReaderClose","ReaderUnread","ReaderWhisper",
      "ReaderAllChannels","ReaderParty","ReaderGuild","ReaderChannels","ReaderSearch","ReaderTools","ReaderLock","ReaderSession",
      "ViewAll","ViewPlayers","ViewSystem","ViewNpc","ViewCombat","ActiveViewTab","ActiveChannelTab",
      "ReaderCopyOriginal","ReaderCopyTranslation","ReaderCopyBoth","ReaderCopyName","ReaderPeer","ReaderFriend",
      "ReaderIgnore","ReaderInvite","ScrollTop","ScrollBottom","ScrollBar",
      "ResizeHandle","ResizeGrip","FontDown","FontUp","ProviderNext","Original","Nickname","Timestamp","Channel",
      "ReaderOpacity","Routine","Restore","Refresh","ThemeSelect","ThemeNative","ThemeWarm","ThemeIce",
      "ThemeForest","ThemeViolet","ThemeWine","ThemeGraphite"}
    for _,name in ipairs(hidden) do local w=child(name);if w then w:Show(false) end end
    for index=1,DISPLAY_ROWS do
      local line=child("Line"..index);if line then line:Show(false) end
      local row=child("ReaderRow"..index);if row then row:Show(false) end
    end
    for _,theme in ipairs(themeOrder) do
      for _,suffix in ipairs({"FilterPanel","BrandPanel","SettingsPanel","ComposePanel","ComposeInputPanel","ResizePanel","ThemeMenuPanel"}) do
        local panel=child(theme.prefix..suffix);if panel then panel:Show(false) end
      end
    end
    for _,slot in ipairs(itemIcons.pool) do
      if slot.icon then pcall(function() slot.icon:Show(false) end) end
      if slot.measure then pcall(function() slot.measure:Show(false) end) end
      slot.visible=false
    end
  end
  log("RENDER|"..tostring(data.revision).."|"..tostring(#(data.rows or {})))
end
local busy=false
-- Only this formless companion is reloaded. The main form, capture VM,
-- reader controls and native textures retain their original owners.
local feed={name="UserAddon/LB_Allods_ChatBridgeFeed",event="SCRIPT_LB_CHATBRIDGE_DATA",stage=nil}
function feed.validRevision(value)
  return type(value)=="string" and #value>=1 and #value<=80 and value:match("^[%w_-]+$")~=nil
end
function feed.integer(value,low,high)
  return type(value)=="number" and value==value and value%1==0 and value>=low and value<=high
end
function feed.copy(value,depth,budget,path)
  local kind=type(value)
  if kind=="boolean" then return value end
  if kind=="number" then
    if value~=value or value==math.huge or value==-math.huge then error("number",0) end
    return value
  end
  if kind=="string" then
    budget.strings=budget.strings+#value
    if budget.strings>200000 then error("strings",0) end
    return value
  end
  if kind~="table" or depth>8 or path[value] then error("table",0) end
  path[value]=true
  local result={}
  for key,item in pairs(value) do
    if type(key)=="string" then
      if #key<1 or #key>512 then error("key",0) end
      budget.strings=budget.strings+#key
      if budget.strings>200000 then error("strings",0) end
    elseif not feed.integer(key,-2147483648,2147483647) then error("key",0) end
    budget.keys=budget.keys+1
    if budget.keys>900 then error("keys",0) end
    result[key]=feed.copy(item,depth+1,budget,path)
  end
  path[value]=nil
  return result
end
function feed.equal(left,right,depth)
  if left==right then return true end
  if type(left)~="table" or type(right)~="table" or (depth or 0)>8 then return false end
  for key,value in pairs(left) do if not feed.equal(value,right[key],(depth or 0)+1) then return false end end
  for key in pairs(right) do if left[key]==nil then return false end end
  return true
end
function feed.visualChanged(snapshot)
  -- Revisions and publication/game-clock receipts change with every heartbeat.
  -- They must not rebuild valued text or the native item measurement queue.
  for _,key in ipairs({"rows","rowOrder","capture","assistantConnected","provider",
    "settingsRevision","highlightRevision","historyLimit","serviceState","serviceMessageGbk",
    "composeRequestId","composeState","composeLanguage","composeMessageGbk","composeInputGbk",
    "clipboardSession","clipboardRequestId","clipboardState"}) do
    if not feed.equal(data[key],snapshot[key]) then return true end
  end
  return false
end
function feed.remoteSettings()
  local changed=false
  local revision=number(data.settingsRevision,0,0,9999999999999)
  if revision>settings.remoteRevision then
    settings.fontSize=fontPreset(type(data.settings)=="table" and data.settings.fontSize,22)
    settings.remoteRevision=revision;changed=true
  end
  revision=number(data.highlightRevision,0,0,9999999999999)
  if revision>settings.highlightRevision then
    local published=type(data.settings)=="table" and data.settings or {}
    settings.highlightEnabled=published.highlightEnabled==true
    settings.highlightKeywords=decodeHighlightKeywords(published.highlightKeywordsGbk) or {}
    settings.highlightKeywordsGbk=published.highlightKeywordsGbk
    local color=published.highlightColor
    settings.highlightColor=(color=="gold" or color=="cyan" or color=="pink" or color=="green") and color or "gold"
    settings.highlightRevision=revision;changed=true
  end
  if changed then saveSettings() end
  return changed
end
function feed.safeTick(code,handler)
  local ok=pcall(handler)
  if not ok then
    feed.callbackFailures=feed.callbackFailures or {}
    local previous=feed.callbackFailures[code]
    if previous==nil or ticks-previous>=15 then
      feed.callbackFailures[code]=ticks;log("TIMER_"..code.."_FAILED")
    end
  end
  return ok
end
function feed.renderBlocked()
  return drag~=nil or draftAttempt~=nil or tooltipBinding~=nil
end
function feed.paint()
  if feed.renderPending and not feed.renderBlocked() then
    render();feed.renderPending=false
  else updateStatus() end
end
function feed.apply(snapshot)
  local rowsChanged=not feed.equal(data.rows,snapshot.rows) or not feed.equal(data.rowOrder,snapshot.rowOrder)
  local repaint=feed.renderPending or feed.visualChanged(snapshot)
  -- Preserve the current in-memory message/part anchor across live appends,
  -- translation replacements and trimming, even if preference saves fail.
  if rowsChanged then reader.restore=true end
  -- Capture and display close over this exact table; never replace it.
  for key in pairs(data) do data[key]=nil end
  for key,value in pairs(snapshot) do data[key]=value end
  refreshSeconds=math.floor(number(data.refreshSeconds,3,2,60))
  MAX_CLEARED_IDS=math.max(160,math.min(640,(tonumber(data.historyLimit) or 80)*2))
  if feed.remoteSettings() then repaint=true end
  providerControl.anchorStatus()
  if providerControl.sync() then repaint=true end
  if reader.syncClipboard() then repaint=true end
  if compose.sync() then repaint=true end
  if reader.updateSession() then itemIcons.safeCall("reset",itemIcons.reset,reader.currentSession);repaint=true end
  applyDraft()
  if repaint then feed.renderPending=true end
  -- A resize/tooltip may defer painting, never the heartbeat, capture flag,
  -- provider/clipboard receipt or newest complete snapshot behind it.
  feed.safeTick("PAINT",feed.paint)
end
function feed.received(event)
  if type(event)~="table" or event.protocol~=1 or event.source~=feed.name
    or event.target~="UserAddon/LB_Allods_ChatBridge" or not feed.validRevision(event.revision) then return end
  local budget={keys=0,strings=0}
  local ok,message=pcall(feed.copy,event,1,budget,{})
  if not ok then feed.stage=nil;return end
  if message.phase=="begin" then
    local meta=message.meta
    if type(meta)~="table" or meta.rows~=nil or meta.revision~=message.revision
      or not feed.integer(message.rowCount,0,640) or message.parts~=math.ceil(message.rowCount/16) then return end
    local latest=feed.latestAt or data.publishedAtMs
    if feed.stage and safeInteger(feed.stage.meta.publishedAtMs,1) then
      latest=math.max(tonumber(latest) or 0,feed.stage.meta.publishedAtMs)
    end
    if safeInteger(latest,1) and (not safeInteger(meta.publishedAtMs,1) or meta.publishedAtMs<latest) then return end
    feed.stage={revision=message.revision,meta=meta,rows={},count=message.rowCount,parts=message.parts,
      nextRow=1,receivedParts=0,strings=budget.strings,started=ticks}
    return
  end
  local stage=feed.stage
  if not stage or stage.revision~=message.revision then return end
  if ticks-stage.started>10 then feed.stage=nil;return end
  if message.phase=="rows" then
    local rows=message.rows
    if type(rows)~="table" or message.first~=stage.nextRow or stage.receivedParts>=stage.parts then feed.stage=nil;return end
    local count=math.min(16,stage.count-stage.nextRow+1)
    local found=0
    for index,row in pairs(rows) do
      if not feed.integer(index,1,count) or type(row)~="table" then feed.stage=nil;return end
      for key,value in pairs(row) do
        if type(key)~="string" or (type(value)~="string" and type(value)~="number" and type(value)~="boolean")
          or type(value)=="string" and #value>16000 then feed.stage=nil;return end
      end
      found=found+1
    end
    if found~=count then feed.stage=nil;return end
    stage.strings=stage.strings+budget.strings
    if stage.strings>260000 then feed.stage=nil;return end
    for index=1,count do stage.rows[stage.nextRow]=rows[index];stage.nextRow=stage.nextRow+1 end
    stage.receivedParts=stage.receivedParts+1
  elseif message.phase=="commit" then
    if message.rowCount~=stage.count or message.parts~=stage.parts or stage.receivedParts~=stage.parts
      or stage.nextRow~=stage.count+1 then feed.stage=nil;return end
    feed.stage=nil;stage.meta.rows=stage.rows;feed.latestAt=stage.meta.publishedAtMs;feed.retryAt=nil
    busy=false;providerControl.reloadElapsed=0;providerControl.reloadAttempts=0
    providerControl.refreshRetryPending=false;refreshElapsed=0
    feed.apply(stage.meta)
  else feed.stage=nil end
end
-- Runtime enum values are opaque. Never hardcode numeric AddonState values.
function feed.api(name)
  local ok,value=pcall(function() return common[name] end)
  if ok and type(value)=="function" then return value end
end
function feed.stateKind(state)
  for _,entry in ipairs({{"ADDON_STATE_LOADED","loaded"},{"ADDON_STATE_NOT_LOADED","unloaded"},
    {"ADDON_STATE_NOT_INITED","not_inited"},{"ADDON_STATE_LOADING","loading"},
    {"ADDON_STATE_UNLOADING","unloading"},{"ADDON_STATE_RELOADING","reloading"}}) do
    -- Undeclared constants may raise under the client's strict global table.
    local ok,value=pcall(function() return _G[entry[1]] end)
    if ok and value~=nil and state==value then return entry[2] end
  end
  return "unknown"
end
function feed.diagnose(reason,state)
  -- Only fixed reason codes and bounded state metadata; never an exception
  -- string, addon listing, player name, message or provider credential.
  local kind=feed.stateKind(state)
  local code=reason.."|state="..kind
  if feed.integer(state,-2147483648,2147483647) then code=code..":"..tostring(state) end
  feed.failureTicks=feed.failureTicks or {}
  local previous=feed.failureTicks[reason]
  if previous==nil or ticks-previous>=15 then
    feed.failureTicks[reason]=ticks
    log("REFRESH_FEED_UNAVAILABLE|"..code.."|attempt="..tostring(providerControl.reloadAttempts or 0))
  end
end
function feed.info()
  local reason="info_api_missing"
  local getInfo=feed.api("GetAddonInfo")
  if getInfo then
    local ok,info=pcall(getInfo,feed.name)
    if ok and type(info)=="table" then
      if info.managed==true then return info end
      return nil,"feed_unmanaged"
    end
    reason=ok and "feed_not_found" or "info_failed"
  end
  -- Some clients expose only the older managed-addon listing. Inspect only
  -- our exact owned companion and never log or control another addon.
  local getStates=feed.api("GetStateManagedAddons")
  if getStates then
    local ok,items=pcall(getStates)
    if ok and type(items)=="table" then
      local count=0
      for _,entry in pairs(items) do
        count=count+1;if count>1024 then break end
        if type(entry)=="table" and entry.name==feed.name then
          return {managed=true,state=entry.state}
        end
      end
    end
  end
  return nil,reason
end
function feed.stateChanged(event)
  if type(event)~="table" or event.name~=feed.name or not feed.waitingState then return end
  local kind=feed.stateKind(event.state)
  if kind=="loaded" or kind=="unloaded" or kind=="not_inited" then
    feed.waitingState=false;feed.retryAt=nil;providerControl.reloadAttempts=0
    providerControl.refreshRetryPending=true;refreshElapsed=refreshSeconds
  end
end
local function refresh(manual)
  if busy then return end
  if manual then providerControl.reloadAttempts=0;feed.retryAt=nil end
  providerControl.refreshRetryPending=false;providerControl.reloadElapsed=0;refreshElapsed=0
  itemIcons.safeCall("persist",itemIcons.persist)
  -- Capture flushing must not be able to disable the independent status
  -- channel; it has its own fixed diagnostic and can retry on its own timer.
  if type(CBReturnFlushCapture)=="function" and not pcall(CBReturnFlushCapture)
    and (feed.flushFailureAt==nil or ticks-feed.flushFailureAt>=15) then
    feed.flushFailureAt=ticks;log("REFRESH_CAPTURE_FLUSH_FAILED")
  end
  local info,reason=feed.info()
  local kind=info and feed.stateKind(info.state) or "missing"
  if kind=="loading" or kind=="unloading" or kind=="reloading" then
    feed.waitingState=true;feed.diagnose("state_wait",info.state);return
  end
  feed.waitingState=false
  providerControl.reloadAttempts=(providerControl.reloadAttempts or 0)+1
  if not info then
    feed.diagnose(reason)
  else
    local operation=feed.api((kind=="unloaded" or kind=="not_inited") and "StateLoadManagedAddon" or "StateReloadManagedAddon")
    if type(operation)~="function" then feed.diagnose("control_api_missing",info.state)
    else
      -- With unavailable enum metadata the official reload call itself still
      -- validates LOADED. Do not guess a state or emulate reload via unload.
      if kind=="unknown" then feed.diagnose("state_opaque",info.state) end
      busy=true
      local ok,result=pcall(operation,feed.name)
      if ok and result~=false then return end
      busy=false;feed.diagnose(ok and "control_rejected" or "control_failed",info.state)
    end
  end
  if providerControl.reloadAttempts>=2 then feed.retryAt=ticks+15 end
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
end
local function composeEnter()
  -- Enter may commit an IME composition. Never translate or send from it.
  if not compose.pendingId then compose.state="enter";render() end
end
function providerControl.closePanels()
  -- Hidden editors must not keep the periodic refresh suspended. The draft
  -- remains in transient memory; collapsing never submits or cancels it.
  if compose.open then composeChanged() end
  settingsOpen=false;themeMenuOpen=false;compose.open=false
  reader.dialog=nil;reader.query="";reader.peer=nil;reader.inputReady=false
  for _,name in ipairs({"ReaderInput","ComposeInput"}) do
    local widget=child(name);if widget then pcall(function() widget:SetFocus(false) end) end
  end
  saveCompose()
end
local function click(p)
  if not p or not p.widget then return end
  local name=p.widget:GetName()
  if reader.handle(name) then return end
  if name=="Compose" then
    reader.dialog=nil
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
    settings.view=readingButtons[name];reader.dialog=nil;reader.filter="all";reader.peer=nil;reader.query="";reader.restore=true
    page=nil;pageStart=nil;scrollOffset=0
    reader.save();saveSettings();render();return
  end
  if name=="Compact" then
    settings.compact=not settings.compact
    if settings.compact then providerControl.closePanels() end
    saveSettings();render();return
  end
  if name=="ProviderNext" then
    if providerControl.request then return end
    local requested=providerControl.nextProvider()
    local revision=data.revision
    if type(revision)~="string" or #revision<1 or #revision>80 or not revision:match("^[%w_-]+$") then return end
    providerControl.closePanels()
    settings.providerCycleCursor=requested;settings.providerRequested=requested;settings.providerRequestRevision=revision;settings.providerNotice=nil;settings.providerNoticeContext=nil
    settings.providerRequestElapsed=0;settings.providerRequestStartedAtMs=statusWallMs()
    providerControl.request={provider=requested,revision=revision,elapsed=0,startedAtMs=settings.providerRequestStartedAtMs};saveSettings()
    if not sendProviderRequest(providerControl.request) then providerControl.clear("failed") end
    render();return
  end
  if name=="Settings" then reader.dialog=nil;settingsOpen=not settingsOpen;themeMenuOpen=false;compose.open=false;saveCompose();render();return end
  if name=="ThemeSelect" then
    if settingsOpen then themeMenuOpen=not themeMenuOpen;render() end
    return
  end
  if themeButtons[name] then
    if not settingsOpen or not themeMenuOpen then return end
    settings.theme=themeButtons[name];themeMenuOpen=false;saveSettings();render();return
  end
  themeMenuOpen=false
  if name=="Refresh" then refresh(true);return end
  if name=="Clear" then
    reader.dialog=nil
    for index,row in ipairs(data.rows or {}) do
      if include(tonumber(row.channel) or -1) and reader.matches(row) then
        local id=rowId(row,index)
        if not cleared[id] then settings.clearedIds[#settings.clearedIds+1]=id;cleared[id]=true end
        -- Unread is counted by capture source, not by the split display row ID.
        reader.unread[reader.source(row,index)]=nil
      end
    end
    while #settings.clearedIds>MAX_CLEARED_IDS do cleared[table.remove(settings.clearedIds,1)]=nil end
    actionFeedback="Clear";actionFeedbackUntil=ticks+2
    page=nil;saveSettings();reader.save();render();return
  end
  if name=="ScrollTop" then scrollToOffset(maxScrollOffset);return end
  if name=="ScrollBottom" then scrollToOffset(0);return end
  if name=="FontDown" then settings.fontSize=fontPreset(settings.fontSize-2,22)
  elseif name=="FontUp" then settings.fontSize=fontPreset(settings.fontSize+2,22)
  elseif name=="Original" then settings.showOriginal=not settings.showOriginal
  elseif name=="Nickname" then settings.showNickname=not settings.showNickname
  elseif name=="Timestamp" then settings.showTimestamp=not settings.showTimestamp
  elseif name=="Channel" then settings.showChannel=not settings.showChannel
  elseif name=="Routine" then settings.showRoutine=not settings.showRoutine;pageStart=nil;scrollOffset=0
  elseif name=="Restore" then
    settings.fontSize=22;settings.showOriginal=true;settings.showNickname=true;settings.showTimestamp=false;settings.showChannel=true;settings.theme="graphite";settings.view="all";settings.showRoutine=false;reader.filter="all";reader.peer=nil;reader.query="";reader.save()
    settings.windowWidth=nil;settings.windowHeight=nil;settings.partX=0.02;settings.partY=0.12
  else return end
  if name=="Restore" then actionFeedback="Restore";actionFeedbackUntil=ticks+2 end
  page=nil;saveSettings();render()
end
local function dragPick(p)
  if not p or drag or reader.locked then return end
  local resizing=resizeId~=nil and p.srcId==resizeId
  if not resizing and (not dragId or p.srcId~=dragId) then return end
  -- Resizing is an explicit corner target; moving the title still needs Alt.
  if not resizing and (type(p.kbFlags)~="number" or type(KBF_ALT)~="number" or bit.band(p.kbFlags,KBF_ALT)==0) then return end
  local handle=child(resizing and "ResizeHandle" or "DragHandle")
  local ok,placement=pcall(function() return mainForm:GetPlacementPlain() end)
  if not ok or not placement then return end
  drag={kind=resizing and "resize" or "move",id=p.srcId,handle=handle,
    x=tonumber(p.posX) or 0,y=tonumber(p.posY) or 0,placement=placement,screen=screen(),
    windowWidth=settings.windowWidth,windowHeight=settings.windowHeight,
    baseHeight=settings.windowHeight or readingHeight or placement.sizeY,page=page,totalPages=totalPages,
    pageStart=pageStart,scrollOffset=scrollOffset,readerKey=reader.key(),readerAnchor=reader.anchors[reader.key()]}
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
  -- Restore the browse cursor at the original size. Feed updates may have
  -- changed row counts during resize, so prefer the picked message/part
  -- anchor over its now-stale numeric offset. Latest still follows latest.
  pageStart=cancelled.pageStart;scrollOffset=cancelled.scrollOffset;page=nil
  if cancelled.readerKey==reader.key() and type(cancelled.readerAnchor)=="table" then
    reader.anchors[cancelled.readerKey]=cancelled.readerAnchor;reader.restore=true
  end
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
local function reportItemIconFrame()
  -- Formatting/log writes stay outside the bounded EVENT_WIDGETS_FRAME work.
  if itemDiag.geometryLines then
    for _,line in ipairs(itemDiag.geometryLines) do log(line) end
    itemDiag.geometryLines=nil
  end
  if not itemDiag.frameReportPending then return end
  itemDiag.frameReportPending=false
  log("ICON_PIPE|FRAME|callbacks="..itemDiag.frameCalls
    .."|processed="..itemDiag.frameProcessed
    .."|visible="..itemDiag.frameDrawn
    .."|metric="..itemDiag.frameMetricSkip
    .."|hidden="..itemDiag.frameHiddenSkip
    .."|identity="..itemDiag.frameIdentitySkip
    .."|bounds="..itemDiag.frameBoundsSkip
    .."|errors="..itemDiag.frameErrors)
end
local function timer()
  -- A failed capture/UI callback must never starve the data transport.
  feed.safeTick("ICON",reportItemIconFrame)
  if CBReturnCaptureTick then feed.safeTick("CAPTURE",CBReturnCaptureTick) end
  feed.safeTick("DRAFT",applyDraft)
  ticks=ticks+1;refreshElapsed=refreshElapsed+1
  if feed.renderPending then feed.safeTick("PAINT",feed.paint) end
  if feed.stage and ticks-feed.stage.started>10 then feed.stage=nil end
  -- A stalled data transaction never clears the currently displayed window.
  -- Release the guard after a bounded wait so a later feed can recover.
  if busy then providerControl.reloadElapsed=(providerControl.reloadElapsed or 0)+1
  else providerControl.reloadElapsed=0 end
  if busy and providerControl.reloadElapsed>=math.max(10,refreshSeconds*4) then
    busy=false;providerControl.reloadElapsed=0;log("REFRESH_RETRY|feed_not_observed")
    if (providerControl.reloadAttempts or 0)<2 then providerControl.refreshRetryPending=true
    else feed.retryAt=ticks+15 end
  end
  if feed.retryAt and ticks>=feed.retryAt then
    feed.retryAt=nil;providerControl.reloadAttempts=0
  end
  feed.safeTick("UI",function()
    if providerControl.request then
      providerControl.request.elapsed=(providerControl.request.elapsed or 0)+1
      settings.providerRequestElapsed=providerControl.request.elapsed
      if providerControl.age()>=providerControl.timeout then providerControl.clear("timeout");render()
      elseif providerControl.request.elapsed%refreshSeconds==0 then saveSettings() end
    end
    updateStatus()
    if reader.updateSession() then itemIcons.safeCall("reset",itemIcons.reset,reader.currentSession);if reader.currentOnly then render() end end
    if tooltipBinding and (ticks>=tooltipUntil or not nativeItem(tooltipBinding.link)) then hideItemTooltip() end
    if actionFeedback and ticks>=actionFeedbackUntil then actionFeedback=nil;render() end
    if compose.pendingId then
      if compose.elapsed<360 then
        compose.elapsed=compose.elapsed+1
        if compose.elapsed==360 then compose.state="timeout";render() end
      end
    end
    if reader.clipboard and reader.clipboard.state=="pending" then
      reader.clipboard.elapsed=math.min(20,(reader.clipboard.elapsed or 0)+1)
      if reader.syncClipboard() then render() end
    end
  end)
  if ticks%5==0 then heartbeat() end
  -- The transport owns no Form or input control. Polling must continue
  -- through settings, typing, history, search, drag and equipment tooltips.
  local clipboardPending=reader.clipboard and reader.clipboard.state=="pending"
  local refreshDue=providerControl.refreshRetryPending or ((data.auto or providerControl.request~=nil or clipboardPending) and (providerControl.reloadAttempts or 0)<2)
  if refreshDue and refreshElapsed>=refreshSeconds then
    if compose.pendingId then feed.safeTick("COMPOSE_SAVE",saveCompose) end
    if clipboardPending then feed.safeTick("READER_SAVE",reader.save) end
    refresh()
  end
end
-- Startup-only temporaries must not remain live in the main chunk. The
-- game uses Lua 5.1's 200-local limit, which differs from our LuaJIT fixtures.
do
  local hoverOk=pcall(common.RegisterEventHandler,itemMouseover,"EVENT_VALUED_OBJECT_MOUSEOVER")
  local clickOk=pcall(common.RegisterEventHandler,itemClicked,"EVENT_VALUED_OBJECT_CLICKED")
  itemEventsAvailable=hoverOk and clickOk
end
common.RegisterEventHandler(feed.received,feed.event)
pcall(common.RegisterEventHandler,feed.stateChanged,"EVENT_ADDON_LOAD_STATE_CHANGED")
common.RegisterReactionHandler(click,"button_click")
common.RegisterReactionHandler(function() scrollWheel(1) end,"reader_wheel_up")
common.RegisterReactionHandler(function() scrollWheel(-1) end,"reader_wheel_down")
common.RegisterReactionHandler(scrollChanged,"reader_scroll_changed")
-- Reader input reactions do not control the independent transport clock.
common.RegisterReactionHandler(function() if reader.dialog=="search" or reader.dialog=="channels" then reader.handle("ReaderApply") end end,"reader_input_enter")
common.RegisterReactionHandler(function() reader.handle("ReaderClose") end,"reader_input_escape")
common.RegisterReactionHandler(composeChanged,"compose_changed")
common.RegisterReactionHandler(composeEnter,"compose_enter")
common.RegisterReactionHandler(function() local w=child("ComposeInput");if w then pcall(function() w:SetFocus(false) end) end end,"compose_escape")
advEvent.RegisterEventHandler(false,timer,"EVENT_SECOND_TIMER")
do
  local dragOk=pcall(enableDragging)
  if not dragOk then dragAvailable=false;resizeAvailable=false;log("DISPLAY_DRAG_UNAVAILABLE") end
end
do
  local ok=pcall(render)
  if not ok then log("RENDER_FAILED") end
end
applyDraft()
-- Managed reload can happen before the fifth second. A load-time receipt is
-- required so the first clock acknowledgement cannot be starved by reloads.
heartbeat()

