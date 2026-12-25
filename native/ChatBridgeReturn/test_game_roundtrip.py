"""Exercise the packaged Lua -> EXE glossary -> Feed -> original Form path.

The chat event, game API and native widgets are fixtures. Only the packaged
assembly and its installed game scripts process the synthetic message. This
probe never loads personal settings or credentials and has no remote fallback.
"""
from pathlib import Path
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

import build_package
import test_data_feed as feed


# Link against the player EXE, keeping the test out of the shipped executable.
PROBE = r'''
using System;
using System.IO;
using System.Threading.Tasks;
using ChatBridgeReturn;

class RoundTrip {
    static void Publish(string root, Row row, string name) {
        Bridge.Publish(root, new[] {row}, true, true, assistantConnected:true,
                       gameClockConfirmed:true, gamePublishedAtMs:1000000, gameHeartbeatAtMs:1000000);
        string source = Path.Combine(Bridge.FeedAddon(root), "Initial.lua");
        if (File.ReadAllText(source) != File.ReadAllText(Path.Combine(Bridge.Addon(root), "Initial.lua")))
            throw new Exception("Feed and primary snapshots diverged");
        File.Copy(source, Path.Combine(root, name));
    }
    static void Main(string[] args) {
        string root = Bridge.Root(args[0]);
        CaptureEvent capture;
        if (!CaptureProtocol.TryRead(Console.ReadLine(), out capture)) throw new Exception("Bad capture");
        var buffer = new ChatBuffer();
        if (!buffer.Observe(capture, true) || buffer.Count != 1 || buffer.ReadyCount != 1)
            throw new Exception("Original and queue entry expected");
        Row pending = buffer.ReadyRows()[0];
        Publish(root, pending, "pending.lua");
        Row row = buffer.Take();
        ChatObjects.Translate(row, delegate(string input) {
            string result;
            if (!GameGlossary.TryTranslateExact(input, out result)) throw new Exception("Expected local glossary hit");
            return Task.FromResult(result);
        }).GetAwaiter().GetResult();
        row.translationState = "ready";
        var rows = Bridge.UpsertRows(new[] {pending}, new[] {row});
        if (rows.Count != 1 || rows[0].id != pending.id) throw new Exception("Duplicate translation");
        Publish(root, rows[0], "ready.lua");
    }
}
'''


def deliver(host, installed_feed, snapshot):
    # Load the actual helper output in a fresh, independent Feed VM.
    vm = feed.FeedVm(installed_feed, snapshot, host.deliver)
    assert [e[b'phase'] for e in vm.drain()] == [b'begin', b'rows', b'commit']
    host.call('__drain')
    assert host.call('__identity') and not host.primary_destroyed
    rows = host.snapshot()[b'rows']
    assert len(rows) == 1, 'one captured message should occupy one row'
    return rows[1]


def main():
    release = build_package.PACKAGE / build_package.EXE_NAME
    with tempfile.TemporaryDirectory(prefix='cb-game-roundtrip-') as temp:
        work = Path(temp)
        exe = Path(shutil.copy2(release, work))
        game = work / 'fixture'
        (game / 'bin').mkdir(parents=True)
        (game / 'bin/AOgame.exe').write_bytes(b'INERT TEST FIXTURE')
        (game / 'data/Mods/Docs').mkdir(parents=True)
        (game / 'data/Mods/Docs/ModdingDocuments.zip').write_bytes(b'fixture')
        subprocess.run([str(exe), '--install-only', str(game)], check=True, timeout=30)
        addons = game / 'data/Mods/Addons'
        primary = addons / 'LB_Allods_ChatBridge'
        sync = addons / 'LB_Allods_ChatBridgeFeed'
        for folder, scripts in ((primary, ['Initial.lua', 'ChatConversations.lua', 'ChatCapture.lua', 'Bridge.lua']),
                                (sync, ['Initial.lua', 'Feed.lua'])):
            desc = ET.parse(folder / 'AddonDesc.(UIAddon).xdb')
            assert desc.findtext('Name') == folder.name
            assert desc.findtext('userAddonInfo/version') == build_package.VERSION
            assert [node.get('href') for node in desc.findall('ScriptFileRefs/Item')] == scripts
            assert (desc.find('Form') is not None) == (folder == primary)
        source = work / 'RoundTrip.cs'
        probe = work / 'RoundTrip.exe'
        source.write_text(PROBE, encoding='ascii')
        subprocess.run([str(build_package.compiler()), '/nologo', '/r:' + str(exe),
                        '/out:' + str(probe), str(source)], check=True, timeout=30)
        host = feed.TwoAddonHost(primary)
        original, expected, unsent = [s.encode('gbk') for s in ('привет', '你好', '队伍草稿')]
        host.call('__composeInput', unsent)
        count, line = host.call('__captureLine', original)
        assert count == 1 and line.startswith(b'CBRETURN|CHAT6|')
        assert host.view('__composeView')[b'input'] == unsent, 'first captured message cleared the public draft'
        subprocess.run([str(probe), str(game)], input=line + b'\n', check=True, timeout=30)
        pending = deliver(host, sync, game / 'pending.lua')
        assert pending[b'translationState'] == b'pending' and original in host.call('__visibleChat')
        assert host.view('__composeView')[b'input'] == unsent
        # A new publisher asks for a fresh probe. Its first snapshot cannot
        # reuse an echo from the old VM even at the exact same millisecond.
        assert host.call('__now') == 1000000 and b'ms' not in host.call('__latencyLabel')
        host.call('__advanceSecond')
        ready = deliver(host, sync, game / 'ready.lua')
        assert b'1000 ms' in host.call('__latencyLabel'), 'installed Feed did not complete the fresh latency probe'
        visible = host.call('__visibleChat')
        assert ready[b'translationState'] == b'ready' and visible.count(expected) == 1 and original not in visible
        assert ready[b'orig'].lower() == original.hex().encode() and ready[b'zh'].lower() == expected.hex().encode()
        assert ready[b'channel'] == host.main.globals()[b'CHAT_TYPE_PARTY']
        assert all(ready[k] == pending[k] for k in (b'id', b'sourceId', b'order', b'session', b'who', b'channel'))
        assert host.view('__composeView')[b'input'] == unsent
        assert host.call('__logCount', b'CBRETURN|COMPOSE|') == 0
        print('PASS: packaged party chat -> CHAT6 -> EXE local Russian glossary -> independent Feed VMs -> Chinese on the same Form and row; unsent draft intact, no remote service or game.')


if __name__ == '__main__':
    main()
