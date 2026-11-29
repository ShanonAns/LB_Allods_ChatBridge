-- Official addon APIs only. Display text arrives as hexadecimal CP936.
-- DND signatures and event payloads follow the game's ModdingDocuments.
local data = CBReturnData or {revision="empty",rows={},capture=false,auto=false}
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
local settings={fontSize=22,showOriginal=true,showNickname=true,theme="native",density="compact",densityVersion=2,inlineVersion=1,clearedIds={},wide=false,channel="players",partX=0.02,partY=0.12,remoteRevision=0}
local DISPLAY_ROWS=12
local themeUi={
  native={accent="0xFFE6D3A0",muted="0xFFB7B2A8",original="0xFFAAA79F"},
  warm={accent="0xFFFFC766",muted="0xFFE7B979",original="0xFFC7A579"},
  ice={accent="0xFF7DBDFF",muted="0xFFA9C8E9",original="0xFF9BB3D0"},
}
local function uiColors() return themeUi[settings.theme] or themeUi.native end
local function number(value,fallback,low,high)
  value=tonumber(value)
  if not value or value~=value then return fallback end
  return math.max(low,math.min(high,value))
end
local function fontPreset(value,fallback)
  local font=number(value,fallback or 22,14,30)
  return font>=28 and 30 or font>=24 and 26 or 22
end
local function loadSettings(source)
  if type(source)~="table" then return end
  settings.fontSize=fontPreset(source.fontSize,settings.fontSize)
  if source.inlineVersion==1 and type(source.showOriginal)=="boolean" then settings.showOriginal=source.showOriginal end
  if type(source.showNickname)=="boolean" then settings.showNickname=source.showNickname end
  if source.theme=="native" or source.theme=="warm" or source.theme=="ice" then settings.theme=source.theme end
  if source.density=="compact" or source.density=="spacious" then settings.density=source.density end
  if source.densityVersion==2 then settings.densityVersion=2 end
  if type(source.clearedIds)=="table" then
    local seen={}
    settings.clearedIds={}
    for _,id in ipairs(source.clearedIds) do
      if type(id)=="string" and #id<=96 and id:match("^[%w_-]+$") and not seen[id] then
        seen[id]=true;settings.clearedIds[#settings.clearedIds+1]=id
        if #settings.clearedIds>=64 then break end
      end
    end
  end
  if type(source.wide)=="boolean" then settings.wide=source.wide end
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
    local supplied=bytes(data.composeMessageGbk)
    if #supplied>0 and #supplied<=500 and not supplied:find("[%z\1-\31\127]") then message=supplied end
  end
  return message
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
  loadSettings(saved);settingsMigrated=saved.channel~="players" or saved.inlineVersion~=1 or saved.showNickname==nil or saved.theme==nil or saved.density==nil
  -- The player asked for a denser default; apply it once to existing installs.
  if saved.densityVersion~=2 then settings.density="compact";settings.densityVersion=2;settingsMigrated=true end
else
  -- The old display preferences only contain appearance; never copy chat data.
  local oldOk,old=pcall(userMods.GetGlobalConfigSection,"ChatBridgeReturnDisplay")
  if oldOk and type(old)=="table" then loadSettings(old);settings.density="compact";settings.densityVersion=2;settingsMigrated=true end
end
-- An EXE preview changes the game font only on an explicit newer choice.
-- Remember its revision so a local in-game font change survives self-reloads.
local remoteRevision=number(data.settingsRevision,0,0,9999999999999)
local remoteChanged=remoteRevision>settings.remoteRevision
if remoteChanged then
  settings.fontSize=fontPreset(type(data.settings)=="table" and data.settings.fontSize,22)
  settings.remoteRevision=remoteRevision
end
local saveFailed=false
local function saveSettings()
  local clean={}
  for k,v in pairs(settings) do clean[k]=v end
  saveFailed=not pcall(userMods.SetGlobalConfigSection,CONFIG_SECTION,clean)
  if saveFailed then log("DISPLAY_SAVE_FAILED") end
end
if remoteChanged or settingsMigrated then saveSettings() end
local cleared={}
for _,id in ipairs(settings.clearedIds) do cleared[id]=true end
local function rowId(row,index)
  if type(row.id)=="string" and #row.id<=96 and row.id:match("^[%w_-]+$") then return row.id end
  local revision=tostring(data.revision or "empty")
  if #revision<1 or #revision>80 or not revision:match("^[%w_-]+$") then revision="empty" end
  return "legacy-"..revision.."-"..tostring(index)
end
local page,totalPages,settingsOpen=nil,1,false
local ticks,refreshElapsed=0,0
local refreshSeconds=math.floor(number(data.refreshSeconds,3,2,60))
local drag,dragId,resizeId,dragAvailable=nil,nil,nil,true
local resizeAvailable=true
local layoutScale=1
local readingHeight=nil
local pageRows=6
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
  if text then
    -- The official ButtonRegular prototype names its text tag button_label.
    pcall(function() w:SetVal("button_label",ws(text)) end)
  end
  pcall(function() w:SetTextAttributes(false,ws(""),{[ws("fontsize")]=tostring(scaledFont(15))}) end)
  w:Show(visible)
end
-- Text is always passed via widget values, never inserted into rich formats.
-- Each translated chat entry and optional bracketed original share a logical
-- line; two-line pieces paginate without cutting a CP936 character.
local itemOpen=bytes("A1BECEEFC6B7A3BA")
local medalOpen=bytes("A1BEB3C9BECDA3BA")
local objectClose=bytes("A1BF")
local function translatedSpans(value)
  local spans,at={},1
  while at<=#value do
    local itemAt=value:find(itemOpen,at,true)
    local medalAt=value:find(medalOpen,at,true)
    local first=itemAt and (not medalAt or itemAt<medalAt) and itemAt or medalAt
    if not first then spans[#spans+1]={value=value:sub(at)};break end
    local last=value:find(objectClose,first+8,true)
    if not last then spans[#spans+1]={value=value:sub(at)};break end
    if first>at then spans[#spans+1]={value=value:sub(at,first-1)} end
    last=last+#objectClose-1
    spans[#spans+1]={value=value:sub(first,last),color=first==itemAt and "0xFFD6A6FF" or "0xFFFFD778"}
    at=last+1
  end
  return spans
end
local function appendRun(piece,text,color)
  local runs=piece.runs
  local run=runs[#runs]
  if run and run.color==color then run.text=run.text..text
  else runs[#runs+1]={text=text,color=color} end
  if color then piece.hasObject=true end
end
local function entryPieces(translation,original,columns,color,style)
  local result,current,used,line={}, {text="",originalText="",runs={},color=color,style=style},0,1
  local spans=translatedSpans(translation)
  spans[#spans+1]={value=original,original=true}
  for _,span in ipairs(spans) do
    local value=span.value:gsub("[\r\n\t]"," ")
    local i=1
    while i<=#value do
      local b=value:byte(i)
      local length=(b>=129 and b<=254 and i<#value) and 2 or 1
      local field=span.original and "originalText" or "text"
      if used+2>columns then
        if line==2 then current.lines=2;result[#result+1]=current;current={text="",originalText="",runs={},color=color,style=style};line=1
        else current[field]=current[field].."\n";if not span.original then appendRun(current,"\n",span.color) end;line=2 end
        used=0
      end
      local text=value:sub(i,i+length-1)
      current[field]=current[field]..text
      if not span.original then appendRun(current,text,span.color) end
      used=used+2;i=i+length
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
local channelStyles={}
local bindings={
  {"CHAT_TYPE_SAY","players_say","LogColorWhite"},
  {"CHAT_TYPE_PSIONIC","players_psionic","LogColorGold"},
  {"CHAT_TYPE_ZONE","players_zone","LogColorBrown"},
  {"CHAT_TYPE_YELL_ZONE","players_yellzone","LogColorCian"},
  {"CHAT_TYPE_WORLD","players_world","LogColorGold"},
  {"CHAT_TYPE_CROSS_WORLD","players_crossworld","LogColorGold"},
  {"CHAT_TYPE_GUILD","players_guild","LogColorLightGreen"},
  {"CHAT_TYPE_GUILD_OFFICER","players_officer","LogColorGreen"},
  {"CHAT_TYPE_PARTY","players_party","LogColorBlue"},
  {"CHAT_TYPE_RAID","players_raid","LogColorOrange"},
  {"CHAT_TYPE_WHISPER","players_tell","LogColorMagenta"},
  {"CHAT_TYPE_EMOTE","system_emotes","LogColorOrange"},
  {"CHAT_TYPE_NOTICE","system_notice","LogColorYellow"},
}
if type(_G)=="table" then
  for _,entry in ipairs(bindings) do
    -- Direct lookup also handles lazily exported client globals (__index).
    local ok,value=pcall(function() return _G[entry[1]] end)
    if ok and type(value)=="number" and value==value and value%1==0 then
      channelStyles[value]=nativeStyle(entry[2],entry[3])
    end
  end
end
local channelColorCount=0
for _ in pairs(channelStyles) do channelColorCount=channelColorCount+1 end
log("CHANNEL_COLORS|"..tostring(channelColorCount))
local internalStyles={[-10001]=nativeStyle("system_emotes","LogColorOrange"),[-10002]=nativeStyle("system_notice","LogColorYellow")}
local themePalettes={
  warm={LogColorBlack="0xFF9D978E",LogColorBlue="0xFFB79A70",LogColorBrown="0xFFDF9866",LogColorCian="0xFFE6C27C",LogColorCyan="0xFFE6C27C",LogColorGold="0xFFFFD778",LogColorGreen="0xFF9FC78B",LogColorLightGreen="0xFFB7D19A",LogColorLightRed="0xFFE58A7D",LogColorMagenta="0xFFD49ACA",LogColorOrange="0xFFE7A067",LogColorPink="0xFFE6A4BB",LogColorRed="0xFFE28573",LogColorSlateBlue="0xFFB3A2D4",LogColorViolet="0xFFD1A0C2",LogColorWhite="0xFFFFE7C2",LogColorYellow="0xFFFFD77A"},
  ice={LogColorBlack="0xFF9AA7BB",LogColorBlue="0xFF7DBDFF",LogColorBrown="0xFF9FB6CF",LogColorCian="0xFF67D9E7",LogColorCyan="0xFF56D5E4",LogColorGold="0xFF9EDCFF",LogColorGreen="0xFF69C9B0",LogColorLightGreen="0xFF7AE0BE",LogColorLightRed="0xFFEA8C9B",LogColorMagenta="0xFFBF9BFF",LogColorOrange="0xFF9ECFFF",LogColorPink="0xFFE29BCB",LogColorRed="0xFFE98484",LogColorSlateBlue="0xFF93A9FF",LogColorViolet="0xFFC39BFF",LogColorWhite="0xFFD6E9FF",LogColorYellow="0xFFABE5FF"},
}
local function channelColor(channel)
  local entry=channelStyles[channel] or internalStyles[channel]
  if settings.theme=="native" then
    if entry then return entry.color,entry.style end
    return "0xFFF5F1E7",nil
  end
  -- Discrete palettes keep the addon inside the game's muted fantasy UI
  -- language while letting each player choose a warmer or cooler reading tone.
  local palette=themePalettes[settings.theme]
  return (entry and palette[entry.style]) or (settings.theme=="warm" and "0xFFFFE7C2" or "0xFFD6E9FF"),nil
end
local function chatLine(name,piece,size)
  local w=child(name)
  if not w then return end
  size=scaledFont(size)
  local originalColor=uiColors().original
  local function format(style)
    local translated=style and "<rs class='channel_style'><r name='value' parsing='no'/></rs>"
      or "<span color='"..piece.color.."'><r name='value' parsing='no'/></span>"
    if piece.hasObject then
      local runs={}
      for index,run in ipairs(piece.runs) do
        local value="<r name='part"..index.."' parsing='no'/>"
        runs[#runs+1]=run.color and ("<span color='"..run.color.."'>"..value.."</span>")
          or (style and ("<rs class='channel_style'>"..value.."</rs>") or ("<span color='"..piece.color.."'>"..value.."</span>"))
      end
      translated=table.concat(runs)
    end
    return "<header color='"..piece.color.."' alignx='left' fontsize='"..size.."' shadow='1'>"..translated.."<span color='"..originalColor.."'><r name='original' parsing='no'/></span></header>"
  end
  w:SetFormat(ws(format(piece.style)))
  if piece.style and not pcall(function() w:SetClassVal("channel_style",piece.style) end) then
    w:SetFormat(ws(format(nil)))
  end
  pcall(function() w:SetMultiline(true);w:SetWrapText(true);w:SetEllipsis(false) end)
  w:SetVal("value",ws(piece.text));w:SetVal("original",ws(piece.originalText))
  if piece.hasObject then for index,run in ipairs(piece.runs) do w:SetVal("part"..index,ws(run.text)) end end
  w:Show(true)
end
local function npc(channel) return channel==-10003 or channel==-10004 end
local function include(channel)
  return not npc(channel)
end
local function sourceName(channel)
  if channel==-10003 then return bytes("4E5043CBB5BBB0") end
  if channel==-10004 then return bytes("4E5043BEE7C7E9") end
  if channel==-10002 then return bytes("B9ABB8E6") end
  if channel==-10001 then return bytes("B6AFD7F7") end
  return ""
end
local function filterName()
  return bytes("CDE6BCD2C1C4CCEC")
end
local function render()
  local space=screen()
  local customSize=settings.windowWidth~=nil and settings.windowHeight~=nil
  local availableWidth=math.max(1,space.fullVirtualSizeX-12)
  local actualWidth=customSize and number(settings.windowWidth,700,math.min(420,availableWidth),availableWidth)
    or math.min(settings.wide and 900 or 700,availableWidth)
  -- Work in design units, then scale placement and integer fonts together.
  -- Legacy presets remain unchanged until the player first resizes the frame.
  layoutScale=customSize and number(actualWidth/700,1,0.65,1.25) or 1
  local width=actualWidth/layoutScale
  local availableHeight=space.fullVirtualSizeY/layoutScale
  -- Keep the reader dense without shrinking the player's chosen font.  The
  -- old layout reserved two full text lines for every entry and capped pages
  -- at four pieces, so a handful of normal messages forced a page turn.
  -- Reserve only the actual piece height below and allow all eight line widgets
  -- to participate in a page.
  local rowGap=settings.density=="compact" and 1 or 5
  local rowHeight=settings.fontSize+rowGap
  local contentY=settingsOpen and 334 or compose.open and 248 or 60
  local requestedHeight=customSize and number(settings.windowHeight,300,160*layoutScale,space.fullVirtualSizeY)/layoutScale
    or availableHeight
  local expandedHeight=customSize and math.min(availableHeight,math.max(requestedHeight,contentY+2*settings.fontSize+48)) or availableHeight
  local settingsOnly=(settingsOpen or compose.open) and expandedHeight<contentY+2*settings.fontSize+46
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
      local source=sourceName(channel)
      local prefix=(source~="" and (source.." | ") or "")..(settings.showNickname and who~="" and (who..": ") or "")
      local original=settings.showOriginal and bytes(row.orig or "") or ""
      if original~="" then original=" ("..original..")" end
      for _,piece in ipairs(entryPieces(prefix..bytes(row.zh or ""),original,columns,channelColor(channel))) do
        pieces[#pieces+1]=piece
      end
    end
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
    local budget=math.max(rowHeight,(customSize and expandedHeight or availableHeight)-contentY-46)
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
  local keepLatest=page==nil or page==totalPages
  totalPages=math.max(1,math.ceil(#pieces/pageRows))
  page=keepLatest and totalPages or math.max(1,math.min(page,totalPages))
  local visibleStart=(page-1)*pageRows+1
  local visibleHeight=segmentHeight(visibleStart,pageRows)
  local height=customSize and expandedHeight or settingsOnly and math.min(compose.open and 240 or 320,availableHeight)
    or contentY+math.max(rowHeight,visibleHeight)+46
  -- A small physical game area still needs every setting/input control to fit.
  -- Scale the entire card once more rather than hiding its bottom actions.
  if (settingsOpen or compose.open) and height<contentY-14 then
    local fit=height/(contentY-14)
    layoutScale=layoutScale*fit;width=actualWidth/layoutScale
    height=height/fit
  end
  local actualHeight=math.floor(height*layoutScale+0.5)
  if not settingsOpen and not compose.open then readingHeight=actualHeight end
  local anchor=drag and drag.kind=="resize" and drag.placement or nil
  local x=math.floor(math.max(0,math.min(space.fullVirtualSizeX-actualWidth,anchor and anchor.posX or settings.partX*space.fullVirtualSizeX)))
  local y=math.floor(math.max(0,math.min(space.fullVirtualSizeY-actualHeight,anchor and anchor.posY or settings.partY*space.fullVirtualSizeY)))
  place(mainForm,x,y,actualWidth,actualHeight)
  -- Keep the native nine-slice frame behind both the reading rows and the
  -- settings card.  The panel is a transparent-input child, so it never
  -- steals clicks from buttons or the Alt-drag handle.
  local readerPanels={native="ReaderPanel",warm="WarmReaderPanel",ice="IceReaderPanel"}
  local readerChoice=child(readerPanels[settings.theme]) and settings.theme or "native"
  for theme,name in pairs(readerPanels) do
    local panel=child(name)
    if panel then place(panel,0,0,width,height);panel:Show(theme==readerChoice) end
  end
  place(child("DragHandle"),8,4,width-328,32)
  local colors=uiColors()
  label("Title","LB_Allods_ChatBridge",16,colors.accent)
  place(child("Title"),12,5,width-344,28)
  place(child("Compose"),width-310,4,112,30)
  button("Compose",bytes(compose.open and "CAD5C6F0B7A2D1D4" or "D6D0CEC4B7A2D1D4"),true)
  place(child("Clear"),width-190,4,88,30)
  button("Clear",bytes("C7E5C6C1"),true)
  place(child("Settings"),width-96,4,88,30)
  button("Settings",bytes(settingsOpen and "B9D8B1D5C9E8D6C3" or "C9E8D6C3"),true)
  local mode=data.capture and bytes("D7D4B6AFB7ADD2EBD6D0") or bytes("B7ADD2EBD2D1D4DDCDA3")
  if saveFailed then mode=bytes("C9E8D6C3B1A3B4E6CAA7B0DC") end
  if not dragAvailable then mode=mode.." | "..bytes("CDCFB6AFD4DDB2BBBFC9D3C3") end
  label("Status",mode.."  |  Alt + "..bytes("CAF3B1EACDCFB6AFB1EACCE2")..(resizeAvailable and " | "..bytes("D3D2CFC2BDC7C0ADCEC9") or ""),12,saveFailed and "0xFFFFB45C" or colors.muted)
  place(child("Status"),12,34,width-24,22)
  local composePanels={native="ComposePanel",warm="WarmComposePanel",ice="IceComposePanel"}
  local composeChoice=child(composePanels[settings.theme]) and settings.theme or "native"
  for theme,name in pairs(composePanels) do
    local panel=child(name)
    if panel then place(panel,8,56,width-16,176);panel:Show(compose.open and theme==composeChoice) end
  end
  for _,name in ipairs({"ComposeTitle","ComposeState","ComposeFooter","ComposeInput"}) do
    local w=child(name);if w then w:Show(compose.open) end
  end
  for _,name in ipairs({"ComposeRu","ComposeEn","ComposeTranslate","ComposeCancel"}) do button(name,nil,compose.open) end
  if compose.open then
    label("ComposeTitle",bytes("D6D0CEC4B7A2D1D4"),17,colors.accent);place(child("ComposeTitle"),28,64,width-324,26)
    place(child("ComposeRu"),width-274,62,116,30);place(child("ComposeEn"),width-150,62,122,30)
    button("ComposeRu",(compose.language=="ru" and bytes("A1F120") or "")..bytes("B6EDD3EF"),true)
    button("ComposeEn",(compose.language=="en" and bytes("A1F120") or "")..bytes("D3A2D3EF"),true)
    local input=child("ComposeInput")
    if input then
      place(input,28,98,width-56,36)
      if not composeInputReady then
        pcall(function() input:SetText(ws(type(memory.text)=="string" and memory.text or "")) end)
        composeInputReady=true
      end
      pcall(function() input:SetTextAttributes(false,ws(""),{[ws("fontsize")]=tostring(scaledFont(20)),[ws("fontname")]="AllodsSystem",[ws("color")]="0xFFF4F0E7"}) end)
      pcall(function() input:Enable(not compose.pendingId) end)
    end
    for _,name in ipairs({"ComposeRu","ComposeEn","ComposeTranslate"}) do local w=child(name);if w then pcall(function() w:Enable(not compose.pendingId) end) end end
    place(child("ComposeTranslate"),28,143,178,32)
    button("ComposeTranslate",bytes(compose.pendingId and (compose.state=="ready" and "B5C8B4FDCCEEC8EB" or "B7ADD2EBB4A6C0EDD6D0") or "B7ADD2EBB2A2CCEEC8EB"),true)
    place(child("ComposeCancel"),214,143,124,32);button("ComposeCancel",bytes("C8A1CFFBB5C8B4FD"),compose.pendingId~=nil)
    label("ComposeState",composeMessage(),12,(compose.state=="failed" or compose.state=="invalid" or compose.state=="timeout") and "0xFFFFB45C" or colors.muted)
    place(child("ComposeState"),352,143,math.max(80,width-380),48)
    label("ComposeFooter",bytes("C7EBB0B4D3CECFB7C1C4CCECBFECBDDDBCFCA3A8CDA8B3A320456E746572A3A9B4F2BFAACAE4C8EBC0B8A3BBCCEEC8EBBAF3CAD6B6AFB7A2CBCD"),12,colors.muted)
    place(child("ComposeFooter"),28,201,width-56,22)
  end
  local settingButtons={"FontNormal","FontLarge","FontHuge","Original","Nickname","ThemeNative","ThemeWarm","ThemeIce","DensitySpacious","DensityCompact","Width","Restore","Refresh"}
  for _,name in ipairs(settingButtons) do button(name,nil,settingsOpen) end
  for _,name in ipairs({"SettingsTitle","SettingsHint","FontLabel","DisplayLabel","ThemeLabel","DensityLabel","SettingsFooter"}) do local w=child(name);if w then w:Show(settingsOpen) end end
  local settingsPanels={native="SettingsPanel",warm="WarmSettingsPanel",ice="IceSettingsPanel"}
  local settingsChoice=child(settingsPanels[settings.theme]) and settings.theme or "native"
  for theme,name in pairs(settingsPanels) do
    local panel=child(name)
    if panel then place(panel,8,56,width-16,260);panel:Show(settingsOpen and theme==settingsChoice) end
  end
  if settingsOpen then
    label("SettingsTitle",bytes("D4C4B6C1C9E8D6C3"),17,colors.accent);place(child("SettingsTitle"),28,60,220,26)
    label("SettingsHint",bytes("CFD4CABEC3BF20")..tostring(refreshSeconds)..bytes("20C3EBCBA2D0C2"),12,colors.muted);place(child("SettingsHint"),width-230,62,202,22)
    local labelWidth=112
    local controlsX=156
    local controlWidth=math.floor((width-controlsX-54)/3)
    local labels={{"FontLabel","D4C4B6C1D7D6BAC5"},{"DisplayLabel","EAC7B3C6CFD4CABE"},{"ThemeLabel","C5E4C9ABD6F7CCE2"},{"DensityLabel","B2BCBED6C3DCB6C8"}}
    for i,item in ipairs(labels) do
      local y=94+(i-1)*37
      label(item[1],bytes(item[2]),13,"0xFFD0C6AF");place(child(item[1]),28,y+2,labelWidth,24)
    end
    local function choice(name,text,selected,x,y,w)
      place(child(name),x,y,w,32)
      button(name,(selected and bytes("A1F120") or "")..text,true)
    end
    for i,item in ipairs({{"FontNormal","B1EAD7BC",22},{"FontLarge","B4F3D7D6",26},{"FontHuge","CCD8B4F3",30}}) do
      choice(item[1],bytes(item[2]),settings.fontSize==item[3],controlsX+(i-1)*(controlWidth+8),91,controlWidth)
    end
    local twoWidth=math.floor((width-controlsX-42)/2)
    choice("Original",bytes(settings.showOriginal and "D2EBCEC4A3A8D4ADCEC4A3A9" or "D6BBBFB4D2EBCEC4"),settings.showOriginal,controlsX,128,twoWidth)
    choice("Nickname",bytes(settings.showNickname and "CFD4CABEEAC7B3C6" or "D2FEB2D8EAC7B3C6"),settings.showNickname,controlsX+twoWidth+8,128,twoWidth)
    for i,item in ipairs({{"ThemeNative","D4ADC9FAC6B5B5C0C9AB","native"},{"ThemeWarm","C5AFBDF0D6F7CCE2","warm"},{"ThemeIce","B1F9C0B6D6F7CCE2","ice"}}) do
      choice(item[1],bytes(item[2]),settings.theme==item[3],controlsX+(i-1)*(controlWidth+8),165,controlWidth)
    end
    choice("DensitySpacious",bytes("CAE6D5B9B2BCBED6"),settings.density=="spacious",controlsX,202,twoWidth)
    choice("DensityCompact",bytes("BDF4B4D5B2BCBED6"),settings.density=="compact",controlsX+twoWidth+8,202,twoWidth)
    local restoreX=width-274
    local widthChoiceWidth=math.max(108,math.min(214,restoreX-controlsX-8))
    label("SettingsFooter",bytes("B5E3D1A1BCB4B1A3B4E6"),11,colors.muted);place(child("SettingsFooter"),28,247,112,20)
    choice("Width",bytes(settings.wide and "BCD3BFEDC4A3CABD" or "B1EAD7BCBFEDB6C8"),settings.wide,controlsX,239,widthChoiceWidth)
    place(child("Restore"),restoreX,239,116,32);place(child("Refresh"),width-148,239,124,32)
    button("Restore",bytes("BBD6B8B4C4ACC8CF"),true);button("Refresh",bytes("CBA2D0C2D2EBCEC4"),true)
  end
  local lineY=contentY
  for i=1,DISPLAY_ROWS do
    local piece=i<=pageRows and pieces[(page-1)*pageRows+i] or nil
    local pieceHeight=piece and (settings.fontSize*(piece.lines or 1)+rowGap) or rowHeight
    place(child("Line"..i),12,lineY,width-24,pieceHeight-2)
    lineY=lineY+pieceHeight
    if piece and not settingsOnly then chatLine("Line"..i,piece,settings.fontSize)
    else local w=child("Line"..i);if w then w:Show(false) end end
  end
  if #pieces==0 and not settingsOnly then label("Line1",bytes("B5C8B4FDD0C2D2EBCEC4"),settings.fontSize,"0xFFAAA79F") end
  place(child("Previous"),12,height-32,68,24);place(child("Next"),width-112,height-32,68,24)
  button("Previous",nil,totalPages>1 and not settingsOnly);button("Next",nil,totalPages>1 and not settingsOnly)
  label("Page",filterName()..(totalPages>1 and ("  |  "..page.." / "..totalPages) or ""),12,colors.muted)
  place(child("Page"),totalPages>1 and 92 or 12,height-30,width-216,22)
  child("Page"):Show(not settingsOnly)
  local gripSize=math.max(24,24/layoutScale)
  place(child("ResizeHandle"),width-gripSize-4,height-gripSize-4,gripSize,gripSize)
  local grip=child("ResizeHandle");if grip then grip:Show(resizeAvailable) end
  label("ResizeGrip","//",18,colors.accent)
  place(child("ResizeGrip"),width-gripSize+2,height-gripSize-3,gripSize-4,gripSize-2)
  local gripText=child("ResizeGrip");if gripText then gripText:Show(resizeAvailable) end
  mainForm:Show(true)
  log("RENDER|"..tostring(data.revision).."|"..tostring(#(data.rows or {})))
end
local busy=false
local function refresh()
  if busy then return end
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
  if value then memory.text=value end
  if not compose.pendingId then compose.state=nil end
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
    compose.open=not compose.open;settingsOpen=false;saveCompose();render();return
  end
  if name=="ComposeTranslate" then submitCompose();return end
  if name=="ComposeCancel" then cancelCompose();return end
  if name=="ComposeRu" or name=="ComposeEn" then
    if not compose.pendingId then compose.language=name=="ComposeEn" and "en" or "ru";compose.state=nil;saveCompose();render() end
    return
  end
  if name=="Settings" then settingsOpen=not settingsOpen;compose.open=false;saveCompose();render();return end
  if name=="Refresh" then refresh();return end
  if name=="Clear" then
    for index,row in ipairs(data.rows or {}) do
      if include(tonumber(row.channel) or -1) then
        local id=rowId(row,index)
        if not cleared[id] then settings.clearedIds[#settings.clearedIds+1]=id;cleared[id]=true end
      end
    end
    while #settings.clearedIds>64 do cleared[table.remove(settings.clearedIds,1)]=nil end
    page=nil;saveSettings();render();return
  end
  if name=="Previous" then page=math.max(1,page-1);render();return end
  if name=="Next" then page=math.min(totalPages,page+1);render();return end
  if name=="FontNormal" then settings.fontSize=22
  elseif name=="FontLarge" then settings.fontSize=26
  elseif name=="FontHuge" then settings.fontSize=30
  elseif name=="Original" then settings.showOriginal=not settings.showOriginal
  elseif name=="Nickname" then settings.showNickname=not settings.showNickname
  elseif name=="ThemeNative" then settings.theme="native"
  elseif name=="ThemeWarm" then settings.theme="warm"
  elseif name=="ThemeIce" then settings.theme="ice"
  elseif name=="DensitySpacious" then settings.density="spacious"
  elseif name=="DensityCompact" then settings.density="compact"
  elseif name=="Width" then settings.wide=not settings.wide;settings.windowWidth=nil;settings.windowHeight=nil
  elseif name=="Restore" then settings={fontSize=22,showOriginal=true,showNickname=true,theme="native",density="compact",densityVersion=2,inlineVersion=1,clearedIds=settings.clearedIds,wide=false,channel="players",partX=0.02,partY=0.12,remoteRevision=settings.remoteRevision}
  else return end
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
local function timer()
  if CBReturnCaptureTick then CBReturnCaptureTick() end
  applyDraft()
  ticks=ticks+1;refreshElapsed=refreshElapsed+1
  if compose.pendingId then
    if compose.elapsed<360 then
      compose.elapsed=compose.elapsed+1
      if compose.elapsed==360 then compose.state="timeout";render() end
    end
  end
  if ticks%5==0 then log("HEARTBEAT|"..tostring(data.revision).."|"..(data.capture and "1" or "0")) end
  -- Do not interrupt reading, changing settings, or dragging the window.
  if data.auto and refreshElapsed>=refreshSeconds and page==totalPages and not settingsOpen and (not compose.open or compose.pendingId~=nil) and not draftAttempt and not drag then refreshElapsed=0;if compose.pendingId then saveCompose() end;refresh() end
end
common.RegisterReactionHandler(click,"button_click")
common.RegisterReactionHandler(composeChanged,"compose_changed")
common.RegisterReactionHandler(composeEnter,"compose_enter")
common.RegisterReactionHandler(function() local w=child("ComposeInput");if w then pcall(function() w:SetFocus(false) end) end end,"compose_escape")
advEvent.RegisterEventHandler(false,timer,"EVENT_SECOND_TIMER")
local dragOk=pcall(enableDragging)
if not dragOk then dragAvailable=false;log("DISPLAY_DRAG_UNAVAILABLE") end
local ok=pcall(render)
if not ok then log("RENDER_FAILED") end
applyDraft()
