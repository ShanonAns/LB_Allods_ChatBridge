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

def widget_expression(path):
    path = Path(path)
    root = ET.parse(path).getroot()
    children = [widget_expression(path.parent / item.attrib["href"]) for item in root.findall("Children/Item")]
    return "widget(%s,{%s})" % (literal(root.findtext("Name")), ",".join(children))
HARNESS = "\r\nlocal logs, reactions, events, reads = {}, {}, {}, {}\r\nlocal saved = { hidden = { [\"5\"] = true }, previewEnabled = true,\r\n    apiKey = \"PRIVATE_TEST_SENTINEL\", engine = \"deepseek\" }\r\nlocal saveFails = false\r\nlocal function widget( name, children )\r\n    local w = { name = name, children = {}, values = {}, visible = true }\r\n    for _, child in ipairs( children or {} ) do w.children[child.name] = child end\r\n    function w:GetChildUnchecked( n ) return self.children[n] end\r\n    function w:GetChildChecked( n ) assert(self.children[n], n); return self.children[n] end\r\n    function w:GetName() return self.name end\r\n    function w:GetWidgetDesc() return self.name end\r\n    function w:CreateWidgetByDesc( desc ) return widget(desc) end\r\n    function w:SetName( n ) self.name = n end\r\n    function w:GetPlacementPlain() return {} end\r\n    function w:SetPlacementPlain( p ) self.placement = p end\r\n    function w:AddChild( child ) self.children[child.name] = child end\r\n    function w:SetFormat( v ) self.format = v end\r\n    function w:SetVal( k, v ) self.values[k] = v end\r\n    function w:Show( v ) self.visible = v end\r\n    function w:SetVariant( v ) self.variant = v end\r\n    function w:SetTransparentInput() end\r\n    return w\r\nend\r\nWIDGET_ALIGN_LOW = 0\r\nLogInfo = function( text ) logs[#logs+1] = text end\r\ncommon = {\r\n    IsWString = function() return false end,\r\n    RegisterReactionHandler = function( f, name ) reactions[name] = f end,\r\n}\r\nadvEvent = { RegisterEventHandler = function( _, f, name ) events[name] = f end }\r\nuserMods = {\r\n    ToWString = function( s ) return s end,\r\n    FromWString = function( s ) return s end,\r\n    GetGlobalConfigSection = function( name ) reads[#reads+1] = name; return saved end,\r\n    SetGlobalConfigSection = function( name, cfg )\r\n        assert(name == \"ChatBridgeCfg\")\r\n        if saveFails then error(\"simulated config failure\") end\r\n        saved = cfg\r\n    end,\r\n}\r\nmainForm = __MAIN_FORM__\r\nassert(loadfile(__ADDON_FILE__))()\r\nlocal panel = mainForm.children.ChatPanel\r\nlocal settings = mainForm.children.SettingsPanel\r\nlocal function click( name )\r\n    reactions.button_click({ widget = settings.children[name] })\r\nend\r\nlocal function chat( text, channel )\r\n    events.EVENT_CHAT_MESSAGE({ sender = \"Player\", msg = text, chatType = channel or 2 })\r\nend\r\nlocal function translated( original, expected )\r\n    chat(original)\r\n    local actual = panel.children.ChatLine1.values.value or \"\"\r\n    assert(actual:sub(-#expected) == expected, \"native translation mismatch\")\r\n    assert(actual:find(\"Player: \",1,true), \"sender attribution missing\")\r\n    assert(logs[#logs]:find(\"hit=1\",1,true), \"not a native dictionary hit\")\r\nend\r\nassert(#reads == 1 and reads[1] == \"ChatBridgeCfg\", \"unexpected feed/probe config reads\")\r\nassert(not events.EVENT_UI_RELOADED, \"unverified reload bridge still active\")\r\nassert(not settings.children.ApiKey, \"API input included in native resource tree\")\r\nchat(__HELLO__,5)\r\nassert(not panel.children.ChatLine1.visible, \"saved channel filter ignored\")\r\nchat(__HELLO__,2)\r\nassert(panel.children.ChatLine1.visible)\r\nclick(\"Channel5\")\r\nassert(panel.children.ChatLine2.visible, \"filtered history was discarded\")\r\nreactions.usermods_01()\r\nclick(\"Channel5\")\r\nclick(\"SettingsSave\")\r\nassert(saved.hidden[\"5\"] == true and saved.previewEnabled == true)\r\nassert(saved.apiKey == nil and saved.engine == nil, \"private fields persisted\")\r\nfor key in pairs(saved) do assert(key == \"hidden\" or key == \"previewEnabled\") end\r\nassert(not settings.visible, \"successful save did not close settings\")\r\nreactions.usermods_01()\r\nsaveFails = true\r\nclick(\"SettingsSave\")\r\nassert(settings.visible, \"failed save falsely closed settings\")\r\nassert(logs[#logs]:find(\"save_failed\",1,true), \"config failure not reported\")\r\nsaveFails = false\r\n__DICTIONARY_CASES__\r\nchat(__UNKNOWN__)\r\nassert(logs[#logs]:find(\"hit=0\",1,true), \"unknown sentence falsely translated\")\r\nassert(panel.children.ChatLine1.values.value:find(__UNKNOWN__,1,true), \"unknown original lost\")\r\nfor i=1,15 do events.EVENT_SECOND_TIMER() end\r\nassert(#reads == 1, \"invalid config polling returned\")\r\nclick(\"EngineChoice\")\r\nassert(not panel.children.ChatLine1.visible, \"native panel disable failed\")\r\nclick(\"EngineChoice\")\r\nassert(panel.children.ChatLine1.visible, \"native panel enable failed\")\r\nprint(\"PASS: native phrases, encoding/case, attribution, filters/history, privacy, save errors, no feed polling\")\r\n"
