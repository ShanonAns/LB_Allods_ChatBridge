"""Offline icon contract/layout fixtures; never claim real game rendering."""
from pathlib import Path
import subprocess
import shutil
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
local textRectReads,smartMetricReads=0,0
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
local function extend(widget,metricContract)
  local setVal,setFormat,setStyle=widget.SetVal,widget.SetFormat,widget.SetTextStyle
  local getSmart,reposition=widget.GetSmartPlacementPlain,widget.Reposition
  widget._fixtureIconMetric=metricContract==true or widget:GetWidgetDesc().name=='ItemIconMetric'
  for _,name in ipairs({'SetMultiline','SetWrapText','SetEllipsis','SetLinespacing','SetAlignY'}) do
    assert(widget[name]==nil,'fixture invented an unsupported TextView method: '..name)
  end
  function widget:SetVal(name,value) self.textFrame=frameNumber;return setVal(self,name,value) end
  function widget:SetFormat(value) self.textFrame=frameNumber;return setFormat(self,value) end
  function widget:SetTextStyle(value)
    local result=setStyle(self,value)
    self.textFrame=frameNumber;self.styleRebuilds=(self.styleRebuilds or 0)+1
    -- The SDK warns that this recreates RenderValuedText. A strict lifecycle
    -- fixture invalidates bindings, forcing style BEFORE format/value/link.
    self.values={};self.classValues={};self.format=nil
    return result
  end
  local function contentSize(self)
    local size=tonumber((self.format or ''):match("fontsize='(%d+)'"))
    assert(size and self.format:find("color='0x00FFFFFF'",1,true),'text probe is visible or uses a different font')
    local style=self:GetTextStyle()
    assert(self.styleRebuilds and style.wrapText==false and style.multiline==false
      and style.ellipsis==false,'probe may wrap/clip or bypassed official SetTextStyle')
    return {sizeX=textWidth(self.values.value or '',size),sizeY=size}
  end
  local function measured(self)
    assert(inFrame and frameNumber>(self.textFrame or -1),'measurement used same-frame or hidden text')
    assert(self.visible,'measurement widget was hidden before rendering')
    rectReads=rectReads+1
    if self.failMetric then error('fixture native text metrics unavailable') end
    if self.badMetric then return {sizeX=self.badMetric,sizeY=20} end
    self._fixtureContentSize=contentSize(self)
    return getSmart(self)
  end
  function widget:GetTextRect()
    textRectReads=textRectReads+1
    local actual=measured(self)
    -- Native GetTextRect describes the rendered layout region. A fixed-width
    -- header can occupy its entire configured block; it is NOT guaranteed to
    -- be the tight glyph advance assumed by 1.3.2. INTERNAL resources shrink
    -- the resolved region; DEFAULT resources retain their configured width.
    return {posX=0,posY=0,sizeX=actual.sizeX,sizeY=actual.sizeY}
  end
  function widget:GetSmartPlacementPlain()
    if not self._fixtureIconMetric then return getSmart(self) end
    smartMetricReads=smartMetricReads+1
    -- The resolved size is in placement's virtual units. Do not multiply it
    -- by realSize/fullVirtualSize as one would for physical pixel rectangles.
    return measured(self)
  end
  function widget:Reposition(includeContainers)
    assert(not inFrame,'Reposition inside the constrained frame handler')
    if self._fixtureIconMetric then
      self._fixtureContentSize=contentSize(self)
      self.repositions=(self.repositions or 0)+1
    end
    return reposition(self,includeContainers)
  end
  function widget:SetBackgroundTexture(value)
    assert(self.resourceType=='WidgetPanel','texture assigned to a nontexture template')
    assert(value==nil or (type(value)=='table' and value.fixtureTexture),'nonnative texture transported to UI')
    if self.failTexture then error('fixture texture unavailable') end
    self.texture=value
  end
end
for _,widget in pairs(w) do extend(widget) end
-- Official WidgetCoreUserMods wrapper: the optional THIRD argument names the
-- raw child before publishing it in the parent's Lua lookup index. Omitting
-- that argument instead overwrites the template's same-name index immediately.
-- Later SetName clears that old key without checking which object it held.
local function createChildByDesc(self,desc,skipReposition,name)
  assert(not inFrame,'widget creation inside the constrained frame handler')
  assert(type(desc)=='table' and desc.fixtureWidgetDesc,'unverified widget descriptor')
  assert(skipReposition==nil or type(skipReposition)=='boolean','invalid CreateChildByDesc skipReposition')
  assert(name==nil or (type(name)=='string' and #name>0),'invalid CreateChildByDesc instance name')
  cloneCount=cloneCount+1
  local result=widget(name or desc.name,{},desc.variantLabels,desc.textTag,desc.metadata)
  result.resourceDescriptor=desc
  result.parent=self;extend(result)
  self.children[result:GetName()]=result
  if not skipReposition then result:Layout() end
  return result
end
mainForm.CreateChildByDesc=createChildByDesc
-- Prove the fixture contains the real hazardous wrapper behavior. A safer
-- invented SetName/clone map would let the old 1.3.1 implementation pass again.
do
  local template=widget('CloneTemplate',{},nil,nil,{kind='WidgetTextView',visible=false,
    placement={sizeX=80,sizeY=30},textStyle={lineSpacing=17}})
  local parent=widget('CloneParent',{template})
  parent.CreateChildByDesc=createChildByDesc
  local desc=template:GetWidgetDesc()
  template:SetName('CloneTemplate')
  assert(parent:GetChildUnchecked('CloneTemplate')==template,'same-name SetName changed the parent index')
  local collision=parent:CreateChildByDesc(desc,false)
  assert(collision~=template and parent:GetChildUnchecked('CloneTemplate')==collision,
    'unnamed clone did not shadow the resource-name lookup as WidgetCoreUserMods does')
  -- The actual wrapper does not protect a different object restored to the key.
  parent.children.CloneTemplate=template
  collision:SetName('RenamedClone')
  assert(parent:GetChildUnchecked('CloneTemplate')==nil and parent:GetChildUnchecked('RenamedClone')==collision,
    'SetName invented an identity guard absent from the official wrapper')
  assert(collision:GetWidgetDesc()==desc and desc.name=='CloneTemplate',
    'renaming an instance changed the stable resource descriptor')
  parent.children.CloneTemplate=template
  template:SetPlacementPlain{sizeX=999};template:SetTextStyle{lineSpacing=99}
  local named=parent:CreateChildByDesc(desc,false,'UniqueClone')
  assert(parent:GetChildUnchecked('CloneTemplate')==template and parent:GetChildUnchecked('UniqueClone')==named,
    'third-argument naming overwrote the source template')
  assert(named:GetName()=='UniqueClone' and named:GetWidgetDesc()==desc
    and named:GetPlacementPlain().sizeX==80 and named:GetTextStyle().lineSpacing==17,
    'descriptor cloning used mutable instance state instead of its original resource')
end
-- Exercise the measurement API contracts independently of renderer math.
-- A DEFAULT text block reports its configured width for different prefixes;
-- INTERNAL + GetSmartPlacementPlain reports content width in virtual units.
do
  local function probe(name,sizing,value,width)
    local result=widget(name,{},nil,nil,{kind='WidgetTextView',visible=true,
      placement={sizingX=sizing,sizingY='WIDGET_SIZING_DEFAULT',sizeX=width,sizeY=50}})
    extend(result,true)
    result:SetTextStyle{multiline=false,wrapText=false,ellipsis=false}
    result:SetFormat("<header color='0x00FFFFFF' alignx='left' fontsize='22' shadow='0'><r name='value' parsing='no'/></header>")
    result:SetVal('value',value)
    assert(result:Reposition()==result,'Reposition lost its documented WidgetSafe return')
    assert(not pcall(result.GetSmartPlacementPlain,result),'measurement ignored the rendered-frame boundary')
    return result
  end
  local defaultA=probe('MetricDefaultA','WIDGET_SIZING_DEFAULT','buy '..gapText,666)
  local defaultB=probe('MetricDefaultB','WIDGET_SIZING_DEFAULT','very long seller prefix '..gapText,666)
  local internalA=probe('MetricInternalA','WIDGET_SIZING_INTERNAL','buy '..gapText,666)
  local internalB=probe('MetricInternalB','WIDGET_SIZING_INTERNAL','very long seller prefix '..gapText,666)
  local markers={}
  for _,count in ipairs({1,2,4}) do
    markers[#markers+1]={probe=probe('MetricMarker'..count,'WIDGET_SIZING_INTERNAL',string.rep(gapText,count),666),count=count}
  end
  frameNumber=frameNumber+1;inFrame=true
  assert(defaultA:GetTextRect().sizeX==666 and defaultB:GetTextRect().sizeX==666,
    'fixture fabricated tight glyph widths for a DEFAULT header block')
  local first,second=internalA:GetSmartPlacementPlain(),internalB:GetSmartPlacementPlain()
  assert(first.sizeX==textWidth('buy '..gapText,22) and second.sizeX>first.sizeX,
    'INTERNAL smart dimensions ignored the prefix content')
  first.sizeX=9999
  assert(internalA:GetSmartPlacementPlain().sizeX==textWidth('buy '..gapText,22),
    'GetSmartPlacementPlain exposed mutable native state')
  for _,entry in ipairs(markers) do
    assert(entry.probe:GetSmartPlacementPlain().sizeX==entry.count*22,
      'transparent same-format 1/2/4 markers lost their natural advance in the contract model')
  end
  assert(internalA:GetPlacementPlain().sizeX==666
    and internalA:GetPlacementPlain().sizingX=='WIDGET_SIZING_INTERNAL',
    'smart sizing overwrote the configured placement or resource sizing')
  inFrame=false
  local full=internalA:GetPlacementPlain();full.posX=17;full.posY=5;full.sizeY=51
  internalA:SetPlacementPlain(full)
  local current=internalA:GetPlacementPlain()
  assert(current.posX==17 and current.posY==5 and current.sizeY==51
    and current.sizingX=='WIDGET_SIZING_INTERNAL' and current.sizingY=='WIDGET_SIZING_DEFAULT',
    'full placement round-trip rejected or changed unchanged resource sizing')
  for _,change in ipairs({{sizingX='WIDGET_SIZING_DEFAULT',posX=999},
    {sizingY='WIDGET_SIZING_INTERNAL',posX=999}}) do
    assert(not pcall(internalA.SetPlacementPlain,internalA,change),
      'fixture allowed changing resource-only sizing at runtime')
    local after=internalA:GetPlacementPlain()
    assert(after.sizingX==current.sizingX and after.sizingY==current.sizingY and after.posX==17,
      'rejected sizing change partly mutated native placement')
  end
end
local nativeIconTemplate,nativeIconMetric=w.ItemIconTemplate,w.ItemIconMetric
local iconDescriptor,metricDescriptor=nativeIconTemplate:GetWidgetDesc(),nativeIconMetric:GetWidgetDesc()
local nativeMetricSizing=nativeIconMetric:GetPlacementPlain().sizingX
local function assertTemplates()
  assert(mainForm:GetChildUnchecked('ItemIconTemplate',false)==nativeIconTemplate,
    'icon cloning destroyed the original ItemIconTemplate parent lookup')
  assert(mainForm:GetChildUnchecked('ItemIconMetric',false)==nativeIconMetric,
    'measurement cloning destroyed the original ItemIconMetric parent lookup')
  assert(nativeIconTemplate:GetName()=='ItemIconTemplate' and nativeIconMetric:GetName()=='ItemIconMetric',
    'icon cloning renamed a resource template')
  assert(nativeIconTemplate:GetWidgetDesc()==iconDescriptor and nativeIconMetric:GetWidgetDesc()==metricDescriptor,
    'icon cloning changed a resource descriptor identity')
  assert(nativeIconMetric:GetPlacementPlain().sizingX==nativeMetricSizing,
    'measurement template lost its original resource-only sizing')
end
-- The documented setter is partial, returns independent snapshots, and does
-- not take ownership of the caller's table. These are native API contracts,
-- not renderer-specific convenience setters that could fabricate support.
do
  local probe=widget('style-contract',{},nil,nil,{kind='WidgetTextView',
    textStyle={showClippedLine=false,lineSpacing=17}})
  local initial=probe:GetTextStyle()
  assert(initial.multiline==false and initial.wrapText==true and initial.ellipsis==true)
  assert(initial.lineSpacing==17 and initial.showClippedLine==false,'resource style was ignored')
  initial.lineSpacing=999
  assert(probe:GetTextStyle().lineSpacing==17,'GetTextStyle exposed mutable native state')
  local change={multiline=true,wrapText=false,ellipsis=false,lineSpacing=22}
  probe:SetTextStyle(change);change.lineSpacing=999
  probe:SetTextStyle{ellipsis=true}
  local current=probe:GetTextStyle()
  assert(current.multiline and current.wrapText==false and current.ellipsis
    and current.lineSpacing==22 and current.showClippedLine==false,'partial style replaced omitted properties')
  for _,bad in ipairs({{lineSpacing=1.5},{multiline=1},{wrapText='false'},
    {ellipsis=0},{lineSpacing=0/0},{unknown=true}}) do
    assert(not pcall(probe.SetTextStyle,probe,bad),'style accepted an invalid SDK field/type')
  end
  assert(probe:GetTextStyle().lineSpacing==22,'failed style writes mutated native state')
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
  assertTemplates()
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
  local beforeTextRects,beforeSmart=textRectReads,smartMetricReads
  fresh({row},{original=true})
  assertTemplates() -- the first two clones must not erase either source lookup
  assert(#icons()==0 and frameHandler,'icons appeared before native metrics were rendered')
  assert(frames()>=2 and #icons()==2,'bilingual item icons were not produced')
  assert(math.abs(icons()[1].placement.posX-icons()[2].placement.posX)>22,
    'different translated/original prefixes collapsed to the same right-edge X')
  assert(textRectReads==beforeTextRects and smartMetricReads>=beforeSmart+4,
    'icon X still relies on a fixed-block GetTextRect instead of actual smart dimensions')
  local lineStyle=w.Line1:GetTextStyle()
  assert(lineStyle.multiline and lineStyle.wrapText and not lineStyle.ellipsis
    and lineStyle.lineSpacing==22,'native fixed-line text style was not applied')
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
    assert(probe:GetPlacementPlain().sizingX=='WIDGET_SIZING_INTERNAL'
      and probe:GetWidgetDesc().metadata.placement.sizingX=='WIDGET_SIZING_INTERNAL',
      'created measurement clone lost its resource sizing')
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
-- Multiple independent item instances, ordinary rerenders and managed Lua
-- reloads must reuse uniquely named children without losing either template.
do
  local rows={}
  for index,id in ipairs({4101,4102,4103}) do
    local row=itemRow(id,id==4103 and cjkName or 'Sword');row.id='clone-lifecycle-'..index
    rows[#rows+1]=row
  end
  fresh(rows,{original=true});assertTemplates();frames()
  assert(#icons()==6,'multiple bilingual item instances lost an icon clone')
  local existing={}
  for index=1,6 do
    local icon,measure=w['ItemIcon'..index],w['ItemIconMeasure'..index]
    assert(icon and measure and icon~=nativeIconTemplate and measure~=nativeIconMetric,
      'icon/probe clone reused a resource template object')
    assert(icon:GetName()=='ItemIcon'..index and measure:GetName()=='ItemIconMeasure'..index,
      'created child was not indexed by its unique instance name')
    assert(icon:GetWidgetDesc()==iconDescriptor and measure:GetWidgetDesc()==metricDescriptor,
      'icon/probe clone lost its source resource identity')
    existing[index]={icon=icon,measure=measure}
  end
  local previousClones=cloneCount
  for iteration=1,3 do
    button('Settings');assertTemplates();frames()
    button('Settings');assertTemplates();frames()
    reload();assertTemplates();frames()
    assert(#icons()==6 and cloneCount==previousClones,'rerender/reload leaked or lost uniquely named child clones')
    for index,pair in ipairs(existing) do
      assert(w['ItemIcon'..index]==pair.icon and w['ItemIconMeasure'..index]==pair.measure,
        'rerender/reload replaced a retained uniquely named child')
    end
    noProbes()
  end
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
  assert(list[2].placement.posX>list[1].placement.posX+list[1].placement.sizeX,
    'adjacent item prefixes did not produce independent X positions')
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
-- Smart placement dimensions stay virtual when display pixels scale. The
-- original item starts on the second physical line in all three converters.
do
  local referenceX,referenceY,referenceSize
  for _,realScale in ipairs({1,1.25,2}) do
    local row=itemRow(4101,'Sword');row.zh=encoded(string.rep('X',24));row.translatedObjects=nil
    fresh({row},{original=true})
    converter={fullVirtualSizeX=1920,fullVirtualSizeY=1080,
      realSizeX=1920*realScale,realSizeY=1080*realScale}
    reload();frames();assertTemplates()
    assert(#icons()==1 and w.Line1.values.original:find('\n',1,true),
      'scale regression lost the bilingual second-line item')
    local icon=icons()[1];local p=icon:GetPlacementPlain();local rowPlacement=w.Line1:GetPlacementPlain()
    local x,y=p.posX-rowPlacement.posX,p.posY-rowPlacement.posY
    local expected=textWidth(w.ItemIconMeasure1.values.value,22)-22+1
    assert(math.abs(x-expected)<=0.6,'virtual text advance was incorrectly converted as physical pixels')
    assert(y==22+math.floor((22-p.sizeY)/2),'scaled original icon moved off its physical text line')
    if referenceX then
      assert(x==referenceX and y==referenceY and p.sizeX==referenceSize,
        'real display scaling changed smart virtual icon placement')
    else referenceX,referenceY,referenceSize=x,y,p.sizeX end
    noProbes()
  end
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
  -- Match the real client's queue=0 report by making each of its separate
  -- renderer calls fail in turn. Diagnostics identify only the fixed step;
  -- the item label and native tooltip link must remain usable.
  local failures={
    {'icon_hide','ItemIcon1','Show','hide'},
    {'texture','ItemIcon1','SetBackgroundTexture'},
    {'measure_placement','ItemIconMeasure1','SetPlacementPlain'},
    {'measure_format','ItemIconMeasure1','SetFormat'},
    {'measure_value','ItemIconMeasure1','SetVal'},
    {'measure_style','ItemIconMeasure1','SetTextStyle'},
    {'measure_show','ItemIconMeasure1','Show','show'},
    {'measure_reposition','ItemIconMeasure1','Reposition'},
    {'base_placement','ItemIconMetric','SetPlacementPlain'},
    {'base_format','ItemIconMetric','SetFormat'},
    {'base_value','ItemIconMetric','SetVal'},
    {'base_style','ItemIconMetric','SetTextStyle'},
    {'base_show','ItemIconMetric','Show','show'},
    {'base_reposition','ItemIconMetric','Reposition'},
  }
  for _,failure in ipairs(failures) do
    fresh({(itemRow(4101,'Sword'))});frames()
    local target=w[failure[2]];assert(target and type(target[failure[3]])=='function','queue failure fixture target missing: '..failure[1])
    local original=target[failure[3]]
    if failure[4]=='hide' then
      local hidden=0
      target[failure[3]]=function(self,visible)
        if visible==false then hidden=hidden+1;if hidden==2 then error('fixture queue API failure') end end
        return original(self,visible)
      end
    elseif failure[4]=='show' then
      target[failure[3]]=function(self,visible)
        if visible==true then error('fixture queue API failure') end
        return original(self,visible)
      end
    else target[failure[3]]=function() error('fixture queue API failure') end end
    local before=#iconLogs
    fresh({(itemRow(4101,'Sword'))})
    target[failure[3]]=original
    local diagnostic=table.concat(iconLogs,'\n',before+1)
    assert(diagnostic:find('ICON_PIPE|queue=0|step='..failure[1]..'|n=1',1,true),'queue diagnostic did not isolate failed API: '..failure[1])
    local displayed=renderedLine(w.Line1)
    assert(displayed:find('[Sword]',1,true) and not displayed:find(gapText,1,true),'queue API failure damaged readable fallback text: '..failure[1])
    assert(#visibleLinks()==1,'queue API failure removed native item interaction: '..failure[1])
    assert(#icons()==0,'queue API failure left a visible icon: '..failure[1])
    frames();noProbes()
  end
  -- A real client with ONLY the documented table setter succeeds above.
  -- Missing/denied supported APIs must safely preserve readable item links;
  -- layout failures expose only the fixed code, never exception contents.
  local function styleFailure(targetName,step,missing)
    fresh({(itemRow(4101,'Sword'))});frames()
    local target=w[targetName];local original=target.SetTextStyle
    if missing then target.SetTextStyle=nil
    else target.SetTextStyle=function() error('Sword 4101 PRIVATE_STYLE_ERROR') end end
    local before=#iconLogs
    fresh({(itemRow(4101,'Sword'))},{original=true})
    target.SetTextStyle=original
    local diagnostic=table.concat(iconLogs,'\n',before+1)
    assert(diagnostic:find('ICON_PIPE|'..step,1,true),'missing privacy-safe style failure diagnostic: '..targetName)
    local displayed=renderedLine(w.Line1)
    assert(displayed:find('[Sword]',1,true) and not displayed:find(gapText,1,true),
      'style failure damaged the readable fallback: '..targetName)
    assert(#icons()==0 and #visibleLinks()==2,'style failure lost links or drew misaligned icons: '..targetName)
    frames();noProbes()
  end
  for _,missing in ipairs({false,true}) do
    styleFailure('Line1','layout=0|step=text_style',missing)
    styleFailure('ItemIconMeasure1','queue=0|step=measure_style|n=1',missing)
    styleFailure('ItemIconMetric','queue=0|step=base_style|n=1',missing)
  end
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
print('PASS: DEFAULT GetTextRect block-width regression, resource-only INTERNAL sizing and actual virtual GetSmartPlacementPlain measurements; distinct-prefix X, bilingual second-line position and pixel scale1/1.25/2 invariance; official third-argument clone naming, creation-time parent indexing and unguarded SetName regression; first/multiple/repeated/reloaded clone/template identities preserved; official partial SetTextStyle-only API, no invented setters, style-rebuild rebinding and missing/denied style fallbacks; inline native item textures, prior-frame proportional measurements, bounded retiring frame work, original/translation IDs and tooltip hit regions, native bracket placement, screenshot personal pickup stacks and plain money rows, quality/name/quantity preservation, adjacent instances, font14/22/30 x width420/700/875/1400, wrapping/paging/settings/clear, missing/denied API and stale identity fallbacks. Offline contracts only; real game raster/font/hover validation remains required.')
'''

def run(addon, directory, base_harness, item_harness):
    addon, directory = Path(addon), Path(directory)
    template = ET.parse(addon / 'ItemIconTemplate.(WidgetPanel).xdb').getroot()
    assert template.findtext('Visible') == 'false'
    assert template.findtext('TransparentInput') == 'true'
    layer = ET.parse(addon / template.find('BackLayer').get('href')).getroot()
    assert layer.tag == 'WidgetLayerSimpleTexture' and layer.findtext('Scaling') == 'true'
    metric = ET.parse(addon / 'ItemIconMetric.(WidgetTextView).xdb').getroot()
    assert metric.findtext('Placement/X/Sizing') == 'WIDGET_SIZING_INTERNAL'
    def case_text(source):
        text = base_harness.split("CBReturnData={revision='fixture'", 1)[0] + item_harness + ICON_HARNESS
        text = text.replace('__FORM__', fixture.widget_expression(source / 'MainForm.(WidgetForm).xdb', load_labels=True))
        return text.replace('__BRIDGE__', fixture.literal((source / 'Bridge.lua').as_posix()))

    target = directory / 'display_item_icons.lua'
    target.write_text(case_text(addon), encoding='ascii')
    subprocess.run([str(fixture.COMPILER), str(target)], check=True)

    # Portable negative regression: restore just 1.3.2's defective assumptions
    # in a temporary generated addon. No local release/backup tree is needed.
    # Different prefixes now share fixed blocks and therefore the same X;
    # the positive fixture above must reject that observed behavior.
    with tempfile.TemporaryDirectory(prefix='cb-legacy-block-', dir=directory) as legacy_dir:
        legacy = Path(legacy_dir) / 'Addon'
        shutil.copytree(addon, legacy)
        bridge = legacy / 'Bridge.lua'
        source = bridge.read_text(encoding='utf-8')
        assert source.count('slot.measure:SetPlacementPlain({') == 1
        assert source.count('base:SetPlacementPlain({') == 1
        assert 'GetSmartPlacementPlain' in source
        source = source.replace('GetSmartPlacementPlain', 'GetTextRect')
        source = source.replace('slot.measure:SetPlacementPlain({',
            'slot.measure:SetPlacementPlain({sizeX=widget:GetPlacementPlain().sizeX+size*2,', 1)
        source = source.replace('base:SetPlacementPlain({',
            'base:SetPlacementPlain({sizeX=size*3,', 1)
        bridge.write_text(source, encoding='utf-8')
        resource = legacy / 'ItemIconMetric.(WidgetTextView).xdb'
        metric = ET.parse(resource)
        metric.find('Placement/X/Sizing').text = 'WIDGET_SIZING_DEFAULT'
        ET.SubElement(metric.find('Placement/X'), 'Size').text = '40'
        metric.write(resource, encoding='utf-8', xml_declaration=True)
        negative = Path(legacy_dir) / 'legacy_block_width.lua'
        # Do not assert the new resource schema here: this case deliberately
        # restores the previous resource and must fail the behavioral check.
        negative.write_text(case_text(legacy), encoding='ascii')
        result = subprocess.run([str(fixture.COMPILER), str(negative)],
            capture_output=True, text=True, encoding='utf-8', errors='replace')
        output = result.stdout + result.stderr
        assert result.returncode != 0, 'legacy fixed-block width mutation incorrectly passed'
        assert 'different translated/original prefixes collapsed to the same right-edge X' in output, output
        print('PASS: portable 1.3.2 fixed-block/GetTextRect mutation rejected for equal right-edge X across distinct prefixes')

if __name__ == '__main__':
    import test_display
    with tempfile.TemporaryDirectory(prefix='cb-icons-') as folder:
        folder = Path(folder)
        run(build_package.generate_addon(folder / 'Addon'), folder, test_display.HARNESS, test_display.ITEM_HARNESS)
