"""Exercise the real display Lua and generated resources without touching a game."""
from pathlib import Path
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import build_package

HERE = Path(__file__).resolve().parent
import test_support as fixture


def widget_expression(path):
    """Use the shared native hierarchy and load button labels from resources."""
    return fixture.widget_expression(path, load_labels=True)


HARNESS = r'''
local logs,reactions,events={}, {}, {}
-- Deliberately nonstandard values: channels must resolve from live symbols,
-- never from guessed numeric constants in a former client version.
CHAT_TYPE_PARTY=3021;CHAT_TYPE_RAID=3027;CHAT_TYPE_ZONE=3043
CHAT_TYPE_WHISPER=3059;CHAT_TYPE_GUILD=3071
CHAT_TYPE_SAY=3081;CHAT_TYPE_PSIONIC=3083;CHAT_TYPE_YELL_ZONE=3085
CHAT_TYPE_WORLD=3087;CHAT_TYPE_CROSS_WORLD=3089;CHAT_TYPE_GUILD_OFFICER=3091
CHAT_TYPE_EMOTE=3093;CHAT_TYPE_NOTICE=3095
CHAT_TYPE_CUSTOM_UNKNOWN=3099
KBF_ALT=2
-- Legacy rendering scenarios explicitly exercise the optional dock.
local saved,saveFails={theme='native',displayVersion=5,showInput=true},false
local globalConfigs,globalReads,globalWrites,avatarDisplays,avatarSections={},{},{},{},{}
local avatarKey='fixture-avatar'
local avatarReadFails,avatarWriteFalse=false,false
local function switchAvatar(key)
  avatarDisplays[avatarKey]=saved;avatarKey=key;saved=avatarDisplays[avatarKey]
end
local reloads=0
ADDON_STATE_LOADED=701;ADDON_STATE_NOT_LOADED=703;ADDON_STATE_NOT_INITED=709
local converter={fullVirtualSizeX=1920,fullVirtualSizeY=1080,realSizeX=3840,realSizeY=2160}
''' + fixture.WIDGET_HARNESS + r'''
common={
  LogInfo=function(_,value) logs[#logs+1]=value end,
  RegisterReactionHandler=function(fn,name) reactions[name]=fn end,
  RegisterEventHandler=function(fn,name) events[name]=fn end,
  GetPosConverterParams=function() return converter end,
  GetAddonSysName=function() return 'UserAddon/LB_Allods_ChatBridge' end,
  GetAddonInfo=function(name)
    assert(name=='UserAddon/LB_Allods_ChatBridgeFeed','refresh inspected the persistent display addon')
    return {managed=true,state=ADDON_STATE_LOADED}
  end,
  StateReloadManagedAddon=function(name)
    assert(name=='UserAddon/LB_Allods_ChatBridgeFeed','refresh would destroy the persistent display addon')
    reloads=reloads+1
  end,
}
-- Feed events update the existing VM; they never execute Bridge.lua again.
local feedSequence=0
local function deliverFeedSnapshot(fields)
  feedSequence=feedSequence+1
  local meta={};for key,value in pairs(CBReturnData) do if key~='rows' then meta[key]=value end end
  meta.revision='fixture-feed-'..feedSequence
  local rows=CBReturnData.rows or {}
  for key,value in pairs(fields or {}) do if key=='rows' then rows=value else meta[key]=value end end
  local revision=meta.revision;local count=#rows;local parts=math.ceil(count/16)
  local function deliver(phase,extra)
    local event={protocol=1,source='UserAddon/LB_Allods_ChatBridgeFeed',target='UserAddon/LB_Allods_ChatBridge',revision=revision,phase=phase,
      publicationSession=meta.publicationSession,publicationSequence=meta.publicationSequence}
    for key,value in pairs(extra) do event[key]=value end
    assert(type(events.SCRIPT_LB_CHATBRIDGE_DATA)=='function','persistent feed receiver is unavailable')
    events.SCRIPT_LB_CHATBRIDGE_DATA(event)
  end
  deliver('begin',{meta=meta,rowCount=count,parts=parts})
  for first=1,count,16 do
    local batch={};for index=first,math.min(first+15,count) do batch[#batch+1]=rows[index] end
    deliver('rows',{first=first,rows=batch})
  end
  deliver('commit',{rowCount=count,parts=parts})
  assert(CBReturnData.revision==revision,'complete feed transaction was not consumed')
end
advEvent={RegisterEventHandler=function(_,fn,name) events[name]=fn end}
userMods={
  ToWString=function(value) return value end,
  FromWString=function(value) return value end,
  GetGlobalConfigSection=function(name)
    globalReads[name]=(globalReads[name] or 0)+1
    return globalConfigs[name] and copy(globalConfigs[name]) or nil
  end,
  SetGlobalConfigSection=function(name,value)
    globalWrites[name]=(globalWrites[name] or 0)+1
    assert(name~='LB_Allods_ChatBridgeDisplay' and name~='ChatBridgeReturnDisplay','display save downgraded to global configuration')
    globalConfigs[name]=copy(value)
  end,
  GetAvatarConfigSection=function(name)
    if avatarReadFails then error('fixture avatar read failure') end
    if name=='LB_Allods_ChatBridgeDisplay' then return saved and copy(saved) or nil end
    local value=(avatarSections[avatarKey] or {})[name];return value and copy(value) or nil
  end,
  SetAvatarConfigSection=function(name,value)
    if name=='LB_Allods_ChatBridgeDisplay' then
      if saveFails then error('fixture save failure') end
      if avatarWriteFalse then return false end
      saved=copy(value)
    else
      avatarSections[avatarKey]=avatarSections[avatarKey] or {}
      avatarSections[avatarKey][name]=copy(value)
    end
  end,
}
mainForm=__FORM__
-- Exercise the actual native slider for page-sized traversal after removing
-- the old paging buttons. This is a reader input, never a synthetic button.
local function scrollPage(direction)
  local widgets=mainForm.children
  local slider=widgets.ScrollBar:GetChildUnchecked('__Slider')
  local first=tonumber((widgets.Page.values.value or ''):match('(%d+)%s*/%s*%d+%s*$')) or 1
  local count=0;for index=1,32 do if widgets['Line'..index].visible then count=count+1 end end
  slider:SetPos(math.max(0,math.min(slider.stepsCount,first-1+direction*math.max(1,count))))
  reactions.reader_scroll_changed{widget=slider}
end
CBReturnData={revision='fixture',channelRevision=1,observedChannels={CHAT_TYPE_PARTY,CHAT_TYPE_RAID,CHAT_TYPE_ZONE,CHAT_TYPE_WHISPER,CHAT_TYPE_GUILD,CHAT_TYPE_SAY,CHAT_TYPE_CUSTOM_UNKNOWN,-23456},hiddenChannels={CHAT_TYPE_ZONE},rows={{channel=77,who='506C61796572',orig=__ORIGINAL_HEX__,zh=__CHINESE_HEX__}}}
assert(loadfile(__BRIDGE__))()
local function click(name)
  local widgets=mainForm.children
  local settingActions={ShowInput=true,FontDown=true,FontUp=true,ProviderNext=true,Original=true,Nickname=true,Timestamp=true,Channel=true,ThemeSelect=true,Restore=true,Refresh=true,Routine=true}
  if settingActions[name] and not widgets[name].visible then click('Settings');assert(widgets[name].visible,'settings lost action '..name) end
  local menuActions={Settings=true,Clear=true,Compact=true,ReaderSearch=true,ViewPlayers=true,ViewSystem=true,ViewNpc=true,ViewCombat=true}
  if menuActions[name] and not widgets[name].visible then
    local closingSettings=name=='Settings' and widgets.FontDown.visible
    assert(widgets.ReaderTools.visible,'action has no More entry: '..name)
    reactions.button_click{widget=widgets.ReaderTools}
    assert(widgets[name].visible,'More did not reveal action: '..name)
    if closingSettings then reactions.button_click{widget=widgets.ReaderClose};assert(not widgets.FontDown.visible,'More did not close settings');return end
  end
  reactions.button_click{widget=widgets[name]}
end
local function filterLogs()
  local result={};for _,value in ipairs(logs) do if value:find('CBRETURN|FILTER2|',1,true) then result[#result+1]=value end end
  return result
end
local w=mainForm.children
local function bodyValue(line)
  return (line.values.value or ''):gsub('^%[[^%]]+%] ','',1)
end
local function assertSelected(names,selected,marker)
  marker=marker or __SELECTED__
  for _,name in ipairs(names) do
    local text=w[name].values.button_label or ''
    if name:match('^View') and marker==__SELECTED__ then
      local accent=(w.Title.format or ''):match("color='([^']+)'")
      assert(not text:find(marker,1,true),'flat category retained a selection prefix: '..name)
      assert(w[name].variant==w.Compose.variant+7,'category did not use its flat theme variant: '..name)
      assert((w[name].textAttributes.color==accent)==(name==selected),'flat category selection color differs: '..name)
      if name==selected and w[name].visible then
        local p,q=w[name].placement,w.ActiveViewTab.placement
        assert(w.ActiveViewTab.visible and q.posX>=p.posX and q.posX+q.sizeX<=p.posX+p.sizeX
          and q.posY>=p.posY and q.posY+q.sizeY<=p.posY+p.sizeY+1,'selected category underline is outside its tab')
      end
    else
      assert((text:sub(1,#marker)==marker)==(name==selected),'selected marker differs: '..name)
      assert(not text:sub(#marker+1):find(marker,1,true),'selected marker repeated: '..name)
    end
  end
end
assert(w.Compose.variantResets and w.Settings.variantResets,'button fixtures did not apply static variant labels')
local function assertHeader()
  local tight=w.ReaderStatus.visible
  assert(tight or w.Title.values.value==__TITLE__,'display title lost the localized name or packaged version')
  local previous=tight and {} or {w.Title}
  local names=tight and {'ReaderStatus','ReaderUnread','Compose','BrandSubtitle','Clear','ReaderTools','Compact'} or {'ReaderUnread','Clear','Compose','Settings','Compact'}
  for _,name in ipairs(names) do
    local item=w[name];local p=item.placement
    assert(item.visible and p.posY+p.sizeY<=w.ViewAll.placement.posY,'header action is not above the category tabs: '..name)
    assert(p.posX>=0 and p.posY>=0 and p.posX+p.sizeX<=mainForm.placement.sizeX+1,'header action escapes the frame: '..name)
    for _,other in ipairs(previous) do
      local q=other.placement
      assert(p.posX+p.sizeX<=q.posX or q.posX+q.sizeX<=p.posX or p.posY+p.sizeY<=q.posY or q.posY+q.sizeY<=p.posY,'header controls overlap: '..name..'/'..other.name)
    end
    previous[#previous+1]=item
  end
end
local function statusBottom()
  local bottom=0
  for index=1,8 do
    local item=w[index==1 and 'Status' or ('Status'..index)]
    if item.visible then bottom=math.max(bottom,item.placement.posY+item.placement.sizeY) end
  end
  return bottom
end
assertHeader()
assert(w.Line1.format:find("fontsize='22'",1,true),'default readable font missing')
assert(not w.Line1.wrap and not w.Line1.ellipsis,'native auto-wrap or ellipsis can hide explicitly composed message lines')
assert(logs[1]=='CBRETURN|CHANNEL_COLORS|13','runtime color availability diagnostic missing or incorrect')
local longFixtureRows=CBReturnData.rows
CBReturnData.rows={{id='compact-default',who='',orig='',zh='74657874'}}
assert(loadfile(__BRIDGE__))()
assert(mainForm.placement.sizeX==700 and mainForm.placement.sizeY<360,'default short-chat window not compact')
assert(not w.Previous and not w.Next,'deleted paging buttons remain in the reader hierarchy')
assert(not w.ScrollTop.visible and not w.ScrollBottom.visible and not w.ScrollBar.visible,'scroll controls should stay hidden while all chat history fits')
assert(not w.UnreadNotice,'removed unread footer is still a generated child')
assert(w.ReaderUnread:IsVisibleEx() and w.ReaderUnread.values.button_label==__UNREAD_PREFIX__..'0','zero unread count lost the persistent header shortcut')
CBReturnData.rows=longFixtureRows;assert(loadfile(__BRIDGE__))()
for _,name in ipairs({'FontDown','FontUp','ProviderNext','Original','Nickname','Timestamp','Channel','ThemeSelect','ThemeNative','ThemeWarm','ThemeIce','ThemeForest','ThemeViolet','ThemeWine','ThemeGraphite','Restore','Refresh'}) do
  assert(not w[name].visible,'setting button leaked onto reading surface: '..name)
end
local function displayed(line)
  local value=bodyValue(line)..(line.format:find("name='original'",1,true) and (line.values.original or '') or '')
  assert(not line.wrap and not line.ellipsis,'visible message line relies on native wrapping or ellipsis')
  assert(not value:find('\n',1,true),'one TextView contains multiple physical message lines')
  return value
end
local function collectLines()
  local reopenSettings=w.FontDown:IsVisibleEx()
  if reopenSettings then click('Settings') end
  click('ScrollTop')
  local result,previous,previousStart={},{},nil
  for iteration=1,200 do
    local current={}
    for i=1,32 do local line=w['Line'..i];if line.visible then current[#current+1]=displayed(line) end end
    local start=tonumber((w.Page.values.value or ''):match('(%d+)%s*/%s*%d+%s*$')) or 1
    local overlap=previousStart and math.max(0,math.min(#previous,#current,previousStart+#previous-start)) or 0
    for i=overlap+1,#current do if current[i]~=__UNREAD_DIVIDER__ then result[#result+1]=current[i] end end
    local before=w.Page.values.value
    scrollPage(1)
    previous,previousStart=current,start
    if before==w.Page.values.value then
      if reopenSettings then click('Settings') end
      return result
    end
  end
  error('pagination did not terminate')
end
local function collect() return table.concat(collectLines()):gsub('\n','') end
assert(collect()=='Player: '..__CHINESE__..' ('..__ORIGINAL__..')','inline translation/original lost, duplicated or split at a CP936 byte')
assert(w.Line1.format:find("<span color=",1,true) and w.Line1.format:find("parsing='no'",1,true),'safe inline valued-text formatting missing')
assert(w.Clear.visible and w.Compact.visible and w.ReaderTools.visible,'main header lost direct actions')
assert(w.BrandSubtitle.visible and #w.BrandSubtitle.values.value>0,'missing drag reminder')
assert(w.Clear.variant==w.Compose.variant+7 and w.Compact.variant==w.Clear.variant,'secondary controls lost flat skins')
click('ReaderTools');assert(w.Clear.visible and w.Settings.visible and w.ReaderChannels.visible,'More lost Clear/settings/custom channels');click('ReaderClose')
assertHeader()
assert(not w.SettingsPanel.visible and not w.FontLabel.visible,'settings card or labels leaked into reading mode')
local collapsed=copy(mainForm.placement)
local collapsedLine=copy(w.Line1.placement)
click('Settings');assert(w.FontDown.visible and w.FontUp.visible and w.SettingsTitle.visible and w.SettingsPanel.visible,'settings did not expand')
assert(w.SettingsTitle.visible and not w.ReaderClose.visible,'settings view lost its title or kept the More modal')
assertSelected({'Original'},'Original');assertSelected({'Nickname'},'Nickname')
assert(w.FontValue.values.value=='22','font value does not show the current size')
assertSelected({'Timestamp'},nil);assertSelected({'Channel'},'Channel')
local themeButtons={'ThemeNative','ThemeWarm','ThemeIce','ThemeForest','ThemeViolet','ThemeWine','ThemeGraphite'}
assert(w.ThemeSelect.visible,'single theme dropdown selector missing')
for _,name in ipairs(themeButtons) do assert(not w[name].visible,'closed dropdown leaked option '..name) end
assert(not w.ThemeMenuPanel.visible,'closed theme dropdown leaked its backdrop')
assert(w.SettingsFooter.values.value:find(__SAVED_LABEL__,1,true),'save hint garbled')
local card=w.SettingsPanel.placement
local cardNames={'ShowInput','SettingsTitle','SettingsHint','FontLabel','FontValue','DisplayLabel','ThemeLabel','SettingsFooter','FontDown','FontUp','ProviderNext','Original','Nickname','Timestamp','Channel','ThemeSelect','Restore','Refresh'}
for _,name in ipairs(cardNames) do
  local p=w[name].placement
  assert(p.posX>=card.posX and p.posY>=card.posY and p.posX+p.sizeX<=card.posX+card.sizeX and p.posY+p.sizeY<=card.posY+card.sizeY,'setting escapes its card: '..name)
end
assert(card.posY>w.DragHandle.placement.posY+w.DragHandle.placement.sizeY,'settings backdrop covers drag handle')
assert(w.Line1.placement.posY>=card.posY+card.sizeY,'reading overlaps settings backdrop')
assert(w.ProviderNext.visible and w.ProviderNext.placement.posY>=w.FontUp.placement.posY+w.FontUp.placement.sizeY and w.DisplayLabel.placement.posY>=w.ProviderNext.placement.posY+w.ProviderNext.placement.sizeY and w.Original.placement.posY>=w.ProviderNext.placement.posY+w.ProviderNext.placement.sizeY and w.Nickname.placement.posY==w.Original.placement.posY and w.Timestamp.placement.posY>=w.Original.placement.posY+w.Original.placement.sizeY and w.Channel.placement.posY==w.Timestamp.placement.posY and w.ThemeSelect.placement.posY>=w.Timestamp.placement.posY+w.Timestamp.placement.sizeY,'settings card is not grouped into font, display and theme rows')
assert(w.ProviderNext.values.button_label:find(__CURRENT_MYMEMORY__,1,true),'provider control does not identify the current translation service')
for _,name in ipairs({'DensityLabel','DensitySpacious','DensityCompact','ChannelLabel','ChannelPage','Channel1','Channel2','Channel3','Channel4','Channel5','Channel6','ChannelPrev','ChannelNext','Width','ChannelAll','ChannelPlayers','ChannelNpc'}) do
  assert(not w[name],'removed setting is still generated: '..name)
end
click('ThemeSelect')
assert(w.ThemeMenuPanel.visible,'theme dropdown did not expand')
assert(not w.ShowInput.visible,'input visibility control leaked through theme dropdown')
assertSelected(themeButtons,'ThemeNative')
for _,name in ipairs(themeButtons) do
  assert(w[name].visible,'expanded dropdown is missing option '..name)
  local p,m=w[name].placement,w.ThemeMenuPanel.placement
  assert(p.posX>=m.posX and p.posY>=m.posY and p.posX+p.sizeX<=m.posX+m.sizeX and p.posY+p.sizeY<=m.posY+m.sizeY,'theme option escapes dropdown '..name)
end
for i=1,32 do assert(not w['Line'..i].visible,'reader text shows through theme dropdown') end
assert(not w.Page.visible and not w.ReaderUnread.visible and not w.ScrollTop.visible and not w.ScrollBottom.visible,'reader navigation shows through theme dropdown')
click('ThemeSelect');assert(not w.ThemeMenuPanel.visible,'theme selector did not close its dropdown')
assert(not w.Line1.visible and w.SettingsTitle.visible,'closing theme menu did not restore the settings card')
local function selectTheme(name)
  assert(not w[name].visible,'theme options should start collapsed')
  click('ThemeSelect');assert(w[name].visible,'theme option not selectable')
  click(name)
  for _,option in ipairs(themeButtons) do assert(not w[option].visible,'selected theme did not close dropdown') end
  -- Inspect the actual reading colors after the full settings card closes.
  click('Settings');click('ScrollTop');click('Settings')
end
CBReturnData.revision='acknowledged';CBReturnData.channelRevision=3;CBReturnData.hiddenChannels={3027}
assert(loadfile(__BRIDGE__))()
assert(#filterLogs()==0,'removed channel controls still emit filtering commands')
if w.SettingsPanel.visible then click('Settings') end
assert(not w.SettingsPanel.visible and w.Line1.placement.posY==collapsedLine.posY,'closing settings failed to restore reading layout')
assert(w.Settings.values.button_label:sub(1,4)~=__EXPANDED__,'closed settings retained expanded marker')
click('Settings')
local fixtureOs=rawget(_G,'os')
local fixtureGlobalMeta=getmetatable(_G)
saved=saved or {}
saved.showTimestamp=true
setmetatable(_G,{__index=function(t,key)
  if key=='os' then error('strict global: os') end
  local index=fixtureGlobalMeta and fixtureGlobalMeta.__index
  if type(index)=='function' then return index(t,key) elseif type(index)=='table' then return index[key] end
end})
rawset(_G,'os',nil)
loadfile(__BRIDGE__)()
assert(not w.Line1.values.value:match('^%[%d%d:%d%d%] '),'timestamp should gracefully omit when os is unavailable')
setmetatable(_G,fixtureGlobalMeta)
rawset(_G,'os',fixtureOs)
saved.showTimestamp=false
loadfile(__BRIDGE__)()
CBReturnData.rows[1].capturedAtMs=1760000000000;deliverFeedSnapshot{rows=CBReturnData.rows}
click('Timestamp');click('Settings');click('ScrollTop');assert(saved.showTimestamp==true and w.Line1.values.value:match('^%[%d%d:%d%d%] %[#77%] '),'timestamp toggle or formatted prefix failed');click('Settings')
click('Channel');click('Settings');click('ScrollTop');assert(saved.showChannel==false and w.Line1.visible and not w.Line1.values.value:find('[#77]',1,true),'channel prefix did not hide independently');click('Settings')
click('Channel');click('Timestamp');assert(saved.showChannel==true and saved.showTimestamp==false,'display toggles did not restore their defaults')
click('Settings');click('FontUp');assert(saved.fontSize==24,'font increase failed');assert(w.FontValue.values.value=='24','font value did not update')
for _=1,20 do click('FontUp') end
assert(saved.fontSize==30 and w.FontValue.values.value=='30','font upper bound failed');click('FontUp');assert(saved.fontSize==30,'font exceeded upper bound')
click('Settings');assert(w.Line1.visible and w.Line1.format:find("fontsize='30'",1,true));click('Settings')
click('Original');assert(saved.showOriginal==false,'translation-only toggle failed');assertSelected({'Original'},nil)
assert(collect()=='Player: '..__CHINESE__,'translation-only pagination damaged text')
click('Original');assert(saved.showOriginal==true,'inline original toggle failed');assertSelected({'Original'},'Original')
assert(collect()=='Player: '..__CHINESE__..' ('..__ORIGINAL__..')','full inline original/translation pagination damaged text')
click('Nickname');assert(saved.showNickname==false and collect()==__CHINESE__..' ('..__ORIGINAL__..')','nickname visibility choice failed');assertSelected({'Nickname'},nil)
click('Settings');click('ScrollTop')
assert(w.Line1.visible and w.Line1.values.value:find('[#77] ',1,true),'hiding player nickname also hid originating channel');click('Settings')
click('Nickname');assert(saved.showNickname==true and collect()=='Player: '..__CHINESE__..' ('..__ORIGINAL__..')','nickname visibility did not restore');assertSelected({'Nickname'},'Nickname')
for _=1,4 do click('FontDown') end
assert(saved.fontSize==22 and w.FontValue.values.value=='22')
for _=1,20 do click('FontDown') end
assert(saved.fontSize==14 and w.FontValue.values.value=='14','font lower bound failed');click('FontDown');assert(saved.fontSize==14)
for _=1,4 do click('FontUp') end
CBReturnData.rows[1].channel=CHAT_TYPE_PARTY
-- Each theme swaps real backdrops and the zero-based local button skin, not
-- just a header color. Reloading must preserve all seven player choices.
local themes={
 {'native','','ThemeNative','0xFFE6D3A0',0},
 {'warm','Warm','ThemeWarm','0xFFFFC766',1},
 {'ice','Ice','ThemeIce','0xFF7DBDFF',2},
 {'forest','Forest','ThemeForest','0xFF85DCB4',3},
 {'violet','Violet','ThemeViolet','0xFFD0ADF2',4},
 {'wine','Wine','ThemeWine','0xFFDEADBF',5},
 {'graphite','Graphite','ThemeGraphite','0xFF8BC6FF',6},
}
local function assertTheme(selected,settingsVisible)
  assert(saved.theme==selected[1],'theme selection not saved: '..selected[1])
  assert(w.Title.format:find("color='"..selected[4].."'",1,true),'theme UI accent not applied: '..selected[1])
  for _,theme in ipairs(themes) do
    for _,suffix in ipairs({'ReaderPanel','SettingsPanel','ComposePanel','ComposeInputPanel'}) do
      local panel=w[theme[2]..suffix]
      assert(panel,'theme backdrop missing: '..theme[2]..suffix)
      local visible=theme==selected and (suffix=='ReaderPanel' or (suffix=='SettingsPanel' and settingsVisible) or (not settingsVisible and (suffix=='ComposePanel' or suffix=='ComposeInputPanel')))
      assert(panel.visible==visible,'theme backdrop visibility differs: '..theme[2]..suffix)
    end
    assert(not w[theme[3]].visible,'collapsed theme choice visibility differs: '..theme[3])
    assert(w[theme[3]].variant==selected[5],'theme choice did not adopt selected skin: '..theme[3])
  end
  for _,name in ipairs({'Clear','Compact'}) do
    assert(w[name].variant==selected[5]+7,'secondary action did not follow palette: '..name)
  end
  assert(w.ReaderStatus.variant==6 and w.ReaderUnread.variant==6,'badges need a dark background in every theme')
  for _,name in ipairs({'ShowInput','Compose','Settings','FontDown','FontUp','ProviderNext','Original','Nickname','Timestamp','Channel','ThemeSelect','Restore','Refresh'}) do
    assert(w[name].variant==selected[5],'button retained previous theme skin: '..name)
  end
  if settingsVisible then assert(w.ThemeSelect.visible,'theme selector disappeared') end
end
for _,theme in ipairs(themes) do
  selectTheme(theme[3]);assertTheme(theme,true)
  assert(loadfile(__BRIDGE__))();assertTheme(theme,false)
  click('Settings');assertTheme(theme,true)
end
selectTheme('ThemeWarm');assert(saved.theme=='warm' and w.Line1.format:find("header color='0xFF327DE1'",1,true) and w.Title.format:find("color='0xFFFFC766'",1,true) and w.Line1.classValues.channel_style=='LogColorBlue','warm theme recolored native party chat')
selectTheme('ThemeIce');assert(saved.theme=='ice' and w.Line1.format:find("header color='0xFF327DE1'",1,true) and w.Title.format:find("color='0xFF7DBDFF'",1,true) and w.Line1.classValues.channel_style=='LogColorBlue','ice theme recolored native party chat')
selectTheme('ThemeNative');assert(saved.theme=='native' and w.Line1.classValues.channel_style=='LogColorBlue' and w.Title.format:find("color='0xFFE6D3A0'",1,true) and w.Line1.format:find("color='0xFFAAA79F'",1,true),'native channel colors were not restored')
assert(loadfile(__BRIDGE__))();assert(saved.theme=='native' and saved.showNickname,'player appearance choices did not persist on reload');click('Settings')
for key in pairs(saved) do
  assert(key=='fontSize' or key=='showOriginal' or key=='showNickname' or key=='showTimestamp' or key=='showChannel' or key=='showInput' or key=='theme' or key=='skin' or key=='displayVersion' or key=='partX' or key=='partY' or key=='remoteRevision' or key=='inlineVersion' or key=='clearedIds' or key=='windowWidth' or key=='windowHeight' or key=='view' or key=='viewVersion' or key=='showRoutine' or key=='compact' or key=='provider' or key=='providerCycleCursor' or key=='providerRequested' or key=='providerRequestRevision' or key=='providerRequestStartedAtMs' or key=='providerNotice' or key=='providerNoticeContext','unexpected private setting')
end
-- All four player-switchable skins (obsidian / gilded / hud / rail) cycle from
-- Settings, persist across reload, apply their own surfaces/layouts, and clean
-- up cleanly in compact mode.
assert(w.SkinSelect.visible,'skin selector missing from settings')
click('Settings')
local obsidianLineX,obsidianLineY=w.Line1.placement.posX,w.Line1.placement.posY
local tightActive=w.ReaderStatus.visible
assert(saved.skin=='obsidian' and (not tightActive or w.SkinObsidianBar.visible) and not w.SkinGildedPanel.visible and not w.SkinHudPanel.visible and not w.SkinRailBar.visible,'obsidian skin default state mismatch')
click('Settings');click('SkinSelect');assert(saved.skin=='gilded','skin did not cycle to gilded')
assert(w.SkinGildedCard.visible,'gilded skin did not style settings card')
assert(loadfile(__BRIDGE__))();assert(saved.skin=='gilded' and w.SkinGildedPanel.visible and (not tightActive or w.SkinGildedBar.visible) and not w.SkinHudPanel.visible and not w.SkinRailBar.visible,'gilded skin did not persist or render its frame')
click('Compose');assert(w.SkinGildedComposeCard.visible,'gilded skin did not style compose card');click('Compose')
click('Settings');click('SkinSelect');assert(saved.skin=='hud','skin did not cycle to hud')
assert(w.SkinHudCard.visible,'hud skin did not style settings card')
assert(loadfile(__BRIDGE__))();assert(saved.skin=='hud' and w.SkinHudPanel.visible and not w.SkinGildedPanel.visible,'hud skin did not persist or render its surface')
if tightActive then
  assert(w.Line1.placement.posY<obsidianLineY and w.ViewAll.placement.posY==w.ReaderStatus.placement.posY and not w.FilterPanel.visible and w.DragHandle.visible and w.DragHandle.placement.posY<w.ViewAll.placement.posY,'hud skin did not merge header/channels with dedicated top drag bar')
end
click('Settings');click('SkinSelect');assert(saved.skin=='rail','skin did not cycle to rail')
assert(loadfile(__BRIDGE__))();assert(saved.skin=='rail' and not w.SkinGildedPanel.visible and not w.SkinHudPanel.visible,'rail skin did not persist')
if tightActive then
  assert(w.SkinRailBar.visible and w.SkinDividerV.visible and w.Line1.placement.posX>obsidianLineX and w.ActiveChannelTab.placement.sizeY>w.ActiveChannelTab.placement.sizeX,'rail skin did not render vertical left channel bar')
end
click('Compact')
for _,name in ipairs({'SkinSelect','SkinGildedPanel','SkinHudPanel','SkinObsidianBar','SkinGildedBar','SkinRailBar','SkinDividerH','SkinDividerV'}) do
  assert(not w[name].visible,'compact mode leaked skin widget: '..name)
end
click('Compact')
click('Settings');click('SkinSelect');assert(saved.skin=='obsidian','skin did not cycle back to obsidian')
-- Mixed reading uses one immutable chronological source list. The default
-- comprehensive view retains conversations/important notices without loot/XP
-- or combat spam; dedicated views still expose all matching rows.
-- Upgrading a saved combat opt-in must remove it, not silently retain a
-- preference that could later leak combat back into the comprehensive view.
saved.showOriginal=true;saved.view='all';saved.showRoutine=false;saved.showCombat=true;saved.viewVersion=1
CBReturnData.rowOrder='oldest-first';CBReturnData.rows={
 {id='mix-player',channel=999,who='',orig='414141',zh='414141'},
 {id='mix-npc',channel=-10003,who='',orig='424242',zh='424242'},
 {id='mix-warning',channel=-10112,who='',orig='5741524E',zh='5741524E'},
 {id='mix-routine',channel=-10101,who='',orig='4441494C59',zh='4441494C59'},
 {id='mix-item',channel=-10102,who='',orig='4C4F4F54',zh='4C4F4F54'},
 {id='mix-npc-private',channel=-10005,who='',orig='434343',zh='434343'},
 {id='mix-friend',channel=-10103,who='',orig='465249454E44',zh='465249454E44'},
 {id='mix-combat',channel=-10200,who='',orig='484954',zh='484954'},
 {id='mix-astral',channel=-10201,who='',orig='53544152',zh='53544152'},
 {id='mix-unknown',channel=-23456,who='',orig='554E4B4E4F574E',zh='554E4B4E4F574E'},
 {id='mix-npc-shout',channel=-10006,who='',orig='53484F5554',zh='53484F5554'},
 {id='mix-error',channel=-10113,who='',orig='4552524F52',zh='4552524F52'},
}
assert(loadfile(__BRIDGE__))()
local defaultMixed='AAABBBWARNCCCFRIENDUNKNOWNSHOUTERROR'
assert(collect()==defaultMixed,'default mixed view dropped important messages or included routine/combat spam')
assert(saved.showCombat==nil,'removed combat preference survived an upgrade from an enabled old save')
assert(not w.Combat and not w.ReaderAll,'removed duplicate comprehensive/channel controls are still generated')
assert(w.ReaderRow1.visible,'message action target is unavailable')
click('ReaderRow1')
assert(not w.ReaderPeer.visible,'anonymous message offered a person-message action')
click('ReaderClose')
local viewButtons={'ViewAll','ViewPlayers','ViewSystem','ViewNpc','ViewCombat'}
assert(saved.view=='all' and w.ViewAll.visible,'combined tab lost comprehensive selection')
for i,name in ipairs({'ViewAll','ReaderParty','ReaderGuild','ReaderWhisper'}) do
  local p=w[name].placement
  assert(w[name].visible and p.posY>=statusBottom(),'reading filter overlaps a status row: '..name)
  if i>1 then local q=w[({'ViewAll','ReaderParty','ReaderGuild','ReaderWhisper'})[i-1]].placement;assert(p.posX>=q.posX+q.sizeX,'reading filters overlap') end
  assert(p.posY+p.sizeY<=w.Line1.placement.posY,'reading filter overlaps messages')
end
click('ReaderTools')
for _,name in ipairs(viewButtons) do assert(w[name].visible,'More lost category '..name) end
click('ReaderClose')
click('ViewSystem');local systemRendered=collect();assert(saved.view=='system' and systemRendered=='WARNDAILYLOOTFRIENDERROR','system view did not expose routine categories chronologically: '..systemRendered)
assert(saved.view=='system','system category selection was not saved')
assert(w.Line1.classValues.channel_style=='LogColorOrange','warning lost its native orange classification')
local foundError=false;for i=1,32 do local line=w['Line'..i];if line.visible and bodyValue(line)=='ERROR' then foundError=true;assert(line.classValues.channel_style=='LogColorRed','error lost its native red classification') end end;assert(foundError,'error body is unavailable')
click('ViewNpc');assert(collect()=='BBBCCCSHOUT','NPC say/private/shout was not preserved or echoed as its own original')
click('ViewCombat');assert(collect()=='HITSTAR','combat and astral records are unavailable in their dedicated view')
click('ViewPlayers');assert(collect()=='AAAUNKNOWN','unknown signed player channel was misclassified')
assert(w.Line1.values.value:find('[#999] ',1,true),'unknown player channel label is missing')
assert(#CBReturnData.rows==12 and CBReturnData.rows[4].zh=='4441494C59' and CBReturnData.rows[9].zh=='53544152','view switching altered source history')
click('ViewAll');click('Settings')
for _,name in ipairs(viewButtons) do assert(not w[name].visible,'reading filter leaked over the settings card') end
assert(w.Routine.visible,'comprehensive routine switch missing')
assert(w.Routine.values.button_label==__ROUTINE_LABEL__,'routine switch does not explain which view it changes')
click('Routine');assert(saved.showRoutine and saved.showCombat==nil,'routine switch recreated the removed combat preference')
assert(w.Routine.values.button_label==__SELECTED__..__ROUTINE_LABEL__,'selected routine switch changed its explanatory caption')
click('Settings');assert(collect()=='AAABBBWARNDAILYLOOTCCCFRIENDUNKNOWNSHOUTERROR','routine opt-in did not extend the comprehensive view')
assert(loadfile(__BRIDGE__))();assert(saved.view=='all' and saved.showRoutine and saved.showCombat==nil,'routine choice was not persisted without the removed combat preference')
assert(collect()=='AAABBBWARNDAILYLOOTCCCFRIENDUNKNOWNSHOUTERROR','reloading routine opt-in leaked combat into the comprehensive view')
-- Clear only affects the selected view; category changes recover other rows.
click('ViewCombat');click('Clear');assert(collect()==__WAITING__,'dedicated combat clear did not remove its matching rows')
click('ViewPlayers');assert(collect()=='AAAUNKNOWN','clearing a category cleared another category')
assert(#CBReturnData.rows==12,'category clear rewrote incoming history')
saved.clearedIds={}
-- Old NPC story rows retain their identity after the separate shout channel
-- was introduced; both still belong to the NPC reading view.
local mixedRows=CBReturnData.rows
CBReturnData.rows={
 {id='legacy-npc-story',channel=-10004,who='',orig='53544F5259',zh='53544F5259'},
 {id='native-npc-shout',channel=-10006,who='',orig='53484F5554',zh='53484F5554'},
}
assert(loadfile(__BRIDGE__))();click('ViewNpc')
assert(collect()=='STORYSHOUT','legacy NPC story or new shout channel was misclassified')
assert(w.Line1.values.value:find('['..string.char(78,80,67,190,231,199,233)..'] ',1,true),'legacy NPC story was relabeled as shouting')
assert(w.Line2.values.value:find('['..string.char(78,80,67,186,244,186,176)..'] ',1,true),'new NPC shout label is missing')
-- Resolve official notice constants dynamically, including legacy imported
-- records that have not been normalized by capture to internal -10002.
CBReturnData.rows={{id='native-notice',channel=CHAT_TYPE_NOTICE,who='',orig='4E4F54494345',zh='4E4F54494345'}}
assert(loadfile(__BRIDGE__))();click('ViewPlayers');assert(collect()==__WAITING__,'official notice leaked into player-only view')
click('ViewSystem');assert(collect()=='NOTICE','official notice is absent from system view')
-- Captured client notices retain the same native style as CHAT_TYPE_NOTICE,
-- while ordinary system text remains white and neither enters player chat.
CBReturnData.rows={
 {id='captured-system-notice',channel=-10002,who='',orig='4E4F54494345',zh='4E4F54494345'},
 {id='ordinary-system-message',channel=-10100,who='',orig='504C41494E',zh='504C41494E'},
}
assert(loadfile(__BRIDGE__))();click('ViewSystem')
assert(collect()=='NOTICEPLAIN' and w.Line1.classValues.channel_style=='LogColorYellow' and w.Line2.classValues.channel_style=='LogColorWhite','native notice color recolored ordinary system text')
click('ViewPlayers');assert(collect()==__WAITING__,'captured system notice leaked into player chat')
click('ViewAll');assert(collect()=='NOTICEPLAIN','captured notice is absent from comprehensive view')
CBReturnData.rows=mixedRows;deliverFeedSnapshot{rows=mixedRows};click('ViewAll')
assert(collect()=='AAABBBWARNDAILYLOOTCCCFRIENDUNKNOWNSHOUTERROR','temporary category checks altered mixed history or leaked combat into comprehensive preferences')
-- Old NPC-only preferences are appearance migration data, not new filters.
saved.channel='npc';saved.fontSize=22;saved.density='compact';saved.densityVersion=2;saved.wide=true;saved.hiddenChannels={[999]=true};saved.pendingChannels={[999]=true};saved.partX=0.08;saved.partY=0.16
saved.view=nil;saved.viewVersion=nil;saved.showRoutine=nil;saved.showCombat=nil
assert(loadfile(__BRIDGE__))()
assert(saved.channel==nil and saved.hiddenChannels==nil and saved.pendingChannels==nil and saved.fontSize==22 and saved.wide==nil and saved.partX==0.08 and saved.partY==0.16 and saved.theme=='native' and saved.showNickname and saved.density==nil and saved.displayVersion==5 and mainForm.placement.sizeX==700,'removed density/width/filter preferences were not migrated')
assert(saved.view=='all' and saved.viewVersion==1 and saved.showRoutine==false and saved.showCombat==nil and collect()==defaultMixed,'new mixed reading defaults were not migrated independently of old NPC preferences')
assert(w.Line1.format:find("fontsize='22'",1,true),'migrated font not applied')
saved.view='invalid-view';assert(loadfile(__BRIDGE__))()
assert(saved.view=='all' and collect()==defaultMixed,'invalid saved view was not repaired to the comprehensive default')
-- Both old saves and new payloads display chronological entries, with the
-- latest page selected automatically. Message values never become markup.
saved.showOriginal=true
CBReturnData.rowOrder='oldest-first';CBReturnData.rows={
 {id='old',channel=77,who='',zh='6F6C64',orig='6F726967696E616C'},
 {id='new',channel=77,who='',zh='6E6577',orig='3C72733E7261773C2F72733E'}}
assert(loadfile(__BRIDGE__))()
assert(bodyValue(w.Line1)=='old' and bodyValue(w.Line2)=='new','new payload did not display oldest above newest')
assert(w.Line2.placement.posY-w.Line1.placement.posY==saved.fontSize+5,'short chat lines do not use fixed comfortable spacing')
assert(w.Line2.values.original==' (<rs>raw</rs>)','original was not appended in parentheses')
assert(not w.Line2.format:find('<rs>raw</rs>',1,true),'original text was inserted into format')
assert(w.Line2.format:find("color='0xFFAAA79F'",1,true),'original lacks distinct color')
-- Byte length is not glyph width: alphabet sentences use ordinary columns.
local beforeWrapRows=CBReturnData.rows
local alphabetExamples={{string.rep('i',40),'ASCII'}, {__CYRILLIC__,'Cyrillic'}, {__GREEK__,'Greek'}}
for _,sample in ipairs(alphabetExamples) do
  CBReturnData.rows={{id='narrow-'..sample[2],who='',zh=(sample[1]:gsub('.',function(c) return string.format('%02X',c:byte()) end)),orig=''}}
  assert(loadfile(__BRIDGE__))()
  assert(bodyValue(w.Line1):gsub('\n','')==sample[1] and not w.Line2.visible,sample[2]..' still reserves fullwidth columns or wraps too early')
end
local function wrappedText() return table.concat(collectLines(),'\n') end
for _,sample in ipairs({{__WORD_WRAP__,__WORD_WRAP_HEX__},{__LATIN_WRAP__,__LATIN_WRAP_HEX__}}) do
  CBReturnData.rows={{id='words',who='',zh=sample[2],orig=''}}
  assert(loadfile(__BRIDGE__))()
  local actual=wrappedText()
  assert(actual:find('\n',1,true),'word-wrap fixture did not cross a line')
  assert(actual:gsub('\n','')==sample[1],'word wrapping lost text or split a CP936 byte')
  assert(actual:gsub('%s+',' ')==sample[1]:gsub('%s+',' '),'ordinary alphabet word was split in the middle')
end
-- Long tokens still make progress, while mixed wide/narrow text stays whole.
for _,sample in ipairs({string.rep('W',150),__MIXED_WRAP__}) do
  CBReturnData.rows={{id='token',who='',zh=(sample:gsub('.',function(c) return string.format('%02X',c:byte()) end)),orig=''}}
  assert(loadfile(__BRIDGE__))()
  assert(collect()==sample,'wide/mixed token pagination lost or duplicated text')
end
CBReturnData.rows=beforeWrapRows;assert(loadfile(__BRIDGE__))()
-- On the reported 1200x450 reading surface, twelve short entries should fit
-- before the player needs to turn a page.
local previousConverter=copy(converter)
local previousRows,previousOrder=CBReturnData.rows,CBReturnData.rowOrder
converter={fullVirtualSizeX=1200,fullVirtualSizeY=450,realSizeX=1200,realSizeY=450}
CBReturnData.rowOrder='oldest-first';CBReturnData.rows={}
for index=1,13 do
  local text='message-'..index
  local encoded=text:gsub('.',function(char) return string.format('%02X',string.byte(char)) end)
  CBReturnData.rows[index]={id='density-'..index,channel=77,who='',zh=encoded,orig=''}
end
local densityChunk,densityError=loadfile(__BRIDGE__);assert(densityChunk,densityError);densityChunk()
local visibleCount=0
for index=1,32 do if w['Line'..index].visible then visibleCount=visibleCount+1 end end
local densityPageRows=visibleCount
assert(visibleCount>=8 and visibleCount<=12 and bodyValue(w['Line'..visibleCount])=='message-13' and w.ScrollTop.visible and w.ScrollBottom.visible and w.Page.values.value:find(tostring(14-visibleCount)..'/13',1,true),'overflow paging controls or latest history selection failed at 450px height')
click('ScrollTop');visibleCount=0
for index=1,32 do if w['Line'..index].visible then visibleCount=visibleCount+1 end end
assert(visibleCount==densityPageRows and bodyValue(w.Line1)=='message-1' and w.Page.values.value:find('1/13',1,true),'top arrow did not show the earliest full viewport')
click('ScrollBottom');assert(bodyValue(w['Line'..densityPageRows])=='message-13','bottom arrow lost the latest message')
converter=previousConverter;CBReturnData.rowOrder=previousOrder;CBReturnData.rows=previousRows
assert(loadfile(__BRIDGE__))()
CBReturnData.rowOrder=nil;CBReturnData.rows={CBReturnData.rows[2],CBReturnData.rows[1]}
assert(loadfile(__BRIDGE__))()
assert(bodyValue(w.Line1)=='old' and bodyValue(w.Line2)=='new','legacy newest-first data was not migrated on display')
-- Native ChatLog filters resolve using actual runtime constants. CSS applies
-- only to translated text; originals stay separately muted and literal.
local chronologyRows=CBReturnData.rows
for _,sample in ipairs({
 {CHAT_TYPE_PARTY,'0xFF327DE1','LogColorBlue'}, {CHAT_TYPE_RAID,'0xFFE17D32','LogColorOrange'},
 {CHAT_TYPE_ZONE,'0xFFAA7D55','LogColorBrown'}, {CHAT_TYPE_WHISPER,'0xFFE155E1','LogColorMagenta'},
 {CHAT_TYPE_GUILD,'0xFF55E155','LogColorLightGreen'}, {CHAT_TYPE_GUILD_OFFICER,'0xFF32AA32','LogColorGreen'},
 {CHAT_TYPE_SAY,'0xFFFFFFFF','LogColorWhite'}, {CHAT_TYPE_PSIONIC,'0xFFE1E17D','LogColorGold'},
 {CHAT_TYPE_WORLD,'0xFFE1E17D','LogColorGold'}, {CHAT_TYPE_CROSS_WORLD,'0xFFE1E17D','LogColorGold'},
 {CHAT_TYPE_YELL_ZONE,'0xFF55E1E1','LogColorCian'}, {CHAT_TYPE_EMOTE,'0xFFE17D32','LogColorOrange'},
 {CHAT_TYPE_NOTICE,'0xFFFFFF00','LogColorYellow'}, {-10001,'0xFFE17D32','LogColorOrange'},
 {-10002,'0xFFFFFF00','LogColorYellow'}, {CHAT_TYPE_CUSTOM_UNKNOWN,'0xFFF5F1E7'},
 {123456,'0xFFF5F1E7'}, {2,'0xFFF5F1E7'},
}) do
CBReturnData.rowOrder='oldest-first'
  CBReturnData.rows={{id='color',channel=sample[1],who='',zh='74657874',orig='6F726967696E616C'}}
  assert(loadfile(__BRIDGE__))()
  assert(bodyValue(w.Line1):sub(-4)=='text' and w.Line1.values.original==' (original)','channel colors changed or hid player text')
  assert(w.Line1.format:find("<header color='"..sample[2].."'",1,true),'native channel ARGB fallback differs: '..sample[1])
  if sample[3] then
    assert(w.Line1.classValues.channel_style==sample[3] and w.Line1.format:find("<rs class='channel_style'>",1,true),'native CSS class was not applied: '..sample[1])
  else
    assert(not w.Line1.classValues.channel_style and w.Line1.format:find("<span color='"..sample[2].."'>",1,true),'unknown channel inherited a stale CSS class')
  end
  assert(w.Line1.format:find("<span color='0xFFAAA79F'>",1,true),'original lost its separate muted color')
  assert(w.Line1.values.value:match('^%[[^%]]+%] '),'translated message lacks its originating channel label')
  if sample[3] then assert(not w.Line1.values.value:match('^%[#'),'known native channel fell back to a numeric label') end
  for _,theme in ipairs(themes) do
    saved.theme=theme[1];assert(loadfile(__BRIDGE__))()
    assert(w.Line1.format:find("<header color='"..sample[2].."'",1,true),'theme recolored channel '..sample[1]..' in '..theme[1])
    if sample[3] then assert(w.Line1.classValues.channel_style==sample[3],'theme removed native channel CSS identity') end
  end
  saved.theme='native';assert(loadfile(__BRIDGE__))()
end
-- Captured object byte ranges retain their own quality independently from
-- translated prose, channel CSS, muted originals and all seven themes.
local qualityRows,qualityOriginal,qualityTheme=CBReturnData.rows,saved.showOriginal,saved.theme
local itemOpening=string.char(0xA1,0xBE,0xCE,0xEF,0xC6,0xB7,0xA3,0xBA)
local itemClosing=string.char(0xA1,0xBF)
local itemName=string.char(0xD3,0xA1,0xBD,0xE4)
local linkedItem=itemOpening..'['..itemName..']'..itemClosing
local function hexValue(value) return (value:gsub('.',function(c) return string.format('%02X',c:byte()) end)) end
local function qualityRow(color)
  local translation,original='ok '..linkedItem,'hi guys '..linkedItem
  return {id='quality',channel=CHAT_TYPE_PARTY,who='',orig=hexValue(original),zh=hexValue(translation),
    objects='9,'..#linkedItem..','..color,translatedObjects='4,'..#linkedItem..','..color}
end
saved.showOriginal=true
for _,color in ipairs({'FF999999','FFDCDCDC','FF00E526','FF2080FF','FFC040FF','FFFF8000','FF00FFD2','FFE0FF40','FFFB5EAD'}) do
  for _,theme in ipairs(themes) do
    saved.theme=theme[1];CBReturnData.rows={qualityRow(color)}
    assert(loadfile(__BRIDGE__))()
    assert(bodyValue(w.Line1)=='ok ['..itemName..']','captured item has missing/doubled brackets or its internal label leaked')
    assert(w.Line1.values.original==' (hi guys ['..itemName..'])','original metadata used translated offsets or lost the item')
    assert(w.Line1.values.part2=='['..itemName..']' and w.Line1.values.originalPart2=='['..itemName..']','quality format no longer binds to literal item values')
    assert(w.Line1.format:find("color='0x"..color.."'",1,true),'actual quality color missing in '..theme[1])
    assert(w.Line1.classValues.channel_style=='LogColorBlue','item quality overwrote prose channel identity')
    assert(w.Line1.format:find("name='part2' parsing='no'",1,true) and w.Line1.format:find("name='originalPart2' parsing='no'",1,true),'object names became parsed rich text')
  end
end
saved.showOriginal=false;saved.theme='native'
local unbracketed=itemOpening..'Sword'..itemClosing
local bracketed=itemOpening..'[Sword]'..itemClosing
local twoItems='ok '..unbracketed..' '..bracketed
CBReturnData.rows={{id='two-quality',channel=CHAT_TYPE_PARTY,who='',orig='',zh=hexValue(twoItems),
  translatedObjects='4,'..#unbracketed..',FF00E526;'..(5+#unbracketed)..','..#bracketed..',FFFF8000'}}
assert(loadfile(__BRIDGE__))()
assert(bodyValue(w.Line1)=='ok [Sword] [Sword]','multiple same-named objects lost order or duplicated brackets')
assert(w.Line1.values.part2=='[Sword]' and w.Line1.values.part4=='[Sword]','same-named objects merged across separate quality spans')
assert(w.Line1.format:find("color='0xFF00E526'",1,true) and w.Line1.format:find("color='0xFFFF8000'",1,true),'multiple item qualities were replaced with one common color')
CBReturnData.rows={qualityRow('00000000')};assert(loadfile(__BRIDGE__))()
assert(bodyValue(w.Line1)=='ok ['..itemName..']' and not w.Line1.format:find('0xFFD6A6FF',1,true),'unknown quality was guessed as purple or hidden')
local qualityBody='ok '..linkedItem
for _,bad in ipairs({'4,99999,FF00E526','5,'..#linkedItem..',FF00E526','4,'..#linkedItem..',00FFFFFF',
  '4,'..#linkedItem..',FF00E526;', '4,'..#linkedItem..',FF00E526;4,'..#linkedItem..',FFFF8000',
  '4,'..#linkedItem..',FF00E526X',string.rep('4,'..#linkedItem..',FF00E526;',33),'<span color="red">'}) do
  local row=qualityRow('FF00E526');row.translatedObjects=bad;CBReturnData.rows={row};assert(loadfile(__BRIDGE__))()
  assert(bodyValue(w.Line1)==qualityBody,'invalid quality metadata changed or hid literal chat text')
  assert(not w.Line1.format:find('0xFF00E526',1,true),'invalid metadata entered the quality format')
end
local malicious=itemOpening..'<rs>x</rs>'..itemClosing
CBReturnData.rows={{id='quality-literal',channel=77,who='',orig='',zh=hexValue(malicious),translatedObjects='1,'..#malicious..',FF00E526'}}
assert(loadfile(__BRIDGE__))()
assert(bodyValue(w.Line1)=='[<rs>x</rs>]' and not w.Line1.format:find('<rs>x</rs>',1,true),'item text was executed as rich markup')
CBReturnData.rows={{id='quality-legacy',channel=77,who='',orig='',zh=hexValue(linkedItem)}}
assert(loadfile(__BRIDGE__))()
assert(bodyValue(w.Line1)==linkedItem and not w.Line1.format:find('0xFFD6A6FF',1,true),'legacy/typed object labels fabricated a quality color')
CBReturnData.rows=qualityRows;saved.showOriginal=qualityOriginal;saved.theme=qualityTheme
assert(loadfile(__BRIDGE__))()
local exportedGlobals=_G
_G=nil
CBReturnData.rows[1].channel=CHAT_TYPE_PARTY
assert(loadfile(__BRIDGE__))()
_G=exportedGlobals
assert(bodyValue(w.Line1)=='text' and w.Line1.format:find("<span color='0xFFF5F1E7'>",1,true),'missing global environment did not safely fall back')
local partyValue=CHAT_TYPE_PARTY
CHAT_TYPE_PARTY=nil
assert(loadfile(__BRIDGE__))()
assert(w.Line1.format:find("<span color='0xFFF5F1E7'>",1,true),'absent runtime constant retained guessed channel color')
local oldGlobalMeta=getmetatable(exportedGlobals)
setmetatable(exportedGlobals,{__index=function(_,name)
  if name=='CHAT_TYPE_PARTY' then return partyValue end
  error('fixture unavailable lazy global')
end})
assert(loadfile(__BRIDGE__))()
setmetatable(exportedGlobals,oldGlobalMeta)
CHAT_TYPE_PARTY=partyValue
assert(w.Line1.classValues.channel_style=='LogColorBlue','lazy runtime constant did not resolve')
-- Custom colors are a strictly read-only optional native section. Reject
-- malformed/unknown CSS names, and degrade gracefully when access is denied.
local reads=0
mission={GetAvatarRemoteConfigSection=function(section)
  assert(section=='ChatFilterCSS');reads=reads+1
  return {players_party='LogColorPink',players_zone="<rs class='INJECTED'>",unrelated='LogColorRed'}
end,SetAvatarRemoteConfigSection=function() error('color configuration must never be written') end}
assert(loadfile(__BRIDGE__))()
assert(reads==1 and w.Line1.classValues.channel_style=='LogColorPink','valid custom channel color was ignored')
assert(w.Line1.format:find("color='0xFFFB5EAD'",1,true),'custom native color fallback differs')
local customNoticeRows=CBReturnData.rows
CBReturnData.rows={{id='custom-system-notice',channel=-10002,who='',orig='4E4F54494345',zh='4E4F54494345'}}
mission.GetAvatarRemoteConfigSection=function(section)
  assert(section=='ChatFilterCSS');return {system_notice='LogColorPink'}
end
assert(loadfile(__BRIDGE__))()
assert(bodyValue(w.Line1)=='NOTICE' and w.Line1.classValues.channel_style=='LogColorPink' and w.Line1.format:find("color='0xFFFB5EAD'",1,true),'captured notice ignored native custom color')
CBReturnData.rows=customNoticeRows
mission.GetAvatarRemoteConfigSection=function(section)
  assert(section=='ChatFilterCSS');return {players_party='LogColorPink',players_zone="<rs class='INJECTED'>",unrelated='LogColorRed'}
end
CBReturnData.rows[1].channel=CHAT_TYPE_ZONE
assert(loadfile(__BRIDGE__))()
assert(w.Line1.classValues.channel_style=='LogColorBrown' and not w.Line1.format:find('INJECTED',1,true),'untrusted custom style reached markup')
for _,getter in ipairs({function() error('fixture denied') end,function() return false end,function() return {players_party=99} end}) do
  mission.GetAvatarRemoteConfigSection=getter;CBReturnData.rows[1].channel=CHAT_TYPE_PARTY
  assert(loadfile(__BRIDGE__))()
  assert(w.Line1.classValues.channel_style=='LogColorBlue','unavailable custom color did not fall back to native default')
end
mission=nil
local classSetter=w.Line1.SetClassVal
w.Line1.SetClassVal=function() error('fixture unavailable CSS binding') end
assert(loadfile(__BRIDGE__))()
w.Line1.SetClassVal=classSetter
assert(bodyValue(w.Line1)=='text' and w.Line1.format:find("<span color='0xFF327DE1'>",1,true),'CSS binding failure hid text or lost native fallback color')
CBReturnData.rowOrder=nil;CBReturnData.rows=chronologyRows
assert(loadfile(__BRIDGE__))()
-- Clear only the current screen, keep collection running, and persist IDs
-- rather than private chat. Repeated text with a new ID is a new message.
click('Clear')
assert(bodyValue(w.Line1)==__WAITING__ and not w.Line2.visible,'clear did not hide current rows immediately')
assert(#saved.clearedIds==2 and #CBReturnData.rows==2,'clear changed source history or did not save row IDs')
assert(saved.clearedIds[1]=='new' and saved.clearedIds[2]=='old','clear stored something other than stable IDs')
assert(w.Clear.values.button_label==__CLEARED__,'missing compact Clear confirmation')
events.EVENT_SECOND_TIMER();assert(w.Clear.values.button_label==__CLEARED__)
events.EVENT_SECOND_TIMER();assert(w.Clear.values.button_label==__CLEAR_CAPTION__,'Clear caption not restored')
assert(bodyValue(w.Line1)==__WAITING__,'cleared rows returned when confirmation expired')
assert(loadfile(__BRIDGE__))()
assert(bodyValue(w.Line1)==__WAITING__ and not w.Line2.visible,'cleared rows returned after self reload')
CBReturnData.rowOrder='oldest-first';CBReturnData.rows[#CBReturnData.rows+1]={id='next',channel=77,who='',zh='6E6577',orig=''}
assert(loadfile(__BRIDGE__))()
assert(bodyValue(w.Line1)=='new' and not w.Line2.visible,'new same-text row was hidden after clearing')
click('Settings');click('Restore')
assert(#saved.clearedIds==2 and bodyValue(w.Line1)=='new' and saved.theme=='graphite' and saved.showNickname and saved.density~='compact','restore defaults undid clear or did not reset appearance')
assertSelected({'Restore'},'Restore',__ACTION__)
events.EVENT_SECOND_TIMER();assertSelected({'Restore'},'Restore',__ACTION__)
events.EVENT_SECOND_TIMER();assertSelected({'Restore'},nil,__ACTION__)
assert(w.FontValue.values.value==tostring(saved.fontSize),'font display is synchronized')
click('ThemeSelect');assertSelected(themeButtons,'ThemeGraphite');click('ThemeSelect')
assert(bodyValue(w.Line1)=='new','restore confirmation expiry changed current chat')
click('Settings')
-- The one-time inline migration enables originals while preserving later
-- explicit player choices and legacy fallback IDs across a republish.
saved.inlineVersion=nil;saved.showOriginal=false
assert(loadfile(__BRIDGE__))();assert(saved.inlineVersion==1 and saved.showOriginal,'old display preference did not migrate to inline originals')
click('Settings');click('Original');assert(not saved.showOriginal)
assert(loadfile(__BRIDGE__))();assert(not saved.showOriginal,'explicit translation-only choice was not preserved')
CBReturnData.revision='legacy';CBReturnData.rowOrder=nil;CBReturnData.rows={{channel=77,who='',zh='6C6567616379',orig=''}}
assert(loadfile(__BRIDGE__))();click('Clear');assert(bodyValue(w.Line1)==__WAITING__)
CBReturnData.revision='republished';CBReturnData.rowOrder='oldest-first';CBReturnData.rows[1].id='legacy-legacy-1'
assert(loadfile(__BRIDGE__))();assert(bodyValue(w.Line1)==__WAITING__,'legacy cleared row returned when EXE assigned the matching ID')
local longRevision=string.rep('r',80)
CBReturnData.revision=longRevision;CBReturnData.rowOrder=nil;CBReturnData.rows={{channel=77,who='',zh='6C6F6E67',orig=''}}
assert(loadfile(__BRIDGE__))();click('Clear')
CBReturnData.revision='republished';CBReturnData.rowOrder='oldest-first';CBReturnData.rows[1].id='legacy-'..longRevision..'-1'
assert(loadfile(__BRIDGE__))();assert(bodyValue(w.Line1)==__WAITING__,'maximum-length legacy revision lost clear state during republish')
CBReturnData.revision='bad revision';CBReturnData.rowOrder=nil;CBReturnData.rows={{channel=77,who='',zh='626164',orig=''}}
assert(loadfile(__BRIDGE__))();click('Clear')
CBReturnData.revision='republished';CBReturnData.rowOrder='oldest-first';CBReturnData.rows[1].id='legacy-empty-1'
assert(loadfile(__BRIDGE__))();assert(bodyValue(w.Line1)==__WAITING__,'invalid legacy revision differs from EXE empty fallback')
-- A full published 80-row history must clear as one batch, persist after
-- reload, and remain idempotent when the same category is cleared again.
saved.clearedIds={};saved.view='all';CBReturnData.rowOrder='oldest-first';CBReturnData.rows={}
for index=1,80 do CBReturnData.rows[index]={id='batch80-'..index,channel=77,who='',orig='',zh='626F6479'} end
assert(loadfile(__BRIDGE__))();click('Clear')
assert(#saved.clearedIds==80 and #CBReturnData.rows==80 and collect()==__WAITING__,'clearing the complete 80-row history resurrected early messages')
assert(loadfile(__BRIDGE__))();assert(collect()==__WAITING__,'80-row clear did not survive reload')
click('Clear');assert(#saved.clearedIds==80,'repeated clear duplicated stable tombstone IDs')
-- With a full mixed history, clearing players leaves system rows available;
-- clearing that second view still keeps every source row intact.
saved.clearedIds={};saved.view='players';CBReturnData.rows={}
for index=1,40 do
  CBReturnData.rows[#CBReturnData.rows+1]={id='mixed80-player-'..index,channel=77,who='',orig='',zh='50'}
  CBReturnData.rows[#CBReturnData.rows+1]={id='mixed80-system-'..index,channel=-10100,who='',orig='',zh='53'}
end
assert(loadfile(__BRIDGE__))();click('Clear')
assert(#saved.clearedIds==40 and collect()==__WAITING__,'full-history category clear missed a player')
click('ViewSystem');assert(collect()==string.rep('S',40),'player clear removed system history')
assert(loadfile(__BRIDGE__))();assert(collect()==string.rep('S',40),'system history changed after reloading a player clear')
click('ViewPlayers');assert(collect()==__WAITING__,'cleared players returned after a category switch')
click('ViewSystem');click('Clear');click('ViewAll')
assert(#saved.clearedIds==80 and #CBReturnData.rows==80 and collect()==__WAITING__,'clearing two views rewrote history or lost tombstones')
for index=1,170 do
  CBReturnData.rows={{id='bounded-'..index,channel=77,who='',orig='',zh='626F6479'}}
  assert(loadfile(__BRIDGE__))();click('Clear')
end
assert(#saved.clearedIds==160 and saved.clearedIds[1]=='bounded-11' and saved.clearedIds[160]=='bounded-170','clear tombstones are unbounded or evict wrong IDs')
assert(loadfile(__BRIDGE__))();assert(#saved.clearedIds==160 and collect()==__WAITING__,'bounded clear history was truncated or resurrected after reload')
for _,id in ipairs(saved.clearedIds) do assert(not id:find('body',1,true),'clear persisted private text') end
CBReturnData.revision='fixture';CBReturnData.rows={{id='resume',channel=999,who='',orig='',zh='414141'}}
assert(loadfile(__BRIDGE__))()
-- Official drag event flow: only the title handle reacts, real pixels convert
-- to virtual UI units, cancellation reverts, drop persists relative position.
local before=copy(mainForm.placement)
events.EVENT_DND_PICK_ATTEMPT{srcId=123,posX=100,posY=100}
events.EVENT_DND_DRAG_TO{srcId=123,posX=500,posY=500}
assert(mainForm.placement.posX==before.posX,'unrelated drag moved the window')
events.EVENT_DND_PICK_ATTEMPT{srcId=77,kbFlags=0,posX=100,posY=100}
events.EVENT_DND_DRAG_TO{srcId=77,kbFlags=0,posX=300,posY=200}
assert(w.DragHandle.picked and mainForm.placement.posX==before.posX+100 and mainForm.placement.posY==before.posY+50,'left-click drag without Alt did not move and scale')
events.EVENT_DND_DRAG_CANCELLED()
assert(mainForm.placement.posX==before.posX and mainForm.placement.posY==before.posY,'left-click drag cancel did not revert')
events.EVENT_DND_PICK_ATTEMPT{srcId=77,kbFlags=KBF_ALT,posX=100,posY=100}
events.EVENT_DND_DRAG_TO{srcId=77,kbFlags=KBF_ALT,posX=300,posY=200}
assert(w.DragHandle.picked and mainForm.placement.posX==before.posX+100 and mainForm.placement.posY==before.posY+50,'drag coordinates did not scale')
events.EVENT_DND_DROP_ATTEMPT{srcId=77}
assert(w.DragHandle.dropped and saved.partX>0.02 and saved.partY>0.12,'drag position not saved')
local dropped=copy(mainForm.placement)
events.EVENT_DND_PICK_ATTEMPT{srcId=77,kbFlags=KBF_ALT,posX=0,posY=0}
events.EVENT_DND_DRAG_TO{srcId=77,kbFlags=KBF_ALT,posX=-99999,posY=-99999}
assert(mainForm.placement.posX==0 and mainForm.placement.posY==0,'drag was not clamped to screen')
events.EVENT_DND_DRAG_CANCELLED()
assert(mainForm.placement.posX==dropped.posX and mainForm.placement.posY==dropped.posY,'cancel did not revert')
assert(loadfile(__BRIDGE__))()
assert(math.abs(mainForm.placement.posX-dropped.posX)<=1 and math.abs(mainForm.placement.posY-dropped.posY)<=1,'position not restored on reload')
converter.fullVirtualSizeX=1600;converter.fullVirtualSizeY=900
events.EVENT_POS_CONVERTER_CHANGED()
assert(mainForm.placement.posX+mainForm.placement.sizeX<=1600 and mainForm.placement.posY+mainForm.placement.sizeY<=900,'UI scale changed position off-screen')
saveFails=true;click('Settings');click('FontUp')
assert(w.ReaderStatus:IsVisibleEx() and w.ReaderStatus.textAttributes.color=='0xFFFFB45C','save failure not visible')
click('ReaderStatus')
assert(w.ReaderInput:IsVisibleEx() and w.ReaderInput:GetText():find(string.char(0xC9,0xE8,0xD6,0xC3,0xB1,0xA3,0xB4,0xE6,0xCA,0xA7,0xB0,0xDC),1,true),'missing save error details')
click('ReaderClose')
local failure=false
for _,entry in ipairs(logs) do if entry:find('DISPLAY_SAVE_FAILED',1,true) then failure=true end end
assert(failure,'save failure not logged')
saveFails=false;click('Restore')
assert(saved.fontSize==22 and saved.showOriginal and saved.wide==nil and saved.channel==nil and saved.displayVersion==5 and saved.theme=='graphite','one-click defaults failed')
for i=1,5 do events.EVENT_SECOND_TIMER() end
local heartbeat=false
for _,entry in ipairs(logs) do if entry=='CBRETURN|HEARTBEAT|fixture|0|0' then heartbeat=true end end
assert(heartbeat,'privacy-safe liveness heartbeat missing')
click('Refresh');assert(reloads==1,'official feed-only refresh no longer works')
-- Remote preview applies once. Local game choices survive same-revision reloads.
CBReturnData.settings={fontSize=22};CBReturnData.settingsRevision=100
assert(loadfile(__BRIDGE__))()
assert(saved.fontSize==22 and saved.remoteRevision==100,'new EXE reading choice not applied')
click('Settings');click('FontUp');assert(saved.fontSize==24)
assert(loadfile(__BRIDGE__))()
assert(saved.fontSize==24,'same remote revision overwrote local reading choice')
CBReturnData.settings={fontSize=18};CBReturnData.settingsRevision=101
assert(loadfile(__BRIDGE__))();assert(saved.fontSize==18 and saved.remoteRevision==101,'new remote revision ignored')
click('Settings');click('FontUp');local fontBeforeChannelSync=saved.fontSize
CBReturnData.channelRevision=4;CBReturnData.hiddenChannels={3027};assert(loadfile(__BRIDGE__))()
assert(saved.fontSize==fontBeforeChannelSync and saved.remoteRevision==101 and bodyValue(w.Line1)=='AAA','obsolete channel publication overwrote font or hid player chat')
-- Independent feed polling continues through settings, dragging and history.
-- These requests receive actual commits; a silent mock is tested separately
-- against the watchdog rather than expected to reload every interval.
do
  local nativeReload=common.StateReloadManagedAddon
  common.StateReloadManagedAddon=function(name) nativeReload(name);deliverFeedSnapshot() end
  CBReturnData.auto=true;CBReturnData.refreshSeconds=7;assert(loadfile(__BRIDGE__))();click('Settings')
  local beforeReloads=reloads;local font=saved.fontSize
  for i=1,10 do events.EVENT_SECOND_TIMER() end
  assert(reloads==beforeReloads+1,'settings blocked independent feed polling')
  assert(w.SettingsTitle.visible and saved.fontSize==font,'feed refresh closed settings or changed the local font')
  click('Settings');events.EVENT_DND_PICK_ATTEMPT{srcId=77,kbFlags=KBF_ALT,posX=0,posY=0}
  beforeReloads=reloads;local position=copy(mainForm.placement)
  for i=1,10 do events.EVENT_SECOND_TIMER() end
  assert(reloads>beforeReloads,'dragging blocked independent feed polling')
  assert(w.DragHandle.picked and mainForm.placement.posX==position.posX and mainForm.placement.posY==position.posY,'feed refresh interrupted the active drag')
  events.EVENT_DND_DRAG_CANCELLED()
  assert(loadfile(__BRIDGE__))();beforeReloads=reloads
  for i=1,6 do events.EVENT_SECOND_TIMER() end
  assert(reloads==beforeReloads,'configured seven-second refresh happened too early')
  events.EVENT_SECOND_TIMER();assert(reloads==beforeReloads+1,'configured seven-second refresh missing')
  -- An unsaved historical anchor belongs to the persistent reader. It must
  -- survive transport, rather than disabling heartbeat/status receipts.
  local nativeAvatarWrite=userMods.SetAvatarConfigSection
  userMods.SetAvatarConfigSection=function(name,value)
    if name=='LB_Allods_ChatBridgeReader' then error('fixture anchor save unavailable') end
    return nativeAvatarWrite(name,value)
  end
  CBReturnData.rows={{channel=77,who='',zh=__CHINESE_HEX__..__CHINESE_HEX__,orig=''}}
  assert(loadfile(__BRIDGE__))();click('ScrollTop')
  local pageBefore=w.Page.values.value;beforeReloads=reloads
  for i=1,10 do events.EVENT_SECOND_TIMER() end
  assert(reloads>beforeReloads,'unsaved historical anchor blocked feed polling')
  assert(w.Page.values.value==pageBefore,'feed polling moved an unsaved historical viewport')
  userMods.SetAvatarConfigSection=nativeAvatarWrite
  click('ScrollBottom');beforeReloads=reloads
  for i=1,7 do events.EVENT_SECOND_TIMER() end
  assert(reloads>beforeReloads,'latest viewport stopped independent feed polling')
  CBReturnData.refreshSeconds=-99;assert(loadfile(__BRIDGE__))();beforeReloads=reloads
  events.EVENT_SECOND_TIMER();assert(reloads==beforeReloads,'minimum interval was not clamped')
  events.EVENT_SECOND_TIMER();assert(reloads==beforeReloads+1,'minimum two-second interval missing')
  CBReturnData.refreshSeconds=9999;assert(loadfile(__BRIDGE__))();beforeReloads=reloads
  for i=1,59 do events.EVENT_SECOND_TIMER() end
  assert(reloads==beforeReloads,'maximum interval was not clamped')
  events.EVENT_SECOND_TIMER();assert(reloads==beforeReloads+1,'maximum sixty-second interval missing')
  common.StateReloadManagedAddon=nativeReload
end
-- A low virtual screen keeps the settings controls in view; reading resumes
-- after closing the card without losing the current source rows.
converter.fullVirtualSizeX=600;converter.fullVirtualSizeY=320
assert(loadfile(__BRIDGE__))();click('Settings')
local activeSettingsPanel=w[(saved.theme=='graphite' and 'Graphite' or saved.theme=='native' and '' or saved.theme:sub(1,1):upper()..saved.theme:sub(2))..'SettingsPanel']
assert(activeSettingsPanel and activeSettingsPanel.visible,'low-screen settings card is hidden')
assert(mainForm.placement.sizeY<=320,'low-screen settings increased window beyond the screen')
assert(mainForm.placement.posY+mainForm.placement.sizeY<=320,'low-screen settings moved below the screen')
local restoreChoice=w.Restore.placement;local refreshChoice=w.Refresh.placement
assert(restoreChoice.posX+restoreChoice.sizeX<=refreshChoice.posX,'narrow settings restore control overlaps refresh')
for i=1,32 do assert(not w['Line'..i].visible,'low-screen card overlaps reading rows') end
assert(not w.Page.visible and not w.ReaderUnread.visible and not w.ScrollTop.visible and not w.ScrollBottom.visible,'low-screen navigation overlaps settings card')
click('Settings')
assert(not activeSettingsPanel.visible and w.Line1.visible and w.Line1.placement.posY>=statusBottom() and mainForm.placement.sizeY<=320,'low-screen reading did not resume below all status rows')
assert(w.Title.placement.sizeX>0,'narrow-screen title has no available width')
assertHeader()
print('PASS: chronological chat and legacy order, persistent clear with new same-text records, safe bracketed inline originals, native ChatLog CSS/default/custom colors with lazy constants and denied-access fallbacks, player-configurable font/nickname/seven transparent themes with a collapsible dropdown, fixed comfortable spacing, persistent settings and migration, mixed chronological player/system/NPC views with optional routine and separate combat, removed combat opt-in migration, explicit person-message action, display-only passthrough, compact transparent reading, low-screen layout, transparent compact UI, Alt-only official scaled drag/drop/cancel/persistence, remote font revision, category-scoped clear without source-history mutation, lossless CP936 pagination, configurable 2..60s safe auto-refresh')
'''


SCROLL_HARNESS = r'''
local function hex(value) return (value:gsub('.',function(c) return string.format('%02X',c:byte()) end)) end
local function click(name) reactions.button_click{widget=mainForm.children[name]} end
local function fresh(width,height,total,realScale,font)
  avatarSections={}
  saved={showInput=true,fontSize=font or 22,showOriginal=false,showNickname=false,showChannel=false,theme='native',
    inlineVersion=1,displayVersion=5,windowWidth=width,windowHeight=height,partX=0.02,partY=0.12}
  CBReturnComposeMemory=nil
  converter={fullVirtualSizeX=1920,fullVirtualSizeY=1080,realSizeX=1920*(realScale or 1),realSizeY=1080*(realScale or 1)}
  local rows={};for index=1,total do rows[index]={id='scroll-'..index,channel=77,who='',orig='',zh=hex('message-'..index)} end
  CBReturnData={revision='scroll-fixture',rowOrder='oldest-first',rows=rows,capture=false,auto=false}
  mainForm=__FORM__
  local bar=mainForm.children.ScrollBar
  assert(not bar.visible and not bar.children.__Slider:IsVisibleEx(),'initially hidden bar leaked native children')
  assert(not mainForm.children.ScrollSlider and not mainForm.children.ScrollSliderThumb and not mainForm.children.ScrollSliderButton,'native scrollbar templates were instantiated as top-level widgets')
  assert(loadfile(__BRIDGE__))()
end
local function controls()
  local bar=mainForm.children.ScrollBar
  local slider=bar:GetChildUnchecked('__Slider')
  local thumb=slider and slider:GetChildUnchecked('__Button')
  assert(slider and thumb,'native scrollbar hierarchy was not instantiated from resource references')
  assert(slider.parent==bar and thumb.parent==slider,'native scrollbar instance has the wrong parent')
  return bar,slider,thumb
end
local function viewport()
  local value=mainForm.children.Page.values.value or ''
  local first,total=value:match('(%d+)%s*/%s*(%d+)%s*$')
  return tonumber(first),tonumber(total)
end
local function renderCount()
  local count=0;for _,value in ipairs(logs) do if value:find('CBRETURN|RENDER|',1,true)==1 then count=count+1 end end
  return count
end
local function noRenderFailure()
  for _,value in ipairs(logs) do assert(value~='CBRETURN|RENDER_FAILED','scroll fixture hit caught rendering failure') end
end
local function footerGeometry()
  local w=mainForm.children
  assert(not w.Previous and not w.Next and not w.UnreadNotice,'deleted paging buttons or unread footer remain in the generated hierarchy')
  local function separate(first,second)
    local a,b=w[first],w[second]
    if not a:IsVisibleEx() or not b:IsVisibleEx() then return end
    local p,q=a.placement,b.placement
    assert(p.posX+p.sizeX<=q.posX+1 or q.posX+q.sizeX<=p.posX+1 or p.posY+p.sizeY<=q.posY+1 or q.posY+q.sizeY<=p.posY+1,first..' overlaps '..second)
  end
  for _,name in ipairs({'Page','ReaderUnread','ScrollTop','ScrollBottom'}) do
    local item=w[name];local p=item.placement
    if item:IsVisibleEx() then
      assert(p.posX>=0 and p.posY>=0 and p.posX+p.sizeX<=mainForm.placement.sizeX+1 and p.posY+p.sizeY<=mainForm.placement.sizeY+1,'footer/scroll control leaves frame: '..name)
      separate(name,'ResizeHandle');separate(name,'ResizeGrip')
    end
  end
  separate('Page','ReaderUnread')
  separate('Page','ScrollBottom');separate('ReaderUnread','ScrollBottom')
  for _,name in ipairs({'Title','BrandGlyph','BrandSubtitle','Clear','Compose','Settings','Compact','Status','ViewAll'}) do
    separate('ReaderUnread',name)
  end
  if w.Page:IsVisibleEx() then
    local caption=w.Page.values.value or ''
    local font=tonumber((w.Page.format or ''):match("fontsize='([%d.]+)'"))
    local units,at=0,1
    while at<=#caption do
      if caption:byte(at)>=129 and caption:byte(at)<=254 and at<#caption then units=units+1;at=at+2
      else units=units+0.5;at=at+1 end
    end
    assert(font and w.Page.placement.sizeX>=font*units,'footer page caption cannot fit')
    assert(w.Page.placement.posX<=20,'page/category caption did not reclaim the left footer space')
    assert(not caption:find(__UNREAD_PREFIX__,1,true),'unread notification is still embedded in the muted page caption')
    if not w.ComposePanel:IsVisibleEx() then
      assert(mainForm.placement.sizeY-w.Page.placement.posY<=math.max(32,font+12),'footer retained an oversized empty paging-button reserve')
    end
  end
  if w.ReaderUnread:IsVisibleEx() then
    local notice=w.ReaderUnread
    local caption=notice.values.button_label or ''
    assert(caption:sub(1,#__UNREAD_PREFIX__)==__UNREAD_PREFIX__,'header shortcut lost its explicit new-message caption')
    local count=tonumber(caption:sub(#__UNREAD_PREFIX__+1))
    assert(count and count>=0 and count<=512,'header shortcut has an invalid unread count')
    assert((notice.textAttributes.color=='0xFFFFD166')==(count>0),'header shortcut attention color does not match unread state')
    local font=tonumber(notice.textAttributes.fontsize)
    assert(font and font>=15 and notice.placement.sizeX>=font*(4+#tostring(count)*0.6)+10,'header unread caption cannot fit its current count')
    if w.ReaderStatus.visible then
      assert(notice.placement.posY==w.Compose.placement.posY and notice.placement.posX+notice.placement.sizeX<=w.Compose.placement.posX,'compact new-message shortcut overlaps compose')
      separate('ReaderUnread','ReaderStatus');separate('ReaderUnread','ReaderTools')
    else assert(notice.placement.posY==w.Clear.placement.posY and notice.placement.posX+notice.placement.sizeX<=w.Clear.placement.posX,'new-message shortcut is not directly before Clear in the header action row') end
  end
end
local function geometry()
  footerGeometry()
  local bar,slider,thumb=controls()
  local p,q,t=bar.placement,slider.placement,thumb.placement
  assert(p.posX>mainForm.placement.sizeX*0.9,'scrollbar is not at the right edge')
  assert(q.posX==0 and q.posY==0 and q.sizeX==p.sizeX and q.sizeY==p.sizeY,'native track did not stretch with its parent')
  assert(t.posX==0 and t.sizeX==q.sizeX,'native thumb did not follow track width')
  assert(t.sizeY>0 and t.sizeY<=q.sizeY,'native thumb exceeds its track')
  assert(t.posY>=0 and t.posY+t.sizeY<=q.sizeY,'native thumb leaves its moving range')
  if bar:IsVisibleEx() then
    assert(slider:IsVisibleEx() and thumb:IsVisibleEx(),'visible bar lost its native track or thumb')
    if q.sizeY>1 then assert(t.sizeY<q.sizeY,'scrollable history has no thumb travel') end
    local w=mainForm.children
    assert(w.ScrollTop.placement.posY+w.ScrollTop.placement.sizeY<=p.posY+1,'top arrow overlaps track')
    local down=w.ScrollBottom
    assert(w.ScrollTop:IsVisibleEx() and down:IsVisibleEx(),'scrollable history lost its symmetric navigation arrows')
    assert(w.ScrollTop.values.button_label=='^' and down.values.button_label=='v','scroll arrows lost their direction captions')
    assert(p.posY+p.sizeY<=down.placement.posY+1,'native track overlaps bottom arrow')
    assert(down.placement.posY+down.placement.sizeY<=w.Page.placement.posY+1,'bottom arrow overlaps footer')
    for index=1,32 do
      local line=w['Line'..index]
      if line:IsVisibleEx() then
        local r=line.placement
        assert(r.posX+r.sizeX<=p.posX+1,'chat text enters the scrollbar or arrow column')
        assert(r.posY+r.sizeY<=w.Page.placement.posY+1,'chat text enters the footer')
      end
    end
    local first,total=viewport();assert(total==80,'scroll fixture unexpectedly reflowed short messages')
    assert(slider.stepsCount>=1 and slider:GetPos()==first-1,'native slider position and visible rows differ')
    assert(t.sizeY==thumb.resourceDescriptor.metadata.placement.sizeY,'script changed protected native thumb height')
    assert(not thumb.forbiddenPlacement,'script attempted a protected thumb placement')
  else
    assert(not slider:IsVisibleEx() and not thumb:IsVisibleEx(),'hidden bar leaked a child')
  end
  noRenderFailure()
end
local function dragTo(position)
  local _,slider=controls()
  slider:SetPos(position)
  reactions.reader_scroll_changed{widget=slider}
end
for _,realScale in ipairs({1,2}) do
  for _,font in ipairs({22,30}) do
    for _,size in ipairs({{420,170},{490,240},{700,390},{875,600}}) do
      fresh(size[1],size[2],80,realScale,font);geometry()
      local _,slider=controls()
      local first,total=viewport();assert(first>1 and slider:GetPos()==slider.stepsCount,'initial view is not latest')
      reactions.reader_wheel_up();assert(viewport()==first-1,'wheel up did not show the previous row');geometry()
      reactions.reader_wheel_down();assert(viewport()==first,'wheel down did not restore the latest row')
      dragTo(0);assert(viewport()==1,'dragging to top did not show the first row');geometry()
      local before=renderCount();reactions.reader_wheel_up();assert(renderCount()==before and viewport()==1,'top wheel boundary rerendered or moved')
      dragTo(math.floor(slider.stepsCount/2));local middle=viewport();assert(middle==slider:GetPos()+1,'middle drag did not update visible rows');geometry()
      click('ScrollTop');assert(viewport()==1,'top arrow did not reach the oldest row');geometry();dragTo(2);assert(viewport()==3,'top-arrow navigation blocked slider drag')
      click('ScrollBottom');assert(viewport()==slider.stepsCount+1,'bottom arrow did not reach the newest viewport');geometry();dragTo(1);assert(viewport()==2,'bottom-arrow navigation blocked slider drag')
      dragTo(slider.stepsCount);assert(viewport()==slider:GetPos()+1,'scrollbar drag to the end failed to show latest rows');geometry()
      before=renderCount();reactions.reader_wheel_down();assert(renderCount()==before,'bottom wheel boundary rerendered')
      click('Settings');local bar=controls();geometry()
      if bar:IsVisibleEx() then
        local card=mainForm.children.SettingsPanel.placement
        assert(bar.placement.posY>=card.posY+card.sizeY,'scrollbar overlays expanded settings')
      end
      click('ThemeSelect');assert(not bar:IsVisibleEx(),'theme menu leaked a scrollbar')
      local hidden=renderCount();slider:SetPos(0);reactions.reader_scroll_changed{widget=slider}
      assert(renderCount()==hidden,'hidden slider changed reading state')
      click('ThemeSelect');click('Settings');geometry()
      click('Compose');geometry();local card=mainForm.children.ComposePanel.placement
      if bar:IsVisibleEx() then assert(bar.placement.posY+bar.placement.sizeY<=card.posY,'scrollbar enters composer') end
      click('Compose');geometry()
      local oldSlider=slider;fresh(size[1],size[2],80,realScale,font)
      before=renderCount();reactions.reader_scroll_changed{widget=oldSlider};reactions.reader_scroll_changed{};reactions.reader_scroll_changed(nil)
      assert(renderCount()==before,'stale or malformed scroll reaction changed current rows')
    end
  end
end
-- Increasing only height must lengthen the actual internal track and update
-- the visible fraction, not leave a 220px template floating in the new frame.
fresh(700,240,80);local _,slider,thumb=controls();local shortTrack=slider.placement.sizeY;local shortThumb=thumb.placement.sizeY
fresh(700,600,80);local _,tallSlider,tallThumb=controls();geometry()
assert(tallSlider.placement.sizeY>shortTrack and tallThumb.placement.sizeY==shortThumb,'track must grow without resizing the protected thumb')
-- Scripted SetPos is silent per SDK. Inject synchronous and delayed echoes as
-- defensive cases: neither can recurse forever or move the selected viewport.
local echoCount,queued=0,{}
local originalPos,originalSteps=tallSlider.SetPos,tallSlider.SetStepsCount
local function echoed(self)
  echoCount=echoCount+1;assert(echoCount<50,'scroll synchronization entered reaction loop')
  reactions.reader_scroll_changed{widget=self};queued[#queued+1]=self
end
function tallSlider:SetPos(value) originalPos(self,value);echoed(self) end
function tallSlider:SetStepsCount(value) originalSteps(self,value);echoed(self) end
click('ScrollTop');assert(viewport()==1,'synchronous native echo changed intended scroll target')
local before=renderCount()
for _,value in ipairs(queued) do reactions.reader_scroll_changed{widget=value} end
assert(renderCount()==before and viewport()==1,'delayed native echo rerendered or moved rows')
geometry()
for _,total in ipairs({0,1,2}) do
  fresh(700,390,total);local bar,slider,thumb=controls()
  assert(not bar:IsVisibleEx() and not slider:IsVisibleEx() and not thumb:IsVisibleEx() and not mainForm.children.ScrollTop:IsVisibleEx() and not mainForm.children.ScrollBottom:IsVisibleEx(),'fitting chat exposed scrollbar templates or arrows')
end
-- The persistent header shortcut advertises the same count as the compact
-- strip, keeps a stable three-digit slot, and reaches the oldest unread body.
for _,width in ipairs({420,700,875}) do
  fresh(width,390,80);click('ScrollTop')
  local notice=mainForm.children.ReaderUnread
  local stableWidth=notice.placement.sizeX
  assert(notice:IsVisibleEx() and notice.values.button_label==__UNREAD_PREFIX__..'0','zero unread count lost its persistent header shortcut')
  CBReturnData.rows[#CBReturnData.rows+1]={id='scroll-81',channel=77,who='',orig='',zh=hex('message-81')}
  CBReturnData.revision='scroll-unread-'..width;assert(loadfile(__BRIDGE__))()
  assert(notice:IsVisibleEx() and notice.values.button_label==__UNREAD_PREFIX__..'1','historical arrival lost its clickable header count')
  assert(notice.placement.sizeX==stableWidth,'first unread arrival moved the header action row')
  footerGeometry()
  click('Settings');assert(not notice:IsVisibleEx(),'settings leaked the header unread action');click('Settings')
  assert(notice:IsVisibleEx(),'closing settings lost retained unread state')
  click('ReaderTools');assert(not notice:IsVisibleEx(),'reader modal leaked the header unread action');click('ReaderClose')
  assert(notice:IsVisibleEx(),'closing reader modal lost retained unread state')
  click('Compact');assert(not notice:IsVisibleEx(),'compact panel leaked the expanded unread action')
  assert((mainForm.children.Title.format or ''):find("color='0xFFFFD166'",1,true),'compact unread title is not bright')
  click('Compact');click('ReaderUnread')
  local unreadVisible=false
  for index=1,32 do local line=mainForm.children['Line'..index];unreadVisible=unreadVisible or line.visible and (line.values.value or '')=='message-81' end
  assert(unreadVisible,'header unread action did not show the unread message')
  assert(notice:IsVisibleEx() and notice.values.button_label==__UNREAD_PREFIX__..'0','reading the only unread row did not restore the zero-count header shortcut')
  footerGeometry();click('ScrollTop')
  for index=82,209 do CBReturnData.rows[#CBReturnData.rows+1]={id='scroll-'..index,channel=77,who='',orig='',zh=hex('message-'..index)} end
  CBReturnData.revision='scroll-unread-large-'..width;assert(loadfile(__BRIDGE__))()
  assert(notice.values.button_label==__UNREAD_PREFIX__..'128','three-digit unread count was not retained on older history')
  assert(notice.placement.sizeX==stableWidth,'three-digit unread count resized the header action row')
  footerGeometry();click('ReaderUnread')
  unreadVisible=false
  local latestVisible=false
  for index=1,32 do
    local line=mainForm.children['Line'..index]
    unreadVisible=unreadVisible or line.visible and (line.values.value or '')=='message-82'
    latestVisible=latestVisible or line.visible and (line.values.value or '')=='message-209'
  end
  assert(unreadVisible and not latestVisible,'unread action did not position the oldest unread message')
  local remaining=tonumber((notice.values.button_label or ''):sub(#__UNREAD_PREFIX__+1))
  assert(remaining and remaining>0 and remaining<128,'visible unread rows were not acknowledged after navigation')
  footerGeometry()
end
fresh(875,900,80)
local tallCount=0
for index=1,32 do if mainForm.children['Line'..index].visible then tallCount=tallCount+1 end end
assert(tallCount>12,'tall reader did not use the additional body slots')
for index=1,32 do
  local line=mainForm.children['Line'..index]
  if line.visible then assert(line.placement.posY+line.placement.sizeY<=mainForm.placement.sizeY+1,'tall reader row leaves the frame') end
end
print('PASS: native scrollbar hierarchy, inherited visibility, partial placements and BOTH stretching, right edge geometry across 1x/2x and 420..875px, font22/30 compact left footer and persistent bright header unread bounds/count/first-unread action, 32-row expanded viewport, symmetric top/bottom arrows clear of track/footer/resize corner, proportional thumbs including short tracks, lossless slider/page transitions and wheel/top/end limits, settings/composer bounds, stale reactions and bounded synchronous/asynchronous echoes')
'''



STATUS_HARNESS = r'''
-- An active assistant needs enabled capture, a game receipt and fresh data.
local clockMs,sequence=1796083200000,0
local function hex(value) return (value:gsub('.',function(c) return string.format('%02X',c:byte()) end)) end
local function click(name)
  local w=mainForm.children
  if name=='Settings' and not w.Settings:IsVisibleEx() and w.ReaderStatus:IsVisibleEx() then
    local closing=w.FontDown:IsVisibleEx()
    assert(w.ReaderTools:IsVisibleEx(),'compact settings lost its More entry')
    reactions.button_click{widget=w.ReaderTools}
    assert(w.Settings:IsVisibleEx() and w.ReaderClose:IsVisibleEx(),'More lost the settings/close actions')
    if closing then reactions.button_click{widget=w.ReaderClose};return end
  end
  reactions.button_click{widget=w[name]}
end
local function status()
  local w=mainForm.children
  if w.ReaderStatus:IsVisibleEx() then
    local geometry=copy(mainForm.placement)
    local owner,dataOwner,page=mainForm,CBReturnData,w.Page.values.value
    local settingsOpen,composeOpen=w.FontDown:IsVisibleEx(),w.ComposeInput:IsVisibleEx()
    assert(w.ReaderStatus.placement.sizeX>=24 and w.ReaderStatus.placement.sizeY>=24,'compact status entry is too small')
    click('ReaderStatus')
    assert(w.ReaderInput:IsVisibleEx() and w.ReaderClose:IsVisibleEx(),'compact status did not open readable detail and close actions')
    local result=w.ReaderInput:GetText()
    assert(type(result)=='string' and result:find('v'..__ADDON_VERSION__,1,true),'compact detail lost its packaged version')
    click('ReaderClose')
    assert(mainForm==owner and CBReturnData==dataOwner and w.Page.values.value==page,'compact status detail changed the reader owner or history page')
    assert(w.FontDown:IsVisibleEx()==settingsOpen and w.ComposeInput:IsVisibleEx()==composeOpen,'compact status detail did not return to its prior card')
    for _,key in ipairs({'posX','posY','sizeX','sizeY'}) do assert(mainForm.placement[key]==geometry[key],'compact status detail changed reader geometry: '..key) end
    return result
  end
  local result={}
  for index=1,8 do
    local item=w[index==1 and 'Status' or ('Status'..index)]
    if item.visible then result[#result+1]=item.values.value or '' end
  end
  return table.concat(result)
end
local function has(value) return status():find(value,1,true)~=nil end
local function expect(value) assert(has(value),'missing status text: '..hex(value)..' in '..hex(status())) end
local function absent(value) assert(not has(value),'unexpected status text: '..hex(value)..' in '..hex(status())) end
local function statusColor()
  local w=mainForm.children
  if w.ReaderStatus:IsVisibleEx() then return w.ReaderStatus.textAttributes.color:match('^0xFF(%x%x%x%x%x%x)$') end
  return (w.Status.format or ''):match("color='0xFF(%x%x%x%x%x%x)'")
end
local function red()
  local color=statusColor()
  assert(color,'status has no explicit color')
  local r,g,b=tonumber(color:sub(1,2),16),tonumber(color:sub(3,4),16),tonumber(color:sub(5,6),16)
  assert(r>=200 and r-g>=40 and r-b>=40,'inactive/unconfirmed status is not red: '..color)
end
local function active()
  expect(__STATUS_ACTIVE__)
  absent(__STATUS_NOT_STARTED__);absent(__STATUS_WAIT_CONNECTION__);absent(__STATUS_UNCONFIRMED__)
end
local function inactive(value) expect(value);absent(__STATUS_ACTIVE__);red() end
local function serviceNotice(value)
  expect(value);absent(__STATUS_ACTIVE__);absent(__STATUS_UNCONFIRMED__);absent(__STATUS_WAIT_CONNECTION__)
  assert(statusColor()==(mainForm.children.ReaderStatus:IsVisibleEx() and 'FFD391' or 'FFB45C'),'translation service issue was colored as a broken helper connection')
end
local function fresh(options)
  options=options or {};sequence=sequence+1;clockMs=1796083200000;avatarSections={}
  saved={showInput=true,fontSize=22,showOriginal=false,showNickname=false,showChannel=false,theme='native',inlineVersion=1,displayVersion=5,
    windowWidth=options.width or 700,windowHeight=options.height or 420,partX=0.02,partY=0.12}
  CBReturnComposeMemory=nil;mainForm=__FORM__
  common.GetLocalDateTimeMs=function() return clockMs end
  common.GetLocalDateTime=nil;common.GetMsFromDateTime=nil
  if options.clock=='fallback' or options.clock=='throw-fallback' then
    if options.clock=='throw-fallback' then common.GetLocalDateTimeMs=function() error('primary clock unavailable') end
    else common.GetLocalDateTimeMs=nil end
    common.GetLocalDateTime=function() return {fixtureDate=true} end
    common.GetMsFromDateTime=function(value) assert(value.fixtureDate,'fallback lost native date value');return clockMs end
  elseif options.clock=='missing' then common.GetLocalDateTimeMs=nil
  elseif options.clock=='throw' then common.GetLocalDateTimeMs=function() error('clock unavailable') end end
  local rows={};for index=1,50 do rows[index]={id='status-'..index,channel=77,who='',orig='',zh=hex('message-'..index)} end
  CBReturnData={revision='status-'..sequence,rowOrder='oldest-first',rows=rows,capture=true,assistantConnected=true,
    auto=false,refreshSeconds=3,publishedAtMs=clockMs,processingStartedAtMs=clockMs-5000,
    queueState='processing',queueCount=2,queueCapacity=200,oldestWaitSeconds=17}
  if options.confirmedClock then
    CBReturnData.gameClockConfirmed=true
    CBReturnData.gamePublishedAtMs=clockMs+(options.clockOffset or 0)
  end
  for key,value in pairs(options.fields or {}) do CBReturnData[key]=value end
  if options.omitTimestamp then CBReturnData.publishedAtMs=nil end
  if options.omitGameTimestamp then CBReturnData.gamePublishedAtMs=nil end
  if options.omitConnected then CBReturnData.assistantConnected=nil end
  if options.clockOffset then clockMs=clockMs+options.clockOffset end
  if options.age then clockMs=clockMs+options.age end
  assert(loadfile(__BRIDGE__))()
  for _,value in ipairs(logs) do assert(value~='CBRETURN|RENDER_FAILED','status fixture hit a caught render error') end
end
local function tick(count,delta)
  for index=1,count or 1 do clockMs=clockMs+(delta or 0);events.EVENT_SECOND_TIMER() end
end
local function waitFor(seconds) expect(__STATUS_OLDEST__..seconds..__STATUS_SECONDS__) end
local function processingFor(seconds) expect(__STATUS_USED__..seconds..__STATUS_SECONDS__) end
fresh();active();waitFor(17);processingFor(5)
expect(__STATUS_TITLE__);expect(__STATUS_RESIZE__);absent('Alt')
absent(__STATUS_ETA__);absent(__STATUS_REMAINING__)
tick();active();waitFor(18);processingFor(6)
tick(3);waitFor(21);processingFor(9)
fresh{age=5500};active();waitFor(22);processingFor(10)
tick();waitFor(23);processingFor(11)
for _,mode in ipairs({'fallback','throw-fallback'}) do fresh{clock=mode};active();tick();waitFor(18) end
for _,mode in ipairs({'missing','throw'}) do
  fresh{clock=mode};inactive(__STATUS_UNCONFIRMED__);expect(__STATUS_QUEUE_STALE__);absent(__STATUS_OLDEST__);absent(__STATUS_USED__)
end
for _,value in ipairs({false,1,'true'}) do fresh{fields={capture=value}};inactive(__STATUS_NOT_STARTED__) end
for _,value in ipairs({false,1,'true'}) do fresh{fields={assistantConnected=value}};inactive(__STATUS_WAIT_CONNECTION__) end
fresh{omitConnected=true};inactive(__STATUS_WAIT_CONNECTION__)
-- A service rejection is independent of the game-to-helper connection. A
-- paused, fresh publication does not confirm a live duplex connection, but
-- neither should it be presented as that connection failing. Expiry still
-- wins over a cached service warning.
local serviceReason=hex('fixture translation service limit')
fresh{fields={serviceState='warning',serviceMessageGbk=serviceReason}}
serviceNotice(__STATUS_CONNECTED_SERVICE__)
fresh{fields={capture=false,assistantConnected=false,serviceState='error',serviceMessageGbk=serviceReason,queueState='paused'}}
serviceNotice(__STATUS_PAUSED_SERVICE__);expect(__STATUS_QUEUE_PAUSED__)
absent(__STATUS_CONNECTED_SERVICE__)
-- A paused helper can acknowledge the game's timezone without claiming an
-- active capture session. Only its bounded clipboard capability may select
-- this independent clock anchor, and old/future anchors still expire.
local gameOffset=28800000
local pausedClock=1796083200000+gameOffset
local function pausedServiceAnchor(anchor,token,extra)
  local fields={capture=false,assistantConnected=false,gameClockConfirmed=false,
    serviceState='error',serviceMessageGbk=serviceReason,queueState='paused',
    clipboardSession=token or string.rep('a',32),clipboardGamePublishedAtMs=anchor}
  for key,value in pairs(extra or {}) do fields[key]=value end
  fresh{clockOffset=gameOffset,fields=fields}
end
pausedServiceAnchor(pausedClock);serviceNotice(__STATUS_PAUSED_SERVICE__);absent(__STATUS_CONNECTED_SERVICE__)
tick(15,1000);serviceNotice(__STATUS_PAUSED_SERVICE__)
tick(1,1000);inactive(__STATUS_UNCONFIRMED__)
pausedServiceAnchor(pausedClock-16000);inactive(__STATUS_UNCONFIRMED__)
pausedServiceAnchor(pausedClock+5001);inactive(__STATUS_UNCONFIRMED__)
pausedServiceAnchor(pausedClock,'invalid');inactive(__STATUS_UNCONFIRMED__)
pausedServiceAnchor(pausedClock,nil,{capture=true});inactive(__STATUS_UNCONFIRMED__)
fresh{fields={capture=false,assistantConnected=false,serviceState='error',serviceMessageGbk=serviceReason,queueState='paused'}}
tick(14,1000);serviceNotice(__STATUS_PAUSED_SERVICE__)
CBReturnData.publishedAtMs=clockMs;CBReturnData.revision='paused-service-still-publishing';assert(loadfile(__BRIDGE__))()
tick(14,1000);serviceNotice(__STATUS_PAUSED_SERVICE__)
tick(2,1000);inactive(__STATUS_UNCONFIRMED__)
fresh{fields={assistantConnected=false,serviceState='warning',serviceMessageGbk=serviceReason}}
inactive(__STATUS_WAIT_CONNECTION__)
fresh{fields={capture=false,serviceState='error',serviceMessageGbk='GG'}}
inactive(__STATUS_NOT_STARTED__)
fresh{omitTimestamp=true};inactive(__STATUS_UNCONFIRMED__)
for _,invalid in ipairs({0,-1,1.25,'1796083200000',true,math.huge,0/0,9007199254740992}) do
  fresh{fields={publishedAtMs=invalid}};inactive(__STATUS_UNCONFIRMED__)
  expect(__STATUS_QUEUE_STALE__);absent(__STATUS_OLDEST__);absent(__STATUS_USED__)
end
fresh{fields={publishedAtMs=1796083205000,processingStartedAtMs=0}};active()
fresh{fields={publishedAtMs=1796083205001,processingStartedAtMs=0}};inactive(__STATUS_UNCONFIRMED__)
-- The boundary is inclusive; only a strictly older snapshot expires.
for _,case in ipairs({{2,15},{3,15},{30,40},{60,70}}) do
  fresh{fields={refreshSeconds=case[1]}};tick(case[2]);active()
  tick();inactive(__STATUS_UNCONFIRMED__);expect(__STATUS_QUEUE_STALE__)
  absent(__STATUS_OLDEST__);absent(__STATUS_USED__)
  local expired=status();tick(10);assert(status()==expired,'expired queue age continued counting')
end
-- Stopped/backwards clocks cannot grant an old publication extra life.
fresh();clockMs=clockMs+5000;tick();waitFor(22)
clockMs=clockMs-100000;tick()
local afterRollback=tonumber(status():match(__STATUS_OLDEST__..'(%d+)'..__STATUS_SECONDS__))
assert(afterRollback and afterRollback>=22,'queue age moved backwards with the game clock')
tick(15);inactive(__STATUS_UNCONFIRMED__)
fresh();clockMs=clockMs+20000;tick();inactive(__STATUS_UNCONFIRMED__)
clockMs=clockMs-20000;tick();inactive(__STATUS_UNCONFIRMED__)
fresh();tick(16);inactive(__STATUS_UNCONFIRMED__)
-- An open settings panel never hides a real stale transport. The default
-- engine mock accepts calls without committing, so its watchdog stays bounded.
fresh{fields={auto=true}};click('Settings');local reloadsBefore=reloads;tick(16,1000)
inactive(__STATUS_UNCONFIRMED__);expect(__STATUS_QUEUE_STALE__)
absent(__STATUS_INTERACTION_PAUSED__);absent(__STATUS_QUEUE_SYNC_PAUSED__)
assert(reloads>reloadsBefore and reloads<=reloadsBefore+2,'settings blocked polling or bypassed the stalled-feed watchdog')
assert(mainForm.children.SettingsTitle.visible,'background polling closed the settings panel')
CBReturnData.revision='status-interaction-recovered';CBReturnData.publishedAtMs=clockMs
assert(loadfile(__BRIDGE__))();active()
-- Healthy committed receipts stay fresh during more than one lease of UI
-- work, even when input reactions occur every second. Preserve native owners.
do
  local nativeReload=common.StateReloadManagedAddon
  common.StateReloadManagedAddon=function(name)
    nativeReload(name);deliverFeedSnapshot{publishedAtMs=clockMs,gamePublishedAtMs=clockMs,gameClockConfirmed=true}
  end
  for _,context in ipairs({'settings','search','compose','history','typing','drag'}) do
    fresh{fields={auto=true}}
    local owner,dataOwner=mainForm,CBReturnData
    local input,expectedInput
    if context=='settings' then click('Settings')
    elseif context=='search' then
      if not mainForm.children.ReaderSearch:IsVisibleEx() then click('ReaderTools') end
      assert(mainForm.children.ReaderSearch:IsVisibleEx(),'search unreachable from navigation')
      click('ReaderSearch');input=mainForm.children.ReaderInput;expectedInput='unsubmitted search';input:SetText(expectedInput)
    elseif context=='compose' then
      click('Compose');input=mainForm.children.ComposeInput;expectedInput='unsubmitted draft';input:SetText(expectedInput);reactions.compose_changed()
    elseif context=='history' then click('ScrollTop')
    elseif context=='drag' then events.EVENT_DND_PICK_ATTEMPT{srcId=mainForm.children.ResizeHandle.dndId,posX=500,posY=300} end
    if input then input:SetFocus(true) end
    local before=reloads;local pageBefore=mainForm.children.Page.values.value
    for second=1,21 do
      if context=='typing' and reactions.reader_input_changed then reactions.reader_input_changed() end
      if context=='compose' then reactions.compose_changed() end
      tick(1,1000)
      -- Never open a modal over the search editline or an active drag.
      local entry=mainForm.children.ReaderStatus
      if entry:IsVisibleEx() then
        assert(entry.values.button_label==__STATUS_COMPACT_ONLINE__ and statusColor()=='79D9AE','lost live status during '..context)
      else active() end
      assert(mainForm==owner and CBReturnData==dataOwner,'feed replaced a native/data owner during '..context)
      if input then
        assert(input.visible and input:GetText()==expectedInput,'feed changed an unsubmitted '..context..' input')
        assert(input.focus==true and mainForm.children[input.name]==input,'feed changed the native editor owner/focus during '..context)
      end
    end
    assert(reloads==before+7,'UI work starved the three-second feed scheduler: '..context)
    if context=='settings' then assert(mainForm.children.SettingsTitle.visible,'feed closed settings') end
    if context=='history' then assert(mainForm.children.Page.values.value==pageBefore,'heartbeat changed the historical viewport') end
    if context=='drag' then assert(mainForm.children.ResizeHandle.picked,'feed cancelled an active resize');events.EVENT_DND_DRAG_CANCELLED() end
  end
  common.StateReloadManagedAddon=nativeReload
end
-- A stopped translator remains stopped, even when a settings panel is open.
fresh{fields={auto=true,capture=false}};click('Settings')
inactive(__STATUS_NOT_STARTED__);absent(__STATUS_INTERACTION_PAUSED__)
local stoppedColor=statusColor()
assert(stoppedColor~='FFB45C','a known stopped state was colored as a synchronization delay')
-- If an engine accepts the reload call but does not perform one, clear the
-- busy latch and retry once; later attempts require a manual refresh.
fresh();reloadsBefore=reloads;click('Refresh');assert(reloads==reloadsBefore+1,'manual refresh was not requested')
tick(12,1000);assert(reloads==reloadsBefore+2,'silent managed-reload failure left the UI permanently busy')
local retryLogged=false;for _,line in ipairs(logs) do if line=='CBRETURN|REFRESH_RETRY|feed_not_observed' then retryLogged=true end end
assert(retryLogged,'managed-reload watchdog failure was not diagnosed')
-- A persistent reader must recover after a long outage. Failed transactions
-- use a bounded watchdog plus cooldown, then resume polling without reloading
-- the display or requiring the player to reopen it.
do
  fresh{fields={auto=true}};reloadsBefore=reloads
  local originalReload=common.StateReloadManagedAddon
  local attempted={}
  common.StateReloadManagedAddon=function(name)
    attempted[#attempted+1]=clockMs
    return originalReload(name)
  end
  tick(100,1000)
  assert(#attempted>2 and #attempted<=8 and reloads==reloadsBefore+#attempted,
    'silent feed failure stopped recovery or exceeded its bounded retry rate')
  assert(attempted[2]-attempted[1]==5000,'first missed transaction did not recover within the connection lease')
  for index=3,#attempted do
    assert(attempted[index]-attempted[index-1]>=20000,'repeated outages bypassed the watchdog and cooldown')
  end
  local stalled=reloads;tick(30,1000)
  assert(reloads>stalled and reloads<=stalled+2,'cooldown did not resume bounded automatic recovery')
  local identity=CBReturnData;local recovered=0
  common.StateReloadManagedAddon=function(name)
    originalReload(name)
    recovered=recovered+1
    local revision='status-recovered-'..recovered
    local meta={};for key,value in pairs(CBReturnData) do if key~='rows' then meta[key]=value end end
    meta.revision=revision;meta.publishedAtMs=clockMs
    local rows=CBReturnData.rows;local count=#rows;local parts=math.ceil(count/16)
    local function deliver(phase,fields)
      local event={protocol=1,source='UserAddon/LB_Allods_ChatBridgeFeed',target='UserAddon/LB_Allods_ChatBridge',revision=revision,phase=phase}
      for key,value in pairs(fields) do event[key]=value end
      events.SCRIPT_LB_CHATBRIDGE_DATA(event)
    end
    deliver('begin',{meta=meta,rowCount=count,parts=parts})
    for first=1,count,16 do
      local batch={};for index=first,math.min(first+15,count) do batch[#batch+1]=rows[index] end
      deliver('rows',{first=first,rows=batch})
    end
    deliver('commit',{rowCount=count,parts=parts})
  end
  for second=1,45 do tick(1,1000);if recovered>0 then break end end
  assert(recovered==1 and CBReturnData==identity and CBReturnData.revision=='status-recovered-1',
    'a healthy feed could not recover the same persistent data owner after an outage')
  active()
  local beforeNormal=reloads;tick(3,1000)
  assert(recovered==2 and reloads==beforeNormal+1,'healthy commit did not restore the configured refresh interval')
  common.StateReloadManagedAddon=originalReload
  reloadsBefore=reloads;click('Refresh')
  assert(reloads==reloadsBefore+1,'manual refresh did not start a fresh data request after recovery')
end
-- Diagnose transport failures without logging arbitrary exception/player data,
-- querying another addon, or treating transitional engine states as failures.
do
  local nativeInfo,nativeReload=common.GetAddonInfo,common.StateReloadManagedAddon
  local nativeLoad,nativeListing=common.StateLoadManagedAddon,common.GetStateManagedAddons
  local nativeFlush=CBReturnFlushCapture
  local function countLog(prefix,first)
    local count=0
    for index=first or 1,#logs do if logs[index]:find(prefix,1,true)==1 then count=count+1 end end
    return count
  end
  local function noPrivate(first)
    for index=first,#logs do assert(not logs[index]:find('PRIVATE_FAILURE_SENTINEL',1,true),'transport diagnostic leaked exception contents') end
  end
  fresh();local before=reloads;local first=#logs+1
  local flushCalls=0
  CBReturnFlushCapture=function() flushCalls=flushCalls+1;error('PRIVATE_FAILURE_SENTINEL capture flush') end
  click('Refresh')
  assert(reloads==before+1 and flushCalls==0,'ordinary feed refresh flushed the persistent capture pairing window')
  noPrivate(first);CBReturnFlushCapture=nativeFlush

  for _,failure in ipairs({'throw','false','missing'}) do
    fresh();first=#logs+1;before=reloads
    if failure=='throw' then common.StateReloadManagedAddon=function() error('PRIVATE_FAILURE_SENTINEL reload') end
    elseif failure=='false' then common.StateReloadManagedAddon=function() return false end
    else common.StateReloadManagedAddon=nil end
    click('Refresh')
    local reason=failure=='throw' and 'control_failed' or failure=='false' and 'control_rejected' or 'control_api_missing'
    local prefix='CBRETURN|REFRESH_FEED_UNAVAILABLE|'..reason..'|state=loaded:'..ADDON_STATE_LOADED
    assert(countLog(prefix,first)==1 and reloads==before,'failed managed control was not diagnosed with its exact fixed stage: '..failure)
    click('Refresh');assert(countLog(prefix,first)==1,'identical immediate failure spammed diagnostics')
    tick(15,1000);click('Refresh');assert(countLog(prefix,first)==2,'rate-limited diagnostic never became reportable again')
    noPrivate(first);common.StateReloadManagedAddon=nativeReload
  end

  -- An unavailable direct getter may use only the exact owned entry in the
  -- official managed-addon listing. A foreign entry never authorizes control.
  fresh();before=reloads
  common.GetAddonInfo=function(name) assert(name=='UserAddon/LB_Allods_ChatBridgeFeed');return false end
  common.GetStateManagedAddons=function() return {
    {name='UserAddon/PRIVATE_FAILURE_SENTINEL',state=ADDON_STATE_LOADED},
    {name='UserAddon/LB_Allods_ChatBridgeFeed',state=ADDON_STATE_LOADED}} end
  click('Refresh');assert(reloads==before+1,'exact managed listing did not recover the missing direct getter')
  for _,failure in ipairs({'absent','throw','missing','unmanaged'}) do
    fresh();first=#logs+1;before=reloads
    common.GetStateManagedAddons=function() return {{name='UserAddon/PRIVATE_FAILURE_SENTINEL',state=ADDON_STATE_LOADED}} end
    if failure=='absent' then common.GetAddonInfo=function() return false end
    elseif failure=='throw' then common.GetAddonInfo=function() error('PRIVATE_FAILURE_SENTINEL info') end
    elseif failure=='missing' then common.GetAddonInfo=nil
    else common.GetAddonInfo=function() return {managed=false,state=ADDON_STATE_LOADED} end end
    click('Refresh')
    local reason=failure=='absent' and 'feed_not_found' or failure=='throw' and 'info_failed' or failure=='missing' and 'info_api_missing' or 'feed_unmanaged'
    assert(countLog('CBRETURN|REFRESH_FEED_UNAVAILABLE|'..reason..'|state=unknown|attempt=1',first)==1 and reloads==before,
      'missing/unmanaged feed was not diagnosed safely: '..failure)
    noPrivate(first)
  end
  common.GetAddonInfo=nativeInfo;common.GetStateManagedAddons=nativeListing
  for _,state in ipairs({ADDON_STATE_NOT_LOADED,ADDON_STATE_NOT_INITED}) do
    fresh();local loads=0;local identity,owner=CBReturnData,mainForm
    common.GetAddonInfo=function() return {managed=true,state=state} end
    common.StateLoadManagedAddon=function(name)
      assert(name=='UserAddon/LB_Allods_ChatBridgeFeed');loads=loads+1
      deliverFeedSnapshot{publishedAtMs=clockMs,gamePublishedAtMs=clockMs,gameClockConfirmed=true}
    end
    click('Refresh')
    assert(loads==1 and CBReturnData==identity and mainForm==owner,'unloaded feed did not load without replacing persistent owners')
  end
  common.StateLoadManagedAddon=nativeLoad

  local previousLoading,previousUnloading,previousReloading=ADDON_STATE_LOADING,ADDON_STATE_UNLOADING,ADDON_STATE_RELOADING
  ADDON_STATE_LOADING=719;ADDON_STATE_UNLOADING=727;ADDON_STATE_RELOADING=733
  for _,state in ipairs({ADDON_STATE_LOADING,ADDON_STATE_UNLOADING,ADDON_STATE_RELOADING}) do
    local currentState=state
    common.GetAddonInfo=function(name) assert(name=='UserAddon/LB_Allods_ChatBridgeFeed');return {managed=true,state=currentState} end
    fresh{fields={auto=true}};first=#logs+1;before=reloads
    tick(20,1000)
    assert(reloads==before and countLog('CBRETURN|REFRESH_FEED_UNAVAILABLE|state_wait|',first)>=1,'transitional engine state was controlled instead of awaited')
    for index=first,#logs do if logs[index]:find('CBRETURN|REFRESH_FEED_UNAVAILABLE|state_wait|',1,true)==1 then
      assert(logs[index]:match('|attempt=0$'),'a normal lifecycle wait consumed a control failure attempt')
    end end
    inactive(__STATUS_UNCONFIRMED__)
    common.StateReloadManagedAddon=function(name)
      nativeReload(name);deliverFeedSnapshot{publishedAtMs=clockMs,gamePublishedAtMs=clockMs,gameClockConfirmed=true}
    end
    currentState=ADDON_STATE_LOADED
    events.EVENT_ADDON_LOAD_STATE_CHANGED{name='UserAddon/Unrelated',state=ADDON_STATE_LOADED}
    assert(reloads==before,'foreign addon lifecycle event controlled the owned feed')
    events.EVENT_ADDON_LOAD_STATE_CHANGED{name='UserAddon/LB_Allods_ChatBridgeFeed',state=ADDON_STATE_LOADED}
    tick(1,1000);assert(reloads==before+1,'owned loaded-state event did not wake waiting feed transport');active()
    events.EVENT_ADDON_LOAD_STATE_CHANGED{name='UserAddon/LB_Allods_ChatBridgeFeed',state=ADDON_STATE_LOADED}
    tick(1,1000);assert(reloads==before+1,'completed loaded-state event caused a reload loop')
    common.StateReloadManagedAddon=nativeReload
  end
  ADDON_STATE_LOADING,ADDON_STATE_UNLOADING,ADDON_STATE_RELOADING=previousLoading,previousUnloading,previousReloading
  common.GetAddonInfo=nativeInfo

  -- In the real client, absent enum globals can throw rather than return nil.
  -- Their numeric identities stay opaque; only the official API may validate.
  fresh();first=#logs+1;before=reloads
  local enums={ADDON_STATE_LOADED,ADDON_STATE_NOT_LOADED,ADDON_STATE_NOT_INITED}
  ADDON_STATE_LOADED=nil;ADDON_STATE_NOT_LOADED=nil;ADDON_STATE_NOT_INITED=nil
  local oldMeta=getmetatable(_G);local strictMeta={}
  for key,value in pairs(oldMeta or {}) do strictMeta[key]=value end
  strictMeta.__index=function(table,key)
    if type(key)=='string' and key:match('^ADDON_STATE_') then error('PRIVATE_FAILURE_SENTINEL undefined enum') end
    if oldMeta and type(oldMeta.__index)=='function' then return oldMeta.__index(table,key) end
    if oldMeta and type(oldMeta.__index)=='table' then return oldMeta.__index[key] end
  end
  common.GetAddonInfo=function() return {managed=true,state=947} end
  setmetatable(_G,strictMeta);click('Refresh');setmetatable(_G,oldMeta)
  ADDON_STATE_LOADED,ADDON_STATE_NOT_LOADED,ADDON_STATE_NOT_INITED=enums[1],enums[2],enums[3]
  assert(reloads==before+1 and countLog('CBRETURN|REFRESH_FEED_UNAVAILABLE|state_opaque|state=unknown:947|attempt=1',first)==1,
    'missing strict enum constants prevented official bounded reload validation')
  noPrivate(first)

  -- One opaque-state request can report both a fixed state diagnostic and a
  -- fixed control failure. Alternating them never bypasses per-reason limits.
  fresh();first=#logs+1
  common.GetAddonInfo=function() return {managed=true,state=947} end
  common.StateReloadManagedAddon=function() error('PRIVATE_FAILURE_SENTINEL opaque reload') end
  local opaque='CBRETURN|REFRESH_FEED_UNAVAILABLE|state_opaque|state=unknown:947|'
  local failed='CBRETURN|REFRESH_FEED_UNAVAILABLE|control_failed|state=unknown:947|'
  click('Refresh');click('Refresh')
  assert(countLog(opaque,first)==1 and countLog(failed,first)==1,'alternating fixed failure reasons bypassed the diagnostic rate limit')
  tick(14,1000);click('Refresh')
  assert(countLog(opaque,first)==1 and countLog(failed,first)==1,'opaque/control diagnostic repeated before its own 15-second window')
  tick(1,1000);click('Refresh')
  assert(countLog(opaque,first)==2 and countLog(failed,first)==2,'per-reason diagnostic did not recover after 15 seconds')
  noPrivate(first)
  common.GetAddonInfo=nativeInfo;common.StateReloadManagedAddon=nativeReload
  common.StateLoadManagedAddon=nativeLoad;common.GetStateManagedAddons=nativeListing;CBReturnFlushCapture=nativeFlush
end
clockMs=clockMs+16000;assert(loadfile(__BRIDGE__))();inactive(__STATUS_UNCONFIRMED__)
CBReturnData.publishedAtMs=clockMs;CBReturnData.revision='status-new-heartbeat'
assert(loadfile(__BRIDGE__))();active()
-- Explicit helper acknowledgement uses the game's own clock domain, not a
-- guessed fixed timezone correction. Processing start remains in UTC.
for _,offset in ipairs({28800000,-19800000}) do
  fresh{confirmedClock=true,clockOffset=offset};active();waitFor(17);processingFor(5)
  tick();active();waitFor(18);processingFor(6)
  fresh{confirmedClock=true,clockOffset=offset,age=5500};active();waitFor(22);processingFor(10)
  for _,mode in ipairs({'fallback','throw-fallback'}) do
    fresh{confirmedClock=true,clockOffset=offset,clock=mode};active();tick();waitFor(18);processingFor(6)
  end
  for _,mode in ipairs({'missing','throw'}) do
    fresh{confirmedClock=true,clockOffset=offset,clock=mode};inactive(__STATUS_UNCONFIRMED__)
  end
  -- Retained chat rows or a timestamp alone cannot confirm an offset clock.
  fresh{clockOffset=offset,fields={gamePublishedAtMs=1796083200000+offset}}
  inactive(__STATUS_UNCONFIRMED__);expect(__STATUS_QUEUE_STALE__)
  for _,invalid in ipairs({false,1,'true'}) do
    fresh{clockOffset=offset,fields={gameClockConfirmed=invalid,gamePublishedAtMs=1796083200000+offset}}
    inactive(__STATUS_UNCONFIRMED__)
  end
  fresh{confirmedClock=true,clockOffset=offset,omitGameTimestamp=true};inactive(__STATUS_UNCONFIRMED__)
  fresh{confirmedClock=true,clockOffset=offset,omitTimestamp=true};inactive(__STATUS_UNCONFIRMED__)
  fresh{confirmedClock=true,clockOffset=offset,fields={capture=false}}
  inactive(__STATUS_NOT_STARTED__);absent(__STATUS_USED__);absent(__STATUS_OLDEST__)
  fresh{confirmedClock=true,clockOffset=offset,fields={assistantConnected=false}}
  inactive(__STATUS_WAIT_CONNECTION__)
  local future=1796083200000+offset
  fresh{confirmedClock=true,clockOffset=offset,fields={gamePublishedAtMs=future+5000}};active()
  fresh{confirmedClock=true,clockOffset=offset,fields={gamePublishedAtMs=future+5001}}
  inactive(__STATUS_UNCONFIRMED__)
  -- A cached acknowledgement has the same finite lease, even after reload.
  fresh{confirmedClock=true,clockOffset=offset,age=15000};active()
  tick();inactive(__STATUS_UNCONFIRMED__)
  clockMs=clockMs+1000;assert(loadfile(__BRIDGE__))();inactive(__STATUS_UNCONFIRMED__)
  fresh{confirmedClock=true,clockOffset=offset,age=16000};inactive(__STATUS_UNCONFIRMED__)
  assert(loadfile(__BRIDGE__))();inactive(__STATUS_UNCONFIRMED__)
  fresh{confirmedClock=true,clockOffset=offset};clockMs=clockMs+20000;tick()
  inactive(__STATUS_UNCONFIRMED__)
  clockMs=clockMs-20000;tick();inactive(__STATUS_UNCONFIRMED__)
  fresh{confirmedClock=true,clockOffset=offset};clockMs=clockMs+6000;tick();waitFor(23)
  clockMs=clockMs-100000;tick();waitFor(23);tick(15);inactive(__STATUS_UNCONFIRMED__)
end
-- A malformed acknowledged anchor fails closed even when legacy UTC happens
-- to match; unacknowledged legacy snapshots keep their old bounded behaviour.
for _,invalid in ipairs({0,-1,1.25,'1796083200000',true,math.huge,0/0,9007199254740992}) do
  fresh{confirmedClock=true,fields={gamePublishedAtMs=invalid}}
  inactive(__STATUS_UNCONFIRMED__);expect(__STATUS_QUEUE_STALE__)
  fresh{confirmedClock=true,fields={publishedAtMs=invalid}};inactive(__STATUS_UNCONFIRMED__)
end
fresh{fields={gameClockConfirmed=false,gamePublishedAtMs=0}};active()
fresh{confirmedClock=true,omitGameTimestamp=true};inactive(__STATUS_UNCONFIRMED__)
-- Every load sends a clock receipt immediately. Auto reload at three seconds
-- must not starve the five-second heartbeat or require chat traffic.
local function expectedHeartbeat(enabled)
  return 'CBRETURN|HEARTBEAT|'..CBReturnData.revision..'|'..enabled..'|'..string.format('%.0f',clockMs)
end
for iteration=1,4 do
  fresh{clockOffset=28800000,fields={auto=true}}
  assert(logs[#logs]==expectedHeartbeat('1'),'sub-five-second reload lost its immediate clock heartbeat')
  tick(2)
end
fresh{confirmedClock=true,clockOffset=-19800000}
assert(logs[#logs]==expectedHeartbeat('1'),'negative-offset clock heartbeat was not an exact integer')
local lastHeartbeat=logs[#logs]
tick(4,1000);assert(logs[#logs]==lastHeartbeat,'periodic heartbeat fired before five seconds')
tick(1,1000);assert(logs[#logs]==expectedHeartbeat('1'),'periodic heartbeat did not refresh its game clock sample')
for _,mode in ipairs({'missing','throw'}) do
  fresh{clock=mode}
  assert(logs[#logs]=='CBRETURN|HEARTBEAT|'..CBReturnData.revision..'|1|0','unavailable clock did not use a safe zero sample')
end
for _,invalid in ipairs({false,1,'true'}) do
  fresh{fields={capture=invalid}}
  assert(logs[#logs]==expectedHeartbeat('0'),'heartbeat treated a non-true capture flag as enabled')
end
fresh{fields={queueState='idle',queueCount=0,processingStartedAtMs=0}}
active();expect(__STATUS_QUEUE_IDLE__);absent(__STATUS_OLDEST__);absent(__STATUS_USED__)
for _,invalid in ipairs({0,-1,1.25,'1796083195000',true,math.huge,1796083200001}) do
  fresh{fields={processingStartedAtMs=invalid}};active();absent(__STATUS_USED__)
end
fresh{fields={queueState='waiting',processingStartedAtMs=1796083195000}};active();absent(__STATUS_USED__)
fresh{fields={queueCount=0}};active();processingFor(5);absent(__STATUS_OLDEST__)
fresh{fields={oldestWaitSeconds=359999,processingStartedAtMs=1795723201000}}
active();waitFor(359999);processingFor(359999);tick();waitFor(359999);processingFor(359999)

-- A second timer changes only the individual status rows, without reflowing chat or controls.
local function guardedTicks(count)
  local writes,statusWrites=0,0
  local methods={'SetPlacementPlain','SetFormat','SetVariant','SetVal','Show','SetTextAttributes'}
  for name,value in pairs(mainForm.children) do
    for _,method in ipairs(methods) do
      local original=value[method]
      if original then value[method]=function(self,...)
        if name:match('^Status%d*$') then statusWrites=statusWrites+1 else writes=writes+1 end
        return original(self,...)
      end end
    end
  end
  local pageBefore=mainForm.children.Page.values.value
  local reloadsBefore=reloads
  tick(count)
  assert(writes==0,'status timer mutated reading/controls/layout')
  assert(statusWrites>=count,'status did not update every second')
  assert(mainForm.children.Page.values.value==pageBefore,'status timer moved the selected history page')
  assert(reloads==reloadsBefore,'auto=false with no control request unexpectedly polled a feed')
end
fresh();guardedTicks(3);waitFor(20);processingFor(8)
fresh();click('ScrollTop');guardedTicks(3)
fresh();click('Settings');guardedTicks(3)
fresh();events.EVENT_DND_PICK_ATTEMPT{srcId=mainForm.children.ResizeHandle.dndId,posX=500,posY=300}
assert(mainForm.children.ResizeHandle.picked,'status drag fixture did not pick the resize corner')
guardedTicks(3);events.EVENT_DND_DRAG_CANCELLED()
for _,width in ipairs({420,490,700,875}) do
  fresh{width=width};active()
  local w=mainForm.children
  local function statusBounds()
    if w.ReaderStatus:IsVisibleEx() then
      local buttons={};local bottom=0
      for name,item in pairs(w) do
        if item.resourceType=='WidgetButton' and item:IsVisibleEx() then
          local p=item.placement
          assert(p.posX>=0 and p.posY>=0 and p.sizeX>0 and p.sizeY>0 and p.posX+p.sizeX<=mainForm.placement.sizeX+1 and p.posY+p.sizeY<=mainForm.placement.sizeY+1,'compact status control escapes frame: '..name)
          for _,other in ipairs(buttons) do
            local q=other.placement
            assert(p.posX+p.sizeX<=q.posX+1 or q.posX+q.sizeX<=p.posX+1 or p.posY+p.sizeY<=q.posY+1 or q.posY+q.sizeY<=p.posY+1,'compact status controls overlap: '..name..'/'..other.name)
          end
          buttons[#buttons+1]=item
        end
      end
      for _,name in ipairs({'ReaderStatus','ReaderUnread','Compose','ReaderTools'}) do
        local item=w[name]
        if item:IsVisibleEx() then bottom=math.max(bottom,item.placement.posY+item.placement.sizeY) end
      end
      for index=1,8 do assert(not w[index==1 and 'Status' or ('Status'..index)]:IsVisibleEx(),'compact status leaked an inline row') end
      assert(status():find(__STATUS_ACTIVE__,1,true),'compact status detail lost the active connection state')
      return bottom
    end
    local bottom,rows=0,0
    for index=1,8 do
      local item=w[index==1 and 'Status' or ('Status'..index)]
      if item.visible then
        local p=item.placement;local value=item.values.value or ''
        assert(value~='' and not value:find('\n',1,true) and not item.ellipsis,'status row lost text or contains multiple physical lines')
        assert(p.posY>=bottom and p.posY>=w.Title.placement.posY+w.Title.placement.sizeY-1,'status rows overlap one another or the title')
        assert(p.posY>=w.Compact.placement.posY+w.Compact.placement.sizeY-1,'status overlaps a responsive header action row')
        assert(p.sizeY>=tonumber(item.format:match("fontsize='([%d.]+)'")),'status row clips its readable font')
        bottom=p.posY+p.sizeY;rows=rows+1
      end
    end
    assert(rows>=2,'connection/timing hints were not split into separate status widgets')
    return bottom
  end
  local bottom=statusBounds()
  tick();bottom=statusBounds();active()
  for _,name in ipairs({'ViewAll','ReaderAllChannels'}) do if w[name]:IsVisibleEx() then assert(w[name].placement.posY>=bottom-1,'status overlaps navigation: '..name) end end
  for index=1,32 do local line=w['Line'..index];if line.visible then assert(line.placement.posY>=bottom-1,'status overlaps chat rows') end end
  click('Settings');bottom=statusBounds()
  assert(w.SettingsPanel.placement.posY>=bottom-1,'status overlaps settings')
end
-- Compact status stays one-line across an entire lease and expires live.
for _,width in ipairs({420,490}) do
  fresh{width=width,height=337}
  local w=mainForm.children
  assert(w.ReaderStatus:IsVisibleEx() and w.ReaderStatus.values.button_label==__STATUS_COMPACT_ONLINE__,'compact reader did not start with its online summary')
  local owner,dataOwner=mainForm,CBReturnData
  local geometry,page=copy(mainForm.placement),w.Page.values.value
  for second=1,16 do
    tick(1,1000)
    for index=1,8 do assert(not w[index==1 and 'Status' or ('Status'..index)]:IsVisibleEx(),'compact timer revived an inline status row') end
    assert(w.ReaderStatus.values.button_label==(second<=15 and __STATUS_COMPACT_ONLINE__ or __STATUS_COMPACT_UNCONFIRMED__),'compact status did not change at the freshness lease boundary')
    assert(mainForm==owner and CBReturnData==dataOwner and w.Page.values.value==page,'compact status timer moved the reader or its native owner')
    for _,key in ipairs({'posX','posY','sizeX','sizeY'}) do assert(mainForm.placement[key]==geometry[key],'compact status timer relaid out the reader: '..key) end
  end
  expect(__STATUS_UNCONFIRMED__);absent(__STATUS_ACTIVE__)
  assert(w.ReaderStatus.values.button_label==__STATUS_COMPACT_UNCONFIRMED__,'opening stale detail changed its visible compact summary')
end
print('PASS: assistant/capture/fresh heartbeat gate, explicit +8h/-5h30m game-clock acknowledgement, immediate/reload/periodic clock receipts, strict flags and timestamp rejection, legacy fallback, finite cached-anchor leases, future/rollback expiry, UTC processing ages, stale queue freeze, no ETA, status-row-only updates and separated status layout; compact detail reachability and live one-line expiry without hidden-row revival')
'''

ITEM_HARNESS = r'''
-- Native equipment links are exercised through the real display script.
-- These mocks provide item identity and UI events, never substitute rendering.
local w=mainForm.children
local nativeItems,created,tooltips={},{},{}
local worldMs,playMs=1000000,500000
local sequence=0
VAL_OBJ_TYPE_ITEM=2701;VAL_OBJ_TYPE_TABLE=2702;MOUSE_BUTTON_LEFT=8;TOOLTIP_ITEM=88
mission={GetWorldTimeMs=function() return worldMs end,GetPlayTimeMs=function() return playMs end}
itemLib={IsItem=function(id) return nativeItems[id]~=nil and nativeItems[id].isItem~=false end,
  GetValuedObject=function(id) return nativeItems[id] end}
local function addNative(id,name)
  local object={id=id,text=name,kind=VAL_OBJ_TYPE_ITEM}
  function object:GetId() return self.id end
  function object:GetType() return self.kind end
  function object:GetText() return self.text end
  nativeItems[id]=object;return object
end
common.CreateValuedObject=function(text,token,mask,doubleMask)
  assert(type(text)=='string' and type(token)=='table','custom valued object lost its literal text or private table')
  assert(mask==MOUSE_BUTTON_LEFT and doubleMask==0,'custom valued object uses the wrong native four-argument signature')
  local object={text=text,token=token,fixtureLink=true}
  function object:GetId() return self.token end
  function object:GetText() return self.text end
  function object:GetType() return VAL_OBJ_TYPE_TABLE end
  created[#created+1]=object;return object
end
common.CallTooltip=function(show,parameters)
  if show then
    assert(parameters.tooltip==TOOLTIP_ITEM and parameters.tooltipLocker==true,'native item tooltip kind or locker flag lost')
    assert(type(parameters.itemId)=='number' and nativeItems[parameters.itemId],'tooltip received a synthetic rather than native item ID')
    assert(type(parameters.rect)=='table' and parameters.rect.x1 and parameters.rect.x2,'tooltip lost its widget rectangle')
  else assert(parameters==nil,'tooltip hiding retained item arguments') end
  tooltips[#tooltips+1]={show=show,parameters=parameters}
end
for _,line in pairs(w) do
  function line:GetRealRect()
    local p=self.placement;return {x1=p.posX,y1=p.posY,x2=p.posX+p.sizeX,y2=p.posY+p.sizeY}
  end
end
local nativeCreate,nativeTooltip=common.CreateValuedObject,common.CallTooltip
local nativeIsItem,nativeObject=itemLib.IsItem,itemLib.GetValuedObject
local nativeWorld,nativePlay=mission.GetWorldTimeMs,mission.GetPlayTimeMs
local itemOpening=string.char(0xA1,0xBE,0xCE,0xEF,0xC6,0xB7,0xA3,0xBA)
local itemClosing=string.char(0xA1,0xBF)
local cjkName=string.char(0xD3,0xA1,0xBD,0xE4)
local function encoded(value) return (value:gsub('.',function(c) return string.format('%02X',c:byte()) end)) end
local function decimal(value) return type(value)=='number' and string.format('%.0f',value) or value end
local function record(first,length,id,world,play,color)
  return table.concat({decimal(first),decimal(length),color or 'FF00E526',decimal(id),decimal(world or 1000000),decimal(play or 500000)},',')
end
local function itemRow(id,name,world,play,color)
  local object=itemOpening..'['..name..']'..itemClosing
  return {id='item-row',channel=CHAT_TYPE_PARTY,who='',orig=encoded('buy '..object),zh=encoded('sell '..object),
    objects=record(5,#object,id,world,play,color),translatedObjects=record(6,#object,id,world,play,color)},object
end
local function button(name) reactions.button_click{widget=w[name]} end
local function reload()
  local before=#logs
  assert(loadfile(__BRIDGE__))()
  for index=before+1,#logs do assert(logs[index]~='CBRETURN|RENDER_FAILED','equipment fixture caused a caught display render failure') end
end
local function fresh(rows,options)
  options=options or {};sequence=sequence+1;avatarSections={}
  saved={showInput=true,fontSize=22,showOriginal=options.original==true,showNickname=false,theme='native',displayVersion=5,
    inlineVersion=1,clearedIds={},partX=0.02,partY=0.12}
  converter={fullVirtualSizeX=1920,fullVirtualSizeY=1080,realSizeX=3840,realSizeY=2160}
  CBReturnData={revision='items-'..sequence,capture=true,auto=options.auto==true,refreshSeconds=2,rowOrder='oldest-first',rows=rows}
  created={};tooltips={};reload()
end
local function visibleLinks()
  local result={}
  for index=1,32 do
    local line=w['Line'..index]
    if line.visible then
      for name in (line.format or ''):gmatch("<r name='([^']+)' parsing='no'/>") do
        local object=line.values[name]
        if type(object)=='table' and object.fixtureLink then result[#result+1]={object=object,widget=line,slot=name,rowIndex=index} end
      end
    end
  end
  return result
end
local function showCount() local count=0;for _,entry in ipairs(tooltips) do if entry.show then count=count+1 end end;return count end
local function noOpen(fn,reason) local before=showCount();fn();assert(showCount()==before,reason) end
local function hover(link,active) events.EVENT_VALUED_OBJECT_MOUSEOVER{object=link.object,widget=link.widget,isActive=active} end
local function clicked(link,mouseButton) events.EVENT_VALUED_OBJECT_CLICKED{object=link.object,widget=link.widget,mouseButton=mouseButton or MOUSE_BUTTON_LEFT} end
local function assertTooltip(link,id)
  local last=tooltips[#tooltips]
  assert(last and last.show and last.parameters.itemId==id,'equipment event opened the wrong native item instance')
  local expected=link.widget:GetRealRect();local actual=last.parameters.rect
  assert(actual.x1==expected.x1 and actual.y1==expected.y1 and actual.x2==expected.x2 and actual.y2==expected.y2,'tooltip rectangle does not belong to the visible text widget')
end
local function unlinked(row,reason,literal)
  fresh({row});assert(#visibleLinks()==0,reason)
  assert(type(w.Line1.values.value)=='string' and w.Line1.values.value:find(literal or '[Sword]',1,true),'safe equipment fallback lost literal chat text: '..reason)
end
addNative(4101,'Sword');addNative(4102,'[Sword]')
do
  fresh({(itemRow(4101,'Sword'))},{original=true})
  local links=visibleLinks();assert(#links==2,'translation and original must both expose independent equipment runs')
  assert(links[1].slot:match('^part') and links[2].slot:match('^originalPart'),'translated/original equipment binding slots were mixed')
  assert(links[1].object~=links[2].object and links[1].object:GetText()=='[Sword]','equipment wrapper lost literal brackets or reused a fragment object')
  for _,link in ipairs(links) do
    hover(link,true);assertTooltip(link,4101);hover(link,false);assert(tooltips[#tooltips].show==false,'equipment mouse leave did not close its tooltip')
    clicked(link);assertTooltip(link,4101);hover(link,false)
  end
  noOpen(function() clicked(links[1],MOUSE_BUTTON_LEFT+1) end,'non-left click opened equipment')
  links[1].object.GetId=function(self) return copy(self.token) end
  hover(links[1],true);assertTooltip(links[1],4101);clicked(links[1]);assertTooltip(links[1],4101);hover(links[1],false)
  local object=itemOpening..'[Sword]'..itemClosing
  fresh({{id='same-name-color',channel=77,who='',orig='',zh=encoded(object..object),
    translatedObjects=record(1,#object,4101)..';'..record(#object+1,#object,4102)}})
  links=visibleLinks();assert(#links==2,'adjacent same-name/same-quality equipment instances were merged')
  clicked(links[1]);assertTooltip(links[1],4101);clicked(links[2]);assertTooltip(links[2],4102)
end
-- Confirmed headings preserve both visible item runs and native interaction IDs.
do
  local function unhex(value) return (value:gsub('%x%x',function(pair) return string.char(tonumber(pair,16)) end)) end
  for _,sample in ipairs({
    {-10101,'system_progress_destiny','C3FCD4CBD3A1BCC7'},
    {-10101,'system_progress_experience','BEADD1E9'},
    {-10101,'system_money_avatar','B8F6C8CB'},
    {-10101,'system_progress_spells','BCBCC4DC'},
    {-10102,'system_items_avatar','B8F6C8CB'},
    {-10105,'system_quests_notice','CDA8D6AA'},
    {-10100,'system_message','CFFBCFA2'},
  }) do
    local row,object=itemRow(4101,'Sword')
    row.channel=sample[1];row.nativeStyle=sample[2]
    row.orig=encoded('buy '..object..' x5');row.zh=encoded('sell '..object..' x5')
    local id,original,translated,objects,translatedObjects=row.id,row.orig,row.zh,row.objects,row.translatedObjects
    fresh({row},{original=true});saved.view='system';saved.showRoutine=true;saved.showChannel=true;reload()
    assert(w.Line1.values.value=='['..unhex(sample[3])..'] sell [Sword] x5','heading changed item text or quantity: '..sample[2])
    assert(row.id==id and row.orig==original and row.zh==translated and row.objects==objects and row.translatedObjects==translatedObjects
      and row.channel==sample[1] and row.nativeStyle==sample[2],'heading changed native item row metadata: '..sample[2])
    local links=visibleLinks();assert(#links==2,'heading removed native original/translation item links: '..sample[2])
    for _,link in ipairs(links) do
      hover(link,true);assertTooltip(link,4101);hover(link,false)
      clicked(link);assertTooltip(link,4101);hover(link,false)
    end
  end
end

do
  fresh({(itemRow(4101,'Sword'))});local link=visibleLinks()[1]
  local fake={GetId=function() return link.object:GetId() end}
  local unrelated={GetId=function() return {} end}
  local hostile={GetId=function() error('fixture object unavailable') end}
  for eventIndex,event in ipairs({{}, {object=link.object}, {widget=link.widget},
    {object=fake,widget=link.widget}, {object=unrelated,widget=link.widget}, {object=hostile,widget=link.widget},
    {object=link.object,widget=w.Title}, {object=17,widget=link.widget}}) do
    event.isActive=true;event.mouseButton=MOUSE_BUTTON_LEFT
    noOpen(function() events.EVENT_VALUED_OBJECT_MOUSEOVER(event);events.EVENT_VALUED_OBJECT_CLICKED(event) end,'unbound, forged or wrong-widget event opened equipment #'..eventIndex)
  end
  noOpen(function() events.EVENT_VALUED_OBJECT_MOUSEOVER(nil);events.EVENT_VALUED_OBJECT_CLICKED(false) end,'malformed equipment event opened a tooltip')
  fresh({(itemRow(4101,'Sword'))},{original=true});local links=visibleLinks()
  hover(links[1],true);hover(links[2],true);assertTooltip(links[2],4101)
  local before=#tooltips;hover(links[1],false);assert(#tooltips==before,'stale mouse leave closed another equipment fragment tooltip')
  hover(links[2],false);assert(tooltips[#tooltips].show==false,'active mouse leave failed to close equipment')
end
do
  local row,object=itemRow(4101,'Sword')
  row.translatedObjects='6,'..#object..',FF00E526';unlinked(row,'legacy color-only metadata became clickable')
  row.translatedObjects=record(6,#object,0,'0','0');unlinked(row,'zero identity became clickable')
  row.translatedObjects=nil;unlinked(row,'typed/legacy item text invented an item identity',object)
  row=itemRow(4101,'Sword',nil,nil,'00000000');fresh({row});assert(#visibleLinks()==1,'valid unknown-quality item lost its native identity')
  clicked(visibleLinks()[1]);assertTooltip(visibleLinks()[1],4101)
  for _,id in ipairs({'-1','1.5','NaN','inf','1e3','04101','9007199254740992','9007199254740993'}) do
    row,object=itemRow(id,'Sword');unlinked(row,'unsafe item identity accepted: '..id,object)
  end
  for _,times in ipairs({{'1000000','500000.5'},{'1000000','-1'},{'1000000','0500000'},
    {'9007199254740992','500000'},{'1000000','9007199254740992'},{'499999','500000'},{'1e6','500000'}}) do
    row,object=itemRow(4101,'Sword',times[1],times[2]);unlinked(row,'malformed captured clocks accepted',object)
  end
  row,object=itemRow(0,'Sword','1','0');unlinked(row,'zero item ID retained nonzero lifetime metadata',object)
  local medal=string.char(0xA1,0xBE,0xD1,0xAB,0xD5,0xC2,0xA3,0xBA)..'[Sword]'..itemClosing
  unlinked({id='medal',who='',orig='',zh=encoded(medal),translatedObjects=record(1,#medal,4101)},'medal became an equipment link',medal)
  local maximum=9007199254740991;addNative(maximum,'Sword');fresh({(itemRow(maximum,'Sword'))})
  local link=visibleLinks()[1];assert(link,'maximum safe native item ID was rounded or rejected');clicked(link);assertTooltip(link,maximum)
end
do
  local row=itemRow(4101,'Sword')
  for _,change in ipairs({
    {common,'CreateValuedObject',false},{common,'CreateValuedObject',function() error('fixture create failure') end},
    {common,'CreateValuedObject',function() return nil end},{common,'CallTooltip',false},
    {itemLib,'IsItem',false},{itemLib,'IsItem',function() error('fixture IsItem failure') end},
    {itemLib,'IsItem',function() return 1 end},{itemLib,'GetValuedObject',false},
    {itemLib,'GetValuedObject',function() error('fixture item lookup failure') end},{itemLib,'GetValuedObject',function() return nil end},
    {mission,'GetWorldTimeMs',false},{mission,'GetPlayTimeMs',false},
    {mission,'GetWorldTimeMs',function() error('fixture world clock failure') end},
    {mission,'GetPlayTimeMs',function() error('fixture play clock failure') end}}) do
    local owner,key,replacement=change[1],change[2],change[3];local old=owner[key]
    owner[key]=replacement or nil;unlinked(row,'missing/throwing native API did not degrade to literal equipment: '..key);owner[key]=old
  end
  local oldMission,oldItems=mission,itemLib
  mission=nil;unlinked(row,'missing mission library accepted equipment');mission=oldMission
  itemLib=nil;unlinked(row,'missing item library accepted equipment');itemLib=oldItems
  for _,name in ipairs({'VAL_OBJ_TYPE_ITEM','MOUSE_BUTTON_LEFT','TOOLTIP_ITEM'}) do
    local old=_G[name];_G[name]=nil;unlinked(row,'missing native symbol accepted equipment: '..name);_G[name]=old
  end
  local oldRegister=common.RegisterEventHandler
  for _,missing in ipairs({'EVENT_VALUED_OBJECT_MOUSEOVER','EVENT_VALUED_OBJECT_CLICKED'}) do
    common.RegisterEventHandler=function(fn,name) if name==missing then error('fixture unsupported item event') end;oldRegister(fn,name) end
    unlinked(row,'partially unavailable native events left clickable equipment')
  end
  common.RegisterEventHandler=oldRegister
  local object=nativeItems[4101]
  for _,change in ipairs({{'kind',VAL_OBJ_TYPE_TABLE},{'id',4102},{'text','Another Sword'},{'text',17},
    {'GetType',false},{'GetId',false},{'GetText',false},{'GetType',function() error('fixture native type failure') end},
    {'GetId',function() error('fixture native ID failure') end},{'GetText',function() error('fixture native text failure') end}}) do
    local key,replacement=change[1],change[2];local old=object[key];object[key]=replacement or nil
    unlinked(row,'mismatched or unavailable native object accepted: '..key);object[key]=old
  end
  local oldFrom=userMods.FromWString;userMods.FromWString=function() error('fixture WString access failure') end
  unlinked(row,'native name conversion failure hid safe fallback');userMods.FromWString=oldFrom
end
do
  local row=itemRow(4101,'Sword')
  for _,clock in ipairs({{1000001,500001},{1000000,500001},{1000001,500000}}) do
    unlinked(itemRow(4101,'Sword',clock[1],clock[2]),'future captured clock became clickable')
  end
  worldMs,playMs=1010000,1000;unlinked(row,'cross-login item identity survived a changed session clock pair')
  worldMs,playMs=1000000,500000
  fresh({(itemRow(4101,'Sword',990000,488000))});assert(#visibleLinks()==1,'configured 2-second session tolerance was rejected')
  unlinked(itemRow(4101,'Sword',990000,487999),'session difference outside 2-second tolerance was accepted')
  for _,bad in ipairs({-1,0.5,9007199254740992,math.huge,0/0,'1000000'}) do
    worldMs=bad;unlinked(row,'invalid live world clock became clickable');worldMs=1000000
    playMs=bad;unlinked(row,'invalid live play clock became clickable');playMs=500000
  end
  worldMs,playMs=400000,500000;unlinked(row,'reversed live clocks became clickable')
  worldMs,playMs=1000000+86400000,500000+86400000
  fresh({row});local link=visibleLinks()[1];assert(link,'same-session history acquired an arbitrary age TTL');clicked(link);assertTooltip(link,4101)
  worldMs,playMs=1000000,500000
  for _,change in ipairs({{'text','Changed Sword'},{'kind',VAL_OBJ_TYPE_TABLE},{'id',4102},{'isItem',false}}) do
    fresh({row});link=visibleLinks()[1];local object=nativeItems[4101];local key,value=change[1],change[2];local old=object[key]
    object[key]=value;noOpen(function() hover(link,true);clicked(link) end,'item identity was not rechecked at interaction time: '..key);object[key]=old
  end
  fresh({row});link=visibleLinks()[1];worldMs,playMs=1010000,1000
  noOpen(function() hover(link,true);clicked(link) end,'session was not rechecked at interaction time');worldMs,playMs=1000000,500000
  fresh({row});link=visibleLinks()[1]
  local getRect=link.widget.GetRealRect
  for _,broken in ipairs({function() error('fixture rectangle unavailable') end,function() return false end}) do
    link.widget.GetRealRect=broken;noOpen(function() hover(link,true);clicked(link) end,'unavailable widget rectangle opened equipment')
  end
  link.widget.GetRealRect=getRect
  common.CallTooltip=function() error('fixture tooltip unavailable') end
  noOpen(function() hover(link,true);clicked(link) end,'throwing tooltip API was reported as an open tooltip');common.CallTooltip=nativeTooltip
end
do
  local name=string.rep(cjkName,240)..'LONG_ITEM_END';addNative(4103,name)
  fresh({(itemRow(4103,name))},{original=true})
  button('ScrollTop')
  local translated,original={},{};local pages,fragments=0,0;local previousStart,previousRows=nil,0
  for index=1,100 do
    pages=pages+1;local links=visibleLinks();assert(#links>0,'long equipment name disappeared from a page')
    local first=tonumber((w.Page.values.value or ''):match('(%d+)%s*/%s*%d+%s*$')) or 1
    local overlap=previousStart and math.max(0,previousStart+previousRows-first) or 0
    local rowCount=0;for rowIndex=1,32 do if w['Line'..rowIndex].visible then rowCount=rowCount+1 end end
    for _,link in ipairs(links) do
      if link.rowIndex>overlap then
        fragments=fragments+1;local target=link.slot:match('^originalPart') and original or translated
        target[#target+1]=link.object:GetText()
      end
      hover(link,true);assertTooltip(link,4103);clicked(link);assertTooltip(link,4103)
    end
    local before=w.Page.values.value;local old=links[1];scrollPage(1)
    if before==w.Page.values.value then break end
    assert(tooltips[#tooltips].show==false,'slider pagination failed to hide the equipment tooltip')
    noOpen(function() hover(old,true);clicked(old) end,'paged-out equipment fragment remained interactive')
    previousStart,previousRows=first,rowCount
    assert(index<100,'long equipment pagination did not terminate')
  end
  assert(pages>1 and fragments>4,'long name fixture did not exercise multiple pages and fragments')
  assert(table.concat(translated)=='['..name..']','CP936 wrapping lost or duplicated translated equipment name bytes')
  assert(table.concat(original)=='['..name..']','CP936 wrapping lost or duplicated original equipment name bytes')
end
do
  -- A persisted exact reader anchor can restore only the final item. Keep
  -- both arrows and the native track separate in that small legitimate view.
  local rows={};for index=1,40 do rows[index]=itemRow(4101,'Sword');rows[index].id='single-last-'..index end
  fresh(rows)
  avatarSections[avatarKey].LB_Allods_ChatBridgeReader.anchors['all:all']={latest=false,id='single-last-40',part=1};reload()
  assert((w.Page.values.value or ''):match('40/40$') and w.Line1.visible and not w.Line2.visible,'single-row item final page was not exercised')
  local bar=w.ScrollBar;local track=bar:GetChildUnchecked('__Slider');local thumb=track:GetChildUnchecked('__Button')
  assert(bar:IsVisibleEx() and track:IsVisibleEx(),'single-row final page lost scrollbar')
  assert(w.ScrollTop.placement.posY+w.ScrollTop.placement.sizeY<=bar.placement.posY+1,'single-row page top arrow overlaps track')
  assert(bar.placement.posY+bar.placement.sizeY<=w.ScrollBottom.placement.posY+1,'single-row page track overlaps bottom arrow')
  assert(w.ScrollBottom.placement.posY+w.ScrollBottom.placement.sizeY<=w.Page.placement.posY+1,'single-row page bottom arrow overlaps footer')
  assert(thumb.placement.sizeY<track.placement.sizeY,'single-row page has no thumb travel')
end

do
  local rows={};for index=1,40 do rows[index]=itemRow(4101,'Sword');rows[index].id='cleanup-'..index end
  fresh(rows)
  reactions.reader_wheel_up()
  local first=tonumber((w.Page.values.value or ''):match('(%d+)/40$'))
  assert(first and first>1,'item wheel fixture did not reach an older explicit page')
  reactions.reader_wheel_up()
  assert(tonumber((w.Page.values.value or ''):match('(%d+)/40$'))==first-1,'item pageStart wheel jumped away from the visible row')
  reactions.reader_wheel_down()
  assert(tonumber((w.Page.values.value or ''):match('(%d+)/40$'))==first,'item wheel failed to return one row')
  fresh(rows)
  -- Restored item anchors use pageStart; slider input must return from that
  -- exact anchored viewport to continuous scrolling at the chosen row.
  avatarSections[avatarKey].LB_Allods_ChatBridgeReader.anchors['all:all']={latest=false,id='cleanup-15',part=1};reload()
  local slider=w.ScrollBar:GetChildUnchecked('__Slider')
  slider:SetPos(0);reactions.reader_scroll_changed{widget=slider}
  assert((w.Page.values.value or ''):match('1/40$'),'item pageStart blocked dragging to first row')
  button('ScrollBottom');slider:SetPos(1);reactions.reader_scroll_changed{widget=slider}
  assert((w.Page.values.value or ''):match('2/40$'),'item pageStart blocked dragging to second row')
  local link=visibleLinks()[1];hover(link,true);button('ScrollTop')
  assert(tooltips[#tooltips].show==false,'page change retained equipment tooltip');noOpen(function() clicked(link) end,'page change retained an old item binding')
  link=visibleLinks()[1];hover(link,true);button('Clear')
  assert(tooltips[#tooltips].show==false and #visibleLinks()==0,'clear retained an item tooltip or binding');noOpen(function() clicked(link) end,'cleared equipment remained clickable')
  fresh({(itemRow(4101,'Sword'))});link=visibleLinks()[1];hover(link,true);local before=reloads;button('Refresh')
  assert(tooltips[#tooltips].show==true and reloads==before+1,'manual feed refresh interrupted the persistent equipment tooltip')
  local tooltipCount=showCount();clicked(link)
  assert(showCount()==tooltipCount+1 and tooltips[#tooltips].show,'manual feed refresh invalidated current equipment bindings')
  reload();noOpen(function() clicked(link) end,'manual display restart reused old equipment userdata')
  fresh({(itemRow(4101,'Sword'))},{auto=true});link=visibleLinks()[1];hover(link,true);before=reloads
  for tick=1,59 do events.EVENT_SECOND_TIMER();if tick==30 then hover(link,true) end end
  assert(reloads>before and reloads<=before+6 and tooltips[#tooltips].show,'equipment tooltip blocked polling or lost its native binding')
  events.EVENT_SECOND_TIMER();assert(tooltips[#tooltips].show==false,'60-second tooltip limit did not close the tooltip')
  fresh({(itemRow(4101,'Sword'))},{auto=true});link=visibleLinks()[1];hover(link,true);before=reloads
  local nativeObject,values=link.object,w.Line1.classValues
  for tick=1,5 do events.EVENT_SECOND_TIMER() end
  assert(reloads==before+1 and tooltips[#tooltips].show,'active equipment tooltip blocked the first independent feed request')
  assert(visibleLinks()[1].object==nativeObject and w.Line1.classValues==values,'feed request rebuilt active equipment bindings')
  hover(link,false);events.EVENT_SECOND_TIMER()
  assert(reloads==before+1 and tooltips[#tooltips].show==false,'mouse leave bypassed the in-flight feed watchdog or failed to hide tooltip')
  fresh({(itemRow(4101,'Sword'))},{auto=true});link=visibleLinks()[1];hover(link,true);before=reloads
  nativeItems[4101].isItem=false;events.EVENT_SECOND_TIMER();events.EVENT_SECOND_TIMER()
  assert(reloads==before+1 and tooltips[#tooltips].show==false,'invalidated native item blocked automatic refresh');nativeItems[4101].isItem=nil
  fresh({(itemRow(4101,'Sword'))},{auto=true});link=visibleLinks()[1];before=reloads
  common.CallTooltip=function() error('fixture tooltip failure') end;hover(link,true)
  events.EVENT_SECOND_TIMER();events.EVENT_SECOND_TIMER();common.CallTooltip=nativeTooltip
  assert(reloads==before+1,'failed native tooltip suppressed automatic refresh')
end
-- Active heartbeat counters and feed requests continue through a genuine item
-- tooltip; neither may rebuild the current valued-object bindings.
common.GetLocalDateTimeMs=function() return 1796083200000 end
fresh({(itemRow(4101,'Sword'))},{auto=true})
CBReturnData.assistantConnected=true;CBReturnData.publishedAtMs=1796083200000
CBReturnData.processingStartedAtMs=1796083195000;CBReturnData.queueState='processing'
CBReturnData.queueCount=2;CBReturnData.oldestWaitSeconds=17;reload()
do
  local link=visibleLinks()[1];hover(link,true)
  local calls,createdBefore,reloadsBefore=#tooltips,#created,reloads
  local values=w.Line1.classValues
  for second=1,3 do events.EVENT_SECOND_TIMER() end
  local oldest=string.char(0xD7,0xEE,0xBE,0xC3);local seconds=string.char(0xC3,0xEB)
  assert(#tooltips==calls and tooltips[#tooltips].show and #created==createdBefore and w.Line1.classValues==values,'status update rebuilt or hid active equipment tooltip')
  assert(reloads==reloadsBefore+1,'active tooltip blocked independent feed polling')
  hover(link,false)
  -- Read the last timed update through the visible control before another tick.
  assert(w.ReaderStatus:IsVisibleEx(),'missing compact queue status')
  button('ReaderStatus')
  assert(w.ReaderInput:IsVisibleEx() and w.ReaderInput:GetText():find(oldest..'20'..seconds,1,true),'queue timer froze while equipment tooltip was open')
  button('ReaderClose')
end
assert(common.CreateValuedObject==nativeCreate and common.CallTooltip==nativeTooltip,'equipment fixture leaked native UI overrides')
assert(itemLib.IsItem==nativeIsItem and itemLib.GetValuedObject==nativeObject and mission.GetWorldTimeMs==nativeWorld and mission.GetPlayTimeMs==nativePlay,'equipment fixture leaked native identity overrides')
print('PASS: native equipment hover/click IDs, distinct same-name instances, translated/original links, lossless long CP936 links across pages, forged/stale event rejection, legacy and invalid API/session/identity fallbacks, cleanup and bounded feed polling through active tooltips. Offline Lua fixture; live-game tooltips remain to confirm.')
'''


AVATAR_HARNESS = r'''
local DISPLAY='LB_Allods_ChatBridgeDisplay'
local function reload() assert(loadfile(__BRIDGE__))() end
local function click(name) reactions.button_click{widget=mainForm.children[name]} end
local function hasBody(text)
  for i=1,32 do local line=mainForm.children['Line'..i];if line.visible and (line.values.value or ''):find(text,1,true) then return true end end
  return false
end
local function saveFailureCount()
  local count=0;for _,entry in ipairs(logs) do if entry=='CBRETURN|DISPLAY_SAVE_FAILED' then count=count+1 end end;return count
end
CBReturnData={revision='avatar-fixture',auto=false,capture=false,rowOrder='oldest-first',rows={{id='global-cleared',who='',orig='',zh='76697369626C65'}}}
globalConfigs[DISPLAY]={fontSize=30,showOriginal=false,showNickname=false,showTimestamp=false,showChannel=false,
  theme='ice',displayVersion=3,inlineVersion=1,partX=0.08,partY=0.16,
  view='all',viewVersion=1,showRoutine=false,showCombat=true,
  clearedIds={'global-cleared'},privateText='PRIVATE_LEGACY_TEXT',highlightKeywordsGbk='534543524554'}
reload()
assert(saved and saved.fontSize==30 and saved.theme=='ice' and saved.partX==0.08,'first avatar did not migrate legacy appearance')
assert(saved.showInput==false and not mainForm.children.ComposeInput.visible,'legacy role did not default to monitor mode')
click('Settings');click('ShowInput');click('Settings')
assert(saved.showInput==true and mainForm.children.ComposeInput.visible,'first role input preference did not apply')
assert(saved.showCombat==nil,'legacy global combat opt-in was copied into the new avatar preferences')
assert(#saved.clearedIds==0 and hasBody('visible'),'global clear markers leaked into new avatar')
assert(saved.privateText==nil and saved.highlightKeywordsGbk==nil,'nonappearance global state migrated to avatar')
assert(globalConfigs[DISPLAY].clearedIds[1]=='global-cleared' and globalConfigs[DISPLAY].privateText=='PRIVATE_LEGACY_TEXT','migration rewrote legacy global configuration')
local reads=globalReads[DISPLAY]
reload();assert(globalReads[DISPLAY]==reads,'existing avatar reread legacy display preferences')
globalConfigs[DISPLAY].fontSize=14;reload();assert(saved.fontSize==30 and globalReads[DISPLAY]==reads,'later global edits overwrote avatar choices')
-- Each role has separate display state; clearing in one cannot clear another.
globalConfigs[DISPLAY]=nil;switchAvatar('second-avatar');reload()
assert(mainForm.children.Line1.format:find("fontsize='22'",1,true) and hasBody('visible'),'new role inherited first role appearance or clear state')
assert((not saved or saved.showInput==false) and not mainForm.children.ComposeInput.visible,'second role inherited the first role input preference')
click('Settings');click('FontUp');click('Settings');click('Clear')
assert(saved.fontSize==24 and #saved.clearedIds==1 and saved.clearedIds[1]=='global-cleared','second role did not save its own display/clear choices')
local secondSaved=saved
switchAvatar('fixture-avatar');reload()
assert(saved.fontSize==30 and saved.theme=='ice' and #saved.clearedIds==0 and hasBody('visible'),'second role changed first role display or clear markers')
assert(saved.showInput==true and mainForm.children.ComposeInput.visible,'first role lost its saved input preference')
switchAvatar('second-avatar');reload();assert(saved.fontSize==24 and saved.clearedIds[1]=='global-cleared' and saved~=avatarDisplays['fixture-avatar'],'second role choices lost when switching back')
assert(saved.showInput==false and not mainForm.children.ComposeInput.visible,'second role input preference changed after switching back')
switchAvatar('fixture-avatar');reload()
-- Failed writes stay in the role scope and retain its last durable preference.
local failures=saveFailureCount();saveFails=true;click('Settings');click('FontDown')
assert(saved.fontSize==30 and saveFailureCount()==failures+1,'throwing avatar save replaced durable appearance or was not reported')
assert(mainForm.children.ReaderStatus:IsVisibleEx() and mainForm.children.ReaderStatus.textAttributes.color=='0xFFFFB45C','avatar save failure not visible')
saveFails=false;reload();failures=saveFailureCount();avatarWriteFalse=true;click('Settings');click('FontDown')
assert(saved.fontSize==30 and saveFailureCount()==failures+1,'explicit false avatar save reported success or changed durable settings')
avatarWriteFalse=false;reload()
-- A denied/missing avatar API must never read or write a global fallback.
globalConfigs[DISPLAY]={fontSize=14,displayVersion=3,inlineVersion=1};reads=globalReads[DISPLAY]
avatarReadFails=true;reload();assert(mainForm.children.Line1.format:find("fontsize='22'",1,true) and globalReads[DISPLAY]==reads,'failed avatar read downgraded to global state')
avatarReadFails=false;reload();assert(saved.fontSize==30,'failed avatar read overwrote last durable settings')
local nativeGet,nativeSet=userMods.GetAvatarConfigSection,userMods.SetAvatarConfigSection
userMods.GetAvatarConfigSection=nil;userMods.SetAvatarConfigSection=nil;reload()
assert(mainForm.children.Line1.format:find("fontsize='22'",1,true) and globalReads[DISPLAY]==reads,'unavailable avatar API read global state')
failures=saveFailureCount();click('Settings');click('FontUp');assert(saveFailureCount()==failures+1 and saved.fontSize==30,'unavailable avatar save did not fail locally')
assert(not globalWrites[DISPLAY],'avatar save failure attempted global display persistence')
userMods.GetAvatarConfigSection=nativeGet;userMods.SetAvatarConfigSection=nativeSet;reload()
assert(saved.fontSize==30 and #saved.clearedIds==0 and secondSaved.fontSize==24,'avatar failure tests corrupted either role')
print('PASS: independent avatar DISPLAY state, first-read-only legacy appearance migration without clear/private/highlight state, role-isolated clear IDs, throwing/false/unavailable save reporting and no global fallback after read/write failures')
'''


THEME_MIGRATION_HARNESS = r'''
local function reload() assert(loadfile(__BRIDGE__))() end
local function click(name) reactions.button_click{widget=mainForm.children[name]} end
local function assertThemeMenu(selected)
  local w=mainForm.children
  if not w.SettingsTitle.visible then click('Settings') end
  click('ThemeSelect')
  local names={'ThemeNative','ThemeWarm','ThemeIce','ThemeForest','ThemeViolet','ThemeWine','ThemeGraphite'}
  for _,name in ipairs(names) do
    local text=w[name].values.button_label or ''
    assert((text:sub(1,4)=='[+] ')==(name==selected),'theme selection differs: '..name)
  end
  click('ThemeSelect')
end
local w=mainForm.children
-- New installs use graphite. Existing v1.3 native-theme records are migrated,
-- while an explicitly versioned native preference remains untouched.
saved=nil
CBReturnData={revision='theme-default',rowOrder='oldest-first',rows={}}
reload()
assert(w.Title.format:find("color='0xFF8BC6FF'",1,true),'new-install default theme is not graphite')
assertThemeMenu('ThemeGraphite')
saved={theme='native',displayVersion=3}
reload()
assert(saved.theme=='graphite' and saved.displayVersion==5,'legacy native appearance was not migrated to graphite')
assertThemeMenu('ThemeGraphite')
saved={theme='native',displayVersion=5,inlineVersion=1,showNickname=true,showTimestamp=false,showChannel=true,showInput=false,viewVersion=1,view='all',showRoutine=false}
reload()
assert(saved.theme=='native' and w.Title.format:find("color='0xFFE6D3A0'",1,true),'explicit current native theme was not preserved')
assertThemeMenu('ThemeNative')
print('PASS: graphite default and legacy-theme migration, preserving an explicitly versioned native theme')
'''


COLOR_HARNESS = r'''
saved={}
CBReturnData={revision='native-colors',rowOrder='oldest-first',rows={}}
local w=mainForm.children
local function hex(value) return (value:gsub('.',function(c) return string.format('%02X',c:byte()) end)) end
local function reload() assert(loadfile(__BRIDGE__))() end
local function row(channel,key,text)
  CBReturnData.rows={{id='native-color-'..tostring(key),channel=channel,nativeStyle=key,
    who='',orig='6F726967696E616C',zh=hex(text or 'text')}}
  reload()
end
local function viewFor(channel)
  if channel>=-10299 and channel<=-10200 then return 'combat' end
  if channel>=-10199 and channel<=-10100 or channel==-10002 then return 'system' end
  if channel>=-10006 and channel<=-10003 then return 'npc' end
  return 'players'
end
local function checkLine(line,key,style,color,bound)
  assert(line.visible,'native color record was filtered out: '..tostring(key))
  assert(line.format:find("<header color='"..color.."'",1,true),'native fallback ARGB differs: '..tostring(key))
  if bound==false or not style then
    assert(not line.classValues.channel_style and line.format:find("<span color='"..color.."'>",1,true),'native fallback missing or stale CSS: '..tostring(key))
  else
    assert(line.classValues.channel_style==style and line.format:find("<rs class='channel_style'>",1,true),'native exact CSS differs: '..tostring(key))
  end
end
reload()
saved.showOriginal=true;saved.showChannel=false;saved.showNickname=false
saved.showRoutine=true;saved.viewVersion=1;saved.theme='native';saved.clearedIds={}
local cases=__NATIVE_COLOR_CASES__
local nonplayer,player=0,0
for _,sample in ipairs(cases) do
  local key,style,color,channel=sample[1],sample[2],sample[3],sample[4]
  if key:match('^players_') then player=player+1 else nonplayer=nonplayer+1 end
  saved.view=viewFor(channel);row(channel,key)
  checkLine(w.Line1,key,style,color)
  assert(w.Line1.values.value=='text' and w.Line1.values.original==' (original)','native style changed text or original: '..key)
  assert(w.Line1.format:find("<span color='0xFFAAA79F'>",1,true),'native child style recolored muted original: '..key)
  -- CSS access is optional. Every native child must retain its precise ARGB.
  local setter=w.Line1.SetClassVal
  w.Line1.SetClassVal=function() error('fixture CSS unavailable') end
  reload();checkLine(w.Line1,key,style,color,false)
  w.Line1.SetClassVal=setter
end
assert(nonplayer==104 and player==12,'native catalog coverage changed without updating exact-key tests')
-- A custom native child override is read only, allowlisted, and independent
-- from the coarse category. Unknown native keys cannot become CSS selectors.
mission={GetAvatarRemoteConfigSection=function(section)
  assert(section=='ChatFilterCSS')
  local result={}
  for _,sample in ipairs(cases) do result[sample[1]]='LogColorPink' end
  result.system_future='LogColorRed';return result
end,SetAvatarRemoteConfigSection=function() error('native color config must not be written') end}
for _,sample in ipairs(cases) do
  local key,channel=sample[1],sample[4]
  saved.view=viewFor(channel);row(channel,key)
  checkLine(w.Line1,key,'LogColorPink','0xFFFB5EAD')
end
for _,bad in ipairs({"<rs class='INJECTED'>",'LogColorUnknown',99,false,{}}) do
  mission.GetAvatarRemoteConfigSection=function() return {system_progress_destiny=bad} end
  saved.view='system';row(-10100,'system_progress_destiny')
  checkLine(w.Line1,'invalid override','LogColorSlateBlue','0xFF6A5ACD')
  assert(not w.Line1.format:find('INJECTED',1,true),'custom native style markup was executed')
end
mission=nil
-- Independently confirmed native row headings, including non-routine events.
do
  local function unhex(value) return (value:gsub('%x%x',function(pair) return string.char(tonumber(pair,16)) end)) end
  local captions={
    {-10102,'system_items_avatar','B8F6C8CB','LogColorLightGreen','0xFF55E155'},
    {-10105,'system_quests_notice','CDA8D6AA','LogColorYellow','0xFFFFFF00'},
    {-10101,'system_progress_spells','BCBCC4DC','LogColorYellow','0xFFFFFF00'},
    {-10100,'system_message','CFFBCFA2','LogColorWhite','0xFFFFFFFF'},
  }
  saved.showOriginal=false;saved.showChannel=true
  for _,sample in ipairs(captions) do
    saved.view=viewFor(sample[1]);row(sample[1],sample[2],'UNCHANGED_HEADING_BODY')
    checkLine(w.Line1,sample[2],sample[4],sample[5])
    assert(w.Line1.values.value=='['..unhex(sample[3])..'] UNCHANGED_HEADING_BODY','confirmed native heading differs: '..sample[2])
    assert(CBReturnData.rows[1].channel==sample[1] and CBReturnData.rows[1].nativeStyle==sample[2]
      and CBReturnData.rows[1].zh==hex('UNCHANGED_HEADING_BODY'),'heading changed source identity: '..sample[2])
    saved.showChannel=false;reload()
    assert(w.Line1.values.value=='UNCHANGED_HEADING_BODY','hidden native heading retained a prefix: '..sample[2])
    saved.showChannel=true
    mission={GetAvatarRemoteConfigSection=function(section)
      assert(section=='ChatFilterCSS');return {[sample[2]]='LogColorPink'}
    end,SetAvatarRemoteConfigSection=function() error('caption fixture must not write native colors') end}
    reload();checkLine(w.Line1,sample[2],'LogColorPink','0xFFFB5EAD')
    assert(w.Line1.values.value=='['..unhex(sample[3])..'] UNCHANGED_HEADING_BODY','native color override changed heading: '..sample[2])
    mission=nil
    local setter=w.Line1.SetClassVal
    w.Line1.SetClassVal=function() error('fixture CSS unavailable') end
    reload();checkLine(w.Line1,sample[2],sample[4],sample[5],false)
    assert(w.Line1.values.value=='['..unhex(sample[3])..'] UNCHANGED_HEADING_BODY','unavailable CSS changed heading: '..sample[2])
    w.Line1.SetClassVal=setter
    local other=sample[1]==-10100 and -10105 or -10100
    saved.view='system';row(other,sample[2],'WRONG_CHANNEL_BODY')
    local expected=other==-10105 and unhex('C8CECEF1') or unhex('CFB5CDB3')
    assert(w.Line1.values.value=='['..expected..'] WRONG_CHANNEL_BODY','native caption accepted same-group wrong channel: '..sample[2])
    saved.view='players';row(CHAT_TYPE_PARTY,sample[2],'WRONG_CHANNEL_BODY')
    assert(w.Line1.values.value=='['..unhex('B6D3CEE9')..'] WRONG_CHANNEL_BODY','native caption overrode player channel: '..sample[2])
  end
  saved.showChannel=false;saved.showOriginal=true;saved.view='system'
end
-- Confirmed child labels affect display only. Unconfirmed routine rows use a
-- neutral message heading, never a guessed experience/personal/daily label.
do
  local function unhex(value) return (value:gsub('%x%x',function(pair) return string.char(tonumber(pair,16)) end)) end
  local fallback,system,party=unhex('CFFBCFA2'),unhex('CFB5CDB3'),unhex('B6D3CEE9')
  local captions={
    {'system_progress_destiny','C3FCD4CBD3A1BCC7','LogColorSlateBlue','0xFF6A5ACD'},
    {'system_progress_experience','BEADD1E9','LogColorViolet','0xFF7D55AA'},
    {'system_money_avatar','B8F6C8CB','LogColorGold','0xFFE1E17D'},
  }
  saved.showOriginal=false;saved.showChannel=true;saved.view='system'
  for _,sample in ipairs(captions) do
    row(-10101,sample[1],'UNCHANGED_BODY')
    checkLine(w.Line1,sample[1],sample[3],sample[4])
    assert(w.Line1.values.value=='['..unhex(sample[2])..'] UNCHANGED_BODY','routine child caption differs: '..sample[1])
    assert(CBReturnData.rows[1].channel==-10101 and CBReturnData.rows[1].nativeStyle==sample[1]
      and CBReturnData.rows[1].orig=='6F726967696E616C' and CBReturnData.rows[1].zh==hex('UNCHANGED_BODY'),
      'routine caption rewrote source row: '..sample[1])
    saved.showChannel=false;reload()
    assert(w.Line1.values.value=='UNCHANGED_BODY','hidden routine channel retained a prefix: '..sample[1])
    saved.showChannel=true
  end
  local function unchangedCaption(channel,key,caption)
    saved.view=viewFor(channel);row(channel,key,'FALLBACK_BODY')
    assert(w.Line1.values.value=='['..caption..'] FALLBACK_BODY','routine caption overrode an unrelated category: '..tostring(key))
  end
  unchangedCaption(-10101,nil,fallback)
  for _,key in ipairs({'','system_money','system_money_groupmate','system_progress_soulexperience',
    'system_progress_abilities','system_progress_reputation','system_progress_skills','system_progress_unlocks',
    'system_notice','system_items_avatar','system_quests_notice','system_message',
    'system_progress_destiny_future','SYSTEM_PROGRESS_DESTINY',17,false,{}}) do
    unchangedCaption(-10101,key,fallback)
  end
  for _,sample in ipairs(captions) do
    unchangedCaption(-10100,sample[1],system)
    unchangedCaption(CHAT_TYPE_PARTY,sample[1],party)
  end
  -- Prefixes retain trusted item spans, quantity text and the row's native hue.
  local object=string.char(0xA1,0xBE,0xCE,0xEF,0xC6,0xB7,0xA3,0xBA)..'[Sword]'..string.char(0xA1,0xBF)
  local text='got '..object..' x5'
  for _,sample in ipairs(captions) do
    saved.view='system'
    CBReturnData.rows={{id='caption-object',channel=-10101,nativeStyle=sample[1],who='',
      orig=hex(text),zh=hex(text),objects='5,'..#object..',FF2080FF',translatedObjects='5,'..#object..',FF2080FF'}}
    reload();checkLine(w.Line1,sample[1],sample[3],sample[4])
    assert(w.Line1.values.value=='['..unhex(sample[2])..'] got [Sword] x5' and w.Line1.values.part2=='[Sword]',
      'routine caption changed item or quantity: '..sample[1])
    assert(w.Line1.format:find("color='0xFF2080FF'",1,true),'routine caption overrode item quality: '..sample[1])
  end
  local rows={}
  for index,sample in ipairs(captions) do
    rows[index]={id='caption-filter-'..index,channel=-10101,nativeStyle=sample[1],who='',orig=hex('BODY'..index),zh=hex('BODY'..index)}
  end
  CBReturnData.rows=rows
  local function bodiesVisible(expected)
    local shown=''
    for index=1,32 do local line=w['Line'..index];if line.visible then shown=shown..(line.values.value or '') end end
    for index=1,3 do assert((shown:find('BODY'..index,1,true)~=nil)==expected,'routine child caption changed filter membership: '..index) end
    for _,item in ipairs(rows) do assert(item.channel==-10101,'routine child caption changed channel identity') end
  end
  saved.view='all';saved.showRoutine=false;reload();bodiesVisible(false)
  saved.showRoutine=true;reload();bodiesVisible(true)
  saved.view='system';saved.showRoutine=false;reload();bodiesVisible(true)
  saved.view='players';saved.showRoutine=true;reload();bodiesVisible(false)
  saved.showChannel=false;saved.showOriginal=true;saved.view='system'
end
for _,sample in ipairs({
  {-10100,'system_future','LogColorWhite','0xFFFFFFFF'},
  {-10100,'System_notice','LogColorWhite','0xFFFFFFFF'},
  {-10100,"system_notice'><rs>",'LogColorWhite','0xFFFFFFFF'},
  {-10100,'npc_tell','LogColorWhite','0xFFFFFFFF'},
  {-10003,'system_error','LogColorWhite','0xFFFFFFFF'},
  {-10200,'system_notice','LogColorCian','0xFF55E1E1'},
  {CHAT_TYPE_PARTY,'system_error','LogColorBlue','0xFF327DE1'},
  {CHAT_TYPE_PARTY,'players_spouse','LogColorBlue','0xFF327DE1'},
  {CHAT_TYPE_PARTY,'players_say','LogColorBlue','0xFF327DE1'},
  {CHAT_TYPE_WHISPER,'players_party','LogColorMagenta','0xFFE155E1'},
  {-10100,17,'LogColorWhite','0xFFFFFFFF'},
  {-10100,false,'LogColorWhite','0xFFFFFFFF'},
  {-10100,{},'LogColorWhite','0xFFFFFFFF'},
}) do
  saved.view=viewFor(sample[1]);row(sample[1],sample[2])
  checkLine(w.Line1,'unknown/cross-group',sample[3],sample[4])
end
-- Spouse is a verified whisper relationship, never a guessed chat channel.
saved.view='players';row(CHAT_TYPE_WHISPER,'players_spouse')
checkLine(w.Line1,'spouse whisper','LogColorPink','0xFFFB5EAD')
local globals=_G;_G=nil;reload();_G=globals
checkLine(w.Line1,'spouse missing globals',nil,'0xFFF5F1E7')
local whisper=CHAT_TYPE_WHISPER;CHAT_TYPE_WHISPER=nil;reload();CHAT_TYPE_WHISPER=whisper
checkLine(w.Line1,'spouse missing whisper constant',nil,'0xFFF5F1E7')
-- Full-color body identity must survive wraps, older/newer paging and themes.
saved.view='system';saved.showOriginal=false
for _,theme in ipairs({'native','warm','ice','forest','violet','wine','graphite'}) do
  saved.theme=theme;row(-10100,'system_progress_destiny',string.rep('word ',500))
  local bar=w.ScrollBar;local slider=bar:GetChildUnchecked('__Slider');slider:SetPos(slider.stepsCount);reactions.reader_scroll_changed{widget=slider}
  local pages=0
  for iteration=1,100 do
    pages=pages+1
    for index=1,32 do
      local line=w['Line'..index]
      if line.visible then checkLine(line,'wrapped destiny','LogColorSlateBlue','0xFF6A5ACD') end
    end
    local before=w.Page.values.value
    scrollPage(-1)
    if before==w.Page.values.value then break end
  end
  assert(pages>1 and pages<100,'native child wrap/pagination fixture failed to span/terminate: '..theme..' pages='..pages..' label='..tostring(w.Page.values.value))
end
-- Item quality is a higher-priority literal span than the surrounding native
-- prose, including gray groupmate and loot messages.
saved.theme='native';saved.showOriginal=true
local opening=string.char(0xA1,0xBE,0xCE,0xEF,0xC6,0xB7,0xA3,0xBA)
local object=opening..'[Sword]'..string.char(0xA1,0xBF)
for _,sample in ipairs({{'system_items_avatar','LogColorLightGreen','0xFF55E155'},
  {'system_items_groupmate','LogColorBlack','0xFF999999'},
  {'system_items_loot','LogColorBlack','0xFF999999'}}) do
  for _,quality in ipairs({'FF999999','FFDCDCDC','FF00E526','FF2080FF','FFC040FF','FFFF8000','FF00FFD2','FFE0FF40','FFFB5EAD'}) do
    local text='got '..object
    CBReturnData.rows={{id='native-quality',channel=-10102,nativeStyle=sample[1],who='',
      orig=hex('saw '..object),zh=hex(text),objects='5,'..#object..','..quality,translatedObjects='5,'..#object..','..quality}}
    reload();checkLine(w.Line1,sample[1],sample[2],sample[3])
    assert(w.Line1.values.value=='got [Sword]' and w.Line1.values.part2=='[Sword]','native exact style damaged literal item')
    assert(w.Line1.values.originalPart2=='[Sword]' and w.Line1.format:find("color='0x"..quality.."'",1,true),'native exact style overwrote item quality')
  end
end
-- Native template classes are independent of filter membership and take
-- precedence over custom filter colors, without manufacturing object spans.
do
  saved.showOriginal=true;saved.showChannel=false
  mission={GetAvatarRemoteConfigSection=function() return {system_progress_experience='LogColorPink'} end}
  local function explicitRow(channel,key,nativeClass)
    saved.view=viewFor(channel)
    CBReturnData.rows={{id='explicit-native',channel=channel,nativeStyle=key,nativeClass=nativeClass,
      who='',orig=hex('original'),zh=hex('loss')}}
    reload()
  end
  for _,sample in ipairs({{-10101,'system_progress_experience'},
    {-10101,'system_progress_destiny'},{-10002,'system_notice'},
    {-10003,'npc_say'},{-10200,'combat_message'},{-10100,false}}) do
    explicitRow(sample[1],sample[2],'LogColorLightRed')
    checkLine(w.Line1,'explicit loss','LogColorLightRed','0xFFE17D7D')
    assert(w.Line1.values.value=='loss' and w.Line1.values.original==' (original)',
      'explicit native class changed text or original')
    assert(w.Line1.format:find("<span color='0xFFAAA79F'>",1,true),
      'explicit native class recolored the muted original')
    assert(CBReturnData.rows[1].nativeStyle==sample[2],
      'explicit native class replaced its filter identity')
    local setter=w.Line1.SetClassVal;w.Line1.SetClassVal=function() error('fixture CSS unavailable') end
    reload();checkLine(w.Line1,'explicit fallback','LogColorLightRed','0xFFE17D7D',false)
    w.Line1.SetClassVal=setter
  end
  for _,bad in ipairs({'LogColorUnknown','logcolorlightred',"LogColorLightRed'><rs class='INJECTED'>",99,false,{}}) do
    explicitRow(-10101,'system_progress_destiny',bad)
    checkLine(w.Line1,'invalid explicit class','LogColorSlateBlue','0xFF6A5ACD')
    assert(not w.Line1.format:find('INJECTED',1,true),'explicit native class executed markup')
  end
  explicitRow(CHAT_TYPE_PARTY,'players_party','LogColorLightRed')
  checkLine(w.Line1,'player explicit class denied','LogColorBlue','0xFF327DE1')
  explicitRow(CHAT_TYPE_WHISPER,'players_spouse','LogColorLightRed')
  checkLine(w.Line1,'spouse explicit class denied','LogColorPink','0xFFFB5EAD')
  mission=nil;saved.view='system'
  for _,quality in ipairs({'FF999999','FFDCDCDC','FF00E526','FF2080FF','FFC040FF','FFFF8000','FF00FFD2','FFE0FF40','FFFB5EAD'}) do
    local text='lost '..object
    CBReturnData.rows={{id='explicit-quality',channel=-10102,nativeStyle='system_items_avatar',nativeClass='LogColorLightRed',who='',
      orig=hex('saw '..object),zh=hex(text),objects='5,'..#object..','..quality,translatedObjects='6,'..#object..','..quality}}
    reload();checkLine(w.Line1,'explicit class quality','LogColorLightRed','0xFFE17D7D')
    assert(w.Line1.values.value=='lost [Sword]' and w.Line1.values.part2=='[Sword]'
      and w.Line1.values.originalPart2=='[Sword]' and w.Line1.format:find("color='0x"..quality.."'",1,true),
      'explicit native class changed the item identity or quality color')
  end
  local lineSetter,titleSetter=w.Line1.SetFormat,w.Title.SetFormat
  local lineWrites,titleWrites=0,0
  w.Line1.SetFormat=function(self,value) lineWrites=lineWrites+1;return lineSetter(self,value) end
  w.Title.SetFormat=function(self,value) titleWrites=titleWrites+1;return titleSetter(self,value) end
  for i=1,6 do events.EVENT_SECOND_TIMER() end
  assert(lineWrites==0 and titleWrites==0,'unchanged explicit native class repainted the row/title on the refresh timer')
  w.Line1.SetFormat=lineSetter;w.Title.SetFormat=titleSetter
end
print('PASS: all 116 audited native keys (104 nonplayer, 12 player), exact CSS/ARGB fallback, read-only custom colors, independent allowlisted native classes and legacy filters, player-class rejection, stable timer rendering, captions, wraps and preserved item quality spans')
'''


def native_color_cases():
    colors = {
        'LogColorBlack': '0xFF999999', 'LogColorBlue': '0xFF327DE1',
        'LogColorBrown': '0xFFAA7D55', 'LogColorCian': '0xFF55E1E1',
        'LogColorCyan': '0xFF00FFD2', 'LogColorGold': '0xFFE1E17D',
        'LogColorGreen': '0xFF32AA32', 'LogColorLightGreen': '0xFF55E155',
        'LogColorLightRed': '0xFFE17D7D', 'LogColorMagenta': '0xFFE155E1',
        'LogColorOrange': '0xFFE17D32', 'LogColorPink': '0xFFFB5EAD',
        'LogColorRed': '0xFFE13232', 'LogColorSlateBlue': '0xFF6A5ACD',
        'LogColorViolet': '0xFF7D55AA', 'LogColorWhite': '0xFFFFFFFF',
        'LogColorYellow': '0xFFFFFF00',
    }
    players = {
        'players_say': 'CHAT_TYPE_SAY', 'players_psionic': 'CHAT_TYPE_PSIONIC',
        'players_zone': 'CHAT_TYPE_ZONE', 'players_yellzone': 'CHAT_TYPE_YELL_ZONE',
        'players_world': 'CHAT_TYPE_WORLD', 'players_crossworld': 'CHAT_TYPE_CROSS_WORLD',
        'players_guild': 'CHAT_TYPE_GUILD', 'players_officer': 'CHAT_TYPE_GUILD_OFFICER',
        'players_party': 'CHAT_TYPE_PARTY', 'players_raid': 'CHAT_TYPE_RAID',
        'players_tell': 'CHAT_TYPE_WHISPER', 'players_spouse': 'CHAT_TYPE_WHISPER',
    }
    cases = []
    for key, style in sorted(build_package.native_chat_colors().items()):
        channel = players.get(key)
        if channel is None:
            channel = '-10003' if key.startswith('npc_') else '-10100' if key.startswith('system_') else '-10200'
        cases.append('{' + ','.join((fixture.literal(key), fixture.literal(style),
                                     fixture.literal(colors[style]), channel)) + '}')
    return '{' + ','.join(cases) + '}'


def main():
    source = HERE / 'Bridge.lua'
    source.read_text(encoding='ascii')
    chinese = '中文测试' * 170 + 'TRANSLATION_TAIL'
    original = 'Исходное сообщение ' * 30 + 'ORIGINAL_TAIL'
    with tempfile.TemporaryDirectory(prefix='cb-display-') as directory:
        directory = Path(directory)
        addon = build_package.generate_addon(directory / 'Addon')
        text = HARNESS.replace('__FORM__', widget_expression(addon / 'MainForm.(WidgetForm).xdb'))
        bridge = (addon / 'Bridge.lua').read_text(encoding='ascii')
        assert '__ADDON_VERSION__' not in bridge, 'unexpanded build version in generated Lua'
        values = {'__TITLE__': fixture.lua_bytes(('聊天翻译 v' + build_package.VERSION).encode('gbk')),
                  '__ADDON_VERSION__': fixture.literal(build_package.VERSION),
                  '__BRIDGE__': fixture.literal((addon / 'Bridge.lua').as_posix()),
                  '__CHINESE__': fixture.lua_bytes(chinese.encode('gbk')),
                  '__ORIGINAL__': fixture.lua_bytes(original.encode('gbk')),
                  '__CHINESE_HEX__': fixture.literal(chinese.encode('gbk').hex().upper()),
                  '__ORIGINAL_HEX__': fixture.literal(original.encode('gbk').hex().upper()),
                  '__CYRILLIC__': fixture.lua_bytes('Привет друзья добро пожаловать'.encode('gbk')),
                  '__GREEK__': fixture.lua_bytes('αβγ δεζη θικλ μνξο πρστ'.encode('gbk')),
                  '__WORD_WRAP__': fixture.lua_bytes(('Привет друзья добро пожаловать в нашу группу! ' * 9).encode('gbk')),
                  '__WORD_WRAP_HEX__': fixture.literal(('Привет друзья добро пожаловать в нашу группу! ' * 9).encode('gbk').hex().upper()),
                  '__LATIN_WRAP__': fixture.lua_bytes(('Hello friends welcome to the next dungeon party! ' * 9).encode('gbk')),
                  '__LATIN_WRAP_HEX__': fixture.literal(('Hello friends welcome to the next dungeon party! ' * 9).encode('gbk').hex().upper()),
                  '__MIXED_WRAP__': fixture.lua_bytes(('中文【物品：星辉法杖】 （全角１） Привет Ёжик WWW αβγ ' * 25).encode('gbk')),
                  '__WAITING__': fixture.lua_bytes('暂无此类消息'.encode('gbk')),
                  '__SELECTED__': fixture.literal('[+] '),
                  '__ACTION__': fixture.literal('[x] '),
                  '__CLEARED__': fixture.lua_bytes('已清'.encode('gbk')),
                  '__CLEAR_CAPTION__': fixture.lua_bytes('清屏'.encode('gbk')),
                  '__CURRENT_MYMEMORY__': fixture.lua_bytes('当前翻译：MyMemory'.encode('gbk')),
                  '__EXPANDED__': fixture.literal('[-] '),
                  '__ROUTINE_LABEL__': fixture.lua_bytes('综合显示日常'.encode('gbk')),
                  '__PEER_LABEL__': fixture.lua_bytes('查看此人消息'.encode('gbk')),
                  '__SAVED_LABEL__': fixture.lua_bytes('修改自动保存'.encode('gbk')),
                  '__UNREAD_PREFIX__': fixture.lua_bytes('新消息：'.encode('gbk')),
                  '__UNREAD_DIVIDER__': fixture.lua_bytes('—新消息—'.encode('gbk')),
                  '__NATIVE_COLOR_CASES__': native_color_cases()}
        for key, value in values.items():
            text = text.replace(key, value)
        test = directory / 'display.lua'
        test.write_text(text, encoding='ascii')
        subprocess.run([str(fixture.COMPILER), str(test)], check=True)
        color_text = HARNESS.split("CBReturnData={revision='fixture'", 1)[0] + COLOR_HARNESS
        color_text = color_text.replace('__FORM__', widget_expression(addon / 'MainForm.(WidgetForm).xdb'))
        for key, value in values.items():
            color_text = color_text.replace(key, value)
        color_test = directory / 'display_native_colors.lua'
        color_test.write_text(color_text, encoding='ascii')
        subprocess.run([str(fixture.COMPILER), str(color_test)], check=True)
        harness_prefix = HARNESS.split("CBReturnData={revision='fixture'", 1)[0]
        avatar_text = harness_prefix + 'saved=nil\n' + AVATAR_HARNESS
        avatar_text = avatar_text.replace('__FORM__', widget_expression(addon / 'MainForm.(WidgetForm).xdb'))
        for key, value in values.items():
            avatar_text = avatar_text.replace(key, value)
        avatar_test = directory / 'display_avatar.lua'
        avatar_test.write_text(avatar_text, encoding='ascii')
        subprocess.run([str(fixture.COMPILER), str(avatar_test)], check=True)
        theme_text = harness_prefix + THEME_MIGRATION_HARNESS
        theme_text = theme_text.replace('__FORM__', widget_expression(addon / 'MainForm.(WidgetForm).xdb'))
        for key, value in values.items():
            theme_text = theme_text.replace(key, value)
        theme_test = directory / 'display_theme_migration.lua'
        theme_test.write_text(theme_text, encoding='ascii')
        subprocess.run([str(fixture.COMPILER), str(theme_test)], check=True)
        item_text = HARNESS.split("CBReturnData={revision='fixture'", 1)[0] + ITEM_HARNESS
        item_text = item_text.replace('__FORM__', widget_expression(addon / 'MainForm.(WidgetForm).xdb'))
        for key, value in values.items():
            item_text = item_text.replace(key, value)
        item_test = directory / 'display_items.lua'
        item_test.write_text(item_text, encoding='ascii')
        subprocess.run([str(fixture.COMPILER), str(item_test)], check=True)
        import test_item_icons
        test_item_icons.run(addon, directory, HARNESS, ITEM_HARNESS)
        scroll_text = HARNESS.split("CBReturnData={revision='fixture'", 1)[0] + SCROLL_HARNESS
        scroll_text = scroll_text.replace('__FORM__', widget_expression(addon / 'MainForm.(WidgetForm).xdb'))
        for key, value in values.items():
            scroll_text = scroll_text.replace(key, value)
        scroll_test = directory / 'display_scroll.lua'
        scroll_test.write_text(scroll_text, encoding='ascii')
        subprocess.run([str(fixture.COMPILER), str(scroll_test)], check=True)
        status_text = HARNESS.split("CBReturnData={revision='fixture'", 1)[0] + STATUS_HARNESS
        status_text = status_text.replace('__FORM__', widget_expression(addon / 'MainForm.(WidgetForm).xdb'))
        status_values = {
            '__STATUS_ACTIVE__': '自动翻译中', '__STATUS_NOT_STARTED__': '未开启翻译',
            '__STATUS_WAIT_CONNECTION__': '等待助手连接', '__STATUS_UNCONFIRMED__': '连接未确认',
            '__STATUS_INTERACTION_PAUSED__': '界面操作中', '__STATUS_QUEUE_SYNC_PAUSED__': '状态同步暂缓',
            '__STATUS_CONNECTED_SERVICE__': '助手已连接 · 翻译服务提醒',
            '__STATUS_PAUSED_SERVICE__': '翻译已暂停 · 查看服务提醒', '__STATUS_QUEUE_PAUSED__': '队列:已暂停',
            '__STATUS_QUEUE_STALE__': '队列:状态待刷新', '__STATUS_QUEUE_IDLE__': '队列:空闲',
            '__STATUS_OLDEST__': '最久', '__STATUS_USED__': '已用', '__STATUS_SECONDS__': '秒',
            '__STATUS_TITLE__': '左键拖动标题', '__STATUS_RESIZE__': '右下角拉伸',
            '__STATUS_COMPACT_ONLINE__': '在线', '__STATUS_COMPACT_UNCONFIRMED__': '未确认',
            '__STATUS_ETA__': '预计', '__STATUS_REMAINING__': '剩余',
        }
        for key, value in status_values.items():
            status_text = status_text.replace(key, fixture.lua_bytes(value.encode('gbk')))
        for key, value in values.items():
            status_text = status_text.replace(key, value)
        # Exercise the complete inline regression too, including the legacy
        # color, wrapping, timer and geometry assertions on visible widgets.
        fallback = directory / 'Bridge-inline.lua'
        source = (addon / 'Bridge.lua').read_bytes()
        assert source.count(b'tightLayout=true') == 1
        fallback.write_bytes(source.replace(b'tightLayout=true', b'tightLayout=false'))
        inline_test = directory / 'display_status_inline.lua'
        inline_test.write_text(status_text.split('-- Compact status stays', 1)[0].replace(
            values['__BRIDGE__'], fixture.literal(fallback.as_posix())), encoding='ascii')
        subprocess.run([str(fixture.COMPILER), str(inline_test)], check=True)
        status_test = directory / 'display_status.lua'
        status_test.write_text(status_text, encoding='ascii')
        subprocess.run([str(fixture.COMPILER), str(status_test)], check=True)
        from test_package import verify_scroll_resources
        verify_scroll_resources(addon)
        main_form = ET.parse(addon / 'MainForm.(WidgetForm).xdb').getroot()
        assert main_form.findtext('Name') == 'LB_Allods_ChatBridge'
        child_refs = {item.get('href') for item in main_form.findall('Children/Item')}
        assert 'ReaderPanel.(WidgetPanel).xdb' in child_refs, 'reader backdrop widget is missing'
        for name, resource in (('BrandGlyph', 'WidgetTextView'), ('BrandSubtitle', 'WidgetTextView'),
                               ('ActiveViewTab', 'WidgetPanel'), ('ActiveChannelTab', 'WidgetPanel'),
                               ('ReaderAllChannels', 'WidgetButton'), ('ScrollBottom', 'WidgetButton'),
                               ('ReaderUnread', 'WidgetButton')):
            assert name + '.(' + resource + ').xdb' in child_refs, 'main form lacks new navigation/brand widget: ' + name
        for index in range(1, 9):
            name = 'Status' if index == 1 else 'Status' + str(index)
            assert name + '.(WidgetTextView).xdb' in child_refs, 'main form lacks an independent status line: ' + name
        lines = {'Line' + str(index) for index in range(1, 33)}
        for name in lines:
            line = ET.parse(addon / (name + '.(WidgetTextView).xdb')).getroot()
            assert line.findtext('TransparentInput') == 'false', 'equipment reader does not receive valued-object input: ' + name
            assert line.findtext('pickObjectsOnly') == 'true', 'reader intercepts ordinary text clicks: ' + name
        for path in addon.glob('*.(WidgetTextView).xdb'):
            text_view = ET.parse(path).getroot()
            if text_view.findtext('Name') not in lines:
                assert text_view.findtext('TransparentInput') == 'true', 'non-chat text became an input interceptor: ' + path.name
        reader = ET.parse(addon / 'ReaderPanel.(WidgetPanel).xdb').getroot()
        assert reader.findtext('Priority') == '10' and reader.findtext('TransparentInput') == 'true'
        assert reader.find('BackLayer').get('href') == 'SettingsBackground.(WidgetLayerTiledTexture).xdb'
        assert not (addon / 'Background.(WidgetLayerTiledTexture).xdb').exists()
        for obsolete in ('ChannelAll', 'ChannelPlayers', 'ChannelNpc', 'Channel1', 'ChannelPrev', 'ChannelNext', 'DensitySpacious', 'DensityCompact', 'DensityLabel', 'ChannelLabel', 'ChannelPage', 'Width', 'Previous', 'Next', 'UnreadNotice'):
            assert not list(addon.glob(obsolete + '.*')), 'obsolete channel range widget generated'
        panel = ET.parse(addon / 'SettingsPanel.(WidgetPanel).xdb').getroot()
        assert panel.findtext('Visible') == 'false'
        assert panel.findtext('TransparentInput') == 'false'
        assert panel.find('BackLayer').get('href') == 'SettingsBackground.(WidgetLayerTiledTexture).xdb'
        backdrop = ET.parse(addon / panel.find('BackLayer').get('href')).getroot()
        assert backdrop.find('Layout/LeftX').text == '20', 'window backdrop is not the official nine-slice frame'
        for theme, surface_color, border_color, card_color, input_color in build_package.THEMES:
            for suffix, color in (('Surface', surface_color), ('CardSurface', card_color), ('InputSurface', input_color)):
                surface = ET.parse(addon / (theme + suffix + '.(WidgetLayerTiledTexture).xdb')).getroot()
                assert surface.tag == 'WidgetLayerTiledTexture', 'rounded theme fill reverted to stretched rectangle'
                assert surface.findtext('Color') == color
                assert surface.find('textureItem').get('href') == 'ModernFill.(UISingleTexture).xdb'
                assert [int(surface.findtext('Layout/' + tag)) for tag in ('LeftX', 'MiddleX', 'RightX', 'TopY', 'MiddleY', 'BottomY')] == [8, 64, 8, 8, 64, 8], 'theme fill lost its full 80px texture slices or unscaled rounded corners'
                assert not (addon / (theme + suffix + '.(WidgetLayerSimpleTexture).xdb')).exists(), 'rectangular theme fill is still bundled'
            for suffix, surface_suffix in (('ReaderPanel', 'Surface'), ('SettingsPanel', 'CardSurface'), ('ComposePanel', 'CardSurface'), ('ComposeInputPanel', 'InputSurface')):
                themed = ET.parse(addon / (theme + suffix + '.(WidgetPanel).xdb')).getroot()
                assert themed.find('BackLayer').get('href') == theme + surface_suffix + '.(WidgetLayerTiledTexture).xdb'
                assert themed.find('FrontLayer').get('href') == theme + 'Background.(WidgetLayerTiledTexture).xdb'
                assert int(themed.findtext('Priority')) < 250, 'theme backdrop intercepts its controls'
        for name in build_package.BUTTONS:
            button = ET.parse(addon / (name + '.(WidgetButton).xdb')).getroot()
            assert int(button.findtext('Priority')) > int(panel.findtext('Priority')), 'background intercepts settings button'
            assert button.find('Header/Prototype') is None, 'external button dependency returned'
            variants = button.findall('Variants/Item')
            theme_count = 1 + len(build_package.THEMES)
            expected_count = theme_count * (2 if name in build_package.FLAT_TABS else 1)
            assert len(variants) == expected_count, 'button is missing local theme or flat-tab variants: ' + name
            assert button.find('Variants/Item/StateNormal/LayerMain').get('href') == 'SettingsButtonNormal.(WidgetLayerTiledTexture).xdb'
            assert button.find('Variants/Item/StatePushed/LayerMain') is not None
            assert button.find('Variants/Item/LayerHighlight') is not None
            for theme, variant in zip(build_package.THEMES, variants[1:theme_count]):
                prefix = theme[0] + 'Button'
                assert variant.find('StateNormal/LayerMain').get('href') == prefix + 'Normal.(WidgetLayerTiledTexture).xdb'
                assert variant.find('StatePushed/LayerMain').get('href') == prefix + 'Pressed.(WidgetLayerTiledTexture).xdb'
                assert variant.find('LayerHighlight').get('href') == prefix + 'Highlighted.(WidgetLayerTiledTexture).xdb'
                assert variant.find('StateNormal/FormatFileRef').get('href') == theme[0] + 'ButtonFormat.txt'
                assert variant.find('StatePushed/FormatFileRef').get('href') == theme[0] + 'ButtonFormat.txt'
                assert variant.findtext('Reaction') == 'button_click'
            for variant in variants[theme_count:]:
                assert variant.find('StateNormal/LayerMain') is None and variant.find('StatePushed/LayerMain') is None, 'flat tab retained raised button layers: ' + name
                assert variant.find('LayerHighlight') is None, 'flat tab retained a rectangular hover layer: ' + name
                assert variant.find('StateNormal/FormatFileRef').get('href') == 'FlatTabFormat.txt'
                assert variant.find('StatePushed/FormatFileRef').get('href') == 'FlatTabFormat.txt'
                assert variant.findtext('Reaction') == 'button_click', 'flat tab lost its click reaction: ' + name
            assert button.findtext('TextTag') == 'button_label'
            assert button.find('Variants/Item/StateNormal/FormatFileRef').get('href') == 'ButtonFormat.txt'
        for path in addon.glob('*.xdb'):
            for ref in ET.parse(path).iter():
                assert not ref.get('href', '').startswith('/'), 'settings assets depend on optional installed samples'
                assert ref.tag not in ('sourceFile', 'sourceFileCRC'), 'editor-only texture reference bundled'
        assert "shadow='1'" in (addon / 'ButtonFormat.txt').read_text(encoding='utf-16')
        modern_format = (addon / 'ModernButtonFormat.txt').read_text(encoding='utf-16')
        assert "shadow='0'" in modern_format and "color='0xFF172A3A'" in modern_format, 'pastel theme buttons lost their clear dark labels'
        for theme, *_ in build_package.THEMES:
            theme_format = (addon / (theme + 'ButtonFormat.txt')).read_text(encoding='utf-16')
            color = '0xFFEAF3FA' if theme == 'Graphite' else '0xFF172A3A'
            assert "shadow='0'" in theme_format and "color='" + color + "'" in theme_format, 'theme button caption has insufficient contrast: ' + theme
        flat_format = (addon / 'FlatTabFormat.txt').read_text(encoding='utf-16')
        assert "fontsize='15'" in flat_format and "shadow='0'" in flat_format, 'flat navigation lost its readable font'
    print('PASS: framed reader and settings backdrops, seven locally embedded button skins, explicit stacking, generated XDB references and ASCII-only Lua. Lua fixture only; live-game visuals remain to confirm.')


if __name__ == '__main__':
    main()
