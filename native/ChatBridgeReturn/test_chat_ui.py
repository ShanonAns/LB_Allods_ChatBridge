"""Independent G03/G04/G05 production-Lua chat-window regressions."""
from pathlib import Path
import subprocess
import tempfile

import build_package
import lua51_preflight
import test_display
import test_reader
import test_support as fixture


HARNESS = r'''
local function up(fn,field)
  for index=1,150 do
    local name,value=debug.getupvalue(fn,index)
    if name==field then return value end
    if not name then break end
  end
  error('missing chat UI fixture upvalue '..field)
end
local world,play=2000000,0
local login='g-2000000-1-1'
mission={GetWorldTimeMs=function() return world end,GetPlayTimeMs=function() return play end}
local ownName=nil
avatar={GetId=function() return 1 end}
object={GetName=function() return ownName end}
local function runtime() return up(reactions.button_click,'reader'),up(reactions.button_click,'render') end
local function seed(id,body,session)
  local value=row(id,body);value.session=hex(session or login);return value
end
local function start(history)
  world,play=2000000,0;ownName=nil
  CBReturnCaptureTick=nil;CBReturnFlushCapture=nil
  fresh(history or {seed(1,'one')})
  local r,render=runtime();r.updateSession(login);r.commitPreview();r.save();render()
  return r,render,up(render,'settings')
end
local function visibleOriginal(r,id)
  local cache=r.layoutCache[id];assert(cache,'original fixture did not generate layout cache: '..id)
  local values={};for _,piece in ipairs(cache.pieces) do values[#values+1]=piece.originalText or '' end
  return table.concat(values)
end
local function firstBody(r)
  for index=1,12 do if w['Line'..index].visible and r.slots[index] then return w['Line'..index].values.value or '' end end
end
local function toggle(r,value)
  r.open('message',value);assert(w.ReaderOriginal:IsVisibleEx(),'per-message original has no native action');click('ReaderOriginal')
end
local function publish(fields)
  fields=fields or {};fields.publicationSequence=(CBReturnData.publicationSequence or 0)+1;deliverFeedSnapshot(fields)
end
local function spans(r,id,original)
  local result={};local cache=r.layoutCache[id];assert(cache,'highlight fixture has no cached pieces')
  for _,piece in ipairs(cache.pieces) do
    for _,run in ipairs(original and piece.originalRuns or piece.runs) do result[#result+1]=run end
  end
  return result
end
local function colored(r,id,color)
  local result={};for _,run in ipairs(spans(r,id)) do if run.color==color then result[#result+1]=run.text end end
  return table.concat(result)
end
local failures={}
local function case(name,fn)
  local ok,reason=pcall(fn)
  if ok then print('PASS: '..name) else failures[#failures+1]=name..': '..tostring(reason);print('FAIL: '..failures[#failures]) end
end

case('G09 action sheet follows the actual clicked row and rejects a reused identity',function()
  local history={};for i=1,8 do history[i]=seed(i,'native row '..i) end
  local r,render,s=start(history);s.windowHeight=690;render()
  local function openAt(slot)
    local item=w['ReaderRow'..slot];assert(item:IsVisibleEx(),'missing row action '..slot)
    local y=item.placement.posY+item.placement.sizeY
    click('ReaderRow'..slot);assert(r.dialog=='message' and w.ReaderReply:IsVisibleEx())
    local top=w.ReaderTitle.placement.posY
    assert(top>=y and top<=y+16,'sheet is not next to row '..slot..' at '..y..', got '..top)
    return top
  end
  local slots={};for i=1,12 do if r.slots[i] then slots[#slots+1]=i end end
  local first=openAt(slots[1]);click('ReaderClose');local target=r.slots[slots[3]];local second=openAt(slots[3])
  assert(second>first and r.selectedId==target.id,'row actions reused previous target')
  local other=seed(3,'wrong peer','g-1000000-1-1');other.id=target.id;other.sourceId=target.sourceId;other.who=hex('Mallory')
  publish{rows={other}};assert(not r.selected(),'trimmed selection migrated to another session')
  assert(not w.ReaderReply:IsVisibleEx() and not w.ReaderPeer:IsVisibleEx(),'retired menu still targets another peer')
  assert(not r.replySelected() and not r.replyContext,'retired reply changed the editor')
end)

case('G03 per-message original has inherited/explicit-show/explicit-hide states',function()
  local a,b=seed('a','ORIGINAL_A'),seed('b','ORIGINAL_B');local r,render,s=start({a,b})
  assert(not r.originalShown(a) and not r.originalShown(b),'global-off baseline differs')
  toggle(r,a);assert(r.originalShown(a) and not r.originalShown(b),'opening A also expanded B')
  assert(visibleOriginal(r,a.id):find('ORIGINAL_A',1,true) and visibleOriginal(r,b.id)=='','per-message state did not affect actual cached layout')
  click('Settings');click('Original');click('Settings')
  assert(s.showOriginal and r.originalShown(a) and r.originalShown(b),'default global-on did not reach inherited B')
  toggle(r,a);assert(not r.originalShown(a) and r.originalShown(b),'explicit hide cannot override enabled global original')
  render();assert(visibleOriginal(r,a.id)=='' and visibleOriginal(r,b.id):find('ORIGINAL_B',1,true),'false override was dropped during repaint/cache retention')
  click('Settings');click('Original');click('Settings')
  assert(not s.showOriginal and not r.originalShown(a) and not r.originalShown(b),'global-off ignored explicit hide or inherited default')
  r.open('message',a);click('ReaderCopyOriginal');assert(w.ReaderInput:GetText()=='ORIGINAL_A','hidden original cannot be copied exactly')
end)

case('G03 same source in different retained sessions has independent original state',function()
  local a,b=seed('old','OLD_ORIGINAL','g-1000000-1-1'),seed('current','CURRENT_ORIGINAL')
  a.sourceId=hex('source:reused');b.sourceId=a.sourceId
  local r=start({a,b});toggle(r,a)
  assert(r.originalShown(a) and not r.originalShown(b),'source ID collision expanded another login original')
  assert(visibleOriginal(r,a.id):find('OLD_ORIGINAL',1,true) and visibleOriginal(r,b.id)=='','same-source history session shared original cache state')
end)

case('G03 formal takeover keeps original selection; revision and trimming invalidate layouts',function()
  local r=start({})
  CBReturnCaptureObserver{protocol=2,encoding='cp936-hex',capture=true,publicationSession=CBReturnData.publicationSession,publicationSequence=CBReturnData.publicationSequence,
    id='preview:one',sourceId=hex('preview:one'),orig=hex('PREVIEW_ORIGINAL'),who=hex('Alice'),recipient=hex('Self'),shard=hex('ShardA'),
    session=hex(login),gameSession=login,channel=CHAT_TYPE_PARTY,kind='player',direction='in',capturedAtMs=1000000}
  ticks(1);local preview=r.rows()[1];assert(preview and preview.local_preview,'original takeover fixture lacks preview')
  toggle(r,preview);assert(r.originalShown(preview),'preview original toggle did not register')
  local formal=seed('formal','PREVIEW_ORIGINAL');formal.sourceId=hex('preview:one');formal.zh=hex('FORMAL_TRANSLATION')
  publish{rows={formal}};assert(r.originalShown(formal) and visibleOriginal(r,formal.id):find('PREVIEW_ORIGINAL',1,true),'formal takeover discarded source original selection')
  local revised=deep(formal);revised.orig=hex('REVISED_ORIGINAL');revised.zh=hex('REVISED_TRANSLATION')
  publish{rows={revised}};assert(visibleOriginal(r,revised.id):find('REVISED_ORIGINAL',1,true) and not visibleOriginal(r,revised.id):find('PREVIEW_ORIGINAL',1,true),'same ID revision reused stale original layout')
  publish{rows={seed('other','OTHER_ORIGINAL')}}
  assert(not r.layoutCache[formal.id],'trimmed row retained its expanded original layout')
  publish{rows={formal}};assert(not r.originalShown(formal),'trimmed source expansion resurrected after reappearance')
end)

case('G03 per-message expansion preserves historical message/part anchor',function()
  local history={};for index=1,40 do history[index]=seed(index,'original body '..string.rep('original words ',8)) end
  local r=start(history);click('ScrollTop');reactions.reader_wheel_down()
  local anchor=deep(state().anchors[r.key()]);local value
  for _,candidate in ipairs(history) do if candidate.id==anchor.id then value=candidate end end
  assert(value,'original anchor fixture did not land on a message')
  toggle(r,value)
  local current=state().anchors[r.key()]
  assert(current.id==anchor.id and current.part==anchor.part and not current.latest,'expansion moved historical message/part anchor')
  toggle(r,value);current=state().anchors[r.key()]
  assert(current.id==anchor.id and current.part==anchor.part and not current.latest,'collapse moved historical message/part anchor')
end)

case('G04 unread divider has no message identity and remains stable after partial read',function()
  local history={};for index=1,30 do history[index]=seed(index,'history-'..index) end
  local r,render=start(history);click('ScrollTop');local before=firstBody(r);local anchor=deep(state().anchors[r.key()])
  local actualPosition=r.position;local lastPieces
  r.position=function(pieces,...) lastPieces=pieces;return actualPosition(pieces,...) end
  CBReturnCaptureObserver{id='capture:31',channel=CHAT_TYPE_PARTY,kind='player',direction='in'}
  CBReturnCaptureObserver{id='capture:32',channel=CHAT_TYPE_PARTY,kind='player',direction='in'}
  local first=seed(31,'new-first');local second=seed(32,'new-second');history[#history+1]=first;history[#history+1]=second
  publish{rows=history}
  assert(firstBody(r)==before,'divider append moved historical first body: '..tostring(before)..' / '..tostring(firstBody(r)))
  assert(state().anchors[r.key()].id==anchor.id,'divider append moved historical anchor')
  assert(unreadCount()==2,'divider append acknowledged unseen body or failed to register new source: '..unreadCount())
  local count=0
  for _,piece in ipairs(lastPieces or {}) do
    if piece.unreadDivider then
      count=count+1;assert(piece.readerId==nil and piece.readerSource==nil and piece.readerRow==nil and not piece.readerBody,'divider manufactured an ACK-capable message identity')
    end
  end
  assert(count==1,'one unread batch did not have exactly one generated divider')
  local key=next(r.unreadDividers);local boundary=r.unreadDividers[key]
  r.unread[r.source(first)]=nil;render()
  assert(r.unreadDividers[key]==boundary and r.unread[r.source(second)]~=nil,'reading first source moved boundary or acknowledged another source')
  click('ScrollBottom');assert(unreadCount()==0,'latest navigation did not acknowledge actually visible unread bodies')
  r.position=actualPosition
end)

case('G04 an all-unread initial batch cannot gain a divider as its first page is read',function()
  local history={};for i=1,32 do history[i]=seed(i,'page-'..i) end
  local r,render=start(history);r.unreadDividers={};r.dividerBatch=nil
  for _,entry in ipairs(history) do r.unread[r.source(entry)]={private=false} end
  local position=r.position;local total
  r.position=function(pieces,...)
    assert(not total or #pieces==total,'reading a page injected a divider')
    total=#pieces;return position(pieces,...)
  end
  render();click('ScrollTop');render();assert(total and unreadCount()>0)
  r.position=position
end)

case('G04 same-source segments generate one unread boundary',function()
  local a,b,c=seed('read','read'),seed('part1','first-unread'),seed('part2','second-unread')
  c.sourceId=b.sourceId;local r,render=start({a});local actual=r.position;local seen
  r.position=function(pieces,...) seen=pieces;return actual(pieces,...) end
  CBReturnCaptureObserver{id=r.source(b),channel=CHAT_TYPE_PARTY,kind='player',direction='in'}
  publish{rows={a,b,c}}
  local count=0;for _,piece in ipairs(seen or {}) do if piece.unreadDivider then count=count+1 end end
  assert(count==1,'source segments duplicated the same unread boundary: '..count)
  r.position=actual
end)

case('G04 reverse order, completed batches, trimming and adjacent separators',function()
  local a,b,c,d=seed(1,'old'),seed(2,'two'),seed(3,'three'),seed(4,'four')
  local r,render=start({a});local actual=r.position;local last
  r.position=function(pieces,...) last=pieces;return actual(pieces,...) end
  local function boundary()
    local found=false
    for _,piece in ipairs(last) do
      if found and piece.readerId then return piece.readerId end
      if piece.unreadDivider then found=true end
    end
  end
  local function arrive(row)
    CBReturnCaptureObserver{id=r.source(row),channel=CHAT_TYPE_PARTY,kind='player',direction='in'}
  end
  arrive(b);publish{rows={b,a},rowOrder='newest-first'}
  assert(boundary()==b.id and not r.unread[r.source(b)],'legacy order did not use the oldest unread in display order')
  arrive(c);publish{rows={c,b,a},rowOrder='newest-first'}
  assert(boundary()==c.id,'next batch reused an acknowledged boundary')
  arrive(d);publish{rows={d,b,a},rowOrder='newest-first'}
  assert(boundary()==d.id,'a trimmed boundary prevented the next divider')
  actual({{unreadDivider=true},{},{readerId=d.id,readerPart=2}},1,3,{})
  assert(r.anchors[r.key()].id==d.id and r.anchors[r.key()].part==2,'adjacent session and unread dividers swallowed the anchor')
  r.position=actual
end)

case('G04/G09 native action sheet preserves anchor and never ACKs covered content',function()
  local history={};for index=1,40 do history[index]=seed(index,'history-'..index) end
  local r,render=start(history);click('ScrollTop');reactions.reader_wheel_down()
  local before=firstText();local anchor=deep(state().anchors[r.key()]);openMessage()
  local current=r.selected();assert(current,'message action sheet lost selected row')
  local source=r.source(current);r.unread[source]={channel=CHAT_TYPE_PARTY,private=false};render()
  assert(r.unread[source],'message sheet acknowledged a source while its content was covered')
  local modalAnchor=state().anchors[r.key()]
  assert(modalAnchor.id==anchor.id and modalAnchor.part==anchor.part,'action sheet moved saved historical message part')
  click('ReaderClose');assert(firstText()==before,'closing action sheet moved historical text')
end)

case('G05 own-name matching respects body/prefix/object and ASCII word boundaries',function()
  local item=__ITEM_OPEN__..'Hero'..__ITEM_CLOSE__
  local body='Hero Heroic XHero Hero_ Hero! '..item
  local value=seed('mention',body);value.who=hex('Hero');value.zh=hex(body);value.orig=value.zh
  value.translatedObjects=tostring(#body-#item+1)..','..#item..',FFC040FF'
  local r,render=start({value});ownName='Hero';render()
  assert(r.mentionName=='Hero','reliable role name did not reach renderer')
  assert(colored(r,value.id,'0xFFFFD778')=='HeroHero','name prefix/substrings/object were incorrectly included as self mentions')
  assert(colored(r,value.id,'0xFFC040FF')=='[Hero]','self mention damaged exact object quality color: '..colored(r,value.id,'0xFFC040FF'))
  local whole={};for _,run in ipairs(spans(r,value.id)) do whole[#whole+1]=run.text end
  assert(table.concat(whole):find('Hero: Hero Heroic XHero Hero_ Hero!',1,true),'highlight changed display/copy body text')
  assert(r.copyValue(value,'original')==body and r.copyValue(value,'translation')==body,'highlight leaked formatting into native copy text')
  ownName='Other';render();assert(colored(r,value.id,'0xFFFFD778')=='','new role reused previous name highlight cache')
  ownName=nil;render();assert(r.mentionName=='' and colored(r,value.id,'0xFFFFD778')=='','unknown role guessed a self mention')
end)

case('G05 CP936 trailing ASCII bytes and literal punctuation names remain distinct',function()
  local body=string.char(129,76)..' L; A.B A-B'
  local value=seed('cp936',body);value.zh=hex(body);value.orig=value.zh
  local r,render=start({value});ownName='L';render()
  assert(colored(r,value.id,'0xFFFFD778')=='L','ASCII name matched a CP936 trail byte')
  ownName='A.B';render();assert(colored(r,value.id,'0xFFFFD778')=='A.B','punctuation name used a pattern instead of literal match')
end)

case('G05 explicit native system color stays authoritative during self mention',function()
  local value=seed('system-mention','Hero lost experience');value.channel=-10101;value.kind='system'
  value.nativeClass='LogColorLightRed';value.nativeStyle='system_progress_experience';value.zh=value.orig
  local r,render,s=start({value});s.view='system';ownName='Hero';render()
  assert(colored(r,value.id,'0xFFFFD778')=='','self mention overrode explicit native system body color')
end)

assert(#failures==0,'chat UI regressions: '..table.concat(failures,'; '))
'''


def run(addon, directory):
    prefix = test_display.HARNESS.split("CBReturnData={revision='fixture'", 1)[0]
    helpers = test_reader.HARNESS.split('-- Observe the actual production layout closure', 1)[0]
    helpers = helpers.replace("local before=#logs;assert(loadfile(__BRIDGE__))()",
        "local before=#logs;assert(loadfile(__CONVERSATIONS__))();assert(loadfile(__BRIDGE__))()")
    needle = "gameEncoding=936,rowOrder='oldest-first'"
    assert needle in helpers, 'chat UI fixture publication insertion point changed'
    helpers = helpers.replace(needle, "publicationSession=string.rep('a',32),publicationSequence=1," + needle)
    text = prefix + helpers + HARNESS
    replacements = {
        '__FORM__': test_display.widget_expression(addon / 'MainForm.(WidgetForm).xdb'),
        '__BRIDGE__': fixture.literal((addon / 'Bridge.lua').as_posix()),
        '__CONVERSATIONS__': fixture.literal((addon / 'ChatConversations.lua').as_posix()),
        '__NEW_MESSAGES__': fixture.lua_bytes('新消息：'.encode('gbk')),
        '__ITEM_OPEN__': fixture.lua_bytes('【物品：'.encode('gbk')),
        '__ITEM_CLOSE__': fixture.lua_bytes('】'.encode('gbk')),
    }
    for key, value in replacements.items():
        text = text.replace(key, value)
    probe = directory / 'chat-ui.lua'
    probe.write_text(text, encoding='ascii')
    lua51_preflight.compile_lua51((addon / 'Bridge.lua', addon / 'ChatConversations.lua', probe))
    subprocess.run([str(fixture.COMPILER), str(probe)], check=True)


def main():
    with tempfile.TemporaryDirectory(prefix='cb-chat-ui-') as temporary:
        directory = Path(temporary)
        run(build_package.generate_addon(directory / 'Addon'), directory)


if __name__ == '__main__':
    main()
