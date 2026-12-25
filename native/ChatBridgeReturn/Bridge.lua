-- Official addon APIs only. Display text arrives as hexadecimal CP936.
-- DND signatures and event payloads follow the game's ModdingDocuments.
local ADDON_VERSION="__ADDON_VERSION__"
local data = CBReturnData or {revision="empty",rows={},capture=false,auto=false,channelRevision=0,observedChannels={},hiddenChannels={}}
-- Reuse decoded CP936 across layouts. Bound both retained text and key count
-- even when a long session keeps replacing the entire history.
local bytes
do
  local decoded,keys={},{}
  local head,count,used=1,0,0
  local limit=4096
  local function decodePair(pair) return string.char(tonumber(pair,16)) end
  bytes=function(hex)
    if type(hex)~="string" or #hex==0 or #hex>16000 or #hex%2~=0 then return "" end
    local hit=decoded[hex]
    if hit then return hit end
    if hex:find("[^%x]") then return "" end
    local value=hex:gsub("%x%x",decodePair)
    while count>=limit or used+#hex>524288 do
      local oldest=keys[head]
      decoded[oldest]=nil;keys[head]=nil;used=used-#oldest
      head=head%limit+1;count=count-1
    end
    keys[(head+count-1)%limit+1]=hex
    decoded[hex]=value;used=used+#hex;count=count+1
    return value
  end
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
local settings={fontSize=22,showOriginal=true,showNickname=true,showTimestamp=false,showChannel=true,showInput=false,theme="graphite",skin="obsidian",displayVersion=5,inlineVersion=1,clearedIds={},partX=0.02,partY=0.12,remoteRevision=0,highlightRevision=0,highlightEnabled=false,highlightKeywords={},highlightColor="gold",view="all",showRoutine=false,viewVersion=1,compact=false,provider="mymemory"}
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
  local result,index={},1
  while index<=#value do
    local lead,trail=value:byte(index),value:byte(index+1)
    if lead>=129 and lead<=254 and trail and trail>=64 and trail<=254 and trail~=127 then
      result[#result+1]=value:sub(index,index+1);index=index+2
    else
      result[#result+1]=lead>=65 and lead<=90 and string.char(lead+32) or value:sub(index,index);index=index+1
    end
  end
  return table.concat(result)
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
local DISPLAY_ROWS=32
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
themeOrder.skins={
  {key="obsidian",title="D0C7BDE7EAD7CAAF"},
  {key="gilded",title="C8F8C5B5CCD8F6CCBDF0"},
  {key="hud",title="CEDEBDE7485544"},
  {key="rail",title="D7F3B2E0B7D6C0B8"},
}
themeOrder.skinPanels={"SkinGildedPanel","SkinHudPanel","SkinObsidianBar","SkinGildedBar","SkinRailBar","SkinDividerH","SkinDividerV","SkinGildedCard","SkinGildedComposeCard","SkinGildedInputCard","SkinHudCard","SkinHudComposeCard","SkinHudInputCard","SkinObsidianCard","SkinObsidianComposeCard"}
local themeUi={
  native={accent="0xFFE6D3A0",muted="0xFFB7B2A8",original="0xFFAAA79F"},
  warm={accent="0xFFFFC766",muted="0xFFE7B979",original="0xFFC7A579",buttonText="0xFF241E19"},
  ice={accent="0xFF7DBDFF",muted="0xFFA9C8E9",original="0xFF9BB3D0",buttonText="0xFF131E2C"},
  forest={accent="0xFF85DCB4",muted="0xFFACC9BC",original="0xFF8EAD9E",text="0xFFE3F1E9",buttonText="0xFF10261F"},
  violet={accent="0xFFD0ADF2",muted="0xFFC4B5D3",original="0xFFAA98BE",text="0xFFF0E5FA",buttonText="0xFF21192C"},
  wine={accent="0xFFDEADBF",muted="0xFFD0B2BD",original="0xFFB89BA7",text="0xFFF6E7EE",buttonText="0xFF2A1D24"},
  graphite={accent="0xFF8BC6FF",muted="0xFFB1C4D6",original="0xFF95A6B8",text="0xFFEDF5FC",buttonText="0xFF172A3A"},
}
local function uiColors()
  if settings.skin=="gilded" then
    return {accent="0xFFF0C674",muted="0xFFD8BE8F",original="0xFFC2AE8A",text="0xFFF6EFE2",buttonText="0xFF241E19"}
  end
  return themeUi[settings.theme] or themeUi.native
end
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
  if type(source.showInput)=="boolean" then settings.showInput=source.showInput end
  if type(source.compact)=="boolean" then settings.compact=source.compact end
  if validProvider(source.provider) then settings.provider=source.provider end
  if validProvider(source.providerCycleCursor) then settings.providerCycleCursor=source.providerCycleCursor end
  if validProvider(source.providerRequested) and type(source.providerRequestRevision)=="string"
    and #source.providerRequestRevision<=80 and source.providerRequestRevision:match("^[%w_-]+$") then
    settings.providerRequested=source.providerRequested;settings.providerRequestRevision=source.providerRequestRevision
    if type(source.providerRequestId)=="string" and #source.providerRequestId==32 and not source.providerRequestId:find("[^0-9a-f]") then settings.providerRequestId=source.providerRequestId end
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
      if type(context.requestId)=="string" and #context.requestId==32 and not context.requestId:find("[^0-9a-f]") then settings.providerNoticeContext.requestId=context.requestId end
    end
  end
  if type(source.theme)=="string" and themeUi[source.theme] then
    settings.theme=source.theme=="native" and source.displayVersion~=5 and "graphite" or source.theme
  end
  if source.skin=="obsidian" or source.skin=="gilded" or source.skin=="hud" or source.skin=="rail" then settings.skin=source.skin end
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
local compose={open=false,language="ru",counter={0,0,0,0},pendingId=nil,lastId=nil,cancelledId=nil,state=nil,elapsed=0,pendingSession=nil,acknowledged=false}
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
  for _,name in ipairs({"pendingId","lastId","cancelledId","pendingSession"}) do
    if composeId(composeSaved[name]) then compose[name]=composeSaved[name] end
  end
  compose.acknowledged=composeSaved.acknowledged==true
end
function compose.gameClock()
  local ok,world,play=pcall(function() return mission.GetWorldTimeMs(),mission.GetPlayTimeMs() end)
  if not ok or type(world)~="number" or type(play)~="number" or world~=world or play~=play
    or world%1~=0 or play%1~=0 or play<0 or world<play or world<=0 or world>9007199254740991 then return nil end
  return world-play,play
end
for _,name in ipairs({"pendingGameEpoch","pendingGamePlay"}) do
  local value=type(composeSaved)=="table" and composeSaved[name] or nil
  if type(value)=="number" and value==value and value%1==0 and value>=0 and value<=9007199254740991 then compose[name]=value end
end
function compose.sameGame()
  if compose.pendingGameEpoch~=nil and compose.pendingGamePlay~=nil then
    local epoch,play=compose.gameClock()
    return epoch~=nil and math.abs(epoch-compose.pendingGameEpoch)<=2000 and play>=compose.pendingGamePlay
  end
  return compose.runtimePendingId==compose.pendingId
end
local function saveCompose()
  if not composeConfigOk then return false end
  local record={open=compose.open,language=compose.language,elapsed=compose.elapsed,counter={unpack(compose.counter)},pendingId=compose.pendingId,lastId=compose.lastId,cancelledId=compose.cancelledId,pendingSession=compose.pendingSession,acknowledged=compose.acknowledged,pendingGameEpoch=compose.pendingGameEpoch,pendingGamePlay=compose.pendingGamePlay}
  local ok,result=pcall(userMods.SetGlobalConfigSection,COMPOSE_SECTION,record)
  local verifyOk,verified=pcall(userMods.GetGlobalConfigSection,COMPOSE_SECTION)
  if not ok or result==false or not verifyOk or type(verified)~="table" or type(verified.counter)~="table" then return false end
  for index=1,4 do if verified.counter[index]~=record.counter[index] then return false end end
  return verified.pendingId==record.pendingId and verified.lastId==record.lastId and verified.cancelledId==record.cancelledId
    and verified.pendingSession==record.pendingSession and verified.acknowledged==record.acknowledged
    and verified.pendingGameEpoch==record.pendingGameEpoch and verified.pendingGamePlay==record.pendingGamePlay
end
local function reserveComposeId(providerOnly)
  if not composeConfigOk then return nil end
  local nextCounter={unpack(compose.counter)}
  local index=4
  while index>0 and nextCounter[index]==4294967295 do nextCounter[index]=0;index=index-1 end
  if index==0 then return nil end
  nextCounter[index]=nextCounter[index]+1
  compose.counter=nextCounter
  local id=string.format("%08x%08x%08x%08x",unpack(nextCounter))
  if not providerOnly then
    compose.pendingId=id;compose.lastId=id
    compose.pendingSession=composeId(data.publicationSession) and data.publicationSession or nil
    compose.pendingGameEpoch,compose.pendingGamePlay=compose.gameClock();compose.runtimePendingId=id
    compose.acknowledged=false
  end
  if not saveCompose() then if not providerOnly then compose.pendingId=nil end;return nil end
  return id
end
local composeStates={queued=true,processing=true,ready=true,complete=true,failed=true,cancelled=true}
if compose.pendingId then compose.state="queued" end
function compose.finish(state)
  if compose.pendingId and (state=="disconnected" or state=="timeout")
    and (not compose.pendingSession or compose.pendingSession==data.publicationSession)
    and type(data.revision)=="string" and #data.revision<=80 and data.revision:match("^[A-Za-z0-9]+$") then
    log("COMPOSE_CANCEL|"..compose.pendingId.."|"..data.revision)
  end
  if compose.pendingId then compose.cancelledId=compose.pendingId end
  compose.pendingId=nil;compose.pendingSession=nil;compose.acknowledged=false
  compose.pendingGameEpoch=nil;compose.pendingGamePlay=nil;compose.runtimePendingId=nil
  compose.state=state;compose.elapsed=0;compose.waitingReason=nil;compose.contextNotice=nil
end
function compose.sync()
  local previousState,previousPending=compose.state,compose.pendingId
  local sameHelper=not compose.pendingSession or data.publicationSession==compose.pendingSession
  if compose.pendingId and (not sameHelper or not compose.sameGame()) then compose.finish("disconnected") end
  if compose.pendingId and composeId(data.composeRequestId) and data.composeRequestId==compose.pendingId and composeStates[data.composeState] then
    compose.acknowledged=true;compose.state=data.composeState
    if memory.text==nil and type(data.composeInputGbk)=="string" then
      local restored=draftBytes(data.composeInputGbk)
      if restored and #restored<=3000 then memory.text=restored end
    end
    if compose.state=="complete" or compose.state=="failed" or compose.state=="cancelled" then
      compose.pendingId=nil;compose.pendingSession=nil;compose.elapsed=0;compose.waitingReason=nil;compose.contextNotice=nil
      compose.pendingGameEpoch=nil;compose.pendingGamePlay=nil;compose.runtimePendingId=nil
    end
  end
  if compose.pendingId and not data.capture then compose.finish("cancelled")
  elseif compose.pendingId and type(compose.connectionReady)=="function" and not compose.connectionReady() then compose.finish("disconnected") end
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
function compose.withPreview(message)
  local value=type(compose.previewText)=="function" and compose.previewText() or ""
  if value=="" then return message end
  local at,count=1,0
  while at<=#value and count<32 do local lead=value:byte(at);at=at+(lead>=129 and lead<=254 and at<#value and 2 or 1);count=count+1 end
  return message.."\n"..bytes("D2EBCEC4D4A4C0C03A20")..value:sub(1,at-1)..(at<=#value and "..." or "")
end
local function composeMessage()
  local states={
    queued="D2D1CCE1BDBBA3ACB5C8B4FDB7ADD2EB",
    processing="D5FDD4DAB7ADD2EBA3ACBFC9C8A1CFFBB5C8B4FD",
    ready="D2EBCEC4BECDD0F7A3ACB4F2BFAAD3CECFB7C1C4CCECC0B8BAF3D7D4B6AFCCEEC8EB",
    complete="D2D1CCEEC8EBA3ACC7EBCAD6B6AFB7A2CBCD",
    failed="B7ADD2EBCAA7B0DCA3ACC7EBD6D8CAD4",
    cancelled="D2D1C8A1CFFBB5C8B4FD",
    timeout="B5C8B4FDD2D1BDE1CAF8A3ACD6D0CEC4D2D1B1A3C1F4A3BBC7EBB0B4D0E8D6D8CAD4A1A3",
    invalid="C7EBCAE4C8EBD3D0D0A7D6D0CEC4A3ACD7EEB6E0203135303020D7D6",
    inactive="C7EBCFC8D4DA2045584520B5E3BBF7BFAACABCB7ADD2EB",
    unconfirmed="C1ACBDD3CEB4C8B7C8CFA3ACD6D0CEC4D2D1B1A3C1F4A3ACC9D0CEB4CCE1BDBBA1A3",
    disconnected="B5C8B4FDD2D1BDE1CAF8A3ACD6D0CEC4D2D1B1A3C1F4A3BBC7EBB0B4D0E8D6D8CAD4A1A3",
    unavailable="CAE4C8EBBFF2D4DDB2BBBFC9D3C3",
    savefailed="C7EBC7F3B1A3B4E6CAA7B0DCA3ACCEB4CCE1BDBB",
    enter="C7EBB5E3BBF7A1B0B7ADD2EBB2A2CCEEC8EBA1B1",
  }
  if compose.state=="queued" and not compose.acknowledged then return bytes("D2D1CCE1BDBBA3ACB5C8D6FACAD6C8B7C8CFA1A3") end
  if compose.state=="ready" and compose.waitingReason then
    local reasons={closed="D2EBCEC4D2D1BAC3A3ACB4F2BFAAD3CECFB7C1C4CCECC0B8BCB4BFC9CCEEC8EBA1A3",occupied="D4ADC9FACAE4C8EBBFF2D2D1D3D0C4DAC8DDA3ACB1A3C1F4CFD6D3D0CEC4D7D6A1A3",clock="D2EBCEC4D2D1BAC3A3ACB5C8B4FDCAB1D6D3C8B7C8CFA1A3"}
    if reasons[compose.waitingReason] then return compose.withPreview(bytes(reasons[compose.waitingReason])) end
  end
  local message=bytes(states[compose.state] or "CAE4C8EBD6D0CEC4A3ACD1A1D4F1D3EFD1D4BAF3B7ADD2EB")
  if data.composeRequestId==compose.lastId and data.composeState==compose.state and composeStates[compose.state] and type(data.composeMessageGbk)=="string" then
    local supplied=statusBytes(data.composeMessageGbk)
    if supplied then message=supplied end
  end
  return compose.withPreview(message)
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
-- Compare native WStrings, without narrowing the player's existing text to
-- CP936. An IME edit may exist only in the widget or only in the model.
function compose.emptyNativeDraftInput(edit)
  if not edit then return false end
  local ok,empty=pcall(function()
    local model=mission.GetChatInput();local blank=ws("")
    return blank~=nil and blank~=false and type(model)=="table" and model.text==blank and edit:GetText()==blank
  end)
  return ok and empty==true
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
function compose.ownsDraft()
  if data.composeDraftRevision==nil then return true end
  return data.composeDraftRevision==data.draftRevision and composeId(data.composeRequestId)
    and compose.pendingId==data.composeRequestId and data.composeState=="ready" and compose.sameGame()
    and (not compose.pendingSession or compose.pendingSession==data.publicationSession)
    and (data.composeLanguage==nil or data.composeLanguage==compose.language)
    and type(compose.connectionReady)=="function" and compose.connectionReady()
end
function compose.previewText()
  if data.composeDraftRevision and compose.ownsDraft() then return draftBytes(data.draftGbk) or "" end
  return ""
end
function compose.wait(reason)
  if data.composeDraftRevision and compose.waitingReason~=reason then compose.waitingReason=reason;compose.repaint=true end
end
local function applyDraft()
  if draftAttempt then
    draftAttempt.elapsed=draftAttempt.elapsed+1;verifyDraft();return
  end
  local revision=data.draftRevision
  if type(revision)~="string" or #revision~=32 or revision:find("[^%x]") or revision==draftSeen then return end
  local fresh=compose.draftFresh()
  if fresh==false or not compose.ownsDraft() then
    -- An expired/cancelled ID must never become eligible on clock rollback,
    -- a replayed feed, or the next VM reload. Do not retain its text.
    draftSeen=revision
    if draftConfigOk then pcall(userMods.SetGlobalConfigSection,DRAFT_SECTION,{revision=revision}) end
    log("DRAFT_FAILED|"..revision);return
  end
  if fresh==nil then
    compose.wait("clock")
    if draftWaiting~=revision then draftWaiting=revision;log("DRAFT_WAITING|"..revision) end
    return
  end
  local raw=draftBytes(data.draftGbk)
  if data.gameEncoding~=936 or not draftConfigOk or not raw or type(mission)~="table" or type(mission.SetChatInputText)~="function" or type(mission.GetChatInput)~="function" then draftSeen=revision;log("DRAFT_FAILED|"..revision);return end
  -- The native UpdateStyle copies model text only while its chat input is
  -- active. Wait for the player's normal chat shortcut before changing it.
  -- Hidden/protected forms must never be mistaken for a successful fill.
  local edit=nativeChatInput()
  if not compose.emptyNativeDraftInput(edit) then
    compose.wait(edit and "occupied" or "closed")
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
    -- Config readback can invoke native code. Check the current editor again
    -- immediately before its one model write; a changed editor wins the race.
    edit=nativeChatInput()
    if not compose.emptyNativeDraftInput(edit) or compose.draftFresh()~=true or not compose.ownsDraft() then return false end
    compose.waitingReason=nil
    local text=ws(raw)
    draftAttempt={revision=revision,text=text,elapsed=0}
    if mission.SetChatInputText(text,0)==false then return false end
    -- Some clients sync the edit immediately, others have only changed the
    -- model. Only mirror our exact model into a still-empty visible editor.
    edit=nativeChatInput();if not edit then return false end
    local model=mission.GetChatInput();local visible=edit:GetText()
    if type(model)~="table" or model.text~=text then return false end
    if visible~=text then
      local blank=ws("")
      if blank==nil or blank==false or visible~=blank then return false end
      edit:SetText(text)
    end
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
      for _,name in ipairs({"fontSize","showOriginal","showNickname","showTimestamp","showChannel","showInput","theme","displayVersion","inlineVersion","partX","partY","view","showRoutine","viewVersion","windowWidth","windowHeight"}) do saved[name]=old[name] end
      settingsMigrated=true;break
    end
  end
end
if readOk and type(saved)=="table" then
  loadSettings(saved);settingsMigrated=settingsMigrated or saved.displayVersion~=5 or saved.inlineVersion~=1 or saved.showNickname==nil or saved.showTimestamp==nil or saved.showChannel==nil or type(saved.showInput)~="boolean" or saved.theme==nil or saved.viewVersion~=1 or not readingKeys[saved.view] or saved.showRoutine==nil or saved.showCombat~=nil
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
    fontSize=settings.fontSize,showOriginal=settings.showOriginal,showNickname=settings.showNickname,showTimestamp=settings.showTimestamp,showChannel=settings.showChannel,showInput=settings.showInput,
    theme=settings.theme,skin=settings.skin,displayVersion=settings.displayVersion,partX=settings.partX,partY=settings.partY,
    compact=settings.compact,provider=settings.provider,providerCycleCursor=settings.providerCycleCursor,providerRequested=settings.providerRequested,
    providerRequestRevision=settings.providerRequestRevision,providerRequestId=settings.providerRequestId,providerRequestElapsed=settings.providerRequestElapsed,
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
  and {provider=settings.providerRequested,revision=settings.providerRequestRevision,id=settings.providerRequestId,
    elapsed=settings.providerRequestElapsed or 0,startedAtMs=settings.providerRequestStartedAtMs} or nil
function providerControl.clear(notice)
  local request=providerControl.request
  -- An expired request is unlocked, but retain its receipt identity so a late
  -- acknowledgement can remove its warning without another provider change.
  settings.providerNoticeContext=notice and request and {requestRevision=request.revision,requestId=request.id,snapshotRevision=data.revision} or nil
  providerControl.request=nil;settings.providerRequested=nil;settings.providerRequestRevision=nil;settings.providerRequestId=nil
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
  if request.id~=nil and (not composeId(request.id) or request.id:find("[^0-9a-f]")) then return false end
  local ok,result=pcall(function() return common.LogInfo("common","CBRETURN|PROVIDER|"..request.revision.."|"..request.provider..(request.id and ("|"..request.id) or "")) end)
  return ok and result~=false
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
local function syncScrollBar(position)
  local bar=child("ScrollBar")
  if not bar then scrollSlider=nil;return end
  local ok,slider=pcall(function() return bar:GetChildUnchecked("__Slider",false) end)
  scrollSlider=ok and slider or nil
  if not scrollSlider then return end
  scrollPosition=math.max(0,math.min(maxScrollOffset,position))
  scrollSyncing=true
  -- Native slider owns both the height and Y position of its button.
  -- Even a protected sizeY write increments the client error counter.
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
  if maxScrollOffset<=0 or settings.compact or settingsOpen or reader and reader.dialog then return end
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
-- Child placements are absolute and owned by this form. The drag system
-- can move the form itself, so always submit its placement.
local place
do
  local previous=setmetatable({},{__mode="k"})
  place=function(w,x,y,width,height)
    if not w then return end
    local scale=w==mainForm and 1 or layoutScale
    local px,py=math.floor(x*scale+0.5),math.floor(y*scale+0.5)
    local sx,sy=math.max(1,math.floor(width*scale+0.5)),math.max(1,math.floor(height*scale+0.5))
    local old=previous[w]
    if old and old.posX==px and old.posY==py and old.sizeX==sx and old.sizeY==sy then return end
    local rect={posX=px,posY=py,sizeX=sx,sizeY=sy}
    local ok,result=pcall(w.SetPlacementPlain,w,rect)
    if w~=mainForm then previous[w]=ok and result~=false and rect or nil end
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
  -- The primary action keeps its skin. Secondary actions use the palette's
  -- flat variant, except for the standalone restore button.
  local secondary=reader and reader.tight and not settings.compact and (name=="Clear" or name=="Compact")
  local flat=flatTabs[name]==true or secondary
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
  if settings.skin=="gilded" then variant=1 end
  if flat then variant=7+variant end
  -- The notification keeps a dark pill so gold remains readable in every palette.
  if name=="ReaderUnread" or name=="ReaderStatus" then variant=settings.skin=="gilded" and 0 or 6 end
  pcall(function() w:SetVariant(variant) end)
  local colors=uiColors()
  local textColor=color or (flat and (selected and colors.accent or colors.muted) or colors.buttonText or "0xFFF4E8D9")
  local fontSize=(flat or name=="ReaderUnread") and math.max(15,scaledFont(15)) or math.max(15,scaledFont(17))
  pcall(function() w:SetTextAttributes(false,ws(""),{[ws("fontsize")]=tostring(fontSize),[ws("color")]=textColor}) end)
  if text then
    -- SetVariant loads its TextFileRef into button_label. Apply dynamic text
    -- last, so the engine cannot replace selection marks or pending states.
    local caption=actionFeedback==name and ticks<actionFeedbackUntil and "[x] "..text or text
    if secondary and name=="Clear" and caption~=text then caption=bytes("D2D1C7E5") end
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
  if not itemIcons.pending[itemIcons.next] then
    -- Persist the in-memory slot map once after the final bounded batch.
    -- Scanning the full pool after every frame batch repeats work while a
    -- large chat row is still being measured.
    itemIcons.snapshot()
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
  -- Bound current-frame item metadata; excess item text remains readable.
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
  if span.color or span.noHighlight or span.value=="" then return {span} end
  local terms={}
  if settings.highlightEnabled then for _,term in ipairs(settings.highlightKeywords) do terms[#terms+1]=term end end
  if not span.noMention and reader and type(reader.mentionName)=="string" and reader.mentionName~="" then terms[#terms+1]=reader.mentionName end
  if #terms==0 then return {span} end
  local result,at,start={},1,1
  local boundaries=cp936Boundaries(span.value)
  while at<=#span.value do
    local best=nil
    if boundaries[at] then
      for _,term in ipairs(terms) do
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
local function entryPieces(translation,original,columns,color,style,prefix,translationObjects,originalObjects,noMention)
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
    span.noMention=noMention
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
  if data.providerAckRevision==request.revision and (request.id==nil or data.providerAckRequestId==request.id) and validProvider(data.provider) then providerControl.clear();return true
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
function compose.connectionReady()
  local age=statusAgeMs()
  return age~=nil and age<=statusLeaseSeconds*1000 and data.capture==true and data.assistantConnected==true
end
compose.sync()
-- Never auto-fill an undated draft, including a legacy Initial snapshot on
-- upgrade. The consumed ID prevents repeats; it is not a lifetime. A missing
-- clock can be awaited only when the absolute deadlines themselves are valid.
function compose.draftFresh()
  local utc,game=data.draftExpiresAtMs,data.draftGameExpiresAtMs
  if not safeInteger(utc,1) or not safeInteger(game,0) or not safeInteger(data.publishedAtMs,1)
    or data.publishedAtMs>=utc then return false end
  local checked=false
  local osLib=rawget(_G,"os")
  if type(osLib)=="table" and type(osLib.time)=="function" then
    local ok,seconds=pcall(osLib.time)
    if ok and safeInteger(seconds,1) and seconds<=math.floor(MAX_SAFE_INTEGER/1000) then
      if seconds*1000>=utc then return false end
      checked=true
    end
  end
  local now=statusWallMs()
  if game>0 and now and now>=game then return false end
  if data.gameClockConfirmed==true and safeInteger(data.gamePublishedAtMs,1) and now and now>=data.gamePublishedAtMs then
    local age=statusAgeMs()
    if age then
      if age>=utc-data.publishedAtMs or game>0 and age>=game-data.gamePublishedAtMs then return false end
      checked=true
    end
  end
  if checked then return true end
end
function providerControl.noticeResolved()
  local age=statusAgeMs()
  if age==nil or age>statusLeaseSeconds*1000 or not validProvider(data.provider) then return false end
  local context=settings.providerNoticeContext
  if context and data.providerAckRevision==context.requestRevision and (context.requestId==nil or data.providerAckRequestId==context.requestId) then return true end
  -- Saved warnings describe a past action, not a permanent connection fault.
  -- Only a fresh, connected and healthy helper can retire an orphan notice;
  -- a newly created notice must first observe a different publication.
  return data.capture==true and data.assistantConnected==true
    and data.serviceState~="warning" and data.serviceState~="error"
    and (not context or data.revision~=context.snapshotRevision)
end
local statusWidth=676
local compactStatus=false
local busy=false
local function statusParts()
  local age=statusAgeMs()
  local fresh=age~=nil and age<=statusLeaseSeconds*1000
  -- Slow imports can consume part of the lease before the snapshot is
  -- visible. Allow that time (at most one watchdog) for a pending poll.
  -- This is display-only: never extend a draft, clipboard or compose lease.
  local syncing=not fresh and age~=nil and (busy or providerControl.refreshRetryPending)
    and data.capture==true and data.assistantConnected==true and data.gameClockConfirmed==true
    and safeInteger(data.gameHeartbeatAtMs,1) and statusInitialAge<=statusLeaseSeconds*1000
    and age<=statusLeaseSeconds*1000+math.min(5000,statusInitialAge)
  -- Data polling is independent of UI work. A stale receipt is genuinely
  -- unconfirmed even while a settings card, editor or tooltip is open.
  local running=fresh and data.capture==true and data.assistantConnected==true
  -- A current service failure can pause capture without losing the helper's
  -- ability to publish. It is not a failed game connection. Never promote a
  -- paused publication into an acknowledged connection, or hide stale data.
  local serviceNotice=(data.serviceState=="error" or data.serviceState=="warning") and statusBytes(data.serviceMessageGbk)~=nil
  local mode=syncing and bytes("D5FDD4DACDACB2BDD2EBCEC4") or not fresh and bytes("C1ACBDD3CEB4C8B7C8CF")
    or data.capture~=true and serviceNotice and bytes("B7ADD2EBD2D1D4DDCDA320A1A420B2E9BFB4B7FECEF1CCE1D0D1")
    or data.capture~=true and bytes("CEB4BFAAC6F4B7ADD2EB")
    or not running and bytes("B5C8B4FDD6FACAD6C1ACBDD3")
    or serviceNotice and bytes("D6FACAD6D2D1C1ACBDD320A1A420B7ADD2EBB7FECEF1CCE1D0D1") or bytes("D7D4B6AFB7ADD2EBD6D0")
  local serviceActive=fresh and serviceNotice and (data.capture~=true or running)
  local color=(serviceActive or syncing) and "0xFFFFB45C" or running and "0xFF72D5A4" or "0xFFFF8787"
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
  local hint=bytes(dragAvailable and "D7F3BCFCCDCFB6AFB1EACCE2" or "B1EACCE2CDCFB6AFD4DDB2BBBFC9D3C3")
  if resizeAvailable then hint=hint.." | "..bytes("D3D2CFC2BDC7C0ADC9EC") end
  local first,firstRows=composeTextLines(mode.." | "..queueText.." | "..providerLabel,statusWidth,uiTextSize(12))
  local second,secondRows=composeTextLines(hint,statusWidth,uiTextSize(12))
  local showHint=not compactStatus or firstRows<=1
  return first,firstRows,showHint and second or "",showHint and secondRows or 0,color,fresh,running,serviceActive,serviceNotice,syncing
end
local lastStatusText,lastStatusColor,lastStatusFont=nil,nil,nil
function providerControl.alert()
  local service=(data.serviceState=="error" or data.serviceState=="warning") and statusBytes(data.serviceMessageGbk) or nil
  local provider=providerControl.message()
  if service and provider then return service.." | "..provider end
  return service or provider
end
local function updateStatus(force)
  local function splitTextLines(value)
    local lines={}
    for line in (value.."\n"):gmatch("(.-)\n") do lines[#lines+1]=line end
    return lines
  end
  local first,firstRows,hint,hintRows,color,fresh,online,serviceActive,serviceNotice,syncing=statusParts()
  local firstLines=splitTextLines(first)
  local hintLines=hint~="" and splitTextLines(hint) or {}
  local lines={}
  for _,line in ipairs(firstLines) do lines[#lines+1]=line end
  for _,line in ipairs(hintLines) do lines[#lines+1]=line end
  local text=table.concat(lines,"\n")
  local font=uiFont(12)
  local inlineVisible=not settings.compact and not (reader and reader.tight)
  local changed=text~=lastStatusText or color~=lastStatusColor or font~=lastStatusFont
    or reader and reader.statusInlineVisible~=inlineVisible
  if changed or force then
    for index,name in ipairs({"Status","Status2","Status3","Status4","Status5","Status6","Status7","Status8"}) do
      local widget=child(name)
      local value=lines[index]
      local visible=inlineVisible and value~=nil and value~=""
      if visible then label(name,value,12,color) end
      if widget then widget:Show(visible) end
    end
  end
  if reader then
    reader.statusInlineVisible=inlineVisible
    reader.updateLatency(online,syncing,force)
    if reader.tight and not settings.compact then
      -- Keep the service detail reachable even if its publication is stale.
      -- The red transport warning outlives the cached service explanation.
      local provider=providerControl.message()
      local caption,captionColor=bytes("CEB4C8B7C8CF"),"0xFFFF6666"
      if saveFailed then caption,captionColor=bytes("B1A3B4E6CAA7B0DC"),"0xFFFFB45C"
      elseif syncing then caption,captionColor=bytes("CDACB2BDD6D0"),"0xFFFFD391"
      elseif provider or serviceNotice then
        caption=bytes("B7FECEF1CCE1D0D1")
        if provider or serviceActive then captionColor="0xFFFFD391" end
      elseif online then caption,captionColor=bytes("D4DACFDF"),"0xFF79D9AE"
      elseif fresh and data.capture~=true then caption=bytes("D4DDCDA3") end
      if force or reader.statusCaption~=caption or reader.statusCaptionColor~=captionColor or reader.statusCaptionFont~=font then
        button("ReaderStatus",caption,true,captionColor)
        reader.statusCaption=caption;reader.statusCaptionColor=captionColor;reader.statusCaptionFont=font
      end
    end
  end
  if changed then lastStatusText,lastStatusColor,lastStatusFont=text,color,font end
  if reader and reader.dialog=="status" then reader.updateDetail(first,force) end
end
-- IDs-only state survives managed reloads without persisting private message text.
reader={expandedOriginal={},unreadDividers={},unreadColor="0xFFFFD166",section="LB_Allods_ChatBridgeReader",seen={},seenOrder={},unread={},anchors={},filter="all",channelSet={},dialog=nil,selected=nil,query="",peer=nil,slots={},opacity=1,locked=false,restore=true,inputReady=false,notice="",currentOnly=false,currentSession=""}
reader.conversations=select(2,pcall(function() return type(_G)=="table" and type(_G.CBReturnConversations)=="table" and _G.CBReturnConversations or nil end))
if type(reader.conversations)~="table" then reader.conversations=nil end
function reader.whisperChannel()
  local ok,value=pcall(function() return _G.CHAT_TYPE_WHISPER end)
  return ok and type(value)=="number" and value or nil
end
function reader.syncConversationBoundary(firstBinding)
  local conversations=reader.conversations;if not conversations then return false end
  local initial=firstBinding and conversations.session()=="" and previousMemory==nil
  local changed=conversations.boundary(reader.currentSession)
  if not changed then return false end
  -- A fresh VM has no old editor or peer draft. compose.sync has already
  -- checked the helper and login clocks for a restored in-flight request.
  if initial then return true end
  -- Invalidate the request before clearing the actual editor. A late Feed
  -- result may never restore a retired login's text or claim its new draft.
  if compose.pendingId then compose.finish("disconnected");saveCompose() end
  reader.replyContext=nil;reader.conversationPage=1;reader.conversationSlots={}
  if reader.conversationPeer then reader.peer=nil;reader.filter="all";reader.conversationPeer=nil end
  memory.text="";compose.language="ru";compose.state=nil;compose.waitingReason=nil
  composeInputReady=false;reader.clearingConversationInput=true;reader.writingDraft=true
  local input=child("ComposeInput")
  if input then
    local ok,result=pcall(input.SetText,input,ws(""));composeInputReady=ok and result~=false and readComposeInput()==""
    pcall(function() input:SetFocus(false);input:Enable(composeInputReady);input:Show(composeInputReady) end)
  end
  if composeInputReady then reader.clearingConversationInput=nil;compose.contextNotice=nil
  else compose.contextNotice=reader.conversationNotice("input");compose.state="unavailable" end
  reader.writingDraft=false;compose.repaint=true
  return true
end
function reader.saveConversationDraft()
  if not composeInputReady then return false,"input" end
  if not reader.conversations or reader.writingDraft then return true end
  local text=memory.text or ""
  if composeInputReady then text=readComposeInput() end
  if text==nil then return false,"input" end
  local ok,reason=reader.conversations.saveDraft(text,compose.language)
  if ok then memory.text=text end
  return ok,reason
end
function reader.conversationNotice(reason)
  local messages={
    pending="B7ADD2EBBBF2B5C8B4FDD6D0A3ACC7EBCFC8C8A1CFFBB5C8B4FDD4D9C7D0BBBBBBE1BBB0",
    session="B5B1C7B0B5C7C2BCCEB4C8B7C8CFA3ACD4DDCAB1B2BBBFC9D1A1D4F1CBBDC1C4",
    limit="CBBDC1C4B2DDB8E5D2D1C2FA3136B8F6A3ACC7EBCFC8C7E5BFD5D2BBB8F6B2DDB8E5",
    budget="B2DDB8E5D7DCD7D6BDDAD2D1B4EFC9CFCFDEA3ACC7EBCFC8BCF5C9D9B2DDB8E5",
  }
  return bytes((messages[reason] or "B2DDB8E5C7D0BBBBCEB4CDEAB3C9A3ACD4ADC4DAC8DDB1A3C1F4A3ACC7EBD6D8CAD4"):gsub(" ",""))
end
function reader.changeDraft(peer)
  reader.syncConversationBoundary()
  if not reader.conversations then return false,"unavailable" end
  if compose.pendingId then
    reader.notice=reader.conversationNotice("pending");compose.contextNotice=reader.notice;compose.repaint=true;return false,"pending"
  end
  local previous=reader.conversations.current()
  local ok,reason=reader.saveConversationDraft()
  if ok then ok,reason=reader.conversations.select(peer) end
  if not ok then reader.notice=reader.conversationNotice(reason);compose.contextNotice=reader.notice;compose.repaint=true;return false,reason end
  local oldText,oldLanguage=memory.text or "",compose.language
  local text,language=reader.conversations.restoreDraft()
  reader.writingDraft=true;composeInputReady=false
  local input=child("ComposeInput")
  local verified=false
  if input then
    local written,result=pcall(input.SetText,input,ws(text))
    verified=written and result~=false and readComposeInput()==text
    if not verified then pcall(input.SetText,input,ws(oldText));composeInputReady=readComposeInput()==oldText end
  end
  reader.writingDraft=false
  if not verified then
    reader.conversations.select(previous);memory.text=oldText;compose.language=oldLanguage
    reader.notice=reader.conversationNotice("input");compose.contextNotice=reader.notice;compose.repaint=true;return false,"input"
  end
  composeInputReady=true;memory.text=text;compose.language=language;compose.state=nil;compose.waitingReason=nil;compose.contextNotice=nil;reader.replyContext=nil
  return true
end
-- Public navigation must not paint (or acknowledge) an intermediate view.
-- Only drop the peer filter after the original draft was safely exchanged.
function reader.leaveConversation()
  if not reader.conversationPeer then return true end
  if not reader.changeDraft(nil) then render();return false end
  reader.conversationPeer=nil;reader.peer=nil;reader.filter="all";reader.filteredAnchor=nil
  settings.view="all";reader.notice="";saveCompose()
  return true
end
function reader.switchConversation(peer,reply)
  local ok,reason=reader.changeDraft(peer)
  if not ok then return false,reason end
  local selected=reader.conversations.current()
  reader.selectRow(nil);reader.dialog=nil;reader.statusReturn=nil;reader.query="";reader.filteredAnchor=nil;reader.returnView=nil
  reader.replyContext=reply
  reader.peer=selected;reader.conversationPeer=selected~=nil;reader.filter=selected and "whisper" or "all"
  settings.view=selected and "players" or "all";settingsOpen=false;themeMenuOpen=false;settings.compact=false
  if not settings.showInput then compose.open=true end
  reader.restore=false;page=nil;pageStart=nil;scrollOffset=0
  reader.notice="";reader.save();saveCompose();saveSettings();render();return true
end
function reader.conversationList()
  if not reader.conversations or reader.currentSession=="" then return {} end
  local rows={}
  for _,row in ipairs(reader.rows()) do
    if bytes(row.session or "")==reader.currentSession then rows[#rows+1]=row end
  end
  local list=reader.conversations.list(rows,reader.peerInfo,function(row)
    return row.kind=="whisper" or tonumber(row.channel)~=nil and tonumber(row.channel)==reader.whisperChannel()
  end,data.rowOrder=="oldest-first")
  local byKey,seen={},{}
  for _,entry in ipairs(list) do entry.unread=0;byKey[entry.key]=entry end
  -- Up to 16 recent whispers plus 16 otherwise unreachable nonempty drafts.
  for _,draft in ipairs(reader.conversations.draftPeers()) do
    local entry=byKey[draft.key]
    if not entry then
      entry=draft;entry.unread=0;entry.count=0;entry.incoming=0;entry.outgoing=0
      list[#list+1]=entry;byKey[entry.key]=entry
    end
    entry.draft=true
  end
  for index,row in ipairs(rows) do
    local source=reader.source(row,index)
    if reader.unread[source] and not seen[source] and row.direction~="out" and not cleared[rowId(row,index)] then
      seen[source]=true
      if row.kind=="whisper" or tonumber(row.channel)~=nil and tonumber(row.channel)==reader.whisperChannel() then
        local name,shard=reader.peerInfo(row)
        local key=name and tostring(#name)..":"..name..tostring(#shard)..":"..shard
        if key and byKey[key] then byKey[key].unread=byKey[key].unread+1 end
      end
    end
  end
  return list
end
function reader.replySelected()
  local row=reader.selected()
  if not row or reader.currentSession=="" or bytes(row.session or "")~=reader.currentSession or not reader.canPeer(row) then
    reader.notice=reader.conversationNotice("session");return false,"session"
  end
  local name,shard=reader.peerInfo(row)
  local context={name=name,shard=shard,source=reader.source(row),session=reader.currentSession}
  return reader.switchConversation({name=name,shard=shard,session=reader.currentSession},context)
end
function reader.fitCaption(value,width,font)
  local budget=math.max(1,(width-16)/font);local units,at,finish=0,1,0
  while at<=#value do
    local length=entryCharacter(value,at);local amount=length==2 and 1 or .7
    if units+amount>budget then break end
    units=units+amount;finish=at+length-1;at=at+length
  end
  if finish==#value then return value end
  units,at,finish=0,1,0
  while at<=#value do
    local length=entryCharacter(value,at);local amount=length==2 and 1 or .7
    if units+amount>budget-2.1 then break end
    units=units+amount;finish=at+length-1;at=at+length
  end
  return value:sub(1,finish).."..."
end
-- Older helpers lack a heartbeat echo. Only those snapshots need a chat row.
function reader.legacyLatency()
  if data.gameClockConfirmed~=true then
    reader.latencyRowKey=nil;reader.latencyValue=nil
    return nil
  end
  local session=data.publicationSession
  if session~=reader.latencySession then
    reader.latencySession=session;reader.latencyRowKey=nil;reader.latencyValue=nil
  end
  local published=tonumber(data.gamePublishedAtMs)
  if not safeInteger(published,1) then reader.latencyRowKey=nil;reader.latencyValue=nil;return nil end
  local latest,latestId=0,nil
  local rows=type(data.rows)=="table" and data.rows or {}
  for _,row in ipairs(rows) do
    if type(row)=="table" then
      local captured=tonumber(row.capturedAtMs)
      if safeInteger(captured,1) and captured>latest then latest=captured;latestId=row.id end
    end
  end
  if latest<=0 then reader.latencyRowKey=nil;reader.latencyValue=nil;return nil end
  local rowKey=tostring(latestId or "")..":"..tostring(latest)
  if rowKey~=reader.latencyRowKey then reader.latencyRowKey=rowKey;reader.latencyValue=nil end
  if not reader.latencyValue and published>=latest then
    local estimate=published-latest
    if estimate<=5000 then reader.latencyValue=math.floor(estimate+0.5) end
  end
  return reader.latencyValue
end
-- Measure game -> log -> helper -> feed -> game on one clock. Only a probe
-- emitted by this VM can complete, once, on the first committed echo.
do
  local probes={}
  local sample
  function reader.heartbeat()
    reader.lastHeartbeatTick=ticks
    local now=statusWallMs()
    if now and data.capture==true and probes[#probes]~=now then
      -- The longest lease is 70s with a regular probe every five seconds.
      if #probes>=16 then table.remove(probes,1) end
      probes[#probes+1]=now
    end
    log("HEARTBEAT|"..tostring(data.revision).."|"..(data.capture==true and "1" or "0")
      .."|"..(now and string.format("%.0f",now) or "0"))
  end
  function reader.receiveHeartbeat(restarted)
    if restarted or data.capture~=true or data.assistantConnected~=true or data.gameClockConfirmed~=true then
      probes={};sample=nil;return
    end
    local echo=data.gameHeartbeatAtMs
    if not safeInteger(echo,1) or not statusLoadedWall or not statusInitialAge
      or echo>statusClockPublishedAt or echo>statusLoadedWall then return end
    for index=#probes,1,-1 do
      if probes[index]==echo then
        local elapsed=statusLoadedWall-echo
        if elapsed<=statusLeaseSeconds*1000 then
          sample={value=elapsed,received=statusLoadedWall,tick=ticks}
        end
        for _=1,index do table.remove(probes,1) end
        return
      end
    end
  end
  function reader.updateLatency(online,syncing,force)
    reader.sampleAge=nil
    if data.gameHeartbeatAtMs==nil then reader.liveLatency,reader.previousLatency=nil,nil;return end
    local value
    if data.capture~=true then sample=nil;value=bytes("D2D1D4DDCDA3")
    elseif not online and not syncing then sample=nil;value=bytes("B5C8B4FDCDACB2BD")
    else
      local now=sample and statusWallMs()
      if sample and (ticks-sample.tick>statusLeaseSeconds or now and (now<sample.received
        or now-sample.received>statusLeaseSeconds*1000)) then sample=nil end
      if sample then reader.sampleAge=math.max(ticks-sample.tick,now and math.floor((now-sample.received)/1000) or 0) end
      value=sample and sample.value or syncing and bytes("CDACB2BDD6D0") or bytes("B2E2C1BFD6D0")
    end
    local previous=syncing and sample~=nil or false
    if value==reader.liveLatency and previous==reader.previousLatency then return end
    reader.liveLatency,reader.previousLatency=value,previous
    -- Full render draws these labels below. On idle echoes touch only the
    -- caption, preserving the current page, item probes and editing controls.
    if force then return end
    if settings.compact then reader.drawCompactTitle(reader.compactUnread or 0)
    elseif reader.tight and reader.dragSpan then reader.drawDragCaption(reader.dragLeft,reader.dragSpan) end
  end
end
function reader.latencyText(style,reserve)
  local value=reader.liveLatency
  if reserve then value=70000 -- Longest possible sample with a 60s refresh.
  elseif data.gameHeartbeatAtMs==nil then value=reader.legacyLatency() end
  if type(value)=="string" then return value end
  local numberText=value and tostring(value) or "--"
  if style=="value" then return ((reader.previousLatency or reserve) and "~" or "")..numberText.."ms" end
  if reader.previousLatency and not reserve then
    if style=="short" then return bytes("C9CFB4CE")..numberText.."ms" end
    return bytes("C9CFB4CECDACB2BDD1D3B3D9").." "..numberText.." ms"
  end
  if style=="short" then return bytes("D1D3B3D9")..numberText.."ms" end
  return bytes("CDACB2BDD1D3B3D9").." "..numberText.." ms"
end
function reader.captionWidth(value,font,maxWidth)
  local units,at=0,1
  while at<=#value do
    local length=entryCharacter(value,at);local amount=length==2 and 1 or .7
    units=units+amount;at=at+length
  end
  return math.min(maxWidth,math.max(1,math.ceil(units*font)+16))
end
function reader.dragCaption(base,width,font)
  local latency=reader.latencyText()
  local full=base.." | "..latency
  if reader.fitCaption(full,width,font)==full then return full end
  local short=reader.latencyText("short")
  if reader.locked then
    local locked=bytes("D2D1CBF8B6A8")
    local hint=locked.." | "..short
    if reader.fitCaption(hint,width,font)==hint then return hint end
    -- The narrowest drag handle has room for two lines at the minimum font.
    return locked.."\n"..reader.latencyText("value"),true
  end
  if reader.fitCaption(latency,width,font)==latency then return latency end
  if reader.fitCaption(short,width,font)==short then return short end
  return reader.latencyText("value")
end
function reader.composeContext(full)
  local selected=reader.conversations and reader.conversations.current()
  local text=selected and (selected.name..(selected.shard~="" and " @ "..selected.shard or "")) or bytes("B9ABB9B2B2DDB8E5")
  local context=reader.replyContext;local quoted=nil
  if context then
    for index,row in ipairs(reader.rows()) do
      local name,shard=reader.peerInfo(row)
      if reader.source(row,index)==context.source and bytes(row.session or "")==context.session and name==context.name and shard==context.shard then quoted=row;break end
    end
    if not quoted then reader.replyContext=nil end
  end
  if quoted then
    local body=bytes(quoted.zh or "");if body=="" then body=bytes(quoted.orig or "") end
    body=body:gsub("[\r\n\t]"," ")
    text=bytes("BBD8B8B4A3BA")..(full and text or reader.fitCaption(text,210,14)).." | \""..reader.fitCaption(body,full and 8000 or 440,14).."\""
    if full then text=text.." | source: "..context.source end
  end
  return text
end
function reader.avatarName()
  -- Optional globals can throw on lookup before the avatar becomes available.
  local ok,name=pcall(function()
    if type(avatar)~="table" or type(avatar.GetId)~="function" or type(object)~="table" or type(object.GetName)~="function" then return "" end
    local id=avatar.GetId();if id==nil then return "" end
    return userMods.FromWString(object.GetName(id))
  end)
  return ok and type(name)=="string" and #name<=240 and not name:find("[%z\1-\31\127]") and name or ""
end
function reader.explicitSystemColor(row,channel)
  if not (row.kind=="system" or row.kind=="combat" or channelGroups[channel]=="system" or channel<=-10000) then return false end
  return type(row.nativeClass)=="string" and cssColors[row.nativeClass]~=nil
end
function reader.source(row,index)
  local id=bytes(row.sourceId or "")
  if type(id)=="string" and #id>0 and #id<=100 and id:match("^[%w_:%-]+$") then return id end
  return rowId(row,index)
end
function reader.validId(id) return type(id)=="string" and #id>0 and #id<=100 and id:match("^[%w_:%-]+$")~=nil end
-- Preview text exists only in this VM. The shared Feed table remains authoritative.
-- Lua 5.1 arrays must retain real numeric keys for #/ipairs, so rows() returns
-- defensive snapshots: consumers can never mutate Feed or preview storage.
reader.features={preview=true,tightLayout=true,layoutCache=true} -- Independent Stage B rollback switches.
reader.previewState={slots={},byKey={},hidden={},hiddenOrder={},anchorMap={},anchorOrder={},count=0,bytes=0}
reader.paintedPreviews={}
function reader.confirmedSource(row)
  if type(row)~="table" or type(row.sourceId)~="string" or #row.sourceId<2 or #row.sourceId>200
    or #row.sourceId%2~=0 or row.sourceId:find("[^%x]") then return nil end
  local source=bytes(row.sourceId)
  if reader.validId(source) then return source end
end
function reader.previewPublication()
  local publisher=data.publicationSession
  if reader.features.preview and data.capture==true and type(publisher)=="string" and #publisher==32 and not publisher:find("[^0-9a-f]")
    and safeInteger(data.publicationSequence,1) then return publisher end
end
function reader.previewId(source)
  if not reader.validId(source) then return nil end
  local id="p-"..source:gsub("_","_5F"):gsub(":","_3A")
  if #id<=96 then return id end
end
function reader.previewText(encoded,limit)
  if type(encoded)~="string" or #encoded>limit*2 or #encoded%2~=0 or encoded:find("[^%x]") then return nil end
  local value=bytes(encoded);local at=1
  while at<=#value do
    local lead=value:byte(at)
    if lead>=128 then
      local trail=value:byte(at+1)
      if lead<129 or lead>254 or not trail or trail<64 or trail>254 or trail==127 then return nil end
      at=at+2
    else
      if lead==0 or lead<32 and lead~=9 and lead~=10 and lead~=13 or lead==127 then return nil end
      at=at+1
    end
  end
  return value
end
function reader.previewCopy(row,index)
  local result={}
  for key,value in pairs(row) do
    if type(value)=="string" or type(value)=="number" or type(value)=="boolean" then result[key]=value end
  end
  result.id=rowId(row,index)
  return result
end
function reader.clearSourceKey(row)
  local source=reader.confirmedSource(row)
  if source then return source.."\30"..bytes(row.session or "") end
end
function reader.hiddenSource(row)
  if #reader.previewState.hiddenOrder==0 then return false end
  local key=reader.clearSourceKey(row)
  return key~=nil and reader.previewState.hidden[key]==true
end
function reader.resolveAnchor(id)
  return reader.previewState.anchorMap[id] or id
end
function reader.resetPreview()
  local previous=reader.previewState
  local changed=previous.count>0 or #previous.anchorOrder>0
  if type(reader.invalidatePreviewCache)=="function" then reader.invalidatePreviewCache() end
  -- Drop bodies and temporary actions, not the bounded, login-scoped source
  -- tombstones. A committed pause or fresh helper may carry unseen formal IDs.
  reader.previewState={slots={},byKey={},hidden=previous.hidden,hiddenOrder=previous.hiddenOrder,
    anchorMap={},anchorOrder={},count=0,bytes=0}
  reader.previewDirty=true
  return changed
end
function reader.dropPreview(slot)
  if not slot.preview then return false end
  local state=reader.previewState
  state.count=state.count-1;state.bytes=state.bytes-slot.size
  slot.preview=nil;slot.size=nil;slot.born=nil;slot.wall=nil;slot.lifetime=nil
  if type(reader.invalidatePreviewCache)=="function" then reader.invalidatePreviewCache(slot.source,slot.formal and #slot.formal>0) end
  return true
end
function reader.prunePreview()
  local state=reader.previewState;local slots,byKey={},{}
  for _,slot in ipairs(state.slots) do
    if slot.preview or slot.formal and #slot.formal>0 then slots[#slots+1]=slot;byKey[slot.key]=slot end
  end
  state.slots,state.byKey=slots,byKey
end
function reader.expirePreview()
  local state=reader.previewState;local changed=false;local now=statusWallMs()
  for _,slot in ipairs(state.slots) do
    if slot.preview then
      local age=ticks-slot.born
      if now and slot.wall then age=math.max(age,(now-slot.wall)/1000) end
      if age>=slot.lifetime then reader.dropPreview(slot);changed=true end
    end
  end
  if changed then reader.prunePreview();reader.previewDirty=true;reader.restore=true end
  return changed
end
function reader.previewTick()
  local state=reader.previewState
  if state.initialized and (state.publisher~=reader.previewPublication()
    or state.session~="" and state.session~=(reader.currentSession or "")) then
    reader.resetPreview();reader.commitPreview();return true
  end
  return reader.expirePreview()
end
function reader.samePreviewRows(left,right)
  if #left~=#right then return false end
  for index,row in ipairs(left) do
    local other=right[index]
    for key,value in pairs(row) do if other[key]~=value then return false end end
    for key,value in pairs(other) do if row[key]~=value then return false end end
  end
  return true
end
function reader.reconcilePreview(state,groupOrder)
  local formal,positions,byKey,changed={},{},{},false
  for position,group in ipairs(groupOrder) do
    local slot=state.byKey[group.key] or {key=group.key,source=group.source}
    if not reader.samePreviewRows(slot.formal or {},group.rows) then changed=true end
    slot.formal=group.rows
    if reader.dropPreview(slot) then changed=true end
    formal[position]=slot;positions[group.key]=position;byKey[group.key]=slot
  end
  -- Formal source order is definitive. Pending slots stay in observation
  -- order, beside their nearest surviving, previously displayed neighbours.
  -- In particular, a preview before B stays before B if B is confirmed first.
  local nextPosition,right=nil,{}
  for index=#state.slots,1,-1 do
    local slot=state.slots[index]
    local position=positions[slot.key]
    if position then nextPosition=position elseif slot.preview then right[slot]=nextPosition end
  end
  local gaps,lastGap,left={},0,nil
  for _,slot in ipairs(state.slots) do
    local position=positions[slot.key]
    if position then left=position
    elseif slot.preview then
      local gap=math.max(lastGap,right[slot] and right[slot]-1 or left or #formal)
      gaps[gap]=gaps[gap] or {};gaps[gap][#gaps[gap]+1]=slot
      lastGap=gap;byKey[slot.key]=slot
    end
  end
  local slots={}
  for gap=0,#formal do
    if gap>0 then slots[#slots+1]=formal[gap] end
    if gaps[gap] then for _,slot in ipairs(gaps[gap]) do slots[#slots+1]=slot end end
  end
  if not changed then
    changed=#slots~=#state.slots
    for index,slot in ipairs(slots) do if slot~=state.slots[index] then changed=true;break end end
  end
  state.slots,state.byKey=slots,byKey
  return changed
end
function reader.migratePreviewAnchor(slot,state)
  if not slot.previewId or #slot.formal==0 then return end
  local id,formalId=slot.previewId,slot.formal[1].id
  if not state.anchorMap[id] then state.anchorOrder[#state.anchorOrder+1]=id end
  state.anchorMap[id]=formalId
  while #state.anchorOrder>512 do state.anchorMap[table.remove(state.anchorOrder,1)]=nil end
  if reader.selectedPreview and reader.selectedId==id then reader.selectedId=formalId;reader.selectedPreview=nil end
  local function migrate(anchor)
    if anchor and anchor.id==id then anchor.id=formalId;anchor.part=1 end
  end
  for _,anchor in pairs(reader.anchors) do migrate(anchor) end
  migrate(reader.filteredAnchor);migrate(reader.returnView and reader.returnView.anchor)
  migrate(drag and drag.readerAnchor)
end
function reader.markUnread(id,row)
  reader.unread[id]={channel=tonumber(row.channel) or -1,private=row.kind=="whisper" and row.direction~="out"}
end
function reader.commitPreview(trackArrivals)
  local state=reader.previewState;local changed=false
  if state.initialized and (state.publisher~=reader.previewPublication()
    or state.session~="" and state.session~=(reader.currentSession or "")) then
    reader.resetPreview();state=reader.previewState;changed=true
  end
  state.publisher=reader.previewPublication();state.session=reader.currentSession or ""
  if reader.expirePreview() then changed=true end
  -- Read only a completely committed snapshot. Source-less legacy rows retain
  -- their original fallback IDs; they never prove identity with a preview.
  local entries,ids={},{};local rows=data.rows or {};local first,last,step=1,#rows,1
  if data.rowOrder~="oldest-first" then first,last,step=#rows,1,-1 end
  for index=first,last,step do
    local row=rows[index]
    if type(row)=="table" then
      local actual=type(row.id)=="string" and #row.id>0 and #row.id<=96 and row.id:match("^[%w_-]+$") and row.id or nil
      local entry={row=reader.previewCopy(row,index),source=reader.confirmedSource(row),ordinal=#entries+1}
      entry.order=safeInteger(row.order,1) and row.order or entry.ordinal
      if actual and ids[actual] then entries[ids[actual]]=entry
      else entries[#entries+1]=entry;if actual then ids[actual]=#entries end end
    end
  end
  table.sort(entries,function(a,b) if a.order~=b.order then return a.order<b.order end;return a.ordinal<b.ordinal end)
  local groupOrder,groups={},{}
  local unreadChanged=false
  for _,entry in ipairs(entries) do
    local key=entry.source and ("s:"..entry.source) or ("r:"..entry.row.id)
    local group=groups[key]
    if not group then
      group={key=key,source=entry.source,rows={}};groups[key]=group;groupOrder[#groupOrder+1]=group
      -- The capture observer may have missed a source. Only new, confirmed
      -- sources count here, never a second segment or a translation update.
      if trackArrivals and entry.source and not state.byKey[key] and not cleared[entry.row.id]
        and not reader.hiddenSource(entry.row) and reader.remember(entry.source) then
        reader.markUnread(entry.source,entry.row);unreadChanged=true
      end
    end
    group.rows[#group.rows+1]=entry.row
  end
  if unreadChanged then reader.save() end
  if reader.reconcilePreview(state,groupOrder) then changed=true end
  local savedClear=false
  for _,slot in ipairs(state.slots) do
    reader.migratePreviewAnchor(slot,state)
    for _,row in ipairs(slot.formal or {}) do
      if reader.hiddenSource(row) and not cleared[row.id] then
        cleared[row.id]=true;settings.clearedIds[#settings.clearedIds+1]=row.id;savedClear=true
      end
    end
  end
  while #settings.clearedIds>MAX_CLEARED_IDS do cleared[table.remove(settings.clearedIds,1)]=nil end
  if savedClear then saveSettings() end
  state.initialized=true
  if changed then reader.previewDirty=true;reader.restore=true end
  return changed
end
function reader.rows()
  local state=reader.previewState
  if not state.initialized then reader.commitPreview();state=reader.previewState end
  local result={}
  for _,slot in ipairs(state.slots) do
    if slot.formal and #slot.formal>0 then
      for _,row in ipairs(slot.formal) do
        if not reader.hiddenSource(row) then result[#result+1]=reader.previewCopy(row,#result+1) end
      end
    elseif slot.preview and not reader.hiddenSource(slot.preview) then result[#result+1]=reader.previewCopy(slot.preview,#result+1) end
  end
  if data.rowOrder~="oldest-first" then
    local reversed={};for index=#result,1,-1 do reversed[#reversed+1]=result[index] end;return reversed
  end
  return result
end
function reader.hidePreview(row)
  if type(row)~="table" or row.local_preview~=true then return false end
  local source=reader.confirmedSource(row);local key=reader.clearSourceKey(row)
  if not key then return false end
  local state=reader.previewState
  if not state.hidden[key] then
    state.hidden[key]=true;state.hiddenOrder[#state.hiddenOrder+1]=key
    while #state.hiddenOrder>512 do state.hidden[table.remove(state.hiddenOrder,1)]=nil end
  end
  local slot=state.byKey["s:"..source]
  if slot then reader.dropPreview(slot) end
  reader.unread[source]=nil;reader.prunePreview();reader.previewDirty=true;reader.restore=true
  return true
end
function reader.observePreview(value,isNew)
  if not isNew or value.protocol~=2 or value.encoding~="cp936-hex" or value.capture~=true
    or value.publicationSession~=reader.previewPublication() or value.publicationSession==nil
    or value.publicationSequence~=data.publicationSequence or not reader.previewId(value.id)
    or reader.confirmedSource(value)~=value.id or value.kind~="player" and value.kind~="whisper"
    or value.direction~="in" and value.direction~="out" or not safeInteger(value.channel,-999999999)
    or value.channel>999999999 or messageGroup(value.channel)~="players" then return false end
  local original=reader.previewText(value.orig,8000);local who=reader.previewText(value.who,240)
  local recipient=reader.previewText(value.recipient,240);local shard=reader.previewText(value.shard,240)
  local session=reader.previewText(value.session,64)
  if not original or original=="" or not who or not recipient or not shard or not session
    or session~="" and not reader.sessionEpoch(session)
    or reader.currentSession~="" and session~=reader.currentSession then return false end
  local state=reader.previewState
  if not state.initialized then reader.commitPreview();state=reader.previewState end
  if state.captureSession~=nil and session~=state.captureSession then
    reader.resetPreview();reader.commitPreview();state=reader.previewState
  end
  state.captureSession=session;state.session=reader.currentSession or ""
  if state.hidden[value.id.."\30"..session] or state.byKey["s:"..value.id] then return false end
  while state.count>=64 or state.bytes+#original>65536 do
    for _,slot in ipairs(state.slots) do if slot.preview then reader.dropPreview(slot);break end end
    reader.prunePreview()
  end
  local row={id=reader.previewId(value.id),sourceId=value.sourceId,orig=value.orig,zh="",who=value.who,
    recipient=value.recipient,shard=value.shard,session=value.session,channel=value.channel,kind=value.kind,direction=value.direction,
    capturedAtMs=safeInteger(value.capturedAtMs,0) and value.capturedAtMs or 0,
    nativeStyle=value.nativeStyle=="players_spouse" and value.nativeStyle or nil,
    local_preview=true,translationState="local_preview",objects="",translatedObjects=""}
  local slot={key="s:"..value.id,source=value.id,previewId=row.id,preview=row,formal={},size=#original,
    born=ticks,wall=statusWallMs(),lifetime=math.min(150,math.max(60,2*refreshSeconds+10))}
  state.slots[#state.slots+1]=slot;state.byKey[slot.key]=slot;state.count=state.count+1;state.bytes=state.bytes+slot.size
  reader.previewDirty=true;reader.restore=true
  return true
end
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
function reader.setChannels(value,fromDialog)
  local channels,ids={},{}
  if type(value)~="string" or #value>512 or value:find("[^%d,%s%-]") then return false end
  for token in value:gmatch("[^,%s]+") do
    local n=tonumber(token)
    if not n or n%1~=0 or math.abs(n)>999999999 or #ids>=32 then return false end
    if not channels[n] then channels[n]=true;ids[#ids+1]=tostring(n) end
  end
  if fromDialog and not reader.leaveConversation() then return nil end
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
      reader.markUnread(id,row);repaired=true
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
    reader.syncConversationBoundary()
    if previous~="" then reader.expandedOriginal={};reader.unreadDividers={} end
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
  if reader.currentSession=="" and candidate==nil then
    local getLogin=type(_G)=="table" and rawget(_G,"CBReturnCurrentGameSession")
    if type(getLogin)=="function" then
      local valid,login=pcall(getLogin)
      if valid then candidate=login end
    end
  end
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
  if previous~=reader.currentSession then reader.expandedOriginal={};reader.unreadDividers={} end
  reader.syncConversationBoundary(known==nil and not composeInputReady and reader.currentSession~="")
  return previous~=reader.currentSession or known~=true
end
function reader.key() return settings.view..":"..reader.filter..(reader.currentOnly and ":current" or "") end
function reader.matches(row)
  local channel=tonumber(row.channel) or -1
  if reader.currentOnly and (reader.currentSession=="" or bytes(row.session or "")~=reader.currentSession) then return false end
  if reader.filter=="whisper" and row.kind~="whisper" and channel~=reader.whisperChannel() then return false end
  if reader.filter=="party" and channel~=_G.CHAT_TYPE_PARTY and channel~=_G.CHAT_TYPE_RAID then return false end
  if reader.filter=="guild" and channel~=_G.CHAT_TYPE_GUILD and channel~=_G.CHAT_TYPE_GUILD_OFFICER then return false end
  if reader.filter=="custom" and not reader.channelSet[channel] then return false end
  local peer=row.direction=="out" and bytes(row.recipient or "") or bytes(row.who or "")
  if reader.conversationPeer and (reader.currentSession=="" or bytes(row.session or "")~=reader.currentSession) then return false end
  if reader.peer and (peer~=reader.peer.name or bytes(row.shard or "")~=reader.peer.shard) then return false end
  if reader.query~="" then
    local corpus=asciiFold(bytes(row.who or "").." "..bytes(row.recipient or "").." "..bytes(row.orig or "").." "..bytes(row.zh or ""))
    local query=asciiFold(reader.query);local boundaries=cp936Boundaries(corpus);local at=1;local found=false
    while at<=#corpus do
      local start,finish=corpus:find(query,at,true)
      if not start then break end
      if boundaries[start] and boundaries[finish+1] then found=true;break end
      at=start+1
    end
    if not found then return false end
  end
  return true
end
-- Pending capture IDs can precede their published body, and retained IDs
-- can outlive the snapshot/login they came from. Keep them for deduplication
-- but only advertise messages that the unread action can actually reveal.
function reader.availableUnread()
  local result,seen={},{}
  local rows=reader.rows and reader.rows() or data.rows or {};local first,last,step=1,#rows,1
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
function reader.compactTitle(count,reserve)
  local state=data.serviceState
  local hasError=state=="error"
  local hasWarning=hasError or state=="warning" or settings.providerNotice~=nil
  local text,color
  if count>0 then
    text=bytes("D0C2CFFBCFA2A3BA")..count
    if hasError then text=text.." "..bytes("D2ECB3A3")
    elseif hasWarning then text=text.." "..bytes("CCE1D0D1") end
    color=hasWarning and "0xFFFFD391" or reader.unreadColor
  elseif hasError then text,color=bytes("B7ADD2EBB7FECEF1D0E8B4A6C0ED"),"0xFFFFD391"
  elseif hasWarning then text,color=bytes("B7ADD2EBB7FECEF1CCE1D0D1"),"0xFFFFD391"
  elseif providerControl.request then text,color=bytes("B7ADD2EBC7D0BBBBD6D0"),uiColors().accent
  else text,color=bytes("D0C2CFFBCFA2A3BA").."0",uiColors().accent
  end
  text=text.." "..reader.latencyText(hasWarning and "value" or "short",reserve)
  return text,color
end
function reader.drawCompactTitle(count)
  reader.compactUnread=count
  local text,color=reader.compactTitle(count)
  label("Title",text,count>=100 and 14 or 16,color)
end
function reader.badge()
  local available=reader.availableUnread();local count,private=#available,0
  for _,value in ipairs(available) do if value.private then private=private+1 end end
  local text=bytes("D0C2CFFBCFA2A3BA")..count
  button("ReaderUnread",text,not settings.compact and not settingsOpen and not reader.dialog
    and not (reader.hudActive and (reader.hudHideUnread or count==0)),
    count>0 and reader.unreadColor or "0xFFB1C4D6")
  if settings.compact then reader.drawCompactTitle(count) end
  return count,private
end
function reader.live(value)
  if type(value)~="table" or not reader.validId(value.id) then return end
  local candidate=value.protocol==2 and bytes(value.session or "") or value.gameSession
  local sessionChanged=reader.updateSession(candidate)
  reader.previewTick()
  local isNew=reader.remember(value.id)
  reader.observePreview(value,isNew)
  if isNew then
    reader.markUnread(value.id,value)
    reader.save();reader.badge()
  end
  if sessionChanged then itemIcons.safeCall("reset",itemIcons.reset,reader.currentSession);reader.previewDirty=true end
end
if type(declareGlobal)=="function" then pcall(declareGlobal,"CBReturnCaptureObserver",reader.live) end
-- Track the active batch by source and login, in the same order as painting.
-- A partial ACK keeps its original marker. A trimmed marker or a new batch
-- starts at the first unread body that actually follows read history.
function reader.unreadBoundary(rows,first,last,step)
  local key=reader.signature({reader.key(),reader.peer and reader.peer.name or "",reader.peer and reader.peer.shard or "",reader.query,reader.currentSession})
  local previous=reader.unreadDividers[key]
  local batch,retained,continuing,hadRead,candidate={},false,false,false,nil
  for index=first,last,step do
    local row=rows[index]
    if include(tonumber(row.channel) or -1) and reader.matches(row) and not cleared[rowId(row,index)] then
      local identity=reader.originalKey(row,index)
      if identity==previous then retained=true end
      if reader.unread[reader.source(row,index)] then
        batch[identity]=true
        if reader.dividerBatch and reader.dividerBatch[identity] then continuing=true end
        if hadRead and not candidate then candidate=identity end
      else hadRead=true end
    end
  end
  -- A batch which started at the first row had no preceding read history.
  -- Acknowledging page one must not insert a new divider into later pages.
  if previous==false and continuing then candidate=nil
  elseif retained and (continuing or not next(batch)) then candidate=previous end
  reader.unreadDividers={[key]=candidate or false};reader.dividerBatch=batch
  return candidate
end
function reader.position(pieces,startIndex,count,displayed)
  local piece
  for index=startIndex,math.min(#pieces,startIndex+count-1) do
    if pieces[index].readerId then piece=pieces[index];break end
  end
  local anchor={latest=scrollOffset==0 and pageStart==nil,id=piece and piece.readerId or nil,part=piece and piece.readerPart or 1}
  if reader.query~="" or reader.peer then reader.filteredAnchor=anchor else reader.anchors[reader.key()]=anchor end
  -- Only successful body widgets from the completed frame acknowledge a source.
  for id in pairs(displayed or {}) do reader.unread[id]=nil end
  reader.save()
end
function reader.clonePieces(value)
  if type(value)~="table" then return value end
  local result={};for key,item in pairs(value) do result[key]=reader.clonePieces(item) end;return result
end
function reader.clearPreviewLine(index)
  local painted=reader.paintedPreviews[index]
  if not painted then return end
  reader.paintedPreviews[index]=nil
  local line=child("Line"..index)
  if line then
    pcall(line.Show,line,false)
    local empty=ws("")
    pcall(line.SetVal,line,"value",empty);pcall(line.SetVal,line,"original",empty)
    for part=1,painted.parts do pcall(line.SetVal,line,"part"..part,empty) end
    for part=1,painted.originalParts do pcall(line.SetVal,line,"originalPart"..part,empty) end
  end
  local action=child("ReaderRow"..index);if action then pcall(action.Show,action,false) end
  local rule=child("MessageRule"..index);if rule then pcall(rule.Show,rule,false) end
  reader.slots[index]=nil
end
function reader.trackPreviewLine(index,piece)
  local row=piece and piece.readerRow
  local preview=row and row.local_preview==true
  local parts=preview and piece.hasTranslationColor and #piece.runs or 0
  local originalParts=preview and piece.hasOriginalColor and #piece.originalRuns or 0
  local previous=reader.paintedPreviews[index]
  if previous and (not preview or previous.id~=piece.readerId or previous.parts~=parts or previous.originalParts~=originalParts) then
    reader.clearPreviewLine(index)
  end
  if preview then reader.paintedPreviews[index]={id=piece.readerId,source=piece.readerSource,parts=parts,originalParts=originalParts} end
end
function reader.selectRow(row)
  -- The shared editor's provisional copy belongs to this dialog, never to
  -- a later search, service detail or compose preview that reuses the widget.
  if reader.previewInputSource then
    reader.previewInputSource=nil;reader.inputValue="";reader.inputReady=false
    local input=child("ReaderInput");if input then pcall(function() input:SetText(ws(""));input:SetFocus(false);input:Show(false) end) end
  end
  reader.selectedId=row and row.id
  reader.selectedSource=row and reader.source(row)
  reader.selectedSession=row and (row.session or "")
  reader.selectedPreview=row and row.local_preview==true or nil
end
function reader.invalidatePreviewCache(source,keepSelection)
  local cache=reader.layoutCache or {}
  if source then
    local id=reader.previewId(source)
    if id and cache[id] and cache[id].preview then cache[id]=nil end
  else
    for id,value in pairs(cache) do if value.preview then cache[id]=nil end end
  end
  -- A full frame can be deferred by a drag or native tooltip. Retired
  -- temporary text and hit targets are scrubbed regardless, including wraps.
  for index,painted in pairs(reader.paintedPreviews) do
    if not source or painted.source==source then reader.clearPreviewLine(index) end
  end
  for index,row in pairs(reader.slots) do
    if row.local_preview and (not source or reader.confirmedSource(row)==source) then reader.slots[index]=nil end
  end
  local inputMatch=reader.previewInputSource and (not source or source==reader.previewInputSource)
  local rowMatch=reader.selectedPreview and (not source or source==reader.selectedSource)
  if not keepSelection and (inputMatch or rowMatch) then
    if reader.dialog=="message" or reader.dialog=="copy" then reader.dialog=nil;reader.notice="" end
    reader.selectRow(nil)
  end
end
function reader.signature(values)
  local result={}
  for index=1,#values do local value=tostring(values[index]);result[index]=#value..":"..value end
  return table.concat(result,"|")
end
function reader.restorePosition(pieces)
  if not reader.restore then return end
  reader.restore=false;local anchor=(reader.query~="" or reader.peer) and reader.filteredAnchor or reader.anchors[reader.key()]
  local unreadTarget=reader.unreadTarget;reader.unreadTarget=nil
  if anchor and reader.resolveAnchor then anchor.id=reader.resolveAnchor(anchor.id) end
  if anchor and not anchor.latest and reader.validId(anchor.id) then
    for index,piece in ipairs(pieces) do
      if piece.readerId==anchor.id and (piece.readerPart or 1)>=(anchor.part or 1) then
        pageStart=index;scrollOffset=0
        if unreadTarget==anchor.id then
          -- Keep as much of a wrapped sender as fits with the first body.
          for pos=index,#pieces do
            if pieces[pos].readerId~=anchor.id then break end
            if pieces[pos].readerBody then
              pageStart=math.max(index,pos-pageRows+1)
              break
            end
          end
          -- A short unread tail fits on the last full screen. Use normal
          -- bottom scrolling there, leaving explicit history anchors exact.
          if pageStart>=maxScrollOffset+1 then pageStart=nil end
        end
        return
      end
    end
    if #pieces>0 then pageStart=1;scrollOffset=0 end
  end
end


function reader.input()
  local w=child("ReaderInput");if not w then return nil end
  local ok,value=pcall(function() return userMods.FromWString(w:GetText()) end)
  if ok and type(value)=="string" and #value<=16000 and not value:find("[%z\1-\8\11\12\14-\31\127]") then return value end
  return nil
end
function reader.open(mode,row,value,position)
  reader.messageAnchor=mode=="message" and position or nil
  if mode=="message" then reader.restore=true end
  if reader.clipboard and mode~="copy" then reader.clipboard.open=false;reader.save() end
  reader.selectRow(row)
  if mode=="copy" and reader.selectedPreview then reader.previewInputSource=reader.selectedSource end
  reader.dialog=mode;reader.inputReady=false;reader.notice=""
  reader.inputValue=value or (mode=="search" and reader.query or mode=="channels" and reader.channels or "")
  settingsOpen=false;themeMenuOpen=false;compose.open=false;saveCompose();render()
end
function reader.selected()
  local id=reader.resolveAnchor and reader.resolveAnchor(reader.selectedId) or reader.selectedId
  for index,row in ipairs(reader.rows and reader.rows() or data.rows or {}) do
    if rowId(row,index)==id and (not reader.selectedSource or reader.source(row,index)==reader.selectedSource)
      and (reader.selectedSession==nil or (row.session or "")==reader.selectedSession) then return row end
  end
end
function reader.reset(filter)
  if not reader.leaveConversation() then return end
  reader.unreadDividers={}
  reader.selectRow(nil);reader.filteredAnchor=nil
  reader.filter=filter or "all";reader.query="";reader.peer=nil;reader.dialog=nil;reader.returnView=nil;reader.restore=true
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
  if not name or shard=="" or not row or (row.kind~="player" and row.kind~="whisper") then return false end
  local ok,localShard=pcall(function()
    local id=avatar.GetId();if id==nil then return nil end
    return userMods.FromWString(unit.GetPlayerShardName(id))
  end)
  return ok and type(localShard)=="string" and localShard~="" and localShard==shard
end
function reader.socialAction(name)
  -- Do not use an and/or fallback between actions: missing AddFriend must
  -- never select AddIgnore, and an unavailable invite is not a block.
  local ok,fn=pcall(function()
    if name=="ReaderFriend" then return social.AddFriend
    elseif name=="ReaderIgnore" then return social.AddIgnore
    elseif name=="ReaderInvite" then return group.InviteByName end
  end)
  if ok and type(fn)=="function" then return fn end
end
function reader.copyValue(row,mode)
  row=row or {};local original=bytes(row.orig or "");local translated=bytes(row.zh or "")
  if (mode=="translation" or mode=="both") and (translated=="" or row.local_preview or row.translationState=="pending"
    or row.translationState=="local_preview" or row.translationState=="failed" or row.translationState=="dropped" or row.translationState=="paused") then return nil end
  if mode=="original" then return original
  elseif mode=="translation" then return translated
  elseif mode=="name" then
    -- Copy the author. Counterpart selection is only for person/social tools;
    -- an outgoing public-channel message normally has no recipient at all.
    local author=bytes(row.who or "")
    if author~="" then return author end
    if row.direction=="out" and reader.currentSession~="" and bytes(row.session or "")==reader.currentSession then return reader.avatarName() end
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
      for _,row in ipairs(reader.rows and reader.rows() or data.rows or {}) do
        if row.id==request.rowId then
          reader.selectRow(row);reader.dialog="copy";reader.inputReady=false
          reader.inputValue=(reader.copyValue(row,request.mode) or ""):gsub("[\r\n]+"," | "):sub(1,15000)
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
  local row=reader.selected();local value=row and reader.copyValue(row,mode) or nil
  reader.clipboard=nil;reader.save()
  reader.open("copy",row,(value or ""):gsub("[\r\n]+"," | "):sub(1,15000))
  if not row then reader.notice=bytes("B4CBCCF5D2D1B2BBD4DAB1A3C1F4BCC7C2BCD6D0");reader.save();render();return end
  if value==nil then reader.notice=bytes("D2EBCEC4C9D0CEB4B5BDB4EF");reader.save();render();return end
  if value=="" then reader.notice=bytes(mode=="name" and "B4CBCFFBCFA2C3BBD3D0BFC9B8B4D6C6B5C4C3FBD7D6A1A3" or "B4CBCFFBCFA2C3BBD3D0BFC9B8B4D6C6B5C4C4DAC8DDA1A3");reader.save();render();return end
  local revision=data.revision;local age=reader.clipboardAge();local now=statusWallMs()
  local available=not row.local_preview and composeId(data.clipboardSession) and now~=nil and age~=nil and age<=statusLeaseSeconds*1000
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
function reader.closeDialog()
  if reader.dialog=="message" then reader.restore=true end
  reader.selectRow(nil);reader.dialog=nil
  local input=child("ReaderInput");if input then pcall(input.SetFocus,input,false) end
  if reader.statusReturn then compose.open=reader.statusReturn.compose;settingsOpen=reader.statusReturn.settings;reader.statusReturn=nil;saveCompose() end
  render()
end
function reader.wrapHint(hint,width,limit)
  local wrapped,rows=composeTextLines(hint,width,uiTextSize(12))
  if rows<=limit then return wrapped,rows end
  local lines={}
  for line in (wrapped.."\n"):gmatch("(.-)\n") do
    lines[#lines+1]=line
    if #lines==limit then break end
  end
  return table.concat(lines,"\n").."...",limit
end
function reader.updateDetail(first,force)
  local live=first:gsub("\n","")
  local detail=bytes("C1C4CCECB7ADD2EB").." v"..ADDON_VERSION.." | "..lastStatusText:gsub("\n"," | ")
  if data.gameHeartbeatAtMs~=nil then
    local latency=reader.latencyText()
    detail=detail.." | "..latency
    if reader.sampleAge then
      latency=latency.." ("..(reader.sampleAge==0 and bytes("B8D5B8FCD0C2") or reader.sampleAge..bytes("20C3EBC7B0B2E2B5C3"))..")"
    end
    live=latency.." | "..live
  end
  local alert=providerControl.alert()
  if alert then live=live.." | "..alert;detail=detail.." | "..alert end
  if reader.statusReturn and reader.statusReturn.help then
    local help=bytes("B0B4D7A1D7F3BCFCCDCFB6AFB1EACCE2A3ACCDCFD3D2CFC2BDC7CBF5B7C5A1A3B9F6C2D6E4AFC0C0CFFBCFA2A1A3CBF8B6A8BAF3BFC9B4D3B8FCB6E0BDE2CBF8A1A3C7E5C6C1BDF6D2FEB2D8B5B1C7B0C9B8D1A1B7B6CEA7A1A3")
    live=live.." | "..help;detail=detail.." | "..help
  end
  -- The hint stays live while the player selects text in the copy field.
  -- Only the status dialog owns these two widgets during a timer update.
  if not force and live~=reader.statusHint and reader.statusHintWidth then
    local wrapped=reader.wrapHint(live,reader.statusHintWidth,reader.statusHintRows)
    label("ReaderHint",wrapped,12,uiColors().muted)
  end
  reader.statusHint=live
  if not reader.inputReady then reader.inputValue=detail
  elseif detail~=reader.inputValue then
    local input=child("ReaderInput")
    pcall(function()
      if type(input.IsFocused)=="function" and input:IsFocused() then return end
      if input:SetText(ws(detail))~=false then reader.inputValue=detail end
    end)
  end
end
function reader.rememberReturnView()
  if not reader.returnView then
    reader.returnView={view=settings.view,filter=reader.filter,currentOnly=reader.currentOnly,
      anchor=reader.clonePieces(reader.anchors[reader.key()])}
  end
end
function reader.leaveExploration()
  if not reader.leaveConversation() then return end
  local back=reader.returnView;reader.returnView=nil;reader.filteredAnchor=nil
  reader.query="";reader.peer=nil;reader.filter="all";reader.currentOnly=false
  reader.selectRow(nil);reader.dialog=nil
  if back then
    settings.view=back.view;reader.filter=back.filter;reader.currentOnly=back.currentOnly==true
    if back.anchor then reader.anchors[reader.key()]=back.anchor end
  else settings.view="all" end
  reader.restore=true;page=nil;pageStart=nil;scrollOffset=0;reader.save();saveSettings();render()
end
function reader.originalShown(row,index)
  local value=reader.expandedOriginal[reader.originalKey(row,index)]
  if value==nil then return settings.showOriginal==true end
  return value==true
end
function reader.originalKey(row,index)
  local source=reader.source(row,index);local session=bytes(row.session or "")
  return tostring(#source)..":"..source..tostring(#session)..":"..session
end
function reader.handle(name)
  if name=="ReaderCopyName" and reader.dialog=="conversations" then
    reader.open("copy",nil,reader.composeContext(true));return true
  end
  if name=="ReaderReply" then if not reader.replySelected() then render() end;return true end
  if name=="ReaderConversations" or name=="ComposeContext" then
    reader.saveConversationDraft();reader.conversationPage=1;reader.open("conversations");return true
  end
  if name=="ReaderPublicDraft" then if not reader.switchConversation(nil) then render() end;return true end
  if name=="ReaderConversationsPrev" or name=="ReaderConversationsNext" then
    reader.conversationPage=(reader.conversationPage or 1)+(name=="ReaderConversationsNext" and 1 or -1);render();return true
  end
  local conversationSlot=tonumber(name:match("^ReaderConversation(%d+)$"))
  if conversationSlot then
    local peer=reader.conversationSlots and reader.conversationSlots[conversationSlot]
    if peer and not reader.switchConversation(peer) then render() end;return true
  end
  if name=="ReaderDraft" then
    local preview=compose.previewText and compose.previewText() or ""
    if preview~="" then reader.statusReturn={compose=compose.open,settings=settingsOpen};reader.open("copy",nil,preview) end
    return true
  end
  if name=="ReaderStatus" or name=="ReaderHelp" then
    reader.statusReturn=reader.statusReturn or {compose=compose.open,settings=settingsOpen}
    reader.statusReturn.help=name=="ReaderHelp"
    reader.open("status");return true
  end
  if name=="ReaderReset" or name=="ViewAll" and (reader.query~="" or reader.peer or reader.filter=="custom" or reader.currentOnly) then
    reader.leaveExploration();return true
  end
  if name=="ReaderOriginal" then
    local selected=reader.selected()
    if selected then
      local key=reader.originalKey(selected,1);reader.expandedOriginal[key]=not reader.originalShown(selected,1)
      reader.selectRow(nil);reader.dialog=nil;reader.restore=true;render()
    end
    return true
  end
  local slot=tonumber(name:match("^ReaderRow(%d+)$"))
  if slot then
    local item=child(name)
    if reader.slots[slot] and item and item:IsVisibleEx() then
      reader.open("message",reader.slots[slot],nil,item:GetPlacementPlain())
    end
    return true
  end
  if name=="ReaderUnread" then
    reader.updateSession()
    local available=reader.availableUnread();local target=available[1]
    if target then
      if not reader.leaveConversation() then return true end
      compose.open=false;settingsOpen=false;themeMenuOpen=false;saveCompose()
      reader.selectRow(nil);reader.dialog=nil;reader.query="";reader.peer=nil;reader.filter="all";settings.view="all"
      local channel=tonumber(target.row.channel) or -1
      -- Reveal the first unread body, including routine/combat views.
      if not include(channel) then settings.view=messageGroup(channel) end
      reader.unreadTarget=rowId(target.row,target.index)
      reader.anchors[reader.key()]={latest=false,id=reader.unreadTarget,part=1}
      -- Only reader.position can acknowledge bodies after a successful paint.
      reader.restore=true
    end
    page=nil;pageStart=nil;scrollOffset=0
    reader.save();saveSettings();render();return true
  end
  if name=="ReaderWhisper" then reader.reset(reader.filter=="whisper" and "all" or "whisper");return true end
  if name=="ReaderAllChannels" then reader.reset("all");return true end
  if name=="ReaderChannels" then reader.open("channels");return true end
  if name=="ReaderSearch" then reader.open("search");return true end
  if name=="ReaderTools" then reader.open("tools");return true end
  if name=="ReaderClose" then reader.closeDialog();return true end
  if name=="ReaderParty" or name=="ReaderGuild" then
    local filter=name=="ReaderParty" and "party" or "guild"
    reader.reset(reader.filter==filter and "all" or filter);return true
  end
  if name=="ReaderApply" and reader.dialog=="channels" then
    local applied=reader.setChannels(reader.input(),true)
    if applied==nil then return true end
    if not applied then reader.notice=bytes("C6B5B5C0B8F1CABDCEDED0A7A3ACC7EBCCEED0B4CAFDD7D6A3ACCAB9D3C3B6BABAC5B7D6B8F4");render();return true end
    reader.reset("custom");return true
  end
  if name=="ReaderApply" and reader.dialog=="search" then
    local value=reader.input();if not value or #value>200 then reader.notice=bytes("B9D8BCFCB4CACCABB3A4A3ACD7EEB6E0323030D7D6BDDA");render();return true end
    if value=="" then
      if reader.query~="" then reader.leaveExploration() else reader.closeDialog() end
      return true
    end
    if not reader.peer and value==reader.query then reader.closeDialog();return true end
    if not reader.leaveConversation() then return true end
    reader.rememberReturnView();reader.filteredAnchor=nil
    reader.query=value;reader.peer=nil;reader.dialog=nil;reader.restore=false;page=nil;pageStart=nil;scrollOffset=0;render();return true
  end
  if name=="ReaderCopyOriginal" then reader.copy("original");return true end
  if name=="ReaderCopyTranslation" then reader.copy("translation");return true end
  if name=="ReaderCopyBoth" then reader.copy("both");return true end
  if name=="ReaderCopyName" then reader.copy("name");return true end
  if name=="ReaderPeer" then
    local peer,shard=reader.peerInfo(reader.selected());if peer and reader.canPeer(reader.selected()) then
      if not reader.leaveConversation() then return true end
      reader.rememberReturnView();reader.filteredAnchor=nil
      reader.selectRow(nil);reader.peer={name=peer,shard=shard};reader.query="";reader.filter="all";settings.view="players";reader.dialog=nil;reader.restore=false;page=nil;pageStart=nil;scrollOffset=0;reader.save();saveSettings();render()
    end;return true
  end
  if name=="ReaderFriend" or name=="ReaderIgnore" or name=="ReaderInvite" then
    if not reader.canSocial(reader.selected()) then reader.notice=bytes("CEDEB7A8C8B7C8CFCDACB7FEBDC7C9ABA3ACCEB4D6B4D0D0B2D9D7F7");render();return true end
    local peer=reader.peerInfo(reader.selected());local fn=reader.socialAction(name)
    local ok=false
    if fn then
      local called,result=pcall(function() if name=="ReaderInvite" then return fn(ws(peer)) end;return fn(ws(peer),ws("")) end)
      ok=called and result~=false
    end
    reader.notice=ok and bytes("D2D1CCE1BDBBD3CECFB7B4A6C0EDA3ACC7EBB2E9BFB4D3CECFB7CCE1CABE") or bytes("B5B1C7B0D3CECFB7BDD3BFDAB2BBBFC9D3C3");render();return true
  end
  if name=="ReaderOpacity" then reader.opacity=reader.opacity-0.2;if reader.opacity<0.19 then reader.opacity=1 end;reader.save();render();return true end
  if name=="ReaderLock" then reader.locked=not reader.locked;reader.save();render();return true end
  if name=="ReaderSession" then
    reader.currentOnly=not reader.currentOnly;reader.dialog=nil;reader.restore=true;page=nil;pageStart=nil;scrollOffset=0;reader.save();render();return true
  end
  return name:match("^Reader")~=nil
end
function reader.drawDragCaption(left,span)
  reader.dragLeft,reader.dragSpan=left,span
  local colors=uiColors()
  local size=uiFont(10,11)
  local available=math.max(1,span)
  local base=reader.locked and bytes("D2D1CBF8B6A820A1A420B8FCB6E0BDE2CBF8") or bytes("B0B4D7A1D7F3BCFCCDCFB6AF")
  local text,stacked=reader.dragCaption(base,available,size)
  local caption=stacked and available or reader.captionWidth(text,size,available)
  local top=stacked and 4 or reader.hudRowY==20 and 2 or 4+math.floor((30-size-3)/2)
  label("BrandSubtitle",text,10,reader.locked and colors.accent or colors.muted)
  place(child("BrandSubtitle"),(left+math.floor((span-caption)/2))/layoutScale,top/layoutScale,caption/layoutScale,(stacked and 30 or size+4)/layoutScale)
end
-- Work in final pixels. Both groups keep stable slots even when the unread
-- badge is hidden or the status changes from two to four characters.
function reader.drawHeader(actualWidth,header)
  local scale=layoutScale
  local narrow=actualWidth<530
  local inset=narrow and 6 or 12
  local gap=narrow and 2 or 5
  local font=math.max(15,scaledFont(17))
  local flatFont=math.max(15,scaledFont(15))
  local cell=narrow and 38 or math.max(50,2*flatFont+18)
  local status=narrow and 68 or math.max(80,4*font+12)
  local unread=math.floor(header.unreadWidth*scale+0.5)+(narrow and 0 or 10)
  local speak=narrow and 38 or math.max(62,2*font+20)
  local more=math.max(cell,(reader.storageOk==false and 3 or 2)*flatFont+8)
  local function slot(name,x,w) place(child(name),x/scale,header.actionY,w/scale,header.height) end
  local unreadX=inset+status+gap
  local speakX=unreadX+unread+gap
  local compactX=actualWidth-inset-cell
  local moreX=compactX-gap-more
  local clearX=moreX-gap-cell
  if reader.hudActive then
    local split=reader.hudRowY>20
    local hudRowY=reader.hudRowY/scale;local hudRowH=28/scale
    local function hudSlot(name,x,w) place(child(name),x/scale,hudRowY,w/scale,hudRowH) end
    local hudStatus=math.max(narrow and 74 or 86,4*font+8)
    local unreadCount=#reader.availableUnread()
    reader.hudHideUnread=unreadCount==0
    local hudUnread=unreadCount>0 and math.max(narrow and 62 or 74,unread) or 0
    local hudCell=math.max(narrow and 38 or 44,2*flatFont+8)
    local hudSpeak=narrow and 38 or 48
    local hudMore=math.max(hudCell,(reader.storageOk==false and 3 or 2)*flatFont+8)
    compactX=actualWidth-inset-hudCell
    moreX=compactX-gap-hudMore
    clearX=moreX-gap-hudCell
    local hudSpeakX=clearX-gap-hudSpeak
    local statusY=split and 2/scale or hudRowY
    place(child("ReaderStatus"),inset/scale,statusY,hudStatus/scale,hudRowH)
    place(child("ReaderUnread"),(inset+hudStatus+gap)/scale,statusY,math.max(1,hudUnread)/scale,hudRowH)
    hudSlot("Compose",hudSpeakX,hudSpeak);hudSlot("Clear",clearX,hudCell);hudSlot("ReaderTools",moreX,hudMore);hudSlot("Compact",compactX,hudCell)
    button("Compose",bytes(compose.open and "B9D8B1D5" or "B7A2D1D4"),true)
    button("Clear",bytes("C7E5C6C1"),not reader.dialog or reader.dialog=="tools")
    -- In a narrow HUD the status and unread buttons share the drag strip.
    -- Reserve their space before sizing the four shortcuts, even at 3 digits.
    local afterStatus=inset+hudStatus+gap+(hudUnread>0 and hudUnread+gap or 0)
    local midLeft=split and inset or afterStatus
    local midRight=hudSpeakX-gap
    reader.hudMidX=midLeft/scale;reader.hudMidW=(midRight-midLeft)/scale
    local left=split and afterStatus or inset
    local span=actualWidth-inset-left
    place(child("DragHandle"),left/scale,2/scale,span/scale,(reader.hudRowY-4)/scale)
    reader.drawDragCaption(left,span)
    return
  end
  reader.hudHideUnread=false
  slot("ReaderStatus",inset,status);slot("ReaderUnread",unreadX,unread)
  slot("Compose",speakX,speak);slot("Clear",clearX,cell);slot("ReaderTools",moreX,more);slot("Compact",compactX,cell)
  button("Compose",bytes(compose.open and "B9D8B1D5" or "B7A2D1D4"),true)
  button("Clear",bytes("C7E5C6C1"),not reader.dialog or reader.dialog=="tools")
  local left=speakX+speak+gap
  local span=clearX-gap-left
  slot("DragHandle",left,span)
  -- BrandSubtitle is input-transparent over the drag handle.
  reader.drawDragCaption(left,span)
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
  if reader.tight then
    local advanced=reader.query~="" or reader.peer~=nil or reader.filter=="custom" or reader.currentOnly or settings.view~="all" and settings.view~="players"
    if reader.hudActive and reader.hudMidX and reader.hudMidW then
      toolY=reader.hudRowY/layoutScale
      local hudRowH=28/layoutScale
      local hudGap=3/layoutScale
      local extra=advanced and 2*font or 0
      local cell=(reader.hudMidW-3*hudGap-extra)/4
      for index,name in ipairs(shortcuts) do
        shortcutX[index]=reader.hudMidX+(index-1)*(cell+hudGap)+(index>1 and extra or 0);shortcutWidths[index]=cell
        place(child(name),shortcutX[index],toolY,cell,hudRowH)
        button(name,nil,visible and index~=1)
      end
      shortcutWidths[1]=cell+extra
      place(child("ViewAll"),shortcutX[1],toolY,cell+extra,hudRowH);button("ViewAll",bytes(advanced and "CDCBB3F6C9B8D1A1" or "D7DBBACF"),visible)
    elseif reader.railActive then
      local railX=10/layoutScale;local railW=60/layoutScale;local railH=28/layoutScale;local railStep=34/layoutScale
      toolY=44/layoutScale
      for index,name in ipairs(shortcuts) do
        shortcutX[index]=railX;shortcutWidths[index]=railW
        place(child(name),railX,toolY+(index-1)*railStep,railW,railH)
        button(name,nil,visible and index~=1)
      end
      place(child("ViewAll"),railX,toolY,railW,railH);button("ViewAll",bytes(advanced and "CDCBB3F6C9B8D1A1" or "D7DBBACF"),visible)
    else
      toolY=40/layoutScale
      local cell=(width-24/layoutScale-3*gap)/4
      for index,name in ipairs(shortcuts) do
        shortcutX[index]=12/layoutScale+(index-1)*(cell+gap);shortcutWidths[index]=cell
        place(child(name),shortcutX[index],toolY,cell,rowHeight)
        button(name,nil,visible and index~=1)
      end
      place(child("ViewAll"),shortcutX[1],toolY,cell,rowHeight);button("ViewAll",bytes(advanced and "CDCBB3F6C9B8D1A1" or "D7DBBACF"),visible)
    end
    button("ReaderAllChannels",nil,false);button("ReaderSearch",nil,false)
    button("ReaderTools",bytes("B8FCB6E0"),not settings.compact)
  else
    place(child("ReaderSearch"),searchX,toolY,utilityWidth,rowHeight);button("ReaderSearch",nil,visible)
    place(child("ReaderTools"),moreX,toolY,utilityWidth,rowHeight);button("ReaderTools",nil,visible)
  end
  if visible then
    button("ReaderAllChannels",bytes("C8ABB2BFC6B5B5C0"),not reader.tight)
    button("ReaderParty",bytes("B6D3CEE9"),true)
    button("ReaderGuild",bytes("B9ABBBE1"),true)
    button("ReaderWhisper",bytes("CBBDC1C4"),true)
    button("ReaderSearch",bytes("CBD1CBF7"),not reader.tight)
    button("ReaderTools",reader.storageOk==false and bytes("CEB4B1A3B4E6") or bytes("B8FCB6E0"),true)
  end
  local selectedChannel=reader.filter=="whisper" and 4 or reader.filter=="guild" and 3 or reader.filter=="party" and 2 or 1
  local activeChannel=child("ActiveChannelTab")
  if reader.railActive then
    place(activeChannel,7/layoutScale,44/layoutScale+(selectedChannel-1)*34/layoutScale+4/layoutScale,3/layoutScale,20/layoutScale)
  else
    place(activeChannel,shortcutX[selectedChannel]+8,toolY+rowHeight-2,shortcutWidths[selectedChannel]-16,2)
  end
  if activeChannel then activeChannel:Show(visible) end
  for _,theme in ipairs(themeOrder) do local w=child(theme.prefix.."ReaderPanel");if w then pcall(function() w:SetFade(reader.opacity) end) end end
  for _,name in ipairs({"SkinGildedPanel","SkinHudPanel"}) do local w=child(name);if w then pcall(function() w:SetFade(name=="SkinHudPanel" and math.min(reader.opacity,0.88) or reader.opacity) end) end end
  for _,name in ipairs({"DragHandle","ResizeHandle"}) do local w=child(name);if w then pcall(function() w:SetTransparentInput(reader.locked) end) end end
  local modalNames={"ReaderTitle","ReaderHint","ReaderInput","ReaderApply","ReaderClose","ReaderCopyOriginal","ReaderCopyTranslation","ReaderCopyBoth","ReaderCopyName","ReaderOriginal","ReaderReply","ReaderPeer","ReaderFriend","ReaderIgnore","ReaderInvite","ReaderLock","ReaderSession","ReaderHelp","ReaderReset","ReaderConversations","ReaderPublicDraft","ReaderConversationsPrev","ReaderConversationsNext","ReaderConversation1","ReaderConversation2","ReaderConversation3","ReaderConversation4","ReaderConversation5","ReaderConversation6"}
  for _,name in ipairs(modalNames) do local w=child(name);if w then w:Show(false) end end
  if not reader.dialog then return end
  local scale=layoutScale
  local statusPlacement=child("Status"):GetPlacementPlain()
  local y=reader.tight and 46/scale or math.max(68+serviceReserve,(statusPlacement.posY+statusPlacement.sizeY+10)/scale)
  if reader.dialog=="conversations" then
    local list=reader.conversationList();local pages=math.max(1,math.ceil(#list/6))
    reader.conversationPage=math.max(1,math.min(pages,reader.conversationPage or 1));reader.conversationSlots={}
    local px=1/scale;local short=height*scale<304;local gap=(short and 3 or 6)*px
    local rowH=(short and 24 or 32)*px;local top=(short and 40 or 44)*px
    themedPanels("SettingsPanel",8*px,36*px,width-16*px,height-40*px,true)
    label("ReaderTitle",bytes("CBBDC1C4BBE1BBB0").."  "..reader.conversationPage.."/"..pages,17,colors.accent)
    place(child("ReaderTitle"),20*px,top,width-40*px,24*px)
    local hint=reader.notice~="" and reader.notice or bytes("BDF6C7D0BBBBB2DDB8E5BACDD4C4B6C1A3ACB9D9B7BDCAD5BCFEC8CBD0E8BACBB6D4")
    if #list==0 and reader.notice=="" then hint=bytes("D4DDCEDECBBDC1C4A3ACB5E3CFFBCFA2C5D4202E2E2E20BFC9BBD8B8B4") end
    label("ReaderHint",reader.fitCaption(hint,width*scale-40,uiFont(12)),12,colors.muted);place(child("ReaderHint"),20*px,top+28*px,width-40*px,24*px)
    local cell=(width-40*px-gap)/2;local actionY=top+(short and 54 or 58)*px
    for slot=1,6 do
      local entry=list[(reader.conversationPage-1)*6+slot];reader.conversationSlots[slot]=entry
      local name="ReaderConversation"..slot
      place(child(name),20*px+((slot-1)%2)*(cell+gap),actionY+math.floor((slot-1)/2)*(rowH+gap),cell,rowH)
      local caption=""
      if entry then
        local font=math.max(15,scaledFont(17))
        local marker=(entry.draft and "*" or "")..(entry.unread>0 and "["..entry.unread.."]" or "")
        local shard=entry.shard~="" and "@"..entry.shard or ""
        caption=reader.fitCaption(marker..entry.name..shard,cell*scale,font)
        if shard~="" and caption~=marker..entry.name..shard then
          -- Keep the shard visible even when a CP936 name fills the entire cell.
          caption=reader.fitCaption(marker..shard.." "..entry.name,cell*scale,font)
        end
      end
      button(name,caption,entry~=nil)
    end
    actionY=actionY+3*(rowH+gap)+gap
    for index,name in ipairs({"ReaderPublicDraft","ReaderConversationsPrev","ReaderConversationsNext","ReaderClose"}) do
      local columns=4;local small=(width-40*px-3*gap)/columns
      place(child(name),20*px+(index-1)*(small+gap),actionY,small,rowH)
      button(name,nil,true)
    end
    place(child("ReaderCopyName"),20*px,actionY+rowH+gap,width-56*px,rowH)
    button("ReaderCopyName",bytes("B6D4CFF3CFEAC7E9"),true)
    return
  end
  if reader.dialog=="message" then
    -- A bounded native action sheet stays inside the reader instead of
    -- replacing the chat window or disturbing its scroll anchor.
    local short=height*scale<360
    local selected=reader.selected()
    local actions={{"ReaderCopyOriginal","B8B4D6C6D4ADCEC4"},{"ReaderCopyTranslation","B8B4D6C6D2EBCEC4"},{"ReaderCopyBoth","B8B4D6C6C8ABB2BF"},{"ReaderCopyName","B8B4D6C6C3FBD7D6"},
      {"ReaderOriginal",reader.originalShown(selected or {},1) and "CAD5C6F0D4ADCEC4" or "D5B9BFAAD4ADCEC4"}}
    if reader.canPeer(selected) then actions[#actions+1]={"ReaderReply","BBD8B8B4B2DDB8E5"};actions[#actions+1]={"ReaderPeer","B2E9BFB4B4CBC8CBCFFBCFA2"} end
    if reader.canSocial(selected) then
      for _,entry in ipairs({{"ReaderFriend","BCD3BAC3D3D1"},{"ReaderIgnore","C6C1B1CE"},{"ReaderInvite","D1FBC7EBD7E9B6D3"}}) do
        if reader.socialAction(entry[1]) then actions[#actions+1]=entry end
      end
    end
    local cols=short and 3 or 2
    local cell=(width-(40+8*(cols-1))/scale)/cols;local rowH=(short and 24 or 30)/scale;local stride=rowH+4/scale
    local sheetHeight=(short and 52 or 58)/scale+math.ceil(#actions/cols)*stride+rowH+(short and 4 or 6)/scale
    local first=44/scale;local last=math.max(first,height-sheetHeight-4/scale)
    local anchor=reader.messageAnchor;local top=first
    if anchor then
      local below=(anchor.posY+anchor.sizeY+10)/scale
      local above=(anchor.posY-4)/scale-sheetHeight
      top=below<=last and below or above>=first and above or last
    end
    reader.messageSheetTop=top*scale-8;reader.messageSheetBottom=(top+sheetHeight)*scale
    themedPanels("SettingsPanel",8/scale,top-8/scale,width-16/scale,sheetHeight+8/scale,true)
    label("ReaderTitle",bytes("CFFBCFA2B2D9D7F7"),17,colors.accent)
    place(child("ReaderTitle"),20/scale,top,width-40/scale,26/scale)
    local hint=reader.notice~="" and reader.notice or not selected and bytes("B4CBCCF5D2D1B2BBD4DAB1A3C1F4BCC7C2BCD6D0")
      or bytes("D1A1D4F1B2D9D7F7A3ACB9D8B1D5BAF3BCCCD0F8D4ADC0B4B6C1C8A1CEBBD6C3")
    label("ReaderHint",hint,12,colors.muted)
    place(child("ReaderHint"),20/scale,top+28/scale,width-40/scale,24/scale)
    local actionTop=top+(short and 52 or 58)/scale
    for index,entry in ipairs(actions) do
      place(child(entry[1]),20/scale+((index-1)%cols)*(cell+8/scale),actionTop+math.floor((index-1)/cols)*stride,cell,rowH)
      button(entry[1],bytes(entry[2]),true)
    end
    local closeY=actionTop+math.ceil(#actions/cols)*stride
    place(child("ReaderClose"),width-136/scale,closeY,96/scale,rowH);button("ReaderClose",bytes("B9D8B1D5"),true)
    for index=1,DISPLAY_ROWS do
      local line=child("Line"..index);local rule=child("MessageRule"..index)
      for _,widget in ipairs({line,rule}) do
        local p=widget:GetPlacementPlain()
        if p.posY+p.sizeY>reader.messageSheetTop and p.posY<reader.messageSheetBottom then widget:Show(false) end
      end
    end
    for _,name in ipairs({"Page","ScrollTop","ScrollBottom","ScrollBar"}) do local item=child(name);if item then item:Show(false) end end
    return
  end
  themedPanels("SettingsPanel",8,y-8/scale,width-16,height-y-4/scale,true)
  local titles={copy=bytes("B8B4D6C6CEC4B1BE"),search=bytes("CBD1CBF7B1A3C1F4B5C4C1C4CCEC"),channels=bytes("D7D4B6A8D2E5C6B5B5C0D7E9BACF"),tools=bytes("B8FCB6E0"),medal=bytes("B3C9BECDCFEAC7E9"),status=bytes("C1ACBDD3D3EBB7FECEF1CFEAC7E9")}
  local titleHeight=(uiFont(17,18)+6)/scale
  label("ReaderTitle",titles[reader.dialog] or "",17,colors.accent);place(child("ReaderTitle"),28,y,width-56,titleHeight)
  local hint=reader.notice~="" and reader.notice or reader.storageOk==false and bytes("BDC7C9ABC6ABBAC3B1A3B4E6CAA7B0DCA3ACB1BEB4CEC9E8D6C3BDF6D4DAC4DAB4E6D6D0B1A3C1F4")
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
  local hasInput=reader.dialog=="search" or reader.dialog=="channels" or reader.dialog=="copy" or reader.dialog=="medal" or reader.dialog=="status"
  if reader.dialog=="status" then hint=reader.statusHint or ""
  elseif reader.dialog=="search" or reader.dialog=="channels" then action("ReaderApply",bytes("D3A6D3C3"))
  elseif reader.dialog=="tools" then
    action("ReaderConversations",bytes("CBBDC1C4BBE1BBB0"))
    if reader.notice=="" and reader.storageOk~=false then
      hint=bytes(reader.locked and "B4B0BFDAD2D1CBF8B6A8A3ACB5E3CFC2B7BDA1B0BDE2CBF8B4B0BFDAA1B1BBD6B8B4D2C6B6AFD3EBCBF5B7C5A1A3" or "D7F3BCFCCDCFB6AFB6A5C0B8D2C6B6AFB4B0BFDAA3ACCDCFD3D2CFC2BDC7CBF5B7C5A1A3C7E5C6C1D6BBD2FEB2D8B5B1C7B0C9B8D1A1B5C4CFFBCFA2A1A3")
    end
    if reader.tight then
      for _,entry in ipairs(readingViews) do action(entry.button,bytes(entry.title)) end
      action("ReaderSearch",bytes("CBD1CBF7"));action("Settings",bytes("C9E8D6C3"))
    end
    action("ReaderChannels",(reader.filter=="custom" and "[+] " or "")..bytes("D7D4B6A8D2E5"))
    action("ReaderLock",reader.locked and bytes("BDE2CBF8B4B0BFDA") or bytes("CBF8B6A8B4B0BFDA"))
    action("ReaderSession",reader.currentOnly and bytes("BDF6B1BEB4CEBBE1BBB0") or bytes("C8ABB2BFBBE1BBB0"))
    action("ReaderHelp",bytes("B0EFD6FA"))
    if reader.query~="" or reader.peer or reader.filter=="custom" or reader.currentOnly then action("ReaderReset",bytes("CDCBB3F6C9B8D1A1")) end
  end
  local shortViewport=height*scale<360
  local gap=(shortViewport and 4 or 8)/scale
  local controlHeight=(shortViewport and 24 or 30)/scale
  local cols=reader.dialog=="tools" and (reader.tight and (shortViewport and 4 or 3) or 2) or 3
  local rows=math.ceil(#actions/cols)
  local closeInset=(shortViewport and 8 or 12)/scale
  local closeY=height-closeInset-controlHeight
  local inputHeight=hasInput and 38/scale or 0
  local reserved=inputHeight+(hasInput and gap or 0)+rows*(controlHeight+gap)+(hasInput and #actions>0 and 0 or controlHeight+gap)
  local hintTop=y+titleHeight+gap
  local hintLineHeight=(uiFont(12)+4)/scale
  local maxHintRows=math.max(1,math.floor((height-closeInset-hintTop-reserved)/hintLineHeight))
  local wrapped,hintRows=reader.wrapHint(hint,width-56,maxHintRows)
  if reader.dialog=="status" then
    hintRows=math.min(maxHintRows,math.max(3,hintRows))
    reader.statusHintWidth=width-56;reader.statusHintRows=hintRows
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
  -- Search/apply and close may share the bottom row.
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
    if availableHeight*layoutScale<=280 then
      -- Redundant section headings give way to five directly labelled rows.
      -- Keep real 24px targets and readable fonts instead of scaling the card
      -- below their minima or leaving the bottom actions outside the screen.
      g.minimal=true;g.top=38*px;g.titleY=40*px
      g.rowH=24*px;g.stride=26*px;g.rowY=g.titleY+g.titleH+2*px
      g.fontY=g.rowY;g.providerY=g.fontY+g.stride
      g.displayY=g.providerY+g.stride;g.themeY=g.displayY+g.stride
      g.bottomY=g.themeY+g.stride
      g.footerY=g.bottomY+g.stride+2*px
      g.bottom=g.footerY+g.footerH+5*px
    end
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
  -- All frame sizes share the same two-row navigation.
  reader.tight=reader.features.tightLayout==true
  reader.hudActive=settings.skin=="hud" and reader.tight and not settings.compact and not settingsOpen and not reader.dialog and actualWidth>=420
  reader.hudRowY=reader.hudActive and (actualWidth<640 and 32 or 20) or nil
  reader.railActive=settings.skin=="rail" and reader.tight and not settings.compact and not settingsOpen and not reader.dialog and actualWidth>=480
  reader.hudMidX=nil;reader.hudMidW=nil
  -- Narrow reading spends less height on navigation, never on smaller text.
  local readingFont=math.max(settings.fontSize,scaledFont(settings.fontSize))
  local textLineHeight=math.max(settings.fontSize,itemIcons.lineStep(readingFont,space)/layoutScale)
  local rowGap=math.max(5/layoutScale,26/layoutScale-textLineHeight)
  local rowHeight=textLineHeight+rowGap
  local composeStatus,composeStatusLines=composeTextLines(composeMessage(),width-56,uiTextSize(12))
  local contextFooter=reader.composeContext().." | "..bytes("B9D9B7BDCAD5BCFEC8CBD0E8BACBB6D4")
  if compose.contextNotice then contextFooter=compose.contextNotice.." | "..contextFooter end
  local composeFooter,composeFooterLines=composeTextLines(contextFooter.." | "..bytes("C7EBB0B4D3CECFB7C1C4CCECBFECBDDDBCFCA3A8CDA8B3A320456E746572A3A9B4F2BFAACAE4C8EBC0B8A3BBCCEEC8EBBAF3CAD6B6AFB7A2CBCD"),width-56,uiTextSize(12))
  local composeStatusHeight=math.max(20,composeStatusLines*(uiTextSize(12)+5))
  local composeFooterHeight=math.max(20,composeFooterLines*(uiTextSize(12)+5))
  local messageMenu=reader.dialog=="message"
  local dockVisible=(settings.showInput or compose.open) and not settings.compact and not settingsOpen and not reader.dialog
  local compactContext=compose.contextNotice or compose.state and composeStatus:match("^[^\n]+")
    or reader.replyContext and reader.composeContext() or nil
  local composeCardHeight=compose.open and 146+composeStatusHeight+composeFooterHeight or 82/layoutScale
  local reserveDock=dockVisible or messageMenu and settings.showInput and not settings.compact and not settingsOpen
  local composeReserve=reserveDock and composeCardHeight+12/layoutScale or 0
  local serviceText=providerControl.alert()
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
    if reader.tight then
      header.gap=4/scale;header.height=30/scale;header.actionY=4/scale
      header.unreadWidth=math.ceil(6.1*math.max(15,scaledFont(15))+8)/scale
      header.titleHeight=20/scale;header.statusY=36/scale;header.statusHeight=0
      header.brandReserve=0;header.extra=0;header.statusExtra=0;header.reserve=0
    end
  end
  header.reflow()
  local serviceReserve=header.reserve
  local menuVisible=settingsOpen and themeMenuOpen
  local settingsLayout=settingsGeometry(width,serviceReserve,availableHeight,menuVisible)
  local menuBottom=settingsLayout.menuBottom
  local barRowHeight=math.max(30,30/layoutScale)
  local filterReserve=settingsOpen and 0 or (reader.hudActive or reader.railActive) and 0 or reader.tight and 36/layoutScale or 2*barRowHeight+(compactStatus and 14 or 22)/layoutScale-2
  local contentY=settingsOpen and settingsLayout.contentY or reader.hudActive and (reader.hudRowY+32)/layoutScale or reader.railActive and 40/layoutScale or reader.tight and 46/layoutScale+barRowHeight or 60+serviceReserve+filterReserve
  local requestedHeight=customSize and number(settings.windowHeight,300,160*layoutScale,space.fullVirtualSizeY)/layoutScale
    or availableHeight
  local minimumHeight=contentY+2*textLineHeight+footerReserve+composeReserve
  if customSize and not settingsOpen and not reader.dialog and not compose.open then
    -- A saved reader size must fit its navigation before history overflows,
    -- otherwise incoming messages can grow the window after compact restore.
    minimumHeight=math.max(minimumHeight,contentY+2*scrollArrowSize+32/layoutScale+footerReserve)
  end
  if reader.dialog and reader.dialog~="message" then minimumHeight=math.max(minimumHeight,410+serviceReserve) end
  if menuVisible then minimumHeight=math.max(minimumHeight,menuBottom+12) end
  local expandedHeight=customSize and math.min(availableHeight,math.max(requestedHeight,minimumHeight)) or availableHeight
  local settingsOnly=reader.dialog~=nil and not messageMenu or settingsOpen and (reader.tight or expandedHeight<minimumHeight-2) or compose.open and expandedHeight<minimumHeight-2
  local pieces={}
  local actionWidth=math.max(24,24/layoutScale)
  -- Horizontal glyph advances use the rendered font in virtual design units.
  -- Pixel lineSpacing converts on Y only; using that taller step for X wasted
  -- another fraction of each row on lower device/interface scale ratios.
  -- Keep a small pixel margin at the right edge. All widths use the same
  -- font/coordinate conversion at every size; there is no narrow-only cutoff.
  local streamLeft=reader.railActive and 82/layoutScale or 12
  local columns=itemIcons.textColumns(width-streamLeft-42-actionWidth-6/layoutScale,readingFont/layoutScale)
  local rows=reader.rows and reader.rows() or data.rows or {}
  reader.mentionName=reader.avatarName()
  local generation=reader.signature({columns,readingFont,layoutScale,settings.showOriginal,settings.theme,settings.skin,settings.highlightEnabled,settings.highlightRevision,settings.highlightColor,reader.currentSession or "",reader.mentionName})
  if reader.layoutGeneration~=generation then reader.layoutCache={};reader.separatorCache={};reader.dividerPieces=nil;reader.layoutGeneration=generation end
  reader.layoutCache=reader.layoutCache or {}
  reader.separatorCache=reader.separatorCache or {}
  local retained,separators={},{}
  reader.retainedOriginal={}
  for index,row in ipairs(rows) do
    local source=reader.originalKey(row,index);reader.retainedOriginal[source]=reader.expandedOriginal[source]
  end
  reader.expandedOriginal=reader.retainedOriginal;reader.retainedOriginal=nil
  if reader.features.layoutCache then
    for index,row in ipairs(rows) do
      local id=rowId(row,index);retained[id]=reader.layoutCache[id];separators[id]=reader.separatorCache[id]
    end
  end
  reader.layoutCache=retained;reader.separatorCache=separators;separators={}
  local first,last,step=1,#rows,1
  local previousSession,sessionNumber=nil,0
  if data.rowOrder~="oldest-first" then first,last,step=#rows,1,-1 end
  local unreadBoundary=reader.unreadBoundary(rows,first,last,step)
  if settings.compact or settingsOnly or menuVisible then first,last,step=1,0,1 end
  local dividerInserted=false
  for index=first,last,step do
    local row=rows[index]
    local channel=tonumber(row.channel) or -1
    if include(channel) and reader.matches(row) and not cleared[rowId(row,index)] then
      if unreadBoundary and not dividerInserted and reader.originalKey(row,index)==unreadBoundary then
        dividerInserted=true
        -- The divider has no source or body. Reuse its single layout across
        -- scrolling and preview handoffs within the same font/width generation.
        local divider=reader.dividerPieces or entryPieces(bytes("A1AAD0C2CFFBCFA2A1AA"),"",columns,reader.unreadColor,"LogColorGold","",nil,nil,true)
        if reader.features.layoutCache then reader.dividerPieces=divider end
        for _,separator in ipairs(reader.clonePieces(divider)) do
          separator.unreadDivider=true;pieces[#pieces+1]=separator
        end
      end
      local session=bytes(row.session or "")
      if session~="" and session~=previousSession then
        sessionNumber=sessionNumber+1;previousSession=session
        local id=rowId(row,index);local signature=reader.signature({session,sessionNumber})
        local cached=reader.separatorCache[id]
        if not cached or cached.signature~=signature then
          cached={signature=signature,pieces=entryPieces(bytes("A1AAD3CECFB7BBE1BBB020")..tostring(sessionNumber)..bytes("A1AA"),"",columns,"0xFF989898","LogColorBlack","",nil,nil)}
        end
        if reader.features.layoutCache then separators[id]=cached end
        for _,separator in ipairs(reader.clonePieces(cached.pieces)) do pieces[#pieces+1]=separator end
      end
      local who=bytes(row.who or "")
      local timestamp=settings.showTimestamp and formatTimestamp(row.capturedAtMs) or ""
      local prefix=(timestamp~="" and ("["..timestamp.."] ") or "")
        ..(settings.showChannel and ("["..channelCaption(channel,row.nativeStyle,true).."] ") or "")
        ..(settings.showNickname and who~="" and (who..": ") or "")
      if row.kind=="whisper" then
        local shard=bytes(row.shard or "");local suffix=shard~="" and ("@"..shard) or ""
        prefix=(timestamp~="" and ("["..timestamp.."] ") or "")..(row.direction=="out" and (bytes("5BCED2202D3E20")..bytes(row.recipient or "")..suffix.."] ") or ("["..who..suffix..bytes("202D3E20CED25D20")))
      end
      if row.local_preview or row.translationState=="local_preview" then prefix=prefix..bytes("5BD4ADCEC4A1A4CDACB2BDD6D05D20") elseif row.translationState=="pending" then prefix=prefix..bytes("5BB4FDD2EB5D20") elseif row.translationState=="failed" then prefix=prefix..bytes("5BD2EBCEC4CAA7B0DC5D20") elseif row.translationState=="paused" then prefix=prefix..bytes("5BD2D1D4DDCDA35D20") elseif row.translationState=="dropped" then prefix=prefix..bytes("5BD2D1CCF8B9FD5D20") end

      local rawOriginal=bytes(row.orig or "")
      local translated=bytes(row.zh or "")
      local translatedObjects=row.translatedObjects
      -- Localized system/NPC and Chinese player rows use the original as
      -- their display body. Keep object links without echoing identical text.
      if translated=="" then translated=rawOriginal;translatedObjects=row.objects end
      if translated==rawOriginal and (translatedObjects==nil or translatedObjects=="") then translatedObjects=row.objects end
      local original=reader.originalShown(row,index) and rawOriginal~=translated and rawOriginal or ""
      local rowColor,rowStyle=channelColor(channel,row.nativeStyle,row.nativeClass)
      local noMention=reader.explicitSystemColor(row,channel)
      local id=rowId(row,index)
      local signature=reader.signature({translated,original,prefix,translatedObjects or "",row.objects or "",rowColor,rowStyle or "",row.session or "",row.translationState or "",row.sourceId or "",noMention})
      local cached=reader.layoutCache[id]
      if not cached or cached.signature~=signature then
        cached={signature=signature,preview=row.local_preview==true,pieces=entryPieces(translated,original,columns,rowColor,rowStyle,prefix,translatedObjects,row.objects,noMention)}
        if reader.features.layoutCache then reader.layoutCache[id]=cached end
      end
      local prefixBytes=#prefix
      for part,piece in ipairs(reader.clonePieces(cached.pieces)) do
        piece.readerId=id;piece.readerSource=reader.source(row,index);piece.readerPart=part;piece.readerRow=row
        piece.readerBody=(#piece.text>prefixBytes and piece.text:sub(prefixBytes+1):find("%S")~=nil) or piece.originalText:find("%S")~=nil
        prefixBytes=math.max(0,prefixBytes-#piece.text)
        pieces[#pieces+1]=piece
      end
    end
  end
  if not (settings.compact or settingsOnly or menuVisible) then reader.separatorCache=separators end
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
  local visibleStart=1
  if not settings.compact and not settingsOnly and not menuVisible then
    local budget=settingsOnly and DISPLAY_ROWS*rowHeight or math.max(rowHeight,(customSize and expandedHeight or availableHeight)-contentY-footerReserve-composeReserve)
    pageRows=math.min(DISPLAY_ROWS,math.max(1,#pieces))
    while pageRows>1 do
      local pages=math.max(1,math.ceil(#pieces/pageRows));local largest=0
      for segment=1,pages do largest=math.max(largest,segmentHeight((segment-1)*pageRows+1,pageRows)) end
      if largest<=budget then break end
      pageRows=pageRows-1
    end
    maxScrollOffset=math.max(0,#pieces-pageRows)
    scrollOffset=math.max(0,math.min(maxScrollOffset,scrollOffset or 0))
    totalPages=math.max(1,math.ceil(#pieces/pageRows))
    reader.restorePosition(pieces)
    if pageStart then
      page=math.max(1,math.min(totalPages,math.floor((pageStart-1)/pageRows)+1))
      visibleStart=math.max(1,math.min(#pieces,pageStart))
    else
      page=scrollOffset==0 and totalPages or math.max(1,math.min(totalPages,math.floor((maxScrollOffset-scrollOffset)/pageRows)+1))
      visibleStart=math.max(1,maxScrollOffset-scrollOffset+1)
    end
  end
  itemIcons.safeCall("expected",itemIcons.setExpected,pieces,visibleStart,pageRows,not settingsOnly and not menuVisible and not settings.compact)
  local displayedSources={}
  local visibleHeight=segmentHeight(visibleStart,pageRows)
  local height=reader.dialog and not messageMenu and math.min(410+serviceReserve,availableHeight) or customSize and expandedHeight or settingsOnly and math.min((compose.open and 60+composeReserve or (menuVisible and menuBottom+12-serviceReserve or 278))+serviceReserve,availableHeight)
    or contentY+math.max(rowHeight,visibleHeight)+footerReserve+composeReserve
  if messageMenu then height=math.min(availableHeight,math.max(height,240/layoutScale)) end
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
  if reader.dialog and not messageMenu then cardMinimumHeight=410+serviceReserve end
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
    -- Idle echoes only change the text. Reserve all five digits up front.
    local caption=reader.compactTitle(#reader.availableUnread(),true)
    width=math.min(availableWidth,reader.captionWidth(caption,uiFont(16),260)+100)
    actualWidth=width;height=40
  end
  local actualHeight=math.floor(height*layoutScale+0.5)
  local composeY=height-composeCardHeight-6/layoutScale
  local readerBottom=reserveDock and composeY-6/layoutScale or height
  reader.messageSheetTop=nil;reader.messageSheetBottom=nil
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
    if suffix=="SettingsPanel" then
      local map={gilded="SkinGildedCard",hud="SkinHudCard",obsidian="SkinObsidianCard",rail="SkinObsidianCard"}
      for _,name in ipairs({"SkinGildedCard","SkinHudCard","SkinObsidianCard"}) do
        local p=child(name)
        if p then place(p,x,y,w,h);p:Show(visible and map[settings.skin]==name) end
      end
    elseif suffix=="ComposePanel" then
      local map={gilded="SkinGildedComposeCard",hud="SkinHudComposeCard",obsidian="SkinObsidianComposeCard",rail="SkinObsidianComposeCard"}
      for _,name in ipairs({"SkinGildedComposeCard","SkinHudComposeCard","SkinObsidianComposeCard"}) do
        local p=child(name)
        if p then place(p,x,y,w,h);p:Show(visible and map[settings.skin]==name) end
      end
    elseif suffix=="ComposeInputPanel" then
      for _,pair in ipairs({{"gilded","SkinGildedInputCard"},{"hud","SkinHudInputCard"}}) do
        local p=child(pair[2])
        if p then place(p,x,y,w,h);p:Show(visible and settings.skin==pair[1]) end
      end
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
  if not settings.compact then label("Title",titleText,16,titleColor) end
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
  updateStatus(true)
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
  -- Keep one editor ready even in display mode so an explicit reply can
  -- exchange drafts before opening it. Hiding only releases keyboard focus.
  local input=child("ComposeInput")
  if input then
    if not dockVisible then
      local ok,visible=pcall(input.IsVisibleEx,input)
      if ok and visible then pcall(input.SetFocus,input,false) end
    end
    if not composeInputReady then
      reader.writingDraft=true
      local expected=not reader.clearingConversationInput and type(memory.text)=="string" and memory.text or ""
      local ok,result=pcall(function() input:SetText(ws(expected)) end)
      composeInputReady=ok and result~=false and readComposeInput()==expected
      if composeInputReady and reader.clearingConversationInput then
        reader.clearingConversationInput=nil;compose.contextNotice=nil;compose.state=nil;memory.text=""
      end
      reader.writingDraft=false
    end
  end
  themedPanels("ComposePanel",8,composeY,width-16,composeCardHeight,dockVisible)
  themedPanels("ComposeInputPanel",28,composeY+42,width-56,36,dockVisible)
  for _,name in ipairs({"ComposeTitle","ComposeState","ComposeFooter","ComposeInput"}) do
    local w=child(name);if w then w:Show(dockVisible) end
  end
  for _,name in ipairs({"ComposeRu","ComposeEn","ComposeTranslate","ComposeCancel"}) do button(name,nil,dockVisible) end
  button("ReaderDraft",nil,false);button("ComposeContext",nil,false)
  if dockVisible then
    label("ComposeTitle",bytes("D6D0CEC4B7A2D1D4"),17,colors.accent);place(child("ComposeTitle"),28,composeY+8,width-324,math.max(26,24/layoutScale))
    place(child("ComposeRu"),width-274,composeY+6,116,30);place(child("ComposeEn"),width-150,composeY+6,122,30)
    button("ComposeRu",(compose.language=="ru" and "[x] " or "")..bytes("B6EDD3EF"),true)
    button("ComposeEn",(compose.language=="en" and "[x] " or "")..bytes("D3A2D3EF"),true)
    if input then
      place(input,28,composeY+42,width-56,36)
      pcall(function() input:SetTextAttributes(false,ws(""),{[ws("fontsize")]=tostring(scaledFont(20)),[ws("fontname")]="AllodsSystem",[ws("color")]=colors.text or "0xFFF4F0E7"}) end)
      pcall(function() input:Enable(composeInputReady and not compose.pendingId);input:Show(composeInputReady) end)
    end
    for _,name in ipairs({"ComposeRu","ComposeEn","ComposeTranslate"}) do local w=child(name);if w then pcall(function() w:Enable(composeInputReady and not compose.pendingId) end) end end
    place(child("ComposeTranslate"),28,composeY+88,178,32)
    button("ComposeTranslate",bytes(compose.pendingId and (compose.state=="ready" and "B5C8B4FDCCEEC8EB" or "B7ADD2EBB4A6C0EDD6D0") or "B7ADD2EBB2A2CCEEC8EB"),true)
    place(child("ComposeCancel"),214,composeY+88,124,32);button("ComposeCancel",bytes("C8A1CFFBB5C8B4FD"),compose.pendingId~=nil)
    local preview=compose.previewText and compose.previewText() or ""
    place(child("ReaderDraft"),width-28-116,composeY+88,116,32);button("ReaderDraft",bytes("B2E9BFB4D2EBCEC4"),preview~="")
    label("ComposeState",composeStatus,12,(compose.state=="failed" or compose.state=="invalid" or compose.state=="timeout") and "0xFFFFB45C" or colors.muted)
    place(child("ComposeState"),28,composeY+128,width-56,composeStatusHeight)
    label("ComposeFooter",composeFooter,12,colors.muted)
    place(child("ComposeFooter"),28,composeY+136+composeStatusHeight,width-56,composeFooterHeight)
    if not compose.open then
      -- Keep the native editor mounted; only explanation/preview expands.
      local px=1/layoutScale;local left=16*px;local right=width-16*px
      local sendWidth=132*px;local editWidth=right-left-sendWidth-6*px
      place(child("ComposeInput"),left,composeY+6*px,editWidth,34*px)
      themedPanels("ComposeInputPanel",left,composeY+6*px,editWidth,34*px,true)
      place(child("ComposeTranslate"),right-sendWidth,composeY+6*px,sendWidth,34*px)
      -- A ready translation is still pending until the official field is free.
      -- Keep the preview, cancellation and peer identity separately reachable.
      local langW=math.min(52,42+math.max(0,actualWidth-420)/8)*px
      local actionW=math.min(104,78+math.max(0,actualWidth-420)/6)*px
      local actionX=left+2*(langW+4*px);local controlY=composeY+46*px
      place(child("ComposeRu"),left,controlY,langW,28*px)
      place(child("ComposeEn"),left+langW+4*px,controlY,langW,28*px)
      button("ComposeRu",(compose.language=="ru" and "* " or "")..bytes("B6ED"),true)
      button("ComposeEn",(compose.language=="en" and "* " or "")..bytes("D3A2"),true)
      place(child("ComposeCancel"),actionX,controlY,actionW,28*px)
      place(child("ReaderDraft"),actionX+actionW+4*px,controlY,actionW,28*px)
      button("ComposeCancel",bytes("C8A1CFFBB5C8B4FD"),compose.pendingId~=nil)
      button("ReaderDraft",bytes("B2E9BFB4D2EBCEC4"),preview~="")
      child("ComposeState"):Show(false)
      local peerX=actionX+(compose.pendingId and 2*(actionW+4*px) or 0)
      local peerW=right-peerX-(resizeAvailable and math.max(18*px,18) or 0)
      place(child("ComposeContext"),peerX,controlY,peerW,28*px)
      button("ComposeContext",reader.fitCaption(reader.composeContext(),peerW*layoutScale,math.max(15,scaledFont(17))),true)
      child("ComposeTitle"):Show(false);child("ComposeFooter"):Show(false)
    end
  end
  local settingButtons={"FontDown","FontUp","FontNormal","FontLarge","FontHuge","ShowInput","Original","Nickname","Timestamp","Channel","ThemeSelect","SkinSelect","Routine","Restore","Refresh","ReaderOpacity","ProviderNext"}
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
    choice("ShowInput",bytes("CFD4CABECAE4C8EBBFF2"),settings.showInput,width-28-160*px,fontY,160*px,g.rowH)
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
    local selectedSkin=themeOrder.skins[1]
    for _,skin in ipairs(themeOrder.skins) do if skin.key==settings.skin then selectedSkin=skin;break end end
    local themeCaption=bytes(selectedTheme.title).."  "..bytes(themeMenuOpen and "A1F8" or "A88B")
    local skinCaption=bytes("C6A4B7F43A20")..bytes(selectedSkin.title)
    settingLabel("ThemeLabel",bytes("C5E4C9ABD6F7CCE2"),28,g.themeTitleY,width-56,18*px,12,colors.accent)
    local themeThird=(width-56-2*g.gap)/3
    choice("ThemeSelect",themeCaption,false,28,g.themeY,themeThird,g.rowH)
    choice("SkinSelect",skinCaption,false,28+themeThird+g.gap,g.themeY,themeThird,g.rowH)
    choice("ReaderOpacity",bytes("B1B3BEB0")..math.floor(reader.opacity*100+0.5).."%",false,28+2*(themeThird+g.gap),g.themeY,themeThird,g.rowH)
    local bottomWidth=(width-56-2*g.gap)/4
    choice("Routine",bytes("D7DBBACFCFD4CABEC8D5B3A3"),settings.showRoutine,28,g.bottomY,2*bottomWidth+g.gap,g.rowH)
    choice("Restore",bytes("BBD6B8B4C4ACC8CF"),false,28+2*bottomWidth+2*g.gap,g.bottomY,bottomWidth,g.rowH)
    choice("Refresh",bytes("CBA2D0C2D2EBCEC4"),false,28+3*bottomWidth+3*g.gap,g.bottomY,bottomWidth,g.rowH)
    settingLabel("SettingsFooter",g.footer,28,g.footerY,width-56,g.footerH,11,reader.storageOk==false and "0xFFFFCF89" or colors.muted)
    if g.minimal then child("DisplayLabel"):Show(false);child("ThemeLabel"):Show(false) end
    if menuVisible then
      for _,name in ipairs({"FontLabel","FontValue","FontDown","FontUp","ShowInput","ProviderNext","Original","Nickname","Timestamp","Channel","SkinSelect","ReaderOpacity","Routine","Restore","Refresh","SettingsHint","DisplayLabel","ThemeLabel","SettingsFooter"}) do child(name):Show(false) end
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
    reader.trackPreviewLine(i,not settingsOnly and not menuVisible and not settings.compact and piece or nil)
    local pieceHeight=piece and (textLineHeight*(piece.lines or 1)+rowGap) or rowHeight
    place(child("Line"..i),streamLeft,lineY,width-streamLeft-42-actionWidth,pieceHeight-2)
    local rule=child("MessageRule"..i)
    if rule then
      place(rule,streamLeft+10,lineY+pieceHeight-1,width-streamLeft-54-actionWidth,1.5)
      local nextPiece=pieces[visibleStart+i]
      rule:Show(piece~=nil and piece.readerId~=nil and nextPiece~=nil and nextPiece.readerId~=nil
        and piece.readerId~=nextPiece.readerId
        and not settingsOnly and not menuVisible and not settings.compact)
    end
    local actionName="ReaderRow"..i;local showAction=piece and piece.readerRow and (piece.readerPart or 1)==1 and not settingsOnly and not menuVisible and not messageMenu
    reader.slots[i]=showAction and piece.readerRow or nil
    place(child(actionName),width-36-actionWidth,lineY,actionWidth,math.max(24/layoutScale,math.min(28,pieceHeight-2)));button(actionName,"...",showAction)
    lineY=lineY+pieceHeight
    if piece and not settingsOnly and not menuVisible and not settings.compact then
      local w=child("Line"..i)
      local ok=pcall(chatLine,"Line"..i,piece,readingFont/layoutScale)
      local shown=false;if ok and w then local valid,value=pcall(function() return w:IsVisibleEx() end);shown=valid and value==true end
      if shown and piece.readerBody and piece.readerSource and lineY-pieceHeight>=contentY and lineY<=readerBottom-footerReserve+1/layoutScale and not messageMenu then displayedSources[piece.readerSource]=true end
      if not ok and w then w:Show(false) end
    else local w=child("Line"..i);if w then w:Show(false) end end
  end
  if not settings.compact and not settingsOnly and not menuVisible and not messageMenu then reader.position(pieces,visibleStart,pageRows,displayedSources) end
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
  if resizeAvailable and not dockVisible then footerRight=width-gripSize-4-math.max(10,10/layoutScale) end
  local barTop=contentY+scrollArrowSize+2/layoutScale
  local barBottom=readerBottom-footerReserve-scrollArrowSize-4/layoutScale
  -- Keep the 24-unit native button inside its track, even when hidden.
  local barHeight=math.max(26/layoutScale,barBottom-barTop)
  place(child("ScrollBar"),width-30,barTop,18,barHeight)
  local scrollBar=child("ScrollBar");if scrollBar then scrollBar:Show(hasScroll) end
  place(child("ScrollTop"),width-32,contentY,22,scrollArrowSize);button("ScrollTop","^",hasScroll)
  place(child("ScrollBottom"),width-32,readerBottom-footerReserve-scrollArrowSize-2/layoutScale,22,scrollArrowSize);button("ScrollBottom","v",hasScroll)
  local pageText=filterName()..(hasScroll and ("  |  "..tostring(visibleStart).."/"..tostring(#pieces)) or "")
  local footerY=readerBottom-footerReserve+4/layoutScale
  local footerHeight=footerReserve-8/layoutScale
  label("Page",pageText,12,colors.muted)
  if showReaderFooter and dockVisible and not compose.open and compactContext then
    -- Share the existing page row. A new status must never change the number
    -- of reading rows or resize the player's window when details collapse.
    local pageWidth=(hasScroll and (5+#tostring(visibleStart)+#tostring(#pieces)) or 4)*uiTextSize(12)
    local statusX=streamLeft+pageWidth+6/layoutScale
    label("ComposeFooter",reader.fitCaption(compactContext,(footerRight-statusX)*layoutScale,uiFont(12)),12,"0xFFFFD391")
    place(child("ComposeFooter"),statusX,footerY,footerRight-statusX,footerHeight)
    footerRight=streamLeft+pageWidth
  end
  place(child("Page"),streamLeft,footerY,footerRight-streamLeft,footerHeight)
  child("Page"):Show(showReaderFooter)
  scrollVisible=hasScroll
  if not settings.compact then syncScrollBar(visibleStart-1) end
  themedPanels("ResizePanel",width-gripSize-4,height-gripSize-4,gripSize,gripSize,resizeAvailable)
  place(child("ResizeHandle"),width-gripSize-4,height-gripSize-4,gripSize,gripSize)
  local grip=child("ResizeHandle");if grip then grip:Show(resizeAvailable) end
  label("ResizeGrip","//",18,colors.accent)
  place(child("ResizeGrip"),width-gripSize+1,height-gripSize-3,gripSize-6,gripSize-2)
  local gripText=child("ResizeGrip");if gripText then gripText:Show(resizeAvailable) end
  if reader.tight and not settings.compact then
    for _,name in ipairs({"Title","BrandGlyph","BrandSubtitle","Status","Status2","Status3","Status4","Status5","Status6","Status7","Status8","ServiceAlert","Settings","ViewPlayers","ViewSystem","ViewNpc","ViewCombat","ActiveViewTab"}) do local w=child(name);if w then w:Show(false) end end
    themedPanels("HeaderPanel",8/layoutScale,2/layoutScale,width-16/layoutScale,(reader.hudActive and reader.hudRowY+28 or 34)/layoutScale,true)
    themedPanels("BrandPanel",0,0,1,1,false)
    themedPanels("FilterPanel",8/layoutScale,38/layoutScale,width-16/layoutScale,36/layoutScale,not settingsOpen and not reader.dialog and not reader.hudActive and not reader.railActive)
    reader.drawHeader(actualWidth,header)
  else button("ReaderStatus",nil,false) end
  local function showSkin(name,x,y,w,h,visible)
    local panel=child(name)
    if panel then place(panel,x,y,w,h);panel:Show(visible==true) end
  end
  local railH=math.max(120/layoutScale,readerBottom-44/layoutScale)
  showSkin("SkinGildedPanel",0,0,width,height,settings.skin=="gilded" and not settings.compact)
  showSkin("SkinHudPanel",0,0,width,height,settings.skin=="hud" and not settings.compact)
  showSkin("SkinObsidianBar",8/layoutScale,38/layoutScale,width-16/layoutScale,34/layoutScale,settings.skin=="obsidian" and reader.tight and not settings.compact and not settingsOpen and not reader.dialog)
  showSkin("SkinGildedBar",8/layoutScale,2/layoutScale,width-16/layoutScale,34/layoutScale,settings.skin=="gilded" and reader.tight and not settings.compact)
  showSkin("SkinRailBar",6/layoutScale,38/layoutScale,68/layoutScale,railH,reader.railActive)
  showSkin("SkinDividerH",10/layoutScale,reader.hudActive and (reader.hudRowY+30)/layoutScale or reader.railActive and 36/layoutScale or 37/layoutScale,width-20/layoutScale,1/layoutScale,reader.tight and not settings.compact and not settingsOpen and not reader.dialog)
  showSkin("SkinDividerV",76/layoutScale,38/layoutScale,1/layoutScale,railH,reader.railActive)
  reader.draw(width,height,serviceReserve,contentY,themedPanels,colors)
  mainForm:Show(true)
  if settings.compact then
    -- Some game widgets draw beyond a shortened parent frame. Keep only the
    -- title, drag area and restore button visible in compact mode.
    local hidden={"Status","Status2","Status3","Status4","Status5","Status6","Status7","Status8","BrandGlyph","BrandSubtitle","ServiceAlert","Compose","Clear","Settings","Page","SettingsTitle","SettingsHint",
      "FontLabel","FontValue","DisplayLabel","ThemeLabel","SettingsFooter","ComposeTitle","ComposeState",
      "ComposeFooter","ComposeInput","ComposeRu","ComposeEn","ComposeTranslate","ComposeCancel","ComposeContext",
      "ReaderTitle","ReaderHint","ReaderInput","ReaderApply","ReaderClose","ReaderUnread","ReaderWhisper",
      "ReaderAllChannels","ReaderParty","ReaderGuild","ReaderChannels","ReaderSearch","ReaderTools","ReaderLock","ReaderSession",
      "ViewAll","ViewPlayers","ViewSystem","ViewNpc","ViewCombat","ActiveViewTab","ActiveChannelTab",
      "ReaderCopyOriginal","ReaderCopyTranslation","ReaderCopyBoth","ReaderCopyName","ReaderOriginal","ReaderReply","ReaderPeer","ReaderFriend",
      "ReaderIgnore","ReaderInvite","ScrollTop","ScrollBottom","ScrollBar",
      "ResizeHandle","ResizeGrip","FontDown","FontUp","ShowInput","ProviderNext","Original","Nickname","Timestamp","Channel",
      "ReaderOpacity","Routine","Restore","Refresh","ThemeSelect","SkinSelect","ThemeNative","ThemeWarm","ThemeIce",
      "ThemeForest","ThemeViolet","ThemeWine","ThemeGraphite"}
    for _,name in ipairs(hidden) do local w=child(name);if w then w:Show(false) end end
    for _,name in ipairs(themeOrder.skinPanels) do local w=child(name);if w then w:Show(false) end end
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
-- Only this formless companion is reloaded. The main form, capture VM,
-- reader controls and native textures retain their original owners.
local feed={name="UserAddon/LB_Allods_ChatBridgeFeed",event="SCRIPT_LB_CHATBRIDGE_DATA",stage=nil}
feed.quickConfirm=data.capture==true and data.gameHeartbeatAtMs~=nil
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
  for _,key in ipairs({"rows","rowOrder","capture","assistantConnected","gameClockConfirmed","provider",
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
    render();reader.previewDirty=nil;feed.renderPending=false
  else updateStatus() end
end
function feed.apply(snapshot)
  local rowsChanged=not feed.equal(data.rows,snapshot.rows) or not feed.equal(data.rowOrder,snapshot.rowOrder)
  local repaint=feed.renderPending or feed.visualChanged(snapshot)
  -- Preserve the current in-memory message/part anchor across live appends,
  -- translation replacements and trimming, even if preference saves fail.
  if rowsChanged then reader.restore=true end
  -- Finish undecided captures under their old privacy flag and publisher.
  -- A helper replacement must not relabel messages observed by the old one.
  local restarted=(data.capture==true)~=(snapshot.capture==true) or data.publicationSession~=snapshot.publicationSession
  feed.quickConfirm=snapshot.capture==true and snapshot.assistantConnected==false
    and snapshot.gameHeartbeatAtMs~=nil and (restarted or data.assistantConnected==true)
  -- The first echo cannot be in a file read before this probe reaches the
  -- helper. Give it one normal short interval after the handshake commits.
  if feed.quickConfirm then refreshElapsed=0 end
  if restarted then
    local flush=rawget(_G,"CBReturnFlushCapture")
    if type(flush)=="function" then feed.safeTick("CAPTURE_BOUNDARY",flush) end
  end
  -- Capture and display close over this exact table; never replace it.
  for key in pairs(data) do data[key]=nil end
  for key,value in pairs(snapshot) do data[key]=value end
  -- Acknowledge delivery even when nobody is chatting. Waiting for the next
  -- periodic heartbeat can exceed the lease on a slow, multi-part import.
  local report=rawget(_G,"CBReturnReportSession")
  if type(report)=="function" then feed.safeTick("SESSION",report) end
  refreshSeconds=math.floor(number(data.refreshSeconds,3,2,60))
  MAX_CLEARED_IDS=math.max(160,math.min(640,(tonumber(data.historyLimit) or 80)*2))
  if feed.remoteSettings() then repaint=true end
  providerControl.anchorStatus()
  reader.receiveHeartbeat(restarted)
  -- A new helper or a lost receipt needs a fresh probe as soon as its
  -- snapshot commits, independently of the next five-second timer boundary.
  if data.capture==true and (restarted or data.assistantConnected==false) then reader.heartbeat() end
  if providerControl.sync() then repaint=true end
  if reader.syncClipboard() then repaint=true end
  if compose.sync() then repaint=true end
  if reader.updateSession() then itemIcons.safeCall("reset",itemIcons.reset,reader.currentSession);repaint=true end
  if reader.commitPreview(rowsChanged and not restarted and data.capture==true) then repaint=true end
  applyDraft()
  if repaint then feed.renderPending=true end
  -- A resize/tooltip may defer painting, never the heartbeat, capture flag,
  -- provider/clipboard receipt or newest complete snapshot behind it.
  feed.safeTick("PAINT",feed.paint)
end
-- One retired identity per helper restart, not per heartbeat or chat line.
-- Never let a delayed packet reactivate a helper already replaced in this VM.
feed.retired={}
function feed.ordered(meta)
  return type(meta.publicationSession)=="string" and #meta.publicationSession==32
    and not meta.publicationSession:find("[^0-9a-f]") and safeInteger(meta.publicationSequence,1)
end
function feed.canStart(meta)
  local stage=feed.stage and feed.stage.meta
  local s,n=meta.publicationSession,meta.publicationSequence
  if s==nil and n==nil then
    -- Legacy publishers have no comparable sequence. Only before an ordered
    -- writer is seen may they use the historical wall-clock fallback.
    if feed.ordered(data) or stage and feed.ordered(stage) then return false end
    local latest=data.publishedAtMs
    if stage and safeInteger(stage.publishedAtMs,1) then latest=math.max(tonumber(latest) or 0,stage.publishedAtMs) end
    return not safeInteger(latest,1) or safeInteger(meta.publishedAtMs,1) and meta.publishedAtMs>=latest
  end
  if not feed.ordered(meta) or feed.retired[s] then return false end
  if feed.ordered(data) and s==data.publicationSession and
    (n<data.publicationSequence or n==data.publicationSequence and meta.revision~=data.revision) then return false end
  if stage and feed.ordered(stage) then
    if s==stage.publicationSession then
      if n<stage.publicationSequence or n==stage.publicationSequence and meta.revision~=stage.revision then return false end
    elseif s==data.publicationSession then return false -- a replacement helper is already staging
    elseif stage.publicationSession~=data.publicationSession then feed.retired[stage.publicationSession]=true end
  end
  return true
end
function feed.received(event)
  if type(event)~="table" or event.protocol~=1 or event.source~=feed.name
    or event.target~="UserAddon/LB_Allods_ChatBridge" or not feed.validRevision(event.revision) then return end
  if event.phase~="begin" then
    local stage=feed.stage
    if not stage or event.revision~=stage.revision or event.publicationSession~=stage.meta.publicationSession
      or event.publicationSequence~=stage.meta.publicationSequence then return end
  end
  local budget={keys=0,strings=0}
  local ok,message=pcall(feed.copy,event,1,budget,{})
  if not ok then
    if event.phase~="begin" then feed.stage=nil end
    return
  end
  if message.phase=="begin" then
    local meta=message.meta
    local minimumParts=type(message.rowCount)=="number" and math.ceil(message.rowCount/16) or 0
    if type(meta)~="table" or meta.rows~=nil or meta.revision~=message.revision
      or not feed.integer(message.rowCount,0,640) or not feed.integer(message.parts,minimumParts,message.rowCount) then return end
    if meta.publicationSession~=message.publicationSession or meta.publicationSequence~=message.publicationSequence
      or not feed.canStart(meta) then return end
    if not feed.stage or feed.stage.revision~=message.revision then providerControl.reloadElapsed=0 end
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
    local remaining=stage.count-stage.nextRow+1
    local found=0
    for index,row in pairs(rows) do
      if not feed.integer(index,1,16) or type(row)~="table" then feed.stage=nil;return end
      for key,value in pairs(row) do
        if type(key)~="string" or (type(value)~="string" and type(value)~="number" and type(value)~="boolean")
          or type(value)=="string" and #value>16000 then feed.stage=nil;return end
      end
      found=found+1
    end
    local count=found
    if count<1 or count>math.min(16,remaining) then feed.stage=nil;return end
    for index=1,count do if type(rows[index])~="table" then feed.stage=nil;return end end
    stage.strings=stage.strings+budget.strings
    if stage.strings>260000 then feed.stage=nil;return end
    for index=1,count do stage.rows[stage.nextRow]=rows[index];stage.nextRow=stage.nextRow+1 end
    stage.receivedParts=stage.receivedParts+1
    providerControl.reloadElapsed=0
  elseif message.phase=="commit" then
    if message.rowCount~=stage.count or message.parts~=stage.parts or stage.receivedParts~=stage.parts
      or stage.nextRow~=stage.count+1 then feed.stage=nil;return end
    feed.stage=nil;stage.meta.rows=stage.rows;feed.retryAt=nil;feed.waitingState=false
    busy=false;providerControl.reloadElapsed=0;providerControl.reloadAttempts=0
    -- refresh() started the poll clock. Keep the time spent transferring
    -- parts, including when the same publication is delivered twice.
    providerControl.refreshRetryPending=false
    if feed.ordered(data) then
      if data.publicationSession~=stage.meta.publicationSession then feed.retired[data.publicationSession]=true
      elseif data.publicationSequence==stage.meta.publicationSequence then
        feed.idle=data.capture==false and data.assistantConnected==false
        return
      end
    end
    feed.idle=false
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
  feed.idle=false;feed.quickConfirm=false
  if manual then providerControl.reloadAttempts=0;feed.retryAt=nil end
  providerControl.refreshRetryPending=false;providerControl.reloadElapsed=0;refreshElapsed=0
  itemIcons.safeCall("persist",itemIcons.persist)
  -- Only the formless feed is being reloaded. The capture VM keeps its own
  -- half-second plain/rich pairing window; its timer drains expired entries.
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
  -- A login can change between the last timer tick and this button click.
  -- Retire the old editor before logging any of its text to the helper.
  if reader.updateSession() then render();return end
  if not composeInputReady or reader.clearingConversationInput then compose.state="unavailable";render();return end
  if not reader.saveConversationDraft() then compose.state="invalid";render();return end
  local text=readComposeInput()
  if not text then compose.state="unavailable";render();return end
  memory.text=text
  if not data.capture then compose.state="inactive";render();return end
  if not compose.connectionReady() then compose.state="unconfirmed";render();return end
  if not validComposeInput(text) then compose.state="invalid";render();return end
  local revision=data.revision
  if type(revision)~="string" or #revision<1 or #revision>80 or not revision:match("^[%w_-]+$") then compose.state="inactive";render();return end
  compose.elapsed=0
  local id=reserveComposeId()
  if not id then compose.state="savefailed";render();return end
  local hex=(text:gsub(".",function(value) return string.format("%02X",value:byte()) end))
  local ok,result=pcall(function() return common.LogInfo("common","CBRETURN|COMPOSE|"..id.."|"..compose.language.."|"..revision.."|"..hex) end)
  ok=ok and result~=false
  compose.state=ok and "queued" or "failed";compose.elapsed=0;compose.waitingReason=nil
  if not ok then compose.finish("failed");saveCompose() end
  local input=child("ComposeInput");if input then pcall(function() input:SetFocus(false) end) end
  render()
end
local function cancelCompose()
  if not compose.pendingId then return end
  local id=compose.pendingId
  compose.finish("cancelled")
  saveCompose()
  local revision=data.revision
  if type(revision)=="string" and #revision>=1 and #revision<=80 and revision:match("^[%w_-]+$") then log("COMPOSE_CANCEL|"..id.."|"..revision) end
  render()
end
local function composeChanged()
  if reader.writingDraft or not composeInputReady or reader.clearingConversationInput then return end
  local value=readComposeInput()
  if value then
    if value~=(memory.text or "") and not compose.pendingId and compose.state then
      compose.state=nil;compose.repaint=true
    end
    memory.text=value
    reader.saveConversationDraft()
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
  reader.selectRow(nil);reader.dialog=nil;reader.query="";reader.inputReady=false
  if not reader.conversationPeer then reader.peer=nil end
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
    reader.selectRow(nil);reader.dialog=nil;reader.statusReturn=nil
    if compose.open then composeChanged() end
    compose.open=not compose.open;settingsOpen=false;themeMenuOpen=false;saveCompose();render();return
  end
  if name=="ComposeTranslate" then submitCompose();return end
  if name=="ComposeCancel" then cancelCompose();return end
  if name=="ComposeRu" or name=="ComposeEn" then
    if not compose.pendingId then compose.language=name=="ComposeEn" and "en" or "ru";reader.saveConversationDraft();compose.state=nil;saveCompose();render() end
    return
  end
  if readingButtons[name] then
    if not reader.leaveConversation() then return end
    reader.selectRow(nil);settings.view=readingButtons[name];reader.dialog=nil;reader.filter="all";reader.peer=nil;reader.query="";reader.returnView=nil;reader.statusReturn=nil;reader.restore=true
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
    local requestId=reserveComposeId(true)
    if not requestId then providerControl.clear("failed");render();return end
    providerControl.closePanels()
    settings.providerCycleCursor=requested;settings.providerRequested=requested;settings.providerRequestRevision=revision;settings.providerRequestId=requestId;settings.providerNotice=nil;settings.providerNoticeContext=nil
    settings.providerRequestElapsed=0;settings.providerRequestStartedAtMs=statusWallMs()
    providerControl.request={provider=requested,revision=revision,id=requestId,elapsed=0,startedAtMs=settings.providerRequestStartedAtMs};saveSettings()
    if not sendProviderRequest(providerControl.request) then providerControl.clear("failed") end
    render();return
  end
  if name=="Settings" then composeChanged();reader.selectRow(nil);reader.dialog=nil;reader.statusReturn=nil;settingsOpen=not settingsOpen;themeMenuOpen=false;compose.open=false;saveCompose();render();return end
  if name=="ThemeSelect" then
    if settingsOpen then themeMenuOpen=not themeMenuOpen;render() end
    return
  end
  if name=="SkinSelect" then
    if not settingsOpen then return end
    local currentIndex=1
    for i,skin in ipairs(themeOrder.skins) do if skin.key==settings.skin then currentIndex=i;break end end
    settings.skin=themeOrder.skins[(currentIndex%#themeOrder.skins)+1].key
    themeMenuOpen=false;saveSettings();render();return
  end
  if themeButtons[name] then
    if not settingsOpen or not themeMenuOpen then return end
    settings.theme=themeButtons[name];themeMenuOpen=false;saveSettings();render();return
  end
  themeMenuOpen=false
  if name=="Refresh" then refresh(true);return end
  if name=="Clear" then
    reader.selectRow(nil);reader.dialog=nil
    for index,row in ipairs(reader.rows and reader.rows() or data.rows or {}) do
      if include(tonumber(row.channel) or -1) and reader.matches(row) then
        local id=rowId(row,index)
        if not (reader.hidePreview and reader.hidePreview(row)) and not cleared[id] then settings.clearedIds[#settings.clearedIds+1]=id;cleared[id]=true end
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
  elseif name=="ShowInput" then settings.showInput=not settings.showInput
  elseif name=="Original" then settings.showOriginal=not settings.showOriginal
  elseif name=="Nickname" then settings.showNickname=not settings.showNickname
  elseif name=="Timestamp" then settings.showTimestamp=not settings.showTimestamp
  elseif name=="Channel" then settings.showChannel=not settings.showChannel
  elseif name=="Routine" then settings.showRoutine=not settings.showRoutine;pageStart=nil;scrollOffset=0
  elseif name=="Restore" then
    if not reader.leaveConversation() then return end
    settings.fontSize=22;settings.showOriginal=true;settings.showNickname=true;settings.showTimestamp=false;settings.showChannel=true;settings.showInput=false;settings.theme="graphite";settings.skin="obsidian";settings.view="all";settings.showRoutine=false;reader.filter="all";reader.peer=nil;reader.query="";reader.save()
    settings.windowWidth=nil;settings.windowHeight=nil;settings.partX=0.02;settings.partY=0.12
  else return end
  if name=="Restore" then actionFeedback="Restore";actionFeedbackUntil=ticks+2 end
  page=nil;saveSettings();render()
end
local function dragPick(p)
  if not p or drag or reader.locked then return end
  local resizing=resizeId~=nil and p.srcId==resizeId
  if not resizing and (not dragId or p.srcId~=dragId) then return end
  -- Both resizing and moving work with direct left-click drag (disabled when locked).
  local handle=child(resizing and "ResizeHandle" or "DragHandle")
  local ok,placement=pcall(function() return mainForm:GetPlacementPlain() end)
  if not ok or not placement then return end
  drag={kind=resizing and "resize" or "move",id=p.srcId,handle=handle,
    x=tonumber(p.posX) or 0,y=tonumber(p.posY) or 0,placement=placement,screen=screen(),
    windowWidth=settings.windowWidth,windowHeight=settings.windowHeight,tight=reader.tight,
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
    -- Record every size for drop, but bound live layout work during a burst.
    if drag.lastWidth==settings.windowWidth and drag.lastHeight==settings.windowHeight then return end
    local now=statusWallMs()
    if now and drag.lastPaint and now>=drag.lastPaint and now-drag.lastPaint<100 then return end
    drag.lastWidth,drag.lastHeight,drag.lastPaint=settings.windowWidth,settings.windowHeight,now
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
  settings.windowWidth=cancelled.windowWidth;settings.windowHeight=cancelled.windowHeight;reader.tight=cancelled.tight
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
function feed.advance(event)
  -- Loading screens can suspend the timer. Account for the elapsed time once
  -- and perform at most one poll and one scheduled heartbeat on return.
  local elapsed=type(event)=="table" and event.elapsedMs
  local step=safeInteger(elapsed,1) and math.max(1,math.floor(elapsed/1000+0.5)) or 1
  ticks=ticks+step
  refreshElapsed=refreshElapsed+step
  if feed.stage and ticks-feed.stage.started>10 then feed.stage=nil end
  if busy then
    providerControl.reloadElapsed=providerControl.reloadElapsed+step
    -- The largest valid feed takes two timer callbacks after startup. Watch
    -- for progress independently of the user's normal polling interval.
    if providerControl.reloadElapsed>=5 then
      busy=false;feed.stage=nil;log("REFRESH_RETRY|feed_not_observed")
      if providerControl.reloadAttempts<2 then providerControl.refreshRetryPending=true
      else feed.retryAt=ticks+15 end
    end
  end
  if feed.retryAt and ticks>=feed.retryAt then
    -- Allow one more automatic attempt per cooldown until a commit succeeds.
    feed.retryAt=nil;providerControl.reloadAttempts=1;refreshElapsed=refreshSeconds
  end
  if ticks-(reader.lastHeartbeatTick or 0)>=5 then reader.heartbeat() end
end
local function timer(event)
  -- A failed capture/UI callback must never starve the data transport.
  feed.safeTick("ICON",reportItemIconFrame)
  if CBReturnCaptureTick then feed.safeTick("CAPTURE",CBReturnCaptureTick) end
  feed.safeTick("DRAFT",applyDraft)
  feed.advance(event)
  if feed.renderPending then feed.safeTick("PAINT",feed.paint) end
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
      compose.elapsed=math.min(360,compose.elapsed+1)
      if compose.elapsed>=360 then compose.finish("timeout");saveCompose();compose.repaint=true end
    end
    if compose.sync() or compose.repaint then compose.repaint=nil;feed.renderPending=true end
    if type(reader.previewTick)=="function" and reader.previewTick() then feed.renderPending=true end
    if reader.previewDirty then reader.previewDirty=nil;feed.renderPending=true end
    if feed.renderPending then feed.paint() end
    if reader.clipboard and reader.clipboard.state=="pending" then
      reader.clipboard.elapsed=math.min(20,(reader.clipboard.elapsed or 0)+1)
      if reader.syncClipboard() then render() end
    end
  end)
  -- The transport owns no Form or input control. Polling must continue
  -- through settings, typing, history, search, drag and equipment tooltips.
  local clipboardPending=reader.clipboard and reader.clipboard.state=="pending"
  local bootstrap=data.revision=="empty" and data.capture==false and data.publicationSession==nil
  local poll=data.auto or bootstrap or providerControl.request~=nil or clipboardPending
  -- A long history interval must not delay pending control receipts past
  -- their deadlines. Paused snapshots still need to discover a restart.
  local interval=refreshSeconds
  if feed.quickConfirm or providerControl.request or clipboardPending or compose.pendingId then
    interval=math.min(interval,3)
  elseif feed.waitingState or (providerControl.reloadAttempts or 0)>0 then
    interval=math.min(interval,5)
  elseif feed.idle then interval=6
  elseif data.capture==false and data.gameHeartbeatAtMs~=nil then interval=math.min(interval,6)
  end
  if not busy and (providerControl.refreshRetryPending or poll and not feed.retryAt and refreshElapsed>=interval) then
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
  if not ok then log("RENDER_FAILED") else reader.previewDirty=nil end
end
applyDraft()
-- Managed reload can happen before the fifth second. A load-time receipt is
-- required so the first clock acknowledgement cannot be starved by reloads.
reader.heartbeat()

