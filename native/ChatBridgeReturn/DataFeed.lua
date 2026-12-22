-- Formless data transport. Reload this addon, never the persistent reader.
-- Each validated transaction is staged by the reader and committed atomically.
local EVENT_NAME="SCRIPT_LB_CHATBRIDGE_DATA"
local TARGET="UserAddon/LB_Allods_ChatBridge"
local MAX_ROWS=640
local ROWS_PER_PART=16
local MAX_PARTS=40
local MAX_EVENT_KEYS=900
local MAX_EVENT_STRINGS=200000
local MAX_EVENT_DEPTH=8
local feed={events={},nextEvent=1,timerRegistered=false}

local function validRevision(value)
  return type(value)=="string" and #value>=1 and #value<=80 and value:match("^[%w_-]+$")~=nil
end

-- Copy only data supported by SendUserModsEvent. The budget includes the
-- complete outer envelope, table indices, field names and nested metadata.
local function boundedCopy(value,depth,budget,path)
  local kind=type(value)
  if kind=="boolean" then return value end
  if kind=="number" then
    if value~=value or value==math.huge or value==-math.huge then error("number",0) end
    return value
  end
  if kind=="string" then
    budget.strings=budget.strings+#value
    if budget.strings>MAX_EVENT_STRINGS then error("strings",0) end
    return value
  end
  if kind~="table" or depth>MAX_EVENT_DEPTH or path[value] then error("table",0) end
  path[value]=true
  local result={}
  for key,item in pairs(value) do
    local keyType=type(key)
    if keyType=="string" then
      if #key<1 or #key>512 then error("key",0) end
      budget.strings=budget.strings+#key
      if budget.strings>MAX_EVENT_STRINGS then error("strings",0) end
    elseif keyType~="number" or key~=math.floor(key) or key< -2147483648 or key>2147483647 then
      error("key",0)
    end
    budget.keys=budget.keys+1
    if budget.keys>MAX_EVENT_KEYS then error("keys",0) end
    result[key]=boundedCopy(item,depth+1,budget,path)
  end
  path[value]=nil
  return result
end

local function prepare(data,source)
  if type(data)~="table" or not validRevision(data.revision) or type(data.rows)~="table" then return nil,"invalid" end
  local count=0
  for index,row in pairs(data.rows) do
    if type(index)~="number" or index~=math.floor(index) or index<1 or index>MAX_ROWS or type(row)~="table" then return nil,"invalid" end
    count=count+1
    if count>MAX_ROWS then return nil,"invalid" end
  end
  for index=1,count do if type(data.rows[index])~="table" then return nil,"invalid" end end
  local session,sequence=data.publicationSession,data.publicationSequence
  if session~=nil or sequence~=nil then
    if type(session)~="string" or #session~=32 or session:find("[^0-9a-f]")
      or type(sequence)~="number" or sequence<1 or sequence>9007199254740991 or sequence%1~=0 then return nil,"invalid" end
  end
  local meta={}
  for key,value in pairs(data) do if key~="rows" then meta[key]=value end end
  local rowEvents={}
  local function append(phase,extra)
    local event={protocol=1,source=source,target=TARGET,revision=data.revision,phase=phase,
      publicationSession=session,publicationSequence=sequence}
    for key,value in pairs(extra) do event[key]=value end
    local accepted,copy=pcall(boundedCopy,event,1,{keys=0,strings=0},{})
    if not accepted then return false,copy end
    return true,copy
  end
  local first=1
  while first<=count do
    local last=math.min(first+ROWS_PER_PART-1,count)
    local accepted,copy=false,nil
    while last>=first do
      local rows={}
      for index=first,last do rows[#rows+1]=data.rows[index] end
      accepted,copy=append("rows",{first=first,rows=rows})
      if accepted then break end
      last=last-1
    end
    if not accepted then return nil,"oversize" end
    rowEvents[#rowEvents+1]=copy
    if #rowEvents>MAX_PARTS then return nil,"oversize" end
    first=last+1
  end
  local parts=#rowEvents
  local accepted,begin=append("begin",{meta=meta,rowCount=count,parts=parts})
  if not accepted then return nil,"oversize" end
  local commitOk,commit=append("commit",{rowCount=count,parts=parts})
  if not commitOk then return nil,"oversize" end
  local events={begin}
  for index=1,parts do events[#events+1]=rowEvents[index] end
  events[#events+1]=commit
  return events
end

local function report(code)
  if type(common.LogInfo)=="function" then pcall(common.LogInfo,"common","CBRETURN|"..code) end
end

function feed.stop()
  if feed.timerRegistered then
    pcall(common.UnRegisterEventHandler,feed.onSecond,"EVENT_SECOND_TIMER")
    feed.timerRegistered=false
  end
end

function feed.pump(limit)
  for index=1,limit do
    local event=feed.events[feed.nextEvent]
    if not event then feed.stop();feed.events={};return end
    local ok,result=pcall(common.SendUserModsEvent,EVENT_NAME,event)
    if not ok or result==false then feed.stop();feed.events={};report("FEED_SEND_FAILED");return end
    feed.nextEvent=feed.nextEvent+1
  end
  if feed.nextEvent>#feed.events then feed.stop();feed.events={} end
end

function feed.onSecond()
  -- User-addon frame callbacks cannot send events (official API contract).
  -- A normal second-timer callback can. Startup plus two bounded timer ticks
  -- finish the largest 42-event transaction without reloading the reader.
  feed.pump(16)
end

local sourceOk,source=pcall(common.GetAddonSysName)
if sourceOk and type(source)=="string" and #source>=1 and #source<=512 and type(common.SendUserModsEvent)=="function" then
  local ok,events,reason=pcall(prepare,CBReturnData,source)
  if ok and events then
    feed.events=events
    if type(common.RegisterEventHandler)=="function" and type(common.UnRegisterEventHandler)=="function" then
      local registered,result=pcall(common.RegisterEventHandler,feed.onSecond,"EVENT_SECOND_TIMER")
      feed.timerRegistered=registered and result~=false
      if feed.timerRegistered then feed.pump(16) else report("FEED_REGISTER_FAILED") end
    else report("FEED_REGISTER_FAILED") end
  elseif not ok or reason=="oversize" then report("FEED_PREPARE_FAILED") end
end
