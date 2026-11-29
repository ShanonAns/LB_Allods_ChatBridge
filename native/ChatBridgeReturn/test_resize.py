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
userMods.GetGlobalConfigSection=function(name)
  if name=='LB_Allods_ChatBridgeDisplay' then return deep(saved) end
  return deep(store[name])
end
userMods.SetGlobalConfigSection=function(name,value)
  if saveFails then error('fixture save failure') end
  if name=='LB_Allods_ChatBridgeDisplay' then
    local allowed={fontSize=true,showOriginal=true,showNickname=true,theme=true,density=true,densityVersion=true,
      wide=true,channel=true,partX=true,partY=true,remoteRevision=true,inlineVersion=true,clearedIds=true,
      windowWidth=true,windowHeight=true}
    for key in pairs(value) do assert(allowed[key],'private or unknown resize setting: '..key) end
    saved=deep(value)
  else store[name]=deep(value) end
end
local function newForm()
  mainForm=__FORM__
  for _,item in pairs(mainForm.children) do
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
local function assertReadingBounds()
  local p=mainForm.placement
  for _,name in ipairs({'ReaderPanel','WarmReaderPanel','IceReaderPanel'}) do
    local panel=mainForm.children[name]
    approx(panel.placement.sizeX,p.sizeX,name..' width not synchronized')
    approx(panel.placement.sizeY,p.sizeY,name..' height not synchronized')
  end
  for _,name in ipairs({'ResizeHandle','ResizeGrip','Title','Compose','Clear','Settings','Status','Previous','Next','Page'}) do within(name) end
  for _,name in ipairs({'Compose','Clear','Settings'}) do assert(mainForm.children[name].visible,'header command hidden: '..name) end
  separate('Compose','Clear');separate('Clear','Settings');separate('DragHandle','Compose')
  local footer=p.sizeY
  for index=1,12 do
    local line=mainForm.children['Line'..index]
    if line.visible then
      within('Line'..index)
      assert(line.placement.posY+line.placement.sizeY<=mainForm.children.Page.placement.posY+1,'reading overlaps footer')
      footer=math.min(footer,line.placement.posY)
    end
  end
  local grip=mainForm.children.ResizeHandle.placement
  for _,name in ipairs({'Previous','Next','Page'}) do
    local item=mainForm.children[name];local q=item.placement
    if item.visible then assert(q.posX+q.sizeX<=grip.posX or q.posY+q.sizeY<=grip.posY or grip.posX+grip.sizeX<=q.posX or grip.posY+grip.sizeY<=q.posY,name..' blocks resize handle') end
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
  return (line.values.value or '')..(line.format:find("name='original'",1,true) and (line.values.original or '') or '')
end
local function collect()
  for iteration=1,1000 do
    local before=mainForm.children.Page.values.value;click('Previous')
    if before==mainForm.children.Page.values.value then break end
  end
  local result={}
  for iteration=1,1000 do
    assertReadingBounds()
    for index=1,12 do local line=mainForm.children['Line'..index];if line.visible then result[#result+1]=displayed(line) end end
    local before=mainForm.children.Page.values.value;click('Next')
    if before==mainForm.children.Page.values.value then return table.concat(result):gsub('\n','') end
  end
  error('resized pagination did not terminate')
end
local function fresh(width,height,realScale)
  saved=nil;store={};logs={};reloads=0;CBReturnComposeMemory=nil
  converter={fullVirtualSizeX=width or 1920,fullVirtualSizeY=height or 1080,
    realSizeX=(width or 1920)*(realScale or 1),realSizeY=(height or 1080)*(realScale or 1)}
  CBReturnData={revision='resize_fixture',capture=true,auto=false,rowOrder='oldest-first',rows={{id='a',who='',orig='',zh='68656C6C6F'}}}
  reload()
end

-- A new install preserves the compact default until a player resizes it.
fresh()
assert(mainForm.placement.sizeX==700 and fontSize('Line1')==22,'resize changed default reader')
assert(mainForm.children.ResizeHandle.visible and mainForm.children.ResizeGrip.visible,'resize affordance hidden')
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
click('Settings');click('FontHuge');click('Settings')
assert(saved.fontSize==30 and fontSize('Line1')==expectedFont(30,490),'base font preset ignored custom scale')
approx(mainForm.placement.sizeY,custom.sizeY,'font choice replaced player height')

-- Cards may temporarily grow the frame, then return to the custom reader.
for _,name in ipairs({'Settings','Compose'}) do
  click(name);assertOnscreen(name..' open')
  local w=mainForm.children
  if name=='Settings' then
    for _,item in ipairs({'SettingsTitle','SettingsHint','FontLabel','DisplayLabel','ThemeLabel','DensityLabel','SettingsFooter','FontNormal','FontLarge','FontHuge','Original','Nickname','ThemeNative','ThemeWarm','ThemeIce','DensitySpacious','DensityCompact','Width','Restore','Refresh'}) do within(item,w.SettingsPanel.placement) end
    separate('FontNormal','FontLarge');separate('FontLarge','FontHuge');separate('Original','Nickname')
    separate('ThemeNative','ThemeWarm');separate('ThemeWarm','ThemeIce');separate('Width','Restore');separate('Restore','Refresh')
  else
    for _,item in ipairs({'ComposeTitle','ComposeInput','ComposeRu','ComposeEn','ComposeTranslate','ComposeCancel','ComposeFooter','ComposeState'}) do within(item,w.ComposePanel.placement) end
    assert(w.ComposeInput.placement.sizeY>20,'scaled composer input unusable')
    assert(tonumber(w.ComposeInput.textAttributes.fontsize)<20,'composer input font did not follow scale')
    separate('ComposeRu','ComposeEn');separate('ComposeInput','ComposeTranslate');separate('ComposeTranslate','ComposeCancel');separate('ComposeState','ComposeTranslate')
  end
  click(name);approx(mainForm.placement.sizeX,custom.sizeX,name..' close width');approx(mainForm.placement.sizeY,custom.sizeY,name..' close height')
end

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
    click(name);assertOnscreen('small '..name)
    local panel=mainForm.children[name=='Settings' and 'SettingsPanel' or 'ComposePanel'].placement
    local controls=name=='Settings' and {'FontNormal','FontLarge','FontHuge','Original','Nickname','ThemeNative','ThemeWarm','ThemeIce','DensitySpacious','DensityCompact','Width','Restore','Refresh'} or {'ComposeInput','ComposeRu','ComposeEn','ComposeTranslate','ComposeState','ComposeFooter'}
    for _,item in ipairs(controls) do within(item,panel) end
    click(name);assertOnscreen('small card close')
  end
end

-- Screen changes cancel a transient resize instead of saving stale geometry.
converter={fullVirtualSizeX=1920,fullVirtualSizeY=1080,realSizeX=3840,realSizeY=2160};reload()
resize(560,220);local savedWidth,savedHeight=saved.windowWidth,saved.windowHeight
resize(800,400,false);converter.fullVirtualSizeX=1200;converter.fullVirtualSizeY=700
events.EVENT_POS_CONVERTER_CHANGED();assertOnscreen('resize converter cancellation')
assert(saved.windowWidth==savedWidth and saved.windowHeight==savedHeight,'resolution change saved unfinished drag')

-- Legacy quick width/default commands deliberately leave custom-size mode.
click('Settings');click('Width');assert(saved.windowWidth==nil and saved.windowHeight==nil,'width shortcut retained custom size')
click('Settings');approx(mainForm.placement.sizeX,900,'legacy wide shortcut')
assert(fontSize('Line1')==saved.fontSize,'legacy shortcut unexpectedly scales font')
resize(490,180)
saved.clearedIds={'preserved'};saved.remoteRevision=123;reload()
click('Settings');click('Restore');click('Settings')
assert(saved.windowWidth==nil and saved.windowHeight==nil and saved.fontSize==22,'restore retained custom size/font')
assert(saved.clearedIds[1]=='preserved' and saved.remoteRevision==123,'restore discarded clear markers/remote revision')
approx(mainForm.placement.sizeX,700,'default width after restore');assert(fontSize('Line1')==22,'default font after restore')

print('PASS: free corner resize, independent DND IDs, 1x/2x coordinates, live scaled fonts/frame, drop persistence/fresh VM, cancel rollback, min/max and small-screen bounds, lossless CP936 pagination, stable custom height, scaled font presets and composer, temporary cards with horizontal/vertical reading-height preservation, safe reload suspension, converter cancellation, quick width/default recovery and UI-only saved fields')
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
        prefix = test_display.HARNESS.split("CBReturnData={revision='fixture'", 1)[0]
        text = prefix + HARNESS
        values = {
            '__FORM__': fixture.widget_expression(addon / 'MainForm.(WidgetForm).xdb'),
            '__BRIDGE__': fixture.literal((addon / 'Bridge.lua').as_posix()),
            '__CHINESE__': fixture.lua_bytes(chinese.encode('gbk')),
            '__ORIGINAL__': fixture.lua_bytes(original.encode('gbk')),
            '__CHINESE_HEX__': fixture.literal(chinese.encode('gbk').hex().upper()),
            '__ORIGINAL_HEX__': fixture.literal(original.encode('gbk').hex().upper()),
        }
        for key, value in values.items():
            text = text.replace(key, value)
        path = directory / 'resize.lua'
        path.write_text(text, encoding='ascii')
        subprocess.run([str(fixture.COMPILER), str(path)], check=True)
    print('PASS: generated corner hit target and visible resize grip; local fixture only, live game behavior still needs confirmation.')


if __name__ == '__main__':
    main()
