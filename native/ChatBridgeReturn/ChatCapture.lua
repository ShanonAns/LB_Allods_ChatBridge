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
-- The transport only carries plain CP936 text. Keep object kind explicit so
-- an item or medal is not indistinguishable from ordinary message prose. These
-- are visible labels, not claims of a recreated native tooltip/link.
local itemOpen=string.char(0xA1,0xBE,0xCE,0xEF,0xC6,0xB7,0xA3,0xBA)
local medalOpen=string.char(0xA1,0xBE,0xB3,0xC9,0xBE,0xCD,0xA3,0xBA)
local objectClose=string.char(0xA1,0xBF)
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
local function now()
  if common.GetLocalDateTimeMs then
    local ok,value=pcall(common.GetLocalDateTimeMs)
    if ok and type(value)=="number" then return value end
  end
  if common.GetMsFromDateTime and common.GetLocalDateTime then
    local ok,value=pcall(function() return common.GetMsFromDateTime(common.GetLocalDateTime()) end)
    if ok and type(value)=="number" then return value end
  end
  return clock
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
  log("CHAT2|"..prefix.."|"..hex(who).."|"..hex(item.body))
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
      if not other.emitted then emit(item) end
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
local function identity(p,source,body,objects)
  local channel=tonumber(p.chatType) or -1
  if channel~=math.floor(channel) or math.abs(channel)>999999999 then channel=-1 end
  local who=text(p.sender)
  return {channel=channel,who=who,body=body,source=source,objects=objects,
    envelope=tostring(channel).."\30"..who.."\30"..text(p.recipient).."\30"..tostring(p.isEcho==true)}
end
local function plain(p)
  if type(p)~="table" then return end
  local body=text(p.msg)
  if body~="" then accept(identity(p,"plain",body,false)) end
end
local function rich(p)
  if type(p)~="table" or type(p.messages)~="table" then return end
  local indices={}
  for index in pairs(p.messages) do if type(index)=="number" and index>=0 and index==math.floor(index) then indices[#indices+1]=index end end
  table.sort(indices)
  local parts,objects={},false
  for _,index in ipairs(indices) do
    local part=p.messages[index]
    if type(part)=="table" then
      if part.text then parts[#parts+1]=text(part.text) end
      for _,kind in ipairs({"item","medal"}) do
        if part[kind] then
          objects=true
          local ok,value=pcall(function() return part[kind]:GetText() end)
          if ok then
            local label=kind=="item" and itemOpen or medalOpen
            parts[#parts+1]=label..text(value)..objectClose
          else failure("object_text") end
        end
      end
    end
  end
  local body=table.concat(parts)
  if body~="" then accept(identity(p,"rich",body,objects)) end
end
local function emote(p)
  if type(p)~="table" then return end
  local body=text(p.text);if body=="" then return end
  local who=""
  if object and object.GetName and p.id then local ok,value=pcall(object.GetName,p.id);if ok then who=text(value) end end
  -- -10001 and -10002 are internal event categories, not official CHAT_TYPE values.
  emit({channel=-10001,who=who,body=body})
end
local function notice(p)
  if type(p)~="table" then return end
  local body=text(p.msg);if body~="" then emit({channel=-10002,who="GM",body=body}) end
end
local function register(name,handler)
  local ok=pcall(function()
    advEvent.RegisterEventHandler(false,function(p)
      local accepted=pcall(handler,p);if not accepted then failure(name) end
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
