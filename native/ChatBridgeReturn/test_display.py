"""Exercise the real display Lua and generated resources without touching a game."""
from pathlib import Path
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import build_package

HERE = Path(__file__).resolve().parent
import test_support as fixture


def widget_expression(path):
    """Load actual button variant labels so SetVariant resets match the game."""
    path = Path(path)
    root = ET.parse(path).getroot()
    children = [widget_expression(path.parent / item.attrib['href']) for item in root.findall('Children/Item')]
    arguments = [fixture.literal(root.findtext('Name')), '{' + ','.join(children) + '}']
    variants = root.findall('Variants/Item')
    if variants:
        labels = []
        for index, variant in enumerate(variants):
            reference = variant.find('TextFileRef')
            assert reference is not None, 'button variant lacks its static label'
            label = (path.parent / reference.attrib['href']).read_text(encoding='utf-16')
            labels.append('[%d]=%s' % (index, fixture.lua_bytes(label.encode('gbk'))))
        arguments.extend(('{' + ','.join(labels) + '}', fixture.literal(root.findtext('TextTag'))))
    return 'widget(%s)' % ','.join(arguments)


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
local saved,saveFails=nil,false
local reloads=0
local converter={fullVirtualSizeX=1920,fullVirtualSizeY=1080,realSizeX=3840,realSizeY=2160}
local function copy(value) local result={} for k,v in pairs(value) do result[k]=v end return result end
local function widget(name,children,variantLabels,textTag)
  local w={name=name,children={},values={},visible=true,variantLabels=variantLabels,textTag=textTag,placement={posX=0,posY=0,sizeX=100,sizeY=30}}
  for _,child in ipairs(children or {}) do w.children[child.name]=child end
  function w:GetName() return self.name end
  function w:GetChildUnchecked(name) return self.children[name] end
  function w:SetPlacementPlain(value) self.placement=copy(value) end
  function w:GetPlacementPlain() return copy(self.placement) end
  function w:SetFormat(value) self.format=value;self.classValues={} end
  function w:SetClassVal(name,value) self.classValues[name]=value end
  function w:SetVal(name,value) self.values[name]=value end
  function w:SetMultiline(value) self.multiline=value end
  function w:SetWrapText(value) self.wrap=value end
  function w:SetEllipsis(value) self.ellipsis=value end
  function w:Show(value) self.visible=value end
  function w:SetVariant(value)
    self.variant=value
    -- ButtonSafe:SetVariant restores the selected template's TextFileRef into
    -- TextTag. A subsequent SetVal must restore every dynamic player label.
    if self.variantLabels then
      assert(self.variantLabels[value]~=nil,'unknown button variant: '..self.name)
      self.values[self.textTag]=self.variantLabels[value]
      self.variantResets=(self.variantResets or 0)+1
    end
  end
  function w:DNDRegisterGeneric(dragOnly) assert(dragOnly);self.dndId=self.name=='ResizeHandle' and 78 or 77;return self.dndId end
  function w:DNDConfirmPickAttempt() self.picked=true end
  function w:DNDConfirmDropAttempt() self.dropped=true end
  function w:DNDCancelDrag() events.EVENT_DND_DRAG_CANCELLED() end
  function w:SetTextAttributes(_,_,values)
    self.textAttributes=copy(values)
    for key,value in pairs(values) do assert(type(key)=='string' and type(value)=='string','text attributes violate WString/string API') end
  end
  return w
end
common={
  LogInfo=function(_,value) logs[#logs+1]=value end,
  RegisterReactionHandler=function(fn,name) reactions[name]=fn end,
  RegisterEventHandler=function(fn,name) events[name]=fn end,
  GetPosConverterParams=function() return converter end,
  GetAddonSysName=function() return 'UserAddon/LB_Allods_ChatBridge' end,
  GetAddonInfo=function() return {managed=true} end,
  StateReloadManagedAddon=function() reloads=reloads+1 end,
}
advEvent={RegisterEventHandler=function(_,fn,name) events[name]=fn end}
userMods={
  ToWString=function(value) return value end,
  FromWString=function(value) return value end,
  GetGlobalConfigSection=function(name)
    assert(name=='LB_Allods_ChatBridgeDisplay' or name=='ChatBridgeReturnDisplay' or name=='LB_Allods_ChatBridgeDraft')
    return name=='LB_Allods_ChatBridgeDisplay' and saved or nil
  end,
  SetGlobalConfigSection=function(name,value)
    assert(name=='LB_Allods_ChatBridgeDisplay' or name=='LB_Allods_ChatBridgeDraft')
    if saveFails then error('fixture save failure') end
    saved=copy(value)
  end,
}
mainForm=__FORM__
CBReturnData={revision='fixture',channelRevision=1,observedChannels={CHAT_TYPE_PARTY,CHAT_TYPE_RAID,CHAT_TYPE_ZONE,CHAT_TYPE_WHISPER,CHAT_TYPE_GUILD,CHAT_TYPE_SAY,CHAT_TYPE_CUSTOM_UNKNOWN,-23456},hiddenChannels={CHAT_TYPE_ZONE},rows={{channel=77,who='506C61796572',orig=__ORIGINAL_HEX__,zh=__CHINESE_HEX__}}}
assert(loadfile(__BRIDGE__))()
local function click(name) reactions.button_click{widget=mainForm.children[name]} end
local function filterLogs()
  local result={};for _,value in ipairs(logs) do if value:find('CBRETURN|FILTER2|',1,true) then result[#result+1]=value end end
  return result
end
local w=mainForm.children
local function bodyValue(line)
  return (line.values.value or ''):gsub('^%[[^%]]+%] ','',1)
end
local function assertSelected(names,selected)
  for _,name in ipairs(names) do
    local text=w[name].values.button_label or ''
    assert((text:sub(1,4)==__SELECTED__)==(name==selected),'selected marker differs: '..name)
    assert(not text:sub(5):find(__SELECTED__,1,true),'selected marker repeated: '..name)
  end
end
assert(w.Compose.variantResets and w.Settings.variantResets,'button fixtures did not apply static variant labels')
assert(w.Title.values.value==__TITLE__,'display title must include the installed addon version')
assert(w.Title.placement.posX+w.Title.placement.sizeX<=w.Compose.placement.posX,'versioned title overlaps compose button')
assert(w.Line1.format:find("fontsize='22'",1,true),'default readable font missing')
assert(w.Line1.multiline and w.Line1.wrap,'multiline/wrap disabled')
assert(logs[1]=='CBRETURN|CHANNEL_COLORS|13','runtime color availability diagnostic missing or incorrect')
local longFixtureRows=CBReturnData.rows
CBReturnData.rows={{id='compact-default',who='',orig='',zh='74657874'}}
assert(loadfile(__BRIDGE__))()
assert(mainForm.placement.sizeX==700 and mainForm.placement.sizeY<360,'default short-chat window not compact')
CBReturnData.rows=longFixtureRows;assert(loadfile(__BRIDGE__))()
for _,name in ipairs({'FontNormal','FontLarge','FontHuge','Original','Nickname','ThemeSelect','ThemeNative','ThemeWarm','ThemeIce','ThemeForest','ThemeViolet','ThemeWine','ThemeGraphite','Restore','Refresh'}) do
  assert(not w[name].visible,'setting button leaked onto reading surface: '..name)
end
local function displayed(line)
  return bodyValue(line)..(line.format:find("name='original'",1,true) and (line.values.original or '') or '')
end
local function collect()
  for iteration=1,200 do
    local before=w.Page.values.value
    click('Previous')
    if before==w.Page.values.value then break end
  end
  local result={}
  for iteration=1,200 do
    for i=1,12 do local line=w['Line'..i];if line.visible then result[#result+1]=displayed(line) end end
    local before=w.Page.values.value
    click('Next')
    if before==w.Page.values.value then return table.concat(result):gsub('\n','') end
  end
  error('pagination did not terminate')
end
assert(collect()=='Player: '..__CHINESE__..' ('..__ORIGINAL__..')','inline translation/original lost, duplicated or split at a CP936 byte')
assert(w.Line1.format:find("<span color=",1,true) and w.Line1.format:find("parsing='no'",1,true),'safe inline valued-text formatting missing')
assert(w.Clear.visible and w.Clear.placement.posX>=w.DragHandle.placement.posX+w.DragHandle.placement.sizeX,'clear missing or drag area overlaps reading controls')
assert(not w.SettingsPanel.visible and not w.FontLabel.visible,'settings card or labels leaked into reading mode')
local collapsed=copy(mainForm.placement)
local collapsedLine=copy(w.Line1.placement)
click('Settings');assert(w.FontNormal.visible and w.SettingsTitle.visible and w.SettingsPanel.visible,'settings did not expand')
assert(w.Settings.values.button_label:sub(1,4)==__EXPANDED__,'expanded settings marker lost after skin selection')
assertSelected({'FontNormal','FontLarge','FontHuge'},'FontNormal')
assertSelected({'Original'},'Original');assertSelected({'Nickname'},'Nickname')
local themeButtons={'ThemeNative','ThemeWarm','ThemeIce','ThemeForest','ThemeViolet','ThemeWine','ThemeGraphite'}
assert(w.ThemeSelect.visible,'single theme dropdown selector missing')
for _,name in ipairs(themeButtons) do assert(not w[name].visible,'closed dropdown leaked option '..name) end
assert(not w.ThemeMenuPanel.visible,'closed theme dropdown leaked its backdrop')
assert(w.SettingsFooter.values.value:find(__SAVED_LABEL__,1,true),'save hint garbled')
local card=w.SettingsPanel.placement
local cardNames={'SettingsTitle','SettingsHint','FontLabel','DisplayLabel','ThemeLabel','SettingsFooter','FontNormal','FontLarge','FontHuge','Original','Nickname','ThemeSelect','Restore','Refresh'}
for _,name in ipairs(cardNames) do
  local p=w[name].placement
  assert(p.posX>=card.posX and p.posY>=card.posY and p.posX+p.sizeX<=card.posX+card.sizeX and p.posY+p.sizeY<=card.posY+card.sizeY,'setting escapes its card: '..name)
end
assert(card.posY>w.DragHandle.placement.posY+w.DragHandle.placement.sizeY,'settings backdrop covers drag handle')
assert(w.Line1.placement.posY>=card.posY+card.sizeY,'reading overlaps settings backdrop')
assert(card.sizeY==218 and w.Original.placement.posY==128 and w.Nickname.placement.posY==128 and w.ThemeSelect.placement.posY==165,'simplified settings card is not grouped into clear rows')
for _,name in ipairs({'DensityLabel','DensitySpacious','DensityCompact','ChannelLabel','ChannelPage','Channel1','Channel2','Channel3','Channel4','Channel5','Channel6','ChannelPrev','ChannelNext','Width','ChannelAll','ChannelPlayers','ChannelNpc'}) do
  assert(not w[name],'removed setting is still generated: '..name)
end
click('ThemeSelect')
assert(w.ThemeMenuPanel.visible,'theme dropdown did not expand')
assertSelected(themeButtons,'ThemeNative')
for _,name in ipairs(themeButtons) do
  assert(w[name].visible,'expanded dropdown is missing option '..name)
  local p,m=w[name].placement,w.ThemeMenuPanel.placement
  assert(p.posX>=m.posX and p.posY>=m.posY and p.posX+p.sizeX<=m.posX+m.sizeX and p.posY+p.sizeY<=m.posY+m.sizeY,'theme option escapes dropdown '..name)
end
for i=1,12 do assert(not w['Line'..i].visible,'reader text shows through theme dropdown') end
assert(not w.Page.visible and not w.Previous.visible and not w.Next.visible,'reader navigation shows through theme dropdown')
click('ThemeSelect');assert(not w.ThemeMenuPanel.visible,'theme selector did not close its dropdown')
assert(w.Line1.visible,'closing theme menu did not restore reading text')
local function selectTheme(name)
  assert(not w[name].visible,'theme options should start collapsed')
  click('ThemeSelect');assert(w[name].visible,'theme option not selectable')
  click(name)
  for _,option in ipairs(themeButtons) do assert(not w[option].visible,'selected theme did not close dropdown') end
end
CBReturnData.revision='acknowledged';CBReturnData.channelRevision=3;CBReturnData.hiddenChannels={3027}
assert(loadfile(__BRIDGE__))()
assert(#filterLogs()==0,'removed channel controls still emit filtering commands')
click('Settings')
click('Settings');assert(not w.SettingsPanel.visible and mainForm.placement.sizeY==collapsed.sizeY and w.Line1.placement.posY==collapsedLine.posY,'closing settings failed to restore reading layout')
assert(w.Settings.values.button_label:sub(1,4)~=__EXPANDED__,'closed settings retained expanded marker')
click('Settings')
click('FontHuge');assert(saved.fontSize==30,'large font preset failed');assertSelected({'FontNormal','FontLarge','FontHuge'},'FontHuge')
assert(w.Line1.format:find("fontsize='30'",1,true))
click('Original');assert(saved.showOriginal==false,'translation-only toggle failed');assertSelected({'Original'},nil)
assert(collect()=='Player: '..__CHINESE__,'translation-only pagination damaged text')
click('Original');assert(saved.showOriginal==true,'inline original toggle failed');assertSelected({'Original'},'Original')
assert(collect()=='Player: '..__CHINESE__..' ('..__ORIGINAL__..')','full inline original/translation pagination damaged text')
click('Nickname');assert(saved.showNickname==false and collect()==__CHINESE__..' ('..__ORIGINAL__..')','nickname visibility choice failed');assertSelected({'Nickname'},nil)
while true do local before=w.Page.values.value;click('Previous');if before==w.Page.values.value then break end end
assert(w.Line1.values.value:find('[#77] ',1,true),'hiding player nickname also hid originating channel')
click('Nickname');assert(saved.showNickname==true and collect()=='Player: '..__CHINESE__..' ('..__ORIGINAL__..')','nickname visibility did not restore');assertSelected({'Nickname'},'Nickname')
click('FontLarge');assert(saved.fontSize==26);assertSelected({'FontNormal','FontLarge','FontHuge'},'FontLarge')
click('FontNormal');assert(saved.fontSize==22);assertSelected({'FontNormal','FontLarge','FontHuge'},'FontNormal')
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
 {'graphite','Graphite','ThemeGraphite','0xFFBCCDE3',6},
}
local function assertTheme(selected,settingsVisible)
  assert(saved.theme==selected[1],'theme selection not saved: '..selected[1])
  assert(w.Title.format:find("color='"..selected[4].."'",1,true),'theme UI accent not applied: '..selected[1])
  for _,theme in ipairs(themes) do
    for _,suffix in ipairs({'ReaderPanel','SettingsPanel','ComposePanel','ComposeInputPanel'}) do
      local panel=w[theme[2]..suffix]
      assert(panel,'theme backdrop missing: '..theme[2]..suffix)
      local visible=theme==selected and (suffix=='ReaderPanel' or (suffix=='SettingsPanel' and settingsVisible))
      assert(panel.visible==visible,'theme backdrop visibility differs: '..theme[2]..suffix)
    end
    assert(not w[theme[3]].visible,'collapsed theme choice visibility differs: '..theme[3])
    assert(w[theme[3]].variant==selected[5],'theme choice did not adopt selected skin: '..theme[3])
  end
  for _,name in ipairs({'Compose','Clear','Settings','FontNormal','FontLarge','FontHuge','Original','Nickname','ThemeSelect','Restore','Refresh'}) do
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
  assert(key=='fontSize' or key=='showOriginal' or key=='showNickname' or key=='theme' or key=='displayVersion' or key=='partX' or key=='partY' or key=='remoteRevision' or key=='inlineVersion' or key=='clearedIds' or key=='windowWidth' or key=='windowHeight','unexpected private setting')
end
CBReturnData.rows={{channel=999,who='',orig='',zh='414141'},{channel=-10003,who='',orig='',zh='424242'},{channel=-10004,who='',orig='',zh='434343'}}
click('Original');assert(saved.showOriginal==false)
assert(saved.channel==nil and saved.hiddenChannels==nil,'removed channel preferences are still persisted')
assert(bodyValue(w.Line1)=='AAA' and not w.Line2.visible,'player filter did not retain unknown channels or hid historical NPC rows incorrectly')
assert(#CBReturnData.rows==3 and CBReturnData.rows[2].zh=='424242' and CBReturnData.rows[3].zh=='434343','display filter modified private history')
click('Settings');assert(not w.FontHuge.visible and not w.SettingsTitle.visible,'settings did not collapse')
assert(not w.Previous.visible and not w.Next.visible,'single-page navigation clutter remains')
assert(w.Line1.values.value:find('[#999] ',1,true),'unknown player channel label is missing')
-- Old NPC-only appearance preferences migrate without losing the reading style
-- or position. Existing history is filtered on display, never rewritten.
saved.channel='npc';saved.fontSize=22;saved.density='compact';saved.densityVersion=2;saved.wide=true;saved.hiddenChannels={[999]=true};saved.pendingChannels={[999]=true};saved.partX=0.08;saved.partY=0.16
assert(loadfile(__BRIDGE__))()
assert(saved.channel==nil and saved.hiddenChannels==nil and saved.pendingChannels==nil and saved.fontSize==22 and saved.wide==nil and saved.partX==0.08 and saved.partY==0.16 and saved.theme=='native' and saved.showNickname and saved.density==nil and saved.displayVersion==3 and mainForm.placement.sizeX==700,'removed density/width/filter preferences were not migrated')
assert(bodyValue(w.Line1)=='AAA' and not w.Line2.visible and #CBReturnData.rows==3,'legacy NPC range still masks player chat or changes history')
assert(w.Line1.format:find("fontsize='22'",1,true),'migrated font not applied')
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
local function wrappedText()
  while true do local before=w.Page.values.value;click('Previous');if before==w.Page.values.value then break end end
  local chunks={}
  for iteration=1,200 do
    for index=1,12 do local line=w['Line'..index];if line.visible then chunks[#chunks+1]=displayed(line) end end
    local before=w.Page.values.value;click('Next')
    if before==w.Page.values.value then return table.concat(chunks,'\n') end
  end
  error('word-wrap pagination did not terminate')
end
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
for index=1,12 do if w['Line'..index].visible then visibleCount=visibleCount+1 end end
assert(visibleCount==1 and bodyValue(w.Line1)=='message-13' and w.Page.values.value:find('2 / 2',1,true),'latest message page selection failed at 450px height')
click('Previous');visibleCount=0
for index=1,12 do if w['Line'..index].visible then visibleCount=visibleCount+1 end end
assert(visibleCount==12 and w.Page.values.value:find('1 / 2',1,true),'twelve short messages did not fit on one reading page')
click('Next');assert(bodyValue(w.Line1)=='message-13','newer-page navigation lost the latest message')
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
assertSelected({'Clear'},'Clear')
events.EVENT_SECOND_TIMER();assertSelected({'Clear'},'Clear')
events.EVENT_SECOND_TIMER();assertSelected({'Clear'},nil)
assert(bodyValue(w.Line1)==__WAITING__,'cleared rows returned when confirmation expired')
assert(loadfile(__BRIDGE__))()
assert(bodyValue(w.Line1)==__WAITING__ and not w.Line2.visible,'cleared rows returned after self reload')
CBReturnData.rowOrder='oldest-first';CBReturnData.rows[#CBReturnData.rows+1]={id='next',channel=77,who='',zh='6E6577',orig=''}
assert(loadfile(__BRIDGE__))()
assert(bodyValue(w.Line1)=='new' and not w.Line2.visible,'new same-text row was hidden after clearing')
click('Settings');click('Restore')
assert(#saved.clearedIds==2 and bodyValue(w.Line1)=='new' and saved.theme=='native' and saved.showNickname and saved.density~='compact','restore defaults undid clear or did not reset appearance')
assertSelected({'Restore'},'Restore')
events.EVENT_SECOND_TIMER();assertSelected({'Restore'},'Restore')
events.EVENT_SECOND_TIMER();assertSelected({'Restore'},nil)
assertSelected({'FontNormal','FontLarge','FontHuge'},'FontNormal')
click('ThemeSelect');assertSelected(themeButtons,'ThemeNative');click('ThemeSelect')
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
for index=1,70 do
  CBReturnData.rows={{id='bounded-'..index,channel=77,who='',orig='',zh='626F6479'}}
  assert(loadfile(__BRIDGE__))();click('Clear')
end
assert(#saved.clearedIds==64 and saved.clearedIds[1]=='bounded-7' and saved.clearedIds[64]=='bounded-70','clear tombstones are unbounded or evict wrong IDs')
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
events.EVENT_DND_DRAG_TO{srcId=77,posX=300,posY=200}
assert(not w.DragHandle.picked and mainForm.placement.posX==before.posX,'drag accepted without Alt')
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
saveFails=true;click('Settings');click('FontLarge')
assert(w.Status.format:find('0xFFFFB45C',1,true),'save failure not visible')
local failure=false
for _,entry in ipairs(logs) do if entry:find('DISPLAY_SAVE_FAILED',1,true) then failure=true end end
assert(failure,'save failure not logged')
saveFails=false;click('Restore')
assert(saved.fontSize==22 and saved.showOriginal and saved.wide==nil and saved.channel==nil and saved.displayVersion==3,'one-click defaults failed')
for i=1,5 do events.EVENT_SECOND_TIMER() end
local heartbeat=false
for _,entry in ipairs(logs) do if entry=='CBRETURN|HEARTBEAT|fixture|0' then heartbeat=true end end
assert(heartbeat,'privacy-safe liveness heartbeat missing')
click('Refresh');assert(reloads==1,'official self refresh no longer works')
-- Remote preview applies once. Local game choices survive same-revision reloads.
CBReturnData.settings={fontSize=22};CBReturnData.settingsRevision=100
assert(loadfile(__BRIDGE__))()
assert(saved.fontSize==22 and saved.remoteRevision==100,'new EXE reading choice not applied')
click('Settings');click('FontHuge');assert(saved.fontSize==30)
assert(loadfile(__BRIDGE__))()
assert(saved.fontSize==30,'same remote revision overwrote local reading choice')
CBReturnData.settings={fontSize=18};CBReturnData.settingsRevision=101
assert(loadfile(__BRIDGE__))();assert(saved.fontSize==22 and saved.remoteRevision==101,'new remote revision ignored')
click('Settings');click('FontHuge');local fontBeforeChannelSync=saved.fontSize
CBReturnData.channelRevision=4;CBReturnData.hiddenChannels={3027};assert(loadfile(__BRIDGE__))()
assert(saved.fontSize==fontBeforeChannelSync and saved.remoteRevision==101 and bodyValue(w.Line1)=='AAA','obsolete channel publication overwrote font or hid player chat')
-- Configurable automatic reload never interrupts settings, dragging, or history.
CBReturnData.auto=true;CBReturnData.refreshSeconds=7;assert(loadfile(__BRIDGE__))();click('Settings')
for i=1,10 do events.EVENT_SECOND_TIMER() end
assert(reloads==1,'automatic reload interrupted settings')
click('Settings');events.EVENT_DND_PICK_ATTEMPT{srcId=77,kbFlags=KBF_ALT,posX=0,posY=0}
for i=1,10 do events.EVENT_SECOND_TIMER() end
assert(reloads==1,'automatic reload interrupted dragging')
events.EVENT_DND_DRAG_CANCELLED();events.EVENT_SECOND_TIMER()
assert(reloads==2,'automatic refresh did not resume after dragging')
assert(loadfile(__BRIDGE__))()
for i=1,6 do events.EVENT_SECOND_TIMER() end
assert(reloads==2,'configured seven-second refresh happened too early')
events.EVENT_SECOND_TIMER();assert(reloads==3,'configured seven-second refresh missing')
CBReturnData.rows={{channel=77,who='',zh=__CHINESE_HEX__,orig=''}}
assert(loadfile(__BRIDGE__))();click('Previous')
for i=1,10 do events.EVENT_SECOND_TIMER() end
assert(reloads==3,'automatic reload interrupted history reading')
click('Next')
for i=1,7 do events.EVENT_SECOND_TIMER() end
assert(reloads==4,'automatic refresh did not resume on latest page')
CBReturnData.refreshSeconds=-99;assert(loadfile(__BRIDGE__))()
events.EVENT_SECOND_TIMER();assert(reloads==4,'minimum interval was not clamped')
events.EVENT_SECOND_TIMER();assert(reloads==5,'minimum two-second interval missing')
CBReturnData.refreshSeconds=9999;assert(loadfile(__BRIDGE__))()
for i=1,59 do events.EVENT_SECOND_TIMER() end
assert(reloads==5,'maximum interval was not clamped')
events.EVENT_SECOND_TIMER();assert(reloads==6,'maximum sixty-second interval missing')
-- A low virtual screen keeps the settings controls in view; reading resumes
-- after closing the card without losing the current source rows.
converter.fullVirtualSizeX=600;converter.fullVirtualSizeY=320
assert(loadfile(__BRIDGE__))();click('Settings')
assert(w.SettingsPanel.visible and mainForm.placement.sizeY<=320 and mainForm.placement.posY+mainForm.placement.sizeY<=320,'low-screen settings escaped screen')
local restoreChoice=w.Restore.placement;local refreshChoice=w.Refresh.placement
assert(restoreChoice.posX+restoreChoice.sizeX<=refreshChoice.posX,'narrow settings restore control overlaps refresh')
for i=1,12 do assert(not w['Line'..i].visible,'low-screen card overlaps reading rows') end
assert(not w.Page.visible and not w.Previous.visible and not w.Next.visible,'low-screen pagination overlaps settings card')
click('Settings')
assert(not w.SettingsPanel.visible and w.Line1.visible and w.Line1.placement.posY==60 and mainForm.placement.sizeY<=320,'low-screen reading did not resume')
assert(w.Title.values.value==__TITLE__ and w.Title.placement.sizeX>0,'narrow-screen title lost its version')
assert(w.Title.placement.posX+w.Title.placement.sizeX<=w.Compose.placement.posX,'narrow-screen versioned title overlaps compose button')
print('PASS: chronological chat and legacy order, persistent clear with new same-text records, safe bracketed inline originals, native ChatLog CSS/default/custom colors with lazy constants and denied-access fallbacks, player-configurable font/nickname/seven transparent themes with a collapsible dropdown, fixed comfortable spacing, persistent settings and migration, fixed player chat with unknown channels, compact transparent reading, low-screen layout, transparent compact UI, Alt-only official scaled drag/drop/cancel/persistence, remote font revision, historical NPC display filtering, lossless CP936 pagination, configurable 2..60s safe auto-refresh')
'''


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
        values = {'__TITLE__': fixture.literal('LB_Allods_ChatBridge v' + build_package.VERSION),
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
                  '__WAITING__': fixture.lua_bytes('等待新译文'.encode('gbk')),
                  '__SELECTED__': fixture.literal('[x] '),
                  '__EXPANDED__': fixture.literal('[-] '),
                  '__SAVED_LABEL__': fixture.lua_bytes('修改自动保存'.encode('gbk'))}
        for key, value in values.items():
            text = text.replace(key, value)
        test = directory / 'display.lua'
        test.write_text(text, encoding='ascii')
        subprocess.run([str(fixture.COMPILER), str(test)], check=True)
        main_form = ET.parse(addon / 'MainForm.(WidgetForm).xdb').getroot()
        assert main_form.findtext('Name') == 'LB_Allods_ChatBridge'
        child_refs = {item.get('href') for item in main_form.findall('Children/Item')}
        assert 'ReaderPanel.(WidgetPanel).xdb' in child_refs, 'reader backdrop widget is missing'
        reader = ET.parse(addon / 'ReaderPanel.(WidgetPanel).xdb').getroot()
        assert reader.findtext('Priority') == '10' and reader.findtext('TransparentInput') == 'true'
        assert reader.find('BackLayer').get('href') == 'SettingsBackground.(WidgetLayerTiledTexture).xdb'
        assert not (addon / 'Background.(WidgetLayerTiledTexture).xdb').exists()
        for obsolete in ('ChannelAll', 'ChannelPlayers', 'ChannelNpc', 'Channel1', 'ChannelPrev', 'ChannelNext', 'DensitySpacious', 'DensityCompact', 'DensityLabel', 'ChannelLabel', 'ChannelPage', 'Width'):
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
            assert len(variants) == 1 + len(build_package.THEMES), 'button is missing seven local theme skins'
            if name in ('Previous', 'Next'):
                assert variants[0].find('.//LayerMain') is None and variants[0].find('LayerHighlight') is None, 'native reading controls gained opaque textures'
            else:
                assert button.find('Variants/Item/StateNormal/LayerMain').get('href') == 'SettingsButtonNormal.(WidgetLayerTiledTexture).xdb'
                assert button.find('Variants/Item/StatePushed/LayerMain') is not None
                assert button.find('Variants/Item/LayerHighlight') is not None
            for theme, variant in zip(build_package.THEMES, variants[1:]):
                prefix = theme[0] + 'Button'
                assert variant.find('StateNormal/LayerMain').get('href') == prefix + 'Normal.(WidgetLayerTiledTexture).xdb'
                assert variant.find('StatePushed/LayerMain').get('href') == prefix + 'Pressed.(WidgetLayerTiledTexture).xdb'
                assert variant.find('LayerHighlight').get('href') == prefix + 'Highlighted.(WidgetLayerTiledTexture).xdb'
                assert variant.find('StateNormal/FormatFileRef').get('href') == 'ModernButtonFormat.txt'
                assert variant.find('StatePushed/FormatFileRef').get('href') == 'ModernButtonFormat.txt'
                assert variant.findtext('Reaction') == 'button_click'
            assert button.findtext('TextTag') == 'button_label'
            assert button.find('Variants/Item/StateNormal/FormatFileRef').get('href') == 'ButtonFormat.txt'
        for path in addon.glob('*.xdb'):
            for ref in ET.parse(path).iter():
                assert not ref.get('href', '').startswith('/'), 'settings assets depend on optional installed samples'
                assert ref.tag not in ('sourceFile', 'sourceFileCRC'), 'editor-only texture reference bundled'
        assert "shadow='1'" in (addon / 'ButtonFormat.txt').read_text(encoding='utf-16')
        modern_format = (addon / 'ModernButtonFormat.txt').read_text(encoding='utf-16')
        assert "shadow='0'" in modern_format and "color='0xFF2A1D24'" in modern_format, 'pastel theme buttons lost their clear dark labels'
    print('PASS: framed reader and settings backdrops, seven locally embedded button skins, explicit stacking, generated XDB references and ASCII-only Lua. Lua fixture only; live-game visuals remain to confirm.')


if __name__ == '__main__':
    main()
