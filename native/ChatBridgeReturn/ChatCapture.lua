-- Official live player/system/NPC events; no HTTP, native code, game input or history reads.
-- Localized system/NPC categories are original-only. No dialogue polling or choice APIs.
-- Localized names use runtime WString/CP936; addon-owned labels use CP936 bytes.
local data=CBReturnData or {revision="empty",capture=false}
local function log(value) pcall(function() common.LogInfo("common","CBRETURN|"..value) end) end
local function text(value)
  if value==nil then return "" end
  local ok,result=pcall(userMods.FromWString,value)
  if ok and type(result)=="string" then return result end
  return ""
end
local function hex(value)
  return (value:gsub(".",function(c) return string.format("%02X",string.byte(c)) end))
end
-- Keep object kind explicit in the plain CP936 text. CHAT6 also carries bounded
-- object metadata; player text is never interpreted as a format or an object.
local itemOpen=string.char(0xA1,0xBE,0xCE,0xEF,0xC6,0xB7,0xA3,0xBA)
local medalOpen=string.char(0xA1,0xBE,0xB3,0xC9,0xBE,0xCD,0xA3,0xBA)
local objectClose=string.char(0xA1,0xBF)
-- Client-supplied ModdingDocuments: ValuedObject:GetId() returns an ObjectId
-- for items, itemLib.GetQuality(id) returns {quality=ITEM_QUALITY_...}, and
-- EnumItemQuality documents the matching UI RGB values. Compare runtime
-- constants rather than assuming their numeric enum values or guessing by name.
local qualityColors={
  {"ITEM_QUALITY_JUNK","FF999999"},{"ITEM_QUALITY_GOODS","FFDCDCDC"},
  {"ITEM_QUALITY_COMMON","FF00E526"},{"ITEM_QUALITY_UNCOMMON","FF2080FF"},
  {"ITEM_QUALITY_RARE","FFC040FF"},{"ITEM_QUALITY_EPIC","FFFF8000"},
  {"ITEM_QUALITY_LEGENDARY","FF00FFD2"},{"ITEM_QUALITY_RELIC","FFE0FF40"},
  {"ITEM_QUALITY_DRAGON","FFFB5EAD"},
}
local function itemColor(value)
  if not itemLib or type(itemLib.GetQuality)~="function" then return "00000000" end
  local ok,info=pcall(function() return itemLib.GetQuality(value:GetId()) end)
  if ok and type(info)=="table" and info.quality~=nil then
    for _,entry in ipairs(qualityColors) do
      local quality=_G[entry[1]]
      if quality~=nil and quality==info.quality then return entry[2] end
    end
  end
  -- A remote/expired item can be unavailable. Keep the message and use a
  -- neutral display fallback instead of inventing a purple item quality.
  return "00000000"
end
-- IDs and session clocks are opaque exact integers. A missing API or stale/
-- unsupported object stays a colored label; never infer a link from its name.
local function exactInteger(value,minimum)
  return type(value)=="number" and value==value and value>=minimum
    and value<=9007199254740991 and value==math.floor(value)
end
local function itemLink(value,medal)
  local ok,id,world,play=pcall(function()
    if not mission or type(mission.GetWorldTimeMs)~="function" or type(mission.GetPlayTimeMs)~="function"
      or not _G then return nil end
    local expected=_G.VAL_OBJ_TYPE_ITEM
    if medal then expected=_G.VAL_OBJ_TYPE_MEDAL end
    if expected==nil or value:GetType()~=expected then return nil end
    local objectId=value:GetId()
    local worldMs,playMs=mission.GetWorldTimeMs(),mission.GetPlayTimeMs()
    if not exactInteger(objectId,1) or not exactInteger(worldMs,0) or not exactInteger(playMs,0)
      or worldMs<playMs then return nil end
    return string.format("%.0f",objectId),string.format("%.0f",worldMs),string.format("%.0f",playMs)
  end)
  if not ok or not id then return "0","0","0" end
  return id,world,play
end
local sequence,clock=0,0
local generation=1
local gameSession,gameEpochMs,lastPlayMs="",nil,nil
local lastPersistPlayMs,newGameSessionSerial=nil,0
-- Capture IDs change on addon reload; game-session IDs must not. The official
-- mission clocks provide server Unix ms and elapsed ms in this game session.
-- A stable inferred login epoch is reused across reloads within 2 seconds,
-- provided elapsed play time has not gone backwards. No player identity or
-- message content is stored here, and absent/unsafe clocks produce no ID.
local function persistCaptureState()
  local state={generation=generation}
  if gameSession~="" and exactInteger(gameEpochMs,0) and exactInteger(lastPlayMs,0) then
    state.gameSession=gameSession;state.gameEpochMs=gameEpochMs;state.lastPlayMs=lastPlayMs
    lastPersistPlayMs=lastPlayMs
  end
  pcall(function() userMods.SetGlobalConfigSection("ChatBridgeReturnCapture",state) end)
end
pcall(function()
  local old=userMods.GetGlobalConfigSection("ChatBridgeReturnCapture")
  if type(old)~="table" then return end
  if exactInteger(old.generation,0) then generation=old.generation%100000000+1 end
  if type(old.gameSession)=="string" and #old.gameSession<=64
    and old.gameSession:match("^g%-%d+%-%d+%-%d+$")
    and exactInteger(old.gameEpochMs,0) and exactInteger(old.lastPlayMs,0) then
    gameSession,gameEpochMs,lastPlayMs=old.gameSession,old.gameEpochMs,old.lastPlayMs
  end
end)
local function currentGameSession()
  local ok,world,play=pcall(function()
    if not mission or type(mission.GetWorldTimeMs)~="function" or type(mission.GetPlayTimeMs)~="function" then return nil end
    return mission.GetWorldTimeMs(),mission.GetPlayTimeMs()
  end)
  if not ok or not exactInteger(world,1) or not exactInteger(play,0) or world<play then return "" end
  local epoch=world-play
  local changed=gameSession=="" or not gameEpochMs or not lastPlayMs
    or math.abs(epoch-gameEpochMs)>2000 or play<lastPlayMs
  if changed then
    newGameSessionSerial=newGameSessionSerial+1
    gameSession="g-"..string.format("%.0f",epoch).."-"..generation.."-"..newGameSessionSerial
    gameEpochMs=epoch
  end
  lastPlayMs=play
  -- Bound config updates, while the explicit reload flush saves the final clock.
  if changed or lastPersistPlayMs==nil or play<lastPersistPlayMs or play-lastPersistPlayMs>=10000 then persistCaptureState() end
  return gameSession
end
currentGameSession()
persistCaptureState()
-- Let the reader bind the current login before the first chat event. Otherwise
-- an incoming message can look like a login change while the user is typing.
Global("CBReturnCurrentGameSession",currentGameSession)
local eventGameSession=nil
local session=tostring(data.revision or "empty"):gsub("[^A-Za-z0-9]",""):sub(1,48)
if session=="" then session="empty" end
session=session.."-"..generation
-- A durable capture VM keeps its identity while data.revision advances. Bind
-- that anonymous identity to the current helper run; no player content crosses.
local boundRevision,boundPublisher
local function reportSession()
  local revision=data.revision
  if data.capture~=true then boundRevision,boundPublisher=nil,nil;return end
  if type(revision)=="string" and #revision<=80 and revision:match("^[A-Za-z0-9]+$")
    and #session<=80 and session:match("^[A-Za-z0-9]+%-%d+$") then
    local ok,result=pcall(function() return common.LogInfo("common","CBRETURN|SESSION|"..revision.."|"..session) end)
    if ok and result~=false then boundRevision,boundPublisher=revision,data.publicationSession;return true end
    return false
  end
end
-- The reader calls this only after a complete snapshot has committed. Use
-- the capture VM's identity so a restarted helper can bind it immediately.
Global("CBReturnReportSession",reportSession)
-- The official common time APIs return Unix milliseconds. The relative
-- timer below is only for pair expiry and must never become a chat timestamp.
local function captureTime()
  if common and type(common.GetLocalDateTimeMs)=="function" then
    local ok,value=pcall(common.GetLocalDateTimeMs)
    if ok and exactInteger(value,0) then return value end
  end
  if common and type(common.GetMsFromDateTime)=="function" and type(common.GetLocalDateTime)=="function" then
    local ok,value=pcall(function() return common.GetMsFromDateTime(common.GetLocalDateTime()) end)
    if ok and exactInteger(value,0) then return value end
  end
  return 0
end
local function now()
  local value=captureTime()
  return value>0 and value or clock
end
local failures=0
local failureKinds={}
local function failure(kind)
  failures=failures+1
  failureKinds[kind]=(failureKinds[kind] or 0)+1
  if failureKinds[kind]==1 or failureKinds[kind]%100==0 then log("CAPTURE_ERROR|"..kind.."|"..failures) end
end
-- UniqueId is opaque in the SDK: serialize only a bounded scalar representation.
-- Never persist userdata tostring() addresses or pretend to reconstruct a UniqueId.
local function scalarId(value)
  if type(value)=="string" and #value<=128 and value:match("^[%w{}_:%-]+$") then return value end
  if exactInteger(value,0) then return string.format("%.0f",value) end
  return ""
end
local function boundedText(value)
  local result=text(value)
  if #result<=240 then return result end
  local at,last=1,0
  while at<=#result do
    local width=result:byte(at)>=128 and 2 or 1
    if at+width-1>240 then break end
    last=at+width-1;at=at+width
  end
  return result:sub(1,last)
end
-- The chat event shard belongs to its sender. Outgoing whisper rows use the
-- peer's shard instead, and only the documented live recipient ObjectId can
-- resolve it. UniqueIds are never reconstructed, coerced or sent to unit APIs.
local function recipientShard(p)
  if not exactInteger(p.recipientId,1) or type(unit)~="table"
    or type(unit.IsPlayer)~="function" or type(unit.GetPlayerShardName)~="function" then return "" end
  local ok,value=pcall(function()
    if unit.IsPlayer(p.recipientId)~=true then return nil end
    return unit.GetPlayerShardName(p.recipientId)
  end)
  return ok and boundedText(value) or ""
end
local function messageKind(channel)
  if channel<=-10003 and channel>=-10006 then return "npc" end
  if channel<=-10200 and channel>=-10299 then return "combat" end
  if channel==-10002 or channel<=-10100 and channel>=-10199 then return "system" end
  return "player"
end
local function nativeFilter(value)
  if type(value)~="string" or #value==0 or #value>80 then return nil end
  value=value:lower()
  return value:match("^[a-z][a-z0-9_]*$") and value or nil
end
-- Native template classes are separate from category filters. Only verified
-- palette names on non-player messages may override their category color.
local nativeClasses={LogColorWhite=true,LogColorBlack=true,LogColorLightGreen=true,
  LogColorGold=true,LogColorYellow=true,LogColorViolet=true,LogColorCian=true,
  LogColorSlateBlue=true,LogColorCyan=true,LogColorLightRed=true,LogColorBlue=true,
  LogColorBrown=true,LogColorGreen=true,LogColorMagenta=true,LogColorOrange=true,
  LogColorPink=true,LogColorRed=true}
local function nativeClass(value,channel)
  return messageKind(channel)~="player" and nativeClasses[value] and value or nil
end
local function writePayload(item)
  sequence=sequence+1
  local prefix=session.."|"..sequence.."|"..item.channel
  if data.capture~=true then log("SEEN2|"..prefix);return end
  if #item.body==0 then failure("empty");return end
  if #item.body>8000 then failure("oversize");return end
  local who=item.who
  -- Avoid cutting a CP936 character in sender names at the transport boundary.
  if #who>240 then
    local position,last=1,0
    while position<=#who do
      local width=who:byte(position)>=128 and 2 or 1
      if position+width-1>240 then break end
      last=position+width-1;position=position+width
    end
    who=who:sub(1,last)
  end
  local encoded={}
  for _,span in ipairs(item.spans or {}) do
    encoded[#encoded+1]=span.start..","..span.length..","..span.color..","..span.itemId..","..span.world..","..span.play..(span.objectKind==2 and ",2" or "")
  end
  local capturedAtMs=exactInteger(item.capturedAtMs,0) and item.capturedAtMs or 0
  local kind=item.kind or messageKind(item.channel)
  local direction=item.direction or (kind=="player" and "in" or "none")
  local recipient,shard=item.recipient or "",item.shard or ""
  local loginSession=item.gameSession or eventGameSession or currentGameSession()
  local nativeStyleKey=nativeFilter(item.nativeStyle)
  local explicitClass=nativeClass(item.nativeClass,item.channel)
  log("CHAT6|"..prefix.."|"..string.format("%.0f",capturedAtMs).."|"..hex(who).."|"..hex(item.body).."|"..table.concat(encoded,";")
    .."|"..direction.."|"..hex(recipient).."|"..hex(shard).."|"..hex(item.senderUnique or "").."|"..hex(item.recipientUnique or "").."|"..kind.."|"..hex(loginSession)
    ..((nativeStyleKey or explicitClass) and ("|"..(nativeStyleKey or "")) or "")
    ..(explicitClass and ("|"..explicitClass) or ""))
  local observer=type(_G)=="table" and rawget(_G,"CBReturnCaptureObserver")
  if type(observer)=="function" then
    -- v2 display fields use the exact Feed CP936-hex contract. body/gameSession
    -- remain raw compatibility aliases; objects intentionally stay Feed-only.
    pcall(observer,{protocol=2,encoding="cp936-hex",capture=true,
      publicationSession=data.publicationSession,publicationSequence=data.publicationSequence,
      id=session..":"..sequence,sourceId=hex(session..":"..sequence),channel=item.channel,
      who=hex(who),orig=hex(item.body),body=item.body,direction=direction,
      recipient=hex(recipient),shard=hex(shard),session=hex(loginSession),kind=kind,
      capturedAtMs=capturedAtMs,gameSession=loginSession,nativeStyle=nativeStyleKey,nativeClass=explicitClass})
  end
end
-- Only needed if the local logging API explicitly fails while binding. Rows
-- never leave memory or cross a pause, publisher change or snapshot change.
local bindQueue
local function drainBound()
  local waiting=bindQueue
  if not waiting then return end
  if data.capture~=true or waiting.revision~=data.revision or waiting.publisher~=data.publicationSession
    or waiting.stamp~=data.publicationSequence then bindQueue=nil;return end
  if boundRevision~=data.revision or boundPublisher~=data.publicationSession then return end
  bindQueue=nil;for _,item in ipairs(waiting) do writePayload(item) end
end
local function emit(item)
  if data.capture~=true then boundRevision,boundPublisher,bindQueue=nil,nil,nil;writePayload(item);return end
  -- A restarted helper tails at EOF. Bind the publication before its first
  -- payload even if capture stayed enabled throughout the helper restart.
  if boundRevision==nil or boundRevision~=data.revision or boundPublisher~=data.publicationSession then
    local receipt=reportSession()
    if receipt==nil then return end -- an invalid publication cannot bind any payload
    if not receipt then
      if not bindQueue or bindQueue.revision~=data.revision or bindQueue.publisher~=data.publicationSession
        or bindQueue.stamp~=data.publicationSequence then
        bindQueue={revision=data.revision,publisher=data.publicationSession,stamp=data.publicationSequence}
      end
      if #bindQueue<64 and #item.body>0 and #item.body<=8000 then bindQueue[#bindQueue+1]=item
      else failure("session_queue") end
      return
    end
  end
  if bindQueue then drainBound() end
  writePayload(item)
end
-- A slot is the first observation, not the time when its pairing completes.
-- Drain only a decided prefix so a later ready event can never steal its place.
local pairing={queue={},window=500,capacity=256,time=0}
local flushProgress
function pairing.opposite(first,second)
  return not first.ready and not second.ready and first.source~=second.source
    and first.envelope==second.envelope and first.gameSession==second.gameSession
    and math.abs(first.time-second.time)<pairing.window
end
function pairing.projected(first,second)
  return not first.noProjection and not second.noProjection and first.body~=second.body
    and (first.pairBody==second.body or second.pairBody==first.body) and pairing.opposite(first,second)
end
function pairing.projection(first)
  for index=2,#pairing.queue do
    local other=pairing.queue[index]
    if pairing.projected(first,other) then
      local plain,rich=first,other
      if first.pairBody==other.body then plain,rich=other,first end
      -- The same label can represent different rendered objects (e.g. item
      -- and medal). Do not consume an ambiguous plain event as a weak echo.
      for _,rival in ipairs(pairing.queue) do
        if rival.body~=rich.body and pairing.projected(plain,rival) then plain.noProjection=true;break end
      end
      if not plain.noProjection then return index end
      if plain==first then return end
    end
  end
end
function pairing.resolve(first,second)
  local result=first.source=="rich" and first or second
  result.capturedAtMs=first.capturedAtMs;result.time=first.time;result.ready=true
  return result
end
local function flush(force,time,login)
  time=time or now()
  -- A reset clock or a different login seals the old window without sorting
  -- its contents by time. Ordinary same-login Feed revisions do not seal it.
  force=force or time<pairing.time or login~=nil and pairing.login~=nil and login~=pairing.login
  pairing.time=time;if login~=nil then pairing.login=login end
  local queue=pairing.queue
  while queue[1] do
    local first=queue[1]
    if not first.ready and not force and time-first.time<pairing.window then break end
    local index=not first.ready and pairing.projection(first)
    if index then
      local other=queue[index]
      -- An exact event may still arrive for the younger endpoint after the
      -- older one expires. Keep weak pairs provisional until both close.
      if not force and time-other.time<pairing.window then break end
      table.remove(queue,index);first=pairing.resolve(first,other)
    end
    table.remove(queue,1);emit(first)
  end
end
Global("CBReturnFlushCapture",function()
  flush(true);if flushProgress then flushProgress(true) end
  currentGameSession();persistCaptureState()
end)
local function accept(item,time,login)
  time=time or ((item.capturedAtMs or 0)>0 and item.capturedAtMs or clock)
  login=login or item.gameSession;item.time=time
  flush(false,time,login)
  local queue=pairing.queue
  if not item.ready then
    for index,other in ipairs(queue) do
      if other.body==item.body and pairing.opposite(other,item) then
        queue[index]=pairing.resolve(other,item);flush(false,time,login);return
      end
    end
  end
  -- Under pressure keep an undecided oldest event as independent rather than
  -- guess a weak pairing. Both the queue and the strict <500 ms match stay bounded.
  if #queue>=pairing.capacity then emit(table.remove(queue,1)) end
  queue[#queue+1]=item
  flush(false,time,login)
end
local function ordered(item)
  local login=eventGameSession or currentGameSession()
  item.ready=true;item.gameSession=item.gameSession or login
  accept(item,now(),login)
end
local function identity(p,source,body,pairBody,spans,capturedAtMs)
  local channel=tonumber(p.chatType) or -1
  if channel~=math.floor(channel) or math.abs(channel)>999999999 then channel=-1 end
  local who=text(p.sender)
  -- Native ChatLog maps these public constants to NPC/system categories.
  -- Unknown player channel numbers stay untouched.
  if _G.CHAT_TYPE_ASK~=nil and channel==_G.CHAT_TYPE_ASK then channel=-10006
  elseif _G.CHAT_TYPE_NOTICE~=nil and channel==_G.CHAT_TYPE_NOTICE then channel=-10002
  elseif _G.CHAT_TYPE_DEBUG~=nil and channel==_G.CHAT_TYPE_DEBUG then channel=-10112
  elseif _G.CHAT_TYPE_EMOTE~=nil and channel==_G.CHAT_TYPE_EMOTE then channel=-10001 end
  local kind=messageKind(channel)
  if _G.CHAT_TYPE_WHISPER~=nil and channel==_G.CHAT_TYPE_WHISPER then kind="whisper" end
  -- Echoes may omit sender, but recipient is never the sender's identity.
  -- Resolve only a confirmed personal player echo, through the public API.
  if who=="" and p.isEcho==true and (kind=="player" or kind=="whisper") and data.capture
    and type(avatar)=="table" and type(avatar.GetId)=="function"
    and type(object)=="table" and type(object.GetName)=="function" then
    local ok,name=pcall(function() local id=avatar.GetId();return id~=nil and text(object.GetName(id)) or "" end)
    if ok then who=boundedText(name) end
  end
  local envelope=tostring(channel).."\30"..who.."\30"..text(p.recipient).."\30"..tostring(p.isEcho==true)
  if channel<=-10003 and channel>=-10006 then envelope="npc:"..channel.."\30"..who end
  local shard=kind=="whisper" and p.isEcho==true and recipientShard(p) or boundedText(p.shard)
  local nativeStyleKey=nil
  if data.capture and kind=="whisper" and type(family)=="table" and type(avatar)=="table"
    and type(avatar.GetId)=="function" and type(family.IsExist)=="function" and type(family.GetSpouseName)=="function" then
    local ok,matched=pcall(function()
      local id=avatar.GetId()
      if family.IsExist(id)~=true then return false end
      local spouse=text(family.GetSpouseName(id))
      return spouse~="" and (spouse==who or spouse==text(p.recipient))
    end)
    if ok and matched then nativeStyleKey="players_spouse" end
  end
  return {channel=channel,who=who,body=body,source=source,pairBody=pairBody,spans=spans,capturedAtMs=capturedAtMs,
    nativeStyle=nativeStyleKey,
    gameSession=eventGameSession or currentGameSession(),
    direction=(kind=="player" or kind=="whisper") and (p.isEcho==true and "out" or "in") or "none",
    recipient=boundedText(p.recipient),shard=shard,senderUnique=scalarId(p.senderUniqueId),
    recipientUnique=scalarId(p.recipientUniqueId),kind=kind,envelope=envelope}
end
local function plain(p,capturedAtMs)
  if type(p)~="table" then return end
  local body=text(p.msg)
  if body~="" then accept(identity(p,"plain",body,nil,nil,capturedAtMs)) end
end
local function rich(p,capturedAtMs)
  if type(p)~="table" or type(p.messages)~="table" then return end
  local indices={}
  for index in pairs(p.messages) do if type(index)=="number" and index>=0 and index==math.floor(index) then indices[#indices+1]=index end end
  table.sort(indices)
  -- Compare plain echoes with the exact text/object-name projection, without
  -- our added item/medal labels. Object presence is not pairing evidence.
  local parts,pairParts,spans,size={},{},{},0
  local function append(value,pairValue)
    parts[#parts+1]=value;pairParts[#pairParts+1]=pairValue or value;size=size+#value
  end
  for _,index in ipairs(indices) do
    local part=p.messages[index]
    if type(part)=="table" then
      if part.text then append(text(part.text)) end
      for _,kind in ipairs({"item","medal"}) do
        if part[kind] then
          local ok,value=pcall(function() return part[kind]:GetText() end)
          if ok then
            local label=kind=="item" and itemOpen or medalOpen
            local name=text(value)
            local formatted=label..name..objectClose
            if #spans<32 then
              local itemId,world,play="0","0","0"
              itemId,world,play=itemLink(part[kind],kind=="medal")
              spans[#spans+1]={start=size+1,length=#formatted,
                color=kind=="item" and itemColor(part[kind]) or "00000000",
                itemId=itemId,world=world,play=play,objectKind=kind=="medal" and itemId~="0" and 2 or nil}
            end
            append(formatted,name)
          else failure("object_text") end
        end
      end
    end
  end
  local body=table.concat(parts)
  if body~="" then accept(identity(p,"rich",body,table.concat(pairParts),spans,capturedAtMs)) end
end
local function emote(p,capturedAtMs)
  if type(p)~="table" then return end
  local body=text(p.text);if body=="" then return end
  local who=""
  if object and object.GetName and p.id then local ok,value=pcall(object.GetName,p.id);if ok then who=text(value) end end
  -- -10001 and -10002 are internal event categories, not official CHAT_TYPE values.
  ordered({channel=-10001,who=who,body=body,capturedAtMs=capturedAtMs})
end
local function notice(p,capturedAtMs)
  if type(p)~="table" then return end
  local body=text(p.msg);if body~="" then ordered({channel=-10002,who="GM",body=body,capturedAtMs=capturedAtMs}) end
end

-- sysChatChannel names are the native ChatLog categories. Important warning/
-- error suffixes take precedence; unknown system categories never become player chat.
local function category(name)
  name=type(name)=="string" and name:lower() or ""
  if name:find("error",1,true) then return -10113 end
  if name:find("warning",1,true) then return -10112 end
  -- Keep the native notice style instead of falling back to white system text.
  if name=="system_notice" or name:match("^system_notice_") then return -10002 end
  if name:match("^astral_") then return -10201 end
  if name:match("^combat_") or name=="combat" then return -10200 end
  if name:match("^npc_") then
    if name:find("ask",1,true) then return -10006 end
    if name:find("tell",1,true) or name:find("whisper",1,true) then return -10005 end
    return -10003
  end
  if name:match("^system_bank_") then return -10109 end
  local kinds={
    {"friends",-10103},{"exchange",-10104},{"quests",-10105},
    {"party",-10106},{"matchmaking",-10106},{"raid",-10107},
    {"guild",-10108},{"mentor",-10110},{"useraddon",-10111},
    {"items",-10102},{"money",-10101},{"progress",-10101},
  }
  for _,entry in ipairs(kinds) do
    if name=="system_"..entry[1] or name:match("^system_"..entry[1].."_") then return entry[2] end
  end
  return -10100
end
local combatCount,combatDropped=0,0
local recentSystem={}
-- Exact native handlers confirmed in the installed ChatLog modules. Enhanced
-- events without a matching native handler retain their existing fallback.
local sourceStyles={
  ["item-taken"]="system_items_avatar",["item-dropped"]="system_items_avatar",
  ["party-item"]="system_items_groupmate",["currency"]="system_notice",
  ["quest-received"]="system_quests_notice",questComplete="system_quests_notice",
  questDiscard="system_quests_warning",questAbandon="system_quests_warning",questFail="system_quests_warning",
  ["medal-finished"]="system_notice",["rep-level"]="system_notice",
  ["friend-online"]="system_friends",["friend-added"]="system_friends",["friend-removed"]="system_friends",
  ["guild-online"]="system_guild_notice",["guild-kicked"]="system_guild_notice",
  ["group-added"]="system_party_notice",["group-removed"]="system_party_notice",
  ["delivery-failed"]="system_error",["chat-alt"]="system_warning",
}
local function duplicateSystem(channel,who,body,source,loginSession,explicitClass)
  local time=now()
  local keep,duplicate={},false
  for _,entry in ipairs(recentSystem) do
    if time>=entry.time and time-entry.time<500 then
      if not duplicate and source and entry.source and source~=entry.source and channel==entry.channel and who==entry.who and body==entry.body and loginSession==entry.gameSession
        and (not explicitClass or explicitClass==entry.nativeClass) then
        duplicate=true
      else keep[#keep+1]=entry end
    end
  end
  if not duplicate then keep[#keep+1]={channel=channel,who=who,body=body,source=source,time=time,gameSession=loginSession,nativeClass=explicitClass} end
  while #keep>128 do table.remove(keep,1) end
  recentSystem=keep
  return duplicate
end
local function originalEvent(channel,who,body,capturedAtMs,spans,source,loginSession,nativeStyleKey,explicitClass)
  if channel<=-10200 and channel>=-10299 and data.capture then
    if combatCount>=8 then combatDropped=combatDropped+1;return end
    combatCount=combatCount+1
  end
  loginSession=loginSession or eventGameSession or currentGameSession()
  explicitClass=nativeClass(explicitClass,channel)
  -- Already emitted plain generic text cannot be upgraded in place. Preserve
  -- a later verified class instead of silently dropping richer native data.
  -- If the richer row arrived first, its unstyled generic echo is still deduped.
  if data.capture and duplicateSystem(channel,who or "",body or "",source,loginSession,explicitClass) then return end
  local item={channel=channel,who=who or "",body=body or "",capturedAtMs=capturedAtMs,spans=spans,gameSession=loginSession,
    nativeStyle=nativeFilter(nativeStyleKey) or sourceStyles[source],nativeClass=nativeClass(explicitClass,channel)}
  if channel<=-10003 and channel>=-10006 and data.capture then
    item.source=source or "unit"
    item.envelope="npc:"..channel.."\30"..item.who
    accept(item)
  else ordered(item) end
end
local function unitMessage(p,capturedAtMs)
  if type(p)~="table" then return end
  local channel=p.isWhisper==true and -10005 or -10003
  if not data.capture then originalEvent(channel,"","",capturedAtMs);return end
  local body=text(p.message)
  if body~="" then originalEvent(channel,text(p.name),body,capturedAtMs,nil,"unit") end
end

-- These are separate native ChatLog event families, not client-message formats.
-- TAKEN and DROPPED determine direction; actionType is only the acquisition/loss
-- reason. Subscribe to documented personal events, never container changes.
local takenPrefix=string.char(0xC4,0xE3,0xBB,0xF1,0xB5,0xC3,0xC1,0xCB,0x20)
local currencyPrefix=string.char(0xBB,0xF5,0xB1,0xD2,0xB1,0xE4,0xB6,0xAF,0xA3,0xBA)
local questPrefix=string.char(0xC4,0xE3,0xD2,0xD1,0xBD,0xD3,0xC8,0xA1,0xD0,0xC2,0xC8,0xCE,0xCE,0xF1,0xA3,0xBA)
-- Match native WrapItemObjectLink: this is the event's item object, not an
-- inventory scan or an inferred pickup delta. Event payloads have no count field.
local function itemQuantity(value)
  if not itemLib or type(itemLib.GetStackInfo)~="function" then return "" end
  local ok,count=pcall(function()
    local id=value:GetId();if not exactInteger(id,1) then return nil end
    local info=itemLib.GetStackInfo(id)
    return type(info)=="table" and info.count or nil
  end)
  if not ok or not exactInteger(count,2) then return "" end
  return "\161\193"..string.format("%.0f",count).."\188\254"
end
local function nativeInteger(value,format)
  if common and type(common.FormatInt)=="function" then
    local ok,label=pcall(function() return text(common.FormatInt(value,format)) end)
    if ok and #label<=128 and label~="" and not label:match("^%s*$") and not label:find("[<>%c]") then return label end
  end
  return string.format("%.0f",value)
end
local reasonLabel,itemWording
local function itemTaken(p,capturedAtMs)
  if type(p)~="table" then return end
  if not data.capture then originalEvent(-10102,"","",capturedAtMs);return end
  local ok,name=pcall(function() return text(p.itemObject:GetText()) end)
  if not ok or name=="" or name:match("^%s*$") then failure("taken_item_text");return end
  local label=itemOpen..name..objectClose
  local itemId,world,play=itemLink(p.itemObject)
  local prefix,suffix=itemWording(true,p.actionType,takenPrefix)
  local spans={{start=#prefix+1,length=#label,color=itemColor(p.itemObject),
    itemId=itemId,world=world,play=play}}
  originalEvent(-10102,"",prefix..label..itemQuantity(p.itemObject)..suffix,capturedAtMs,spans,"item-taken")
end
local function currencyChanged(p,capturedAtMs)
  if type(p)~="table" then return end
  if not data.capture then originalEvent(-10101,"","",capturedAtMs);return end
  -- isVisible is an optional defensive extension, not an SDK field or a
  -- documented login-sync flag. Missing is accepted; explicit false/invalid is not.
  if p.isVisible~=nil and p.isVisible~=true then return end
  if not exactInteger(type(p.delta)=="number" and math.abs(p.delta) or nil,0) or p.delta==0 then return end
  local ok,info=pcall(function() return p.id:GetInfo() end)
  if not ok or type(info)~="table" then failure("currency_info");return end
  -- Match native ChatLog coupon/guild exclusions. Never enumerate currencies
  -- at startup or infer gains from balances: direction/amount use this delta.
  local guild=_G.ENUM_CURRENCY_STORAGE_GUILD
  if info.isCoupon or (guild~=nil and info.storage==guild)
    or info.sysStorage=="ENUM_CURRENCY_STORAGE_GUILD" then return end
  local name=text(info.name)
  if name=="" or name:match("^%s*$") then failure("currency_name");return end
  local body=currencyPrefix..name.." "..(p.delta>0 and "+" or "-")..nativeInteger(math.abs(p.delta),"%d")
  -- The event supplies only a delta; the documented getter returns a table
  -- with the current value. Snapshot just this live currency once, as native
  -- ScriptCommonMessages does; refreshes must never recalculate old balances.
  if avatar and type(avatar.GetCurrencyValue)=="function" then
    local found,value=pcall(avatar.GetCurrencyValue,p.id)
    if found and type(value)=="table" and exactInteger(value.value,0) then
      body=body.."\163\172\207\214\211\208\202\253\193\191\206\170"..string.format("%.0f",value.value)
      -- Use the live personal limit, never the resource's static maxValue.
      -- Custom mode changes a private template, not the documented units.
      if not info.hideMaxValue and exactInteger(value.maxValue,0) then
        body=body.."\163\172\201\207\207\222\206\170"..string.format("%.0f",value.maxValue)
      end
      body=body.."\161\163"
    end
  end
  originalEvent(-10101,"",body,capturedAtMs,nil,"currency")
end
local function questReceived(p,capturedAtMs)
  if type(p)~="table" then return end
  if not data.capture then originalEvent(-10105,"","",capturedAtMs);return end
  if p.questId==nil or not avatar or type(avatar.GetQuestInfo)~="function" then return end
  local ok,name=pcall(function()
    local info=avatar.GetQuestInfo(p.questId)
    if type(info)~="table" or info.name==nil then return "" end
    -- SDK: GetQuestInfo().name is ValuedText, not WString. The public conversion
    -- keeps visible characters only; do not pass its formatting to our reader.
    return text(info.name:ToWString())
  end)
  if not ok or name=="" or name:match("^%s*$") then failure("quest_name");return end
  originalEvent(-10105,"",questPrefix..name,capturedAtMs,nil,"quest-received")
end

local L={
  bestFriendOnline="\214\191\211\209\201\207\207\223\163\186",
  bestFriendOffline="\214\191\211\209\207\194\207\223\163\186",
  mobileFriend="\163\168\210\198\182\175\182\203\163\169",
  guildSelfLeft="\192\235\191\170\193\203\185\171\187\225\161\163",
  guildWasKicked="\177\187",
  guildKickedBy="\210\198\179\246\185\171\187\225\161\163",
  guildNoLongerMember="\210\209\192\235\191\170\185\171\187\225\161\163",
  bonusPrefix="\198\228\214\208\186\236\192\251",
  pointsEnd="\181\227\161\163",
  repTotal="\181\177\199\176\201\249\205\251\206\170",
  soulPoints="\181\227\193\233\187\234\190\173\209\233\161\163",
  lost="\196\227\202\167\200\165\193\203\032",
  money="\199\174\177\210\177\228\182\175\163\186",
  gold="\189\240\177\210",silver="\210\248\177\210",copper="\205\173\177\210",
  moneySeparator="\163\172",moneyAnd="\186\205\032",
  apprenticeIncome="\180\211\209\167\205\189\180\166\187\241\181\195\163\186",
  sentenceEnd="\161\163",
  partyLoot="\182\211\211\209\187\241\181\195\163\186",
  unknownMate="\182\211\211\209",
  questReady="\200\206\206\241\191\201\189\187\184\182\163\186",
  questUnready="\200\206\206\241\201\208\206\180\180\239\177\234\163\186",
  questComplete="\200\206\206\241\210\209\189\187\184\182\163\186",
  questFail="\200\206\206\241\202\167\176\220\163\186",
  questDiscard="\200\206\206\241\210\209\183\197\198\250\163\186",
  questAbandon="\200\206\206\241\210\209\177\187\210\198\179\253\163\186",
  questProgress="\200\206\206\241\189\248\182\200\163\186",
  questTimer="\207\222\202\177\200\206\206\241\163\186",
  remaining="\202\163\211\224\032",
  seconds="\032\195\235",
  medal="\205\234\179\201\179\201\190\205\163\186",
  friendOnline="\186\195\211\209\201\207\207\223\163\186",
  friendOffline="\186\195\211\209\207\194\207\223\163\186",
  friendAdd="\210\209\204\237\188\211\186\195\211\209\163\186",
  friendRemove="\210\209\201\190\179\253\186\195\211\209\163\186",
  guildOnline="\185\171\187\225\201\207\207\223\163\186",
  guildOffline="\185\171\187\225\207\194\207\223\163\186",
  guildAlt="\185\171\187\225\179\201\212\177\199\208\187\187\189\199\201\171\163\186",
  guildShadow="\185\171\187\225\179\201\212\177\189\246\193\196\204\236\212\218\207\223\163\186",
  guildJoin="\188\211\200\235\185\171\187\225\163\186",
  guildLeave="\192\235\191\170\185\171\187\225\163\186",
  groupJoin="\188\211\200\235\182\211\206\233\163\186",
  groupLeave="\192\235\191\170\182\211\206\233\163\186",
  rep="\201\249\205\251\177\228\182\175\163\186",
  repLevel="\201\249\205\251\181\200\188\182\184\252\208\194\163\186",
  exp="\190\173\209\233\177\228\182\175\163\186",
  source="\032\192\180\212\180\163\186",
  Loot="\181\244\194\228",
  Quest="\200\206\206\241",
  QuestAbandon="\183\197\198\250\200\206\206\241",
  Spell="\188\188\196\220",
  Vendor="\201\204\200\203",
  Craft="\214\198\212\236",
  Mail="\211\202\188\254",
  Drop="\182\170\198\250",
  SelfAnnihilation="\181\189\198\218",
  Money="\199\174\177\210\178\217\215\247",
  Box="\207\228\215\211",
  RuneCombine="\183\251\206\196\186\207\179\201",
  SkilledItemGeneration="\214\198\215\247",
  AuctionBet="\197\196\194\244\190\186\188\219",
  AuctionCreate="\197\196\194\244\201\207\188\220",
  AuctionBuyout="\197\196\194\244\214\177\185\186",
  Other="\198\228\203\251",
  CurrencyExchange="\187\245\177\210\182\210\187\187",
  Mentor="\181\188\202\166",
  ItemMall="\201\204\179\199",
  slot="\215\176\177\184\192\184\032\035",
  HELM="\205\183\191\248",
  ARMOR="\187\164\188\215",
  PANTS="\191\227\215\211",
  BOOTS="\208\172\215\211",
  MANTLE="\188\231\188\215",
  GLOVES="\202\214\204\215",
  BRACERS="\187\164\205\243",
  BELT="\209\252\180\248",
  RING1="\189\228\214\184\210\187",
  RING2="\189\228\214\184\182\254",
  EARRING1="\182\250\187\183\210\187",
  EARRING2="\182\250\187\183\182\254",
  NECKLACE="\207\238\193\180",
  CLOAK="\197\251\183\231",
  SHIRT="\179\196\210\194",
  MAINHAND="\214\247\202\214",
  OFFHAND="\184\177\202\214",
  RANGED="\212\182\179\204",
  AMMO="\181\175\210\169",
  TABARD="\185\171\187\225\213\189\197\219",
  TRINKET="\202\206\198\183",
  BAG="\177\179\176\252",
  deliveryFail="\207\251\207\162\206\180\203\205\180\239\163\186",
  muted="\189\251\209\212",
  muteRemaining="\163\168\202\163\211\224\032",
  muteUnknown="\163\168\206\180\204\225\185\169\202\163\211\224\202\177\179\164\163\169",
  days="\204\236",hours="\208\161\202\177",minutes="\183\214",secondUnit="\195\235",
  closingParen="\163\169",
  alt="\203\189\193\196\215\170\183\162\214\193\189\199\201\171\163\186",
}

local function optionEnabled(name)
  return type(data.notifications)=="table" and data.notifications[name]==true
end
local function gate(p,channel,stamp,option)
  if type(p)~="table" then return true end
  if not data.capture then originalEvent(channel,"","",stamp);return true end
  return option~=nil and not optionEnabled(option)
end
reasonLabel=function(actionType)
  if type(actionType)~="string" then return "" end
  local suffix=actionType:match("^ENUM_TakeItemActionType_([%w]+)$")
  return suffix and L[suffix] and (L.source..L[suffix]) or ""
end
-- Native TakeItem selects its sentence by BOTH event and actionType.
-- Spell removal is item use, not a generic loss with "source: skill".
-- Keep unknown reasons on the readable fallback instead of guessing an action.
local itemActions={
  usedItem="\196\227\202\185\211\195\193\203\163\186",
  boughtItem="\196\227\185\186\194\242\193\203\163\186",
  soldItem="\196\227\179\246\202\219\193\203\163\186",
  discardedItem="\196\227\182\170\198\250\193\203\163\186",
  expiredItem="\206\239\198\183\210\209\181\189\198\218\163\186",
  questRemovedItem="\183\197\198\250\200\206\206\241\163\172\210\198\179\253\193\203\163\186",
}
local itemLossActions={Spell="usedItem",Vendor="soldItem",Drop="discardedItem",SelfAnnihilation="expiredItem",
  QuestAbandon="questRemovedItem"}
itemWording=function(gained,actionType,fallback)
  local action=type(actionType)=="string" and actionType:match("^ENUM_TakeItemActionType_([%w]+)$") or nil
  local key
  if gained then key=action=="Vendor" and "boughtItem" or nil
  elseif action then key=itemLossActions[action] end
  if key then return itemActions[key],L.sentenceEnd end
  return fallback,reasonLabel(actionType)
end
-- Native ScriptCommonUtility uses shared state/Common money resources. Only
-- reuse the documented public resource/ValuedText surface; ChatLog's addon
-- sentence resources are private to that addon and are not read here.
local function officialMoneyAmount(gold,silver,copper)
  if not common or type(common.GetStateRelatedTextGroup)~="function"
    or type(common.CreateValuedText)~="function" then return nil end
  local ok,result=pcall(function()
    local group=common.GetStateRelatedTextGroup("Common",true)
    if not group then return nil end
    local function resource(key)
      if not group:HasText(key) then return nil end
      return group:GetText(key)
    end
    local format=resource("MoneyComplex")
    if not format then return nil end
    local vt=common.CreateValuedText()
    vt:SetFormat(format)
    local components={}
    local function component(key,parameter,digits)
      if digits=="" then return true end
      local template=resource(key)
      if not template then return false end
      local value=common.CreateValuedText()
      value:SetFormat(template)
      value:SetVal("__money_component",digits)
      local rendered=text(value:ToWString())
      -- An icon may disappear when flattened to text. Never accept a bare
      -- number as a readable denomination, or a changed/truncated amount.
      if #rendered>512 or rendered:find("[<>%c]") then return false end
      local before,number,after=rendered:match("^(.-)(%d+)(.-)$")
      if number~=digits or after:find("%d") or (before..after):gsub("[%s%p]","")=="" then return false end
      components[#components+1]=rendered
      vt:SetVal(parameter,value)
      return true
    end
    if not component("MoneyGold","__money_gold",gold)
      or not component("MoneySilver","__money_silver",silver)
      or not component("MoneyCopper","__money_copper",copper)
      or #components==0 then return nil end
    if gold~="" and silver~="" then
      local separator=resource("MoneySilverSeparator")
      if not separator then return nil end
      vt:SetVal("__silver_sep",separator)
    end
    if copper~="" and (gold~="" or silver~="") then
      local separator=resource("MoneyCopperSeparator")
      if not separator then return nil end
      vt:SetVal("__copper_sep",separator)
    end
    local rendered=text(vt:ToWString())
    if rendered=="" or #rendered>1600 or rendered:find("[<>%c]") then return nil end
    -- Every active denomination must survive the outer template once. This
    -- also rejects missing references and accidental repeated components.
    local remaining=rendered
    for _,value in ipairs(components) do
      local first,last=remaining:find(value,1,true)
      if not first then return nil end
      remaining=remaining:sub(1,first-1)..remaining:sub(last+1)
    end
    if remaining:find("%d") then return nil end
    return rendered
  end)
  return ok and result or nil
end
-- Native money is expressed in copper: 100 copper = 1 silver and 100 silver
-- = 1 gold. Split the exact decimal digits instead of multiplying a rounded
-- quotient back: safe integer values near 2^53 must keep their final copper.
-- Reuse this for both live money deltas and CLIENT_DATA_PARAM_MONEY values.
local function moneyAmount(amount)
  if not exactInteger(type(amount)=="number" and math.abs(amount) or nil,0) then return nil end
  local sign=amount<0 and "-" or ""
  local digits=string.format("%.0f",math.abs(amount))
  if #digits<5 then digits=string.rep("0",5-#digits)..digits end
  local gold=digits:sub(1,-5):gsub("^0+","")
  local silver=digits:sub(-4,-3):gsub("^0+","")
  local copper=digits:sub(-2):gsub("^0+","")
  local official=officialMoneyAmount(gold,silver,copper)
  if official then return sign..official end
  -- Keep existing coverage when shared resources are absent or icon-only.
  local parts={}
  if gold~="" then parts[#parts+1]=gold.." "..L.gold end
  if silver~="" then parts[#parts+1]=silver.." "..L.silver end
  if copper~="" then parts[#parts+1]=copper.." "..L.copper end
  if #parts==0 then return "0 "..L.copper end
  if #parts==1 then return sign..parts[1] end
  local last=table.remove(parts)
  return sign..table.concat(parts,L.moneySeparator)..L.moneyAnd..last
end
local function eventItem(p,stamp,prefix,source,party)
  if gate(p,-10102,stamp,party and "partyLoot" or nil) then return end
  local ok,name=pcall(function() return text(p.itemObject:GetText()) end)
  if not ok or name=="" or name:match("^%s*$") then failure("item_text");return end
  local who=""
  if party then
    who=L.unknownMate
    if p.playerId~=nil and object and type(object.GetName)=="function" then
      local found,value=pcall(object.GetName,p.playerId);if found and text(value)~="" then who=text(value) end
    end
  end
  local label=itemOpen..name..objectClose
  local itemId,world,play=itemLink(p.itemObject)
  local suffix=reasonLabel(p.actionType)
  if not party then prefix,suffix=itemWording(false,p.actionType,prefix) end
  local spans={{start=#prefix+1,length=#label,color=itemColor(p.itemObject),itemId=itemId,world=world,play=play}}
  originalEvent(-10102,who,prefix..label..itemQuantity(p.itemObject)..suffix,stamp,spans,source)
end
local function moneyEvent(p,stamp,sign,party)
  if gate(p,-10101,stamp,party and "partyLoot" or nil) then return end
  if not exactInteger(p.money,0) or p.money==0 then return end
  local who=""
  if party then
    who=L.unknownMate
    if p.playerId~=nil and object and type(object.GetName)=="function" then
      local ok,value=pcall(object.GetName,p.playerId);if ok and text(value)~="" then who=text(value) end
    end
  end
  local amount=moneyAmount(p.money)
  if not amount then return end
  local body=L.money..(sign>0 and "+" or "-")..amount..reasonLabel(p.actionType)
  -- Confirmed native incoming Mentor text describes the apprentice as payer.
  -- Do not guess this perspective for spending or another group member.
  if not party and sign>0 and p.actionType=="ENUM_TakeItemActionType_Mentor" then
    body=L.apprenticeIncome..amount..L.sentenceEnd
  end
  originalEvent(-10101,who,body,stamp,nil,"money-"..sign,nil,party and "system_money_groupmate" or "system_money_avatar")
end
local function questName(id)
  if id==nil or not avatar or type(avatar.GetQuestInfo)~="function" then return "" end
  local ok,value=pcall(function()
    local info=avatar.GetQuestInfo(id)
    return type(info)=="table" and info.name and text(info.name:ToWString()) or ""
  end)
  return ok and value or ""
end
local function questState(p,stamp,status)
  if gate(p,-10105,stamp) then return end
  local name
  if status=="questDiscard" or status=="questAbandon" then name=text(p.name)
  else
    if p.questId==nil then return end
    name=questName(p.questId)
  end
  if status=="questReady" then
    if not avatar or type(avatar.GetQuestProgress)~="function" then return end
    local ok,info=pcall(avatar.GetQuestProgress,p.questId)
    if not ok or type(info)~="table" then return end
    if _G.QUEST_READY_TO_RETURN~=nil and info.state==_G.QUEST_READY_TO_RETURN then status="questReady"
    elseif _G.QUEST_IN_PROGRESS~=nil and info.state==_G.QUEST_IN_PROGRESS then status="questUnready"
    else return end
  end
  originalEvent(-10105,"",L[status]..name,stamp,nil,status)
end
-- Per-object coalescing limits noisy progress. Keys remain bounded in memory,
-- are never written to the config, and have no effect on lifecycle events.
local progressUpdates={}
local function progressEvent(key,channel,body,stamp,source)
  key=(eventGameSession or currentGameSession())..":"..key
  local time=now()
  local previous=progressUpdates[key]
  if previous and previous.body==body and not previous.pending then return end
  if previous and time>=previous.time and time-previous.time<2000 then
    previous.pending={channel=channel,body=body,stamp=stamp,source=source,gameSession=eventGameSession or currentGameSession()}
    return
  end
  if not previous then
    local size=0;for _ in pairs(progressUpdates) do size=size+1 end
    if size>=128 then progressUpdates={} end
  end
  progressUpdates[key]={time=time,body=body}
  originalEvent(channel,"",body,stamp,nil,source)
end
flushProgress=function(force)
  if not data.capture or not optionEnabled("progress") then progressUpdates={};return end
  local time=now()
  for _,entry in pairs(progressUpdates) do
    if entry.pending and (force or time<entry.time or time-entry.time>=2000) then
      local item=entry.pending;entry.pending=nil;entry.time=time
      if item.body~=entry.body then
        entry.body=item.body;originalEvent(item.channel,"",item.body,item.stamp,nil,item.source,item.gameSession)
      end
    end
  end
end
local function questObjective(p,stamp)
  if gate(p,-10105,stamp,"progress") then return end
  if p.objectiveId==nil or not avatar or type(avatar.GetQuestObjectiveInfo)~="function" then return end
  local ok,info=pcall(avatar.GetQuestObjectiveInfo,p.objectiveId)
  if not ok or type(info)~="table" or info.isInternal then return end
  local body=L.questProgress..text(info.name)
  if info.showCounterValue==true and exactInteger(info.progress,0) and exactInteger(info.required,0) then
    body=body.." "..string.format("%.0f/%.0f",info.progress,info.required)
  end
  if body==L.questProgress then return end
  progressEvent("objective:"..tostring(p.objectiveId),-10105,body,stamp,"quest-objective")
end
local function questTimer(p,stamp)
  if gate(p,-10105,stamp,"progress") then return end
  if p.questId==nil or not exactInteger(p.timeLeftMs,0) then return end
  local body=L.questTimer..questName(p.questId).." "..L.remaining..math.ceil(p.timeLeftMs/1000)..L.seconds
  -- Key does not use tostring(userdata), which would not be a stable resource key.
  progressEvent("quest-timer:"..questName(p.questId),-10105,body,stamp,"quest-timer")
end
local function medalFinished(p,stamp,member)
  if gate(p,-10100,stamp,member and "social" or nil) then return end
  if not exactInteger(p.id,1) or not medalsLib or type(medalsLib.GetMedalInfo)~="function" then return end
  local ok,info=pcall(medalsLib.GetMedalInfo,p.id)
  if not ok or type(info)~="table" then return end
  local name=text(info.name);if name=="" then return end
  local label=medalOpen..name..objectClose
  local id,world,play="0","0","0"
  -- The documented medal event itself supplies this medal identity.
  if mission and type(mission.GetWorldTimeMs)=="function" and type(mission.GetPlayTimeMs)=="function" then
    local success,w,pt=pcall(function() return mission.GetWorldTimeMs(),mission.GetPlayTimeMs() end)
    if success and exactInteger(w,0) and exactInteger(pt,0) and w>=pt then
      id,world,play=string.format("%.0f",p.id),string.format("%.0f",w),string.format("%.0f",pt)
    end
  end
  local spans={{start=#L.medal+1,length=#label,color="00000000",itemId=id,world=world,play=play,objectKind=id~="0" and 2 or nil}}
  originalEvent(-10100,member and text(p.avatarName) or "",L.medal..label,stamp,spans,"medal-finished")
end
local function namedSocial(p,stamp,channel,label,source,field)
  if gate(p,channel,stamp,"social") then return end
  local name=text(p[field or "name"]);if name=="" then return end
  originalEvent(channel,"",L[label]..name,stamp,nil,source)
end
local function friendOnline(p,stamp)
  if gate(p,-10103,stamp,"social") then return end
  if social and type(social.IsFriendListLoaded)=="function" then
    local ok,loaded=pcall(social.IsFriendListLoaded);if not ok or not loaded then return end
  end
  if type(p.isOnline)~="boolean" then return end
  local name=text(p.name);if name=="" then return end
  local best=false
  if p.id~=nil and social and type(social.GetFriendInfo)=="function" then
    local ok,info=pcall(social.GetFriendInfo,p.id)
    best=ok and type(info)=="table" and info.isBestFriend==true
  end
  local label=best and (p.isOnline and L.bestFriendOnline or L.bestFriendOffline)
    or (p.isOnline and L.friendOnline or L.friendOffline)
  local mobile=p.sysStatus=="ENUM_AvatarOnlineStatus_Shadow" and L.mobileFriend or ""
  originalEvent(-10103,"",label..name..mobile,stamp,nil,"friend-online")
end
local function guildOnline(p,stamp)
  if gate(p,-10108,stamp,"social") then return end
  if p.id==nil or not guild or type(guild.GetMemberInfo)~="function" then return end
  local ok,info=pcall(guild.GetMemberInfo,p.id)
  if not ok or type(info)~="table" then return end
  local labels={ENUM_AvatarOnlineStatus_Offline=L.guildOffline,ENUM_AvatarOnlineStatus_Online=L.guildOnline,
    ENUM_AvatarOnlineStatus_OnAlt=L.guildAlt,ENUM_AvatarOnlineStatus_Shadow=L.guildShadow}
  local label=labels[info.onlineStatus];local name=text(p.name)
  if label and name~="" then originalEvent(-10108,"",label..name,stamp,nil,"guild-online") end
end
local function guildKicked(p,stamp)
  if gate(p,-10108,stamp,"social") then return end
  local kicked,kicker=text(p.kicked),text(p.kicker)
  if kicked=="" then return end
  local same=kicker~="" and kicked==kicker
  if kicker~="" and common and type(common.CompareWString)=="function" then
    local ok,comparison=pcall(common.CompareWString,p.kicked,p.kicker)
    if ok and type(comparison)=="number" then same=comparison==0 end
  end
  local body=kicked..L.guildNoLongerMember
  if same then body=kicked..L.guildSelfLeft
  elseif kicker~="" then body=kicked..L.guildWasKicked..kicker..L.guildKickedBy end
  originalEvent(-10108,"",body,stamp,nil,"guild-kicked")
end
local function factionName(id)
  if id==nil then return "" end
  local ok,info=pcall(function() return id:GetInfo() end)
  if not ok or type(info)~="table" or info.hide or info.hideNotification then return "" end
  return text(info.name)
end
local function reputationLevel(p,stamp)
  if gate(p,-10101,stamp,"progress") then return end
  local name=factionName(p.factionId);if name=="" then return end
  originalEvent(-10101,"",L.repLevel..name,stamp,nil,"rep-level")
end
-- Official reward events supply the gained/lost amount directly. State-only
-- EXPERIENCE_CHANGED notifications are not rewards (including login/level sync).
local function rewardNumber(value)
  return nativeInteger(value,"%dK5")
end
local function rewardDelta(p)
  if not exactInteger(type(p.total)=="number" and math.abs(p.total) or nil,1) then return nil end
  return nativeInteger(math.abs(p.total),"%d")
end
local function rewardBonus(p)
  if not exactInteger(type(p.bonus)=="number" and math.abs(p.bonus) or nil,1) then return "" end
  -- The bonus is part of total, not an additional reward or a pool balance.
  return L.bonusPrefix..nativeInteger(math.abs(p.bonus),"%d")..L.pointsEnd
end
local function experience(p,stamp)
  if gate(p,-10101,stamp) then return end
  local isExperience=p.sysType=="ENUM_DevelopmentTrack_Experience"
  local isReputation=p.sysType=="ENUM_DevelopmentTrack_Reputation"
  if not isExperience and not isReputation then return end
  if isReputation and not optionEnabled("progress") then return end
  local amount=rewardDelta(p);if not amount then return end
  local explicitClass=p.total<0 and "LogColorLightRed" or nil
  if isReputation then
    local name=factionName(p.factionId);if name=="" then return end
    local body=L.rep..name.." "..(p.total>0 and "+" or "-")..amount..L.sentenceEnd..rewardBonus(p)
    if exactInteger(type(p.value)=="number" and math.abs(p.value) or nil,0) then
      body=body..L.repTotal..nativeInteger(p.value,"%d")..L.pointsEnd
    end
    originalEvent(-10101,"",body,stamp,nil,"reputation",nil,"system_progress_reputation",explicitClass)
    return
  end
  local body=(p.total>0 and "\196\227\187\241\181\195\193\203" or "\196\227\202\167\200\165\193\203")..amount.."\181\227\190\173\209\233\161\163"..rewardBonus(p)
  if exactInteger(p.level,0) and p.level<9007199254740991 and exactInteger(p.value,0)
    and avatar and type(avatar.GetExpToLevel)=="function" then
    local ok,bound=pcall(avatar.GetExpToLevel,p.level+1)
    if ok and exactInteger(bound,0) then body=body.."\201\253\214\193\207\194\210\187\188\182\187\185\208\232"..rewardNumber(math.max(0,bound-p.value)).."\181\227\161\163" end
  end
  originalEvent(-10101,"",body,stamp,nil,"experience",nil,"system_progress_experience",explicitClass)
end
local function destinyPoints(p,stamp)
  if gate(p,-10101,stamp) then return end
  local amount=rewardDelta(p);if not amount then return end
  local body=(p.total>0 and "\196\227\187\241\181\195\193\203" or "\196\227\202\167\200\165\193\203")..amount.."\195\182\195\252\212\203\181\227\202\253\161\163"..rewardBonus(p)
  -- Read only in response to a real delta. Startup balances never emit rewards.
  if avatar and type(avatar.GetDestinyPoints)=="function" then
    local ok,info=pcall(avatar.GetDestinyPoints)
    if ok and type(info)=="table" and exactInteger(info.total,0) then
      body=body.."\185\178\211\208"..rewardNumber(info.total).."\181\227\161\163"
    end
  end
  originalEvent(-10101,"",body,stamp,nil,"destiny",nil,"system_progress_destiny",p.total<0 and "LogColorLightRed" or nil)
end
local function soulExperience(p,stamp)
  if gate(p,-10101,stamp) then return end
  if not exactInteger(type(p.deltaValue)=="number" and math.abs(p.deltaValue) or nil,1) then return end
  local body=(p.deltaValue>0 and "\196\227\187\241\181\195\193\203" or "\196\227\202\167\200\165\193\203")
    ..nativeInteger(math.abs(p.deltaValue),"%d")..L.soulPoints
  if exactInteger(p.currentLevel,0) and p.currentLevel<9007199254740991 and exactInteger(p.currentValue,0)
    and soulProgressLib and type(soulProgressLib.GetMaxLevel)=="function"
    and type(soulProgressLib.GetExperienceBySoulLevel)=="function" then
    local ok,bound=pcall(function()
      local maximum=soulProgressLib.GetMaxLevel()
      if not exactInteger(maximum,0) then return nil end
      return soulProgressLib.GetExperienceBySoulLevel(math.min(p.currentLevel+1,maximum))
    end)
    if ok and exactInteger(bound,0) then body=body.."\201\253\214\193\207\194\210\187\188\182\187\185\208\232"..rewardNumber(math.max(0,bound-p.currentValue))..L.pointsEnd end
  end
  originalEvent(-10101,"",body,stamp,nil,"soul-experience",nil,"system_progress_soulexperience",p.deltaValue<0 and "LogColorLightRed" or nil)
end
local function deliveryFailed(p,stamp)
  if gate(p,-10113,stamp) then return end
  if type(p.sysReason)~="string" or #p.sysReason>128 or not p.sysReason:match("^ENUM_ChatFailedType_[%w_]+$") then return end
  local reason=p.sysReason:gsub("^ENUM_ChatFailedType_","")
  local body=L.deliveryFail..reason
  if reason=="Mute" then
    body=L.deliveryFail..L.muted
    -- Official expiredTime is remaining duration (d/h/m/s), not an absolute
    -- date. Only a complete exact nonnegative duration is rendered. Missing or
    -- malformed metadata never becomes an invented expiry or permanent ban.
    local left=p.expiredTime
    if type(left)=="table" and exactInteger(left.d,0) and exactInteger(left.h,0)
      and exactInteger(left.m,0) and exactInteger(left.s,0) then
      body=body..L.muteRemaining..string.format("%.0f",left.d)..L.days.." "
        ..string.format("%.0f",left.h)..L.hours.." "..string.format("%.0f",left.m)..L.minutes.." "
        ..string.format("%.0f",left.s)..L.secondUnit..L.closingParen
    else body=body..L.muteUnknown end
  end
  originalEvent(-10113,"",body,stamp,nil,"delivery-failed")
end

-- Client messages can contain format parameters. Expand only through public
-- ValuedText APIs. Never show an unresolved template or pass its markup onward.
local function readableClientMessage(p)
  local raw=text(p.text)
  if raw=="" or #raw>8000 then return nil end
  if type(common.CreateValuedText)~="function" then
    if (p.values==nil or type(p.values)=="table" and next(p.values)==nil) and not raw:find("[<>]") then return raw,{} end
    return nil
  end
  local vt=common.CreateValuedText()
  vt:SetFormat(p.text)
  local bound,objects,count={}, {},0
  local function bind(part)
    if type(part)~="table" or type(part.name)~="string" or #part.name>80
      or not part.name:match("^[%w_%-]+$") or bound[part.name] then return false end
    count=count+1;if count>64 then return false end
    local value
    -- Optional aliases vary by client. Its strict __index records an engine
    -- error even if pcall catches the lookup or the lookup just returns nil.
    local view=part.viewType
    if view~=nil and (view==rawget(_G,"CLIENT_DATA_PARAM_MONEY") or view==rawget(_G,"CLIENT_DATA_MONEY")) then
      value=moneyAmount(part.int)
      if not value then return false end
    elseif view~=nil and view==rawget(_G,"CLIENT_DATA_DRESS_SLOT") then
      if not exactInteger(part.int,0) then return false end
      local slots={"HELM","ARMOR","PANTS","BOOTS","MANTLE","GLOVES","BRACERS","BELT","RING1","RING2",
        "EARRING1","EARRING2","NECKLACE","CLOAK","SHIRT","MAINHAND","OFFHAND","RANGED","AMMO","TABARD","TRINKET","BAG"}
      for _,slot in ipairs(slots) do
        if part.int==rawget(_G,"DRESS_SLOT_"..slot) then value=L[slot];break end
      end
      value=value or (L.slot..string.format("%.0f",part.int))
    elseif view~=nil and view~=rawget(_G,"CLIENT_DATA_PLAYER_NAME") then return false
    elseif part.text~=nil then value=part.text
    elseif type(part.int)=="number" and exactInteger(math.abs(part.int),0) then value=string.format("%.0f",part.int)
    elseif part.resourceObject~=nil then
      local objectValue=part.resourceObject
      local objectText=objectValue:GetText()
      local kind=objectValue:GetType()
      if (_G.VAL_OBJ_TYPE_ITEM~=nil and kind==_G.VAL_OBJ_TYPE_ITEM)
        or (_G.VAL_OBJ_TYPE_MEDAL~=nil and kind==_G.VAL_OBJ_TYPE_MEDAL) then
        if #objects>=32 then return false end
        local token="CBROBJ"..session.."Z"..tostring(sequence+1).."X"..tostring(#objects+1).."Z"
        if raw:find(token,1,true) then return false end
        local isItem=_G.VAL_OBJ_TYPE_ITEM~=nil and kind==_G.VAL_OBJ_TYPE_ITEM
        local itemId,world,play="0","0","0"
        itemId,world,play=itemLink(objectValue,not isItem)
        objects[#objects+1]={token=token,label=(isItem and itemOpen or medalOpen)..text(objectText)..objectClose,
          color=isItem and itemColor(objectValue) or "00000000",itemId=itemId,world=world,play=play,objectKind=not isItem and itemId~="0" and 2 or nil}
        value=token
      else value=objectText end
    elseif part.objectId~=nil and object and type(object.GetName)=="function" then value=object.GetName(part.objectId)
    else return false end
    if value==nil then return false end
    vt:SetVal(part.name,value);bound[part.name]=true;return true
  end
  if p.values~=nil and type(p.values)~="table" then return nil end
  for _,part in pairs(p.values or {}) do
    if type(part)~="table" then return nil end
    if part.resourceList~=nil then
      if type(part.resourceList)~="table" then return nil end
      for _,resource in pairs(part.resourceList) do if not bind(resource) then return nil end end
    elseif not bind(part) then return nil end
  end
  -- Validate only exact r tags, not containers such as rs. A formatter may
  -- erase a malformed/missing reference, so validate before flattening it.
  for tag in raw:gmatch("<([^>]*)>") do
    local attributes=tag:match("^r(.*)$")
    if attributes and (attributes=="" or attributes:match("^[%s/]")) then
      attributes=attributes:gsub("/%s*$","")
      local key
      while not attributes:match("^%s*$") do
        local name,quote,value,rest=attributes:match("^%s+([%a_][%w_:%-]*)%s*=%s*([\"'])(.-)%2(.*)$")
        if not name then return nil end
        if name=="name" then
          if key~=nil then return nil end
          key=value
        end
        attributes=rest
      end
      if not key or not bound[key] then return nil end
    end
    local closing=tag:match("^/r(.*)$")
    if closing and (closing=="" or closing:match("^[%s/]")) and not closing:match("^%s*$") then return nil end
  end
  local body=text(vt:ToWString())
  if body=="" or body:find("<[/!%a]") then return nil end
  local spans={}
  -- Restore every occurrence after formatting and compute final CP936 offsets.
  local parts,size,position={},0,1
  while position<=#body do
    local first,chosen
    for _,entry in ipairs(objects) do
      local at=body:find(entry.token,position,true)
      if at and (not first or at<first) then first,chosen=at,entry end
    end
    if not first then parts[#parts+1]=body:sub(position);break end
    local prefix=body:sub(position,first-1);parts[#parts+1]=prefix;size=size+#prefix
    if #spans<32 then spans[#spans+1]={start=size+1,length=#chosen.label,color=chosen.color,itemId=chosen.itemId,world=chosen.world,play=chosen.play,objectKind=chosen.objectKind} end
    parts[#parts+1]=chosen.label;size=size+#chosen.label;position=first+#chosen.token
  end
  return table.concat(parts),spans
end
local function clientMessage(p,capturedAtMs)
  if type(p)~="table" or type(p.sysId)~="string" then return end
  local id=p.sysId
  local mob=id:find("ENUM_CHAT_MOB_MESSAGE",1,true)~=nil
  local chat=id:find("ENUM_CHAT_MESSAGE",1,true)~=nil
  local warning=id:find("ENUM_WARNING_MESSAGE",1,true)~=nil
  local announce=id:find("ENUM_ANNOUNCE_MESSAGE",1,true)~=nil
  if not mob and not chat and not warning and not announce then return end
  local channel=category(p.sysChatChannel)
  if mob and not (channel<=-10003 and channel>=-10006) then channel=-10003 end
  if warning then channel=-10112 elseif announce then channel=-10002 end
  if not data.capture then originalEvent(channel,"","",capturedAtMs);return end
  -- Mirror the native client-message handler's player ignore check. NPC/MOB
  -- messages use a separate path, and paused capture never queries or formats.
  if chat and not mob and p.objectId~=nil and social and type(social.IsIgnored)=="function" then
    local ok,ignored=pcall(social.IsIgnored,p.objectId)
    if not ok then failure("client_ignore");return end
    if ignored then return end
  end
  local body,spans=readableClientMessage(p)
  if not body then failure("client_format");return end
  local who=""
  if mob and p.objectId~=nil and object and type(object.GetName)=="function" then who=text(object.GetName(p.objectId)) end
  local nativeStyleKey=nativeFilter(p.sysChatChannel)
  if not nativeStyleKey then
    nativeStyleKey=warning and "system_warning" or announce and "system_notice" or mob and "npc_say" or nil
  end
  originalEvent(channel,who,body,capturedAtMs,spans,mob and "client-mob" or "client",nil,nativeStyleKey)
end
local function dispatch(handler,p)
  local capturedAtMs=captureTime()
  eventGameSession=currentGameSession()
  handler(p,capturedAtMs)
end
local function register(name,handler)
  local ok=pcall(function()
    advEvent.RegisterEventHandler(false,function(p)
      local previousSession=eventGameSession
      local accepted=pcall(dispatch,handler,p)
      eventGameSession=previousSession
      if not accepted then pcall(failure,name) end
    end,name)
  end)
  if not ok then failure("register_"..name) end
end
register("EVENT_CHAT_MESSAGE",plain)
register("EVENT_CHAT_MESSAGE_WITH_OBJECTS",rich)
register("EVENT_CUSTOM_EMOTE",emote)
register("EVENT_GLOBAL_NOTICE",notice)
register("EVENT_UNIT_MESSAGE",unitMessage)
register("EVENT_CLIENT_MESSAGE",clientMessage)
register("EVENT_AVATAR_ITEM_TAKEN",itemTaken)
register("EVENT_CURRENCY_VALUE_CHANGED",currencyChanged)
register("EVENT_QUEST_RECEIVED",questReceived)
register("EVENT_AVATAR_MONEY_TAKEN",function(p,t) moneyEvent(p,t,1,false) end)
register("EVENT_AVATAR_MONEY_DROPPED",function(p,t) moneyEvent(p,t,-1,false) end)
register("EVENT_AVATAR_ITEM_DROPPED",function(p,t) eventItem(p,t,L.lost,"item-dropped",false) end)
register("EVENT_AVATAR_ITEM_TAKEN_BY_GROUPMATE",function(p,t) eventItem(p,t,L.partyLoot,"party-item",true) end)
register("EVENT_AVATAR_MONEY_TAKEN_BY_GROUPMATE",function(p,t) moneyEvent(p,t,1,true) end)
register("EVENT_QUEST_READY_TO_RETURN_CHANGED",function(p,t) questState(p,t,"questReady") end)
register("EVENT_QUEST_COMPLETED",function(p,t) questState(p,t,"questComplete") end)
register("EVENT_QUEST_FAILED",function(p,t) questState(p,t,"questFail") end)
register("EVENT_QUEST_DISCARDED",function(p,t) questState(p,t,"questDiscard") end)
register("EVENT_QUEST_ABANDONED",function(p,t) questState(p,t,"questAbandon") end)
register("EVENT_QUEST_OBJECTIVE_UPDATED",questObjective)
register("EVENT_QUEST_TIMER_UPDATED",questTimer)
register("EVENT_AVATAR_MEDAL_FINISHED",function(p,t) medalFinished(p,t,false) end)
register("EVENT_MEMBER_MEDAL_FINISHED",function(p,t) medalFinished(p,t,true) end)
register("EVENT_AVATAR_FRIEND_ONLINE_CHANGED",friendOnline)
register("EVENT_AVATAR_FRIEND_ADDED",function(p,t) namedSocial(p,t,-10103,"friendAdd","friend-added") end)
register("EVENT_AVATAR_FRIEND_REMOVED",function(p,t) namedSocial(p,t,-10103,"friendRemove","friend-removed") end)
register("EVENT_GUILD_MEMBER_ONLINE_STATUS_CHANGED",guildOnline)
register("EVENT_GUILD_MEMBER_ADDED",function(p,t) namedSocial(p,t,-10108,"guildJoin","guild-added") end)
register("EVENT_GUILD_MEMBER_KICKED",guildKicked)
register("EVENT_GROUP_MEMBER_ADDED",function(p,t) namedSocial(p,t,-10106,"groupJoin","group-added") end)
register("EVENT_GROUP_MEMBER_REMOVED",function(p,t) namedSocial(p,t,-10106,"groupLeave","group-removed") end)
-- Native progress rewards already carry reputation delta/bonus/current value.
-- Do not also subscribe to state changes and emit the same reward twice.
register("EVENT_REPUTATION_LEVEL_CHANGED",reputationLevel)
register("EVENT_SOUL_PROGRESS_EXPERIENCE_CHANGED",soulExperience)
register("EVENT_AVATAR_PROGRESS_GAINED",experience)
register("EVENT_AVATAR_DESTINY_POINTS_CHANGED",destinyPoints)
register("EVENT_CHAT_MESSAGE_REJECTED",deliveryFailed)
register("EVENT_CHAT_SENT_TO_ALT",function(p,t)
  if gate(p,-10100,t) then return end
  local name=text(p.altName);if name~="" then originalEvent(-10100,"",L.alt..name,t,nil,"chat-alt") end
end)
-- Bridge owns the single timer registration for this addon.
Global("CBReturnCaptureTick",function()
  clock=clock+1000
  if clock%5000==0 or bindQueue then reportSession() end
  if bindQueue then drainBound() end
  local login=currentGameSession()
  local progressOk=pcall(flushProgress);if not progressOk then failure("progress_timer") end
  -- No extra combat subscriptions: cap only existing client-text combat events.
  -- The skipped count stays in combat, so a hidden combat view stays quiet.
  if combatDropped>0 and data.capture then
    local omitted=string.char(213,189,182,183,208,197,207,162,185,253,182,224,163,172,210,209,202,161,194,212)
    ordered({channel=-10200,who="",body=omitted.." "..combatDropped.." "..string.char(204,245),capturedAtMs=captureTime()})
  end
  combatCount,combatDropped=0,0
  local ok=pcall(flush,false,nil,login);if not ok then failure("timer") end
end)
log("CAPTURE_READY|"..session)
reportSession()
