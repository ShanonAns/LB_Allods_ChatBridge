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
local nativeFeedReload=common.StateReloadManagedAddon
common.StateReloadManagedAddon=function(name)
  nativeFeedReload(name)
  deliverFeedSnapshot{publishedAtMs=clockMs}
end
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
  if options.startupNotice then
    local saved=displayState();saved.provider=CBReturnData.provider;saved.providerNotice=options.startupNotice
    saved.providerNoticeContext=deep(options.noticeContext)
    if options.noticeRequestRevision then
      saved.providerNoticeContext={requestRevision=options.noticeRequestRevision,snapshotRevision=CBReturnData.revision}
    end
    CBReturnData.assistantConnected=true;CBReturnData.serviceState='ready'
  end
  for key,value in pairs(options.status or {}) do CBReturnData[key]=value end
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
  assert(type(saved.providerRequestId)=='string' and #saved.providerRequestId==32 and saved.providerRequestId:match('^[0-9a-f]+$'),'pending selection lost its independent durable request ID')
  return saved.providerRequestRevision
end
local function cleared(confirmed)
  local saved=displayState()
  assert(saved.provider==confirmed,'service acknowledgement stored the wrong confirmed provider')
  assert(saved.providerRequested==nil and saved.providerRequestRevision==nil and saved.providerRequestId==nil,'service acknowledgement left the selection locked pending')
end
local function requests()
  local result={}
  for _,value in ipairs(logs) do
    local revision,provider,requestId=value:match('^CBRETURN|PROVIDER|([%w_-]+)|([a-z]+)|([0-9a-f]+)$')
    if revision then result[#result+1]={revision=revision,provider=provider,requestId=requestId} end
  end
  return result
end
local function warningVisible()
  if not w.ReaderStatus:IsVisibleEx() then return w.ServiceAlert:IsVisibleEx() end
  assert(not w.ServiceAlert:IsVisibleEx(),'compact navigation duplicated the service warning')
  return w.ReaderStatus.values.button_label==__SERVICE_ENTRY__ and w.ReaderStatus.textAttributes.color=='0xFFFFD391'
end
local function warningDetails()
  assert(warningVisible(),'no visible warning entry')
  if not w.ReaderStatus:IsVisibleEx() then return w.ServiceAlert.values.value or '' end
  click('ReaderStatus')
  assert(w.ReaderInput:IsVisibleEx() and w.ReaderClose:IsVisibleEx(),'status details not reachable')
  local detail=w.ReaderInput:GetText();click('ReaderClose')
  return detail
end
local function requestNext(expected,confirmed)
  local names={mymemory='MyMemory',google='Google',free='Pollinations AI',deepseek='DeepSeek'}
  settings();currentCaption(names[confirmed])
  click('ProviderNext')
  local revision=pending(expected,confirmed);local sent=requests()
  assert(#sent>0 and sent[#sent].revision==revision and sent[#sent].provider==expected and sent[#sent].requestId==displayState().providerRequestId,'service request did not match its durable pending selection/ID')
  assert(type(displayState().providerRequestElapsed)=='number','service request did not persist its fallback elapsed time')
  assert(not w.SettingsTitle.visible and not w.ReaderInput.visible and not w.ReaderClose.visible and w.ComposeInput:IsVisibleEx() and not w.ComposeInput.focus and not w.ReaderInput.focus,'service request left an editor focused or hid the dock')
  return revision
end
local function acknowledge(revision,provider,requestId)
  sequence=sequence+1
  if requestId==nil then
    local saved=displayState();local context=saved.providerNoticeContext
    if saved.providerRequestRevision==revision then requestId=saved.providerRequestId
    elseif type(context)=='table' and context.requestRevision==revision then requestId=context.requestId end
  end
  deliverFeedSnapshot{revision='provider-ack-'..sequence,publishedAtMs=clockMs,
    providerAckRevision=revision,providerAckRequestId=requestId,provider=provider}
end

-- Legacy saved switch warnings cannot outlive a fresh, connected helper on
-- the already-confirmed provider. Opening the UI must not submit a request.
for _,notice in ipairs({'timeout','failed'}) do
  providerFresh({provider='google',startupNotice=notice})
  cleared('google')
  assert(displayState().providerNotice==nil,'fresh healthy startup kept an orphan '..notice..' provider warning')
  assert(not warningVisible(),'fresh healthy startup still displays its orphan provider warning')
  assert(#requests()==0,'startup notice recovery resubmitted a provider request')
end

-- A saved alert is retired only by a current connected receipt. Invalid,
-- future, stale, paused, disconnected or clockless snapshots cannot do so.
for _,scenario in ipairs({
  {name='stale',status={publishedAtMs=1796083200000-16001}},
  {name='future',status={publishedAtMs=1796083200000+6000}},
  {name='invalid timestamp',status={publishedAtMs='not-a-clock'}},
  {name='zero timestamp',status={publishedAtMs=0}},
  {name='disconnected',status={assistantConnected=false}},
  {name='nonboolean connected',status={assistantConnected='true'}},
  {name='paused',status={capture=false}},
  {name='nonboolean capture',status={capture='true'}},
  {name='invalid provider',status={provider='not-a-provider'}},
  {name='clockless',noClock=true},
}) do
  providerFresh({provider='google',startupNotice='timeout',noClock=scenario.noClock,status=scenario.status})
  cleared('google')
  assert(displayState().providerNotice=='timeout' and warningVisible(),
    scenario.name..' startup falsely retired its provider warning')
  assert(#requests()==0,scenario.name..' startup resubmitted a provider request')
end

-- A real helper service warning is retained with its original message. It
-- must never be hidden by otherwise fresh same-provider startup recovery.
for _,serviceState in ipairs({'warning','error'}) do
  providerFresh({provider='google',startupNotice='timeout',
    status={serviceState=serviceState,serviceMessageGbk=__REJECTION_HEX__}})
  assert(displayState().providerNotice=='timeout' and warningVisible()
    and (warningDetails()):find(__REJECTION__,1,true),
    'startup recovery erased a real '..serviceState..' from the helper')
end

-- A notice can be the only visual difference on a healthy heartbeat: data,
-- provider, capture and service state remain identical. The feed must repaint
-- its alert and release the old layout reserve in the existing native form.
providerFresh({provider='google',status={assistantConnected=true,serviceState='ready'}})
local healthyFilterY,healthyLineY=w.ViewAll.placement.posY,w.Line1.placement.posY
for _,notice in ipairs({'timeout','failed'}) do
  providerFresh({provider='google',startupNotice=notice,noticeRequestRevision='notice-only-'..notice})
  assert(displayState().providerNotice==notice and warningVisible(),
    'same-snapshot healthy render erased a newly recorded '..notice..' warning')
  if w.ReaderStatus:IsVisibleEx() then
    assert(w.ViewAll.placement.posY==healthyFilterY and w.Line1.placement.posY==healthyLineY,
      'compact warning moved the reading area')
    providerTicks(1)
    assert(warningVisible(),'timer overwrote a provider warning before its receipt')
    assert(warningDetails():find(notice=='timeout' and __SWITCH__ or __FAILED__,1,true),'compact warning details were lost')
  else
    assert(w.ViewAll.placement.posY>healthyFilterY and w.Line1.placement.posY>healthyLineY,
      'expanded provider warning did not reserve its alert height')
  end
  local owner,title,dataOwner=mainForm,w.Title,CBReturnData
  local beforeRequests=#requests()
  deliverFeedSnapshot{publishedAtMs=clockMs}
  assert(displayState().providerNotice==nil and displayState().providerNoticeContext==nil,
    'new healthy same-provider heartbeat retained its '..notice..' context')
  assert(not warningVisible() and w.ViewAll.placement.posY==healthyFilterY and w.Line1.placement.posY==healthyLineY,
    'notice-only heartbeat failed to repaint the alert or reclaim its reserved layout')
  assert(mainForm==owner and w.Title==title and CBReturnData==dataOwner and #requests()==beforeRequests,
    'notice-only recovery rebuilt its native owner/title/data or sent a provider request')
  load()
  assert(displayState().providerNotice==nil and displayState().providerNoticeContext==nil,
    'managed reload resurrected a recovered provider warning')
end

-- Compact mode has no expanded alert widget; its warning is the title itself.
-- A notice-only heartbeat must therefore repaint that title in the same VM.
providerFresh({provider='google',startupNotice='timeout',noticeRequestRevision='compact-timeout'})
click('Compact')
local compactOwner,compactTitle=mainForm,w.Title
assert((w.Title.values.value or ''):find(__SERVICE_WARNING__,1,true),
  'compact provider warning fixture did not expose its service title')
deliverFeedSnapshot{publishedAtMs=clockMs}
assert(displayState().providerNotice==nil and displayState().providerNoticeContext==nil,
  'compact healthy heartbeat retained its old provider notice')
assert(mainForm==compactOwner and w.Title==compactTitle and displayState().compact==true
  and w.Title.values.value:find(__NEW_MESSAGES__..'0',1,true) and not warningVisible(),
  'compact notice-only recovery did not repaint the warning title in place')

-- Corrupt historical preference values are treated as legacy/orphan notices.
-- Exercise real Lua loading for scalar, incomplete and unsafe revision fields.
for _,context in ipairs({false,42,'invalid',{},
  {requestRevision='valid-request'},
  {requestRevision='',snapshotRevision='snapshot'},
  {requestRevision='unsafe request',snapshotRevision='snapshot'},
  {requestRevision=string.rep('r',81),snapshotRevision='snapshot'},
  {requestRevision='valid-request',snapshotRevision=''},
  {requestRevision='valid-request',snapshotRevision={}},
  {requestRevision='valid-request',snapshotRevision='unsafe snapshot'},
  {requestRevision='valid-request',snapshotRevision=string.rep('s',81)},
}) do
  providerFresh({provider='google',startupNotice='failed',noticeContext=context,status={capture=false}})
  assert(displayState().providerNotice=='failed','malformed context suppressed a paused provider warning')
  deliverFeedSnapshot{publishedAtMs=clockMs,capture=true}
  assert(displayState().providerNotice==nil and displayState().providerNoticeContext==nil
    and not warningVisible() and #requests()==0,
    'malformed stored context was not safely recovered as an orphan warning')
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
local settingsForm,settingsTitle=mainForm,w.SettingsTitle
local pendingRequests=#requests();before=reloads;providerTicks(3)
assert(reloads==before+1,'reopened settings blocked the independent provider receipt feed')
assert(mainForm==settingsForm and w.SettingsTitle==settingsTitle and w.SettingsTitle.visible and w.ProviderNext.visible and w.ProviderNext.enabled==false,'provider feed rebuilt or interrupted reopened settings')
assert(pending('google','mymemory')==revision and CBReturnData.provider=='mymemory' and #requests()==pendingRequests,'settings feed changed the actual provider, pending request or resubmitted without an acknowledgement')
currentCaption('MyMemory');click('Settings')
providerTicks(3);assert(reloads==before+2,'closing reopened settings stopped the independent provider receipt feed')
load();assert(pending('google','mymemory')==revision,'closing settings changed its pending provider request')
CBReturnData.provider='google';CBReturnData.providerAckRevision='unrelated-request'
load();assert(pending('google','google')==revision,'unrelated acknowledgement cleared pending')
settings();currentCaption('Google');click('Settings')
acknowledge(revision,'google');cleared('google')
settings();currentCaption('Google');assert(w.ProviderNext.enabled==true,'successful acknowledgement did not unlock provider selection')

-- Two explicit choices can use one unchanged helper snapshot: A times out,
-- then B is clicked before another receipt. A late ACK must not consume B.
for _,lateNotice in ipairs({false,true}) do
  providerFresh({capture=false,auto=false})
  local originalRevision=requestNext('google','mymemory')
  local firstId=displayState().providerRequestId
  clockMs=clockMs+90000;events.EVENT_SECOND_TIMER();cleared('mymemory')
  assert(displayState().providerNoticeContext.requestId==firstId,'A timeout lost its independent receipt identity')
  local nextRevision=requestNext('free','mymemory')
  local secondId=displayState().providerRequestId
  assert(nextRevision==originalRevision and secondId~=firstId,'two choices on one snapshot reused their request ID or changed the test snapshot')
  local requestCount=#requests()
  acknowledge(originalRevision,'google',firstId)
  assert(pending('free','google')==nextRevision and displayState().providerRequestId==secondId,'A late ACK from the same snapshot consumed B')
  load();assert(pending('free','google')==nextRevision and displayState().providerRequestId==secondId,'VM reload confused A receipt with B pending')
  CBReturnData.providerAckRevision=nextRevision;CBReturnData.providerAckRequestId=nil;load()
  assert(pending('free','google')==nextRevision,'legacy ACK without an ID consumed a modern B request')
  CBReturnData.providerAckRevision='wrong-snapshot';CBReturnData.providerAckRequestId=secondId;load()
  assert(pending('free','google')==nextRevision,'correct B ID with the wrong snapshot consumed B')
  if lateNotice then
    clockMs=clockMs+90000;events.EVENT_SECOND_TIMER();cleared('google')
    local context=displayState().providerNoticeContext
    assert(context.requestRevision==nextRevision and context.requestId==secondId,'B timeout did not retain both receipt keys')
    acknowledge(originalRevision,'google',firstId)
    assert(displayState().providerNotice=='timeout' and displayState().providerNoticeContext.requestId==secondId,'A late ACK cleared B timeout notice from the same snapshot')
  end
  acknowledge(nextRevision,'free',secondId);cleared('free')
  assert(displayState().providerNotice==nil and displayState().providerNoticeContext==nil,'exact B ACK did not clear its own active request/notice')
  assert(#requests()>=requestCount,'late ACK processing discarded recorded request evidence')
  for _,sent in ipairs(requests()) do assert(sent.requestId==firstId or sent.requestId==secondId,'late ACK processing created a third request identity') end
end

-- Feed commits keep an already-open settings/search UI in the same VM. A
-- pending target cannot become the actual provider until a helper snapshot.
providerFresh({auto=true});revision=requestNext('google','mymemory')
settings();local receiptForm,receiptSettings=mainForm,w.SettingsTitle
before=reloads;pendingRequests=#requests();providerTicks(3)
assert(reloads==before+1 and mainForm==receiptForm and w.SettingsTitle==receiptSettings and w.SettingsTitle.visible,'pending receipt feed did not preserve the reopened settings UI')
assert(CBReturnData.provider=='mymemory' and pending('google','mymemory')==revision and #requests()==pendingRequests,'polling applied the target or repeated a provider request before a helper acknowledgement')
acknowledge(revision,'google');cleared('google');currentCaption('Google')
assert(mainForm==receiptForm and w.SettingsTitle==receiptSettings and w.SettingsTitle.visible and w.ProviderNext.enabled,'exact helper receipt rebuilt/closed settings or left selection locked')
click('Settings');click('ReaderSearch');w.ReaderInput:SetText('unsubmitted-provider-search');w.ReaderInput:SetFocus(true)
local searchInput=w.ReaderInput;before=reloads;pendingRequests=#requests();providerTicks(6)
assert(reloads==before+2 and mainForm==receiptForm and w.ReaderInput==searchInput and searchInput.visible and searchInput.focus==true and searchInput:GetText()=='unsubmitted-provider-search','independent feed replaced, blurred or edited the active search input')
assert(CBReturnData.provider=='google' and #requests()==pendingRequests,'search feed switched service or submitted another provider request')
click('ReaderClose')

-- A rejected target acknowledges the request with the original provider and
-- a visible, safe warning. Missing DeepSeek credentials must not switch it.
providerFresh({provider='free',status={assistantConnected=true}})
revision=requestNext('deepseek','free')
CBReturnData.serviceState='warning';CBReturnData.serviceMessageGbk=__REJECTION_HEX__
acknowledge(revision,'free');cleared('free')
assert(warningVisible() and (warningDetails()):find(__REJECTION__,1,true),'rejected provider acknowledgement lost its visible service warning')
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
local timeoutText=warningDetails()
assert(warningVisible() and timeoutText:find(__SWITCH__,1,true) and timeoutText:find(__UNCONFIRMED__,1,true) and timeoutText:find(__HELPER_STATE__,1,true) and timeoutText:find('MyMemory',1,true) and not timeoutText:find(__CONNECTION_BAD__,1,true),'expired provider request did not show a switch-timeout warning')
settings();currentCaption('MyMemory');assert(w.ProviderNext.enabled==true,'expired provider request remained locked')
click('ProviderNext');pending('free','mymemory')
assert(displayState().providerNotice==nil and displayState().providerNoticeContext==nil,'retrying a provider change retained the previous timeout notice/context')

-- A newly timed-out request retains exactly the request and snapshot that
-- failed, unlocks immediately, and survives a paused manual feed/VM reload.
providerFresh({provider='google',capture=false,auto=false})
revision=requestNext('free','google')
local failedSnapshot=CBReturnData.revision
clockMs=clockMs+90000;events.EVENT_SECOND_TIMER();cleared('google')
local timeoutContext=displayState().providerNoticeContext
assert(displayState().providerNotice=='timeout' and type(timeoutContext)=='table'
  and timeoutContext.requestRevision==revision and timeoutContext.snapshotRevision==failedSnapshot,
  'timeout did not persist its exact request/snapshot notice context')
CBReturnData.capture=true;CBReturnData.assistantConnected=true
CBReturnData.serviceState='ready';CBReturnData.publishedAtMs=clockMs
load();cleared('google')
assert(displayState().providerNotice=='timeout' and warningVisible(),
  'same-snapshot healthy render erased its just-timed-out provider notice')
CBReturnData.capture=false;load()
before=reloads;click('Refresh');load()
assert(reloads==before+1 and displayState().providerNotice=='timeout'
  and displayState().providerNoticeContext.requestRevision==revision
  and displayState().providerNoticeContext.snapshotRevision==failedSnapshot,
  'paused manual feed/VM reload lost the timeout notice context')
assert(warningVisible(),'paused manual feed/VM reload hid the timeout notice')
deliverFeedSnapshot{publishedAtMs=clockMs,capture=true,assistantConnected=true,serviceState='ready'}
assert(displayState().providerNotice==nil and displayState().providerNoticeContext==nil
  and not warningVisible(),'new healthy snapshot did not recover a timed-out request')

-- A failed log submission has the same safe context behavior as timeout.
-- Retrying must clear both fields before recording the new active request.
providerFresh({provider='google',capture=false,auto=false})
local nativeProviderLog=common.LogInfo
common.LogInfo=function(category,value)
  if value:find('CBRETURN|PROVIDER|',1,true)==1 then error('fixture provider submission failure') end
  return nativeProviderLog(category,value)
end
settings();local submissionRevision=CBReturnData.revision;click('ProviderNext')
common.LogInfo=nativeProviderLog
cleared('google')
local failedContext=displayState().providerNoticeContext
assert(displayState().providerNotice=='failed' and type(failedContext)=='table'
  and failedContext.requestRevision==submissionRevision and failedContext.snapshotRevision==submissionRevision,
  'failed provider submission did not persist its exact request/snapshot context')
load();assert(displayState().providerNotice=='failed','paused reload discarded a failed submission notice')
revision=requestNext('deepseek','google')
assert(displayState().providerNotice==nil and displayState().providerNoticeContext==nil,
  'retry retained the previous provider notice context')
acknowledge(revision,'deepseek');cleared('deepseek')

-- Late exact receipts still resolve a timed-out notice while capture is
-- paused, and leave the real helper service failure visible. Wrong receipts
-- cannot resolve it; unlike active requests, late notice ACKs need freshness.
for _,serviceState in ipairs({'warning','error'}) do
  local lateRevision='late-notice-'..serviceState
  providerFresh({provider='google',startupNotice='timeout',noticeRequestRevision=lateRevision,
    status={capture=false,serviceState=serviceState,serviceMessageGbk=__REJECTION_HEX__}})
  acknowledge('wrong-'..lateRevision,'google');cleared('google')
  assert(displayState().providerNotice=='timeout' and displayState().providerNoticeContext.requestRevision==lateRevision,
    'wrong late acknowledgement cleared a paused timeout warning')
  acknowledge(lateRevision,'google');cleared('google')
  local alert=warningDetails()
  assert(displayState().providerNotice==nil and displayState().providerNoticeContext==nil
    and warningVisible() and alert:find(__REJECTION__,1,true) and not alert:find(__UNCONFIRMED__,1,true),
    'exact late paused receipt failed to clear only its provider notice and preserve the real '..serviceState)
  assert(#requests()==0,'late acknowledgement recovery resubmitted a provider request')
end
for _,scenario in ipairs({
  {name='stale',status={publishedAtMs=1796083200000-16001}},
  {name='future',status={publishedAtMs=1796083200000+6000}},
  {name='invalid timestamp',status={publishedAtMs=false}},
  {name='clockless',noClock=true},
  {name='invalid provider',status={provider='invalid-provider'}},
}) do
  local status=scenario.status or {};status.capture=false;status.providerAckRevision='late-untrusted'
  providerFresh({provider='google',startupNotice='timeout',noticeRequestRevision='late-untrusted',
    status=status,noClock=scenario.noClock})
  assert(displayState().providerNotice=='timeout' and warningVisible(),
    scenario.name..' exact late receipt falsely retired its provider notice')
end

-- Preserve the active-request contract: the existing exact receipt wins
-- even when its status lease is unavailable. Freshness gates only old notices.
for _,scenario in ipairs({
  {timestamp=1796083200000-16001},
  {timestamp=1796083200000+6000},
  {timestamp=false},
  {noClock=true},
}) do
  providerFresh({capture=false,noClock=scenario.noClock})
  revision=requestNext('google','mymemory')
  CBReturnData.provider='google';CBReturnData.providerAckRevision=revision;CBReturnData.providerAckRequestId=displayState().providerRequestId
  if scenario.timestamp~=nil then CBReturnData.publishedAtMs=scenario.timestamp end
  load();cleared('google')
  assert(displayState().providerNotice==nil and displayState().providerNoticeContext==nil,
    'active exact provider receipt was incorrectly gated on late-notice freshness')
end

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
timeoutText=warningDetails()
assert(displayState().providerNotice=='timeout' and warningVisible() and timeoutText:find(__SWITCH__,1,true) and timeoutText:find(__UNCONFIRMED__,1,true) and timeoutText:find(__HELPER_STATE__,1,true) and timeoutText:find('MyMemory',1,true) and not timeoutText:find(__CONNECTION_BAD__,1,true),'clockless provider request remained permanently pending or lost its warning')

print('PASS: legacy timeout/failed startup recovery on fresh same-provider helper receipts, safe lease/connection gates, context validation, and in-place expanded/compact notice-only repaint.')
print('PASS: persisted timeout/submission-failure contexts, same-snapshot protection, paused manual reload, newer healthy recovery and exact fresh late receipts retaining real service errors/warnings.')
print('PASS: helper-confirmed provider labels, durable separate pending target, exact request-ID/revision acknowledgements, rejection warnings and unlocked recovery.')
print('PASS: same-snapshot A timeout/B retry keep distinct persisted IDs across reload; late A, missing-ID and wrong-revision ACKs preserve active B and its timeout notice; exact B ACK unlocks without a third request identity.')
print('PASS: repeated full provider cycles, rejected DeepSeek advances after reload, and DeepSeek error/pause receipts unlock the next choice.')
print('PASS: fixed-period live provider receipt feed with paused capture/disabled auto-refresh, reopened settings and focused search preserved in the same VM, no premature service change or duplicate request, released editors/search and preserved unsubmitted Chinese draft.')
print('PASS: bounded 90-second provider switch timeout across repeated managed reloads and unavailable wall clock, visible unconfirmed-switch guidance naming the actual provider and assistant without a false connection-failure warning, and reselectable provider.')
'''


def run_lua_fixture():
    with tempfile.TemporaryDirectory(prefix='cb-provider-') as temporary:
        directory = Path(temporary)
        addon = build_package.generate_addon(directory / 'Addon')
        prefix = test_display.HARNESS.split("CBReturnData={revision='fixture'", 1)[0]
        reader_setup = test_reader.HARNESS.split('-- Observe the actual production layout closure', 1)[0]
        values = {
            '__FORM__': test_display.widget_expression(addon / 'MainForm.(WidgetForm).xdb'),
            '__BRIDGE__': fixture.literal((addon / 'Bridge.lua').as_posix()),
            '__CURRENT__': fixture.lua_bytes('当前翻译：'.encode('gbk')),
            '__REJECTION__': fixture.lua_bytes('切换失败，请先填写密钥。'.encode('gbk')),
            '__REJECTION_HEX__': fixture.literal('切换失败，请先填写密钥。'.encode('gbk').hex().upper()),
            '__SWITCH__': fixture.lua_bytes('切换'.encode('gbk')),
            '__UNCONFIRMED__': fixture.lua_bytes('尚未确认'.encode('gbk')),
            '__HELPER_STATE__': fixture.lua_bytes('助手状态'.encode('gbk')),
            '__CONNECTION_BAD__': fixture.lua_bytes('连接不良'.encode('gbk')),
            '__SERVICE_ENTRY__': fixture.lua_bytes(bytes.fromhex('B7FECEF1CCE1D0D1')),
            '__FAILED__': fixture.lua_bytes(bytes.fromhex('CEDEB7A8CCE1BDBB')),
            '__SERVICE_WARNING__': fixture.lua_bytes(bytes.fromhex('B7ADD2EBB7FECEF1CCE1D0D1')),
            '__NEW_MESSAGES__': fixture.lua_bytes('新消息：'.encode('gbk')),
            '__DRAFT__': fixture.lua_bytes('准备出发，请等待队友。'.encode('gbk')),
        }
        script = prefix + reader_setup + HARNESS
        for key, value in values.items():
            script = script.replace(key, value)
        path = directory / 'provider.lua'
        path.write_text(script, encoding='ascii')
        subprocess.run([str(fixture.COMPILER), str(path)], check=True)
        source = (addon / 'Bridge.lua').read_bytes()
        assert source.count(b'tightLayout=true') == 1
        fallback = directory / 'Bridge-inline.lua'
        fallback.write_bytes(source.replace(b'tightLayout=true', b'tightLayout=false'))
        inline_test = directory / 'provider-inline.lua'
        inline_test.write_text(script.replace(values['__BRIDGE__'], fixture.literal(fallback.as_posix())), encoding='ascii')
        subprocess.run([str(fixture.COMPILER), str(inline_test)], check=True)


def main():
    subprocess.run([str(Path(__file__).resolve().parent / 'ChatBridgeReturn.TestHost.exe'),
                    '--provider-switch-tests'], check=True, timeout=30)
    run_lua_fixture()


if __name__ == '__main__':
    main()
