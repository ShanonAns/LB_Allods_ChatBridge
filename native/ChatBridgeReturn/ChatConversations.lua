-- Bounded conversation UI state only. No game, storage, network or send APIs.
-- Names, shards and drafts use the reader's CP936 byte-string contract.
local conversations={maximumConversations=16,maximumDraftBytes=3000,maximumTotalBytes=48*1024}
local state={session="",selected=nil,drafts={},public={text="",language="ru"},clock=0}

local function cp936(value,maximum,allowEmpty)
  if type(value)~="string" or #value>maximum or (not allowEmpty and #value==0)
    or value:find("[%z\1-\31\127]") then return false end
  local at=1
  while at<=#value do
    local lead=value:byte(at)
    if lead>=128 then
      local trail=value:byte(at+1)
      if lead<129 or lead>254 or not trail or trail<64 or trail>254 or trail==127 then return false end
      at=at+2
    else at=at+1 end
  end
  return true
end

local function peer(name,shard)
  if type(name)=="table" then shard=name.shard;name=name.name end
  if shard==nil then shard="" end
  if not cp936(name,100,false) or not cp936(shard,100,true) then return nil end
  -- Length prefixes prevent names/shards containing separators from colliding.
  return {name=name,shard=shard,key=tostring(#name)..":"..name..tostring(#shard)..":"..shard,session=state.session}
end

local function copyPeer(value)
  if not value then return nil end
  return {name=value.name,shard=value.shard,key=value.key,session=value.session}
end

local function sourceKey(row)
  local source,kind=row.sourceId,"source"
  if type(source)~="string" or #source==0 or #source>200 then source=row.id;kind="row" end
  if type(source)~="string" or #source==0 or #source>200 then return nil end
  local session=type(row.session)=="string" and #row.session<=256 and row.session or state.session
  return kind..tostring(#source)..":"..source..tostring(#session)..":"..session
end

local function totalBytes()
  local bytes=#state.public.text
  for _,draft in pairs(state.drafts) do bytes=bytes+#draft.text end
  return bytes
end

function conversations.boundary(session)
  if type(session)~="string" or #session>128 or session:find("[^%w_:%-]") then session="" end
  if session==state.session then return false,session~="" end
  state={session=session,selected=nil,drafts={},public={text="",language="ru"},clock=0}
  return true,session~=""
end

function conversations.current() return copyPeer(state.selected) end
function conversations.session() return state.session end

function conversations.select(name,shard)
  if name==nil then state.selected=nil;return true end
  if state.session=="" then return false,"session" end
  if type(name)=="table" and name.session~=nil and name.session~=state.session then return false,"session" end
  local selected=peer(name,shard)
  if not selected then return false,"peer" end
  local draft=state.drafts[selected.key]
  if not draft then
    local count,oldestKey,oldest=0,nil,nil
    for key,item in pairs(state.drafts) do
      count=count+1
      if item.text=="" and (not oldest or item.used<oldest) then oldestKey=key;oldest=item.used end
    end
    if count>=conversations.maximumConversations then
      if not oldestKey then return false,"limit" end
      state.drafts[oldestKey]=nil
    end
    draft={text="",language="ru",peer=selected,used=0};state.drafts[selected.key]=draft
  end
  state.clock=state.clock+1;draft.used=state.clock;state.selected=selected
  return true
end

function conversations.saveDraft(text,language)
  if language~="ru" and language~="en" then return false,"language" end
  if not cp936(text,conversations.maximumDraftBytes,true) then return false,"text" end
  local draft=state.selected and state.drafts[state.selected.key] or state.public
  if not draft then return false,"peer" end
  if totalBytes()-#draft.text+#text>conversations.maximumTotalBytes then return false,"budget" end
  draft.text=text;draft.language=language;state.clock=state.clock+1;draft.used=state.clock
  return true
end

function conversations.restoreDraft()
  local draft=state.selected and state.drafts[state.selected.key] or state.public
  return draft and draft.text or "",draft and draft.language or "ru"
end

function conversations.list(rows,peerInfo,isWhisper,oldestFirst)
  if state.session=="" or type(rows)~="table" or type(peerInfo)~="function" or type(isWhisper)~="function" then return {} end
  local result,byKey,seen={},{},{}
  -- Retained Feed rows plus the bounded local-preview overlay.
  local count=#rows;local first,last,step=math.min(count,704),1,-1
  if oldestFirst~=false then first=count;last=math.max(1,count-703)
  else first,last,step=1,math.min(count,704),1 end
  for index=first,last,step do
    local row=rows[index]
    local ok,whisper=pcall(isWhisper,row)
    if type(row)=="table" and ok and whisper==true then
      local good,name,shard=pcall(peerInfo,row)
      local value=good and peer(name,shard) or nil
      local source=value and sourceKey(row)
      if value and (not source or not seen[source]) then
        if source then seen[source]=true end
        local entry=byKey[value.key]
        if not entry and #result<conversations.maximumConversations then
          entry=copyPeer(value);entry.count=0;entry.incoming=0;entry.outgoing=0;entry.lastIndex=index
          result[#result+1]=entry;byKey[value.key]=entry
        end
        if entry then
          entry.count=entry.count+1
          if row.direction=="in" then entry.incoming=entry.incoming+1 elseif row.direction=="out" then entry.outgoing=entry.outgoing+1 end
        end
      end
    end
  end
  return result
end

-- Only peer metadata leaves this projection. A reply can have a draft
-- before the first whisper, or outlive the bounded Feed history.
function conversations.draftPeers()
  local result={}
  for _,draft in pairs(state.drafts) do
    if draft.text~="" then
      local entry=copyPeer(draft.peer);entry.used=draft.used
      result[#result+1]=entry
    end
  end
  table.sort(result,function(a,b) return a.used>b.used end)
  return result
end

function conversations.stats()
  local count=0;for _ in pairs(state.drafts) do count=count+1 end
  return {conversations=count,bytes=totalBytes(),session=state.session}
end

if type(Global)=="function" then Global("CBReturnConversations",conversations) end
return conversations
