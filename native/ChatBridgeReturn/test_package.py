"""Verify the shareable EXE installs with no Addon folder or personal state."""
from pathlib import Path
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import zipfile
import build_package
import theme_art
import struct
import zlib
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
MAXIMUM_ADDON_FILES = 512


def verify_game_tiled_layouts(addon):
    """Check the game constraints that AOUIEditor's renderer cannot model.

    AOUIEditor/README.md quotes the game UI developer: nonzero MiddleX/Y
    must be powers of two >= 32; zero MiddleX/Y requires zero RightX/BottomY.
    The editor explicitly ignores MiddleX/Y while rendering, so checking
    a pretty preview cannot detect the 16px-center large-panel regression.
    """
    count = 0
    for path in addon.glob('*.(WidgetLayerTiledTexture).xdb'):
        layer = ET.parse(path).getroot()
        layout = layer.find('Layout')
        assert layout is not None, 'tiled texture has no layout: ' + path.name
        single = ET.parse(addon / layer.find('textureItem').get('href')).getroot()
        texture = ET.parse(addon / single.find('singleTexture').get('href')).getroot()
        for tags, extent in ((('LeftX', 'MiddleX', 'RightX'), 'realWidth'),
                             (('TopY', 'MiddleY', 'BottomY'), 'realHeight')):
            first, middle, last = [int(layout.findtext(tag, '0')) for tag in tags]
            assert min(first, middle, last) >= 0, 'negative tiled slice: ' + path.name
            assert middle == 0 or (middle >= 32 and middle & (middle-1) == 0), 'game requires middle=0 or power-of-two >=32: ' + path.name
            assert middle != 0 or last == 0, 'zero tiled middle has a trailing slice: ' + path.name
            assert first+middle+last <= int(texture.findtext(extent)), 'tiled layout exceeds real source extent: ' + path.name
        count += 1
    assert count >= 40, 'themed tiled layers are missing'
    print('PASS: all tiled layers satisfy real-game middle/extent constraints (64px modern centers)')


def verify_scroll_resources(addon):
    '''Validate native template ownership and anchoring before packaging.'''
    form = ET.parse(addon / 'MainForm.(WidgetForm).xdb').getroot()
    refs = [node.get('href').split('#', 1)[0] for node in form.findall('Children/Item')]
    assert refs.count('ScrollBar.(WidgetDiscreteScrollBar).xdb') == 1, 'native scrollbar missing or duplicated'
    for template in ('ScrollSlider.(WidgetDiscreteSlider).xdb', 'ScrollSliderButton.(WidgetButton).xdb'):
        assert template not in refs, 'scrollbar template is a stray top-level widget: ' + template
    bar = ET.parse(addon / 'ScrollBar.(WidgetDiscreteScrollBar).xdb').getroot()
    assert bar.findtext('Visible') == 'false', 'scrollbar must start hidden until overflow is known'
    assert bar.findtext('Placement/X/Align') == 'WIDGET_ALIGN_LOW', 'pixel-positioned scrollbar retained HIGH anchor'
    assert bar.find('slider').get('href').split('#', 1)[0] == 'ScrollSlider.(WidgetDiscreteSlider).xdb'
    slider = ET.parse(addon / 'ScrollSlider.(WidgetDiscreteSlider).xdb').getroot()
    for axis in ('X', 'Y'):
        assert slider.findtext('Placement/' + axis + '/Align') == 'WIDGET_ALIGN_BOTH', 'internal track does not stretch on ' + axis
        assert slider.findtext('Placement/' + axis + '/Pos') == slider.findtext('Placement/' + axis + '/HighPos') == '0'
    assert slider.find('sliderButton').get('href').split('#', 1)[0] == 'ScrollSliderButton.(WidgetButton).xdb'
    assert slider.findtext('moveArrangement') == 'WIDGETS_ARRANGEMENT_T2B'
    assert slider.findtext('reactionChanged') == 'reader_scroll_changed'
    thumb = ET.parse(addon / 'ScrollSliderButton.(WidgetButton).xdb').getroot()
    assert thumb.findtext('Placement/X/Align') == 'WIDGET_ALIGN_BOTH', 'thumb width does not scale with track'
    assert thumb.findtext('Placement/Y/Align') == 'WIDGET_ALIGN_LOW', 'native vertical thumb has unsupported centering'
    print('PASS: scrollbar templates only referenced by native owners, stretch anchors and silent initial visibility')


def verify_theme_resources(addon):
    verify_scroll_resources(addon)
    files = {path.name for path in addon.iterdir() if path.is_file()}
    distribution = (HERE / 'Distribution.cs').read_text(encoding='utf-8-sig')
    runtime_limit = re.findall(r'public const int MaximumAddonFiles\s*=\s*(\d+)\s*;', distribution)
    assert runtime_limit == [str(MAXIMUM_ADDON_FILES)], 'package and runtime resource-count bounds differ'
    assert 8 <= len(files) <= MAXIMUM_ADDON_FILES, 'generated resources exceed embedded bounds'
    assert all((addon / name).stat().st_size <= 262144 for name in files), 'individual resource exceeds embedded bound'
    assert sum((addon / name).stat().st_size for name in files) <= 2097152, 'total resources exceed embedded bound'
    form = ET.parse(addon / 'MainForm.(WidgetForm).xdb').getroot()
    child_refs = [node.get('href') for node in form.findall('Children/Item')]
    for name, label in (('ViewAll', '综合'), ('ViewPlayers', '玩家'),
                        ('ViewSystem', '系统'), ('ViewNpc', 'NPC'),
                        ('ViewCombat', '战斗'), ('Routine', '综合显示日常'),
                        ('ReaderPeer', '查看此人消息')):
        resource = name + '.(WidgetButton).xdb'
        assert child_refs.count(resource) == 1, 'reading filter missing or duplicated: ' + name
        button = ET.parse(addon / resource).getroot()
        assert button.findtext('Name') == name, 'reading filter identity changed: ' + name
        assert (addon / (name + '.txt')).read_text(encoding='utf-16').strip() == label, 'reading filter label changed: ' + name
        assert button.findtext('Visible') == 'false', 'reading filter must wait for runtime layout: ' + name
    print('PASS: five native reading filters, one comprehensive routine switch and the person-message filter embedded exactly once')
    for global_alpha in ('Alpha', 'Opacity', 'Transparency', 'Color'):
        assert form.find(global_alpha) is None, 'global transparency would also fade text: ' + global_alpha
    removed = ('DensitySpacious', 'DensityCompact', 'DensityLabel', 'ChannelLabel',
               'ChannelPage', 'ChannelPrev', 'ChannelNext', 'Width', 'Combat',
               'ReaderAll') + tuple('Channel' + str(i) for i in range(1, 7))
    for name in removed:
        assert not any(ref.startswith(name + '.(') for ref in child_refs), 'removed setting is still reachable: ' + name
        assert not any(path.name.startswith(name + '.(') for path in addon.iterdir()), 'removed setting resource remains: ' + name
        assert not (addon / (name + '.txt')).exists(), 'removed setting caption resource remains: ' + name
    selector = ET.parse(addon / 'ThemeSelect.(WidgetButton).xdb').getroot()
    assert child_refs.count('ThemeSelect.(WidgetButton).xdb') == 1, 'single theme dropdown selector missing'
    assert selector.findtext('Visible') == 'false' and selector.findtext('Priority') == '300'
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
    assert handle.find('BackLayer') is None, 'resize input target still overlays the active theme with native artwork'
    assert grip.findtext('TransparentInput') == 'true', 'resize decoration intercepts drag input'
    assert int(grip.findtext('Priority')) > int(handle.findtext('Priority')), 'resize decoration is hidden by its background'
    for axis in ('X', 'Y'):
        assert grip.findtext('Placement/' + axis + '/Pos') == handle.findtext('Placement/' + axis + '/Pos')
        assert grip.findtext('Placement/' + axis + '/Size') == handle.findtext('Placement/' + axis + '/Size')
    drag = ET.parse(addon / 'DragHandle.(WidgetPanel).xdb').getroot()
    assert drag.findtext('TransparentInput') == 'false' and drag.findtext('PickChildrenOnly') == 'false', 'title movement target was removed'
    print('PASS: 24px resize input target, independent theme decoration and transparent grip, independent title drag input')
    themes = {
        'Warm': ('0x88392D23', '0xC0FFD18A', '0xC848362A', '0xD0241E19'),
        'Ice': ('0x881C2B3D', '0xC088C7FF', '0xC8273B50', '0xD0131E2C'),
        'Forest': ('0x8817352C', '0xD070D5A4', '0xC823483B', '0xD010261F'),
        'Violet': ('0x8830243D', '0xD0C7A1F2', '0xC841304F', '0xD021192C'),
        'Wine': ('0x882A1D24', '0xD0A97187', '0xC83D2832', '0xD021171D'),
        'Graphite': ('0xE61A2430', '0xFF6FAFD8', '0xFF30465A', '0xF015202B'),
    }
    verify_game_tiled_layouts(addon)
    surface_colors, border_colors = [], []
    for theme in ('',) + tuple(themes):
        resource = theme + 'ThemeMenuPanel.(WidgetPanel).xdb'
        assert child_refs.count(resource) == 1, 'theme dropdown backdrop missing or duplicated: ' + resource
        menu = ET.parse(addon / resource).getroot()
        assert menu.findtext('Visible') == 'false', 'theme dropdown is open by default'
        assert menu.findtext('Priority') == '400', 'dropdown backdrop does not cover settings controls'
        assert menu.findtext('TransparentInput') == menu.findtext('PickChildrenOnly') == 'false', 'dropdown clicks leak to controls underneath'
        menu_surface = (theme + 'MenuSurface' if theme else 'ThemeMenuSurface') + '.(WidgetLayerTiledTexture).xdb'
        assert menu.find('BackLayer').get('href') == menu_surface
        menu_layer = ET.parse(addon / menu_surface).getroot()
        assert menu_layer.findtext('Color').startswith('0xEE'), 'dropdown should have a local readable surface'
        resource = theme + 'ResizePanel.(WidgetPanel).xdb'
        assert child_refs.count(resource) == 1, 'themed resize panel missing or duplicated: ' + resource
        panel = ET.parse(addon / resource).getroot()
        assert panel.findtext('Name') == theme + 'ResizePanel'
        assert panel.findtext('Visible') == ('false' if theme else 'true'), 'resize theme default is not selection-safe'
        assert panel.findtext('TransparentInput') == panel.findtext('PickChildrenOnly') == 'true', 'resize decoration intercepts dragging'
        assert 250 < int(panel.findtext('Priority')) < int(handle.findtext('Priority')), 'resize decoration obscures input or is obscured by controls'
        for axis in ('X', 'Y'):
            assert panel.findtext('Placement/' + axis + '/Pos') == handle.findtext('Placement/' + axis + '/Pos')
            assert panel.findtext('Placement/' + axis + '/Size') == handle.findtext('Placement/' + axis + '/Size')
        expected = theme + 'CardSurface.(WidgetLayerTiledTexture).xdb' if theme else 'SettingsButtonNormal.(WidgetLayerTiledTexture).xdb'
        assert panel.find('BackLayer').get('href') == expected, 'resize corner retains a different theme'
        if theme:
            assert panel.find('FrontLayer').get('href') == theme + 'Background.(WidgetLayerTiledTexture).xdb'
        else:
            assert panel.find('FrontLayer') is None
        for suffix, reader in (('ReaderPanel', True), ('SettingsPanel', False), ('ComposePanel', False)):
            resource = theme + suffix + '.(WidgetPanel).xdb'
            assert child_refs.count(resource) == 1, 'theme panel missing or duplicated in form: ' + resource
            panel = ET.parse(addon / resource).getroot()
            assert panel.findtext('Name') == theme + suffix
            assert panel.findtext('Visible') == ('true' if not theme and reader else 'false'), 'theme visibility is not selection-safe'
            assert panel.findtext('TransparentInput') == ('true' if reader else 'false')
            assert panel.findtext('PickChildrenOnly') == ('true' if reader else 'false')
            assert panel.findtext('Priority') == ('10' if reader else '100')
            if suffix == 'SettingsPanel':
                assert panel.findtext('Placement/Y/Size') == '218', 'removed settings left an oversized card'
            if theme:
                assert panel.find('BackLayer').get('href') == theme + ('Surface' if reader else 'CardSurface') + '.(WidgetLayerTiledTexture).xdb'
                assert panel.find('FrontLayer').get('href') == theme + 'Background.(WidgetLayerTiledTexture).xdb'
            else:
                assert panel.find('BackLayer').get('href') == 'SettingsBackground.(WidgetLayerTiledTexture).xdb'
                assert panel.find('FrontLayer') is None
        button_name = 'Theme' + (theme or 'Native')
        button_resource = button_name + '.(WidgetButton).xdb'
        assert child_refs.count(button_resource) == 1, 'theme choice missing or duplicated: ' + button_name
        button = ET.parse(addon / button_resource).getroot()
        assert button.findtext('Name') == button_name
        assert button.findtext('Visible') == 'false', 'theme choice leaked out of settings'
        assert button.findtext('Priority') == '410', 'theme option is covered by the dropdown backdrop'
        assert button.find('Variants/Item/TextFileRef').get('href') == button_name + '.txt'
        assert (addon / (button_name + '.txt')).read_text(encoding='utf-16').strip(), 'theme choice has no label'
        if not theme:
            continue
        surface = ET.parse(addon / (theme + 'Surface.(WidgetLayerTiledTexture).xdb')).getroot()
        assert surface.tag == 'WidgetLayerTiledTexture'
        assert surface.find('textureItem').get('href') == 'ModernFill.(UISingleTexture).xdb'
        assert [surface.findtext('Layout/' + key) for key in ('LeftX', 'MiddleX', 'RightX', 'TopY', 'MiddleY', 'BottomY')] == ['8', '64', '8', '8', '64', '8'], 'solid surface hides the rounded frame corners'
        surface_color = surface.findtext('Color')
        surface_colors.append(surface_color)
        assert int(surface_color[2:4], 16) < 255, 'theme reader surface became fully opaque: ' + theme
        assert surface.findtext('BlendEffect') == 'BLEND_EFFECT_ALPHABLND', 'reader alpha is not blended: ' + theme
        border = ET.parse(addon / (theme + 'Background.(WidgetLayerTiledTexture).xdb')).getroot()
        border_color = border.findtext('Color')
        border_colors.append(border_color)
        assert (surface_color, border_color) == themes[theme][:2], 'theme colors differ from the published palette: ' + theme
        assert border.find('textureItem').get('href') == 'ModernFrame.(UISingleTexture).xdb'
        assert [border.findtext('Layout/' + key) for key in ('LeftX', 'MiddleX', 'RightX', 'TopY', 'MiddleY', 'BottomY')] == ['8', '64', '8', '8', '64', '8'], 'modern frame is not a thin scalable border'
    assert len(set(surface_colors)) == len(themes), 'themes share the same background tint'
    assert len(set(border_colors)) == len(themes), 'themes share the same frame tint'
    for theme in ('',) + tuple(themes):
        resource = theme + 'ComposeInputPanel.(WidgetPanel).xdb'
        assert child_refs.count(resource) == 1, 'input backdrop missing or duplicated: ' + resource
        panel = ET.parse(addon / resource).getroot()
        assert panel.findtext('Priority') == '210' and panel.findtext('TransparentInput') == 'true', 'input backdrop intercepts typing'
        expected = theme + 'InputSurface.(WidgetLayerTiledTexture).xdb' if theme else 'ComposeInputBackground.(WidgetLayerSimpleTexture).xdb'
        assert panel.find('BackLayer').get('href') == expected
        if theme:
            assert panel.find('FrontLayer').get('href') == theme + 'Background.(WidgetLayerTiledTexture).xdb'
            card = ET.parse(addon / (theme + 'CardSurface.(WidgetLayerTiledTexture).xdb')).getroot()
            entry = ET.parse(addon / expected).getroot()
            assert (card.findtext('Color'), entry.findtext('Color')) == themes[theme][2:], 'card/input colors differ from the reading-safe palette'
            assert card.findtext('Color') != entry.findtext('Color'), 'input no longer stands out from its card'
            for layer in (card, entry):
                assert layer.tag == 'WidgetLayerTiledTexture' and layer.find('textureItem').get('href') == 'ModernFill.(UISingleTexture).xdb', 'card/input fills hide rounded corners'
                assert [layer.findtext('Layout/' + key) for key in ('LeftX', 'MiddleX', 'RightX', 'TopY', 'MiddleY', 'BottomY')] == ['8', '64', '8', '8', '64', '8']
    edit = ET.parse(addon / 'ComposeInput.(WidgetEditLine).xdb').getroot()
    assert edit.find('BackLayer').get('href') == 'ComposeCursorHidden.(WidgetLayerSimpleTexture).xdb', 'input widget hides themed backdrop'
    hidden = ET.parse(addon / edit.find('BackLayer').get('href')).getroot()
    assert hidden.findtext('Color').startswith('0x00'), 'input widget background is not transparent'
    for name in build_package.BUTTONS:
        button = ET.parse(addon / (name + '.(WidgetButton).xdb')).getroot()
        variants = button.findall('Variants/Item')
        assert len(variants) == 7, 'button does not support all seven themes: ' + name
        states = ('StateNormal/LayerMain', 'StatePushed/LayerMain', 'LayerHighlight')
        for index, variant in enumerate(variants):
            for state in states:
                layer = variant.find(state)
                assert layer is not None and (addon / layer.get('href')).is_file(), 'button theme state missing: ' + name
                if index:
                    assert layer.get('href') != variants[0].find(state).get('href'), 'button retains native skin in themed variant: ' + name
        for state in states:
            assert len({variant.find(state).get('href') for variant in variants}) == 7, 'button themes share a state layer: ' + name
    # Exercise actual rendered tint contrast in every modern button state.
    # The white fill texture preserves the palette instead of darkening it.
    def luminance(value):
        rgb = [int(value[i:i + 2], 16) / 255 for i in (4, 6, 8)]
        linear = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in rgb]
        return sum(x * weight for x, weight in zip(linear, (.2126, .7152, .0722)))
    modern_format = (addon / 'ModernButtonFormat.txt').read_text(encoding='utf-16')
    foreground = re.search(r"color='(0x[0-9A-Fa-f]{8})'", modern_format)
    assert foreground, 'modern button foreground color is missing'
    foreground_luminance = luminance(foreground.group(1))
    for theme in themes:
        colors = []
        for state in ('Normal', 'Pressed', 'Highlighted'):
            layer = ET.parse(addon / (theme + 'Button' + state + '.(WidgetLayerTiledTexture).xdb')).getroot()
            assert layer.find('textureItem').get('href') == 'ModernFill.(UISingleTexture).xdb'
            color = layer.findtext('Color')
            assert color.startswith('0xFF'), 'modern button is translucent in a bright game scene'
            colors.append(color)
            background_luminance = luminance(color)
            contrast = (max(background_luminance, foreground_luminance) + .05) / (min(background_luminance, foreground_luminance) + .05)
            assert contrast >= 4.5, 'modern button text is difficult to read: ' + theme + state
        assert len(set(colors)) == 3, 'modern button hover/press states are indistinguishable'
    # Verify a complete opaque-white 32px DXT5 tile, not an arbitrary blob.
    fill = ET.parse(addon / 'ThemeFill.(UITexture).xdb').getroot()
    compressed = (addon / 'ThemeFill.(UITexture).bin').read_bytes()
    assert fill.findtext('type') == 'DXT5' and fill.findtext('width') == fill.findtext('height') == '32'
    assert int(fill.findtext('binaryFileSize')) == len(compressed)
    decoded = zlib.decompress(compressed)
    assert struct.unpack('<II', decoded[:8]) == (0, 1024)
    assert decoded[8:] == bytes.fromhex('FFFF000000000000FFFFFFFF00000000') * 64
    assert theme_art.validate_modern_art(addon), 'modern rounded texture validation failed'
    print('PASS: seven themes with translucent reading surfaces, compact settings, floating dropdown with seven choices, no density/channel/width controls, themed cards/buttons and valid bounded resources')


def main():
    release = build_package.PACKAGE / build_package.EXE_NAME
    assert release.name == 'LB_Allods_ChatBridge-v' + build_package.VERSION + '.exe', 'release EXE filename must include its version'
    with zipfile.ZipFile(build_package.SHARE) as archive:
        assert archive.namelist() == [build_package.EXE_NAME], 'share archive must contain exactly one versioned EXE, without duplicate or extra entries'
        assert archive.read(build_package.EXE_NAME) == release.read_bytes(), 'ZIP executable differs from release'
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
        assert {path.name for path in installed.iterdir() if path.is_file()} == set(expected), 'standalone install resource set differs from clean templates'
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
