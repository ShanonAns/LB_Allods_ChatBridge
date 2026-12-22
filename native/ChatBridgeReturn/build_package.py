"""Build a clean allowlisted return-channel package, never copying installed state."""
from pathlib import Path
from datetime import datetime
import os
import hashlib
import json
import re
import sys
import subprocess
import shutil
import uuid
import xml.etree.ElementTree as ET
import tempfile
import zipfile
import struct
import zlib
import theme_art
from lua51_preflight import compile_lua51

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
VERSION = '1.6.3'
EXE_NAME = 'LB_Allods_ChatBridge-v' + VERSION + '.exe'
PACKAGE = ROOT / ('build/LB_Allods_ChatBridge-v' + VERSION)
ADDON = HERE / 'Addon'
SHARE = ROOT / ('build/LB_Allods_ChatBridge-v' + VERSION + '.zip')
RESOURCE_PREFIX = 'ChatBridgeReturn.Addon.'
BUILD_MANIFEST = PACKAGE / 'build-manifest.json'
SOURCE_NAMES = ('Program.cs', 'Companion.cs', 'AppLifetime.cs', 'Transport.cs',
                'Distribution.cs', 'GameDiscovery.cs', 'UiTheme.cs',
                'DeepSeekSettings.cs', 'TranslationServices.cs', 'TranslationCache.cs',
                'GameGlossary.cs', 'RuntimeDiagnostics.cs', 'ChatObjects.cs', 'ChatObjectTests.cs', 'ReadingTools.cs')
BUTTONS = {
    'ComposeContext': '公共草稿', 'ReaderConversations': '私聊会话',
    'ReaderReply': '回复草稿', 'ReaderPublicDraft': '公共草稿',
    'ReaderConversationsPrev': '上一页', 'ReaderConversationsNext': '下一页',
    **{'ReaderConversation' + str(i): '会话' for i in range(1, 7)},
    'Compact': '缩小/展开', 'Compose': '中文发言', 'ComposeRu': '俄语', 'ComposeEn': '英语',
    'ComposeTranslate': '翻译并填入', 'ComposeCancel': '取消等待',
    'Settings': '设置', 'Clear': '清屏', 'FontDown': '-', 'FontUp': '+', 'ProviderNext': '切换翻译服务',
    'ShowInput': '显示输入框', 'Original': '译文＋原文', 'Nickname': '显示昵称', 'Timestamp': '显示时间', 'Channel': '显示频道',
    'ThemeSelect': '原版主题  v',
    'SkinSelect': '皮肤: 星界曜石',
    'ThemeNative': '原版主题', 'ThemeWarm': '暖金主题', 'ThemeIce': '冰蓝主题',
    'ThemeForest': '森林绿', 'ThemeViolet': '紫罗兰', 'ThemeWine': '暮色酒红', 'ThemeGraphite': '石墨灰',
    'Restore': '恢复默认', 'Refresh': '刷新译文',
    'ScrollTop': '跳到顶部', 'ScrollBottom': '跳到底部',
    'ViewAll': '综合', 'ViewPlayers': '玩家', 'ViewSystem': '系统',
    'ViewNpc': 'NPC', 'ViewCombat': '战斗', 'Routine': '综合显示日常',
    'ReaderUnread': '新消息：0', 'ReaderAllChannels': '全部频道', 'ReaderWhisper': '私聊', 'ReaderChannels': '自定义',
    'ReaderSearch': '搜索', 'ReaderTools': '更多', 'ReaderApply': '应用', 'ReaderClose': '关闭',
    'ReaderStatus': '连接详情', 'ReaderHelp': '帮助', 'ReaderReset': '退出筛选', 'ReaderDraft': '查看译文',
    'ReaderCopyOriginal': '复制原文', 'ReaderCopyTranslation': '复制译文', 'ReaderCopyBoth': '复制全部',
    'ReaderOriginal': '展开原文', 'ReaderCopyName': '复制名字', 'ReaderPeer': '查看此人消息', 'ReaderFriend': '加好友',
    'ReaderIgnore': '屏蔽', 'ReaderInvite': '邀请组队',
    'ReaderParty': '队伍', 'ReaderGuild': '公会', 'ReaderSession': '全部会话', 'ReaderOpacity': '背景透明度', 'ReaderLock': '锁定窗口',
    **{'ReaderRow' + str(i): '...' for i in range(1, 33)},
}
FLAT_TABS = {
    'ViewAll', 'ViewPlayers', 'ViewSystem', 'ViewNpc', 'ViewCombat',
    'ReaderAllChannels', 'ReaderParty', 'ReaderGuild', 'ReaderWhisper',
    'ReaderSearch', 'ReaderTools', 'Clear', 'Compact',
}
THEMES = (
    ('Warm', '0x88392D23', '0xC0FFD18A', '0xC848362A', '0xD0241E19'),
    ('Ice', '0x881C2B3D', '0xC088C7FF', '0xC8273B50', '0xD0131E2C'),
    ('Forest', '0x8817352C', '0xD070D5A4', '0xC823483B', '0xD010261F'),
    ('Violet', '0x8830243D', '0xD0C7A1F2', '0xC841304F', '0xD021192C'),
    ('Wine', '0x882A1D24', '0xD0A97187', '0xC83D2832', '0xD021171D'),
    ('Graphite', '0xFF1A2430', '0xD06E91B2', '0xFF212E3A', '0xFF15202B'),
)
BUTTON_COLORS = {
    'Warm': ('0xFFEAC18A', '0xFFC89D67', '0xFFF3D4A6'),
    'Ice': ('0xFFA6CCE9', '0xFF85ABC9', '0xFFC1DEF4'),
    'Forest': ('0xFFA4D9BD', '0xFF83B99B', '0xFFC1E8D2'),
    'Violet': ('0xFFCDB2E4', '0xFFAD91C4', '0xFFDFC8F0'),
    'Wine': ('0xFFDEADBF', '0xFFC18FA3', '0xFFEAC4D2'),
    'Graphite': ('0x7A344B60', '0xB8425E78', '0x913B5269'),
}
BACKUP = HERE / 'backups' / ('build-' + datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6])


def build_dependencies():
    """Only actual public build inputs, never installed addon/player state."""
    paths = [HERE / name for name in SOURCE_NAMES]
    paths += [HERE / name for name in ('BuildArtwork.cs', 'Bridge.lua',
                                      'ChatCapture.lua', 'ChatConversations.lua', 'DataFeed.lua', 'NativeChatColors.json', 'build_package.py', 'theme_art.py',
                                      'lua51_preflight.py')]
    paths.append(ROOT / 'wizard_ru2.png')
    paths += sorted((HERE / 'GameArt').glob('*.bin'))
    paths += sorted((HERE / 'GameArt').glob('*.xdb'))
    return paths


def build_artifacts():
    return [PACKAGE / EXE_NAME,
            HERE / 'ChatBridgeReturn.TestHost.exe', SHARE]


def fingerprints(paths, root):
    """Relative names, sizes and SHA256 only; no text or local absolute paths."""
    root = Path(root).resolve()
    result = {}
    for path in paths:
        path = Path(path)
        name = path.resolve().relative_to(root).as_posix()
        content = path.read_bytes()
        result[name] = {'bytes': len(content), 'sha256': hashlib.sha256(content).hexdigest()}
    return dict(sorted(result.items()))


def build_manifest_state(dependencies, artifacts, root, version):
    return {'schema': 1, 'version': version,
            'inputs': fingerprints(dependencies, root),
            'outputs': fingerprints(artifacts, root)}


def verify_build_manifest(manifest=None, dependencies=None, artifacts=None,
                          root=None, version=None):
    """Fail closed when a source or either executable differs from a good build."""
    manifest = Path(manifest if manifest is not None else BUILD_MANIFEST)
    dependencies = build_dependencies() if dependencies is None else dependencies
    artifacts = build_artifacts() if artifacts is None else artifacts
    root = ROOT if root is None else root
    version = VERSION if version is None else version
    try:
        if manifest.stat().st_size > 1048576:
            raise ValueError('oversized manifest')
        saved = json.loads(manifest.read_text(encoding='utf-8'))
        current = build_manifest_state(dependencies, artifacts, root, version)
        if saved != current:
            raise ValueError('source/artifact fingerprint mismatch')
    except (OSError, ValueError, TypeError) as error:
        raise RuntimeError('Build is missing or stale; run run_tests.py without --no-build. '
                           '(' + type(error).__name__ + ')') from error
    return current


def record_successful_build(input_snapshot):
    """A changed input during compilation must not receive a success manifest."""
    current = build_manifest_state(build_dependencies(), build_artifacts(), ROOT, VERSION)
    if current['inputs'] != input_snapshot:
        raise RuntimeError('Build inputs changed during compilation; rebuild before testing.')
    atomic_write(BUILD_MANIFEST, json.dumps(current, ensure_ascii=True, sort_keys=True,
                                          indent=2) + '\n')


def compiler():
    """Find the .NET Framework C# compiler without assuming one install path."""
    configured = os.environ.get('CSC')
    candidates = [Path(configured)] if configured else []
    located = shutil.which('csc.exe') or shutil.which('csc')
    if located:
        candidates.append(Path(located))
    candidates.extend((
        Path('C:/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe'),
        Path('C:/Windows/Microsoft.NET/Framework/v4.0.30319/csc.exe'),
    ))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError('C# compiler not found; install .NET Framework developer tools or set CSC to csc.exe.')


def atomic_bytes(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        backup = BACKUP / path.parent.name / path.name
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, backup)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.new')
    temporary.write_bytes(content)
    temporary.replace(path)


def atomic_write(path, content, encoding='utf-8'):
    atomic_bytes(path, content.encode(encoding))


def native_chat_colors():
    """Audited native filter defaults; never load player configuration at build time."""
    catalog = json.loads((HERE / 'NativeChatColors.json').read_text(encoding='utf-8'))
    colors = catalog.get('colors')
    allowed = {'LogColorBlack', 'LogColorBlue', 'LogColorBrown', 'LogColorCian',
               'LogColorCyan', 'LogColorGold', 'LogColorGreen', 'LogColorLightGreen',
               'LogColorLightRed', 'LogColorMagenta', 'LogColorOrange', 'LogColorPink',
               'LogColorRed', 'LogColorSlateBlue', 'LogColorViolet', 'LogColorWhite',
               'LogColorYellow'}
    if catalog.get('schema') != 1 or not isinstance(colors, dict) or len(colors) != 116:
        raise RuntimeError('Native chat color catalog must contain the 116 audited filter keys.')
    for key, value in colors.items():
        if not re.fullmatch(r'(?:players|npc|system|combat|astral)_[a-z0-9_]{1,72}', key) or value not in allowed:
            raise RuntimeError('Invalid native chat filter/color in public catalog.')
    return colors


def generate_addon(destination):
    """Generate only public addon resources; safe to call in isolated tests."""
    destination = Path(destination)
    def write(name, text, encoding='utf-8'):
        atomic_write(destination / name, text, encoding)
    write('AddonDesc.(UIAddon).xdb', '''<?xml version="1.0" encoding="UTF-8"?>
<UIAddon><Name>LB_Allods_ChatBridge</Name><AutoStart>true</AutoStart>
<userAddonInfo><name href="AddonName.txt"/><description href="AddonDescription.txt"/><author>LB</author><version>''' + VERSION + '''</version><apiVersion>18000000</apiVersion><useCommonScripts>true</useCommonScripts></userAddonInfo>
<ScriptFileRefs><Item href="Initial.lua"/><Item href="ChatConversations.lua"/><Item href="ChatCapture.lua"/><Item href="Bridge.lua"/></ScriptFileRefs><Form href="MainForm.(WidgetForm).xdb"/></UIAddon>''')
    write('AddonName.txt', '巫师之怒聊天翻译 ' + VERSION, 'utf-16')
    write('AddonDescription.txt', '版本：' + VERSION + '。需同时开启“巫师之怒翻译同步”。提供聊天窗口、底部中文输入、逐条原文、紧凑阅读与物品展示；请保持电脑端翻译助手运行，并开启用户插件日志。Alt＋鼠标拖动标题移动，拖动右下角调整大小；发言需手动发送。', 'utf-16')
    write('cbreturn-owned.txt', 'LB_Allods_ChatBridge ' + VERSION + ' official Lua file bridge; no native module.\n')
    initial = 'Global("CBReturnData",{revision="empty",capture=false,auto=false,provider="mymemory",refreshSeconds=3,settingsRevision=0,channelRevision=0,observedChannels={},hiddenChannels={},rows={}})\n'
    write('Initial.lua', initial)
    # Flat embedded resources are mapped by the installer to a separate addon
    # directory. Only this formless feed is reloaded during normal polling.
    write('FeedInitial.lua', initial)
    write('Feed.lua', (HERE / 'DataFeed.lua').read_text(encoding='ascii'), 'ascii')
    write('FeedAddonName.txt', '巫师之怒翻译同步 ' + VERSION, 'utf-16')
    write('FeedAddonDescription.txt', '版本：' + VERSION + '。需同时开启“巫师之怒聊天翻译”。负责同步译文与助手状态，无独立窗口；两个模块须为同一版本，请勿单独关闭。', 'utf-16')
    write('FeedAddonDesc.(UIAddon).xdb', '''<?xml version="1.0" encoding="UTF-8"?>
<UIAddon><Name>LB_Allods_ChatBridgeFeed</Name><AutoStart>true</AutoStart>
<userAddonInfo><name href="FeedAddonName.txt"/><description href="FeedAddonDescription.txt"/><author>LB</author><version>''' + VERSION + '''</version><apiVersion>18000000</apiVersion><useCommonScripts>true</useCommonScripts></userAddonInfo>
<ScriptFileRefs><Item href="Initial.lua"/><Item href="Feed.lua"/></ScriptFileRefs></UIAddon>''')
    bridge = (HERE / 'Bridge.lua').read_text(encoding='ascii')
    if bridge.count('__ADDON_VERSION__') != 1:
        raise RuntimeError('Display Lua must contain exactly one build-version placeholder.')
    if bridge.count('-- __NATIVE_CHAT_COLORS__') != 1:
        raise RuntimeError('Display Lua must contain exactly one native-color catalog placeholder.')
    colors = native_chat_colors()
    color_lua = '\n'.join('  ' + key + '="' + value + '",' for key, value in sorted(colors.items()))
    bridge = bridge.replace('-- __NATIVE_CHAT_COLORS__', color_lua)
    write('Bridge.lua', bridge.replace('__ADDON_VERSION__', VERSION), 'ascii')
    write('ChatCapture.lua', (HERE / 'ChatCapture.lua').read_text(encoding='ascii'), 'ascii')
    write('ChatConversations.lua', (HERE / 'ChatConversations.lua').read_text(encoding='ascii'), 'ascii')
    def themed_panels(suffix):
        return {suffix: None, **{theme[0] + suffix: theme[0] for theme in THEMES}}
    reader_panels = themed_panels('ReaderPanel')
    header_panels = themed_panels('HeaderPanel')
    filter_panels = themed_panels('FilterPanel')
    brand_panels = themed_panels('BrandPanel')
    settings_panels = themed_panels('SettingsPanel')
    compose_panels = themed_panels('ComposePanel')
    input_panels = themed_panels('ComposeInputPanel')
    resize_panels = themed_panels('ResizePanel')
    menu_panels = themed_panels('ThemeMenuPanel')
    # Designer baseline for a 700 x 390 frame. Lua anchors the whole card to
    # the actual bottom and grows the full-width explanation row when needed.
    compose_y = 196
    compose_layout = {
        'ComposeTitle': (28, compose_y + 8, 376, 26),
        'ComposeRu': (426, compose_y + 6, 116, 30),
        'ComposeEn': (550, compose_y + 6, 122, 30),
        'ComposeInput': (28, compose_y + 42, 644, 36),
        'ComposeTranslate': (28, compose_y + 88, 178, 32),
        'ComposeCancel': (214, compose_y + 88, 124, 32),
        'ComposeState': (28, compose_y + 128, 644, 20),
        'ComposeFooter': (28, compose_y + 156, 644, 20),
    }
    skin_panels = ('SkinGildedPanel', 'SkinHudPanel', 'SkinObsidianBar', 'SkinGildedBar', 'SkinRailBar', 'SkinDividerH', 'SkinDividerV', 'SkinGildedCard', 'SkinGildedComposeCard', 'SkinGildedInputCard', 'SkinHudCard', 'SkinHudComposeCard', 'SkinHudInputCard', 'SkinObsidianCard', 'SkinObsidianComposeCard')
    children = list(reader_panels) + list(header_panels) + list(filter_panels) + list(brand_panels) + list(settings_panels) + list(compose_panels) + list(input_panels) + list(resize_panels) + list(menu_panels) + list(skin_panels) + ['ActiveViewTab', 'ActiveChannelTab', 'BrandGlyph', 'BrandSubtitle', 'ItemIconTemplate', 'ItemIconMetric', 'ServiceAlert', 'ComposeTitle', 'ComposeState', 'ComposeFooter', 'ComposeInput', 'ReaderTitle', 'ReaderHint', 'ReaderInput'] + [ 'DragHandle', 'ResizeHandle', 'ResizeGrip', 'ScrollBar', 'Title', 'Status', 'Status2', 'Status3', 'Status4', 'Status5', 'Status6', 'Status7', 'Status8', 'Page', 'SettingsTitle', 'SettingsHint', 'FontLabel', 'FontValue', 'DisplayLabel', 'ThemeLabel', 'SettingsFooter'] + ['Line' + str(i) for i in range(1, 33)] + ['MessageRule' + str(i) for i in range(1, 33)] + list(BUTTONS)
    def resource(name):
        return name + ('.(WidgetDiscreteScrollBar).xdb' if name == 'ScrollBar' else '.(WidgetDiscreteSlider).xdb' if name == 'ScrollSlider' else '.(WidgetButton).xdb' if name == 'ScrollSliderButton' or name in BUTTONS else '.(WidgetPanel).xdb' if name in ('ActiveViewTab', 'ActiveChannelTab', 'DragHandle', 'ResizeHandle', 'ItemIconTemplate') or name in skin_panels or name.startswith('MessageRule') or name in reader_panels or name in header_panels or name in filter_panels or name in brand_panels or name in settings_panels or name in compose_panels or name in input_panels or name in resize_panels or name in menu_panels else '.(WidgetEditLine).xdb' if name in ('ComposeInput', 'ReaderInput') else '.(WidgetTextView).xdb')
    refs = ''.join('<Item href="' + resource(name) + '"/>' for name in children)
    write('MainForm.(WidgetForm).xdb', '''<?xml version="1.0" encoding="UTF-8"?>
<WidgetForm><Name>LB_Allods_ChatBridge</Name><Priority>1000</Priority><Children>''' + refs + '''</Children>
<Placement><X><Align>WIDGET_ALIGN_LOW</Align><Pos>20</Pos><Size>700</Size></X><Y><Align>WIDGET_ALIGN_LOW</Align><Pos>60</Pos><Size>390</Size></Y></Placement><forceWheel>true</forceWheel><reactionWheelUp>reader_wheel_up</reactionWheelUp><reactionWheelDown>reader_wheel_down</reactionWheelDown><PickChildrenOnly>true</PickChildrenOnly></WidgetForm>''')
    # Embed official game frames locally so the reader remains legible across
    # bright and busy scenes without relying on player-installed assets.
    texture_names = ['MainFrame'] + ['ButtonRegular' + state for state in ('Normal', 'Pressed', 'Highlighted')]
    for texture_name in texture_names:
        binary = texture_name + '.(UITexture).bin'
        atomic_bytes(destination / binary, (HERE / 'GameArt' / binary).read_bytes())
        for suffix in ('.(UISingleTexture).xdb', '.(UITexture).xdb'):
            name = texture_name + suffix
            texture = ET.fromstring((HERE / 'GameArt' / name).read_bytes())
            for tag in ('sourceFile', 'sourceFileCRC'):
                for node in texture.findall(tag):
                    texture.remove(node)
            write(name, ET.tostring(texture, encoding='unicode'))
    write('SettingsBackground.(WidgetLayerTiledTexture).xdb', '''<?xml version="1.0" encoding="UTF-8"?>
<WidgetLayerTiledTexture><Color>0xFFFFFFFF</Color><BlendEffect>BLEND_EFFECT_ALPHABLND</BlendEffect><textureItem href="MainFrame.(UISingleTexture).xdb"/><Layout><LeftX>20</LeftX><MiddleX>64</MiddleX><RightX>20</RightX><TopY>20</TopY><MiddleY>64</MiddleY><BottomY>20</BottomY></Layout></WidgetLayerTiledTexture>''')
    # A neutral solid DXT5 tile supplies real colored surfaces. Multiplying
    # MainFrame by a tint alone cannot color its black center pixels.
    # Match the official BIN format: zlib, mip offset/length, then DXT blocks.
    white_block = bytes.fromhex('FFFF000000000000FFFFFFFF00000000')
    tile_data = white_block * 64  # 32 x 32, opaque white.
    tile = zlib.compress(struct.pack('<II', 0, len(tile_data)) + tile_data)
    atomic_bytes(destination / 'ThemeFill.(UITexture).bin', tile)
    write('ThemeFill.(UITexture).xdb', '<?xml version="1.0" encoding="UTF-8"?><UITexture><mipSW>-1</mipSW><mipsNumber>1</mipsNumber><generateMipChain>false</generateMipChain><type>DXT5</type><width>32</width><height>32</height><realWidth>32</realWidth><realHeight>32</realHeight><disableLODControl>false</disableLODControl><alphaTex>true</alphaTex><binaryFileSize>' + str(len(tile)) + '</binaryFileSize><binaryFile href="ThemeFill.(UITexture).bin"/><wrap>false</wrap></UITexture>')
    write('ThemeFill.(UISingleTexture).xdb', '<?xml version="1.0" encoding="UTF-8"?><UISingleTexture><singleTexture href="ThemeFill.(UITexture).xdb"/></UISingleTexture>')
    theme_art.generate_modern_art(destination, atomic_bytes, atomic_write)
    def rounded_layer(texture, color):
        # The game's TiledTexture fast path requires a power-of-two middle
        # of at least 32px. AOUIEditor previews ignore these two fields.
        # Keep the 8px corners and use the valid 64px center from theme_art.
        return ('<?xml version="1.0" encoding="UTF-8"?><WidgetLayerTiledTexture><Color>' + color +
                '</Color><BlendEffect>BLEND_EFFECT_ALPHABLND</BlendEffect><textureItem href="' + texture +
                '.(UISingleTexture).xdb"/><Layout><LeftX>8</LeftX><MiddleX>64</MiddleX>'
                '<RightX>8</RightX><TopY>8</TopY><MiddleY>64</MiddleY><BottomY>8</BottomY>'
                '</Layout></WidgetLayerTiledTexture>')
    for theme, surface, border, card, input_color in THEMES:
        # Preserve the six-pixel corner radius when panels stretch: scaling a
        # plain rectangular fill behind the rim would cover its transparent
        # corners, while scaling the whole rounded tile distorts the radius.
        for suffix, color in (('Surface', surface), ('CardSurface', card), ('InputSurface', input_color)):
            write(theme + suffix + '.(WidgetLayerTiledTexture).xdb', rounded_layer('ModernFill', color))
        write(theme + 'Background.(WidgetLayerTiledTexture).xdb', rounded_layer('ModernFrame', border))
        # The transient menu needs its own readable overlay. Reading surfaces
        # remain translucent; opening this menu does not darken the whole frame.
        write(theme + 'MenuSurface.(WidgetLayerTiledTexture).xdb', rounded_layer('ModernFill', '0xEE' + card[4:]))
    write('ActiveTabLine.(WidgetLayerSimpleTexture).xdb', '<?xml version="1.0" encoding="UTF-8"?><WidgetLayerSimpleTexture><Color>0xFF78B7E8</Color><BlendEffect>BLEND_EFFECT_ALPHABLND</BlendEffect><Scaling>true</Scaling></WidgetLayerSimpleTexture>')
    write('MessageDivider.(WidgetLayerSimpleTexture).xdb', '<?xml version="1.0" encoding="UTF-8"?><WidgetLayerSimpleTexture><Color>0x483E5368</Color><BlendEffect>BLEND_EFFECT_ALPHABLND</BlendEffect><Scaling>true</Scaling></WidgetLayerSimpleTexture>')
    write('ThemeMenuSurface.(WidgetLayerTiledTexture).xdb', rounded_layer('ModernFill', '0xEE242A33'))
    # Multi-skin decorative layers: all four player-selectable visual layouts
    # (Obsidian / Gilded / Hud / Rail) reuse validated 80px-in-128px DXT5 art.
    write('SkinGildedSurface.(WidgetLayerTiledTexture).xdb', rounded_layer('ModernFill', '0xF2151210'))
    write('SkinGildedFrame.(WidgetLayerTiledTexture).xdb', rounded_layer('GildedFrame', '0xE8DFB468'))
    write('SkinGildedBarFill.(WidgetLayerTiledTexture).xdb', rounded_layer('ModernFill', '0xD0261E15'))
    write('SkinGildedCardSurface.(WidgetLayerTiledTexture).xdb', rounded_layer('ModernFill', '0xF41C1611'))
    write('SkinGildedInputSurface.(WidgetLayerTiledTexture).xdb', rounded_layer('ModernFill', '0xFA120E0B'))
    write('SkinObsidianBarFill.(WidgetLayerTiledTexture).xdb', rounded_layer('ModernFill', '0xB80E1622'))
    write('SkinObsidianCardSurface.(WidgetLayerTiledTexture).xdb', rounded_layer('ModernFill', '0xF2121822'))
    write('SkinObsidianFrame.(WidgetLayerTiledTexture).xdb', rounded_layer('ObsidianFrame', '0x907CAFD8'))
    write('SkinHudSurfaceLayer.(WidgetLayerTiledTexture).xdb', rounded_layer('HudSurface', '0xB80B1018'))
    write('SkinHudCardSurface.(WidgetLayerTiledTexture).xdb', rounded_layer('HudSurface', '0xE40E141E'))
    write('SkinHudInputSurface.(WidgetLayerTiledTexture).xdb', rounded_layer('ModernFill', '0xE80A0F17'))
    write('SkinHudFrame.(WidgetLayerTiledTexture).xdb', rounded_layer('ObsidianFrame', '0x589AC4EA'))
    write('SkinRailSurface.(WidgetLayerTiledTexture).xdb', rounded_layer('ModernFill', '0xE00B111C'))
    write('SkinDividerLine.(WidgetLayerSimpleTexture).xdb', '<?xml version="1.0" encoding="UTF-8"?><WidgetLayerSimpleTexture><Color>0x4884AED2</Color><BlendEffect>BLEND_EFFECT_ALPHABLND</BlendEffect><Scaling>true</Scaling></WidgetLayerSimpleTexture>')
    # Native discrete scrollbar: page rows remain clickable ValuedObjects,
    # while the root WidgetForm receives wheel reactions through forceWheel.
    for name, color in (('ScrollTrack', '0x55445566'),
                        ('ScrollThumbNormal', '0xFF788A9A'),
                        ('ScrollThumbHighlighted', '0xFFB8D7EE'),
                        ('ScrollThumbPressed', '0xFF9BBBD4')):
        write(name + '.(WidgetLayerSimpleTexture).xdb',
              '<?xml version="1.0" encoding="UTF-8"?><WidgetLayerSimpleTexture><Color>' + color + '</Color><Grayed>false</Grayed><BlendEffect>BLEND_EFFECT_ALPHABLND</BlendEffect><flatPlacement>false</flatPlacement><lazyLoad>false</lazyLoad><Scaling>true</Scaling></WidgetLayerSimpleTexture>')
    for state in ('Normal', 'Pressed', 'Highlighted'):
        write('SettingsButton' + state + '.(WidgetLayerTiledTexture).xdb', '''<?xml version="1.0" encoding="UTF-8"?>
<WidgetLayerTiledTexture><Color>0xFFFFFFFF</Color><BlendEffect>BLEND_EFFECT_ALPHABLND</BlendEffect><textureItem href="ButtonRegular''' + state + '''.(UISingleTexture).xdb"/><Layout><LeftX>32</LeftX><MiddleX>64</MiddleX><RightX>32</RightX><TopY>30</TopY><MiddleY>0</MiddleY><BottomY>0</BottomY></Layout></WidgetLayerTiledTexture>''')
    for theme, surface, border, card, input_color in THEMES:
        for state, tint in zip(('Normal', 'Pressed', 'Highlighted'), BUTTON_COLORS[theme]):
            # Neutral white ModernFill keeps the actual selected color, unlike
            # the shaded button tile which would darken pastel pink to brown.
            write(theme + 'Button' + state + '.(WidgetLayerTiledTexture).xdb', rounded_layer('ModernFill', tint))
    write('ButtonFormat.txt', "<header color='0xFFE6D3A0' alignx='center' fontsize='17' shadow='1'><r name='button_label'/></header>", 'utf-16')
    write('ButtonPressedFormat.txt', "<header color='0xFFFFFFFF' alignx='center' fontsize='17' shadow='1'><r name='button_label'/></header>", 'utf-16')
    write('ModernButtonFormat.txt', "<header color='0xFF172A3A' alignx='center' fontsize='17' shadow='0'><r name='button_label'/></header>", 'utf-16')
    for theme, *_ in THEMES:
        text_color = '0xFFEAF3FA' if theme == 'Graphite' else '0xFF172A3A'
        write(theme + 'ButtonFormat.txt', "<header color='" + text_color + "' alignx='center' fontsize='17' shadow='0'><r name='button_label'/></header>", 'utf-16')
    write('FlatTabFormat.txt', "<header color='0xFFAAB9C8' alignx='center' fontsize='15' shadow='0'><r name='button_label'/></header>", 'utf-16')
    # Public EditLine schema: complete local cursor/selection layers prevent
    # a blank cursor reference from making the edit control unusable.
    for name, color in (('ComposeCursor', '0xFFFFFFFF'), ('ComposeCursorHidden', '0x00FFFFFF'), ('ComposeSelection', '0xFF3266B8'), ('ComposeInputBackground', '0xFF15202E')):
        write(name + '.(WidgetLayerSimpleTexture).xdb', '<?xml version="1.0" encoding="UTF-8"?><WidgetLayerSimpleTexture><Color>' + color + '</Color><BlendEffect>BLEND_EFFECT_ALPHABLND</BlendEffect><Scaling>true</Scaling><textureItem href="ThemeFill.(UISingleTexture).xdb"/></WidgetLayerSimpleTexture>')
    write('ItemIcon.(WidgetLayerSimpleTexture).xdb', '<?xml version="1.0" encoding="UTF-8"?><WidgetLayerSimpleTexture><Color>0xFFFFFFFF</Color><Grayed>false</Grayed><BlendEffect>BLEND_EFFECT_ALPHABLND</BlendEffect><Scaling>true</Scaling><lazyLoad>false</lazyLoad></WidgetLayerSimpleTexture>')
    # Slider/button descriptions are templates instantiated internally by the
    # scrollbar, never independent children visible at the form's origin.
    for name in children + ['ScrollSlider', 'ScrollSliderButton']:
        if name in menu_panels:
            theme = menu_panels[name]
            surface = (theme + 'MenuSurface' if theme else 'ThemeMenuSurface') + '.(WidgetLayerTiledTexture).xdb'
            layers = '<BackLayer href="' + surface + '"/>'
            if theme:
                layers += '<FrontLayer href="' + theme + 'Background.(WidgetLayerTiledTexture).xdb"/>'
            write(resource(name), '<?xml version="1.0" encoding="UTF-8"?><WidgetPanel><Name>' + name + '</Name><Priority>400</Priority>' + layers + '<Placement><X><Pos>152</Pos><Size>524</Size></X><Y><Pos>201</Pos><Size>225</Size></Y></Placement><Visible>false</Visible><TransparentInput>false</TransparentInput><PickChildrenOnly>false</PickChildrenOnly></WidgetPanel>')
        elif name in ('ActiveViewTab', 'ActiveChannelTab'):
            priority = '249' if name == 'ActiveViewTab' else '449'
            write(resource(name), '<?xml version="1.0" encoding="UTF-8"?><WidgetPanel><Name>' + name + '</Name><Priority>' + priority + '</Priority><BackLayer href="ActiveTabLine.(WidgetLayerSimpleTexture).xdb"/><Placement><X><Pos>12</Pos><Size>80</Size></X><Y><Pos>80</Pos><Size>2</Size></Y></Placement><Visible>false</Visible><TransparentInput>true</TransparentInput><PickChildrenOnly>true</PickChildrenOnly></WidgetPanel>')
        elif name in skin_panels:
            skin_specs = {
                'SkinGildedPanel': ('11', '<BackLayer href="SkinGildedSurface.(WidgetLayerTiledTexture).xdb"/><FrontLayer href="SkinGildedFrame.(WidgetLayerTiledTexture).xdb"/>', 0, 0, 700, 390),
                'SkinHudPanel': ('11', '<BackLayer href="SkinHudSurfaceLayer.(WidgetLayerTiledTexture).xdb"/><FrontLayer href="SkinHudFrame.(WidgetLayerTiledTexture).xdb"/>', 0, 0, 700, 390),
                'SkinObsidianBar': ('13', '<BackLayer href="SkinObsidianBarFill.(WidgetLayerTiledTexture).xdb"/><FrontLayer href="SkinObsidianFrame.(WidgetLayerTiledTexture).xdb"/>', 8, 36, 684, 34),
                'SkinGildedBar': ('13', '<BackLayer href="SkinGildedBarFill.(WidgetLayerTiledTexture).xdb"/><FrontLayer href="SkinGildedFrame.(WidgetLayerTiledTexture).xdb"/>', 8, 2, 684, 34),
                'SkinRailBar': ('13', '<BackLayer href="SkinRailSurface.(WidgetLayerTiledTexture).xdb"/><FrontLayer href="SkinObsidianFrame.(WidgetLayerTiledTexture).xdb"/>', 6, 6, 68, 378),
                'SkinDividerH': ('14', '<BackLayer href="SkinDividerLine.(WidgetLayerSimpleTexture).xdb"/>', 10, 36, 680, 1),
                'SkinDividerV': ('14', '<BackLayer href="SkinDividerLine.(WidgetLayerSimpleTexture).xdb"/>', 76, 8, 1, 374),
                'SkinGildedCard': ('101', '<BackLayer href="SkinGildedCardSurface.(WidgetLayerTiledTexture).xdb"/><FrontLayer href="SkinGildedFrame.(WidgetLayerTiledTexture).xdb"/>', 8, 44, 684, 218),
                'SkinGildedComposeCard': ('101', '<BackLayer href="SkinGildedCardSurface.(WidgetLayerTiledTexture).xdb"/><FrontLayer href="SkinGildedFrame.(WidgetLayerTiledTexture).xdb"/>', 8, 196, 684, 186),
                'SkinGildedInputCard': ('102', '<BackLayer href="SkinGildedInputSurface.(WidgetLayerTiledTexture).xdb"/><FrontLayer href="SkinGildedFrame.(WidgetLayerTiledTexture).xdb"/>', 28, 238, 644, 36),
                'SkinHudCard': ('101', '<BackLayer href="SkinHudCardSurface.(WidgetLayerTiledTexture).xdb"/><FrontLayer href="SkinHudFrame.(WidgetLayerTiledTexture).xdb"/>', 8, 44, 684, 218),
                'SkinHudComposeCard': ('101', '<BackLayer href="SkinHudCardSurface.(WidgetLayerTiledTexture).xdb"/><FrontLayer href="SkinHudFrame.(WidgetLayerTiledTexture).xdb"/>', 8, 196, 684, 186),
                'SkinHudInputCard': ('102', '<BackLayer href="SkinHudInputSurface.(WidgetLayerTiledTexture).xdb"/><FrontLayer href="SkinHudFrame.(WidgetLayerTiledTexture).xdb"/>', 28, 238, 644, 36),
                'SkinObsidianCard': ('101', '<BackLayer href="SkinObsidianCardSurface.(WidgetLayerTiledTexture).xdb"/><FrontLayer href="SkinObsidianFrame.(WidgetLayerTiledTexture).xdb"/>', 8, 44, 684, 218),
                'SkinObsidianComposeCard': ('101', '<BackLayer href="SkinObsidianCardSurface.(WidgetLayerTiledTexture).xdb"/><FrontLayer href="SkinObsidianFrame.(WidgetLayerTiledTexture).xdb"/>', 8, 196, 684, 186),
            }
            prio, layers, sx, sy, sw, sh = skin_specs[name]
            write(resource(name), '<?xml version="1.0" encoding="UTF-8"?><WidgetPanel><Name>' + name + '</Name><Priority>' + prio + '</Priority>' + layers + '<Placement><X><Pos>' + str(sx) + '</Pos><Size>' + str(sw) + '</Size></X><Y><Pos>' + str(sy) + '</Pos><Size>' + str(sh) + '</Size></Y></Placement><Visible>false</Visible><TransparentInput>true</TransparentInput><PickChildrenOnly>true</PickChildrenOnly></WidgetPanel>')
        elif name.startswith('MessageRule'):
            write(resource(name), '<?xml version="1.0" encoding="UTF-8"?><WidgetPanel><Name>' + name + '</Name><Priority>225</Priority><BackLayer href="MessageDivider.(WidgetLayerSimpleTexture).xdb"/><Placement><X><Pos>12</Pos><Size>620</Size></X><Y><Pos>0</Pos><Size>1</Size></Y></Placement><Visible>false</Visible><TransparentInput>true</TransparentInput><PickChildrenOnly>true</PickChildrenOnly></WidgetPanel>')
        elif name in resize_panels:
            # Decoration follows the active theme; the separate transparent
            # ResizeHandle above it remains the single DND input target.
            theme = resize_panels[name]
            layers = ('<BackLayer href="SettingsButtonNormal.(WidgetLayerTiledTexture).xdb"/>' if theme is None
                      else '<BackLayer href="' + theme + 'CardSurface.(WidgetLayerTiledTexture).xdb"/><FrontLayer href="' + theme + 'Background.(WidgetLayerTiledTexture).xdb"/>')
            write(resource(name), '<?xml version="1.0" encoding="UTF-8"?><WidgetPanel><Name>' + name + '</Name><Priority>290</Priority>' + layers + '<Placement><X><Pos>668</Pos><Size>24</Size></X><Y><Pos>358</Pos><Size>24</Size></Y></Placement><Visible>' + ('true' if theme is None else 'false') + '</Visible><TransparentInput>true</TransparentInput><PickChildrenOnly>true</PickChildrenOnly></WidgetPanel>')
        elif name in reader_panels or name in header_panels or name in filter_panels or name in brand_panels or name in settings_panels or name in compose_panels or name in input_panels:
            reader = name in reader_panels or name in header_panels or name in filter_panels or name in brand_panels
            composing = name in compose_panels
            editing = name in input_panels
            theme = (reader_panels if name in reader_panels else header_panels if name in header_panels else filter_panels if name in filter_panels else brand_panels if name in brand_panels else input_panels if editing else compose_panels if composing else settings_panels)[name]
            native_layer = 'ComposeInputBackground.(WidgetLayerSimpleTexture).xdb' if editing else 'SettingsBackground.(WidgetLayerTiledTexture).xdb'
            surface_suffix = 'InputSurface' if editing else 'Surface' if name in reader_panels else 'CardSurface'
            layers = '<BackLayer href="' + native_layer + '"/>' if theme is None else '<BackLayer href="' + theme + surface_suffix + '.(WidgetLayerTiledTexture).xdb"/><FrontLayer href="' + theme + 'Background.(WidgetLayerTiledTexture).xdb"/>'
            x, y, width, height = (0, 0, 700, 200) if name in reader_panels else (8, 4, 684, 50) if name in header_panels else (8, 56, 684, 110) if name in filter_panels else (12, 5, 30, 30) if name in brand_panels else (28, compose_y + 42, 644, 36) if editing else (8, compose_y, 684, 186) if composing else (8, 56, 684, 218)
            write(resource(name), '<?xml version="1.0" encoding="UTF-8"?><WidgetPanel><Name>' + name + '</Name><Priority>' + ('10' if name in reader_panels else '11' if name in header_panels or name in filter_panels else '12' if name in brand_panels else '210' if editing else '100') + '</Priority>' + layers + '<Placement><X><Pos>' + str(x) + '</Pos><Size>' + str(width) + '</Size></X><Y><Pos>' + str(y) + '</Pos><Size>' + str(height) + '</Size></Y></Placement><Visible>' + ('true' if name == 'ReaderPanel' else 'false') + '</Visible><TransparentInput>' + ('true' if reader or editing else 'false') + '</TransparentInput><PickChildrenOnly>' + ('true' if reader or editing else 'false') + '</PickChildrenOnly></WidgetPanel>')
        elif name in ('ComposeInput', 'ReaderInput'):
            edit_xml = '''<?xml version="1.0" encoding="UTF-8"?>
<WidgetEditLine><Name>ComposeInput</Name><Priority>250</Priority><BackLayer href="ComposeCursorHidden.(WidgetLayerSimpleTexture).xdb"/><Placement><X><Pos>28</Pos><Size>644</Size></X><Y><Pos>238</Pos><Size>36</Size></Y></Placement><Visible>false</Visible><Enabled>true</Enabled><TabOrder>1</TabOrder><TransparentInput>false</TransparentInput><Cursor1Layer href="ComposeCursor.(WidgetLayerSimpleTexture).xdb"/><Cursor2Layer href="ComposeCursorHidden.(WidgetLayerSimpleTexture).xdb"/><CursorWidth>2</CursorWidth><CursorChangeTimeMs>500</CursorChangeTimeMs><ReactionEsc>compose_escape</ReactionEsc><ReactionEnter>compose_enter</ReactionEnter><ReactionChanged>compose_changed</ReactionChanged><reactionPaste>compose_changed</reactionPaste><TextStyle><multiline>false</multiline><wrapText>false</wrapText><ellipsis>false</ellipsis><Align>ALIGNY_MIDDLE</Align></TextStyle><isPassword>false</isPassword><maxSymbolsCount>1500</maxSymbolsCount><canPaste>true</canPaste><filterAlias/><globalClassName>EditLineGlobal</globalClassName><selectionClassName>EditLineSelection</selectionClassName><selectionLayer href="ComposeSelection.(WidgetLayerSimpleTexture).xdb"/></WidgetEditLine>'''
            if name == 'ReaderInput':
                edit_xml = edit_xml.replace('<Name>ComposeInput</Name>', '<Name>ReaderInput</Name>').replace('<Priority>250</Priority>', '<Priority>450</Priority>').replace('compose_escape', 'reader_input_escape').replace('compose_enter', 'reader_input_enter').replace('compose_changed', 'reader_input_changed').replace('<maxSymbolsCount>1500</maxSymbolsCount>', '<maxSymbolsCount>8000</maxSymbolsCount>')
            write(resource(name), edit_xml)
        elif name == 'ItemIconTemplate':
            write(resource(name), '<?xml version="1.0" encoding="UTF-8"?><WidgetPanel><Name>ItemIconTemplate</Name><Priority>221</Priority><BackLayer href="ItemIcon.(WidgetLayerSimpleTexture).xdb"/><Placement><X><Pos>0</Pos><Size>20</Size></X><Y><Pos>0</Pos><Size>20</Size></Y></Placement><Visible>false</Visible><TransparentInput>true</TransparentInput><PickChildrenOnly>true</PickChildrenOnly></WidgetPanel>')
        elif name == 'ItemIconMetric':
            # Official INTERNAL sizing gives the text's natural width. Read it
            # with GetSmartPlacementPlain after rendering, never GetTextRect's
            # allocated header box or GetPlacementPlain's configured size.
            write(resource(name), '<?xml version="1.0" encoding="UTF-8"?><WidgetTextView><Name>ItemIconMetric</Name><Priority>219</Priority><Placement><X><Align>WIDGET_ALIGN_LOW</Align><Sizing>WIDGET_SIZING_INTERNAL</Sizing><Pos>0</Pos></X><Y><Align>WIDGET_ALIGN_LOW</Align><Pos>0</Pos><Size>40</Size></Y></Placement><Visible>false</Visible><TransparentInput>true</TransparentInput><TextStyle><multiline>false</multiline><wrapText>false</wrapText><ellipsis>false</ellipsis></TextStyle><minWidth>0</minWidth><maxWidth>0</maxWidth></WidgetTextView>')
        elif name == 'DragHandle':
            write(resource(name), '''<?xml version="1.0" encoding="UTF-8"?>
<WidgetPanel><Name>DragHandle</Name><Priority>200</Priority><Placement><X><Pos>12</Pos><Size>448</Size></X><Y><Pos>8</Pos><Size>32</Size></Y></Placement><TransparentInput>false</TransparentInput><PickChildrenOnly>false</PickChildrenOnly></WidgetPanel>''')
        elif name == 'ResizeHandle':
            write(resource(name), '''<?xml version="1.0" encoding="UTF-8"?>
<WidgetPanel><Name>ResizeHandle</Name><Priority>300</Priority><Placement><X><Pos>668</Pos><Size>24</Size></X><Y><Pos>358</Pos><Size>24</Size></Y></Placement><Visible>true</Visible><TransparentInput>false</TransparentInput><PickChildrenOnly>false</PickChildrenOnly></WidgetPanel>''')
        elif name == 'ResizeGrip':
            write(resource(name), '''<?xml version="1.0" encoding="UTF-8"?>
<WidgetTextView><Name>ResizeGrip</Name><Priority>310</Priority><Placement><X><Pos>668</Pos><Size>24</Size></X><Y><Pos>358</Pos><Size>24</Size></Y></Placement><Visible>true</Visible><TransparentInput>true</TransparentInput></WidgetTextView>''')
        elif name == 'ScrollBar':
            write(resource(name), '''<?xml version="1.0" encoding="UTF-8"?>
<WidgetDiscreteScrollBar><Name>ScrollBar</Name><Priority>330</Priority><Placement><X><Align>WIDGET_ALIGN_LOW</Align><Pos>670</Pos><Size>18</Size></X><Y><Align>WIDGET_ALIGN_LOW</Align><Pos>70</Pos><Size>220</Size></Y></Placement><Visible>false</Visible><Enabled>true</Enabled><TransparentInput>false</TransparentInput><PickChildrenOnly>false</PickChildrenOnly><slider href="ScrollSlider.(WidgetDiscreteSlider).xdb#xpointer(/WidgetDiscreteSlider)"/></WidgetDiscreteScrollBar>''')
        elif name == 'ScrollSlider':
            write(resource(name), '''<?xml version="1.0" encoding="UTF-8"?>
<WidgetDiscreteSlider><Name>ScrollSlider</Name><Priority>331</Priority><BackLayer href="ScrollTrack.(WidgetLayerSimpleTexture).xdb#xpointer(/WidgetLayerSimpleTexture)"/><Placement><X><Align>WIDGET_ALIGN_BOTH</Align><Pos>0</Pos><HighPos>0</HighPos><Size>18</Size></X><Y><Align>WIDGET_ALIGN_BOTH</Align><Pos>0</Pos><HighPos>0</HighPos><Size>220</Size></Y></Placement><clipContent>false</clipContent><sliderButton href="ScrollSliderButton.(WidgetButton).xdb#xpointer(/WidgetButton)"/><moveArrangement>WIDGETS_ARRANGEMENT_T2B</moveArrangement><reactionChanged>reader_scroll_changed</reactionChanged><stepsCount>1</stepsCount></WidgetDiscreteSlider>''')
        elif name == 'ScrollSliderButton':
            write(resource(name), '''<?xml version="1.0" encoding="UTF-8"?>
<WidgetButton><Name>ScrollSliderThumb</Name><Priority>332</Priority><Placement><X><Align>WIDGET_ALIGN_BOTH</Align><Pos>0</Pos><HighPos>0</HighPos><Size>18</Size></X><Y><Align>WIDGET_ALIGN_LOW</Align><Size>24</Size></Y></Placement><IgnoreDblClick>true</IgnoreDblClick><Variants><Item><LayerHighlight href="ScrollThumbHighlighted.(WidgetLayerSimpleTexture).xdb#xpointer(/WidgetLayerSimpleTexture)"/><StateNormal><LayerMain href="ScrollThumbNormal.(WidgetLayerSimpleTexture).xdb#xpointer(/WidgetLayerSimpleTexture)"/></StateNormal><StatePushed><LayerMain href="ScrollThumbPressed.(WidgetLayerSimpleTexture).xdb#xpointer(/WidgetLayerSimpleTexture)"/></StatePushed></Item></Variants></WidgetButton>''')
        elif name in BUTTONS:
            x, y, width, height = (604, 4, 88, 30) if name == 'Settings' else (510, 4, 88, 30) if name == 'Clear' else (12, 78, 84, 26)
            x, y, width, height = compose_layout.get(name, (x, y, width, height))
            theme_option = name.startswith('Theme') and name != 'ThemeSelect'
            priority = 450 if name.startswith('Reader') and not name.startswith('ReaderRow') and name != 'ReaderOpacity' else 410 if theme_option else 300 if name == 'ThemeSelect' else 250
            if name == 'ThemeSelect':
                x, y, width, height = 156, 165, 516, 32
            elif theme_option:
                index = ['ThemeNative'] + ['Theme' + theme[0] for theme in THEMES]
                x, y, width, height = 156, 205 + index.index(name) * 31, 516, 29
            write(name + '.txt', BUTTONS[name], 'utf-16')
            skinned = True
            highlight = '<LayerHighlight href="SettingsButtonHighlighted.(WidgetLayerTiledTexture).xdb"/>' if skinned else ''
            normal = '<LayerMain href="SettingsButtonNormal.(WidgetLayerTiledTexture).xdb"/>' if skinned else ''
            pressed = '<LayerMain href="SettingsButtonPressed.(WidgetLayerTiledTexture).xdb"/>' if skinned else ''
            def variant(prefix, format_name):
                h = '<LayerHighlight href="' + prefix + 'Highlighted.(WidgetLayerTiledTexture).xdb"/>'
                n = '<LayerMain href="' + prefix + 'Normal.(WidgetLayerTiledTexture).xdb"/>'
                p = '<LayerMain href="' + prefix + 'Pressed.(WidgetLayerTiledTexture).xdb"/>'
                return '<Item><TextFileRef href="' + name + '.txt"/>' + h + '<StateNormal>' + n + '<FormatFileRef href="' + format_name + '"/></StateNormal><StatePushed>' + p + '<FormatFileRef href="' + format_name + '"/></StatePushed><ReactionOnUp>true</ReactionOnUp><Reaction>button_click</Reaction></Item>'
            modern_variants = ''.join(variant(theme[0] + 'Button', theme[0] + 'ButtonFormat.txt') for theme in THEMES)
            flat_variants = ''
            for tab_theme in (None,) + THEMES:
                flat_variants += ('<Item><TextFileRef href="' + name + '.txt"/><StateNormal><FormatFileRef href="FlatTabFormat.txt"/></StateNormal><StatePushed><FormatFileRef href="FlatTabFormat.txt"/></StatePushed><ReactionOnUp>true</ReactionOnUp><Reaction>button_click</Reaction></Item>' if name in FLAT_TABS else '')
            write(name + '.(WidgetButton).xdb', '''<?xml version="1.0" encoding="UTF-8"?>
<WidgetButton><Name>''' + name + '''</Name><Priority>''' + str(priority) + '''</Priority><Placement><X><Pos>''' + str(x) + '''</Pos><Size>''' + str(width) + '''</Size></X><Y><Pos>''' + str(y) + '''</Pos><Size>''' + str(height) + '''</Size></Y></Placement><Visible>''' + ('true' if name in ('Settings', 'Clear', 'Compose', 'Compact') else 'false') + '''</Visible><IgnoreDblClick>true</IgnoreDblClick><TextTag>button_label</TextTag><Variants><Item><TextFileRef href="''' + name + '''.txt"/>''' + highlight + '''<StateNormal>''' + normal + '''<FormatFileRef href="ButtonFormat.txt"/></StateNormal><StatePushed>''' + pressed + '''<FormatFileRef href="ButtonPressedFormat.txt"/></StatePushed><ReactionOnUp>true</ReactionOnUp><Reaction>button_click</Reaction></Item>''' + modern_variants + flat_variants + '''</Variants><TextStyle><Align>ALIGNY_MIDDLE</Align></TextStyle></WidgetButton>''')
        else:
            status_index = int(name[6:]) if name.startswith('Status') and name != 'Status' else 1
            y, height = (12, 30) if name == 'Title' else (40 + (status_index - 1) * 20, 20) if name.startswith('Status') else (70, 28) if name in ('SettingsTitle', 'SettingsHint', 'FontLabel', 'DisplayLabel', 'SettingsFooter') else (64 + (int(name[4:]) - 1) * 24, 24) if name.startswith('Line') else (274, 24)
            x, y, width, height = compose_layout.get(name, (18, y, 864, height))
            if name == 'BrandGlyph': x, y, width, height = 12, 5, 30, 30
            elif name == 'BrandSubtitle': x, y, width, height = 50, 22, 132, 14
            write(name + '.(WidgetTextView).xdb', '''<?xml version="1.0" encoding="UTF-8"?>
<WidgetTextView><Name>''' + name + '''</Name><Priority>''' + ('440' if name in ('ReaderTitle', 'ReaderHint') else '230' if name in ('BrandGlyph', 'BrandSubtitle') else '220') + '''</Priority><Placement><X><Pos>''' + str(x) + '''</Pos><Size>''' + str(width) + '''</Size></X><Y><Pos>''' + str(y) + '''</Pos><Size>''' + str(height) + '''</Size></Y></Placement><TransparentInput>''' + ('false' if name.startswith('Line') else 'true') + '''</TransparentInput>''' + ('<pickObjectsOnly>true</pickObjectsOnly>' if name.startswith('Line') else '') + '''</WidgetTextView>''')
    for path in destination.glob('*.xdb'):
        for node in ET.parse(path).iter():
            ref = node.get('href')
            if ref and not ref.startswith('/'):
                # Game XDB links may carry an XPointer fragment selecting the
                # document root (for example file.xdb#xpointer(/WidgetButton)).
                # The embedded resource is keyed by the path before '#'; the
                # fragment is interpreted by the game resource loader.
                asset = ref.split('#', 1)[0]
                assert (path.parent / asset).is_file(), ref
    return destination


def preflight_addon_lua(addon):
    """Compile the exact generated sources under reference Lua 5.1, without running them."""
    addon = Path(addon)
    primary = compile_lua51(addon / name for name in ('Initial.lua', 'ChatConversations.lua', 'ChatCapture.lua', 'Bridge.lua'))
    compile_lua51(addon / name for name in ('FeedInitial.lua', 'Feed.lua'))
    return primary


def make_icon(path):
    """Convert the supplied transparent wizard artwork to DPI-aware ICO frames."""
    source = ROOT / 'wizard_ru2.png'
    if not source.is_file():
        raise FileNotFoundError('Missing application artwork: ' + str(source))
    helper = path.with_name('BuildArtwork.exe')
    artwork = path.with_name('Brand.png')
    csc = compiler()
    subprocess.run([str(csc), '/nologo', '/target:exe', '/optimize+', '/r:System.Drawing.dll',
                    '/out:' + str(helper), str(HERE / 'BuildArtwork.cs')], check=True)
    subprocess.run([str(helper), str(source), str(path), str(artwork)], check=True)
    return artwork


def main():
    if sys.flags.optimize:
        raise RuntimeError("Build validation requires Python assertions; do not use -O/PYTHONOPTIMIZE.")
    input_snapshot = fingerprints(build_dependencies(), ROOT)
    csc = compiler()
    arguments = [str(csc), '/nologo', '/codepage:65001', '/optimize+', '/debug-', '/platform:anycpu', '/r:System.Windows.Forms.dll', '/r:System.Drawing.dll', '/r:System.Web.Extensions.dll', '/r:System.Security.dll']
    sources = [str(HERE / name) for name in SOURCE_NAMES]
    with tempfile.TemporaryDirectory(prefix='cbreturn-build-') as work:
        work = Path(work)
        clean_addon = generate_addon(work / 'Addon')
        # LuaJIT accepts chunks the game rejects (notably >200 active locals).
        # Validate generated text before invoking any C# compiler or publishing EXEs.
        preflight_addon_lua(clean_addon)
        resources = sorted(clean_addon.iterdir(), key=lambda path: path.name)
        resource_args = ['/resource:' + str(path) + ',' + RESOURCE_PREFIX + path.name for path in resources]
        icon = work / 'ChatBridgeReturn.ico'
        artwork = make_icon(icon)
        resource_args += ['/resource:' + str(icon) + ',ChatBridgeReturn.Branding.Icon',
                          '/resource:' + str(artwork) + ',ChatBridgeReturn.Branding.Artwork']
        staged_executables = [
            ('winexe', work / EXE_NAME, PACKAGE / EXE_NAME),
            ('exe', work / 'ChatBridgeReturn.TestHost.exe', HERE / 'ChatBridgeReturn.TestHost.exe'),
        ]
        for target, temporary, output in staged_executables:
            # Theme resources exceed Windows' command-line length limit. CSC's
            # response-file format preserves quoted Unicode paths and keeps the
            # invocation bounded independently of the embedded resource count.
            response = work / (target + '.rsp')
            response.write_text('\n'.join(subprocess.list2cmdline([arg]) for arg in
                arguments[1:] + ['/target:' + target, '/win32icon:' + str(icon), '/out:' + str(temporary)] + resource_args + sources), encoding='utf-8-sig')
            subprocess.run([str(csc), '@' + str(response)], check=True)
        # Finish every fallible compiler/archive step before replacing public
        # artifacts. A failed TestHost compile or ZIP write must leave the
        # previous release, addon templates and success manifest untouched.
        archive = work / SHARE.name
        with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as output:
            output.write(work / EXE_NAME, EXE_NAME)
        staged_outputs = [(output, temporary.read_bytes())
                          for _, temporary, output in staged_executables]
        staged_outputs += [(ADDON / source.name, source.read_bytes()) for source in resources]
        staged_outputs.append((SHARE, archive.read_bytes()))
        if fingerprints(build_dependencies(), ROOT) != input_snapshot:
            raise RuntimeError('Build inputs changed during compilation; rebuild before testing.')
        obsolete_instructions = PACKAGE / '使用说明.txt'
        if obsolete_instructions.is_file():
            obsolete_backup = BACKUP / PACKAGE.name / obsolete_instructions.name
            obsolete_backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(obsolete_instructions, obsolete_backup)
            obsolete_instructions.unlink()
        for output, content in staged_outputs:
            atomic_bytes(output, content)
        record_successful_build(input_snapshot)
    print(PACKAGE)
    print(SHARE)


if __name__ == '__main__':
    main()
