"""Integration tests in an isolated fixture, not a real game rendering test."""
from pathlib import Path
import subprocess,tempfile,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
EXE=HERE/'ChatBridgeReturn.TestHost.exe'
import test_support as fixture
with tempfile.TemporaryDirectory(prefix='cb-return-test-') as t:
    game=Path(t)/'game'
    (game/'bin').mkdir(parents=True)
    (game/'bin/AOgame.exe').write_bytes(b'INERT TEST FIXTURE')
    (game/'data/Mods/Docs').mkdir(parents=True)
    (game/'data/Mods/Docs/ModdingDocuments.zip').write_bytes(b'fixture')
    addons=game/'data/Mods/Addons'
    old=addons/'LB_Allods_ChatBridge'
    old.mkdir(parents=True)
    (old/'prior.txt').write_text('PRESERVE PRIOR PLUGIN')
    other=addons/'ChatBridge'
    other.mkdir()
    (other/'sentinel').write_text('UNTOUCHED')
    subprocess.run([str(EXE),'--fixture',str(game)],capture_output=True,check=True)
    print('PASS: compiled installer, CP936 roundtrip, data publish')
    payload=(old/'Initial.lua').read_text('ascii')
    assert 'INJECTED' not in payload and 'error(' not in payload
    feed=addons/'LB_Allods_ChatBridgeFeed'
    assert (feed/'Initial.lua').read_bytes()==(old/'Initial.lua').read_bytes(),'published display and feed snapshots differ'
    assert not ET.parse(feed/'AddonDesc.(UIAddon).xdb').getroot().findall('Form'),'data feed created a native form'
    assert (old/'Initial.lua.previous').exists()
    assert (next(addons.glob('.LB_Allods_ChatBridge-backup-*'))/'prior.txt').read_text()=='PRESERVE PRIOR PLUGIN'
    assert (other/'sentinel').read_text()=='UNTOUCHED'
    assert str(game) not in (addons/'LB_Allods_ChatBridge.install.json').read_text()
    subprocess.run([str(EXE),'--fixture',str(game)],check=True,capture_output=True)
    print('PASS: re-install preserves original backup; original addon untouched')
    saved_payload=(old/'Initial.lua').read_bytes()
    (old/'Bridge.lua').write_text('-- old addon version\n',encoding='ascii')
    subprocess.run([str(EXE),'--install-only',str(game)],check=True,capture_output=True)
    assert (old/'Initial.lua').read_bytes()==saved_payload,'upgrade replaced existing translation data'
    assert (feed/'Initial.lua').read_bytes()==saved_payload,'upgrade did not mirror retained history to the data feed'
    assert (old/'Bridge.lua').read_bytes()==(HERE/'Addon/Bridge.lua').read_bytes()
    assert any((p/'Bridge.lua').read_text('ascii')=='-- old addon version\n' for p in addons.glob('.LB_Allods_ChatBridge-update-*'))
    print('PASS: in-place upgrade preserves data and saves a pre-upgrade snapshot')
    for p in old.glob('*.xdb'):
        for n in ET.parse(p).iter():
            ref=n.get('href')
            if ref and not ref.startswith('/'):
                # XDB hrefs may include an XPointer fragment after the
                # resource filename; validate the file portion only.
                resource=ref.split('#',1)[0]
                assert (p.parent/resource).exists(),ref
    harness=fixture.HARNESS.split('mainForm = __MAIN_FORM__')[0]
    harness+='''
Global=function(name,value) _G[name]=value end
local reloads=0
ADDON_STATE_LOADED=701;ADDON_STATE_NOT_LOADED=703;ADDON_STATE_NOT_INITED=709
advEvent.RegisterEventHandler=function(_,f,name)
  assert(events[name]==nil,"event registered more than once: "..name)
  events[name]=f
end
local configs,avatarConfigs={},{}
userMods.GetGlobalConfigSection=function(name) return configs[name] end
userMods.SetGlobalConfigSection=function(name,value)
  assert(name~='LB_Allods_ChatBridgeDisplay','return fixture display saved globally');configs[name]=value
end
userMods.GetAvatarConfigSection=function(name) return avatarConfigs[name] end
userMods.SetAvatarConfigSection=function(name,value) avatarConfigs[name]=value end
common.LogInfo=function(_,s) logs[#logs+1]=s end
common.RegisterEventHandler=function(fn,name) assert(events[name]==nil,"event registered more than once: "..name);events[name]=fn end
common.GetAddonSysName=function() return "UserAddon/LB_Allods_ChatBridge" end
common.GetAddonInfo=function(name) assert(name=="UserAddon/LB_Allods_ChatBridgeFeed");return {managed=true,state=ADDON_STATE_LOADED} end
common.StateReloadManagedAddon=function(name) assert(name=="UserAddon/LB_Allods_ChatBridgeFeed");reloads=reloads+1 end
mainForm=__FORM__
assert(loadfile(__DATA__))()
assert(loadfile(__CONVERSATIONS__))()
assert(loadfile(__CAPTURE__))()
assert(loadfile(__BRIDGE__))()
assert(mainForm.children.Line1.values.value:find(__CHINESE__,1,true))
assert(mainForm.children.Line1.visible)
local before=#logs
events.EVENT_CHAT_MESSAGE({msg="private message",sender="Player",chatType=2})
CBReturnFlushCapture()
for i=before+1,#logs do assert(not logs[i]:find("CBRETURN|CHAT6|",1,true),"capture enabled by default") end
for i=1,30 do events.EVENT_SECOND_TIMER() end
assert(reloads==0,"automatic reload enabled by default")
reactions.button_click({widget=mainForm.children.Refresh})
assert(reloads==1,"official scoped refresh not called")
print("PASS: actual Lua renders generated Chinese; capture/auto off; official formless feed reload scope")
'''
    harness=harness.replace('__FORM__',fixture.widget_expression(old/'MainForm.(WidgetForm).xdb')).replace('__DATA__',fixture.literal((old/'Initial.lua').as_posix())).replace('__CONVERSATIONS__',fixture.literal((old/'ChatConversations.lua').as_posix())).replace('__CAPTURE__',fixture.literal((old/'ChatCapture.lua').as_posix())).replace('__BRIDGE__',fixture.literal((old/'Bridge.lua').as_posix())).replace('__CHINESE__',fixture.lua_bytes('你好，朋友。'.encode('gbk')))
    test=Path(t)/'test.lua';test.write_text(harness,encoding='ascii')
    subprocess.run([str(fixture.COMPILER),str(test)],check=True)
    enabled=harness[:harness.index('local before=#logs')]+'''
CBReturnData.capture=true
CBReturnData.auto=true
for i=1,322 do events.EVENT_CHAT_MESSAGE({msg="hello",sender="Player",chatType=-2}) end
CBReturnFlushCapture()
local chats=0
for _,s in ipairs(logs) do if s:find("CBRETURN|CHAT6|",1,true) then chats=chats+1 end end
assert(chats==322,"capture stopped after a lifetime cap")
for i=1,20 do events.EVENT_SECOND_TIMER() end
-- A managed reload may need one bounded watchdog retry when the fixture does
-- not instantiate a fresh addon VM. It must refresh at least once, but never
-- spin indefinitely inside the same VM.
assert(reloads>=1 and reloads<=2,"optional reload interval/retry budget incorrect")
local countBeforeTick=chats
events.EVENT_CHAT_MESSAGE({msg="pending timer message",sender="Player",chatType=-2})
events.EVENT_SECOND_TIMER()
local countAfterTick=0
for _,s in ipairs(logs) do if s:find("CBRETURN|CHAT6|",1,true) then countAfterTick=countAfterTick+1 end end
assert(countAfterTick==countBeforeTick+1,"shared timer did not flush pending capture")
print("PASS: 322 repeated messages on a negative channel, no lifetime cap, shared timer flush, optional refresh interval")
'''
    test.write_text(enabled,encoding='ascii');subprocess.run([str(fixture.COMPILER),str(test)],check=True)
    paused=harness[:harness.index('local before=#logs')]+'''
CBReturnData.capture=false
CBReturnData.auto=true
events.EVENT_CHAT_MESSAGE({msg="PRIVATE_PAUSED_FIXTURE",sender="Player",chatType=-2})
for i=1,20 do events.EVENT_SECOND_TIMER() end
assert(reloads>=1 and reloads<=2,"paused automatic mode lost bounded reconnect polling")
local heartbeat=false
for _,s in ipairs(logs) do
  assert(not s:find("CBRETURN|CHAT6|",1,true),"paused polling emitted chat payload")
  if s:find("CBRETURN|HEARTBEAT|",1,true) then heartbeat=true end
end
assert(heartbeat,"paused liveness heartbeat missing")
print("PASS: paused automatic mode retains reconnect polling without chat payloads")
'''
    test.write_text(paused,encoding='ascii');subprocess.run([str(fixture.COMPILER),str(test)],check=True)
    subprocess.run([str(EXE),'--remove-fixture',str(game)],check=True,capture_output=True)
    assert (old/'prior.txt').read_text()=='PRESERVE PRIOR PLUGIN'
    assert not (old/'Bridge.lua').exists()
    assert not feed.exists(),'uninstall left its owned data feed active'
    assert any((path/'Feed.lua').exists() and not (path/'AddonDesc.(UIAddon).xdb').exists() for path in addons.glob('.LB_Allods_ChatBridgeFeed-removed-*')),'uninstall lost the archived feed or left it loadable'
    assert (other/'sentinel').read_text()=='UNTOUCHED'
    print('PASS: rollback restores prior plugin and preserves removed test files')
import test_game_roundtrip
test_game_roundtrip.main()
print('Fixture results do not prove live-game rendering.')
