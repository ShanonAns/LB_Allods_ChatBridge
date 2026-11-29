"""Verify the shareable EXE installs with no Addon folder or personal state."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import tempfile
import zipfile
import build_package
import struct
import zlib
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent


def verify_theme_resources(addon):
    files = {path.name for path in addon.iterdir() if path.is_file()}
    assert 8 <= len(files) <= 128, 'generated resources exceed embedded bounds'
    form = ET.parse(addon / 'MainForm.(WidgetForm).xdb').getroot()
    child_refs = [node.get('href') for node in form.findall('Children/Item')]
    for name, kind in (('ResizeHandle', 'WidgetPanel'), ('ResizeGrip', 'WidgetTextView')):
        resource = name + '.(' + kind + ').xdb'
        assert child_refs.count(resource) == 1, 'resize resource missing or duplicated: ' + name
        widget = ET.parse(addon / resource).getroot()
        assert widget.findtext('Name') == name
        assert widget.findtext('Visible') == 'true', 'resize control is not discoverable by default'
        assert int(widget.findtext('Placement/X/Size')) >= 24 and int(widget.findtext('Placement/Y/Size')) >= 24, 'resize target too small'
        assert int(widget.findtext('Priority')) > 250, 'resize target can be obscured by ordinary controls'
    handle = ET.parse(addon / 'ResizeHandle.(WidgetPanel).xdb').getroot()
    grip = ET.parse(addon / 'ResizeGrip.(WidgetTextView).xdb').getroot()
    assert handle.findtext('TransparentInput') == 'false' and handle.findtext('PickChildrenOnly') == 'false', 'resize handle does not receive drag input'
    assert handle.find('BackLayer').get('href') == 'SettingsButtonNormal.(WidgetLayerTiledTexture).xdb', 'resize handle lacks a visible local background'
    assert grip.findtext('TransparentInput') == 'true', 'resize decoration intercepts drag input'
    assert int(grip.findtext('Priority')) > int(handle.findtext('Priority')), 'resize decoration is hidden by its background'
    for axis in ('X', 'Y'):
        assert grip.findtext('Placement/' + axis + '/Pos') == handle.findtext('Placement/' + axis + '/Pos')
        assert grip.findtext('Placement/' + axis + '/Size') == handle.findtext('Placement/' + axis + '/Size')
    drag = ET.parse(addon / 'DragHandle.(WidgetPanel).xdb').getroot()
    assert drag.findtext('TransparentInput') == 'false' and drag.findtext('PickChildrenOnly') == 'false', 'title movement target was removed'
    print('PASS: visible 24px resize target, transparent grip decoration and independent title drag input')
    surface_colors, border_colors = [], []
    for theme in ('Warm', 'Ice'):
        for suffix, reader in (('ReaderPanel', True), ('SettingsPanel', False)):
            panel = ET.parse(addon / (theme + suffix + '.(WidgetPanel).xdb')).getroot()
            assert panel.findtext('Visible') == 'false', 'optional theme is visible before Lua applies selection'
            assert panel.findtext('TransparentInput') == ('true' if reader else 'false')
            assert panel.findtext('Priority') == ('10' if reader else '100')
            assert panel.find('BackLayer').get('href') == theme + 'Surface.(WidgetLayerSimpleTexture).xdb'
            assert panel.find('FrontLayer').get('href') == theme + 'Background.(WidgetLayerTiledTexture).xdb'
        surface = ET.parse(addon / (theme + 'Surface.(WidgetLayerSimpleTexture).xdb')).getroot()
        assert surface.findtext('Scaling') == 'true'
        assert surface.find('textureItem').get('href') == 'ThemeFill.(UISingleTexture).xdb'
        surface_colors.append(surface.findtext('Color'))
        border = ET.parse(addon / (theme + 'Background.(WidgetLayerTiledTexture).xdb')).getroot()
        border_colors.append(border.findtext('Color'))
        assert border.find('textureItem').get('href') == 'MainFrame.(UISingleTexture).xdb'
    assert surface_colors == ['0xFF7A4926', '0xFF2F6B9A'], 'themes lost their distinct opaque brown/blue surfaces'
    assert border_colors == ['0xC0FFD18A', '0xC088C7FF'], 'themes lost their distinct frame tints'
    # Verify a complete opaque-white 32px DXT5 tile, not an arbitrary blob.
    fill = ET.parse(addon / 'ThemeFill.(UITexture).xdb').getroot()
    compressed = (addon / 'ThemeFill.(UITexture).bin').read_bytes()
    assert fill.findtext('type') == 'DXT5' and fill.findtext('width') == fill.findtext('height') == '32'
    assert int(fill.findtext('binaryFileSize')) == len(compressed)
    decoded = zlib.decompress(compressed)
    assert struct.unpack('<II', decoded[:8]) == (0, 1024)
    assert decoded[8:] == bytes.fromhex('FFFF000000000000FFFFFFFF00000000') * 64
    print('PASS: native frame plus distinct opaque brown/gold and blue/ice theme surfaces, bounded embedded resources and valid DXT5 tile')


def main():
    release = build_package.PACKAGE / 'LB_Allods_ChatBridge.exe'
    with zipfile.ZipFile(build_package.SHARE) as archive:
        assert archive.namelist() == ['LB_Allods_ChatBridge.exe'], 'share archive must contain exactly one EXE, without duplicate or extra entries'
        assert archive.read('LB_Allods_ChatBridge.exe') == release.read_bytes(), 'ZIP executable differs from release'
    assert not (release.parent / '使用说明.txt').exists(), 'obsolete sidecar instructions remain in release folder'
    companion = (HERE / 'Companion.cs').read_text(encoding='utf-8-sig')
    assert '使用帮助' in companion and 'BuildHelp' in companion, 'graphical in-EXE help is missing'
    print('PASS: share archive contains only the identical EXE; help remains graphical and inside the EXE')
    result = subprocess.run([str(HERE / 'ChatBridgeReturn.TestHost.exe'), '--package-tests'], capture_output=True, check=True, timeout=30)
    print(result.stdout.decode('utf-8', errors='replace').strip())
    with tempfile.TemporaryDirectory(prefix='cb-single-exe-') as temporary:
        temporary = Path(temporary)
        player = temporary / 'player download'
        player.mkdir()
        exe = player / 'Renamed Player Copy.exe'
        shutil.copy2(release, exe)
        game = temporary / 'Allods Game'
        (game / 'bin').mkdir(parents=True)
        (game / 'bin/AOgame.exe').write_bytes(b'INERT TEST FIXTURE')
        (game / 'data').mkdir()
        other = game / 'data/Mods/Addons/OtherPlayerAddon'
        other.mkdir(parents=True)
        (other / 'sentinel.txt').write_text('untouched', encoding='ascii')
        subprocess.run([str(exe), '--install-only', str(game)], check=True, timeout=30)
        installed = game / 'data/Mods/Addons/LB_Allods_ChatBridge'
        clean = build_package.generate_addon(temporary / 'expected-addon')
        verify_theme_resources(clean)
        expected = {path.name: path.read_bytes() for path in clean.iterdir() if path.is_file()}
        for name, content in expected.items():
            assert (installed / name).read_bytes() == content, 'embedded resource differs: ' + name
        assert not (player / 'Addon').exists(), 'sidecar unexpectedly required or created'
        assert sorted(path.name for path in player.iterdir()) == ['Renamed Player Copy.exe'], 'program wrote beside EXE'
        synthetic = b'Global("CBReturnData",{revision="retained",capture=false,auto=false,rows={}})\n'
        (installed / 'Initial.lua').write_bytes(synthetic)
        (installed / 'Bridge.lua').write_bytes(b'-- older fixture template\n')
        subprocess.run([str(exe), '--install-only', str(game)], check=True, timeout=30)
        assert (installed / 'Initial.lua').read_bytes() == synthetic, 'upgrade overwrote saved data'
        assert (installed / 'Bridge.lua').read_bytes() == expected['Bridge.lua']
        assert any((path / 'Bridge.lua').read_bytes() == b'-- older fixture template\n' for path in installed.parent.glob('.LB_Allods_ChatBridge-update-*'))
        assert all(not (path / 'AddonDesc.(UIAddon).xdb').exists() for path in installed.parent.glob('.LB_Allods_ChatBridge-update-*')), 'upgrade snapshots remain loadable addons'
        assert (other / 'sentinel.txt').read_text(encoding='ascii') == 'untouched'
    print('PASS: renamed standalone EXE installs/updates from embedded templates, preserves saved data and other addons, and keeps an upgrade snapshot')
    with tempfile.TemporaryDirectory(prefix='lb-legacy-migration-') as temporary:
        game = Path(temporary) / 'game'
        (game / 'bin').mkdir(parents=True)
        (game / 'bin/AOgame.exe').write_bytes(b'INERT TEST FIXTURE')
        addons = game / 'data/Mods/Addons'
        legacy = addons / 'ChatBridgeReturn'
        legacy.mkdir(parents=True)
        saved = b'Global("CBReturnData",{revision="legacy",capture=false,auto=false,rows={}})\n'
        (legacy / 'Initial.lua').write_bytes(saved)
        (legacy / 'cbreturn-owned.txt').write_text('ChatBridgeReturn 0.8 official Lua file bridge; no native module.\n', encoding='ascii')
        (legacy / 'Bridge.lua').write_bytes(b'-- LEGACY PERSONAL FIXTURE\n')
        (legacy / 'AddonDesc.(UIAddon).xdb').write_bytes(b'LEGACY DESCRIPTOR FIXTURE')
        (legacy / 'extra').mkdir()
        (legacy / 'extra/preserved.txt').write_bytes(b'PRESERVE NESTED STATE')
        legacy_backup = '.ChatBridgeReturn-backup-' + 'a' * 32
        (addons / legacy_backup).mkdir()
        (addons / legacy_backup / 'prior.txt').write_bytes(b'ORIGINAL PRE-08')
        legacy_record = addons / 'ChatBridgeReturn.install.json'
        record_bytes = json.dumps({'backup': legacy_backup}).encode('ascii')
        legacy_record.write_bytes(record_bytes)
        unrelated = addons / 'ChatBridge'
        unrelated.mkdir()
        (unrelated / 'sentinel').write_bytes(b'UNTOUCHED')
        subprocess.run([str(release), '--install-only', str(game)], check=True, timeout=30)
        current = addons / 'LB_Allods_ChatBridge'
        assert (current / 'Initial.lua').read_bytes() == saved, 'legacy saved data lost'
        assert not legacy.exists() and not legacy_record.exists(), 'legacy plugin still active after migration'
        state = json.loads((addons / 'LB_Allods_ChatBridge.install.json').read_text('utf-8'))
        assert state['legacy'].startswith('.LB_Allods_ChatBridge-legacy-')
        snapshot = addons / state['legacy']
        assert (snapshot / 'extra/preserved.txt').read_bytes() == b'PRESERVE NESTED STATE'
        assert (snapshot / 'installation-record.json').read_bytes() == record_bytes
        assert not (snapshot / 'AddonDesc.(UIAddon).xdb').exists(), 'legacy snapshot remains loadable'
        subprocess.run([str(release), '--install-only', str(game)], check=True, timeout=30)
        subprocess.run([str(release), '--remove-fixture', str(game)], check=True, timeout=30)
        assert not current.exists() and legacy.exists(), 'uninstall did not restore legacy addon'
        assert (legacy / 'Initial.lua').read_bytes() == saved
        assert (legacy / 'AddonDesc.(UIAddon).xdb').read_bytes() == b'LEGACY DESCRIPTOR FIXTURE'
        assert legacy_record.read_bytes() == record_bytes
        assert (addons / legacy_backup / 'prior.txt').read_bytes() == b'ORIGINAL PRE-08'
        assert (unrelated / 'sentinel').read_bytes() == b'UNTOUCHED'
    print('PASS: managed 0.8 migration preserves state, removes duplicate active addon, and uninstalls back to the intact legacy install')
    with tempfile.TemporaryDirectory(prefix='lb-migration-rollback-') as temporary:
        game = Path(temporary) / 'game'
        (game / 'bin').mkdir(parents=True)
        (game / 'bin/AOgame.exe').write_bytes(b'INERT TEST FIXTURE')
        addons = game / 'data/Mods/Addons'
        legacy = addons / 'ChatBridgeReturn'
        legacy.mkdir(parents=True)
        (legacy / 'Initial.lua').write_bytes(b'LEGACY SAVED STATE')
        (legacy / 'cbreturn-owned.txt').write_text('ChatBridgeReturn 0.8 fixture', encoding='ascii')
        (legacy / 'AddonDesc.(UIAddon).xdb').write_bytes(b'LEGACY DESCRIPTOR')
        (legacy / 'installation-record.json').write_bytes(b'EXISTING PLAYER FILE')
        (addons / 'ChatBridgeReturn.install.json').write_bytes(b'{"backup":null}')
        before = {p.relative_to(legacy).as_posix(): p.read_bytes() for p in legacy.rglob('*') if p.is_file()}
        result = subprocess.run([str(release), '--install-only', str(game)], capture_output=True, timeout=30)
        assert result.returncode != 0, 'conflicting legacy record was overwritten'
        assert not (addons / 'LB_Allods_ChatBridge').exists(), 'failed migration left active current plugin'
        assert not (addons / 'LB_Allods_ChatBridge.install.json').exists(), 'failed migration left a current install record'
        assert {p.relative_to(legacy).as_posix(): p.read_bytes() for p in legacy.rglob('*') if p.is_file()} == before
        assert (addons / 'ChatBridgeReturn.install.json').read_bytes() == b'{"backup":null}'
        assert all(not (path / 'AddonDesc.(UIAddon).xdb').exists() for path in addons.glob('.LB_Allods_ChatBridge-failed-*'))
    print('PASS: failed migration restores legacy bytes and descriptors, keeps the old record, and leaves no active duplicate')
    print('SHA256: ' + hashlib.sha256(release.read_bytes()).hexdigest())


if __name__ == '__main__':
    main()
