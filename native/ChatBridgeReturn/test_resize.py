"""Exercise player resizing against real Lua without a game or network."""
from pathlib import Path
import subprocess
import tempfile
import xml.etree.ElementTree as ET

import build_package
import test_display
import test_support as fixture

HERE = Path(__file__).resolve().parent

HARNESS = r'''
local function deep(value)
  if type(value)~='table' then return value end
  local result={};for key,item in pairs(value) do result[key]=deep(item) end;return result
end
local store={}
local dndMode=nil
local resizeThemes={
  {'native','','ThemeNative','0xFFE6D3A0'},
  {'warm','Warm','ThemeWarm','0xFFFFC766'},
  {'ice','Ice','ThemeIce','0xFF7DBDFF'},
  {'forest','Forest','ThemeForest','0xFF85DCB4'},
  {'violet','Violet','ThemeViolet','0xFFD0ADF2'},
  {'wine','Wine','ThemeWine','0xFFDEADBF'},
  {'graphite','Graphite','ThemeGraphite','0xFFBCCDE3'},
}
userMods.GetGlobalConfigSection=function(name)
  if name=='LB_Allods_ChatBridgeDisplay' then return deep(saved) end
  return deep(store[name])
end
userMods.SetGlobalConfigSection=function(name,value)
  if saveFails then error('fixture save failure') end
  if name=='LB_Allods_ChatBridgeDisplay' then
    local allowed={fontSize=true,showOriginal=true,showNickname=true,showTimestamp=true,showChannel=true,theme=true,displayVersion=true,
      partX=true,partY=true,remoteRevision=true,inlineVersion=true,clearedIds=true,
      windowWidth=true,windowHeight=true,view=true,viewVersion=true,showRoutine=true,showCombat=true}
    for key in pairs(value) do assert(allowed[key],'private or unknown resize setting: '..key) end
    saved=deep(value)
  else store[name]=deep(value) end
end
local function newForm()
  mainForm=__FORM__
  for _,item in pairs(mainForm.children) do
    function item:DNDRegisterGeneric(dragOnly)
      assert(dragOnly)
      if dndMode=='all-error' then error('fixture DND unavailable') end
      if self.name=='ResizeHandle' then
        if dndMode=='resize-error' then error('fixture resize unavailable') end
        if dndMode=='resize-nil' then return nil end
        self.dndId=dndMode=='shared-id' and 77 or 78
      else self.dndId=77 end
      return self.dndId
    end
    function item:Enable(value) self.enabled=value end
    function item:SetFocus(value) self.focus=value end
    function item:GetText() return self.editText or '' end
    function item:SetText(value) self.editText=value end
  end
end
local function reload()
  newForm();assert(loadfile(__BRIDGE__))()
  for _,entry in ipairs(logs) do assert(entry~='CBRETURN|RENDER_FAILED','render failed in resize fixture') end
end
local function click(name)
  if name=='Previous' then
    reactions.button_click{widget=mainForm.children.ScrollTop};return
  end
  if name=='Next' then
    local count=0
    for i=1,12 do local line=mainForm.children['Line'..i];if line and line.visible then count=count+1 end end
    for _=1,math.max(1,count) do reactions.reader_wheel_down() end
    return
  end
  assert(mainForm.children[name],'missing action '..name)
  reactions.button_click{widget=mainForm.children[name]}
end
local function ticks(count) for i=1,count do events.EVENT_SECOND_TIMER() end end
local function approx(actual,expected,message,tolerance)
  assert(type(actual)=='number' and math.abs(actual-expected)<=(tolerance or 1),message..': '..tostring(actual)..' ~= '..tostring(expected))
end
local function assertOnscreen(message)
  local p=mainForm.placement
  assert(p.sizeX>0 and p.sizeY>0 and p.posX>=0 and p.posY>=0,message..': invalid dimensions/position')
  assert(p.posX+p.sizeX<=converter.fullVirtualSizeX+1 and p.posY+p.sizeY<=converter.fullVirtualSizeY+1,message..': escaped screen')
end
local function within(name,card)
  local item=mainForm.children[name]
  if not item or not item.visible then return end
  local p,c=item.placement,card or {posX=0,posY=0,sizeX=mainForm.placement.sizeX,sizeY=mainForm.placement.sizeY}
  assert(p.sizeX>0 and p.sizeY>0,name..' has nonpositive size')
  assert(p.posX>=c.posX-1 and p.posY>=c.posY-1 and p.posX+p.sizeX<=c.posX+c.sizeX+1 and p.posY+p.sizeY<=c.posY+c.sizeY+1,name..' escapes its visible area')
end
local function separate(first,second)
  local a,b=mainForm.children[first],mainForm.children[second]
  if not a.visible or not b.visible then return end
  local p,q=a.placement,b.placement
  assert(p.posX+p.sizeX<=q.posX+1 or q.posX+q.sizeX<=p.posX+1 or p.posY+p.sizeY<=q.posY+1 or q.posY+q.sizeY<=p.posY+1,first..' overlaps '..second)
end
local function assertResizeAffordance(available)
  if available==nil then available=dndMode==nil end
  local w=mainForm.children
  local handle,grip=w.ResizeHandle,w.ResizeGrip
  assert(handle and grip,'corner hit target or glyph missing')
  assert(handle.visible==available and grip.visible==available,'corner hit target/glyph availability differs: '..tostring(dndMode))
  local theme=saved and saved.theme or 'native'
  local visibleCount=0
  for _,choice in ipairs(resizeThemes) do
    local name=choice[2]..'ResizePanel'
    local panel=w[name];assert(panel,'corner theme panel missing: '..name)
    assert(panel.visible==(available and choice[1]==theme),'stale/missing corner theme: '..name)
    if panel.visible then visibleCount=visibleCount+1 end
    for _,key in ipairs({'posX','posY','sizeX','sizeY'}) do
      approx(panel.placement[key],handle.placement[key],name..' hit geometry '..key,0)
    end
    within(name,handle.placement)
    if available and choice[1]==theme then
      assert(grip.format:find("color='"..choice[4].."'",1,true),'corner glyph retained old theme color')
    end
  end
  assert(visibleCount==(available and 1 or 0),'multiple resize theme panels visible')
  if available then
    within('ResizeHandle');within('ResizeGrip',handle.placement)
    assert(handle.placement.sizeX>=23 and handle.placement.sizeY>=23,'scaled corner hit target is too small')
  end
end
local function assertReadingBounds()
  assertResizeAffordance()
  local p=mainForm.placement
  for _,name in ipairs({'ReaderPanel','WarmReaderPanel','IceReaderPanel','ForestReaderPanel','VioletReaderPanel','WineReaderPanel','GraphiteReaderPanel'}) do
    local panel=mainForm.children[name]
    approx(panel.placement.sizeX,p.sizeX,name..' width not synchronized')
    approx(panel.placement.sizeY,p.sizeY,name..' height not synchronized')
  end
  for _,name in ipairs({'ResizeHandle','ResizeGrip','Title','Compose','Clear','Settings','Status','ScrollTop','ScrollLatest','ScrollBar','Previous','Page','Next','ViewAll','ViewPlayers','ViewSystem','ViewNpc','ViewCombat'}) do within(name) end
  for _,name in ipairs({'Compose','Clear','Settings'}) do assert(mainForm.children[name].visible,'header command hidden: '..name) end
  separate('Compose','Clear');separate('Clear','Settings');separate('DragHandle','Compose')
  local views={'ViewAll','ViewPlayers','ViewSystem','ViewNpc','ViewCombat'}
  for i,name in ipairs(views) do
    separate(name,'Status');separate(name,'ServiceAlert')
    if i>1 then separate(views[i-1],name) end
    for index=1,12 do separate(name,'Line'..index) end
  end
  local footer=p.sizeY
  for index=1,12 do
    local line=mainForm.children['Line'..index]
    if line.visible then
      within('Line'..index)
      assert(line.placement.posY+line.placement.sizeY<=mainForm.children.Page.placement.posY+1,'reading overlaps footer')
      footer=math.min(footer,line.placement.posY)
    end
  end
  local bar=mainForm.children.ScrollBar
  local slider=bar:GetChildUnchecked('__Slider')
  local thumb=slider and slider:GetChildUnchecked('__Button')
  assert(slider and thumb and not mainForm.children.ScrollSlider,'resize fixture lost native scrollbar hierarchy')
  assert(slider.placement.posX==0 and slider.placement.posY==0 and slider.placement.sizeX==bar.placement.sizeX and slider.placement.sizeY==bar.placement.sizeY,'internal scrollbar track retained template geometry during resize')
  assert(thumb.placement.sizeX==slider.placement.sizeX and thumb.placement.sizeY<=slider.placement.sizeY,'resized thumb exceeds track bounds')
  if bar:IsVisibleEx() then
    assert(bar.placement.posX>p.sizeX*0.9,'resized scrollbar moved away from right edge')
    assert(thumb.placement.posY>=0 and thumb.placement.posY+thumb.placement.sizeY<=slider.placement.sizeY,'resized thumb leaves track')
    if slider.placement.sizeY>1 then assert(thumb.placement.sizeY<slider.placement.sizeY,'short scrollbar has no thumb travel') end
    separate('ScrollTop','ScrollBar');separate('ScrollBar','ScrollLatest');separate('ScrollLatest','Page')
  else assert(not slider:IsVisibleEx() and not thumb:IsVisibleEx(),'hidden scrollbar leaked native children during resize') end
  separate('Previous','Page');separate('Page','Next');separate('Previous','Next')
  local handle=mainForm.children.ResizeHandle
  local grip=handle.placement
  if handle.visible then
    for _,name in ipairs({'ScrollTop','ScrollLatest','ScrollBar','Previous','Page','Next'}) do
      local item=mainForm.children[name];local q=item.placement
      if item.visible then assert(q.posX+q.sizeX<=grip.posX or q.posY+q.sizeY<=grip.posY or grip.posX+grip.sizeX<=q.posX or grip.posY+grip.sizeY<=q.posY,name..' blocks resize handle') end
    end
    local next=mainForm.children.Next;local q=next.placement
    if next.visible and q.posY<grip.posY+grip.sizeY and grip.posY<q.posY+q.sizeY then
      assert(grip.posX-q.posX-q.sizeX>=9,'newer button lacks a clear gap before resize handle')
    end
  end
  local page=mainForm.children.Page
  if page.visible then
    local caption=page.values.value or ''
    local font=tonumber((page.format or ''):match("fontsize='([%d.]+)'"))
    local units,at=0,1
    while at<=#caption do
      if caption:byte(at)>=129 and caption:byte(at)<=254 and at<#caption then units=units+1;at=at+2
      else units=units+0.5;at=at+1 end
    end
    assert(font and page.placement.sizeX>=font*units,'footer page caption cannot fit')
  end
end
local function fontSize(name)
  local value=mainForm.children[name].format or ''
  return tonumber(value:match("fontsize='([%d.]+)'"))
end
local function expectedFont(base,width)
  local scale=math.max(0.65,math.min(1.25,width/700))
  return math.floor(base*scale+0.5)
end
local function pickResize(x,y)
  local handle=mainForm.children.ResizeHandle
  assert(handle.dndId==78 and mainForm.children.DragHandle.dndId==77,'resize and move share DND identity')
  handle.picked=false
  events.EVENT_DND_PICK_ATTEMPT{srcId=78,kbFlags=0,posX=x or 0,posY=y or 0}
  assert(handle.picked,'corner resize required Alt or was not confirmed')
end
local function resizeDelta(dx,dy,drop)
  pickResize(100,120)
  events.EVENT_DND_DRAG_TO{srcId=78,posX=100+dx*converter.realSizeX/converter.fullVirtualSizeX,
    posY=120+dy*converter.realSizeY/converter.fullVirtualSizeY}
  if drop~=false then events.EVENT_DND_DROP_ATTEMPT{srcId=78} end
end
local function resize(width,height,drop)
  local before=deep(mainForm.placement)
  resizeDelta(width-before.sizeX,height-before.sizeY,drop)
end
local function displayed(line)
  return ((line.values.value or ''):gsub('^%[[^%]]+%] ','',1))..(line.format:find("name='original'",1,true) and (line.values.original or '') or '')
end
local function collect()
  for iteration=1,1000 do
    local before=mainForm.children.Page.values.value;click('Previous')
    if before==mainForm.children.Page.values.value then break end
  end
  local result,previous,previousStart={},{},nil
  for iteration=1,1000 do
    assertReadingBounds()
    local current={}
    for index=1,12 do local line=mainForm.children['Line'..index];if line.visible then current[#current+1]=displayed(line) end end
    local start=tonumber((mainForm.children.Page.values.value or ''):match('(%d+)%s*/%s*%d+%s*$')) or 1
    -- Continuous scrolling can leave rows visible on adjacent viewports.
    -- Deduplicate that overlap by the rendered piece start index, while still
    -- collecting every CP936 byte exactly once across resized layouts.
    local overlap=previousStart and math.max(0,math.min(#previous,#current,previousStart+#previous-start)) or 0
    for index=overlap+1,#current do result[#result+1]=current[index] end
    local before=mainForm.children.Page.values.value;click('Next')
    previous,previousStart=current,start
    if before==mainForm.children.Page.values.value then return table.concat(result):gsub('\n','') end
  end
  error('resized pagination did not terminate')
end
local function fresh(width,height,realScale)
  saved=nil;store={};logs={};reloads=0;CBReturnComposeMemory=nil
  converter={fullVirtualSizeX=width or 1920,fullVirtualSizeY=height or 1080,
    realSizeX=(width or 1920)*(realScale or 1),realSizeY=(height or 1080)*(realScale or 1)}
  CBReturnData={revision='resize_fixture',channelRevision=1,observedChannels={CHAT_TYPE_PARTY,CHAT_TYPE_RAID,CHAT_TYPE_ZONE,CHAT_TYPE_WHISPER,CHAT_TYPE_GUILD,CHAT_TYPE_SAY,CHAT_TYPE_CUSTOM_UNKNOWN,-23456},hiddenChannels={CHAT_TYPE_ZONE},capture=true,auto=false,rowOrder='oldest-first',rows={{id='a',who='',orig='',zh='68656C6C6F'}}}
  reload()
end

-- A new install retains comfortable spacing until a player resizes it.
fresh()
assert(mainForm.placement.sizeX==700 and fontSize('Line1')==22,'resize changed default reader')
assertResizeAffordance()
local initial=deep(mainForm.placement)
events.EVENT_DND_PICK_ATTEMPT{srcId=999,kbFlags=0,posX=0,posY=0}
events.EVENT_DND_DRAG_TO{srcId=999,posX=100,posY=100}
assert(mainForm.placement.sizeX==initial.sizeX and mainForm.placement.posX==initial.posX,'unrelated DND resized/moved addon')

-- Real pixel deltas normalize across the 1x and 2x game UI converter.
for _,realScale in ipairs({1,2}) do
  fresh(1920,1080,realScale)
  local oldX,oldY=mainForm.placement.posX,mainForm.placement.posY
  resize(490,180,false)
  approx(mainForm.placement.sizeX,490,'scaled pointer width')
  approx(mainForm.placement.sizeY,180,'scaled pointer height')
  approx(mainForm.placement.posX,oldX,'corner resize moved left edge')
  approx(mainForm.placement.posY,oldY,'corner resize moved top edge')
  assert(fontSize('Line1')==expectedFont(22,490),'reader font did not scale during drag')
  assert(fontSize('Title')<16,'header font did not scale with reader')
  local action=mainForm.children.Compose
  assert(action.textAttributes and tonumber(action.textAttributes.fontsize)<16,'header button text did not scale with the frame')
  assert(saved==nil or saved.windowWidth==nil,'resize persisted transient drag')
  assertReadingBounds()
  events.EVENT_DND_DROP_ATTEMPT{srcId=78}
  assert(mainForm.children.ResizeHandle.dropped,'resize drop not confirmed')
  approx(saved.windowWidth,490,'saved custom width');approx(saved.windowHeight,180,'saved custom height')
  local dropped=deep(mainForm.placement)
  reload();approx(mainForm.placement.sizeX,dropped.sizeX,'custom width not restored');approx(mainForm.placement.sizeY,dropped.sizeY,'custom height not restored')
  assert(fontSize('Line1')==expectedFont(22,490),'font scale not restored in fresh VM')
end

-- Cancel reverts the visible dimensions, font and persisted preferences.
local before,savedBefore=deep(mainForm.placement),deep(saved)
local beforeFont=fontSize('Line1')
resize(875,360,false)
assert(fontSize('Line1')>beforeFont,'growing window did not grow text')
events.EVENT_DND_DRAG_CANCELLED()
approx(mainForm.placement.sizeX,before.sizeX,'cancel width');approx(mainForm.placement.sizeY,before.sizeY,'cancel height')
assert(fontSize('Line1')==beforeFont and saved.windowWidth==savedBefore.windowWidth and saved.windowHeight==savedBefore.windowHeight,'cancel persisted transient resize/font')
events.EVENT_DND_DRAG_TO{srcId=78,posX=9000,posY=9000}
events.EVENT_DND_DROP_ATTEMPT{srcId=78}
approx(mainForm.placement.sizeX,before.sizeX,'stale canceled drag changed width');approx(mainForm.placement.sizeY,before.sizeY,'stale canceled drag changed height')

-- Width and height clamps keep the whole addon inside the virtual screen.
resize(-10000,-10000)
assert(mainForm.placement.sizeX>=420 and mainForm.placement.sizeY>80,'minimum resize cannot fit controls')
assertOnscreen('minimum bounds');assertReadingBounds()
resize(100000,100000);assertOnscreen('maximum bounds');assertReadingBounds()
events.EVENT_POS_CONVERTER_CHANGED()
assertOnscreen('converter update')

-- Changing width reflows every CP936 character and original without loss.
CBReturnData.rows={{id='long',who='506C61796572',orig=__ORIGINAL_HEX__,zh=__CHINESE_HEX__}}
for _,size in ipairs({{420,170},{490,240},{700,210},{875,360}}) do
  resize(size[1],size[2]);assertOnscreen('long-text bounds')
  assert(collect()=='Player: '..__CHINESE__..' ('..__ORIGINAL__..')','resize lost, duplicated or split CP936 text')
  assert(fontSize('Line1')==expectedFont(saved.fontSize,size[1]),'rendered text size differs from scaled base preset')
end
click('Previous')
local historyPage=mainForm.children.Page.values.value
local historyLine=displayed(mainForm.children.Line1)
resize(490,180,false)
events.EVENT_DND_DRAG_CANCELLED()
assert(mainForm.children.Page.values.value==historyPage and displayed(mainForm.children.Line1)==historyLine,'cancel changed the historical page')

-- Custom size is stable as new messages arrive and fonts are changed.
resize(490,180)
local custom=deep(mainForm.placement)
CBReturnData.rows={{id='short',who='',orig='',zh='73686F7274'}};click('Next')
approx(mainForm.placement.sizeY,custom.sizeY,'message update grew custom frame')
click('Settings');for _=1,4 do click('FontUp') end;click('Settings')
assert(saved.fontSize==30 and fontSize('Line1')==expectedFont(30,490),'base font preset ignored custom scale')
approx(mainForm.placement.sizeY,custom.sizeY,'font choice replaced player height')

-- Cards may temporarily grow the frame, then return to the custom reader.
for _,name in ipairs({'Settings','Compose'}) do
  click(name);assertOnscreen(name..' open');assertResizeAffordance()
  local w=mainForm.children
  if name=='Settings' then
    for _,item in ipairs({'SettingsTitle','SettingsHint','FontLabel','FontValue','DisplayLabel','ThemeLabel','SettingsFooter','FontDown','FontUp','Original','Nickname','Timestamp','Channel','ThemeSelect','Restore','Refresh'}) do within(item,w.SettingsPanel.placement) end
    separate('FontDown','FontValue');separate('FontValue','FontUp');separate('Original','Nickname');separate('Timestamp','Channel')
    separate('ThemeSelect','Restore');separate('Restore','Refresh')
  else
    for _,item in ipairs({'ComposeTitle','ComposeInput','ComposeRu','ComposeEn','ComposeTranslate','ComposeCancel','ComposeFooter','ComposeState'}) do within(item,w.ComposePanel.placement) end
    assert(w.ComposeInput.placement.sizeY>20,'scaled composer input unusable')
    assert(tonumber(w.ComposeInput.textAttributes.fontsize)<20,'composer input font did not follow scale')
    separate('ComposeRu','ComposeEn');separate('ComposeInput','ComposeTranslate');separate('ComposeTranslate','ComposeCancel');separate('ComposeState','ComposeTranslate')
  end
  click(name);approx(mainForm.placement.sizeX,custom.sizeX,name..' close width');approx(mainForm.placement.sizeY,custom.sizeY,name..' close height');assertResizeAffordance()
end

-- The composer belongs at the bottom, with all reading/paging above it. Long
-- service explanations get an independent full-width row, never a clipped
-- side label; wrap without losing a CP936 byte across saved-size reloads.
local function composerBounds(expected)
  assertResizeAffordance()
  local w=mainForm.children
  local card=w.ComposePanel.placement
  for _,item in ipairs({'ComposeTitle','ComposeInput','ComposeRu','ComposeEn','ComposeTranslate','ComposeCancel','ComposeState','ComposeFooter'}) do within(item,card) end
  assert(card.posY>=w.Status.placement.posY+w.Status.placement.sizeY,'bottom composer covers header')
  assert(card.posY+card.sizeY<=mainForm.placement.sizeY,'bottom composer leaves frame')
  approx(mainForm.placement.sizeY-card.posY-card.sizeY,8*(w.ComposeInput.placement.sizeY/36),'composer not bottom anchored',2)
  separate('ComposeInput','ComposeTranslate');separate('ComposeTranslate','ComposeCancel')
  separate('ComposeState','ComposeTranslate');separate('ComposeState','ComposeCancel');separate('ComposeState','ComposeFooter')
  assert(w.ComposeState.placement.posX==w.ComposeInput.placement.posX and w.ComposeState.placement.sizeX==w.ComposeInput.placement.sizeX,'service reason is not full width')
  assert(w.ComposeState.placement.posY>=w.ComposeTranslate.placement.posY+w.ComposeTranslate.placement.sizeY,'service reason overlaps action row')
  if w.Page.visible then
    assert(w.Page.placement.posY+w.Page.placement.sizeY<=card.posY,'reading footer enters bottom composer')
    for i=1,12 do local line=w['Line'..i];if line.visible then assert(line.placement.posY+line.placement.sizeY<=w.Page.placement.posY+1,'reading text enters paging/composer') end end
    for _,item in ipairs({'ScrollTop','ScrollLatest','ScrollBar'}) do local q=w[item];if q.visible then assert(q.placement.posY+q.placement.sizeY<=card.posY,'reader scrolling control enters composer') end end
  end
  if expected then
    local rendered=w.ComposeState.values.value
    assert(rendered:gsub('\n','')==expected,'service reason lost or changed across wrap')
    local lines=0
    for line in (rendered..'\n'):gmatch('(.-)\n') do
      lines=lines+1;local at=1
      while at<=#line do local byte=line:byte(at);local size=byte>=129 and byte<=254 and 2 or 1;assert(at+size-1<=#line,'service wrap splits CP936 character');at=at+size end
    end
    assert(w.ComposeState.placement.sizeY>=lines*fontSize('ComposeState'),'service reason clipped vertically')
  end
end
for _,size in ipairs({{420,170},{490,240},{700,210},{875,600}}) do
  fresh();resize(size[1],size[2]);local storedHeight=saved.windowHeight
  CBReturnData.rows={{id='top-reading',who='',orig='',zh=__CHINESE_HEX__}}
  reload();local originalHeight=mainForm.placement.sizeY
  click('Compose');composerBounds()
  assert(mainForm.children.Line1.placement.posY<mainForm.children.ComposePanel.placement.posY,'reading remains below composer')
  click('Previous');composerBounds();click('Next');composerBounds()
  click('Compose');approx(mainForm.placement.sizeY,originalHeight,'bottom composer changed stored reader height');assert(saved.windowHeight==storedHeight,'temporary composer overwrote player frame preference')
  local id='00000000000000000000000000000001'
  store.LB_Allods_ChatBridgeCompose={open=true,language='ru',counter={0,0,0,1},lastId=id}
  CBReturnData.composeRequestId=id;CBReturnData.composeState='failed';CBReturnData.composeMessageGbk=__COMPOSE_ERROR_HEX__
  reload();assertOnscreen('long service reason');composerBounds(__COMPOSE_ERROR__)
  click('Compose');approx(mainForm.placement.sizeY,originalHeight,'long error changed saved reader height')
  click('Compose');composerBounds(__COMPOSE_ERROR__)
  store.LB_Allods_ChatBridgeCompose=nil;CBReturnData.composeRequestId=nil;CBReturnData.composeState=nil;CBReturnData.composeMessageGbk=nil
end

-- Theme surfaces follow both the resized reader and the bottom composer.
-- Hidden alternative skins use the same geometry for an immediate switch.
fresh();resize(490,240);click('Settings')
local themes={{'','ThemeNative',0},{'Warm','ThemeWarm',1},{'Ice','ThemeIce',2},{'Forest','ThemeForest',3},{'Violet','ThemeViolet',4},{'Wine','ThemeWine',5},{'Graphite','ThemeGraphite',6}}
for _,selected in ipairs(themes) do
  click('ThemeSelect');click(selected[2]);assertResizeAffordance();click('Settings');click('Compose');composerBounds();assertReadingBounds()
  for _,theme in ipairs(themes) do
    for _,suffix in ipairs({'ReaderPanel','ComposePanel','ComposeInputPanel'}) do
      local skin=mainForm.children[theme[1]..suffix]
      assert(skin.visible==(theme==selected),'active composer theme differs: '..theme[1]..suffix)
      local base=mainForm.children[suffix].placement
      for _,key in ipairs({'posX','posY','sizeX','sizeY'}) do approx(skin.placement[key],base[key],'theme skin geometry '..theme[1]..suffix..' '..key) end
    end
  end
  local input,backdrop=mainForm.children.ComposeInput.placement,mainForm.children[selected[1]..'ComposeInputPanel'].placement
  for _,key in ipairs({'posX','posY','sizeX','sizeY'}) do approx(input[key],backdrop[key],'input skin geometry '..key) end
  for _,name in ipairs({'ComposeRu','ComposeEn','ComposeTranslate','ComposeCancel'}) do assert(mainForm.children[name].variant==selected[3],'bottom composer button skin differs: '..name) end
  click('Compose')
  local moving=deep(mainForm.placement)
  events.EVENT_DND_PICK_ATTEMPT{srcId=77,kbFlags=KBF_ALT,posX=100,posY=100}
  events.EVENT_DND_DRAG_TO{srcId=77,posX=100+20*converter.realSizeX/converter.fullVirtualSizeX,posY=100+10*converter.realSizeY/converter.fullVirtualSizeY}
  assertResizeAffordance();assertOnscreen('moving themed corner')
  events.EVENT_DND_DROP_ATTEMPT{srcId=77};assertResizeAffordance()
  approx(mainForm.placement.posX,moving.posX+20,'themed title move x')
  approx(mainForm.placement.posY,moving.posY+10,'themed title move y')
  resize(700,360,false);assertResizeAffordance();events.EVENT_DND_DRAG_CANCELLED();assertResizeAffordance()
  resize(875,380);assertResizeAffordance();reload();assertReadingBounds();click('Settings');assertResizeAffordance()
  assert(saved.theme==selected[1]:lower() or selected[1]=='' and saved.theme=='native','resized theme selection not restored')
end
click('Settings')

-- Service errors are independent of a compose request and remain visible in
-- reading, settings and bottom-composer modes, including a small game UI.
local function serviceBounds(expected)
  local w=mainForm.children
  assert(w.ServiceAlert.visible,'service alert disappeared')
  within('ServiceAlert')
  assert(w.ServiceAlert.values.value:gsub('\n','')==expected,'service reason changed across banner wrap')
  separate('ServiceAlert','Status');separate('ServiceAlert','Title')
  for i=1,12 do separate('ServiceAlert','Line'..i) end
  for _,name in ipairs({'SettingsPanel','ComposePanel','Page','ScrollTop','ScrollLatest','ScrollBar'}) do separate('ServiceAlert',name) end
  local card=w.SettingsPanel.placement
  for _,name in ipairs({'FontLabel','DisplayLabel','ThemeLabel','ThemeSelect','Restore','Refresh'}) do within(name,card) end
  local lines=0;for line in (w.ServiceAlert.values.value..'\n'):gmatch('(.-)\n') do
    lines=lines+1;local at=1
    while at<=#line do local byte=line:byte(at);local size=byte>=129 and byte<=254 and 2 or 1;assert(at+size-1<=#line,'service banner splits CP936 character');at=at+size end
  end
  assert(w.ServiceAlert.placement.sizeY>=lines*fontSize('ServiceAlert'),'service banner clipped vertically')
end
for _,viewport in ipairs({{1920,1080},{600,320},{480,300}}) do
  fresh(viewport[1],viewport[2]);CBReturnData.serviceState='error';CBReturnData.serviceMessageGbk=__SERVICE_ERROR_HEX__
  reload();assertOnscreen('service reading banner');serviceBounds(__SERVICE_ERROR__)
  for _,name in ipairs({'Settings','Compose'}) do
    click(name);assertOnscreen('service '..name);serviceBounds(__SERVICE_ERROR__)
    click(name);assertOnscreen('service '..name..' close');serviceBounds(__SERVICE_ERROR__)
  end
  CBReturnData.serviceState='warning';reload();serviceBounds(__SERVICE_ERROR__)
  assert(mainForm.children.ServiceAlert.format:find("color='0xFFFFD391'",1,true),'temporary warning uses fatal alert color')
  CBReturnData.serviceState='ok';reload();assert(not mainForm.children.ServiceAlert.visible,'healthy service left stale error banner')
end
-- Reject oversized, malformed hex/CP936, control bytes and absent reasons.
for _,bad in ipairs({'GG','A','81','817F','80','41420043',string.rep('41',501),''}) do
  fresh();CBReturnData.serviceState='error';CBReturnData.serviceMessageGbk=bad;reload()
  assert(not mainForm.children.ServiceAlert.visible,'invalid service reason reached banner: '..bad:sub(1,16))
end
fresh();CBReturnData.serviceState='error';reload();assert(not mainForm.children.ServiceAlert.visible,'missing service reason reached banner')

-- Temporary card height must never become the player's saved reading height.
-- Pointer dy always applies to the reader, even when the open card is taller.
for _,name in ipairs({'Settings','Compose'}) do
  fresh();resize(560,220)
  click(name);assert(mainForm.placement.sizeY>220,name..' did not temporarily expand for overlay resize fixture')
  resizeDelta(70,0)
  approx(saved.windowWidth,630,name..' horizontal resize width')
  approx(saved.windowHeight,220,name..' horizontal resize saved temporary card height')
  click(name);approx(mainForm.placement.sizeX,630,name..' horizontal resize close width')
  approx(mainForm.placement.sizeY,220,name..' horizontal resize replaced reading height')
  click(name);assert(mainForm.placement.sizeY>220,name..' did not expand before vertical resize')
  resizeDelta(0,40)
  approx(saved.windowWidth,630,name..' vertical resize changed width')
  approx(saved.windowHeight,260,name..' vertical delta was based on temporary card height')
  click(name);approx(mainForm.placement.sizeY,260,name..' vertical resize close height')
  reload();approx(mainForm.placement.sizeY,260,name..' overlay resize reading height did not persist')
end

-- Resize never reloads the addon mid-drag; normal refresh resumes afterwards.
CBReturnData.auto=true;CBReturnData.refreshSeconds=2;reload()
resize(560,200,false);local previousReloads=reloads;ticks(5)
assert(reloads==previousReloads,'automatic reload interrupted corner resize')
events.EVENT_DND_DROP_ATTEMPT{srcId=78};ticks(2)
assert(reloads>previousReloads,'automatic reload did not resume after resize')
CBReturnData.auto=false

-- Smaller screens clamp saved custom sizes and cards without hidden controls.
for _,viewport in ipairs({{600,320,1},{600,320,2},{480,300,1}}) do
  converter={fullVirtualSizeX=viewport[1],fullVirtualSizeY=viewport[2],realSizeX=viewport[1]*viewport[3],realSizeY=viewport[2]*viewport[3]}
  reload();assertOnscreen('small viewport');assertReadingBounds()
  for _,name in ipairs({'Settings','Compose'}) do
    click(name);assertOnscreen('small '..name);assertResizeAffordance()
    local panel=mainForm.children[name=='Settings' and 'SettingsPanel' or 'ComposePanel'].placement
    local controls=name=='Settings' and {'FontDown','FontValue','FontUp','Original','Nickname','Timestamp','Channel','ThemeSelect','Restore','Refresh'} or {'ComposeInput','ComposeRu','ComposeEn','ComposeTranslate','ComposeState','ComposeFooter'}
    for _,item in ipairs(controls) do within(item,panel) end
    if name=='Settings' then
      click('ThemeSelect');assertOnscreen('small theme dropdown')
      local menu=mainForm.children.ThemeMenuPanel
      assert(menu.visible,'small-screen theme dropdown did not open')
      within('ThemeMenuPanel')
      for _,theme in ipairs(resizeThemes) do
        assert(mainForm.children[theme[3]].visible,'small-screen theme choice hidden')
        within(theme[3],menu.placement)
      end
      for i=1,12 do assert(not mainForm.children['Line'..i].visible,'reading text overlaps small-screen dropdown') end
      click('ThemeSelect');assert(not menu.visible,'small-screen theme dropdown did not close')
    end
    click(name);assertOnscreen('small card close');assertResizeAffordance()
  end
end

-- Every palette retains the same corner geometry even on small screens while
-- settings/composer cards temporarily change the frame's physical scale.
for _,viewport in ipairs({{600,320,1},{480,300,2}}) do
  for _,theme in ipairs(resizeThemes) do
    fresh(viewport[1],viewport[2],viewport[3])
    click('Settings');click('ThemeSelect');click(theme[3]);assertResizeAffordance();click('Settings')
    resizeDelta(-60,30,false);assertResizeAffordance();events.EVENT_DND_DRAG_CANCELLED();assertResizeAffordance()
    click('Compose');composerBounds();assertOnscreen('small themed composer')
    click('Compose');reload();assertResizeAffordance()
  end
end

-- Unsupported DND APIs hide the decoration with the hit target in every
-- palette; a resize ID collision must never turn the corner into a move.
for _,mode in ipairs({'resize-error','resize-nil','shared-id','all-error'}) do
  dndMode=mode
  fresh()
  assertResizeAffordance(false)
  for _,theme in ipairs(resizeThemes) do
    click('Settings');click('ThemeSelect');click(theme[3]);assertResizeAffordance(false);click('Settings')
    click('Compose');assertResizeAffordance(false);click('Compose')
    reload();assertResizeAffordance(false)
  end
end
dndMode=nil;fresh();assertResizeAffordance()

-- Screen changes cancel a transient resize instead of saving stale geometry.
converter={fullVirtualSizeX=1920,fullVirtualSizeY=1080,realSizeX=3840,realSizeY=2160};reload()
resize(560,220);local savedWidth,savedHeight=saved.windowWidth,saved.windowHeight
resize(800,400,false);converter.fullVirtualSizeX=1200;converter.fullVirtualSizeY=700
events.EVENT_POS_CONVERTER_CHANGED();assertOnscreen('resize converter cancellation')
assert(saved.windowWidth==savedWidth and saved.windowHeight==savedHeight,'resolution change saved unfinished drag')

-- The width shortcut is removed; resizing retains its exact saved geometry.
assert(not mainForm.children.Width,'removed width shortcut returned')
resize(490,180)
saved.clearedIds={'preserved'};saved.remoteRevision=123;reload()
click('Settings');click('Restore');click('Settings')
assert(saved.windowWidth==nil and saved.windowHeight==nil and saved.fontSize==22,'restore retained custom size/font')
assert(saved.clearedIds[1]=='preserved' and saved.remoteRevision==123,'restore discarded clear markers/remote revision')
approx(mainForm.placement.sizeX,700,'default width after restore');assert(fontSize('Line1')==22,'default font after restore')

-- All four bottom settings actions retain usable equal widths on narrow
-- automatic windows, including selected routine/combat labels and short cards.
for _,viewport in ipairs({{480,1080,1},{600,1080,1},{480,300,1},{600,320,2}}) do
  fresh(viewport[1],viewport[2],viewport[3]);click('Settings');click('Routine');click('Combat')
  local w=mainForm.children
  assert(saved.showRoutine and saved.showCombat,'narrow comprehensive toggles did not persist')
  local actions={'Routine','Combat','Restore','Refresh'}
  local expectedWidth=w.Routine.placement.sizeX
  for index,name in ipairs(actions) do
    local item=w[name];within(name,w.SettingsPanel.placement)
    assert(item.visible,'narrow bottom settings action is hidden: '..name)
    approx(item.placement.sizeX,expectedWidth,'bottom settings widths differ: '..name,1)
    approx(item.placement.posY,w.Routine.placement.posY,'bottom settings rows differ: '..name,1)
    separate(name,'SettingsFooter');separate(name,'ThemeSelect')
    if index>1 then separate(actions[index-1],name) end
    local caption=item.values.button_label or ''
    local font=tonumber(item.textAttributes.fontsize)
    local units,at=0,1
    while at<=#caption do
      if caption:byte(at)>=129 and caption:byte(at)<=254 and at<#caption then units=units+1;at=at+2
      else units=units+0.5;at=at+1 end
    end
    assert(item.placement.sizeX>=font*units,'selected narrow settings caption cannot fit: '..name)
    if name=='Routine' or name=='Combat' then assert(caption:sub(1,4)=='[x] ','narrow toggle selection mark is absent: '..name) end
  end
  assertOnscreen('narrow equal-width settings footer');assertResizeAffordance()
end

-- Both navigation buttons and the page label retain their own footer space
-- at the largest reading font after dragging and restoring narrow/normal sizes.
for _,realScale in ipairs({1,2}) do
  for _,size in ipairs({{420,170},{700,390}}) do
    fresh(1920,1080,realScale);resize(size[1],size[2])
    saved.fontSize=30;saved.showOriginal=false;saved.showNickname=false;saved.showChannel=false
    local rows={};for index=1,80 do rows[index]={id='footer-'..index,channel=77,who='',orig='',zh='6D657373616765'} end
    CBReturnData.rows=rows;reload()
    assert(mainForm.children.Previous.visible and mainForm.children.Next.visible,'largest-font footer regression has no navigation buttons')
    assert(fontSize('Line1')==expectedFont(30,size[1]),'footer regression did not use largest reading font')
    assertReadingBounds();assertOnscreen('largest-font footer')
    reload();assertReadingBounds()
    click('Compose');assertReadingBounds();click('Compose');assertReadingBounds()
  end
end

print('PASS: free corner resize, independent DND IDs, 1x/2x coordinates, live scaled fonts/frame, drop persistence/fresh VM, largest-font narrow/normal navigation and page bounds with a clear corner gap, cancel rollback, min/max and small-screen bounds, lossless CP936 pagination, stable custom height, scaled font presets and composer, seven synchronized theme backdrops/corner targets, theme switches during drag and small-screen cards, unsupported/colliding DND hiding, persistent bottom compose errors, safe service banners in all modes, temporary cards with horizontal/vertical reading-height preservation, safe reload suspension, converter cancellation, removed width shortcut/default recovery and UI-only saved fields')
'''


def main():
    chinese = '中文俄语测试' * 40 + 'TRANSLATION_TAIL'
    original = 'Исходное сообщение ' * 12 + 'ORIGINAL_TAIL'
    with tempfile.TemporaryDirectory(prefix='cb-resize-') as temporary:
        directory = Path(temporary)
        addon = build_package.generate_addon(directory / 'Addon')
        form = ET.parse(addon / 'MainForm.(WidgetForm).xdb').getroot()
        refs = {item.get('href') for item in form.findall('Children/Item')}
        assert 'ResizeHandle.(WidgetPanel).xdb' in refs
        assert 'ResizeGrip.(WidgetTextView).xdb' in refs
        handle = ET.parse(addon / 'ResizeHandle.(WidgetPanel).xdb').getroot()
        assert handle.findtext('TransparentInput') == 'false'
        assert handle.findtext('PickChildrenOnly') == 'false'
        assert int(handle.findtext('Priority')) > 250, 'reader controls intercept resize handle'
        for prefix in ('',) + tuple(theme[0] for theme in build_package.THEMES):
            name = prefix + 'ResizePanel'
            assert name + '.(WidgetPanel).xdb' in refs, 'theme resize panel absent from main form'
            panel = ET.parse(addon / (name + '.(WidgetPanel).xdb')).getroot()
            assert int(panel.findtext('Priority')) < int(handle.findtext('Priority')), 'resize decoration intercepts DND target'
            assert panel.findtext('TransparentInput') == panel.findtext('PickChildrenOnly') == 'true'
            for axis in ('X', 'Y'):
                for field in ('Pos', 'Size'):
                    key = 'Placement/' + axis + '/' + field
                    assert panel.findtext(key) == handle.findtext(key), name + ' initial target geometry differs'
        composer = ET.parse(addon / 'ComposePanel.(WidgetPanel).xdb').getroot()
        form_height = int(form.findtext('Placement/Y/Size'))
        composer_y = int(composer.findtext('Placement/Y/Pos'))
        composer_height = int(composer.findtext('Placement/Y/Size'))
        assert composer_y + composer_height == form_height - 8, 'generated composer baseline is not bottom anchored'
        status = ET.parse(addon / 'ComposeState.(WidgetTextView).xdb').getroot()
        assert int(status.findtext('Placement/X/Pos')) == 28 and int(status.findtext('Placement/X/Size')) == 644, 'generated service reason remains a narrow side label'
        prefix = test_display.HARNESS.split("CBReturnData={revision='fixture'", 1)[0]
        text = prefix + HARNESS
        values = {
            '__FORM__': fixture.widget_expression(addon / 'MainForm.(WidgetForm).xdb'),
            '__BRIDGE__': fixture.literal((addon / 'Bridge.lua').as_posix()),
            '__CHINESE__': fixture.lua_bytes(chinese.encode('gbk')),
            '__ORIGINAL__': fixture.lua_bytes(original.encode('gbk')),
            '__CHINESE_HEX__': fixture.literal(chinese.encode('gbk').hex().upper()),
            '__ORIGINAL_HEX__': fixture.literal(original.encode('gbk').hex().upper()),
            '__SERVICE_ERROR__': fixture.lua_bytes('API Key 无效，请在助手中检查并更新 Key 后重试。'.encode('gbk')),
            '__SERVICE_ERROR_HEX__': fixture.literal('API Key 无效，请在助手中检查并更新 Key 后重试。'.encode('gbk').hex().upper()),
            '__COMPOSE_ERROR__': fixture.lua_bytes(('免费额度受限，请等待服务额度恢复后重试，或在助手中切换其他翻译服务。' * 5).encode('gbk')),
            '__COMPOSE_ERROR_HEX__': fixture.literal(('免费额度受限，请等待服务额度恢复后重试，或在助手中切换其他翻译服务。' * 5).encode('gbk').hex().upper()),
        }
        for key, value in values.items():
            text = text.replace(key, value)
        path = directory / 'resize.lua'
        path.write_text(text, encoding='ascii')
        subprocess.run([str(fixture.COMPILER), str(path)], check=True)
    print('PASS: generated corner hit target and visible resize grip; local fixture only, live game behavior still needs confirmation.')


if __name__ == '__main__':
    main()
