"""Offline icon contract/layout fixtures; never claim real game rendering."""
from pathlib import Path
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import build_package
import test_support as fixture

ICON_HARNESS = r'''
-- A proportional-metric native-UI fixture, deliberately independent of the
-- renderer's conservative CP936 column estimates. No translation or game IO.
local frameHandler,frameNumber,inFrame=nil,0,false
local rectReads,cloneCount=0,0
local frameItemReads,imageReads=0,{}
local gapText=string.char(0xA1,0xA1)
local textureIds={}
local inheritedFrameRegister,inheritedFrameUnregister=advEvent.RegisterEventHandler,advEvent.UnRegisterEventHandler
local frameContext,frameEvent=nil,nil
advEvent.RegisterEventHandler=function(context,fn,name,filter,flags)
  if flags and flags.frame then
    assert(type(context)=='table' and type(fn)=='function' and name=='SCRIPT_LOCAL_CHATBRIDGE_ITEM_ICON_FRAME' and filter==nil,
      'frame callback did not use the official advEvent signature')
    assert(not frameHandler,'fixture registered duplicate icon frame callback')
    frameHandler=fn;frameContext=context;frameEvent=name;return
  end
  return inheritedFrameRegister(context,fn,name,filter,flags)
end
advEvent.UnRegisterEventHandler=function(context,fn,name,filter,flags)
  if flags and flags.frame then
    assert(frameHandler==fn and frameContext==context and frameEvent==name and filter==nil,
      'frame callback was not unregistered with its own identity')
    frameHandler=nil;frameContext=nil;frameEvent=nil;return
  end
  if inheritedFrameUnregister then return inheritedFrameUnregister(context,fn,name,filter,flags) end
end
common.RegisterFrameHandler=function() error('raw common frame registration bypasses advEvent') end
common.UnRegisterFrameHandler=function() error('raw common frame unregistration bypasses advEvent') end
local nativeLookup=itemLib.GetValuedObject
itemLib.GetValuedObject=function(id)
  if inFrame then frameItemReads=frameItemReads+1 end
  return nativeLookup(id)
end
local function textWidth(value,size)
  local width,index=0,1
  while index<=#value do
    local lead=value:byte(index)
    if lead>=128 then width=width+size;index=index+2
    else
      width=width+size*((lead==32 and 0.32) or ((lead==105 or lead==108 or lead==91 or lead==93) and 0.3) or ((lead==87 or lead==77) and 0.85) or 0.54)
      index=index+1
    end
  end
  return width
end
local function extend(widget)
  local setVal,setFormat=widget.SetVal,widget.SetFormat
  function widget:SetVal(name,value) self.textFrame=frameNumber;return setVal(self,name,value) end
  function widget:SetFormat(value) self.textFrame=frameNumber;return setFormat(self,value) end
  function widget:SetAlignY(value) assert(value==0);self.alignY=value end
  function widget:SetLinespacing(value) self.lineSpacing=value end
  function widget:GetTextRect()
    assert(inFrame and frameNumber>(self.textFrame or -1),'measurement used same-frame or hidden text')
    assert(self.visible,'measurement widget was hidden before rendering')
    rectReads=rectReads+1
    if self.failMetric then error('fixture native text metrics unavailable') end
    if self.badMetric then return {sizeX=self.badMetric,sizeY=20} end
    local size=tonumber(self.format:match("fontsize='(%d+)'"))
    assert(size and self.format:find("color='0x00FFFFFF'",1,true),'text probe is visible or uses a different font')
    assert(not self.wrap and not self.multiline and not self.ellipsis,'probe may wrap or clip')
    return {posX=0,posY=0,sizeX=textWidth(self.values.value,size),sizeY=size}
  end
  function widget:SetBackgroundTexture(value)
    assert(self.resourceType=='WidgetPanel','texture assigned to a nontexture template')
    assert(value==nil or (type(value)=='table' and value.fixtureTexture),'nonnative texture transported to UI')
    if self.failTexture then error('fixture texture unavailable') end
    self.texture=value
  end
  function widget:SetName(value)
    if self.parent and self.parent.children[self.name]==self then self.parent.children[self.name]=nil end
    self.name=value
    if self.parent then self.parent.children[value]=self end
  end
end
for _,widget in pairs(w) do extend(widget) end
function mainForm:CreateChildByDesc(desc)
  assert(not inFrame,'widget creation inside the constrained frame handler')
  local template=self.children[desc];assert(template,'unverified widget descriptor')
  cloneCount=cloneCount+1
  local result=widget(desc,{},nil,nil,{kind=template.resourceType,visible=false,placement=template.placementSpec})
  result.parent=self;extend(result);return result
end
local oldLog=common.LogInfo
local iconLogs={}
common.LogInfo=function(category,message,...)
  assert(not inFrame,'logging in frame handler')
  if type(message)=='string' and message:find('CBRETURN|ICON_PIPE|',1,true) then
    assert(not message:find('Sword',1,true) and not message:find('4101',1,true),
      'icon diagnostics exposed item text or identity')
    iconLogs[#iconLogs+1]=message
  end
  return oldLog(category,message,...)
end
local oldSave=userMods.SetAvatarConfigSection
userMods.SetAvatarConfigSection=function(...) assert(not inFrame,'config IO in frame handler');return oldSave(...) end
local oldReload=reload
reload=function() frameHandler=nil;oldReload() end -- actual managed unload cancels handlers
local function frames()
  local count=0
  while frameHandler do
    count=count+1;assert(count<200,'frame handler did not retire')
    frameNumber=frameNumber+1;rectReads=0;frameItemReads=0;inFrame=true
    frameHandler(frameContext,16,frameNumber*16)
    inFrame=false;assert(rectReads<=2,'unbounded icon measurements per frame')
    assert(frameItemReads<=1,'more than one native item revalidated per frame')
  end
  return count
end
local function icons()
  local result={}
  for index=1,768 do
    local icon=w['ItemIcon'..index];if not icon then break end
    if icon.visible then result[#result+1]=icon end
  end
  return result
end
local function renderedLine(line)
  local parts={}
  for key in (line.format or ''):gmatch("<r name='([^']+)' parsing='no'/>") do
    local value=line.values[key]
    parts[#parts+1]=type(value)=='table' and value:GetText() or value or ''
  end
  return table.concat(parts)
end
local function noProbes()
  assert(not w.ItemIconMetric.visible and not frameHandler,'idle frame/probe work remained')
  for name,widget in pairs(w) do if name:match('^ItemIconMeasure%d+$') then assert(not widget.visible,'probe retained after measurement') end end
end
local function native(id,name,available)
  local object=addNative(id,name)
  local texture={fixtureTexture=true,itemId=id}
  textureIds[id]=texture
  function object:GetImage()
    assert(not inFrame,'texture lookup inside the constrained frame handler')
    imageReads[id]=(imageReads[id] or 0)+1
    if available==false then return nil end;return texture
  end
  return object
end
nativeItems={};worldMs,playMs=1000000,500000
native(4101,'Sword');native(4102,'[Sword]');native(4103,cjkName)
do
  local row=itemRow(4101,'Sword');row.orig=row.orig..encoded(' x4');row.zh=row.zh..encoded(' x4')
  fresh({row},{original=true})
  assert(#icons()==0 and frameHandler,'icons appeared before native metrics were rendered')
  assert(frames()>=2 and #icons()==2,'bilingual item icons were not produced')
  local body='sell [Sword] x4'
  assert(w.Line1.values.value:sub(-#body)==body,'icon changed message name or quantity: '..encoded(w.Line1.values.value))
  local gaps=0
  for _,link in ipairs(visibleLinks()) do
    if link.object:GetText()==gapText then gaps=gaps+1;hover(link,true);assertTooltip(link,4101);hover(link,false);clicked(link);assertTooltip(link,4101);hover(link,false) end
  end
  assert(gaps==2,'icon hit areas lost current-item hover/click identity')
  assert(renderedLine(w.Line1):find('['..gapText..'Sword] x4',1,true),'icon is outside the native item brackets')
  assert(w.Line1.format:find("color='0xFF00E526'",1,true),'item quality color changed')
  for index,icon in ipairs(icons()) do
    assert(icon.texture==textureIds[4101],'icon does not use the validated native texture')
    local probe=w['ItemIconMeasure'..index];local p=icon.placement
    local size=tonumber(probe.format:match("fontsize='(%d+)'"));local expected=textWidth(probe.values.value,size)-size+math.max(1,math.floor(size*0.06+0.5))
    assert(math.abs(p.posX-w.Line1.placement.posX-expected)<=0.6,'icon X uses estimated columns rather than native metrics')
    assert(p.sizeX==p.sizeY and p.sizeX<size,'inline icon did not scale within its one-em reserve')
  end
  noProbes()
  local stages=table.concat(iconLogs,'\n')
  for _,stage in ipairs({'metadata=1','candidate=1','identity=1','texture=1','frame_register=1','widget=1','queue=1'}) do
    assert(stages:find('ICON_PIPE|'..stage,1,true),'missing bounded privacy-safe icon stage: '..stage)
  end
  events.EVENT_SECOND_TIMER()
  local summary=iconLogs[#iconLogs]
  assert(summary:find('ICON_PIPE|FRAME|callbacks=',1,true) and summary:find('|processed=2|visible=2|metric=0|hidden=0|identity=0|bounds=0|errors=0',1,true),
    'deferred frame diagnostics did not confirm both icons were positioned')
  assert(row.objects and not row.icon and not row.texture,'texture leaked into persistent message data')
end
-- Icon rasterization must remain available when optional hover/click event
-- registration is unavailable. Interaction is a separate capability.
do
  local original=common.RegisterEventHandler
  common.RegisterEventHandler=function(fn,name)
    if name=="EVENT_VALUED_OBJECT_MOUSEOVER" or name=="EVENT_VALUED_OBJECT_CLICKED" then
      error("fixture optional item event unavailable")
    end
    return original(fn,name)
  end
  fresh({(itemRow(4101,"Sword"))})
  assert(#visibleLinks()==0,"optional item events unexpectedly remained clickable")
  assert(#icons()==0 and frameHandler,"icon pipeline was disabled by optional item events")
  frames()
  assert(#icons()==1,"icon did not render when optional item events were unavailable")
  assert(renderedLine(w.Line1):find(gapText.."Sword]",1,true),"optional event fallback lost item text")
  common.RegisterEventHandler=original
  fresh({(itemRow(4101,"Sword"))})
  frames()
end
-- Screenshot-shaped personal loot: repeated stack counts share the native
-- texture, keep quality/quantity and never replace a money row with an icon.
do
  local name,prefix,times,pieces="\208\199\189\231\231\250\231\234","\196\227\187\241\181\195\193\203\163\186","\161\193","\188\254\161\163"
  native(4801,name)
  local object=itemOpening..'['..name..']'..itemClosing
  local rows={}
  for index,count in ipairs({4,4,5,2}) do
    local body=prefix..object..times..count..pieces
    rows[#rows+1]={id='screenshot-loot-'..index,channel=-10102,who='',nativeStyle='system_items_avatar',
      orig=encoded(body),zh=encoded(body),objects=record(#prefix+1,#object,4801,nil,nil,'FF0AA7FF'),
      translatedObjects=record(#prefix+1,#object,4801,nil,nil,'FF0AA7FF')}
  end
  local money="\187\241\181\195\163\186\050\050\032\189\240\177\210\163\172\051\032\210\248\177\210\161\163"
  rows[#rows+1]={id='screenshot-money',channel=-10101,who='',nativeStyle='system_money_avatar',orig=encoded(money),zh=encoded(money)}
  imageReads={};fresh(rows);saved.view='system';reload();frames()
  assert(#icons()==4,'personal pickup icons missing or a money row gained an item icon')
  assert(imageReads[4801]==1,'repeated pickup identity queried more than once per render') -- hidden in default all view
  local text='';for index=1,12 do local line=w['Line'..index];if line.visible then text=text..renderedLine(line) end end
  for _,count in ipairs({4,5,2}) do
    assert(text:find('['..gapText..name..']'..times..count..pieces,1,true),'native bracket/name/stack count changed')
  end
  assert(text:find(money,1,true),'plain personal money text changed')
  local linked=0
  for _,link in ipairs(visibleLinks()) do
    if link.object:GetText()==gapText then
      linked=linked+1;hover(link,true);assertTooltip(link,4801);hover(link,false)
    end
  end
  assert(linked==4,'personal loot icon did not preserve item tooltip identity')
  noProbes()
end
-- Same-name instances need distinct textures and identities, including adjacent runs.
do
  local object=itemOpening..'[Sword]'..itemClosing
  fresh({{id='adjacent',channel=77,who='',orig='',zh=encoded(object..object..' x5'),translatedObjects=record(1,#object,4101)..';'..record(#object+1,#object,4102)}})
  frames();local list=icons();assert(#list==2 and list[1].texture.itemId==4101 and list[2].texture.itemId==4102,'same-name item icons merged')
end
-- Only visible rows may enter the native image API; one identity is shared
-- across distinct capture timestamps during the same render.
do
  local rows={}
  for index=1,160 do native(5000+index,'Sword');local row=itemRow(5000+index,'Sword');row.id='invisible-'..index;rows[#rows+1]=row end
  imageReads={};fresh(rows)
  local queried=0;for _,count in pairs(imageReads) do queried=queried+count end
  assert(queried>0 and queried<=12 and not imageReads[5001],'off-page history entered native texture lookup')
  frames()
  rows={}
  for index=1,80 do local row=itemRow(4101,'Sword',999900+index,499900+index);row.id='shared-'..index;rows[#rows+1]=row end
  imageReads={};fresh(rows);assert(imageReads[4101]==1,'same identity queried once per captured message instead of per render');frames()
end
-- An original item deliberately begins on the second physical line.
do
  local row=itemRow(4101,'Sword');row.zh=encoded(string.rep('X',24));row.translatedObjects=nil
  fresh({row},{original=true});frames()
  assert(#icons()==1 and w.Line1.values.original:find('\n',1,true),'fixture did not put the original icon on the second line')
  local icon=icons()[1];local size=22
  assert(icon.placement.posY==w.Line1.placement.posY+size+math.floor((size-icon.placement.sizeY)/2),'second-line icon ignored fixed line spacing')
end
-- A just-too-wide ASCII name must not move away from its icon as a word.
do
  local columns=math.max(24,math.floor((700-54-24)/(22*0.61)))
  for _,length in ipairs({columns-3,columns-2,columns-1,columns}) do
    local name=string.rep('a',length);native(4700,name);fresh({(itemRow(4700,name))},{original=true});frames()
    for index=1,12 do
      local line=w['Line'..index];local awaiting=false
      if line.visible then
        for key in line.format:gmatch("<r name='([^']+)' parsing='no'/>") do
          local value=line.values[key];local value=type(value)=='table' and value:GetText() or value or ''
          if awaiting then assert(value:gsub('^%[',''):match('^[^\n]+'),'icon orphaned from the first name character');awaiting=false end
          if value==gapText then awaiting=true end
        end
      end
      assert(not awaiting,'icon left at the end of a visible piece')
    end
  end
end
-- Font, viewport, wrapping, paging, menu and clear lifecycles.
for _,width in ipairs({420,700,875,1400}) do
  for _,font in ipairs({14,22,30}) do
    local rows={}
    for index=1,28 do local row=itemRow(4103,cjkName);row.id='icon-'..index;rows[#rows+1]=row end
    fresh(rows,{original=true});saved.windowWidth=width;saved.windowHeight=650;saved.fontSize=font;reload();frames()
    assert(#icons()>0,'icons lost on resized history viewport')
    for _,icon in ipairs(icons()) do local p=icon.placement;assert(p.posX>=0 and p.posY>=0 and p.posX+p.sizeX<w.ScrollBar.placement.posX,'icon overlaps scrollbar');assert(p.posY+p.sizeY<=mainForm.placement.sizeY,'icon escaped panel') end
    local previousClones=cloneCount;button('Previous');frames();assert(#icons()>0 and cloneCount<=previousClones+4,'history paging leaked icon widgets')
    button('Settings');frames()
    for _,icon in ipairs(icons()) do assert(icon.placement.posY>=w.SettingsFooter.placement.posY+w.SettingsFooter.placement.sizeY,'icons overlay settings controls') end
    noProbes()
    button('Settings');frames();assert(#icons()>0,'icons did not return after settings')
    button('Clear');assert(#icons()==0,'clear left stale item textures');frames();noProbes()
  end
end
do
  local long=string.rep(cjkName,80);native(4200,long);fresh({(itemRow(4200,long))},{original=true});frames()
  local pages=0
  repeat
    pages=pages+1;assert(pages<60,'long linked name pagination did not terminate')
    for _,icon in ipairs(icons()) do assert(icon.texture.itemId==4200,'long name changed item identity') end
    if not w.Previous.visible then break end
    local page=w.Page.values.value;button('Previous');frames();if page==w.Page.values.value then break end
  until false
end
-- Missing/throwing APIs, stale sessions and failed or out-of-range native metrics.
do
  local object=native(4300,'Sword',false);fresh({(itemRow(4300,'Sword'))});frames();assert(#icons()==0 and #visibleLinks()==1,'missing icon changed safe literal/item behavior')
  assert(renderedLine(w.Line1):find('[Sword]',1,true) and not renderedLine(w.Line1):find(gapText,1,true),'missing texture left a blank slot or lost brackets')
  object.GetImage=function() error('fixture image failure') end;fresh({(itemRow(4300,'Sword'))});frames();assert(#icons()==0)
  fresh({(itemRow(4101,'Sword'))});nativeItems[4101].isItem=false;frames();assert(#icons()==0,'item invalidated before render kept its texture');nativeItems[4101].isItem=nil
  worldMs,playMs=1010000,1000;fresh({(itemRow(4101,'Sword'))});frames();assert(#icons()==0,'prior-login item acquired a new-session texture');worldMs,playMs=1000000,500000
  local register=advEvent.RegisterEventHandler
  advEvent.RegisterEventHandler=function(context,fn,name,filter,flags)
    if flags and flags.frame then error('fixture frame denied') end
    return register(context,fn,name,filter,flags)
  end
  fresh({(itemRow(4101,'Sword'))});assert(#icons()==0 and #visibleLinks()==1,'denied frame API reserved an icon');advEvent.RegisterEventHandler=register
  fresh({(itemRow(4101,'Sword'))});w.ItemIconMeasure1.badMetric=100000;frames();assert(#icons()==0,'invalid native metrics painted over adjacent controls');w.ItemIconMeasure1.badMetric=nil
  for _,bad in ipairs({-1,0/0,math.huge}) do
    fresh({(itemRow(4101,'Sword'))});w.ItemIconMeasure1.badMetric=bad;frames();assert(#icons()==0,'nonfinite/negative metrics painted an icon');noProbes();w.ItemIconMeasure1.badMetric=nil
  end
  fresh({(itemRow(4101,'Sword'))});w.ItemIconMeasure1.failMetric=true;frames();assert(#icons()==0,'throwing metrics painted an icon');noProbes();events.EVENT_SECOND_TIMER();assert(iconLogs[#iconLogs]:find('|processed=1|visible=0|metric=0|hidden=0|identity=0|bounds=0|errors=1',1,true),'frame diagnostic missed a native text-metric exception');w.ItemIconMeasure1.failMetric=nil
  w.ItemIcon1.failTexture=true;fresh({(itemRow(4101,'Sword'))});frames();assert(#icons()==0 and #visibleLinks()==1,'texture assignment failure retained a gap or lost the item');noProbes();w.ItemIcon1.failTexture=nil
  local create,oldIcon=mainForm.CreateChildByDesc,w.ItemIcon1;w.ItemIcon1=nil
  mainForm.CreateChildByDesc=function() error('fixture create denied') end
  fresh({(itemRow(4101,'Sword'))});frames();assert(#icons()==0 and #visibleLinks()==1,'widget creation failure lost safe text');noProbes();mainForm.CreateChildByDesc=create;w.ItemIcon1=oldIcon
  local spacing=w.Line1.SetLinespacing;w.Line1.SetLinespacing=function() error('fixture line spacing unavailable') end
  fresh({(itemRow(4101,'Sword'))},{original=true});frames();assert(#icons()==0 and #visibleLinks()==2,'failed fixed line spacing drew misaligned icons');noProbes();w.Line1.SetLinespacing=spacing
  fresh({(itemRow(4101,'Sword'))});button('Clear');frames();assert(#icons()==0,'queued frame restored a cleared texture');noProbes()
end
-- Already rendered icons are retired immediately when the session expires,
-- even in the default all-sessions reading mode, through timer and capture.
do
  local oldGlobal=Global;Global=function(name,value) _G[name]=value end
  for _,throughCapture in ipairs({false,true}) do
    local row=itemRow(4101,'Sword');row.session=encoded('g-500000-1-1')
    fresh({row});frames();assert(#icons()==1)
    worldMs,playMs=2000000,1000
    if throughCapture then CBReturnCaptureObserver{id='icon-session-change',channel=CHAT_TYPE_PARTY,gameSession='g-1999000-2-1'}
    else events.EVENT_SECOND_TIMER() end
    assert(#icons()==0,'default all-sessions view retained a prior-login texture');noProbes()
    worldMs,playMs=1000000,500000
  end
  Global=oldGlobal
end
print('PASS: inline native item textures, prior-frame proportional measurements, bounded retiring frame work, original/translation IDs and tooltip hit regions, native bracket placement, screenshot personal pickup stacks and plain money rows, quality/name/quantity preservation, adjacent instances, font14/22/30 x width420/700/875/1400, wrapping/paging/settings/clear, missing/denied API and stale identity fallbacks. Offline contracts only; real game raster/font/hover validation remains required.')
'''

def run(addon, directory, base_harness, item_harness):
    addon, directory = Path(addon), Path(directory)
    template = ET.parse(addon / 'ItemIconTemplate.(WidgetPanel).xdb').getroot()
    assert template.findtext('Visible') == 'false'
    assert template.findtext('TransparentInput') == 'true'
    layer = ET.parse(addon / template.find('BackLayer').get('href')).getroot()
    assert layer.tag == 'WidgetLayerSimpleTexture' and layer.findtext('Scaling') == 'true'
    text = base_harness.split("CBReturnData={revision='fixture'", 1)[0] + item_harness + ICON_HARNESS
    text = text.replace('__FORM__', fixture.widget_expression(addon / 'MainForm.(WidgetForm).xdb', load_labels=True))
    text = text.replace('__BRIDGE__', fixture.literal((addon / 'Bridge.lua').as_posix()))
    target = directory / 'display_item_icons.lua'
    target.write_text(text, encoding='ascii')
    subprocess.run([str(fixture.COMPILER), str(target)], check=True)

if __name__ == '__main__':
    import test_display
    with tempfile.TemporaryDirectory(prefix='cb-icons-') as folder:
        folder = Path(folder)
        run(build_package.generate_addon(folder / 'Addon'), folder, test_display.HARNESS, test_display.ITEM_HARNESS)
