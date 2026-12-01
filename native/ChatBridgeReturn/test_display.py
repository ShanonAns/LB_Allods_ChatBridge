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
local saved,saveFails=nil,false
local reloads=0
local converter={fullVirtualSizeX=1920,fullVirtualSizeY=1080,realSizeX=3840,realSizeY=2160}
''' + fixture.WIDGET_HARNESS + r'''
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
local function click(name)
  reactions.button_click{widget=mainForm.children[name]}
end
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
assert(not w.Previous.visible and not w.Next.visible and not w.ScrollBar.visible,'navigation controls should stay hidden while all chat history fits')
CBReturnData.rows=longFixtureRows;assert(loadfile(__BRIDGE__))()
for _,name in ipairs({'FontDown','FontUp','Original','Nickname','Timestamp','Channel','ThemeSelect','ThemeNative','ThemeWarm','ThemeIce','ThemeForest','ThemeViolet','ThemeWine','ThemeGraphite','Restore','Refresh'}) do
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
  local result,previous,previousStart={},{},nil
  for iteration=1,200 do
    local current={}
    for i=1,12 do local line=w['Line'..i];if line.visible then current[#current+1]=displayed(line) end end
    local start=tonumber((w.Page.values.value or ''):match('(%d+)%s*/%s*%d+%s*$')) or 1
    local overlap=previousStart and math.max(0,math.min(#previous,#current,previousStart+#previous-start)) or 0
    for i=overlap+1,#current do result[#result+1]=current[i] end
    local before=w.Page.values.value
    click('Next')
    previous,previousStart=current,start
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
click('Settings');assert(w.FontDown.visible and w.FontUp.visible and w.SettingsTitle.visible and w.SettingsPanel.visible,'settings did not expand')
assert(w.Settings.values.button_label:sub(1,4)==__EXPANDED__,'expanded settings marker lost after skin selection')
assertSelected({'Original'},'Original');assertSelected({'Nickname'},'Nickname')
assert(w.FontValue.values.value=='22','font value does not show the current size')
assertSelected({'Timestamp'},nil);assertSelected({'Channel'},'Channel')
local themeButtons={'ThemeNative','ThemeWarm','ThemeIce','ThemeForest','ThemeViolet','ThemeWine','ThemeGraphite'}
assert(w.ThemeSelect.visible,'single theme dropdown selector missing')
for _,name in ipairs(themeButtons) do assert(not w[name].visible,'closed dropdown leaked option '..name) end
assert(not w.ThemeMenuPanel.visible,'closed theme dropdown leaked its backdrop')
assert(w.SettingsFooter.values.value:find(__SAVED_LABEL__,1,true),'save hint garbled')
local card=w.SettingsPanel.placement
local cardNames={'SettingsTitle','SettingsHint','FontLabel','FontValue','DisplayLabel','ThemeLabel','SettingsFooter','FontDown','FontUp','Original','Nickname','Timestamp','Channel','ThemeSelect','Restore','Refresh'}
for _,name in ipairs(cardNames) do
  local p=w[name].placement
  assert(p.posX>=card.posX and p.posY>=card.posY and p.posX+p.sizeX<=card.posX+card.sizeX and p.posY+p.sizeY<=card.posY+card.sizeY,'setting escapes its card: '..name)
end
assert(card.posY>w.DragHandle.placement.posY+w.DragHandle.placement.sizeY,'settings backdrop covers drag handle')
assert(w.Line1.placement.posY>=card.posY+card.sizeY,'reading overlaps settings backdrop')
assert(card.sizeY==260 and w.Original.placement.posY==card.posY+72 and w.Nickname.placement.posY==card.posY+72 and w.Timestamp.placement.posY==card.posY+109 and w.Channel.placement.posY==card.posY+109 and w.ThemeSelect.placement.posY==card.posY+146,'settings card is not grouped into font, display and theme rows')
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
if w.SettingsPanel.visible then click('Settings') end
assert(not w.SettingsPanel.visible and w.Line1.placement.posY==collapsedLine.posY,'closing settings failed to restore reading layout')
assert(w.Settings.values.button_label:sub(1,4)~=__EXPANDED__,'closed settings retained expanded marker')
click('Settings')
CBReturnData.rows[1].capturedAtMs=1760000000000
click('Timestamp');click('Settings');click('ScrollTop');assert(saved.showTimestamp==true and w.Line1.values.value:match('^%[%d%d:%d%d%] %[#77%] '),'timestamp toggle or formatted prefix failed');click('Settings')
click('Channel');assert(saved.showChannel==false and not w.Line1.values.value:find('[#77]',1,true),'channel prefix did not hide independently')
click('Channel');click('Timestamp');assert(saved.showChannel==true and saved.showTimestamp==false,'display toggles did not restore their defaults')
click('FontUp');assert(saved.fontSize==24,'font increase failed');assert(w.FontValue.values.value=='24','font value did not update')
for _=1,20 do click('FontUp') end
assert(saved.fontSize==30 and w.FontValue.values.value=='30','font upper bound failed');click('FontUp');assert(saved.fontSize==30,'font exceeded upper bound')
assert(w.Line1.format:find("fontsize='30'",1,true))
click('Original');assert(saved.showOriginal==false,'translation-only toggle failed');assertSelected({'Original'},nil)
assert(collect()=='Player: '..__CHINESE__,'translation-only pagination damaged text')
click('Original');assert(saved.showOriginal==true,'inline original toggle failed');assertSelected({'Original'},'Original')
assert(collect()=='Player: '..__CHINESE__..' ('..__ORIGINAL__..')','full inline original/translation pagination damaged text')
click('Nickname');assert(saved.showNickname==false and collect()==__CHINESE__..' ('..__ORIGINAL__..')','nickname visibility choice failed');assertSelected({'Nickname'},nil)
while true do local before=w.Page.values.value;click('Previous');if before==w.Page.values.value then break end end
assert(w.Line1.values.value:find('[#77] ',1,true),'hiding player nickname also hid originating channel')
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
  for _,name in ipairs({'Compose','Clear','Settings','FontDown','FontUp','Original','Nickname','Timestamp','Channel','ThemeSelect','Restore','Refresh'}) do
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
  assert(key=='fontSize' or key=='showOriginal' or key=='showNickname' or key=='showTimestamp' or key=='showChannel' or key=='theme' or key=='displayVersion' or key=='partX' or key=='partY' or key=='remoteRevision' or key=='inlineVersion' or key=='clearedIds' or key=='windowWidth' or key=='windowHeight' or key=='view' or key=='viewVersion' or key=='showRoutine' or key=='showCombat','unexpected private setting')
end
-- Mixed reading uses one immutable chronological source list. The default
-- comprehensive view retains conversations/important notices without loot/XP
-- or combat spam; dedicated views still expose all matching rows.
saved.showOriginal=true;saved.view='all';saved.showRoutine=false;saved.showCombat=false;saved.viewVersion=1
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
local viewButtons={'ViewAll','ViewPlayers','ViewSystem','ViewNpc','ViewCombat'}
assertSelected(viewButtons,'ViewAll')
for i,name in ipairs(viewButtons) do
  local p=w[name].placement
  assert(w[name].visible and p.posY>=w.Status.placement.posY+w.Status.placement.sizeY,'reading filter overlaps status: '..name)
  if i>1 then local q=w[viewButtons[i-1]].placement;assert(p.posX>=q.posX+q.sizeX,'reading filters overlap') end
  assert(p.posY+p.sizeY<=w.Line1.placement.posY,'reading filter overlaps messages')
end
click('ViewSystem');assert(saved.view=='system' and collect()=='WARNDAILYLOOTFRIENDERROR','system view did not expose routine categories chronologically')
assertSelected(viewButtons,'ViewSystem')
assert(w.Line1.classValues.channel_style=='LogColorOrange','warning lost its native orange classification')
assert(w.Line5.classValues.channel_style=='LogColorRed','error lost its native red classification')
click('ViewNpc');assert(collect()=='BBBCCCSHOUT','NPC say/private/shout was not preserved or echoed as its own original')
click('ViewCombat');assert(collect()=='HITSTAR','combat and astral records are unavailable in their dedicated view')
click('ViewPlayers');assert(collect()=='AAAUNKNOWN','unknown signed player channel was misclassified')
assert(w.Line1.values.value:find('[#999] ',1,true),'unknown player channel label is missing')
assert(#CBReturnData.rows==12 and CBReturnData.rows[4].zh=='4441494C59' and CBReturnData.rows[9].zh=='53544152','view switching altered source history')
click('ViewAll');click('Settings')
for _,name in ipairs(viewButtons) do assert(not w[name].visible,'reading filter leaked over the settings card') end
assert(w.Routine.visible and w.Combat.visible,'comprehensive display switches missing')
click('Routine');assert(saved.showRoutine and not saved.showCombat,'routine switch changed combat preference')
click('Settings');assert(collect()=='AAABBBWARNDAILYLOOTCCCFRIENDUNKNOWNSHOUTERROR','routine opt-in did not extend the comprehensive view')
click('Settings');click('Combat');click('Settings')
assert(collect()=='AAABBBWARNDAILYLOOTCCCFRIENDHITSTARUNKNOWNSHOUTERROR','combat opt-in did not extend the comprehensive view')
assert(loadfile(__BRIDGE__))();assert(saved.view=='all' and saved.showRoutine and saved.showCombat,'reading choices were not persisted')
-- Clear only affects the selected view; category changes recover other rows.
click('ViewCombat');click('Clear');click('ViewPlayers');assert(collect()=='AAAUNKNOWN','clearing a category cleared another category')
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
CBReturnData.rows=mixedRows;click('ViewAll')
assert(collect()=='AAABBBWARNDAILYLOOTCCCFRIENDHITSTARUNKNOWNSHOUTERROR','temporary category checks altered mixed history or comprehensive preferences')
-- Old NPC-only preferences are appearance migration data, not new filters.
saved.channel='npc';saved.fontSize=22;saved.density='compact';saved.densityVersion=2;saved.wide=true;saved.hiddenChannels={[999]=true};saved.pendingChannels={[999]=true};saved.partX=0.08;saved.partY=0.16
saved.view=nil;saved.viewVersion=nil;saved.showRoutine=nil;saved.showCombat=nil
assert(loadfile(__BRIDGE__))()
assert(saved.channel==nil and saved.hiddenChannels==nil and saved.pendingChannels==nil and saved.fontSize==22 and saved.wide==nil and saved.partX==0.08 and saved.partY==0.16 and saved.theme=='native' and saved.showNickname and saved.density==nil and saved.displayVersion==3 and mainForm.placement.sizeX==700,'removed density/width/filter preferences were not migrated')
assert(saved.view=='all' and saved.viewVersion==1 and saved.showRoutine==false and saved.showCombat==false and collect()==defaultMixed,'new mixed reading defaults were not migrated independently of old NPC preferences')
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
local densityPageRows=visibleCount
assert(visibleCount>=8 and visibleCount<=12 and bodyValue(w['Line'..visibleCount])=='message-13' and w.Previous.visible and w.Next.visible and w.Page.values.value:find(tostring(14-visibleCount)..'/13',1,true),'overflow paging controls or latest history selection failed at 450px height')
click('Previous');visibleCount=0
for index=1,12 do if w['Line'..index].visible then visibleCount=visibleCount+1 end end
assert(visibleCount==densityPageRows and bodyValue(w.Line1)=='message-1' and w.Page.values.value:find('1/13',1,true),'older-page navigation did not move by one visible page')
click('Next');assert(bodyValue(w['Line'..densityPageRows])=='message-13','newer-page navigation lost the latest message')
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
assert(w.FontValue.values.value==tostring(saved.fontSize),'font display is synchronized')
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
saveFails=true;click('Settings');click('FontUp')
assert(w.Status.format:find('0xFFFFB45C',1,true),'save failure not visible')
local failure=false
for _,entry in ipairs(logs) do if entry:find('DISPLAY_SAVE_FAILED',1,true) then failure=true end end
assert(failure,'save failure not logged')
saveFails=false;click('Restore')
assert(saved.fontSize==22 and saved.showOriginal and saved.wide==nil and saved.channel==nil and saved.displayVersion==3,'one-click defaults failed')
for i=1,5 do events.EVENT_SECOND_TIMER() end
local heartbeat=false
for _,entry in ipairs(logs) do if entry=='CBRETURN|HEARTBEAT|fixture|0|0' then heartbeat=true end end
assert(heartbeat,'privacy-safe liveness heartbeat missing')
click('Refresh');assert(reloads==1,'official self refresh no longer works')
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
assert(not w.SettingsPanel.visible and w.Line1.visible and w.Line1.placement.posY>=w.Status.placement.posY+w.Status.placement.sizeY and mainForm.placement.sizeY<=320,'low-screen reading did not resume below the wrapped status')
assert(w.Title.values.value==__TITLE__ and w.Title.placement.sizeX>0,'narrow-screen title lost its version')
assert(w.Title.placement.posX+w.Title.placement.sizeX<=w.Compose.placement.posX,'narrow-screen versioned title overlaps compose button')
print('PASS: chronological chat and legacy order, persistent clear with new same-text records, safe bracketed inline originals, native ChatLog CSS/default/custom colors with lazy constants and denied-access fallbacks, player-configurable font/nickname/seven transparent themes with a collapsible dropdown, fixed comfortable spacing, persistent settings and migration, mixed chronological player/system/NPC/combat views with routine/combat opt-ins and display-only passthrough, compact transparent reading, low-screen layout, transparent compact UI, Alt-only official scaled drag/drop/cancel/persistence, remote font revision, category-scoped clear without source-history mutation, lossless CP936 pagination, configurable 2..60s safe auto-refresh')
'''


SCROLL_HARNESS = r'''
local function hex(value) return (value:gsub('.',function(c) return string.format('%02X',c:byte()) end)) end
local function click(name) reactions.button_click{widget=mainForm.children[name]} end
local function fresh(width,height,total,realScale,font)
  saved={fontSize=font or 22,showOriginal=false,showNickname=false,showChannel=false,theme='native',
    inlineVersion=1,displayVersion=3,windowWidth=width,windowHeight=height,partX=0.02,partY=0.12}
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
  for _,name in ipairs({'Previous','Page','Next'}) do
    local item=w[name];local p=item.placement
    if item:IsVisibleEx() then
      assert(p.posX>=0 and p.posY>=0 and p.posX+p.sizeX<=mainForm.placement.sizeX+1 and p.posY+p.sizeY<=mainForm.placement.sizeY+1,'footer control leaves frame: '..name)
    end
  end
  local function separate(first,second)
    local a,b=w[first],w[second]
    if not a:IsVisibleEx() or not b:IsVisibleEx() then return end
    local p,q=a.placement,b.placement
    assert(p.posX+p.sizeX<=q.posX+1 or q.posX+q.sizeX<=p.posX+1 or p.posY+p.sizeY<=q.posY+1 or q.posY+q.sizeY<=p.posY+1,first..' overlaps '..second)
  end
  separate('Previous','Page');separate('Page','Next');separate('Previous','Next')
  separate('Next','ResizeHandle');separate('Next','ResizeGrip')
  local next,handle=w.Next,w.ResizeHandle
  local p,q=next.placement,handle.placement
  if next:IsVisibleEx() and handle:IsVisibleEx() and p.posY<q.posY+q.sizeY and q.posY<p.posY+p.sizeY then
    assert(q.posX-p.posX-p.sizeX>=9,'newer button lacks a clear gap before resize handle')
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
    assert(p.posY+p.sizeY<=w.ScrollLatest.placement.posY+1,'track overlaps latest arrow')
    assert(w.ScrollLatest.placement.posY+w.ScrollLatest.placement.sizeY<=w.Page.placement.posY+1,'latest arrow overlaps footer')
    local first,total=viewport();assert(total==80,'scroll fixture unexpectedly reflowed short messages')
    assert(slider.stepsCount>=1 and slider:GetPos()==first-1,'native slider position and visible rows differ')
    local pageRows=total-slider.stepsCount
    local scale=mainForm.placement.sizeX/700
    scale=math.max(0.65,math.min(1.25,scale))
    local minimum=math.min(math.max(1,math.floor(q.sizeY/2)),math.max(1,math.floor(24*scale+0.5)))
    local expected=math.min(q.sizeY,math.max(minimum,math.floor(q.sizeY*pageRows/total+0.5)))
    assert(t.sizeY==expected,'native thumb does not represent visible fraction of history')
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
      click('Previous');dragTo(2);assert(viewport()==3,'previous-page navigation blocked slider drag')
      click('Next');dragTo(1);assert(viewport()==2,'next-page navigation blocked slider drag')
      click('ScrollLatest');assert(slider:GetPos()==slider.stepsCount,'latest button failed to sync thumb');geometry()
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
assert(tallSlider.placement.sizeY>shortTrack and tallThumb.placement.sizeY>shortThumb,'height change did not resize native track and thumb')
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
  assert(not bar:IsVisibleEx() and not slider:IsVisibleEx() and not thumb:IsVisibleEx(),'fitting chat exposed scrollbar templates')
end
print('PASS: native scrollbar hierarchy, inherited visibility, partial placements and BOTH stretching, right edge geometry across 1x/2x and 420..875px, font22/30 footer bounds with a clear newer-button/corner gap, proportional thumbs including short tracks, wheel/drag/page transitions, top/latest limits, settings/composer bounds, stale reactions and bounded synchronous/asynchronous echoes')
'''



STATUS_HARNESS = r'''
-- An active assistant needs enabled capture, a game receipt and fresh data.
local clockMs,sequence=1796083200000,0
local function hex(value) return (value:gsub('.',function(c) return string.format('%02X',c:byte()) end)) end
local function click(name) reactions.button_click{widget=mainForm.children[name]} end
local function status() return mainForm.children.Status.values.value or '' end
local function has(value) return status():find(value,1,true)~=nil end
local function expect(value) assert(has(value),'missing status text: '..hex(value)..' in '..hex(status())) end
local function absent(value) assert(not has(value),'unexpected status text: '..hex(value)..' in '..hex(status())) end
local function red()
  local color=(mainForm.children.Status.format or ''):match("color='0xFF(%x%x%x%x%x%x)'")
  assert(color,'status has no explicit color')
  local r,g,b=tonumber(color:sub(1,2),16),tonumber(color:sub(3,4),16),tonumber(color:sub(5,6),16)
  assert(r>=200 and r-g>=40 and r-b>=40,'inactive/unconfirmed status is not red: '..color)
end
local function active()
  expect(__STATUS_ACTIVE__)
  absent(__STATUS_NOT_STARTED__);absent(__STATUS_WAIT_CONNECTION__);absent(__STATUS_UNCONFIRMED__)
end
local function inactive(value) expect(value);absent(__STATUS_ACTIVE__);red() end
local function fresh(options)
  options=options or {};sequence=sequence+1;clockMs=1796083200000
  saved={fontSize=22,showOriginal=false,showNickname=false,showChannel=false,theme='native',inlineVersion=1,displayVersion=3,
    windowWidth=options.width or 700,windowHeight=options.height or 390,partX=0.02,partY=0.12}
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
expect('Alt');expect(__STATUS_TITLE__);expect(__STATUS_RESIZE__)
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

-- A second timer changes only Status, without reflowing rows or controls.
local function guardedTicks(count)
  local writes,statusWrites=0,0
  local methods={'SetPlacementPlain','SetFormat','SetVariant','SetVal','Show','SetTextAttributes'}
  for name,value in pairs(mainForm.children) do
    for _,method in ipairs(methods) do
      local original=value[method]
      if original then value[method]=function(self,...)
        if name=='Status' then statusWrites=statusWrites+1 else writes=writes+1 end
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
  assert(reloads==reloadsBefore,'status timer bypassed managed refresh blocking')
end
fresh();guardedTicks(3);waitFor(20);processingFor(8)
fresh();click('Previous');guardedTicks(3)
fresh();click('Settings');guardedTicks(3)
fresh();events.EVENT_DND_PICK_ATTEMPT{srcId=mainForm.children.ResizeHandle.dndId,posX=500,posY=300}
assert(mainForm.children.ResizeHandle.picked,'status drag fixture did not pick the resize corner')
guardedTicks(3);events.EVENT_DND_DRAG_CANCELLED()
for _,width in ipairs({420,490,700,875}) do
  fresh{width=width};active()
  local w=mainForm.children;local p=w.Status.placement
  assert(w.Status.multiline and w.Status.wrap and not w.Status.ellipsis,'status cannot wrap its connection/timing hints')
  assert(p.posY>=w.Title.placement.posY+w.Title.placement.sizeY-1,'status overlaps the title')
  for index=1,12 do local line=w['Line'..index];if line.visible then assert(line.placement.posY>=p.posY+p.sizeY-1,'wrapped status overlaps chat rows') end end
  click('Settings');p=w.Status.placement
  assert(w.SettingsPanel.placement.posY>=p.posY+p.sizeY-1,'wrapped status overlaps settings')
end
print('PASS: assistant/capture/fresh heartbeat gate, explicit +8h/-5h30m game-clock acknowledgement, immediate/reload/periodic clock receipts, strict flags and timestamp rejection, legacy fallback, finite cached-anchor leases, future/rollback expiry, UTC processing ages, stale queue freeze, no ETA, Status-only updates and wrapped layout')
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
  options=options or {};sequence=sequence+1
  saved={fontSize=22,showOriginal=options.original==true,showNickname=false,theme='native',displayVersion=3,
    inlineVersion=1,clearedIds={},partX=0.02,partY=0.12}
  converter={fullVirtualSizeX=1920,fullVirtualSizeY=1080,realSizeX=3840,realSizeY=2160}
  CBReturnData={revision='items-'..sequence,capture=true,auto=options.auto==true,refreshSeconds=2,rowOrder='oldest-first',rows=rows}
  created={};tooltips={};reload()
end
local function visibleLinks()
  local result={}
  for index=1,12 do
    local line=w['Line'..index]
    if line.visible then
      for name in (line.format or ''):gmatch("<r name='([^']+)' parsing='no'/>") do
        local object=line.values[name]
        if type(object)=='table' and object.fixtureLink then result[#result+1]={object=object,widget=line,slot=name} end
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
  for index=1,100 do local before=w.Page.values.value;button('Previous');if before==w.Page.values.value then break end end
  local translated,original={},{};local pages,fragments=0,0
  for index=1,100 do
    pages=pages+1;local links=visibleLinks();assert(#links>0,'long equipment name disappeared from a page')
    for _,link in ipairs(links) do
      fragments=fragments+1;local target=link.slot:match('^originalPart') and original or translated
      target[#target+1]=link.object:GetText();hover(link,true);assertTooltip(link,4103);clicked(link);assertTooltip(link,4103)
    end
    local before=w.Page.values.value;local old=links[1];button('Next')
    assert(tooltips[#tooltips].show==false,'pagination failed to hide the equipment tooltip')
    noOpen(function() hover(old,true);clicked(old) end,'paged-out equipment fragment remained interactive')
    if before==w.Page.values.value then break end
    assert(index<100,'long equipment pagination did not terminate')
  end
  assert(pages>1 and fragments>4,'long name fixture did not exercise multiple pages and fragments')
  assert(table.concat(translated)=='['..name..']','CP936 wrapping lost or duplicated translated equipment name bytes')
  assert(table.concat(original)=='['..name..']','CP936 wrapping lost or duplicated original equipment name bytes')
end
do
  -- Exact equipment paging can leave only one item on the final automatic
  -- page. Keep room for both arrows and the native track in that small frame.
  local rows={};for index=1,13 do rows[index]=itemRow(4101,'Sword');rows[index].id='single-last-'..index end
  fresh(rows);button('Previous');button('Next')
  assert((w.Page.values.value or ''):match('13/13$') and w.Line1.visible and not w.Line2.visible,'single-row item final page was not exercised')
  local bar=w.ScrollBar;local track=bar:GetChildUnchecked('__Slider');local thumb=track:GetChildUnchecked('__Button')
  assert(bar:IsVisibleEx() and track:IsVisibleEx(),'single-row final page lost scrollbar')
  assert(w.ScrollTop.placement.posY+w.ScrollTop.placement.sizeY<=bar.placement.posY+1,'single-row page top arrow overlaps track')
  assert(bar.placement.posY+bar.placement.sizeY<=w.ScrollLatest.placement.posY+1,'single-row page track overlaps latest arrow')
  assert(w.ScrollLatest.placement.posY+w.ScrollLatest.placement.sizeY<=w.Page.placement.posY+1,'single-row page latest arrow overlaps footer')
  assert(thumb.placement.sizeY<track.placement.sizeY,'single-row page has no thumb travel')
end

do
  local rows={};for index=1,30 do rows[index]=itemRow(4101,'Sword');rows[index].id='cleanup-'..index end
  fresh(rows)
  button('Previous')
  local first=tonumber((w.Page.values.value or ''):match('(%d+)/30$'))
  assert(first and first>1,'item wheel fixture did not reach an older explicit page')
  reactions.reader_wheel_up()
  assert(tonumber((w.Page.values.value or ''):match('(%d+)/30$'))==first-1,'item pageStart wheel jumped away from the visible row')
  reactions.reader_wheel_down()
  assert(tonumber((w.Page.values.value or ''):match('(%d+)/30$'))==first,'item wheel failed to return one row')
  fresh(rows)
  -- Item pagination uses pageStart; a subsequent slider drag must leave that
  -- explicit page and return to continuous scrolling at the chosen row.
  button('Previous')
  local slider=w.ScrollBar:GetChildUnchecked('__Slider')
  slider:SetPos(0);reactions.reader_scroll_changed{widget=slider}
  assert((w.Page.values.value or ''):match('1/30$'),'item pageStart blocked dragging to first row')
  button('Next');slider:SetPos(1);reactions.reader_scroll_changed{widget=slider}
  assert((w.Page.values.value or ''):match('2/30$'),'item pageStart blocked dragging to second row')
  local link=visibleLinks()[1];hover(link,true);button('Previous')
  assert(tooltips[#tooltips].show==false,'page change retained equipment tooltip');noOpen(function() clicked(link) end,'page change retained an old item binding')
  link=visibleLinks()[1];hover(link,true);button('Clear')
  assert(tooltips[#tooltips].show==false and #visibleLinks()==0,'clear retained an item tooltip or binding');noOpen(function() clicked(link) end,'cleared equipment remained clickable')
  fresh({(itemRow(4101,'Sword'))});link=visibleLinks()[1];hover(link,true);local before=reloads;button('Refresh')
  assert(tooltips[#tooltips].show==false and reloads==before+1,'manual refresh failed to hide equipment and invoke native reload')
  noOpen(function() clicked(link) end,'refresh retained old equipment bindings');reload();noOpen(function() clicked(link) end,'managed reload reused old equipment userdata')
  fresh({(itemRow(4101,'Sword'))},{auto=true});link=visibleLinks()[1];hover(link,true);before=reloads
  for tick=1,59 do events.EVENT_SECOND_TIMER();if tick==30 then hover(link,true) end end
  assert(reloads==before and tooltips[#tooltips].show,'automatic reload interrupted equipment reading')
  events.EVENT_SECOND_TIMER();assert(reloads==before+1 and tooltips[#tooltips].show==false,'60-second tooltip limit did not release automatic refresh')
  fresh({(itemRow(4101,'Sword'))},{auto=true});link=visibleLinks()[1];hover(link,true);before=reloads
  for tick=1,5 do events.EVENT_SECOND_TIMER() end;assert(reloads==before,'automatic refresh ignored active equipment tooltip')
  hover(link,false);events.EVENT_SECOND_TIMER();assert(reloads==before+1,'automatic refresh did not resume after equipment mouse leave')
  fresh({(itemRow(4101,'Sword'))},{auto=true});link=visibleLinks()[1];hover(link,true);before=reloads
  nativeItems[4101].isItem=false;events.EVENT_SECOND_TIMER();events.EVENT_SECOND_TIMER()
  assert(reloads==before+1 and tooltips[#tooltips].show==false,'invalidated native item blocked automatic refresh');nativeItems[4101].isItem=nil
  fresh({(itemRow(4101,'Sword'))},{auto=true});link=visibleLinks()[1];before=reloads
  common.CallTooltip=function() error('fixture tooltip failure') end;hover(link,true)
  events.EVENT_SECOND_TIMER();events.EVENT_SECOND_TIMER();common.CallTooltip=nativeTooltip
  assert(reloads==before+1,'failed native tooltip suppressed automatic refresh')
end
-- Active heartbeat counters keep ticking while a genuine item tooltip blocks
-- automatic managed refresh; they must not rebuild valued-object bindings.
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
  assert(w.Status.values.value:find(oldest..'20'..seconds,1,true),'queue timer froze while equipment tooltip was open')
  assert(#tooltips==calls and tooltips[#tooltips].show and #created==createdBefore and w.Line1.classValues==values,'status update rebuilt or hid active equipment tooltip')
  assert(reloads==reloadsBefore,'status update interrupted tooltip reading with addon reload')
  hover(link,false)
end
assert(common.CreateValuedObject==nativeCreate and common.CallTooltip==nativeTooltip,'equipment fixture leaked native UI overrides')
assert(itemLib.IsItem==nativeIsItem and itemLib.GetValuedObject==nativeObject and mission.GetWorldTimeMs==nativeWorld and mission.GetPlayTimeMs==nativePlay,'equipment fixture leaked native identity overrides')
print('PASS: native equipment hover/click IDs, distinct same-name instances, translated/original links, lossless long CP936 links across pages, forged/stale event rejection, legacy and invalid API/session/identity fallbacks, cleanup and bounded tooltip refresh suspension. Offline Lua fixture; live-game tooltips remain to confirm.')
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
                  '__WAITING__': fixture.lua_bytes('暂无此类消息'.encode('gbk')),
                  '__SELECTED__': fixture.literal('[x] '),
                  '__EXPANDED__': fixture.literal('[-] '),
                  '__SAVED_LABEL__': fixture.lua_bytes('修改自动保存'.encode('gbk'))}
        for key, value in values.items():
            text = text.replace(key, value)
        test = directory / 'display.lua'
        test.write_text(text, encoding='ascii')
        subprocess.run([str(fixture.COMPILER), str(test)], check=True)
        item_text = HARNESS.split("CBReturnData={revision='fixture'", 1)[0] + ITEM_HARNESS
        item_text = item_text.replace('__FORM__', widget_expression(addon / 'MainForm.(WidgetForm).xdb'))
        for key, value in values.items():
            item_text = item_text.replace(key, value)
        item_test = directory / 'display_items.lua'
        item_test.write_text(item_text, encoding='ascii')
        subprocess.run([str(fixture.COMPILER), str(item_test)], check=True)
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
            '__STATUS_QUEUE_STALE__': '队列:状态待刷新', '__STATUS_QUEUE_IDLE__': '队列:空闲',
            '__STATUS_OLDEST__': '最久', '__STATUS_USED__': '已用', '__STATUS_SECONDS__': '秒',
            '__STATUS_TITLE__': '标题', '__STATUS_RESIZE__': '右下角拉伸',
            '__STATUS_ETA__': '预计', '__STATUS_REMAINING__': '剩余',
        }
        for key, value in status_values.items():
            status_text = status_text.replace(key, fixture.lua_bytes(value.encode('gbk')))
        for key, value in values.items():
            status_text = status_text.replace(key, value)
        status_test = directory / 'display_status.lua'
        status_test.write_text(status_text, encoding='ascii')
        subprocess.run([str(fixture.COMPILER), str(status_test)], check=True)
        from test_package import verify_scroll_resources
        verify_scroll_resources(addon)
        main_form = ET.parse(addon / 'MainForm.(WidgetForm).xdb').getroot()
        assert main_form.findtext('Name') == 'LB_Allods_ChatBridge'
        child_refs = {item.get('href') for item in main_form.findall('Children/Item')}
        assert 'ReaderPanel.(WidgetPanel).xdb' in child_refs, 'reader backdrop widget is missing'
        lines = {'Line' + str(index) for index in range(1, 13)}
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
