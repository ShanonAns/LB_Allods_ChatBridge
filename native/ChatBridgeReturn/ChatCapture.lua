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
-- Keep object kind explicit in the plain CP936 text. CHAT5 also carries bounded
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
local function itemLink(value)
  local ok,id,world,play=pcall(function()
    if not mission or type(mission.GetWorldTimeMs)~="function" or type(mission.GetPlayTimeMs)~="function"
      or not _G or _G.VAL_OBJ_TYPE_ITEM==nil or value:GetType()~=_G.VAL_OBJ_TYPE_ITEM then return nil end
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
local function persistCaptureState()
  pcall(function() userMods.SetGlobalConfigSection("ChatBridgeReturnCapture",{generation=generation}) end)
end
pcall(function()
  local old=userMods.GetGlobalConfigSection("ChatBridgeReturnCapture")
  if type(old)=="table" and type(old.generation)=="number" then generation=math.floor(old.generation)%100000000+1 end
end)
persistCaptureState()
local session=tostring(data.revision or "empty"):gsub("[^%w_-]",""):sub(1,48).."-"..generation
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
local function emit(item)
  sequence=sequence+1
  local prefix=session.."|"..sequence.."|"..item.channel
  if not data.capture then log("SEEN2|"..prefix);return end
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
    encoded[#encoded+1]=span.start..","..span.length..","..span.color..","..span.itemId..","..span.world..","..span.play
  end
  local capturedAtMs=exactInteger(item.capturedAtMs,0) and item.capturedAtMs or 0
  log("CHAT5|"..prefix.."|"..string.format("%.0f",capturedAtMs).."|"..hex(who).."|"..hex(item.body).."|"..table.concat(encoded,";"))
end
local pending={}
local previousTime=0
local function flush(force)
  local time=now()
  local retained={}
  for _,item in ipairs(pending) do
    if force or time<previousTime or time-item.time>=500 then
      if not item.emitted then emit(item) end
    else retained[#retained+1]=item end
  end
  pending=retained
  previousTime=time
end
Global("CBReturnFlushCapture",function() flush(true) end)
local function accept(item)
  flush(false)
  item.time=now()
  -- Only match an opposite event source once. Same-source repetitions survive.
  for i,other in ipairs(pending) do
    if item.source~=other.source and item.envelope==other.envelope
      and math.abs(item.time-other.time)<500
      and (item.body==other.body or item.objects or other.objects) then
      table.remove(pending,i)
      if not other.emitted then
        if other.capturedAtMs>0 then item.capturedAtMs=other.capturedAtMs end
        emit(item)
      end
      return
    end
  end
  if item.source=="rich" then emit(item);item.emitted=true end
  if #pending>=256 then
    local oldest=table.remove(pending,1)
    if not oldest.emitted then emit(oldest) end
  end
  pending[#pending+1]=item
end
local function identity(p,source,body,objects,spans,capturedAtMs)
  local channel=tonumber(p.chatType) or -1
  if channel~=math.floor(channel) or math.abs(channel)>999999999 then channel=-1 end
  local who=text(p.sender)
  -- Native ChatLog maps these public constants to NPC/system categories.
  -- Unknown player channel numbers stay untouched.
  if _G.CHAT_TYPE_ASK~=nil and channel==_G.CHAT_TYPE_ASK then channel=-10006
  elseif _G.CHAT_TYPE_NOTICE~=nil and channel==_G.CHAT_TYPE_NOTICE then channel=-10002
  elseif _G.CHAT_TYPE_DEBUG~=nil and channel==_G.CHAT_TYPE_DEBUG then channel=-10112
  elseif _G.CHAT_TYPE_EMOTE~=nil and channel==_G.CHAT_TYPE_EMOTE then channel=-10001 end
  local envelope=tostring(channel).."\30"..who.."\30"..text(p.recipient).."\30"..tostring(p.isEcho==true)
  if channel<=-10003 and channel>=-10006 then envelope="npc:"..channel.."\30"..who end
  return {channel=channel,who=who,body=body,source=source,objects=objects,spans=spans,capturedAtMs=capturedAtMs,
    envelope=envelope}
end
local function plain(p,capturedAtMs)
  if type(p)~="table" then return end
  local body=text(p.msg)
  if body~="" then accept(identity(p,"plain",body,false,nil,capturedAtMs)) end
end
local function rich(p,capturedAtMs)
  if type(p)~="table" or type(p.messages)~="table" then return end
  local indices={}
  for index in pairs(p.messages) do if type(index)=="number" and index>=0 and index==math.floor(index) then indices[#indices+1]=index end end
  table.sort(indices)
  local parts,objects,spans,size={},false,{},0
  local function append(value) parts[#parts+1]=value;size=size+#value end
  for _,index in ipairs(indices) do
    local part=p.messages[index]
    if type(part)=="table" then
      if part.text then append(text(part.text)) end
      for _,kind in ipairs({"item","medal"}) do
        if part[kind] then
          objects=true
          local ok,value=pcall(function() return part[kind]:GetText() end)
          if ok then
            local label=kind=="item" and itemOpen or medalOpen
            local formatted=label..text(value)..objectClose
            if #spans<32 then
              local itemId,world,play="0","0","0"
              if kind=="item" then itemId,world,play=itemLink(part[kind]) end
              spans[#spans+1]={start=size+1,length=#formatted,
                color=kind=="item" and itemColor(part[kind]) or "00000000",
                itemId=itemId,world=world,play=play}
            end
            append(formatted)
          else failure("object_text") end
        end
      end
    end
  end
  local body=table.concat(parts)
  if body~="" then accept(identity(p,"rich",body,objects,spans,capturedAtMs)) end
end
local function emote(p,capturedAtMs)
  if type(p)~="table" then return end
  local body=text(p.text);if body=="" then return end
  local who=""
  if object and object.GetName and p.id then local ok,value=pcall(object.GetName,p.id);if ok then who=text(value) end end
  -- -10001 and -10002 are internal event categories, not official CHAT_TYPE values.
  emit({channel=-10001,who=who,body=body,capturedAtMs=capturedAtMs})
end
local function notice(p,capturedAtMs)
  if type(p)~="table" then return end
  local body=text(p.msg);if body~="" then emit({channel=-10002,who="GM",body=body,capturedAtMs=capturedAtMs}) end
end

-- sysChatChannel names are the native ChatLog categories. Important warning/
-- error suffixes take precedence; unknown system categories never become player chat.
local function category(name)
  name=type(name)=="string" and name:lower() or ""
  if name:find("error",1,true) then return -10113 end
  if name:find("warning",1,true) then return -10112 end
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
local function originalEvent(channel,who,body,capturedAtMs,spans,source)
  if channel<=-10200 and channel>=-10299 and data.capture then
    if combatCount>=8 then combatDropped=combatDropped+1;return end
    combatCount=combatCount+1
  end
  local item={channel=channel,who=who or "",body=body or "",capturedAtMs=capturedAtMs,spans=spans}
  if channel<=-10003 and channel>=-10006 and data.capture then
    item.source=source or "unit"
    item.envelope="npc:"..channel.."\30"..item.who
    accept(item)
  else emit(item) end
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
-- reason. Subscribe only to the personal TAKEN event, never container changes.
local takenPrefix=string.char(0xC4,0xE3,0xBB,0xF1,0xB5,0xC3,0xC1,0xCB,0x20)
local currencyPrefix=string.char(0xBB,0xF5,0xB1,0xD2,0xB1,0xE4,0xB6,0xAF,0xA3,0xBA)
local questPrefix=string.char(0xC4,0xE3,0xD2,0xD1,0xBD,0xD3,0xC8,0xA1,0xD0,0xC2,0xC8,0xCE,0xCE,0xF1,0xA3,0xBA)
local function itemTaken(p,capturedAtMs)
  if type(p)~="table" then return end
  if not data.capture then originalEvent(-10102,"","",capturedAtMs);return end
  local ok,name=pcall(function() return text(p.itemObject:GetText()) end)
  if not ok or name=="" or name:match("^%s*$") then failure("taken_item_text");return end
  local label=itemOpen..name..objectClose
  local itemId,world,play=itemLink(p.itemObject)
  -- Do not call GetStackInfo: a current stack total is not a pickup quantity.
  local spans={{start=#takenPrefix+1,length=#label,color=itemColor(p.itemObject),
    itemId=itemId,world=world,play=play}}
  originalEvent(-10102,"",takenPrefix..label,capturedAtMs,spans,"item-taken")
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
  -- Match the native ChatLog coupon/guild exclusions. Do not read balances or
  -- enumerate currencies at startup: emit only the supplied live signed delta.
  local guild=_G.ENUM_CURRENCY_STORAGE_GUILD
  if info.isCoupon or (guild~=nil and info.storage==guild)
    or info.sysStorage=="ENUM_CURRENCY_STORAGE_GUILD" then return end
  local name=text(info.name)
  if name=="" or name:match("^%s*$") then failure("currency_name");return end
  originalEvent(-10101,"",currencyPrefix..name.." "..(p.delta>0 and "+" or "")
    ..string.format("%.0f",p.delta),capturedAtMs,nil,"currency")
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
    -- Money and dress-slot renderers are native Lua helpers, not documented
    -- public formatters. Reject their unresolved formats instead of guessing.
    if part.viewType~=nil and (_G.CLIENT_DATA_PLAYER_NAME==nil or part.viewType~=_G.CLIENT_DATA_PLAYER_NAME) then return false end
    if part.text~=nil then value=part.text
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
        if isItem then itemId,world,play=itemLink(objectValue) end
        objects[#objects+1]={token=token,label=(isItem and itemOpen or medalOpen)..text(objectText)..objectClose,
          color=isItem and itemColor(objectValue) or "00000000",itemId=itemId,world=world,play=play}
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
    if #spans<32 then spans[#spans+1]={start=size+1,length=#chosen.label,color=chosen.color,itemId=chosen.itemId,world=chosen.world,play=chosen.play} end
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
  originalEvent(channel,who,body,capturedAtMs,spans,"client-mob")
end
local function register(name,handler)
  local ok=pcall(function()
    advEvent.RegisterEventHandler(false,function(p)
      local capturedAtMs=captureTime()
      local accepted=pcall(handler,p,capturedAtMs);if not accepted then failure(name) end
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
-- Bridge owns the single timer registration for this addon.
Global("CBReturnCaptureTick",function()
  clock=clock+1000
  -- No extra combat subscriptions: cap only existing client-text combat events.
  -- The skipped count stays in combat, so a hidden combat view stays quiet.
  if combatDropped>0 and data.capture then
    local omitted=string.char(213,189,182,183,208,197,207,162,185,253,182,224,163,172,210,209,202,161,194,212)
    emit({channel=-10200,who="",body=omitted.." "..combatDropped.." "..string.char(204,245),capturedAtMs=captureTime()})
  end
  combatCount,combatDropped=0,0
  local ok=pcall(flush,false);if not ok then failure("timer") end
end)
log("CAPTURE_READY|"..session)
