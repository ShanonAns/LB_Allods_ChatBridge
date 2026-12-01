-- Official player chat events; no HTTP, native code, game input, or historical chat reads.
-- NPC dialogue is already localized: do not subscribe to it or query conversation APIs.
-- All non-ASCII display bytes come from WString/CP936 at runtime.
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
local function failure(kind)
  failures=failures+1
  if failures==1 or failures%100==0 then log("CAPTURE_ERROR|"..kind.."|"..failures) end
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
  return {channel=channel,who=who,body=body,source=source,objects=objects,spans=spans,capturedAtMs=capturedAtMs,
    envelope=tostring(channel).."\30"..who.."\30"..text(p.recipient).."\30"..tostring(p.isEcho==true)}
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
-- Bridge owns the single timer registration for this addon.
Global("CBReturnCaptureTick",function()
  clock=clock+1000
  local ok=pcall(flush,false);if not ok then failure("timer") end
end)
log("CAPTURE_READY|"..session)
