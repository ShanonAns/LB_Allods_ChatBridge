"""Offline real-Lua regression for game-to-helper translation service changes."""
from pathlib import Path
import subprocess
import tempfile

import build_package
import test_display
import test_reader
import test_support as fixture


HARNESS = r'''
local clockMs,sequence=1796083200000,0
common.GetLocalDateTimeMs=function() return clockMs end
for _,control in pairs(w) do function control:Enable(value) self.enabled=value end end
local function displayState() return avatarConfigs.LB_Allods_ChatBridgeDisplay end
local function providerFresh(options)
  options=options or {};sequence=sequence+1;clockMs=1796083200000
  if options.noClock then common.GetLocalDateTimeMs=nil
  else common.GetLocalDateTimeMs=function() return clockMs end end
  fresh({row(1),row(2)},{auto=options.auto==true})
  CBReturnData.revision='provider-fixture-'..sequence
  CBReturnData.provider=options.provider or 'mymemory'
  CBReturnData.capture=options.capture~=false
  CBReturnData.auto=options.auto==true
  CBReturnData.refreshSeconds=3
  CBReturnData.publishedAtMs=clockMs
  load()
end
local function providerTicks(count)
  for index=1,count do clockMs=clockMs+1000;events.EVENT_SECOND_TIMER() end
end
local function settings()
  if not w.SettingsTitle.visible then click('Settings') end
  assert(w.ProviderNext.visible,'game settings have no translation service button')
end
local function currentCaption(expected)
  local caption=w.ProviderNext.values.button_label or ''
  assert(caption:find(__CURRENT__..expected,1,true),'service button caption mismatch: expected '..hex(__CURRENT__..expected)..' got '..hex(caption))
end
local function pending(expected,confirmed)
  local saved=displayState()
  assert(saved.provider==confirmed and saved.providerRequested==expected,'pending selection replaced the confirmed provider')
  assert(type(saved.providerRequestRevision)=='string' and #saved.providerRequestRevision>0,'pending selection lost its durable request revision')
  return saved.providerRequestRevision
end
local function cleared(confirmed)
  local saved=displayState()
  assert(saved.provider==confirmed,'service acknowledgement stored the wrong confirmed provider')
  assert(saved.providerRequested==nil and saved.providerRequestRevision==nil,'service acknowledgement left the selection locked pending')
end
local function requests()
  local result={}
  for _,value in ipairs(logs) do
    local revision,provider=value:match('^CBRETURN|PROVIDER|([%w_-]+)|([a-z]+)$')
    if revision then result[#result+1]={revision=revision,provider=provider} end
  end
  return result
end
local function requestNext(expected,confirmed)
  local names={mymemory='MyMemory',google='Google',free='Pollinations AI',deepseek='DeepSeek'}
  settings();currentCaption(names[confirmed])
  click('ProviderNext')
  local revision=pending(expected,confirmed);local sent=requests()
  assert(#sent>0 and sent[#sent].revision==revision and sent[#sent].provider==expected,'service request did not match its durable pending selection')
  assert(type(displayState().providerRequestElapsed)=='number','service request did not persist its fallback elapsed time')
  assert(not w.SettingsTitle.visible and not w.ReaderInput.visible and not w.ReaderClose.visible and not w.ComposeInput.visible,'service request left a hidden editor open')
  return revision
end
local function acknowledge(revision,provider)
  sequence=sequence+1
  CBReturnData.revision='provider-ack-'..sequence
  CBReturnData.providerAckRevision=revision;CBReturnData.provider=provider
  load()
end

-- Every successful choice, including the last entry, has a successor. Repeat
-- the boundary after managed reloads rather than only exercising one click.
providerFresh({provider='mymemory'})
local previous='mymemory'
for _,selected in ipairs({'google','free','deepseek','mymemory','google','free','deepseek','mymemory'}) do
  local receipt=requestNext(selected,previous)
  acknowledge(receipt,selected);cleared(selected)
  previous=selected
end

-- Selection stays on the last helper-confirmed provider until the exact
-- request revision is acknowledged, even across snapshots and Lua reloads.
providerFresh({auto=true})
local revision=requestNext('google','mymemory')
local before=reloads;providerTicks(2)
assert(reloads==before,'provider request bypassed the configured three-second refresh interval')
providerTicks(1);assert(reloads==before+1,'provider request failed to refresh at the configured interval')
load();assert(pending('google','mymemory')==revision,'managed reload changed its pending request identity')
settings();currentCaption('MyMemory')
assert(w.ProviderNext.enabled==false,'pending service request can be submitted repeatedly')
before=reloads;providerTicks(3)
assert(reloads==before,'pending service request interrupted settings reopened by the player')
click('Settings')
providerTicks(3);assert(reloads==before+1,'closing reopened settings did not resume provider acknowledgement refresh')
load();assert(pending('google','mymemory')==revision,'closing settings changed its pending provider request')
CBReturnData.provider='google';CBReturnData.providerAckRevision='unrelated-request'
load();assert(pending('google','google')==revision,'unrelated acknowledgement cleared pending')
settings();currentCaption('Google');click('Settings')
acknowledge(revision,'google');cleared('google')
settings();currentCaption('Google');assert(w.ProviderNext.enabled==true,'successful acknowledgement did not unlock provider selection')

-- A rejected target acknowledges the request with the original provider and
-- a visible, safe warning. Missing DeepSeek credentials must not switch it.
providerFresh({provider='free'})
revision=requestNext('deepseek','free')
CBReturnData.serviceState='warning';CBReturnData.serviceMessageGbk=__REJECTION_HEX__
acknowledge(revision,'free');cleared('free')
assert(w.ServiceAlert.visible and (w.ServiceAlert.values.value or ''):find(__REJECTION__,1,true),'rejected provider acknowledgement lost its visible service warning')
settings();currentCaption('Pollinations AI');assert(w.ProviderNext.enabled==true,'rejected provider request left the selection locked')
click('Settings');load()
revision=requestNext('mymemory','free')
acknowledge(revision,'mymemory');cleared('mymemory')
revision=requestNext('google','mymemory')
acknowledge(revision,'google');cleared('google')

-- A completed receipt can arrive in the same snapshot as a paused/error state
-- (for example a DeepSeek authentication or balance failure). The button must
-- unlock and the next click must still wrap to the first service.
providerFresh({provider='free'})
revision=requestNext('deepseek','free')
CBReturnData.capture=false;CBReturnData.serviceState='error';CBReturnData.serviceMessageGbk=__REJECTION_HEX__
acknowledge(revision,'deepseek');cleared('deepseek')
revision=requestNext('mymemory','deepseek')
acknowledge(revision,'mymemory');cleared('mymemory')

-- Provider receipts are control traffic. Paused capture and disabled chat
-- auto-refresh must still retrieve one at the player's fixed refresh period.
for _,options in ipairs({{capture=false,auto=false},{capture=false,auto=true},{capture=true,auto=false}}) do
  providerFresh(options);revision=requestNext('google','mymemory')
  before=reloads;providerTicks(2);assert(reloads==before,'paused/manual service request refreshed too early')
  providerTicks(1);assert(reloads==before+1,'paused/manual provider request did not retrieve its acknowledgement')
  load();assert(pending('google','mymemory')==revision,'paused/manual reload lost its pending provider request')
  acknowledge(revision,'google');cleared('google')
  settings();currentCaption('Google')
end

-- Switching releases reading editors/search blockers without discarding an
-- unsubmitted Chinese draft. The next confirmed snapshot can resume reading.
providerFresh({capture=false,auto=false})
click('Compose');w.ComposeInput:SetText(__DRAFT__);reactions.compose_changed{widget=w.ComposeInput}
click('ReaderSearch');w.ReaderInput:SetText('missing-provider-search');click('ReaderApply')
assert(not text():find('translated-1',1,true),'provider search fixture did not filter its history')
revision=requestNext('google','mymemory')
assert(text():find('translated-1',1,true) and not w.ReaderInput.visible and not w.ReaderClose.visible,'provider request kept its hidden search/editor refresh blocker')
before=reloads;providerTicks(3);assert(reloads==before+1,'provider selection after a search/draft remained refresh-blocked')
acknowledge(revision,'google');cleared('google')
click('Compose')
assert(w.ComposeInput.visible and w.ComposeInput:GetText()==__DRAFT__,'provider change discarded the unsubmitted Chinese draft')

-- A missing helper receipt expires after about 90 seconds total, rather than
-- restarting the timeout on every normal three-second managed reload.
providerFresh({capture=false,auto=false})
revision=requestNext('google','mymemory')
local startedAt=displayState().providerRequestStartedAtMs
assert(type(startedAt)=='number' and startedAt==clockMs,'provider request did not record its wall-clock start')
for iteration=1,29 do
  providerTicks(3);load()
  assert(pending('google','mymemory')==revision,'provider request expired before the bounded timeout')
  assert(displayState().providerRequestStartedAtMs==startedAt,'managed reload restarted the provider request wall-clock timeout')
end
providerTicks(4);load();cleared('mymemory')
assert(displayState().providerNotice=='timeout','provider timeout warning was not preserved across a managed reload')
local timeoutText=w.ServiceAlert.values.value or ''
assert(w.ServiceAlert.visible and timeoutText:find(__SWITCH__,1,true) and timeoutText:find(__TIMEOUT__,1,true),'expired provider request did not show a switch-timeout warning')
settings();currentCaption('MyMemory');assert(w.ProviderNext.enabled==true,'expired provider request remained locked')
click('ProviderNext');pending('free','mymemory')
assert(displayState().providerNotice==nil,'retrying a provider change retained the previous timeout notice')

-- The official wall clock can be unavailable. Saved elapsed seconds still
-- bound a pending request across normal managed refreshes in that case.
providerFresh({capture=false,auto=false,noClock=true})
revision=requestNext('google','mymemory')
local previousElapsed=0
for iteration=1,29 do
  providerTicks(3);load()
  assert(pending('google','mymemory')==revision,'clockless provider request expired before its bounded timeout')
  local elapsed=displayState().providerRequestElapsed
  assert(type(elapsed)=='number' and elapsed>=previousElapsed+3,'managed reload reset the clockless provider timeout')
  previousElapsed=elapsed
end
providerTicks(4);load();cleared('mymemory')
timeoutText=w.ServiceAlert.values.value or ''
assert(displayState().providerNotice=='timeout' and w.ServiceAlert.visible and timeoutText:find(__SWITCH__,1,true) and timeoutText:find(__TIMEOUT__,1,true),'clockless provider request remained permanently pending or lost its warning')

print('PASS: helper-confirmed provider labels, durable separate pending target, exact-revision acknowledgements, rejection warnings and unlocked recovery.')
print('PASS: repeated full provider cycles, rejected DeepSeek advances after reload, and DeepSeek error/pause receipts unlock the next choice.')
print('PASS: fixed-period provider receipt refresh with paused capture/disabled auto-refresh, released editors/search and preserved unsubmitted Chinese draft.')
print('PASS: bounded 90-second provider switch timeout across repeated managed reloads and unavailable wall clock, visible timeout warning and reselectable provider.')
'''


def main():
    with tempfile.TemporaryDirectory(prefix='cb-provider-') as temporary:
        directory = Path(temporary)
        addon = build_package.generate_addon(directory / 'Addon')
        prefix = test_display.HARNESS.split("CBReturnData={revision='fixture'", 1)[0]
        reader_setup = test_reader.HARNESS.split('-- Stable source IDs', 1)[0]
        values = {
            '__FORM__': test_display.widget_expression(addon / 'MainForm.(WidgetForm).xdb'),
            '__BRIDGE__': fixture.literal((addon / 'Bridge.lua').as_posix()),
            '__CURRENT__': fixture.lua_bytes('当前翻译：'.encode('gbk')),
            '__REJECTION__': fixture.lua_bytes('切换失败，请先填写密钥。'.encode('gbk')),
            '__REJECTION_HEX__': fixture.literal('切换失败，请先填写密钥。'.encode('gbk').hex().upper()),
            '__SWITCH__': fixture.lua_bytes('切换'.encode('gbk')),
            '__TIMEOUT__': fixture.lua_bytes('超时'.encode('gbk')),
            '__DRAFT__': fixture.lua_bytes('准备出发，请等待队友。'.encode('gbk')),
        }
        script = prefix + reader_setup + HARNESS
        for key, value in values.items():
            script = script.replace(key, value)
        path = directory / 'provider.lua'
        path.write_text(script, encoding='ascii')
        subprocess.run([str(fixture.COMPILER), str(path)], check=True)


if __name__ == '__main__':
    main()
