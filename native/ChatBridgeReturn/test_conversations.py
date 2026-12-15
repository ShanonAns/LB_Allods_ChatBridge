"""Production Lua conversation state; synthetic CP936 data, no game/storage APIs."""
from pathlib import Path
import subprocess
import tempfile

import test_support as fixture

HERE = Path(__file__).resolve().parent

HARNESS = r'''
local exported
Global=function(name,value) assert(name=='CBReturnConversations');exported=value end
local forbidden=setmetatable({},{__index=function() error('conversation module touched game/storage/network') end})
userMods=forbidden;common=forbidden;mission=forbidden
local c=assert(loadfile(__MODULE__))()
assert(exported==c,'module did not export production table')
local function text(expected,language)
  local actual,actualLanguage=c.restoreDraft()
  assert(actual==expected and actualLanguage==(language or 'ru'),'conversation draft crossed identity or language')
end
local function peerInfo(row) return row.direction=='out' and row.recipient or row.who,row.shard end
local function whisper(row) return row.channel==17 end
local function row(name,shard,direction)
  return {who=name,recipient=name,shard=shard,direction=direction or 'in',channel=17}
end
local function rejected(fn,reason) local ok,actual=fn();assert(ok==false and actual==reason,'invalid operation did not fail explicitly: '..tostring(actual)) end

-- Unknown login cannot claim peers from retained history. Public text remains usable.
assert(c.session()=='');assert(c.saveDraft('public before session','en'));text('public before session','en')
assert(#c.list({row('Alice','A')},peerInfo,whisper)==0)
rejected(function() return c.select('Alice','A') end,'session')
local changed,known=c.boundary('g-1000-1-1');assert(changed and known);text('')
assert(c.boundary('g-1000-1-1')==false)

-- List order is latest-first for either input order; exact name+shard identity.
local rows={row('Alice','A'),row('Bob','B'),row('Alice','A','out'),row('Alice',''),row('Alice','B')}
local list=c.list(rows,peerInfo,whisper,true)
assert(#list==4 and list[1].name=='Alice' and list[1].shard=='B' and list[1].lastIndex==5)
assert(list[2].shard=='' and list[3].shard=='A' and list[3].count==2 and list[3].incoming==1 and list[3].outgoing==1)
local reversed={};for i=#rows,1,-1 do reversed[#reversed+1]=rows[i] end
local reverseList=c.list(reversed,peerInfo,whisper,false)
for i,value in ipairs(list) do assert(value.key==reverseList[i].key and value.count==reverseList[i].count) end
list[1].name='modified copy';assert(c.list(rows,peerInfo,whisper)[1].name=='Alice')
local bad={row('public','A')};bad[1].channel=5
bad[#bad+1]=row('', 'A');bad[#bad+1]=row('bad'..string.char(10),'A');bad[#bad+1]=row('Alice',string.rep('x',101))
assert(#c.list(bad,peerInfo,whisper)==0)
assert(#c.list(rows,function() error('invalid identity fixture') end,whisper)==0)
assert(#c.list(rows,peerInfo,function() error('invalid channel fixture') end)==0)
local recent={};for i=1,25 do recent[i]=row('person-'..i,'Shard') end
local latest=c.list(recent,peerInfo,whisper);assert(#latest==16 and latest[1].name=='person-25' and latest[16].name=='person-10')
assert(c.stats().conversations==0,'projection created or erased draft slots')
local split={row('Alice','A','in'),row('Alice','A','in'),row('Alice','A','out'),row('Alice','A','out')}
for i,value in ipairs(split) do value.sourceId=i<=2 and 'same-source-in' or 'same-source-out';value.session='encoded-session' end
split[2].id='split-part-2';split[4].id='split-part-4'
local unique=c.list(split,peerInfo,whisper);assert(#unique==1 and unique[1].count==2 and unique[1].incoming==1 and unique[1].outgoing==1,'split physical rows recounted source messages')
split[2].session='different-encoded-session';unique=c.list(split,peerInfo,whisper)
assert(unique[1].count==3 and unique[1].incoming==2,'same source in distinct sessions was incorrectly deduplicated')
local collision={row('a:b','c'),row('a','b:c'),row(string.char(214,208,206,196),'Shard')}
local distinct=c.list(collision,peerInfo,whisper);assert(#distinct==3 and distinct[2].key~=distinct[3].key,'length-prefixed CP936 identities collided')
local fallback={row('Alice','A'),row('Alice','A')};fallback[1].id='retained-id';fallback[2].id='retained-id'
assert(c.list(fallback,peerInfo,whisper)[1].count==1,'retained row identity was not deduplicated')

-- Public, two peers, same name/other shard, and empty-shard drafts never mix.
assert(c.saveDraft('public','en'))
assert(c.select('Alice','A'));assert(c.saveDraft('A draft','ru'))
assert(c.select('Alice','B'));text('');assert(c.saveDraft('B draft','en'))
assert(c.select('Alice',''));text('');assert(c.saveDraft('unknown shard draft','ru'))
assert(c.select('Alice','A'));text('A draft')
local selected=c.current();selected.name='mutated';assert(c.current().name=='Alice')
assert(c.select(nil));text('public','en');assert(c.current()==nil)
assert(c.select('Alice','B'));text('B draft','en')
local last=c.current()
rejected(function() return c.select({name='Other',shard='A',session='g-old-1-1'}) end,'session')
rejected(function() return c.select('bad'..string.char(0),'A') end,'peer')
assert(c.current().key==last.key);text('B draft','en')

-- CP936 uses byte limits and rejects split multibytes/control bytes atomically.
local gbk=string.char(214,208,206,196)
assert(c.saveDraft(gbk,'ru'));text(gbk)
for _,invalid in ipairs({string.char(128),string.char(129),string.char(129,127),'line'..string.char(10)..'two',string.rep('a',3001)}) do
  rejected(function() return c.saveDraft(invalid,'ru') end,'text');text(gbk)
end
rejected(function() return c.saveDraft('valid','fr') end,'language');text(gbk)
local old=c.current();assert(c.boundary('g-2000-1-1'));text('');assert(c.current()==nil and c.stats().conversations==0 and c.stats().bytes==0)
rejected(function() return c.select(old) end,'session')

-- Sixteen conversation drafts are retained; the 17th never destroys typed text.
for i=1,16 do assert(c.select('person-'..i,'Shard'));assert(c.saveDraft(string.rep(tostring(i%10),3000),'ru')) end
assert(c.stats().conversations==16 and c.stats().bytes==48000)
local before=c.current()
rejected(function() return c.select('person-17','Shard') end,'limit')
assert(c.current().key==before.key and #c.restoreDraft()==3000)
assert(c.select(nil));assert(c.saveDraft(string.rep('p',1152),'en'));assert(c.stats().bytes==49152)
rejected(function() return c.saveDraft(string.rep('p',1153),'en') end,'budget');assert(#c.restoreDraft()==1152)
assert(c.select('person-1','Shard'));assert(c.saveDraft('','ru'))
assert(c.select('person-17','Shard'));text('');assert(c.stats().conversations==16 and c.stats().bytes==46152)
-- A newly selected empty slot is re-usable, but the other 15 typed peers survive.
assert(c.select('person-18','Shard'));assert(c.select('person-2','Shard'));assert(#c.restoreDraft()==3000)
assert(c.select('person-18','Shard'));local blank=c.current();text('')
rejected(function() return c.select('bad'..string.char(0),'Shard') end,'peer')
assert(c.current().key==blank.key,'invalid selection evicted the selected empty draft')
assert(c.select('person-19','Shard'));text('');assert(c.stats().conversations==16)

-- Leaving a confirmed login destroys private UI data; unknown repeats keep public.
assert(c.boundary(''));assert(c.current()==nil and c.stats().conversations==0 and c.stats().bytes==0)
assert(c.saveDraft('new public','ru'));assert(c.boundary('')==false);text('new public')
assert(#c.list(rows,peerInfo,whisper)==0)
rejected(function() return c.select('Alice','A') end,'session')
assert(c.boundary('g-3000-1-1'));text('')
assert(c.saveDraft('must clear','ru'));assert(c.boundary('invalid'..string.char(10)..'session'));text('');assert(c.session()=='')
print('PASS: production conversation projection, latest-order exact peer identity, unknown/session boundary, isolated public/private CP936 drafts, 16-peer/3000-byte/48KiB bounds and preserve-on-error; no game, persistence, send or network')
'''


def main():
    source = HERE / 'ChatConversations.lua'
    source.read_text(encoding='ascii')
    harness = HARNESS.replace('__MODULE__', fixture.literal(source.as_posix()))
    # Both the gameplay fixture compiler and reference Lua 5.1 execute the
    # exact production module. Neither environment exposes real game APIs.
    with tempfile.TemporaryDirectory(prefix='chat-conversations-') as directory:
        path = Path(directory) / 'conversations.lua'
        path.write_text(harness, encoding='ascii')
        subprocess.run([str(fixture.COMPILER), str(path)], check=True, timeout=30)
    from lupa.lua51 import LuaRuntime
    LuaRuntime(encoding=None).execute(harness.encode('ascii'))


if __name__ == '__main__':
    main()
