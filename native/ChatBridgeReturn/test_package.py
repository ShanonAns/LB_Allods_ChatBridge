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
MAXIMUM_ADDON_FILES = 640
MAXIMUM_ADDON_RESOURCE_BYTES = 393216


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
    for index in range(1, 33):
        for prefix, kind in (('Line', 'WidgetTextView'), ('ReaderRow', 'WidgetButton'), ('MessageRule', 'WidgetPanel')):
            name = f'{prefix}{index}'
            resource = f'{name}.({kind}).xdb'
            assert refs.count(resource) == 1, 'reading row missing or duplicated: ' + name
            widget = ET.parse(addon / resource).getroot()
            assert widget.findtext('Name') == name, 'reading row resource has the wrong name: ' + name
    assert refs.count('ScrollBar.(WidgetDiscreteScrollBar).xdb') == 1, 'native scrollbar missing or duplicated'
    for name in ('ScrollTop', 'ScrollBottom'):
        resource = name + '.(WidgetButton).xdb'
        assert refs.count(resource) == 1, 'endpoint scroll arrow missing or duplicated: ' + name
        arrow = ET.parse(addon / resource).getroot()
        assert arrow.findtext('Name') == name and arrow.findtext('Visible') == 'false', 'endpoint arrow must await overflow layout: ' + name
    unread_resource = 'ReaderUnread.(WidgetButton).xdb'
    assert refs.count(unread_resource) == 1, 'clickable header unread action missing or duplicated'
    unread = ET.parse(addon / unread_resource).getroot()
    assert unread.findtext('Name') == 'ReaderUnread' and unread.findtext('Visible') == 'false', 'header unread action must await runtime layout'
    assert unread.findtext('TextTag') == 'button_label', 'header unread action cannot receive its dynamic count'
    for variant in unread.findall('Variants/Item'):
        assert variant.findtext('Reaction') == 'button_click' and variant.findtext('ReactionOnUp') == 'true', 'header unread action is not clickable in every theme'
    for obsolete in ('Previous', 'Next', 'UnreadNotice'):
        assert not any(ref.startswith(obsolete + '.(') for ref in refs), 'removed paging button is still a native child: ' + obsolete
        assert not any(path.name.startswith(obsolete + '.') for path in addon.iterdir()), 'removed paging resource remains: ' + obsolete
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
    print('PASS: paired endpoint arrows, removed paging/unread-footer resources, clickable dynamic-count header shortcut, native scrollbar ownership/stretch anchors and silent initial visibility')


def verify_theme_resources(addon):
    verify_scroll_resources(addon)
    files = {path.name for path in addon.iterdir() if path.is_file()}
    distribution = (HERE / 'Distribution.cs').read_text(encoding='utf-8-sig')
    runtime_limit = re.findall(r'public const int MaximumAddonFiles\s*=\s*(\d+)\s*;', distribution)
    runtime_resource_limit = re.findall(r'public const int MaximumAddonResourceBytes\s*=\s*(\d+)\s*;', distribution)
    assert runtime_limit == [str(MAXIMUM_ADDON_FILES)], 'package and runtime resource-count bounds differ'
    assert runtime_resource_limit == [str(MAXIMUM_ADDON_RESOURCE_BYTES)], 'package and runtime single-resource bounds differ'
    assert 8 <= len(files) <= MAXIMUM_ADDON_FILES, 'generated resources exceed embedded bounds'
    assert all((addon / name).stat().st_size <= MAXIMUM_ADDON_RESOURCE_BYTES for name in files), 'individual resource exceeds embedded bound'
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
               'ReaderAll', 'Previous', 'Next') + tuple('Channel' + str(i) for i in range(1, 7))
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
        'Graphite': ('0xFF1A2430', '0xD06E91B2', '0xFF212E3A', '0xFF15202B'),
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
        if theme == 'Graphite':
            assert surface_color.startswith('0xFF'), 'graphite reader lost its opaque reading surface'
        else:
            assert int(surface_color[2:4], 16) < 255, 'translucent theme reader became fully opaque: ' + theme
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
    flat_tabs = {
        'ViewAll', 'ViewPlayers', 'ViewSystem', 'ViewNpc', 'ViewCombat',
        'ReaderAllChannels', 'ReaderParty', 'ReaderGuild', 'ReaderWhisper',
        'ReaderSearch', 'ReaderTools', 'Clear', 'Compact',
    }
    assert build_package.FLAT_TABS == flat_tabs, 'flat navigation entry set changed'
    for name in build_package.BUTTONS:
        button = ET.parse(addon / (name + '.(WidgetButton).xdb')).getroot()
        variants = button.findall('Variants/Item')
        expected_count = 14 if name in flat_tabs else 7
        assert len(variants) == expected_count, 'button theme/flat variant count differs: ' + name
        skins = variants[:7]
        states = ('StateNormal/LayerMain', 'StatePushed/LayerMain', 'LayerHighlight')
        for index, variant in enumerate(skins):
            for state in states:
                layer = variant.find(state)
                assert layer is not None and (addon / layer.get('href')).is_file(), 'button theme state missing: ' + name
                if index:
                    assert layer.get('href') != skins[0].find(state).get('href'), 'button retains native skin in themed variant: ' + name
            for state in ('StateNormal', 'StatePushed'):
                format_ref = variant.find(state + '/FormatFileRef')
                expected_format = (tuple(themes)[index - 1] + 'ButtonFormat.txt') if index else ('ButtonFormat.txt' if state == 'StateNormal' else 'ButtonPressedFormat.txt')
                assert format_ref is not None and format_ref.get('href') == expected_format, 'button state uses the wrong text palette: ' + name
                assert (addon / expected_format).is_file(), 'button text palette is missing: ' + name
        for state in states:
            assert len({variant.find(state).get('href') for variant in skins}) == 7, 'button themes share a state layer: ' + name
        for variant in variants:
            assert variant.find('TextFileRef').get('href') == name + '.txt', 'button variant lost its caption: ' + name
            assert variant.findtext('ReactionOnUp') == 'true' and variant.findtext('Reaction') == 'button_click', 'button variant lost its click reaction: ' + name
        for variant in variants[7:]:
            assert variant.find('LayerHighlight') is None, 'flat tab retained a hover skin: ' + name
            for state in ('StateNormal', 'StatePushed'):
                assert variant.find(state + '/LayerMain') is None, 'flat tab retained a background skin: ' + name
                assert variant.find(state + '/FormatFileRef').get('href') == 'FlatTabFormat.txt', 'flat tab lost its readable format: ' + name
    flat_format = (addon / 'FlatTabFormat.txt').read_text(encoding='utf-16')
    assert "color='0xFFAAB9C8'" in flat_format and "fontsize='15'" in flat_format and "name='button_label'" in flat_format, 'flat navigation text format changed'
    # Check the formats actually referenced by themed variants. Graphite uses
    # pale labels over translucent buttons on opaque reader/card surfaces;
    # other palettes retain opaque buttons so a bright game scene cannot fade them.
    def luminance(value):
        rgb = [int(value[i:i + 2], 16) / 255 for i in (4, 6, 8)]
        linear = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in rgb]
        return sum(x * weight for x, weight in zip(linear, (.2126, .7152, .0722)))
    def composite(tint, surface):
        assert surface.startswith('0xFF'), 'contrast requires a known opaque backing'
        alpha = int(tint[2:4], 16) / 255
        rgb = [round(int(tint[i:i + 2], 16) * alpha + int(surface[i:i + 2], 16) * (1 - alpha)) for i in (4, 6, 8)]
        return '0xFF' + ''.join(format(channel, '02X') for channel in rgb)
    for theme in themes:
        modern_format = (addon / (theme + 'ButtonFormat.txt')).read_text(encoding='utf-16')
        foreground = re.search(r"color='(0x[0-9A-Fa-f]{8})'", modern_format)
        expected_foreground = '0xFFEAF3FA' if theme == 'Graphite' else '0xFF172A3A'
        assert foreground and foreground.group(1) == expected_foreground, 'button foreground differs from its theme palette: ' + theme
        foreground_luminance = luminance(foreground.group(1))
        colors = []
        for state in ('Normal', 'Pressed', 'Highlighted'):
            layer = ET.parse(addon / (theme + 'Button' + state + '.(WidgetLayerTiledTexture).xdb')).getroot()
            assert layer.find('textureItem').get('href') == 'ModernFill.(UISingleTexture).xdb'
            color = layer.findtext('Color')
            colors.append(color)
            if theme == 'Graphite':
                assert 0 < int(color[2:4], 16) < 255, 'graphite button lost its translucent fill'
                backgrounds = [composite(color, themes[theme][index]) for index in (0, 2)]
            else:
                assert color.startswith('0xFF'), 'modern button is translucent in a bright game scene: ' + theme
                backgrounds = [color]
            for background in backgrounds:
                background_luminance = luminance(background)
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
    print('PASS: seven themes, opaque graphite and five translucent modern reading surfaces, skinned actions and flat navigation, verified text contrast, compact settings, floating dropdown and valid bounded resources')


def verify_addon_metadata(folder, descriptor_name, internal_name, display_name, partner_name):
    """Check player-facing metadata from the actual installed EXE resources."""
    descriptor = ET.parse(folder / descriptor_name).getroot()
    assert descriptor.findtext('Name') == internal_name, 'localized label changed the transport identity'
    info = descriptor.find('userAddonInfo')
    assert info is not None and info.findtext('version') == build_package.VERSION, 'addon metadata version mismatch'
    values = {}
    for field in ('name', 'description'):
        raw = (folder / info.find(field).get('href')).read_bytes()
        assert raw.startswith((b'\xff\xfe', b'\xfe\xff')), 'localized addon metadata is not UTF-16'
        values[field] = raw.decode('utf-16')
    assert values['name'] == display_name + ' ' + build_package.VERSION, 'localized display name lacks the current version'
    expected_hint = '版本：' + build_package.VERSION + '。需同时开启“' + partner_name + '”。'
    assert values['description'].startswith(expected_hint), 'paired activation/version hint is missing from the introduction'
    assert all('LB_Allods_' not in value and 'translation data feed' not in value for value in values.values()), 'internal English labels leaked into the player introduction'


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
        feed_map = {'FeedAddonDesc.(UIAddon).xdb': 'AddonDesc.(UIAddon).xdb', 'FeedInitial.lua': 'Initial.lua',
                    'Feed.lua': 'Feed.lua', 'FeedAddonName.txt': 'FeedAddonName.txt', 'FeedAddonDescription.txt': 'FeedAddonDescription.txt'}
        expected = {path.name: path.read_bytes() for path in clean.iterdir() if path.is_file() and path.name not in feed_map}
        assert {path.name for path in installed.iterdir() if path.is_file()} == set(expected), 'standalone display resource set differs from clean templates'
        for name, content in expected.items():
            assert (installed / name).read_bytes() == content, 'embedded display resource differs: ' + name
        feed = installed.parent / 'LB_Allods_ChatBridgeFeed'
        expected_feed = {destination: (clean / source).read_bytes() for source, destination in feed_map.items()}
        expected_feed['cbreturn-owned.txt'] = ('LB_Allods_ChatBridgeFeed ' + build_package.VERSION + ' official formless data feed; no native module.\n').encode('ascii')
        assert {path.name for path in feed.iterdir() if path.is_file()} == set(expected_feed), 'standalone feed destination map differs'
        for name, content in expected_feed.items():
            assert (feed / name).read_bytes() == content, 'embedded feed resource differs: ' + name
        verify_addon_metadata(installed, 'AddonDesc.(UIAddon).xdb', 'LB_Allods_ChatBridge',
                              '巫师之怒聊天翻译', '巫师之怒翻译同步')
        verify_addon_metadata(feed, 'AddonDesc.(UIAddon).xdb', 'LB_Allods_ChatBridgeFeed',
                              '巫师之怒翻译同步', '巫师之怒聊天翻译')
        print('PASS: installed addon names/descriptions are Chinese, versioned and explicitly require each other; transport identities stay stable')
        feed_descriptor = ET.parse(feed / 'AddonDesc.(UIAddon).xdb').getroot()
        assert feed_descriptor.find('Form') is None, 'refresh data addon has a native window'
        assert [node.get('href') for node in feed_descriptor.findall('ScriptFileRefs/Item')] == ['Initial.lua', 'Feed.lua'], 'feed script load order is wrong'
        for path in feed.glob('*.xdb'):
            for node in ET.parse(path).iter():
                ref = node.get('href')
                if ref and not ref.startswith('/'):
                    assert (feed / ref.split('#', 1)[0]).is_file(), 'missing installed feed resource: ' + ref
        assert not (player / 'Addon').exists(), 'sidecar unexpectedly required or created'
        assert sorted(path.name for path in player.iterdir()) == ['Renamed Player Copy.exe'], 'program wrote beside EXE'
        synthetic = b'Global("CBReturnData",{revision="retained",capture=false,auto=false,rows={}})\n'
        (installed / 'Initial.lua').write_bytes(synthetic)
        (installed / 'Bridge.lua').write_bytes(b'-- older fixture template\n')
        subprocess.run([str(exe), '--install-only', str(game)], check=True, timeout=30)
        assert (installed / 'Initial.lua').read_bytes() == synthetic, 'upgrade overwrote saved data'
        assert (feed / 'Initial.lua').read_bytes() == synthetic, 'upgrade feed did not receive the retained snapshot'
        assert (installed / 'Bridge.lua').read_bytes() == expected['Bridge.lua']
        assert any((path / 'Bridge.lua').read_bytes() == b'-- older fixture template\n' for path in installed.parent.glob('.LB_Allods_ChatBridge-update-*'))
        assert all(not (path / 'AddonDesc.(UIAddon).xdb').exists() for path in installed.parent.glob('.LB_Allods_ChatBridge-update-*')), 'upgrade snapshots remain loadable addons'
        assert (other / 'sentinel.txt').read_text(encoding='ascii') == 'untouched'
        assert all(not (path / 'AddonDesc.(UIAddon).xdb').exists() for path in installed.parent.glob('.LB_Allods_ChatBridgeFeed-update-*')), 'feed snapshots remain loadable addons'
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
        assert not (addons / 'LB_Allods_ChatBridgeFeed').exists(), 'uninstall retained its active data module'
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
        assert not (addons / 'LB_Allods_ChatBridgeFeed').exists(), 'failed migration left an active feed addon'
        assert {p.relative_to(legacy).as_posix(): p.read_bytes() for p in legacy.rglob('*') if p.is_file()} == before
        assert (addons / 'ChatBridgeReturn.install.json').read_bytes() == b'{"backup":null}'
        assert all(not (path / 'AddonDesc.(UIAddon).xdb').exists() for path in addons.glob('.LB_Allods_ChatBridge-failed-*'))
    print('PASS: failed migration restores legacy bytes and descriptors, keeps the old record, and leaves no active duplicate')
    with tempfile.TemporaryDirectory(prefix='lb-feed-ownership-') as temporary:
        game = Path(temporary) / 'game'
        (game / 'bin').mkdir(parents=True)
        (game / 'bin/AOgame.exe').write_bytes(b'INERT TEST FIXTURE')
        addons = game / 'data/Mods/Addons'
        feed = addons / 'LB_Allods_ChatBridgeFeed'
        feed.mkdir(parents=True)
        (feed / 'sentinel.txt').write_bytes(b'UNRELATED PLAYER ADDON')
        result = subprocess.run([str(release), '--install-only', str(game)], capture_output=True, timeout=30)
        assert result.returncode != 0, 'unowned feed directory was adopted'
        assert sorted(path.name for path in feed.iterdir()) == ['sentinel.txt'], 'unowned feed directory was modified'
        assert (feed / 'sentinel.txt').read_bytes() == b'UNRELATED PLAYER ADDON'
        assert not (addons / 'LB_Allods_ChatBridge').exists(), 'feed conflict installed a partial display addon'
        assert not (addons / 'LB_Allods_ChatBridge.install.json').exists(), 'feed conflict created an ownership record'
    print('PASS: separate formless feed installs and mirrors saved data; upgrade/removal snapshots stay disabled and unrelated feed directories are refused')
    print('SHA256: ' + hashlib.sha256(release.read_bytes()).hexdigest())


if __name__ == '__main__':
    main()
