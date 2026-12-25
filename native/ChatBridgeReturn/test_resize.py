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
  {'graphite','Graphite','ThemeGraphite','0xFF8BC6FF'},
}
userMods.GetGlobalConfigSection=function(name) return deep(store[name]) end
userMods.SetGlobalConfigSection=function(name,value)
  assert(name~='LB_Allods_ChatBridgeDisplay','resize saved display preferences globally')
  store[name]=deep(value)
end
userMods.GetAvatarConfigSection=function(name)
  if name=='LB_Allods_ChatBridgeDisplay' then return deep(saved) end
  return deep((avatarSections[avatarKey] or {})[name])
end
userMods.SetAvatarConfigSection=function(name,value)
  if saveFails then error('fixture save failure') end
  if name=='LB_Allods_ChatBridgeDisplay' then
    local allowed={fontSize=true,showOriginal=true,showNickname=true,showTimestamp=true,showChannel=true,showInput=true,theme=true,skin=true,displayVersion=true,
      partX=true,partY=true,remoteRevision=true,inlineVersion=true,clearedIds=true,
      windowWidth=true,windowHeight=true,view=true,viewVersion=true,showRoutine=true,compact=true,provider=true,providerCycleCursor=true,providerRequested=true,providerRequestRevision=true,providerRequestId=true,providerRequestStartedAtMs=true,providerNotice=true,providerNoticeContext=true}
    for key in pairs(value) do assert(allowed[key],'private or unknown resize setting: '..key) end
    saved=deep(value)
  else
    avatarSections[avatarKey]=avatarSections[avatarKey] or {};avatarSections[avatarKey][name]=deep(value)
  end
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
local assertVisibleButtons
local function click(name)
  local w=mainForm.children
  assert(w[name],'missing action '..name)
  local menuActions={Settings=true,Clear=true,Compact=true,ReaderSearch=true,ViewAll=true,ViewPlayers=true,ViewSystem=true,ViewNpc=true,ViewCombat=true}
  if not w[name]:IsVisibleEx() and w.ReaderStatus:IsVisibleEx() and menuActions[name] then
    local closingSettings=name=='Settings' and w.FontDown:IsVisibleEx()
    assert(w.ReaderTools:IsVisibleEx(),'compact action has no visible More entry: '..name)
    if assertVisibleButtons then assertVisibleButtons('before More for '..name) end
    reactions.button_click{widget=w.ReaderTools}
    assert(w.ReaderClose:IsVisibleEx(),'More has no reachable close action')
    assert(w[name]:IsVisibleEx(),'More did not expose compact action: '..name)
    if assertVisibleButtons then assertVisibleButtons('More for '..name) end
    if closingSettings then
      reactions.button_click{widget=w.ReaderClose}
      assert(not w.FontDown:IsVisibleEx(),'closing settings through More retained its controls')
      return
    end
  end
  assert(w[name]:IsVisibleEx(),'action is not reachable through visible controls: '..name)
  if assertVisibleButtons then assertVisibleButtons('before '..name) end
  reactions.button_click{widget=w[name]}
  if assertVisibleButtons then assertVisibleButtons('after '..name) end
end
local function visibleReadingRows()
  local count=0
  for index=1,32 do local line=mainForm.children['Line'..index];if line and line.visible then count=count+1 end end
  return math.max(1,count)
end
local function advanceViewport()
  local count=visibleReadingRows()
  for _=1,count do reactions.reader_wheel_down() end
end
local function ticks(count) for i=1,count do events.EVENT_SECOND_TIMER() end end
local function approx(actual,expected,message,tolerance)
  assert(type(actual)=='number' and math.abs(actual-expected)<=(tolerance or 1),message..': '..tostring(actual)..' ~= '..tostring(expected))
end
local function assertOnscreen(message)
  local p=mainForm.placement
  assert(p.sizeX>0 and p.sizeY>0 and p.posX>=0 and p.posY>=0,message..': invalid dimensions/position')
  assert(p.posX+p.sizeX<=converter.fullVirtualSizeX+1 and p.posY+p.sizeY<=converter.fullVirtualSizeY+1,message..': escaped screen: '..p.posX..','..p.posY..' '..p.sizeX..'x'..p.sizeY..' in '..converter.fullVirtualSizeX..'x'..converter.fullVirtualSizeY)
end
local function within(name,card)
  local item=mainForm.children[name]
  if not item or not item.visible then return end
  local p,c=item.placement,card or {posX=0,posY=0,sizeX=mainForm.placement.sizeX,sizeY=mainForm.placement.sizeY}
  assert(p.sizeX>0 and p.sizeY>0,name..' has nonpositive size')
  assert(p.posX>=c.posX-1 and p.posY>=c.posY-1 and p.posX+p.sizeX<=c.posX+c.sizeX+1 and p.posY+p.sizeY<=c.posY+c.sizeY+1,name..' escapes its visible area: '..p.posX..','..p.posY..' '..p.sizeX..'x'..p.sizeY..' in '..c.posX..','..c.posY..' '..c.sizeX..'x'..c.sizeY)
end
local function separate(first,second)
  local a,b=mainForm.children[first],mainForm.children[second]
  if not a.visible or not b.visible then return end
  local p,q=a.placement,b.placement
  assert(p.posX+p.sizeX<=q.posX+1 or q.posX+q.sizeX<=p.posX+1 or p.posY+p.sizeY<=q.posY+1 or q.posY+q.sizeY<=p.posY+1,first..' overlaps '..second)
end
assertVisibleButtons=function(context)
  local names={}
  for name,item in pairs(mainForm.children) do
    if item.resourceType=='WidgetButton' and item:IsVisibleEx() then names[#names+1]=name end
  end
  table.sort(names)
  for index,name in ipairs(names) do
    within(name)
    local p=mainForm.children[name].placement
    for previous=1,index-1 do
      local other=names[previous];local q=mainForm.children[other].placement
      assert(p.posX+p.sizeX<=q.posX+1 or q.posX+q.sizeX<=p.posX+1 or p.posY+p.sizeY<=q.posY+1 or q.posY+q.sizeY<=p.posY+1,
        context..': '..name..' overlaps '..other..' in '..mainForm.placement.sizeX..'x'..mainForm.placement.sizeY..' ('..p.posX..','..p.posY..' '..p.sizeX..'x'..p.sizeY..' / '..q.posX..','..q.posY..' '..q.sizeX..'x'..q.sizeY..')')
    end
  end
end
local function textUnits(value)
  local units,at=0,1
  while at<=#value do
    local wide=value:byte(at)>=129 and value:byte(at)<=254 and at<#value
    units=units+(wide and 1 or 0.7);at=at+(wide and 2 or 1)
  end
  return units
end
local function assertHeaderBounds(context)
  assertVisibleButtons(context)
  local w=mainForm.children
  local visible={}
  local bottom=0
  for _,entry in ipairs({{'Title',16},{'BrandSubtitle',11},{'BrandGlyph',18}}) do
    local name,minimum=entry[1],entry[2];local item=w[name]
    if item.visible then
      within(name);visible[#visible+1]=name
      local p=item.placement;local font=tonumber((item.format or ''):match("fontsize='([%d.]+)'"))
      assert(font and font>=minimum,context..': unreadable header label '..name)
      assert(p.sizeY>=font,context..': final scale clips header label height: '..name)
      assert(p.sizeX+1>=textUnits(item.values.value or '')*font,context..': final scale clips header label width: '..name..' '..p.sizeX..' < '..textUnits(item.values.value or '')*font..' in '..mainForm.placement.sizeX..'x'..mainForm.placement.sizeY)
      bottom=math.max(bottom,p.posY+p.sizeY)
    end
  end
  assert((w.Title.values.value or ''):find('v'..__ADDON_VERSION__,1,true),context..': title lost its version')
  for _,name in ipairs({'ReaderStatus','ReaderUnread','Clear','Compose','Settings','Compact','ReaderTools'}) do
    local item=w[name]
    local headerAction=w.ReaderStatus.visible and name~='Settings' or not w.ReaderStatus.visible and name~='ReaderTools'
    if item.visible and headerAction then
      within(name);visible[#visible+1]=name
      local p=item.placement;local font=tonumber((item.textAttributes or {}).fontsize)
      assert(font and font>=15,context..': unreadable header action '..name)
      assert(p.sizeX>=24 and p.sizeY>=24 and p.sizeY>=font,context..': final scale shrank header action height: '..name)
      assert(p.sizeX+1>=textUnits(item.values.button_label or '')*font+8,context..': final scale clips header action caption: '..name)
      bottom=math.max(bottom,p.posY+p.sizeY)
    end
  end
  if w.ReaderStatus.visible then
    local drag,hint=w.DragHandle.placement,w.BrandSubtitle.placement
    assert(w.BrandSubtitle.visible and #w.BrandSubtitle.values.value>0,context..': missing move reminder')
    assert(drag.sizeX>=44 and drag.sizeY>=28 and hint.posX>=drag.posX and hint.posX+hint.sizeX<=drag.posX+drag.sizeX and hint.posY>=drag.posY and hint.posY+hint.sizeY<=drag.posY+drag.sizeY,context..': reminder outside drag target')
    for _,name in ipairs({'ReaderStatus','ReaderUnread','Compose','Clear','ReaderTools','Compact'}) do separate('DragHandle',name) end
    if w.ViewAll.visible and not w.ReaderClose.visible then
      local previous=0
      for _,name in ipairs({'ReaderStatus','ReaderUnread','Compose','DragHandle','Clear','ReaderTools','Compact'}) do
        local p=w[name].placement
        assert(w[name]:IsVisibleEx() and p.posX>=previous and p.posY==w.Compose.placement.posY and p.sizeY==w.Compose.placement.sizeY,context..': broken header order/visibility '..name)
        previous=p.posX+p.sizeX
      end
    end
  end
  for index,name in ipairs(visible) do
    for previous=1,index-1 do separate(name,visible[previous]) end
  end
  for index=1,8 do
    local name=index==1 and 'Status' or 'Status'..index;local item=w[name]
    if item.visible then
      within(name)
      local p=item.placement;local font=tonumber((item.format or ''):match("fontsize='([%d.]+)'"))
      assert(font and font>=14 and p.sizeY>=font,context..': status row font is clipped: '..name)
      assert(p.posY>=bottom,context..': status row overlaps the header or previous row: '..name)
      bottom=p.posY+p.sizeY
    end
  end
  for _,name in ipairs({'ServiceAlert','ViewAll','ReaderAllChannels','SettingsPanel','WarmSettingsPanel','IceSettingsPanel','ForestSettingsPanel','VioletSettingsPanel','WineSettingsPanel','GraphiteSettingsPanel','ComposePanel','WarmComposePanel','IceComposePanel','ForestComposePanel','VioletComposePanel','WineComposePanel','GraphiteComposePanel','Page'}) do
    local item=w[name]
    if item and item.visible then assert(item.placement.posY>=bottom-1,context..': status rows overlap '..name) end
  end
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
local function assertReadingCovered(context)
  local w=mainForm.children
  for index=1,32 do
    for _,prefix in ipairs({'Line','ReaderRow','MessageRule'}) do
      assert(not w[prefix..index]:IsVisibleEx(),context..': covered reading retained '..prefix..index)
    end
  end
  for _,name in ipairs({'Page','ScrollTop','ScrollBottom','ScrollBar'}) do
    assert(not w[name]:IsVisibleEx(),context..': covered reading retained '..name)
  end
end
local function assertReadingBounds()
  assertResizeAffordance();assertHeaderBounds('reader')
  local p=mainForm.placement
  for _,name in ipairs({'ReaderPanel','WarmReaderPanel','IceReaderPanel','ForestReaderPanel','VioletReaderPanel','WineReaderPanel','GraphiteReaderPanel'}) do
    local panel=mainForm.children[name]
    approx(panel.placement.sizeX,p.sizeX,name..' width not synchronized')
    approx(panel.placement.sizeY,p.sizeY,name..' height not synchronized')
  end
  for _,name in ipairs({'ResizeHandle','ResizeGrip','Title','Compose','Clear','Settings','Status','ScrollTop','ScrollBottom','ScrollBar','Page','ViewAll','ViewPlayers','ViewSystem','ViewNpc','ViewCombat'}) do within(name) end
  assert(not mainForm.children.Previous and not mainForm.children.Next,'removed older/newer native buttons remain after resize')
  assert(not mainForm.children.UnreadNotice,'removed footer unread resource remains after resize')
  local tight=mainForm.children.ReaderStatus.visible
  assert(mainForm.children.Compose.visible and (tight and mainForm.children.ReaderTools.visible or mainForm.children.Settings.visible and mainForm.children.Clear.visible),'reader lost compose or reachable settings/Clear menu')
  if mainForm.children.ReaderUnread.visible then
    separate('ReaderUnread','Clear');separate('ReaderUnread','Title');separate('ReaderUnread','DragHandle')
    local unread,clear=mainForm.children.ReaderUnread.placement,mainForm.children.Clear.placement
    if tight then
      separate('ReaderUnread','Compose');separate('ReaderUnread','ReaderStatus');separate('ReaderUnread','ReaderTools')
      assert(mainForm.children.ReaderStatus.placement.sizeX>=24 and mainForm.children.ReaderTools.placement.sizeY>=24,'compact menu/status target is too small')
    else assert(unread.posY==clear.posY and unread.posX+unread.sizeX<=clear.posX,'unread action does not precede Clear in the header') end
  end
  separate('Clear','Compose');separate('Compose','Settings');separate('Settings','Compact')
  separate('Title','Clear');separate('DragHandle','Clear');separate('DragHandle','Compose')
  local views={'ViewAll','ViewPlayers','ViewSystem','ViewNpc','ViewCombat'}
  for i,name in ipairs(views) do
    separate(name,'Status');separate(name,'ServiceAlert')
    if i>1 then separate(views[i-1],name) end
    for index=1,32 do separate(name,'Line'..index) end
  end
  local tools={'ReaderAllChannels','ReaderParty','ReaderGuild','ReaderWhisper','ReaderSearch','ReaderTools'}
  if mainForm.children.ViewAll.visible then
    -- Channel filters remain available beside Search and More. Their real
    -- readable fonts must fit the row even when the window is narrowed.
    assert(mainForm.children.ReaderUnread.visible and not mainForm.children.ReaderChannels.visible,'top unread action is missing or secondary channel tool leaked')
    local category=mainForm.children.ViewAll.placement
    local channelBottom=category.posY+category.sizeY
    local toolY,toolBottom=nil,0
    local ordered=tight and {'ViewAll','ReaderParty','ReaderGuild','ReaderWhisper'} or tools
    for index,name in ipairs(ordered) do
      local item=mainForm.children[name];local q=item.placement
      assert(item.visible and (tight and q.posY==category.posY or not tight and q.posY>=channelBottom-1),'resized reader tool overlaps category tabs: '..name);within(name)
      assert(not toolY or math.abs(q.posY-toolY)<=1,'resized reader tools do not share a row');toolY=q.posY
      if index>1 then local previous=mainForm.children[ordered[index-1]].placement;assert(previous.posX+previous.sizeX<=q.posX+1,'resized reader tool order overlaps') end
      local font=item.textAttributes and tonumber(item.textAttributes.fontsize)
      assert(q.sizeX>=24 and q.sizeY>=24 and font and font>=15,'resized reader tool is too small: '..name)
      local caption,units,at=item.values.button_label or '',0,1
      while at<=#caption do
        local lead=caption:byte(at)
        if lead>=129 and lead<=254 and at<#caption then units=units+1;at=at+2
        else units=units+0.5;at=at+1 end
      end
      assert(q.sizeX+1>=font*units,'resized channel caption is clipped: '..name)
      for line=1,32 do separate(name,'Line'..line) end
      toolBottom=math.max(toolBottom,q.posY+q.sizeY)
    end
    assert(not mainForm.children.ReaderOpacity.visible,'background setting leaked onto resized reader')
    for line=1,32 do local item=mainForm.children['Line'..line];if item.visible then assert(item.placement.posY>=toolBottom-1,'resized chat starts inside its toolbar') end end
  else
    for _,name in ipairs(tools) do assert(not mainForm.children[name].visible or tight and name=='ReaderTools','reader tool leaked into an overlay: '..name) end
  end
  assert(tonumber((mainForm.children.Title.format or ''):match("fontsize='([%d.]+)'"))>=16,'resized title fell below readable font size')
  if mainForm.children.Status:IsVisibleEx() then
    assert(tonumber((mainForm.children.Status.format or ''):match("fontsize='([%d.]+)'"))>=14,'resized status fell below readable font size')
  else
    local status=mainForm.children.ReaderStatus
    assert(status:IsVisibleEx() and tonumber((status.textAttributes or {}).fontsize)>=15,'resized compact status lost its readable entry')
  end
  if tight and mainForm.children.ViewAll.visible then
    local move=mainForm.children.DragHandle.placement
    assert(move.sizeX>=24 and move.sizeY>=24,'compact move target cannot be gripped')
    separate('DragHandle','ReaderStatus');separate('DragHandle','ReaderTools')
  end
  local footer=p.sizeY
  for index=1,32 do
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
    assert(mainForm.children.ScrollTop:IsVisibleEx() and mainForm.children.ScrollBottom:IsVisibleEx(),'overflow lost a matching top/bottom arrow')
    separate('ScrollTop','ScrollBar');separate('ScrollBar','ScrollBottom');separate('ScrollBottom','Page');separate('ScrollBottom','ReaderUnread')
    assert(mainForm.children.ScrollTop.values.button_label=='^' and mainForm.children.ScrollBottom.values.button_label=='v','scroll arrow glyphs are not symmetric')
    assert(bar.placement.posY+bar.placement.sizeY<=mainForm.children.ScrollBottom.placement.posY+1,'scroll track overlaps bottom arrow')
    for index=1,32 do separate('ScrollBottom','Line'..index);separate('ScrollBar','Line'..index);separate('ScrollTop','Line'..index) end
  else assert(not slider:IsVisibleEx() and not thumb:IsVisibleEx(),'hidden scrollbar leaked native children during resize') end
  separate('Page','ReaderUnread')
  local handle=mainForm.children.ResizeHandle
  local grip=handle.placement
  if handle.visible then
    for _,name in ipairs({'ScrollTop','ScrollBottom','ScrollBar','Page'}) do
      local item=mainForm.children[name];local q=item.placement
      if item.visible then assert(q.posX+q.sizeX<=grip.posX or q.posY+q.sizeY<=grip.posY or grip.posX+grip.sizeX<=q.posX or grip.posY+grip.sizeY<=q.posY,name..' blocks resize handle: frame='..p.sizeX..'x'..p.sizeY..' control='..q.posX..','..q.posY..','..q.sizeX..','..q.sizeY..' grip='..grip.posX..','..grip.posY..','..grip.sizeX..','..grip.sizeY) end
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
    assert(page.placement.posX<=24,'page caption did not reclaim the removed left button space')
    assert(page.placement.sizeY>=font,'condensed footer clips its readable page caption')
    assert(not (page.values.value or ''):find(__NEW_MESSAGES__,1,true),'unread count is still mixed into the muted page caption')
  end
end
local function fontSize(name)
  local value=mainForm.children[name].format or ''
  return tonumber(value:match("fontsize='([%d.]+)'"))
end
local function assertSettingsReadability(message)
  local w=mainForm.children
  assert(w.SettingsPanel.visible,message..': settings card is hidden')
  if w.ReaderStatus:IsVisibleEx() then assertReadingCovered(message) end
  local labels={'SettingsTitle','SettingsHint','FontLabel','FontValue','DisplayLabel','ThemeLabel','SettingsFooter'}
  local actions={'ShowInput','FontDown','FontUp','ProviderNext','Original','Nickname','Timestamp','Channel','ThemeSelect','ReaderOpacity','Routine','Restore','Refresh'}
  local visible={}
  for _,name in ipairs(labels) do
    local item=w[name]
    if item.visible then
      within(name,w.SettingsPanel.placement);visible[#visible+1]=name
      local font=fontSize(name)
      assert(font and font>=(name=='SettingsTitle' and 18 or 14),message..': unreadable settings label '..name)
      local lines=1;for _ in (item.values.value or ''):gmatch('\n') do lines=lines+1 end
      assert(item.placement.sizeY>=font*lines,message..': settings label is vertically clipped: '..name)
    end
  end
  for _,name in ipairs(actions) do
    local item=w[name]
    if item.visible then
      within(name,w.SettingsPanel.placement);visible[#visible+1]=name
      local font=item.textAttributes and tonumber(item.textAttributes.fontsize)
      assert(font and font>=15,message..': unreadable settings action '..name)
      assert(item.placement.sizeX>=24 and item.placement.sizeY>=24,message..': settings target is smaller than 24: '..name)
      assert(item.placement.sizeY>=font,message..': settings button text is vertically clipped: '..name)
    end
  end
  if w.ProviderNext.visible then
    assert((w.ProviderNext.values.button_label or ''):find(__CURRENT_MYMEMORY__,1,true),message..': current translation service is not shown')
    assert(w.ProviderNext.placement.posY>=w.FontUp.placement.posY+w.FontUp.placement.sizeY-1,message..': provider switch overlaps the font row')
    assert(w.DisplayLabel.placement.posY>=w.ProviderNext.placement.posY+w.ProviderNext.placement.sizeY-1,message..': provider switch overlaps display options')
    assert(w.ProviderNext.placement.sizeX>w.FontUp.placement.sizeX*2,message..': provider switch did not get an independent full row')
  end
  local menu=w.ThemeMenuPanel
  if menu.visible then
    within('ThemeMenuPanel');local themeRows,themeColumns={},{}
    for _,theme in ipairs(resizeThemes) do
      local name=theme[3];local item=w[name];local p=item.placement
      assert(item.visible,message..': theme option is hidden: '..name)
      within(name,menu.placement);visible[#visible+1]=name
      local font=item.textAttributes and tonumber(item.textAttributes.fontsize)
      assert(font and font>=15,message..': unreadable theme option: '..name)
      assert(p.sizeX>=24 and p.sizeY>=24 and p.sizeY>=font,message..': theme option is too small: '..name)
      themeRows[tostring(p.posY)]=true;themeColumns[tostring(p.posX)]=true
    end
    if converter.fullVirtualSizeY<=240 then
      local rowCount,columnCount=0,0
      for _ in pairs(themeRows) do rowCount=rowCount+1 end
      for _ in pairs(themeColumns) do columnCount=columnCount+1 end
      assert(rowCount<=4 and columnCount>=2,message..': short theme picker did not use its available width')
    end
    assert(w.ThemeSelect.visible,message..': theme picker has no visible close selector')
  end
  for index,name in ipairs(visible) do
    separate(name,'Status');separate(name,'ServiceAlert')
    for previous=1,index-1 do separate(name,visible[previous]) end
  end
  assertOnscreen(message)
end
local function expectedFont(base,width)
  local scale=math.max(0.65,math.min(1.25,width/700))
  return math.max(base,math.floor(base*scale+0.5))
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
  -- A short saved reading height may be temporarily expanded to fit the
  -- toolbar. Pointer deltas apply to the saved reading preference, not to
  -- that temporary visible expansion, just like overlay-card drags.
  local baseHeight=saved and saved.windowHeight or before.sizeY
  resizeDelta(width-before.sizeX,height-baseHeight,drop)
end

local function displayed(line)
  return ((line.values.value or ''):gsub('^%[[^%]]+%] ','',1))..(line.format:find("name='original'",1,true) and (line.values.original or '') or '')
end
local function collect()
  for iteration=1,1000 do
    local before=mainForm.children.Page.values.value;click('ScrollTop')
    if before==mainForm.children.Page.values.value then break end
  end
  local result,previous,previousStart={},{},nil
  for iteration=1,1000 do
    assertReadingBounds()
    local current={}
    for index=1,32 do local line=mainForm.children['Line'..index];if line.visible then current[#current+1]=displayed(line) end end
    local start=tonumber((mainForm.children.Page.values.value or ''):match('(%d+)%s*/%s*%d+%s*$')) or 1
    -- Continuous scrolling can leave rows visible on adjacent viewports.
    -- Deduplicate that overlap by the rendered piece start index, while still
    -- collecting every CP936 byte exactly once across resized layouts.
    local overlap=previousStart and math.max(0,math.min(#previous,#current,previousStart+#previous-start)) or 0
    for index=overlap+1,#current do result[#result+1]=current[index] end
    local before=mainForm.children.Page.values.value;advanceViewport()
    previous,previousStart=current,start
    if before==mainForm.children.Page.values.value then return table.concat(result):gsub('\n','') end
  end
  error('resized pagination did not terminate')
end
local function fresh(width,height,realScale)
  saved={theme='native',displayVersion=5,showInput=true};store={};avatarSections={};logs={};reloads=0;CBReturnComposeMemory=nil
  converter={fullVirtualSizeX=width or 1920,fullVirtualSizeY=height or 1080,
    realSizeX=(width or 1920)*(realScale or 1),realSizeY=(height or 1080)*(realScale or 1)}
  CBReturnData={revision='resize_fixture',channelRevision=1,observedChannels={CHAT_TYPE_PARTY,CHAT_TYPE_RAID,CHAT_TYPE_ZONE,CHAT_TYPE_WHISPER,CHAT_TYPE_GUILD,CHAT_TYPE_SAY,CHAT_TYPE_CUSTOM_UNKNOWN,-23456},hiddenChannels={CHAT_TYPE_ZONE},capture=true,auto=false,rowOrder='oldest-first',rows={{id='a',who='',orig='',zh='68656C6C6F'}}}
  reload()
end

-- A taller saved reader can expose more history rows after a real corner drag.
do
  fresh(1920,1080,1);saved.windowWidth=700;saved.windowHeight=390
  local rows={};for index=1,80 do rows[index]={id='expanded-'..index,channel=77,who='',orig='',zh='6D657373616765'} end
  CBReturnData.rows=rows;reload()
  local shortCount=visibleReadingRows()
  resize(700,900);local expandedCount=visibleReadingRows()
  assert(shortCount<=12 and expandedCount>shortCount and expandedCount>12,'larger reader frame did not reveal additional history rows')
  assertReadingBounds();assertOnscreen('expanded reader history')
end

-- The reported 420x337/font22 reader keeps one row of direct navigation.
-- Every displaced action remains reachable through More, with no hidden click.
for _,action in ipairs({'ViewPlayers','ViewSystem','ViewNpc','ViewCombat','ReaderSearch','Settings','Clear','Compact'}) do
  fresh();saved.windowWidth=420;saved.windowHeight=337;saved.fontSize=22;reload()
  local w=mainForm.children
  approx(mainForm.placement.sizeX,420,'compact navigation width',0)
  approx(mainForm.placement.sizeY,337,'compact navigation height',0)
  assert(fontSize('Line1')==22,'420x337 reduced the configured reading font')
  local nav={'ViewAll','ReaderParty','ReaderGuild','ReaderWhisper'}
  for index,name in ipairs(nav) do
    assert(w[name]:IsVisibleEx(),'420x337 lost direct navigation: '..name)
    approx(w[name].placement.posY,w.ViewAll.placement.posY,'compact navigation left its single row',0)
    if index>1 then separate(name,nav[index-1]) end
  end
  for _,name in ipairs({'ViewPlayers','ViewSystem','ViewNpc','ViewCombat','ReaderAllChannels','ReaderSearch','Settings'}) do
    assert(not w[name]:IsVisibleEx(),'420x337 retained a displaced surface action: '..name)
  end
  assertHeaderBounds('420x337 reading')
  local direct=action=='Clear' or action=='Compact'
  if not direct then
  click('ReaderTools')
  for _,name in ipairs({'ViewAll','ViewPlayers','ViewSystem','ViewNpc','ViewCombat','ReaderSearch','Settings','Clear','Compact','ReaderChannels','ReaderLock','ReaderSession','ReaderHelp','ReaderClose'}) do
    assert(w[name]:IsVisibleEx(),'More lost a reachable compact action: '..name)
  end
  assertReadingCovered('420x337 More');assertVisibleButtons('420x337 More')
  else
    assert(w[action]:IsVisibleEx() and not w.ReaderClose:IsVisibleEx(),'direct action unavailable '..action)
  end
  local rowCount=#CBReturnData.rows
  click(action)
  if action=='ReaderSearch' then
    local input=w.ReaderInput;assert(input:IsVisibleEx(),'More search did not open its editor')
    input:SetText('unsubmitted compact query');input:SetFocus(true)
    deliverFeedSnapshot{rows=deep(CBReturnData.rows)}
    assert(mainForm.children.ReaderInput==input and input:IsVisibleEx() and input:GetText()=='unsubmitted compact query' and input.focus==true,'committed Feed changed the focused compact search')
    assertVisibleButtons('420x337 focused search');click('ReaderClose');assert(input.focus==false,'search close retained editor focus')
  elseif action=='Settings' then assertSettingsReadability('420x337 settings');click('Settings')
  elseif action=='Compact' then
    assert(w.Compact:IsVisibleEx() and not w.ReaderTools:IsVisibleEx(),'header collapse lost its visible restore action')
    click('Compact')
  elseif action=='Clear' then
    assert(#saved.clearedIds==rowCount,'header Clear did not clear the current view')
  else
    local expected={ViewPlayers='players',ViewSystem='system',ViewNpc='npc',ViewCombat='combat'}
    assert(saved.view==expected[action],'More category did not select its requested view: '..action)
  end
  assert(#CBReturnData.rows==rowCount,'compact menu action rewrote authoritative Feed rows')
  assertReadingBounds()
end
print('PASS: 420x337/font22 single-row direct navigation, all displaced More actions reachable without hidden clicks, full-cover cleanup, all visible button bounds/nonoverlap, committed-Feed search identity/text/focus and collapse restore')

-- Short cards retain physical text and pointer sizes instead of applying a
-- second scale to an already narrowed window. The theme picker must cover
-- the settings controls it replaces and retain a visible close action.
for _,height in ipairs({240,300}) do
  for _,realScale in ipairs({1,1.5,2}) do
    for _,custom in ipairs({false,true}) do
      fresh(480,height,realScale)
      if custom then resize(420,height) end
      local readingWidth=saved and saved.windowWidth
      local readingHeight=saved and saved.windowHeight
      click('Settings');assertSettingsReadability('short settings '..height)
      assert(mainForm.children.ReaderOpacity.visible,'short settings hid background opacity')
      for _,name in ipairs({'ShowInput','FontDown','FontUp','ProviderNext','Original','Nickname','Timestamp','Channel','ThemeSelect','Routine','Restore','Refresh'}) do
        assert(mainForm.children[name].visible,'short settings hid action '..name)
      end
      click('ThemeSelect');assert(mainForm.children.ThemeMenuPanel.visible,'short theme picker did not open')
      assertSettingsReadability('short theme picker '..height)
      for index=1,32 do assert(not mainForm.children['Line'..index].visible,'short theme picker leaked reading text') end
      click('ThemeSelect');assert(not mainForm.children.ThemeMenuPanel.visible,'short theme picker did not close')
      assertSettingsReadability('short settings restored '..height)
      assert(mainForm.children.ReaderOpacity.visible,'closing short theme picker did not restore opacity')
      click('Settings');assertOnscreen('short settings closed '..height)
      assert((saved and saved.windowWidth)==readingWidth and (saved and saved.windowHeight)==readingHeight,'short settings changed the reading-size preference')
    end
  end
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
for _,realScale in ipairs({1,1.5,2}) do
  fresh(1920,1080,realScale)
  local oldX,oldY=mainForm.placement.posX,mainForm.placement.posY
  resize(490,320,false)
  approx(mainForm.placement.sizeX,490,'scaled pointer width')
  approx(mainForm.placement.sizeY,320,'scaled pointer height')
  approx(mainForm.placement.posX,oldX,'corner resize moved left edge')
  approx(mainForm.placement.posY,oldY,'corner resize moved top edge')
  assert(fontSize('Line1')==expectedFont(22,490),'reader font did not scale during drag')
  assert(fontSize('Title')>=16,'header font became unreadable during resize')
  local action=mainForm.children.Compose
  assert(action.textAttributes and tonumber(action.textAttributes.fontsize)>=15,'header button text became unreadable during resize')
  assert(saved==nil or saved.windowWidth==nil,'resize persisted transient drag')
  assertReadingBounds()
  events.EVENT_DND_DROP_ATTEMPT{srcId=78}
  assert(mainForm.children.ResizeHandle.dropped,'resize drop not confirmed')
  approx(saved.windowWidth,490,'saved custom width');approx(saved.windowHeight,320,'saved custom height')
  local dropped=deep(mainForm.placement)
  reload();approx(mainForm.placement.sizeX,dropped.sizeX,'custom width not restored');approx(mainForm.placement.sizeY,dropped.sizeY,'custom height not restored')
  assert(fontSize('Line1')==expectedFont(22,490),'font scale not restored in fresh VM')
end

-- Compact mode is an independent short strip. It preserves expanded sizing,
-- stays readable at every saved width and keeps Alt-drag working at 1x/1.5x/2x.
for _,realScale in ipairs({1,1.5,2}) do
  for _,size in ipairs({{420,300},{700,400},{875,500}}) do
    fresh(1920,1080,realScale);resize(size[1],size[2])
    local expanded=deep(mainForm.placement)
    local storedWidth,storedHeight=saved.windowWidth,saved.windowHeight
    click('Compact')
    local compact=deep(mainForm.placement);local w=mainForm.children
    assert(compact.sizeX>=208 and compact.sizeX<=340 and compact.sizeY==40,'compact strip did not shrink independently of the reader: '..compact.sizeX..'x'..compact.sizeY)
    within('Title');within('Compact');within('DragHandle');separate('Title','Compact')
    assert(fontSize('Title')>=16 and w.Compact.placement.sizeY>=28,'compact controls became too small with the reading width')
    assert(saved.windowWidth==storedWidth and saved.windowHeight==storedHeight,'collapsing replaced the reading-size preference')
    assert(not w.ResizeHandle.visible and not w.ResizeGrip.visible,'compact strip retained its resize corner')
    for _,name in ipairs({'ReaderUnread','Page','ScrollTop','ScrollBottom','ScrollBar'}) do assert(not w[name]:IsVisibleEx(),'compact strip retained footer control: '..name) end
    local moveX,moveY=compact.posX+50,compact.posY+30
    events.EVENT_DND_PICK_ATTEMPT{srcId=77,kbFlags=KBF_ALT,posX=100,posY=120}
    events.EVENT_DND_DRAG_TO{srcId=77,posX=100+50*realScale,posY=120+30*realScale}
    events.EVENT_DND_DROP_ATTEMPT{srcId=77}
    approx(mainForm.placement.posX,moveX,'compact Alt-drag X');approx(mainForm.placement.posY,moveY,'compact Alt-drag Y')
    reload();approx(mainForm.placement.sizeX,compact.sizeX,'compact width after reload')
    approx(mainForm.placement.posX,moveX,'compact drag persistence')
    events.EVENT_DND_PICK_ATTEMPT{srcId=77,kbFlags=KBF_ALT,posX=100,posY=120}
    events.EVENT_DND_DRAG_TO{srcId=77,posX=100+10000*realScale,posY=120+10000*realScale}
    events.EVENT_DND_DROP_ATTEMPT{srcId=77}
    approx(mainForm.placement.posX,converter.fullVirtualSizeX-compact.sizeX,'compact right-edge clamp')
    assertOnscreen('compact drag edge')
    for index=2,15 do CBReturnData.rows[index]={id='compact-'..index,who='',orig='',zh='68656C6C6F'} end
    CBReturnData.serviceState='error';CBReturnData.serviceMessageGbk=__SERVICE_ERROR_HEX__;reload()
    assert(mainForm.placement.sizeX<=360,'compact service warning expanded to the full reader width: '..mainForm.placement.sizeX)
    within('Title');within('Compact');separate('Title','Compact')
    assert(mainForm.children.Title.format:find("color='0xFFFFD391'",1,true),'compact service rejection looks like a helper connection failure')
    CBReturnData.serviceState=nil;CBReturnData.serviceMessageGbk=nil
    click('Compact')
    approx(mainForm.placement.sizeX,expanded.sizeX,'expanded width after compact reload/drag')
    approx(mainForm.placement.sizeY,expanded.sizeY,'expanded height after compact reload/drag')
    assert(saved.windowWidth==storedWidth and saved.windowHeight==storedHeight,'compact reload/drag replaced the reading-size preference')
    assertReadingBounds();assertOnscreen('compact restore')
  end
end
-- A current helper echoes actual game heartbeats. No chat or full reader
-- repaint is needed, and a later copy of an echo is not a second sample.
do
  local oldClock=common.GetLocalDateTimeMs
  local base=1796083200000
  local now=base
  common.GetLocalDateTimeMs=function() return now end
  fresh(1920,1080,1)
  local publisher=string.rep('a',32)
  CBReturnData.publicationSession=publisher;CBReturnData.publicationSequence=1
  CBReturnData.rows={};CBReturnData.assistantConnected=true
  CBReturnData.publishedAtMs=base-28800000;CBReturnData.gamePublishedAtMs=base
  CBReturnData.gameClockConfirmed=true;CBReturnData.gameHeartbeatAtMs=base-750
  reload()
  local w=mainForm.children
  local function renders()
    local count=0
    for _,entry in ipairs(logs) do if entry:find('CBRETURN|RENDER|',1,true)==1 then count=count+1 end end
    return count
  end
  local function receipt(sent,at,extra)
    now=at
    local changes={publicationSession=publisher,publicationSequence=CBReturnData.publicationSequence+1,
      publishedAtMs=at-28800000,gamePublishedAtMs=at-25,gameHeartbeatAtMs=sent,
      gameClockConfirmed=true,assistantConnected=true,capture=true}
    for key,value in pairs(extra or {}) do changes[key]=value end
    deliverFeedSnapshot(changes)
  end
  assert(not w.BrandSubtitle.values.value:find('750 ms',1,true),'startup reused an earlier game VM heartbeat')
  local before=renders()
  receipt(base,base+350)
  assert(w.BrandSubtitle.values.value:find('350 ms',1,true),'empty chat never displayed the first heartbeat round trip')
  assert(renders()==before,'a heartbeat rebuilt the expanded reader')
  click('Compact');before=renders()
  assert(w.Title.values.value:find('350ms',1,true),'collapsing lost the real sample')
  receipt(base,base+3000)
  assert(w.Title.values.value:find('350ms',1,true),'duplicate heartbeat inflated the delay')
  now=nil;ticks(1)
  assert(w.Title.values.value:find('350ms',1,true),'one unavailable clock reading erased a still-fresh sample')
  now=base+5000;ticks(4)
  receipt(now,base+5730)
  assert(w.Title.values.value:find('730ms',1,true),'compact delay failed to update while idle')
  assert(renders()==before,'an idle echo repainted the whole compact reader')
  receipt(base+5000,base+5900,{rows={{id='missing-time',orig='',zh='41',capturedAtMs=0}}})
  assert(w.Title.values.value:find('730ms',1,true),'a row without a timestamp erased the live sample')
  now=base+10000;ticks(5)
  receipt(now,base+15750)
  assert(w.Title.values.value:find('5750ms',1,true),'a real delay over five seconds was dropped')
  now=base+10000;ticks(1);now=base+16000;ticks(1)
  assert(not w.Title.values.value:find('5750ms',1,true),'a clock rollback revived an old sample')
  now=base+17000;ticks(3);receipt(now,base+17500)
  assert(w.Title.values.value:find('500ms',1,true),'a clock rollback blocked the next valid probe')
  now=base+32000;ticks(16)
  assert(not w.Title.values.value:find('500ms',1,true),'expired helper retained a live-looking latency')
  receipt(base+10000,base+32500)
  assert(not w.Title.values.value:find('22500ms',1,true),'late replay created a stale measurement')
  publisher=string.rep('b',32)
  receipt(base+32000,base+33000)
  assert(not w.Title.values.value:find('1000ms',1,true),'replacement helper inherited an old probe')
  receipt(base+33000,base+33900)
  assert(w.Title.values.value:find('900ms',1,true),'helper replacement did not request and receive a fresh echo')
  receipt(0,base+34500,{capture=false,assistantConnected=false,gameClockConfirmed=false,gamePublishedAtMs=0})
  assert(not w.Title.values.value:find('900ms',1,true),'pause retained a previous live sample')
  receipt(0,base+35000,{assistantConnected=false,gameClockConfirmed=false,gamePublishedAtMs=0})
  receipt(base+35000,base+35500)
  assert(w.Title.values.value:find('500ms',1,true),'resume waited for a chat instead of the next live echo')
  click('Compact')
  assert(w.BrandSubtitle.values.value:find('500 ms',1,true),'expanded and compact delay disagree')
  local function fits(name,ms)
    local widget=w[name];local caption=widget.values.value;local box=widget.placement
    assert(widget.visible and caption:find(ms..' *ms'),name..' lost the measured value at width '..mainForm.placement.sizeX)
    local lines=0
    for line in caption:gmatch('[^\n]+') do
      lines=lines+1
      assert(textUnits(line)*fontSize(name)<=box.sizeX+1,name..' crops the delay at width '..mainForm.placement.sizeX)
    end
    assert(lines*fontSize(name)<=box.sizeY,name..' wraps outside its height')
    within(name)
  end
  for _,size in ipairs({{420,'obsidian'},{530,'gilded'},{480,'rail'},{420,'hud'}}) do
    saved.windowWidth=size[1];saved.windowHeight=470;saved.skin=size[2];CBReturnData.rows={}
    reload();w=mainForm.children
    receipt(now,now+5750);fits('BrandSubtitle',5750)
    click('ReaderTools');click('ReaderLock');click('ReaderClose')
    fits('BrandSubtitle',5750)
    assert(w.BrandSubtitle.values.value:find(__LOCKED__,1,true),'latency replaced the lock hint')
    click('ReaderTools');click('ReaderLock');click('ReaderClose')
    click('Compact');before=renders()
    now=now+5000;ticks(5);receipt(now,now+12345)
    fits('Title',12345);separate('Title','Compact')
    assert(renders()==before,'a longer latency sample triggered a full render')
    -- A committed message can arrive without a local preview. Count a split
    -- source only once, even if its translation is updated on a later tick.
    local arrivals={}
    for index=1,100 do
      local id='new-'..size[2]..index
      local source=id:gsub('.',function(c) return string.format('%02X',c:byte()) end)
      arrivals[index]={id=id,sourceId=source,channel=77,orig='',zh='41'}
    end
    arrivals[101]={id='split',sourceId=arrivals[1].sourceId,channel=77,orig='',zh='42'}
    receipt(now-12345,now+100,{serviceState='warning',serviceMessageGbk=__SERVICE_ERROR_HEX__,rows=arrivals})
    assert(w.Title.values.value:find(__NEW_MESSAGES__..'100',1,true),'compact warning lost its three-digit unread count')
    local translated=deep(arrivals);translated[1].zh='43';receipt(now-12445,now+100,{rows=translated})
    assert(w.Title.values.value:find(__NEW_MESSAGES__..'100',1,true),'translation recounted a published source')
    fits('Title',12345);separate('Title','Compact');click('Compact')
    CBReturnData.serviceState=nil;CBReturnData.serviceMessageGbk=nil
  end
  common.GetLocalDateTimeMs=oldClock
end
-- Legacy snapshots keep the latest valid delay sample through idle publications,
-- refreshes it for a new chat row, and hides it when the game clock is unknown.
do
  fresh(1920,1080,1)
  local base=1796083200000
  CBReturnData.publishedAtMs=base+1250
  CBReturnData.gameClockConfirmed=true;CBReturnData.gamePublishedAtMs=base+1250
  CBReturnData.rows={{id='compact-latency-1',who='',orig='',zh='68656C6C6F',capturedAtMs=base+1000}}
  reload()
  click('Compact')
  local w=mainForm.children
  assert(w.Title.values.value:find('250ms',1,true),'compact title omitted a confirmed latency estimate')
  within('Title');within('Compact');separate('Title','Compact')
  CBReturnData.gamePublishedAtMs=base+8000
  CBReturnData.publishedAtMs=base+8000;deliverFeedSnapshot{publishedAtMs=CBReturnData.publishedAtMs,gamePublishedAtMs=CBReturnData.gamePublishedAtMs}
  assert(w.Title.values.value:find('250ms',1,true),'idle helper publication discarded the latest valid estimate')
  CBReturnData.rows[2]={id='compact-latency-2',who='',orig='',zh='68656C6C6F',capturedAtMs=base+9000}
  CBReturnData.gamePublishedAtMs=base+9400
  CBReturnData.publishedAtMs=base+9400;deliverFeedSnapshot{rows=deep(CBReturnData.rows),publishedAtMs=CBReturnData.publishedAtMs,gamePublishedAtMs=CBReturnData.gamePublishedAtMs}
  assert(w.Title.values.value:find('400ms',1,true),'new chat row did not refresh the compact estimate: '..tostring(w.Title.values.value))
  CBReturnData.gameClockConfirmed=false;CBReturnData.gamePublishedAtMs=0
  CBReturnData.rows[2].capturedAtMs=0
  CBReturnData.publishedAtMs=base+9600;deliverFeedSnapshot{rows=deep(CBReturnData.rows),publishedAtMs=CBReturnData.publishedAtMs,gameClockConfirmed=false,gamePublishedAtMs=0}
  assert(w.Title.values.value:find('--ms',1,true) and not w.Title.values.value:find('400ms',1,true),'unconfirmed game clock retained a stale latency estimate: '..tostring(w.Title.values.value)..' / '..tostring(CBReturnData.gameClockConfirmed))
  within('Title');within('Compact');separate('Title','Compact')
end
-- One burst must not reflow on every pointer event. Drop commits the last
-- requested width even if the throttle suppressed its preview.
do
  fresh()
  local oldClock=common.GetLocalDateTimeMs
  local clock=1796083200000
  common.GetLocalDateTimeMs=function() return clock end
  pickResize(100,120)
  local width=mainForm.placement.sizeX
  local scale=converter.realSizeX/converter.fullVirtualSizeX
  events.EVENT_DND_DRAG_TO{srcId=78,posX=100-20*scale,posY=120}
  assert(mainForm.placement.sizeX==width-20,'first resize preview was delayed')
  clock=clock+50
  events.EVENT_DND_DRAG_TO{srcId=78,posX=100-60*scale,posY=120}
  assert(mainForm.placement.sizeX==width-20,'rapid resize reflowed twice')
  clock=clock+50
  events.EVENT_DND_DRAG_TO{srcId=78,posX=100-80*scale,posY=120}
  assert(mainForm.placement.sizeX==width-80,'resize preview did not resume after the throttle interval')
  clock=clock+50
  events.EVENT_DND_DRAG_TO{srcId=78,posX=100-100*scale,posY=120}
  assert(mainForm.placement.sizeX==width-80,'resize preview ran before the throttle interval')
  events.EVENT_DND_DROP_ATTEMPT{srcId=78}
  assert(mainForm.placement.sizeX==width-100 and saved.windowWidth==width-100,'throttled drop lost final size')
  common.GetLocalDateTimeMs=oldClock
end
fresh();resize(490,320)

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
CBReturnData.rows={{id='long',who='506C61796572',orig=__ORIGINAL_HEX__,zh=__CHINESE_HEX__}};deliverFeedSnapshot{rows=CBReturnData.rows}
for _,size in ipairs({{420,170},{490,240},{700,210},{875,360}}) do
  resize(size[1],size[2]);assertOnscreen('long-text bounds')
  assert(collect()=='Player: '..__CHINESE__..' ('..__ORIGINAL__..')','resize lost, duplicated or split CP936 text')
  assert(fontSize('Line1')==expectedFont(saved.fontSize,size[1]),'rendered text size differs from scaled base preset')
end
click('ScrollTop')
local historyPage=mainForm.children.Page.values.value
local historyLine=displayed(mainForm.children.Line1)
resize(490,180,false)
events.EVENT_DND_DRAG_CANCELLED()
assert(mainForm.children.Page.values.value==historyPage and displayed(mainForm.children.Line1)==historyLine,'cancel changed the historical page')

-- Above the readable toolbar minimum, custom size is stable as new messages
-- arrive and base chat fonts are changed. Tiny requested sizes are checked
-- separately by the minimum-bounds and long-text fixtures.
resize(490,320)
local custom=deep(mainForm.placement)
CBReturnData.rows={{id='short',who='',orig='',zh='73686F7274'}};reload();click('ReaderUnread')
assert(not mainForm.children.ScrollBottom:IsVisibleEx() and displayed(mainForm.children.Line1)=='short','single-row update retained overflow controls or lost its latest message')
approx(mainForm.placement.sizeY,custom.sizeY,'message update grew custom frame')
click('Settings');for _=1,4 do click('FontUp') end;click('Settings')
assert(saved.fontSize==30 and fontSize('Line1')==expectedFont(30,490),'base font preset ignored custom scale')
approx(mainForm.placement.sizeY,custom.sizeY,'font choice replaced player height')

-- Cards may temporarily grow the frame, then return to the custom reader.
for _,name in ipairs({'Settings','Compose'}) do
  click(name);assertOnscreen(name..' open');assertResizeAffordance()
  local w=mainForm.children
  if name=='Settings' then
    for _,item in ipairs({'ShowInput','SettingsTitle','SettingsHint','FontLabel','FontValue','DisplayLabel','ThemeLabel','SettingsFooter','FontDown','FontUp','Original','Nickname','Timestamp','Channel','ThemeSelect','ReaderOpacity','Restore','Refresh'}) do within(item,w.SettingsPanel.placement) end
    assert(w.ReaderOpacity.visible,'resized settings lost the background opacity control')
    assert(fontSize('SettingsTitle')>=18 and fontSize('SettingsHint')>=14 and fontSize('SettingsFooter')>=14,'resized settings text is too small')
    separate('FontDown','FontValue');separate('FontValue','FontUp');separate('Original','Nickname');separate('Timestamp','Channel')
    separate('ThemeSelect','Restore');separate('Restore','Refresh')
    for _,item in ipairs({'ShowInput','FontDown','FontValue','FontUp','Original','Nickname','Timestamp','Channel','ThemeSelect','Routine','Restore','Refresh','SettingsFooter'}) do separate('ReaderOpacity',item) end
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
  assertResizeAffordance();assertHeaderBounds('composer')
  local w=mainForm.children
  -- 1.6 keeps the reader above the composer whenever the viewport fits it.
  local card=w.ComposePanel.placement
  for _,item in ipairs({'ComposeTitle','ComposeInput','ComposeRu','ComposeEn','ComposeTranslate','ComposeCancel','ComposeState','ComposeFooter'}) do within(item,card) end
  assert(card.posY>=w.Status.placement.posY+w.Status.placement.sizeY,'bottom composer covers header')
  assert(card.posY+card.sizeY<=mainForm.placement.sizeY,'bottom composer leaves frame')
  approx(mainForm.placement.sizeY-card.posY-card.sizeY,6,'composer not bottom anchored',2)
  separate('ComposeInput','ComposeTranslate');separate('ComposeTranslate','ComposeCancel')
  separate('ComposeState','ComposeTranslate');separate('ComposeState','ComposeCancel');separate('ComposeState','ComposeFooter')
  assert(w.ComposeState.placement.posX==w.ComposeInput.placement.posX and w.ComposeState.placement.sizeX==w.ComposeInput.placement.sizeX,'service reason is not full width')
  assert(w.ComposeState.placement.posY>=w.ComposeTranslate.placement.posY+w.ComposeTranslate.placement.sizeY,'service reason overlaps action row')
  if w.Page.visible then
    assert(w.Page.placement.posY+w.Page.placement.sizeY<=card.posY,'reading footer enters bottom composer')
    for i=1,32 do local line=w['Line'..i];if line.visible then assert(line.placement.posY+line.placement.sizeY<=w.Page.placement.posY+1,'reading text enters paging/composer') end end
    for _,item in ipairs({'ScrollTop','ScrollBottom','ScrollBar'}) do local q=w[item];if q.visible then assert(q.placement.posY+q.placement.sizeY<=card.posY,'reader scrolling control enters composer') end end
  end
  if expected then
    local rendered=w.ComposeState.values.value
    assert(rendered:gsub('\n','')==expected,'service reason lost or changed across wrap: '..(rendered:gsub('.',function(c) return string.format('%02X',c:byte()) end)))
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
  if mainForm.children.ScrollTop:IsVisibleEx() then click('ScrollTop');composerBounds();advanceViewport();composerBounds()
  else
    assertReadingCovered('short composer before wheel')
    local geometry,owner=deep(mainForm.placement),mainForm
    reactions.reader_wheel_up();advanceViewport();composerBounds();assertReadingCovered('short composer after wheel')
    assert(mainForm==owner,'covered composer wheel replaced its native owner')
    for _,key in ipairs({'posX','posY','sizeX','sizeY'}) do approx(mainForm.placement[key],geometry[key],'covered composer wheel changed '..key,0) end
  end
  click('Compose');approx(mainForm.placement.sizeY,originalHeight,'bottom composer changed stored reader height');assert(saved.windowHeight==storedHeight,'temporary composer overwrote player frame preference')
  local id='00000000000000000000000000000001'
  store.LB_Allods_ChatBridgeCompose={open=true,language='ru',counter={0,0,0,1},lastId=id,pendingId=id,pendingGameEpoch=500000,pendingGamePlay=500000}
  mission={GetWorldTimeMs=function() return 1000000 end,GetPlayTimeMs=function() return 500000 end}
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
  if not w.ServiceAlert.visible and w.ReaderStatus.visible then
    assert(w.ReaderStatus.values.button_label==__SERVICE_HINT__,'compact failure lost its textual summary')
    within('ReaderStatus');click('ReaderStatus')
    assert(w.ReaderInput.visible and w.ReaderInput:GetText():find(expected,1,true),'one-click service detail lost its full CP936 reason')
    click('ReaderClose');return
  end
  assert(w.ServiceAlert.visible,'service alert disappeared')
  within('ServiceAlert')
  assert(w.ServiceAlert.values.value:gsub('\n','')==expected,'service reason changed across banner wrap')
  separate('ServiceAlert','Status');separate('ServiceAlert','Title')
  for i=1,32 do separate('ServiceAlert','Line'..i) end
  for _,name in ipairs({'SettingsPanel','ComposePanel','Page','ScrollTop','ScrollBottom','ScrollBar'}) do separate('ServiceAlert',name) end
  local card=w.SettingsPanel.placement
  for _,name in ipairs({'FontLabel','DisplayLabel','ThemeLabel','ThemeSelect','ReaderOpacity','Restore','Refresh'}) do within(name,card) end
  local lines=0;for line in (w.ServiceAlert.values.value..'\n'):gmatch('(.-)\n') do
    lines=lines+1;local at=1
    while at<=#line do local byte=line:byte(at);local size=byte>=129 and byte<=254 and 2 or 1;assert(at+size-1<=#line,'service banner splits CP936 character');at=at+size end
  end
  assert(w.ServiceAlert.placement.sizeY>=lines*fontSize('ServiceAlert'),'service banner clipped vertically')
end
for _,viewport in ipairs({{1920,1080},{600,320},{480,300}}) do
  fresh(viewport[1],viewport[2]);CBReturnData.serviceState='error';CBReturnData.serviceMessageGbk=__SERVICE_ERROR_HEX__
  reload();assertOnscreen('service reading banner');serviceBounds(__SERVICE_ERROR__)
  assert(mainForm.children.ServiceAlert.format:find("color='0xFFFFD391'",1,true),'quota/key service rejection looks like a helper connection failure')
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
-- A compact composer may fit this height; settings still exercise real growth.
-- Pointer dy always applies to the reader, even when the open card is taller.
local sawTemporaryCardGrowth=false
for _,name in ipairs({'Settings','Compose'}) do
  fresh();resize(560,320)
  local function assertOpenCard()
    assertOnscreen(name..' overlay resize')
    if name=='Settings' then assertSettingsReadability(name..' overlay resize') else composerBounds() end
    assert(mainForm.placement.sizeY>=320,name..' cropped the saved reader while opening its card')
    sawTemporaryCardGrowth=sawTemporaryCardGrowth or mainForm.placement.sizeY>320
    assert(saved.windowHeight==320,name..' persisted an open card height')
  end
  local input
  local function focusDraft()
    if name=='Compose' then
      input=mainForm.children.ComposeInput;input:SetText('unsubmitted resize draft');input:SetFocus(true);reactions.compose_changed()
    end
  end
  local function assertDraftFocus()
    if input then assert(mainForm.children.ComposeInput==input and input:IsVisibleEx() and input.focus==true and input:GetText()=='unsubmitted resize draft','overlay resize changed the focused native draft') end
  end
  click(name);assertOpenCard();focusDraft()
  resizeDelta(70,0);assertDraftFocus()
  approx(saved.windowWidth,630,name..' horizontal resize width')
  approx(saved.windowHeight,320,name..' horizontal resize saved temporary card height')
  click(name);approx(mainForm.placement.sizeX,630,name..' horizontal resize close width')
  approx(mainForm.placement.sizeY,320,name..' horizontal resize replaced reading height')
  click(name);assertOpenCard();focusDraft()
  resizeDelta(0,40);assertDraftFocus()
  approx(saved.windowWidth,630,name..' vertical resize changed width')
  approx(saved.windowHeight,360,name..' vertical delta was based on temporary card height')
  click(name);approx(mainForm.placement.sizeY,360,name..' vertical resize close height')
  reload();approx(mainForm.placement.sizeY,360,name..' overlay resize reading height did not persist')
end
assert(sawTemporaryCardGrowth,'overlay resize never exercised a card taller than the saved reader')

-- Appends during historical resize preserve the live message/part anchor.
-- Cancelling must restore the pre-drag reader as well as its old dimensions.
for _,realScale in ipairs({1,1.5,2}) do
  for _,finish in ipairs({'drop','cancel'}) do
    fresh(1920,1080,realScale)
    CBReturnData.rows={}
    local function hex(value) return (value:gsub('.',function(c) return string.format('%02X',c:byte()) end)) end
    for index=1,40 do
      CBReturnData.rows[index]={id='resize-history-'..index,who='',orig='',zh=hex(string.format('message-%02d ',index)..string.rep('anchored reader content ',3))}
    end
    CBReturnData.auto=true;CBReturnData.refreshSeconds=2;saved.windowWidth=700;saved.windowHeight=320;reload()
    click('ScrollTop');for index=1,32 do reactions.reader_wheel_down() end
    local owner,dataOwner=mainForm,CBReturnData
    local originalLine=displayed(mainForm.children.Line1)
    local originalGeometry,originalSaved=deep(mainForm.placement),deep(saved)
    resize(875,520,false)
    local resizedLine=displayed(mainForm.children.Line1);local resizedGeometry=deep(mainForm.placement)
    local snapshot=deep(CBReturnData.rows)
    snapshot[#snapshot+1]={id='resize-history-41',who='',orig='',zh=hex('newly published retained row')}
    local originalReload=common.StateReloadManagedAddon
    common.StateReloadManagedAddon=function(name) originalReload(name);deliverFeedSnapshot{rows=snapshot} end
    local polls=reloads;ticks(2)
    assert(reloads==polls+1 and CBReturnData.rows[#CBReturnData.rows].id=='resize-history-41','historical resize blocked its live Feed commit')
    assert(mainForm==owner and CBReturnData==dataOwner and displayed(mainForm.children.Line1)==resizedLine,'deferred append changed the active historical resize reader')
    -- A further pointer event may consume the pending live anchor before the
    -- eventual cancel. The pick-time anchor still governs cancellation.
    events.EVENT_DND_DRAG_TO{srcId=78,posX=100+(875-originalGeometry.sizeX)*converter.realSizeX/converter.fullVirtualSizeX,
      posY=120+(520-originalSaved.windowHeight)*converter.realSizeY/converter.fullVirtualSizeY}
    if finish=='cancel' then events.EVENT_DND_DRAG_CANCELLED() else events.EVENT_DND_DROP_ATTEMPT{srcId=78} end
    ticks(1)
    local expectedLine=finish=='cancel' and originalLine or resizedLine
    local expectedGeometry=finish=='cancel' and originalGeometry or resizedGeometry
    assert(displayed(mainForm.children.Line1)==expectedLine,'Feed append moved the historical reader anchor after resize '..finish)
    for _,key in ipairs({'posX','posY','sizeX','sizeY'}) do approx(mainForm.placement[key],expectedGeometry[key],'historical Feed resize '..finish..' '..key) end
    if finish=='cancel' then
      assert(saved.windowWidth==originalSaved.windowWidth and saved.windowHeight==originalSaved.windowHeight,'Feed append persisted cancelled history dimensions')
    else approx(saved.windowWidth,875,'historical Feed drop width');approx(saved.windowHeight,520,'historical Feed drop height') end
    assert(mainForm==owner and CBReturnData==dataOwner,'Feed resize completion replaced persistent historical owners')
    common.StateReloadManagedAddon=originalReload
  end
end
-- A cancelled resize from Latest keeps following new arrivals instead of
-- converting the pick-time last message into a historical ID anchor.
for _,realScale in ipairs({1,1.5,2}) do
  fresh(1920,1080,realScale)
  local function hex(value) return (value:gsub('.',function(c) return string.format('%02X',c:byte()) end)) end
  CBReturnData.rows={}
  for index=1,40 do CBReturnData.rows[index]={id='resize-latest-'..index,who='',orig='',zh=hex('latest-message-'..index)} end
  CBReturnData.auto=true;CBReturnData.refreshSeconds=2;saved.windowWidth=700;saved.windowHeight=320;reload();click('ScrollBottom')
  local owner,dataOwner=mainForm,CBReturnData;local geometry=deep(mainForm.placement)
  resize(875,520,false)
  local snapshot=deep(CBReturnData.rows);snapshot[#snapshot+1]={id='resize-latest-41',who='',orig='',zh=hex('new-message-after-latest-resize')}
  local originalReload=common.StateReloadManagedAddon
  common.StateReloadManagedAddon=function(name) originalReload(name);deliverFeedSnapshot{rows=snapshot} end
  local polls=reloads;ticks(2);assert(reloads==polls+1,'latest resize stopped independent Feed polling')
  events.EVENT_DND_DRAG_TO{srcId=78,posX=100+(875-geometry.sizeX)*converter.realSizeX/converter.fullVirtualSizeX,
    posY=120+200*converter.realSizeY/converter.fullVirtualSizeY}
  events.EVENT_DND_DRAG_CANCELLED();ticks(1)
  local newestVisible=false
  for index=1,32 do local line=mainForm.children['Line'..index];if line.visible and displayed(line):find('new-message-after-latest-resize',1,true) then newestVisible=true end end
  assert(newestVisible,'cancelled Latest resize stopped following newly published messages')
  local readerState=avatarSections[avatarKey] and avatarSections[avatarKey].LB_Allods_ChatBridgeReader
  assert(readerState and readerState.anchors['all:all'].latest,'cancelled Latest resize became a historical anchor')
  assert(saved.windowWidth==700 and saved.windowHeight==320,'Latest cancel persisted transient resize dimensions')
  assert(mainForm==owner and CBReturnData==dataOwner,'Latest cancel replaced persistent owners')
  for _,key in ipairs({'posX','posY','sizeX','sizeY'}) do approx(mainForm.placement[key],geometry[key],'latest Feed cancel '..key) end
  common.StateReloadManagedAddon=originalReload
end
fresh();resize(630,360)

-- Feed polling and snapshot/status commits continue during a corner drag.
-- Native drag ownership and visible geometry survive until an explicit drop.
CBReturnData.auto=true;CBReturnData.refreshSeconds=2;reload()
do
  local startPlacement=deep(mainForm.placement);local startHeight=saved.windowHeight or startPlacement.sizeY
  local owner,dataOwner,handle=mainForm,CBReturnData,mainForm.children.ResizeHandle
  local originalReload=common.StateReloadManagedAddon
  local snapshot=deep(CBReturnData.rows)
  snapshot[#snapshot+1]={id='resize-feed-message',who='',orig='',zh='666565642D647572696E672D726573697A65'}
  common.StateReloadManagedAddon=function(name) originalReload(name);deliverFeedSnapshot{rows=snapshot} end
  resize(560,200,false)
  local placement=deep(mainForm.placement);local previousReloads=reloads
  ticks(5)
  assert(reloads==previousReloads+2,'corner resize stopped independent Feed polling')
  assert(mainForm==owner and CBReturnData==dataOwner and mainForm.children.ResizeHandle==handle and handle.dndId==78,
    'Feed replaced the form, capture owner or native corner drag target')
  for _,key in ipairs({'posX','posY','sizeX','sizeY'}) do approx(mainForm.placement[key],placement[key],'Feed moved the active resize '..key) end
  assert(CBReturnData.rows[#CBReturnData.rows].id=='resize-feed-message','active resize blocked the newest snapshot commit')
  events.EVENT_DND_DRAG_TO{srcId=78,posX=100+(580-startPlacement.sizeX)*converter.realSizeX/converter.fullVirtualSizeX,
    posY=120+(220-startHeight)*converter.realSizeY/converter.fullVirtualSizeY}
  approx(mainForm.placement.sizeX,580,'Feed cancelled the continuing corner drag')
  events.EVENT_DND_DROP_ATTEMPT{srcId=78}
  approx(saved.windowWidth,580,'Feed lost the dropped corner width')
  approx(saved.windowHeight,220,'Feed lost the dropped reading height')
  ticks(2);assert(reloads==previousReloads+3,'independent Feed stopped after resize drop')
  assert(mainForm==owner and CBReturnData==dataOwner,'resize completion replaced persistent owners')
  local published=false
  for index=1,32 do
    local line=mainForm.children['Line'..index]
    if line.visible and displayed(line):find('feed-during-resize',1,true) then published=true end
  end
  assert(published,'drop did not paint the snapshot deferred during corner resize')
  common.StateReloadManagedAddon=originalReload
end
CBReturnData.auto=false

-- Smaller screens clamp saved custom sizes and cards without hidden controls.
for _,viewport in ipairs({{600,320,1},{600,320,2},{480,300,1}}) do
  converter={fullVirtualSizeX=viewport[1],fullVirtualSizeY=viewport[2],realSizeX=viewport[1]*viewport[3],realSizeY=viewport[2]*viewport[3]}
  reload();assertOnscreen('small viewport');assertReadingBounds()
  for _,name in ipairs({'Settings','Compose'}) do
    click(name);assertOnscreen('small '..name);assertResizeAffordance()
    local panel=mainForm.children[name=='Settings' and 'SettingsPanel' or 'ComposePanel'].placement
    local controls=name=='Settings' and {'ShowInput','FontDown','FontValue','FontUp','Original','Nickname','Timestamp','Channel','ThemeSelect','ReaderOpacity','Restore','Refresh'} or {'ComposeInput','ComposeRu','ComposeEn','ComposeTranslate','ComposeState','ComposeFooter'}
    for _,item in ipairs(controls) do within(item,panel) end
    if name=='Settings' then
      assert(mainForm.children.ReaderOpacity.visible,'small settings hid background opacity')
      for _,item in ipairs({'ShowInput','FontDown','FontValue','FontUp','Original','Nickname','Timestamp','Channel','ThemeSelect','Routine','Restore','Refresh','SettingsFooter'}) do separate('ReaderOpacity',item) end
      click('ThemeSelect');assertOnscreen('small theme dropdown')
      local menu=mainForm.children.ThemeMenuPanel
      assert(menu.visible,'small-screen theme dropdown did not open')
      within('ThemeMenuPanel')
      for _,theme in ipairs(resizeThemes) do
        assert(mainForm.children[theme[3]].visible,'small-screen theme choice hidden')
        within(theme[3],menu.placement)
      end
      for i=1,32 do assert(not mainForm.children['Line'..i].visible,'reading text overlaps small-screen dropdown') end
      click('ThemeSelect');assert(not menu.visible,'small-screen theme dropdown did not close')
    end
    click(name);assertOnscreen('small card close');assertResizeAffordance()
  end
end

-- Recompute the brand and all header controls after short modal/composer
-- fitting chooses a second scale. These cases previously cropped the title
-- below its minimum 16px font, despite the body and buttons fitting the card.
for _,viewport in ipairs({{420,240},{480,240},{600,300},{1920,240}}) do
  for _,realScale in ipairs({1,1.5,2}) do
    fresh(viewport[1],viewport[2],realScale)
    saved.windowWidth=420;saved.windowHeight=viewport[2]
    CBReturnData.rows={{id='header-card',channel=CHAT_TYPE_PARTY,who='416C696365',orig='68656C6C6F',zh='68656C6C6F',kind='player'}}
    reload();assertHeaderBounds('short initial header')
    for _,name in ipairs({'ReaderTools','ReaderSearch','ReaderRow1'}) do
      click(name);assertOnscreen('short '..name);assertHeaderBounds('short '..name)
      assert(mainForm.children.ReaderClose.visible,'short card lost its close action: '..name)
      for _,control in ipairs({'ReaderTitle','ReaderHint','ReaderInput','ReaderApply','ReaderClose','ReaderCopyOriginal','ReaderCopyTranslation','ReaderCopyBoth','ReaderCopyName','ReaderPeer','ReaderFriend','ReaderIgnore','ReaderInvite','ReaderChannels','ReaderLock','ReaderSession'}) do
        within(control)
      end
      click('ReaderClose');assertHeaderBounds('short card close')
    end
    click('Compose');assertOnscreen('short composer');composerBounds();assertHeaderBounds('short composer header')
    click('Compose');assertHeaderBounds('short composer close')
  end
end
print('PASS: final-scale short-card header/title/version/brand/status bounds, readable fonts and action caption fit in 420x240/480x240/600x300/1920x240 dialog and composer views at 1x/1.5x/2x')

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
assert(saved.showInput==false and not mainForm.children.ComposeInput.visible,'restore did not return to monitor mode')
assert(saved.clearedIds[1]=='preserved' and saved.remoteRevision==123,'restore discarded clear markers/remote revision')
approx(mainForm.placement.sizeX,700,'default width after restore');assert(fontSize('Line1')==22,'default font after restore')

-- The explicit daily option has twice the footer width of each utility
-- action, retaining readable full captions on narrow and short cards.
for _,viewport in ipairs({{480,1080,1},{600,1080,1},{480,300,1},{600,320,2}}) do
  fresh(viewport[1],viewport[2],viewport[3]);click('Settings');click('Routine')
  local w=mainForm.children
  assert(saved.showRoutine and saved.showCombat==nil and not w.Combat,'daily preference or removed combat option mismatch')
  local actions={'Routine','Restore','Refresh'}
  local expectedWidth=w.Restore.placement.sizeX
  for index,name in ipairs(actions) do
    local item=w[name];within(name,w.SettingsPanel.placement)
    assert(item.visible,'narrow bottom settings action is hidden: '..name)
    approx(item.placement.sizeX,name=='Routine' and (expectedWidth*2+w.Refresh.placement.posX-w.Restore.placement.posX-expectedWidth) or expectedWidth,'bottom settings widths differ: '..name,1)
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
    if name=='Routine' then assert(caption=='[+] '..__ROUTINE_CAPTION__,'daily option lost its explicit selected caption') end
  end
  assertOnscreen('narrow weighted settings footer');assertResizeAffordance()
end

-- Paired endpoint arrows and the top new-message action stay independently
-- reachable at the largest font in narrow and normal windows.
for _,realScale in ipairs({1,1.5,2}) do
  for _,size in ipairs({{420,170},{700,390}}) do
    fresh(1920,1080,realScale);resize(size[1],size[2])
    saved.fontSize=30;saved.showOriginal=false;saved.showNickname=false;saved.showChannel=false
    local rows={};for index=1,80 do rows[index]={id='footer-'..index,channel=77,who='',orig='',zh='6D657373616765'} end
    avatarSections={};CBReturnData.rows=rows;reload()
    assert(mainForm.children.ScrollTop.visible and mainForm.children.ScrollBottom.visible,'largest-font footer regression has no paired scroll arrows')
    click('ScrollTop');rows[#rows+1]={id='footer-unread',sourceId='666F6F7465722D756E72656164',channel=77,who='',orig='',zh='6E6577'};reload()
    assert(mainForm.children.ReaderUnread:IsVisibleEx() and mainForm.children.ReaderUnread.values.button_label==__NEW_MESSAGES__..'1','narrow/normal header lost its exact unread count')
    assert(mainForm.children.ReaderUnread.textAttributes.color=='0xFFFFD166','header unread count lost attention color')
    assert(fontSize('Line1')==expectedFont(30,size[1]),'footer regression did not use largest reading font')
    assertReadingBounds();assertOnscreen('largest-font footer')
    reload();assertReadingBounds()
    click('Compose');assertReadingBounds();click('Compose');assertReadingBounds()
    click('Settings')
    for _,name in ipairs({'ReaderUnread','Page','ScrollTop','ScrollBottom','ScrollBar'}) do assert(not mainForm.children[name]:IsVisibleEx(),'settings retained a navigation control: '..name) end
    click('Settings');assertReadingBounds()
    click('ReaderUnread');assert(mainForm.children.ReaderUnread:IsVisibleEx() and mainForm.children.ReaderUnread.values.button_label==__NEW_MESSAGES__..'0','top latest navigation did not clear visible unread or hid the zero-count button');assertReadingBounds()
  end
end

-- At the smallest reading height a wrapped sender can occupy the entire
-- page. A new-message jump must reach the first body, not just the prefix.
do
  local function hex(value) return (value:gsub('.',function(c) return string.format('%02X',c:byte()) end)) end
  fresh(1920,1080,1);resize(420,170)
  saved.fontSize=30;saved.showOriginal=false;saved.showNickname=true;saved.showChannel=true
  local rows={};for i=1,40 do rows[i]={id='prefix-'..i,channel=77,who='',orig='',zh=hex('history')} end
  CBReturnData.rows=rows;CBReturnData.rowOrder='oldest-first';avatarSections={};reload();click('ScrollTop')
  rows[41]={id='new-long',sourceId=hex('new-long'),channel=77,who=hex(string.rep('PlayerName',5)),orig='',zh=hex('BODY')}
  rows[42]={id='new-next',sourceId=hex('new-next'),channel=77,who='',orig='',zh=hex('NEXT')}
  reload();click('ReaderUnread')
  local visible=''
  for i=1,32 do local line=mainForm.children['Line'..i];if line:IsVisibleEx() then visible=visible..displayed(line) end end
  assert(visible:find('BODY',1,true) and not visible:find('NEXT',1,true),'narrow unread jump only showed a wrapped prefix or skipped the first body: '..visible)
  assert(mainForm.children.ReaderUnread.values.button_label==__NEW_MESSAGES__..'1','narrow unread jump acknowledged an offscreen body')
  assertReadingBounds()
end

-- Count width is reserved for all three digits, so a larger published
-- backlog cannot relayout the header or push adjacent actions out of bounds.
for _,realScale in ipairs({1,1.5,2}) do
  for _,width in ipairs({420,700,875}) do
    fresh(1920,1080,realScale);resize(width,500)
    saved.showOriginal=false;saved.showNickname=false;saved.showChannel=false
    CBReturnData.rows={{id='badge-start',sourceId='62616467652D7374617274',channel=77,who='',orig='',zh='7374617274'}}
    CBReturnData.rowOrder='oldest-first';avatarSections={};reload();click('ReaderUnread')
    assert(not mainForm.children.ScrollTop:IsVisibleEx(),'single-row badge fixture unexpectedly overflowed')
    local reserved=deep(mainForm.children.ReaderUnread.placement)
    -- Collapse so appended rows do not become read merely by refreshing.
    click('Compact')
    for index=1,128 do
      local id='unread-count-'..index
      local source=(id:gsub('.',function(c) return string.format('%02X',c:byte()) end))
      CBReturnData.rows[#CBReturnData.rows+1]={id=id,sourceId=source,channel=77,who='',orig='',zh=source}
    end
    reload()
    -- Restore an explicit old anchor so expansion does not acknowledge the
    -- newest rows before their top-button count and geometry can be checked.
    local reader=avatarSections[avatarKey].LB_Allods_ChatBridgeReader
    reader.anchors['all:all']={latest=false,id='badge-start',part=1}
    saved.compact=false;reload()
    reader=avatarSections[avatarKey].LB_Allods_ChatBridgeReader
    local action=mainForm.children.ReaderUnread
    local caption=action.values.button_label or ''
    local count=tonumber(caption:sub(#__NEW_MESSAGES__+1))
    assert(count and count>=100 and count<=128,'three-digit unread geometry fixture was not exercised')
    assert(action.visible and action.textAttributes.color=='0xFFFFD166','three-digit top badge is hidden or lacks attention color')
    assertHeaderBounds('three-digit unread width='..width..' scale='..realScale)
    assert(action.placement.sizeX==reserved.sizeX,'three-digit unread count resized its button')
    local unreadIds={};for _,entry in ipairs(reader.unread or {}) do unreadIds[entry.id]=true end
    local expectedUnread=nil
    for _,row in ipairs(CBReturnData.rows) do if unreadIds[row.id] then expectedUnread=row.id;break end end
    click('ReaderUnread')
    local anchor=avatarSections[avatarKey].LB_Allods_ChatBridgeReader.anchors['all:all']
    assert(expectedUnread and mainForm.children.Line1.visible and displayed(mainForm.children.Line1):find(expectedUnread,1,true) and anchor and anchor.id==expectedUnread and anchor.latest==false,
      'three-digit unread action did not open at the earliest unread message: line='..tostring(displayed(mainForm.children.Line1))..' anchor='..tostring(anchor and anchor.id)..' latest='..tostring(anchor and anchor.latest))
  end
end


-- The reported guild advert showed its first row and final two characters,
-- with the middle row absent in a narrow window. String concatenation alone
-- cannot catch that: each displayed TextView must own exactly one physical
-- line, and every CP936 byte must remain reachable through pagination.
do
  local screenshot=__SCREENSHOT_TEXT__
  local prefix=__SCREENSHOT_PREFIX__
  local function hex(value)
    return (value:gsub('.',function(character) return string.format('%02X',character:byte()) end))
  end
  local function physicalLine(line,context)
    assert(line.resourceType=='WidgetTextView',context..': body is not a native TextView')
    local rendered={}
    for key in (line.format or ''):gmatch("<r name='([^']+)' parsing='no'/>") do
      local value=line.values[key] or ''
      assert(type(value)=='string',context..': unexpected nonliteral body value')
      assert(not value:find('[\r\n]'),context..': a body TextView still depends on an internal replacement newline')
      local at=1
      while at<=#value do
        local lead=value:byte(at)
        if lead>=129 and lead<=254 then
          local trail=value:byte(at+1)
          assert(trail and trail>=64 and trail<=254 and trail~=127,context..': a row splits a CP936 character')
          at=at+2
        else
          assert(lead<128,context..': invalid CP936 body byte');at=at+1
        end
      end
      rendered[#rendered+1]=value
    end
    local style=line:GetTextStyle()
    assert(style.wrapText==false and style.ellipsis==false,context..': native wrapping or ellipsis can hide manual lines')
    local font=tonumber((line.format or ''):match("fontsize='([%d.]+)'"))
    local lineStep=font*converter.fullVirtualSizeY/converter.realSizeY
    assert(line.placement.sizeY+1>=lineStep,context..': body height clips the visible physical line')
    return table.concat(rendered)
  end
  local function collectScreenshot(context)
    local reachedTop=false
    for iteration=1,1000 do
      local before=mainForm.children.Page.values.value;click('ScrollTop')
      if before==mainForm.children.Page.values.value then reachedTop=true;break end
    end
    assert(reachedTop,context..': pagination never reached the first row')
    local pieces,total,pages,sawRule={},nil,0,false
    for iteration=1,1000 do
      assertReadingBounds();assertOnscreen(context)
      local w=mainForm.children
      local start,reportedTotal=(w.Page.values.value or ''):match('(%d+)%s*/%s*(%d+)')
      start,reportedTotal=tonumber(start) or 1,tonumber(reportedTotal)
      if total then assert(reportedTotal==total,context..': piece count changed while paging') end
      total=reportedTotal or total
      local count,previous=0,nil
      for index=1,32 do
        local line=w['Line'..index]
        if line.visible then
          local value=physicalLine(line,context..' row '..index)
          assert(value~='',context..': pagination contains a blank body row')
          local position=start+count
          if pieces[position] then assert(pieces[position]==value,context..': overlapping pages changed body text')
          else pieces[position]=value end
          if previous then
            assert(line.placement.posY>=previous.posY+previous.sizeY-1,context..': sibling body rows overlap')
          end
          previous=line.placement;count=count+1
          if w['MessageRule'..index] and w['MessageRule'..index].visible then sawRule=true end
        end
      end
      assert(count>0,context..': screenshot fixture has no visible body')
      total=total or count
      assert(start>=1 and start+count-1<=total,context..': visible rows leave the page range')
      pages=pages+1
      advanceViewport()
      local nextStart=tonumber((w.Page.values.value or ''):match('(%d+)%s*/%s*%d+')) or 1
      if nextStart==start then
        assert(start+count-1==total,context..': pagination stopped before the final body row')
        local restored={}
        for position=1,total do
          assert(pieces[position],context..': middle body row is unreachable: '..position)
          restored[#restored+1]=pieces[position]
        end
        return table.concat(restored),total,pages,sawRule
      end
      assert(nextStart>start,context..': newer navigation moved backwards')
    end
    error(context..': screenshot pagination did not terminate')
  end
  local function assertCollapsed(context)
    local w=mainForm.children
    for index=1,32 do
      for _,prefix in ipairs({'Line','ReaderRow','MessageRule'}) do
        local item=w[prefix..index]
        assert(item and not item:IsVisibleEx(),context..': collapsed strip retained '..prefix..index)
      end
    end
    for _,name in ipairs({'BrandGlyph','BrandSubtitle','ActiveViewTab','ActiveChannelTab',
      'ViewAll','ViewPlayers','ViewSystem','ViewNpc','ViewCombat',
      'ReaderAllChannels','ReaderParty','ReaderGuild','ReaderWhisper','ReaderSearch','ReaderTools',
      'Status','Status2','Status3','Status4','Status5','Status6','Status7','Status8',
      'Compose','Clear','Settings','ReaderUnread','ServiceAlert','Page','ScrollTop','ScrollBottom','ScrollBar','ResizeHandle','ResizeGrip'}) do
      assert(w[name] and not w[name]:IsVisibleEx(),context..': collapsed strip retained '..name)
    end
    for _,theme in ipairs(resizeThemes) do
      for _,suffix in ipairs({'BrandPanel','FilterPanel','SettingsPanel','ComposePanel','ResizePanel'}) do
        local item=w[theme[2]..suffix]
        assert(item and not item:IsVisibleEx(),context..': collapsed strip retained '..theme[2]..suffix)
      end
    end
    assert(w.Title:IsVisibleEx() and w.Compact:IsVisibleEx(),context..': collapse hid its restore control')
  end
  local sawWidthReflow=false
  for _,realScale in ipairs({0.75,1,1.5,2}) do
    for _,baseFont in ipairs({14,22,30}) do
      local counts={}
      for _,width in ipairs({420,700,1100}) do
        local context='screenshot width='..width..' font='..baseFont..' pixel/virtual='..realScale
        fresh(1920,1080,realScale)
        saved.fontSize=baseFont;saved.theme='graphite';saved.showOriginal=false
        saved.showNickname=true;saved.showChannel=true;saved.showTimestamp=false
        saved.windowWidth=width;saved.windowHeight=360
        local expected={};CBReturnData.rows={}
        for index=1,16 do
          local message=screenshot..(index==1 and '' or (' #'..index))
          CBReturnData.rows[index]={id='screenshot-'..index,channel=CHAT_TYPE_WORLD,nativeStyle='players_world',
            who=__SCREENSHOT_NICK_HEX__,orig='',zh=hex(message)}
          expected[#expected+1]=prefix..message
        end
        reload()
        assert(fontSize('Line1')==expectedFont(baseFont,width),context..': wrong chat font')
        local w=mainForm.children
        if w.ReaderStatus:IsVisibleEx() then
          assertHeaderBounds(context..' direct header')
          click('ReaderStatus');assert(w.ReaderInput:IsVisibleEx() and w.ReaderInput:GetText():find('v'..__ADDON_VERSION__,1,true),context..': status detail lost its version');click('ReaderClose')
        else
          assert(w.Clear:IsVisibleEx(),context..': clear action is missing from the header')
          assert(w.Title:IsVisibleEx() and w.Title.values.value:find('v'..__ADDON_VERSION__,1,true),context..': title lost its visible version')
        end
        local restored,total,pages,sawRule=collectScreenshot(context)
        assert(restored==table.concat(expected),context..': screenshot text or Russian nickname lost, duplicated or reordered')
        assert(pages>1 and sawRule,context..': fixture did not exercise multiple pages and message decorations')
        counts[width]=total
        click('Compact');assertCollapsed(context)
        ticks(3);assertCollapsed(context..' after timer')
        reload();assertCollapsed(context..' after reload')
        click('Compact')
        local after=collectScreenshot(context..' after restore')
        assert(after==table.concat(expected),context..': restoring the reader changed screenshot text')
      end
      -- Reading fonts scale with the frame, so discrete line counts can
      -- legitimately match. The matrix must still exercise an actual reflow.
      assert(counts[420]>=counts[700] and counts[700]>=counts[1100],
        'widening the reader added physical lines to the screenshot message')
      sawWidthReflow=sawWidthReflow or counts[420]>counts[1100]
    end
  end
  assert(sawWidthReflow,'screenshot matrix never exercised a width-dependent line break')
end
print('PASS: screenshot guild advert and Russian nickname at font14/22/30, width420/700/1100 and pixel/virtual0.75/1/1.5/2; one physical line per native TextView, exact CP936 pagination, row heights/nonoverlap, reachable clear/version and compact decoration cleanup across timer/reload/restore')

print('PASS: free corner resize, independent DND IDs, 1x/1.5x/2x coordinates, live scaled fonts/frame, drop persistence/fresh VM, largest-font narrow/normal paired arrows and top unread action and separate page footer bounds with a clear corner gap, cancel rollback, min/max and small-screen bounds, lossless CP936 pagination, stable custom height, scaled font presets and composer, seven synchronized theme backdrops/corner targets, theme switches during drag and small-screen cards, unsupported/colliding DND hiding, persistent bottom compose errors, safe service banners in all modes, temporary cards with horizontal/vertical reading-height preservation, independent Feed commits with native drag/geometry preservation, converter cancellation, removed width shortcut/default recovery and UI-only saved fields')
'''


def main():
    chinese = '中文俄语测试' * 40 + 'TRANSLATION_TAIL'
    original = 'Исходное сообщение ' * 12 + 'ORIGINAL_TAIL'
    screenshot = '阿诺尔隆多公会正在招募任何级别的活跃玩家。有些里程碑可以获得的经验增加+20%。 我们需要黑海人员。'
    screenshot_nickname = 'Катастрофа'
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
            '__ROUTINE_CAPTION__': fixture.lua_bytes('综合显示日常'.encode('gbk')),
            '__CURRENT_MYMEMORY__': fixture.lua_bytes('当前翻译：MyMemory'.encode('gbk')),
            '__CHINESE__': fixture.lua_bytes(chinese.encode('gbk')),
            '__ORIGINAL__': fixture.lua_bytes(original.encode('gbk')),
            '__CHINESE_HEX__': fixture.literal(chinese.encode('gbk').hex().upper()),
            '__ORIGINAL_HEX__': fixture.literal(original.encode('gbk').hex().upper()),
            '__SCREENSHOT_TEXT__': fixture.lua_bytes(screenshot.encode('gbk')),
            '__SCREENSHOT_PREFIX__': fixture.lua_bytes(('[世界] ' + screenshot_nickname + ': ').encode('gbk')),
            '__SCREENSHOT_NICK_HEX__': fixture.literal(screenshot_nickname.encode('gbk').hex().upper()),
            '__NEW_MESSAGES__': fixture.lua_bytes('新消息：'.encode('gbk')),
            '__LOCKED__': fixture.lua_bytes('已锁定'.encode('gbk')),
            '__ADDON_VERSION__': fixture.literal(build_package.VERSION),
            '__SERVICE_HINT__': fixture.lua_bytes('服务提醒'.encode('gbk')),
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
