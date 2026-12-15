"""Fault-injected login/editor boundary tests against production Lua.

Reuse the conversation UI fixture without accessing game files, player data,
network services or clipboard. An old native editline must stay quarantined
until a successful empty write is also confirmed by the production read path.
"""
from pathlib import Path
import subprocess
import tempfile

import build_package
import lua51_preflight
import test_conversation_ui
import test_display
import test_reader
import test_support as fixture


HARNESS = r'''
local function composeRequests()
  local result={}
  for _,value in ipairs(logs) do
    if value:find('CBRETURN|COMPOSE|',1,true) then result[#result+1]=value end
  end
  return result
end

for _,boundary in ipairs({'unknown','new-session'}) do
  for _,failure in ipairs({'false','noop-true'}) do
    local r,c=start()
    typeDraft('PUBLIC_BEFORE_BOUNDARY')
    assert(r.switchConversation(peer('Alice','ShardA')),'fixture could not select old peer')
    local marker='OLD_LOGIN_'..boundary..'_'..failure
    typeDraft(marker)
    local owner=w.ComposeInput
    local originalSet,originalGet=owner.SetText,owner.GetText
    local attempts=0
    owner.SetText=function()
      attempts=attempts+1
      return failure=='noop-true'
    end
    if boundary=='unknown' then
      mission.GetWorldTimeMs=function() return nil end
      r.updateSession()
    else
      world,play=3000000,0;login='g-3000000-2-1'
      r.updateSession(login)
    end
    assert(attempts>0,'login boundary did not attempt to clear actual editor')
    assert(originalGet(owner)==marker,'fault injection did not preserve stale native text')
    assert(CBReturnComposeMemory.text=='' and CBReturnConversations.stats().bytes==0,
      'boundary kept old-login text in transient draft storage: '..boundary..'/'..failure)
    expectPeer(nil)

    local function refusesOldText(stage)
      local before=#composeRequests()
      local saved=r.saveConversationDraft()
      assert(saved==false,'unverified native clear allowed save: '..stage)
      click('ComposeTranslate')
      assert(c.pendingId==nil and #composeRequests()==before,
        'unverified native clear submitted an old-login COMPOSE request: '..stage)
      -- Native callbacks may arrive after a failed clear; they must not
      -- copy the retired widget contents back into the new login's memory.
      reactions.compose_changed{widget=owner}
      assert(CBReturnComposeMemory.text=='' and CBReturnConversations.stats().bytes==0,
        'late editline callback restored retired login text: '..stage)
      assert(CBReturnConversations.restoreDraft()=='',
        'unverified old text entered the new public draft: '..stage)
      assert(w.ComposeInput==owner,'boundary recovery replaced the persistent editor')
      noNativeSideEffects()
    end
    refusesOldText(boundary..'/'..failure)

    -- Restore a reliable new login while the native writer remains faulty.
    if boundary=='unknown' then
      world,play=3000000,0;login='g-3000000-2-1'
      mission.GetWorldTimeMs=function() return world end
      r.updateSession(login)
      refusesOldText('known-again/'..failure)
    end

    -- A successful SetText return alone is insufficient. The writer now
    -- clears its actual storage, but GetText still reports retired text.
    owner.SetText=originalSet
    owner.GetText=function() return marker end
    click('Compose')
    assert(originalGet(owner)=='','recovery did not attempt a real empty write')
    refusesOldText('write-success-readback-stale/'..boundary..'/'..failure)

    -- Only a later successful empty readback releases the quarantine.
    owner.GetText=originalGet
    click('Compose')
    assert(originalGet(owner)=='' and CBReturnComposeMemory.text==''
      and CBReturnConversations.stats().bytes==0,'confirmed clear did not leave an empty new-login editor')
    assert(r.saveConversationDraft()==true,'confirmed empty readback did not restore normal draft saving')
    local safe='CURRENT_LOGIN_'..boundary..'_'..failure
    typeDraft(safe)
    assert(r.saveConversationDraft()==true and CBReturnConversations.restoreDraft()==safe,
      'fresh new-login text could not be saved after verified recovery')
    local before=#composeRequests()
    click('ComposeTranslate')
    local requests=composeRequests()
    assert(c.pendingId~=nil and #requests==before+1,'verified recovery did not restore explicit translation')
    assert(requests[#requests]:find(hex(safe),1,true)
      and not requests[#requests]:find(hex(marker),1,true),'recovery submitted retired text instead of new text')
    noNativeSideEffects()
  end
end
print('PASS: G08 login-boundary false/no-op native writes quarantine old text; save/translate and stale callbacks fail closed without COMPOSE or native chat effects.')
print('PASS: G08 writer success with stale readback stays blocked; confirmed empty readback restores fresh-draft saving and explicit translation using the same editor.')
'''


def run(addon, directory):
    prefix = test_display.HARNESS.split("CBReturnData={revision='fixture'", 1)[0]
    helpers = test_reader.HARNESS.split('-- Observe the actual production layout closure', 1)[0]
    helpers = helpers.replace("local before=#logs;assert(loadfile(__BRIDGE__))()",
        "local before=#logs;assert(loadfile(__CONVERSATIONS__))();assert(loadfile(__BRIDGE__))()")
    needle = "gameEncoding=936,rowOrder='oldest-first'"
    assert needle in helpers, 'boundary fixture data insertion point changed'
    helpers = helpers.replace(needle, "publicationSession=string.rep('a',32),publicationSequence=1,"
        "assistantConnected=true,publishedAtMs=1800000000000,gamePublishedAtMs=1800000000000,gameClockConfirmed=true," + needle)
    marker = '-- G07/G08: one native editline'
    assert marker in test_conversation_ui.HARNESS, 'conversation fixture helpers changed'
    conversation_helpers = test_conversation_ui.HARNESS.split(marker, 1)[0]
    text = prefix + helpers + conversation_helpers + HARNESS
    for key, value in {
        '__FORM__': test_display.widget_expression(addon / 'MainForm.(WidgetForm).xdb'),
        '__BRIDGE__': fixture.literal((addon / 'Bridge.lua').as_posix()),
        '__CONVERSATIONS__': fixture.literal((addon / 'ChatConversations.lua').as_posix()),
        '__NEW_MESSAGES__': fixture.lua_bytes('新消息：'.encode('gbk')),
    }.items():
        text = text.replace(key, value)
    probe = directory / 'conversation-boundary.lua'
    probe.write_text(text, encoding='ascii')
    lua51_preflight.compile_lua51((addon / 'Bridge.lua', addon / 'ChatConversations.lua', probe))
    subprocess.run([str(fixture.COMPILER), str(probe)], check=True)


def main():
    with tempfile.TemporaryDirectory(prefix='cb-conversation-boundary-') as temporary:
        directory = Path(temporary)
        run(build_package.generate_addon(directory / 'Addon'), directory)


if __name__ == '__main__':
    main()
