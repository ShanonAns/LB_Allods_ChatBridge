"""Portable helpers shared by ChatBridge Lua-only fixtures.

The Lua harness is self-contained and does not require the separate research
source tree or a running game. Set LUAJIT or LUA to an executable path, or
install luajit/lua on PATH. The historical compiler is only a local fallback.
"""
from pathlib import Path
import os
import shutil
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]

def _resolve_compiler():
    for name in ("LUAJIT", "LUA"):
        configured = os.environ.get(name)
        if configured:
            found = shutil.which(configured)
            candidate = Path(found or configured).expanduser()
            if candidate.is_file():
                return candidate
            raise RuntimeError(f"{name} does not point to an executable: {configured}")
    for name in ("luajit", "luajit.exe", "lua", "lua.exe"):
        found = shutil.which(name)
        if found:
            return Path(found)
    local = ROOT / "research" / "native" / "compiler" / "luajit.exe"
    if local.is_file():
        return local
    raise RuntimeError("Lua fixtures need LuaJIT or Lua. Set LUAJIT/LUA or add luajit/lua to PATH.")

COMPILER = _resolve_compiler()

def lua_bytes(data):
    return '"' + "".join("\\%03d" % byte for byte in data) + '"'

def literal(text):
    return lua_bytes(text.encode("utf-8"))

def widget_expression(path, load_labels=False, instance_name=None):
    '''Instantiate native reference children as the game does, never as siblings.'''
    path = Path(path)
    root = ET.parse(path).getroot()
    def referenced(node, name=None):
        resource = node.attrib['href'].split('#', 1)[0]
        return widget_expression(path.parent / resource, load_labels, name)
    children = [referenced(item) for item in root.findall('Children/Item')]
    for tag, name in (('slider', '__Slider'), ('sliderButton', '__Button')):
        node = root.find(tag)
        if node is not None:
            children.append(referenced(node, name))
    labels = []
    if load_labels:
        for index, variant in enumerate(root.findall('Variants/Item')):
            reference = variant.find('TextFileRef')
            if reference is not None:
                text = (path.parent / reference.attrib['href']).read_text(encoding='utf-16')
                labels.append('[%d]=%s' % (index, lua_bytes(text.encode('gbk'))))
    placement = []
    for axis in ('X', 'Y'):
        for tag, key, default in (('Align', 'align', 'WIDGET_ALIGN_LOW'),
                                  ('Sizing', 'sizing', 'WIDGET_SIZING_DEFAULT'),
                                  ('Pos', 'pos', '0'), ('HighPos', 'highPos', '0'),
                                  ('Size', 'size', '100'), ('MinSize', 'minSize', '0'),
                                  ('MaxSize', 'maxSize', '0')):
            value = root.findtext('Placement/' + axis + '/' + tag, default)
            placement.append(key + axis + '=' + (literal(value) if tag in ('Align', 'Sizing') else str(float(value))))
    text_style = []
    for field in root.findall('TextStyle/*'):
        value = (field.text or '').strip()
        if value.lower() in ('true', 'false'):
            encoded = value.lower()
        elif field.tag == 'lineSpacing':
            encoded = str(int(value))
        else:
            # Resource enum names remain symbolic; SetTextStyle callers use
            # numeric enum values. No tests assume undocumented enum numbers.
            encoded = literal(value)
        text_style.append(field.tag + '=' + encoded)
    metadata = '{kind=%s,visible=%s,placement={%s},reaction=%s,stepsCount=%s,textStyle={%s}}' % (
        literal(root.tag), root.findtext('Visible', 'true').lower(), ','.join(placement),
        literal(root.findtext('reactionChanged', '')), root.findtext('stepsCount', '0'),
        ','.join(text_style))
    return 'widget(%s,{%s},%s,%s,%s)' % (
        literal(instance_name or root.findtext('Name')), ','.join(children),
        '{' + ','.join(labels) + '}' if labels else 'nil',
        literal(root.findtext('TextTag', '')) if labels else 'nil', metadata)


# Shared by display, resize, composition and return fixtures. Placement writes
# are partial updates; BOTH and HIGH use the parent extent rather than pos alone.
WIDGET_HARNESS = r'''
local function copy(value) local result={} for k,v in pairs(value or {}) do result[k]=v end return result end
local widget
widget=function(name,children,variantLabels,textTag,metadata)
  metadata=metadata or {}
  local w={name=name,children={},values={},visible=metadata.visible~=false,
    variantLabels=variantLabels,textTag=textTag,resourceType=metadata.kind,
    reaction=metadata.reaction,stepsCount=tonumber(metadata.stepsCount) or 0,
    placementSpec=copy(metadata.placement or {posX=0,posY=0,sizeX=100,sizeY=30})}
  for _,child in ipairs(children or {}) do
    assert(not w.children[child.name],'duplicate native child: '..child.name)
    w.children[child.name]=child;child.parent=w
  end
  function w:LayoutSliderButton()
    if self.resourceType~='WidgetDiscreteSlider' then return end
    local button=self.children.__Button
    if not button then return end
    local extent=math.max(0,self.placement.sizeY-button.placement.sizeY)
    button.placement.posY=math.floor(extent*(self.stepsCount>0 and (self.pos or 0)/self.stepsCount or 0)+0.5)
  end
  function w:Layout()
    local p=copy(self.placementSpec)
    for _,axis in ipairs({'X','Y'}) do
      local align=p['align'..axis] or 'WIDGET_ALIGN_LOW'
      local size=p['size'..axis] or 0
      if p['sizing'..axis]=='WIDGET_SIZING_INTERNAL' then
        -- The icon fixture supplies rendered content dimensions. In native UI
        -- this is the widget's own text/texture layout, in virtual units.
        size=(self._fixtureContentSize or {})['size'..axis] or 0
        local minimum,maximum=p['minSize'..axis] or 0,p['maxSize'..axis] or 0
        size=math.max(minimum,size)
        if maximum>0 then size=math.min(maximum,size) end
      end
      local low=p['pos'..axis] or 0
      local high=p['highPos'..axis] or 0
      if self.parent then
        local parentSize=self.parent.placement['size'..axis]
        if align=='WIDGET_ALIGN_BOTH' then size=math.max(0,parentSize-low-high)
        elseif align=='WIDGET_ALIGN_HIGH' then low=parentSize-high-size
        elseif align=='WIDGET_ALIGN_CENTER' then low=math.floor((parentSize-size)/2+0.5)+low end
      end
      p['pos'..axis]=low;p['size'..axis]=size
    end
    self.placement=p
    for _,child in pairs(self.children) do child:Layout() end
    self:LayoutSliderButton()
  end
  -- Match SampleCommon/CoreScripts/WidgetCoreUserMods.lua's public index,
  -- not an idealized identity-safe child map. SetName clears the old key
  -- unconditionally; a same-name clone may already have shadowed its source.
  function w:GetName() return self.name end
  function w:SetName(value)
    assert(type(value)=='string' and #value>0,'SetName requires a widget name')
    if value==self.name then return end
    if self.parent then self.parent.children[self.name]=nil;self.parent.children[value]=self end
    self.name=value
  end
  function w:GetChildUnchecked(value) return self.children[value] end
  function w:GetChildChecked(value) assert(self.children[value],value);return self.children[value] end
  -- GetWidgetDesc identifies the original resource, not a renamed instance.
  -- Keep the resource snapshot independent of subsequent style/placement writes.
  w.resourceDescriptor={fixtureWidgetDesc=true,name=name,metadata={kind=metadata.kind,
    visible=metadata.visible,placement=copy(metadata.placement),textStyle=copy(metadata.textStyle)},
    variantLabels=variantLabels,textTag=textTag}
  function w:GetWidgetDesc() return self.resourceDescriptor end
  function w:CreateWidgetByDesc(value) return widget(value) end
  function w:AddChild(child) self.children[child.name]=child;child.parent=self;child:Layout() end
  function w:SetPlacementPlain(value)
    if self.name=='__Button' and (value.sizeY or value.posY) then
      self.forbiddenPlacement=true
      error('Change placementY for this widget is prohibited')
    end
    -- The SDK accepts full or partial WidgetPlacement tables. An unchanged
    -- resource sizing value may round-trip from GetPlacementPlain; it is not
    -- a runtime mode change. Validate first, then ignore these read-only keys.
    for _,axis in ipairs({'X','Y'}) do
      local key='sizing'..axis
      assert(value[key]==nil or value[key]==(self.placementSpec[key] or 'WIDGET_SIZING_DEFAULT'),
        'changing resource-only sizing at runtime is forbidden')
    end
    for key,item in pairs(value) do
      if key~='sizingX' and key~='sizingY' then self.placementSpec[key]=item end
    end
    self:Layout()
  end
  function w:GetPlacementPlain() return copy(self.placementSpec) end
  function w:GetSmartPlacementPlain()
    -- Unlike GetPlacementPlain, sizeX/sizeY describe the resolved dimensions,
    -- including INTERNAL sizing, not the resource/runtime requested Size.
    self:Layout();return copy(self.placement)
  end
  function w:Reposition(includeContainers)
    assert(includeContainers==nil or type(includeContainers)=='boolean','invalid Reposition includeContainers')
    self:Layout();return self
  end
  function w:SetFormat(value) self.format=value;self.classValues={} end
  function w:SetClassVal(name,value) self.classValues[name]=value end
  function w:SetVal(name,value) self.values[name]=value end
  -- TextViewSafe exposes a partial SetTextStyle table, not per-field setters.
  -- In particular SetMultiline/SetWrapText/SetEllipsis/SetLinespacing/SetAlignY
  -- deliberately do not exist: inventing those APIs hid the real layout bug.
  local booleanStyleFields={multiline=true,wrapText=true,showClippedSymbol=true,
    showClippedLine=true,ellipsis=true,allowSpacesInLineBegin=true}
  local numericStyleFields={lineSpacing=true,Align=true,blendEffect=true}
  local function mirrorTextStyle()
    -- Compatibility observations only; these are not callable native APIs.
    w.multiline=w.textStyle.multiline;w.wrap=w.textStyle.wrapText
    w.ellipsis=w.textStyle.ellipsis;w.lineSpacing=w.textStyle.lineSpacing
  end
  w.textStyle={multiline=false,wrapText=true,showClippedSymbol=false,
    showClippedLine=true,lineSpacing=0,ellipsis=true,allowSpacesInLineBegin=false}
  for key,value in pairs(metadata.textStyle or {}) do w.textStyle[key]=value end
  mirrorTextStyle()
  function w:GetTextStyle() return copy(self.textStyle) end
  function w:SetTextStyle(style)
    assert(type(style)=='table','SetTextStyle requires a partial style table')
    for key,value in pairs(style) do
      if booleanStyleFields[key] then
        assert(type(value)=='boolean','nonboolean text style: '..tostring(key))
      elseif numericStyleFields[key] then
        assert(type(value)=='number' and value==value and value%1==0,
          'noninteger text style: '..tostring(key))
      else error('unsupported text style: '..tostring(key)) end
    end
    -- Validate before applying; omitted resource/runtime properties survive.
    for key,value in pairs(style) do self.textStyle[key]=value end
    mirrorTextStyle()
  end
  function w:SetTransparentInput(value) self.transparentInput=value end
  function w:SetFade(value) self.fade=value end
  function w:SetText(value) self.editText=value end
  function w:GetText() return self.editText or '' end
  function w:SetFocus(value) self.focus=value end
  function w:Show(value) self.visible=value end
  function w:IsVisibleEx()
    if not self.visible then return false end
    return not self.parent or self.parent:IsVisibleEx()
  end
  -- The SDK explicitly says SetPos does not emit reactionChanged.
  function w:SetStepsCount(value)
    self.stepsCount=value;self.pos=math.max(0,math.min(value,self.pos or 0));self:LayoutSliderButton()
  end
  function w:SetPos(value) self.pos=math.max(0,math.min(self.stepsCount,value));self:LayoutSliderButton() end
  function w:GetPos() return self.pos or 0 end
  function w:SetVariant(value)
    self.variant=value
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
  w:Layout()
  return w
end
'''


HARNESS = '\r\nlocal logs, reactions, events, reads = {}, {}, {}, {}\r\nlocal saved = { hidden = { ["5"] = true }, previewEnabled = true,\r\n    apiKey = "PRIVATE_TEST_SENTINEL", engine = "deepseek" }\r\nlocal saveFails = false\r\n' + WIDGET_HARNESS + 'WIDGET_ALIGN_LOW = 0\r\nLogInfo = function( text ) logs[#logs+1] = text end\r\ncommon = {\r\n    IsWString = function() return false end,\r\n    RegisterReactionHandler = function( f, name ) reactions[name] = f end,\r\n}\r\nadvEvent = { RegisterEventHandler = function( _, f, name ) events[name] = f end }\r\nuserMods = {\r\n    ToWString = function( s ) return s end,\r\n    FromWString = function( s ) return s end,\r\n    GetGlobalConfigSection = function( name ) reads[#reads+1] = name; return saved end,\r\n    SetGlobalConfigSection = function( name, cfg )\r\n        assert(name == "ChatBridgeCfg")\r\n        if saveFails then error("simulated config failure") end\r\n        saved = cfg\r\n    end,\r\n}\r\nmainForm = __MAIN_FORM__\r\nassert(loadfile(__ADDON_FILE__))()\r\nlocal panel = mainForm.children.ChatPanel\r\nlocal settings = mainForm.children.SettingsPanel\r\nlocal function click( name )\r\n    reactions.button_click({ widget = settings.children[name] })\r\nend\r\nlocal function chat( text, channel )\r\n    events.EVENT_CHAT_MESSAGE({ sender = "Player", msg = text, chatType = channel or 2 })\r\nend\r\nlocal function translated( original, expected )\r\n    chat(original)\r\n    local actual = panel.children.ChatLine1.values.value or ""\r\n    assert(actual:sub(-#expected) == expected, "native translation mismatch")\r\n    assert(actual:find("Player: ",1,true), "sender attribution missing")\r\n    assert(logs[#logs]:find("hit=1",1,true), "not a native dictionary hit")\r\nend\r\nassert(#reads == 1 and reads[1] == "ChatBridgeCfg", "unexpected feed/probe config reads")\r\nassert(not events.EVENT_UI_RELOADED, "unverified reload bridge still active")\r\nassert(not settings.children.ApiKey, "API input included in native resource tree")\r\nchat(__HELLO__,5)\r\nassert(not panel.children.ChatLine1.visible, "saved channel filter ignored")\r\nchat(__HELLO__,2)\r\nassert(panel.children.ChatLine1.visible)\r\nclick("Channel5")\r\nassert(panel.children.ChatLine2.visible, "filtered history was discarded")\r\nreactions.usermods_01()\r\nclick("Channel5")\r\nclick("SettingsSave")\r\nassert(saved.hidden["5"] == true and saved.previewEnabled == true)\r\nassert(saved.apiKey == nil and saved.engine == nil, "private fields persisted")\r\nfor key in pairs(saved) do assert(key == "hidden" or key == "previewEnabled") end\r\nassert(not settings.visible, "successful save did not close settings")\r\nreactions.usermods_01()\r\nsaveFails = true\r\nclick("SettingsSave")\r\nassert(settings.visible, "failed save falsely closed settings")\r\nassert(logs[#logs]:find("save_failed",1,true), "config failure not reported")\r\nsaveFails = false\r\n__DICTIONARY_CASES__\r\nchat(__UNKNOWN__)\r\nassert(logs[#logs]:find("hit=0",1,true), "unknown sentence falsely translated")\r\nassert(panel.children.ChatLine1.values.value:find(__UNKNOWN__,1,true), "unknown original lost")\r\nfor i=1,15 do events.EVENT_SECOND_TIMER() end\r\nassert(#reads == 1, "invalid config polling returned")\r\nclick("EngineChoice")\r\nassert(not panel.children.ChatLine1.visible, "native panel disable failed")\r\nclick("EngineChoice")\r\nassert(panel.children.ChatLine1.visible, "native panel enable failed")\r\nprint("PASS: native phrases, encoding/case, attribution, filters/history, privacy, save errors, no feed polling")\r\n'
