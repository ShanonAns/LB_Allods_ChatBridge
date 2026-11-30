"""Build a clean allowlisted return-channel package, never copying installed state."""
from pathlib import Path
from datetime import datetime
import os
import subprocess
import shutil
import uuid
import xml.etree.ElementTree as ET
import tempfile
import zipfile
import struct
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
VERSION = '1.0.3'
PACKAGE = ROOT / ('build/LB_Allods_ChatBridge-v' + VERSION)
ADDON = HERE / 'Addon'
SHARE = ROOT / ('build/LB_Allods_ChatBridge-v' + VERSION + '.zip')
RESOURCE_PREFIX = 'ChatBridgeReturn.Addon.'
BUTTONS = {
    'Compose': '中文发言', 'ComposeRu': '俄语', 'ComposeEn': '英语',
    'ComposeTranslate': '翻译并填入', 'ComposeCancel': '取消等待',
    'Settings': '设置', 'Clear': '清屏', 'FontNormal': '标准', 'FontLarge': '大字', 'FontHuge': '特大',
    'Original': '译文＋原文', 'Nickname': '显示昵称',
    'ThemeNative': '原生频道色', 'ThemeWarm': '暖金主题', 'ThemeIce': '冰蓝主题',
    'DensitySpacious': '舒展布局', 'DensityCompact': '紧凑布局', 'Width': '标准宽度',
    'Restore': '恢复默认', 'Refresh': '刷新译文', 'Previous': '上一页', 'Next': '下一页',
}
BACKUP = HERE / 'backups' / ('build-' + datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6])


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


def generate_addon(destination):
    """Generate only public addon resources; safe to call in isolated tests."""
    destination = Path(destination)
    def write(name, text, encoding='utf-8'):
        atomic_write(destination / name, text, encoding)
    write('AddonDesc.(UIAddon).xdb', '''<?xml version="1.0" encoding="UTF-8"?>
<UIAddon><Name>LB_Allods_ChatBridge</Name><AutoStart>true</AutoStart>
<userAddonInfo><name href="AddonName.txt"/><description href="AddonDescription.txt"/><author>LB</author><version>''' + VERSION + '''</version><apiVersion>18000000</apiVersion><useCommonScripts>true</useCommonScripts></userAddonInfo>
<ScriptFileRefs><Item href="Initial.lua"/><Item href="ChatCapture.lua"/><Item href="Bridge.lua"/></ScriptFileRefs><Form href="MainForm.(WidgetForm).xdb"/></UIAddon>''')
    write('AddonName.txt', 'LB_Allods_ChatBridge', 'utf-16')
    write('AddonDescription.txt', '玩家聊天中文翻译与中文发言草稿。Alt＋鼠标拖动标题移动，拖动右下角调整窗口大小，点设置调整阅读外观；发言需在游戏中手动确认。翻译服务由外部助手提供。', 'utf-16')
    write('cbreturn-owned.txt', 'LB_Allods_ChatBridge ' + VERSION + ' official Lua file bridge; no native module.\n')
    write('Initial.lua', 'Global("CBReturnData",{revision="empty",capture=false,auto=false,refreshSeconds=3,settingsRevision=0,rows={}})\n')
    write('Bridge.lua', (HERE / 'Bridge.lua').read_text(encoding='ascii'), 'ascii')
    write('ChatCapture.lua', (HERE / 'ChatCapture.lua').read_text(encoding='ascii'), 'ascii')
    reader_panels = {'ReaderPanel': None, 'WarmReaderPanel': 'Warm', 'IceReaderPanel': 'Ice'}
    settings_panels = {'SettingsPanel': None, 'WarmSettingsPanel': 'Warm', 'IceSettingsPanel': 'Ice'}
    compose_panels = {'ComposePanel': None, 'WarmComposePanel': 'Warm', 'IceComposePanel': 'Ice'}
    children = list(reader_panels) + list(settings_panels) + list(compose_panels) + ['ComposeTitle', 'ComposeState', 'ComposeFooter', 'ComposeInput'] + [ 'DragHandle', 'ResizeHandle', 'ResizeGrip', 'Title', 'Status', 'Page', 'SettingsTitle', 'SettingsHint', 'FontLabel', 'DisplayLabel', 'ThemeLabel', 'DensityLabel', 'SettingsFooter'] + ['Line' + str(i) for i in range(1, 13)] + list(BUTTONS)
    def resource(name):
        return name + ('.(WidgetPanel).xdb' if name in ('DragHandle', 'ResizeHandle') or name in reader_panels or name in settings_panels or name in compose_panels else '.(WidgetEditLine).xdb' if name == 'ComposeInput' else '.(WidgetButton).xdb' if name in BUTTONS else '.(WidgetTextView).xdb')
    refs = ''.join('<Item href="' + resource(name) + '"/>' for name in children)
    write('MainForm.(WidgetForm).xdb', '''<?xml version="1.0" encoding="UTF-8"?>
<WidgetForm><Name>LB_Allods_ChatBridge</Name><Priority>1000</Priority><Children>''' + refs + '''</Children>
<Placement><X><Align>WIDGET_ALIGN_LOW</Align><Pos>20</Pos><Size>700</Size></X><Y><Align>WIDGET_ALIGN_LOW</Align><Pos>60</Pos><Size>390</Size></Y></Placement><PickChildrenOnly>true</PickChildrenOnly></WidgetForm>''')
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
    for theme, surface, border in (('Warm', '0xFF7A4926', '0xC0FFD18A'), ('Ice', '0xFF2F6B9A', '0xC088C7FF')):
        write(theme + 'Surface.(WidgetLayerSimpleTexture).xdb', '<?xml version="1.0" encoding="UTF-8"?><WidgetLayerSimpleTexture><Color>' + surface + '</Color><BlendEffect>BLEND_EFFECT_ALPHABLND</BlendEffect><Scaling>true</Scaling><textureItem href="ThemeFill.(UISingleTexture).xdb"/></WidgetLayerSimpleTexture>')
        frame = ET.fromstring((destination / 'SettingsBackground.(WidgetLayerTiledTexture).xdb').read_bytes())
        frame.find('Color').text = border
        write(theme + 'Background.(WidgetLayerTiledTexture).xdb', ET.tostring(frame, encoding='unicode'))
    for state in ('Normal', 'Pressed', 'Highlighted'):
        write('SettingsButton' + state + '.(WidgetLayerTiledTexture).xdb', '''<?xml version="1.0" encoding="UTF-8"?>
<WidgetLayerTiledTexture><Color>0xFFFFFFFF</Color><BlendEffect>BLEND_EFFECT_ALPHABLND</BlendEffect><textureItem href="ButtonRegular''' + state + '''.(UISingleTexture).xdb"/><Layout><LeftX>32</LeftX><MiddleX>64</MiddleX><RightX>32</RightX><TopY>30</TopY><MiddleY>0</MiddleY><BottomY>0</BottomY></Layout></WidgetLayerTiledTexture>''')
    write('ButtonFormat.txt', "<header color='0xFFE6D3A0' alignx='center' fontsize='15' shadow='1'><r name='button_label'/></header>", 'utf-16')
    write('ButtonPressedFormat.txt', "<header color='0xFFFFFFFF' alignx='center' fontsize='15' shadow='1'><r name='button_label'/></header>", 'utf-16')
    # Public EditLine schema: complete local cursor/selection layers prevent
    # a blank cursor reference from making the edit control unusable.
    for name, color in (('ComposeCursor', '0xFFFFFFFF'), ('ComposeCursorHidden', '0x00FFFFFF'), ('ComposeSelection', '0xFF3266B8'), ('ComposeInputBackground', '0xFF15202E')):
        write(name + '.(WidgetLayerSimpleTexture).xdb', '<?xml version="1.0" encoding="UTF-8"?><WidgetLayerSimpleTexture><Color>' + color + '</Color><BlendEffect>BLEND_EFFECT_ALPHABLND</BlendEffect><Scaling>true</Scaling><textureItem href="ThemeFill.(UISingleTexture).xdb"/></WidgetLayerSimpleTexture>')
    for name in children:
        if name in reader_panels or name in settings_panels or name in compose_panels:
            reader = name in reader_panels
            composing = name in compose_panels
            theme = (reader_panels if reader else compose_panels if composing else settings_panels)[name]
            layers = '<BackLayer href="SettingsBackground.(WidgetLayerTiledTexture).xdb"/>' if theme is None else '<BackLayer href="' + theme + 'Surface.(WidgetLayerSimpleTexture).xdb"/><FrontLayer href="' + theme + 'Background.(WidgetLayerTiledTexture).xdb"/>'
            x, y, width, height = (0, 0, 700, 200) if reader else (8, 56, 684, 176) if composing else (8, 56, 684, 260)
            write(resource(name), '<?xml version="1.0" encoding="UTF-8"?><WidgetPanel><Name>' + name + '</Name><Priority>' + ('10' if reader else '100') + '</Priority>' + layers + '<Placement><X><Pos>' + str(x) + '</Pos><Size>' + str(width) + '</Size></X><Y><Pos>' + str(y) + '</Pos><Size>' + str(height) + '</Size></Y></Placement><Visible>' + ('true' if name == 'ReaderPanel' else 'false') + '</Visible><TransparentInput>' + ('true' if reader else 'false') + '</TransparentInput><PickChildrenOnly>' + ('true' if reader else 'false') + '</PickChildrenOnly></WidgetPanel>')
        elif name == 'ComposeInput':
            write(resource(name), '''<?xml version="1.0" encoding="UTF-8"?>
<WidgetEditLine><Name>ComposeInput</Name><Priority>250</Priority><BackLayer href="ComposeInputBackground.(WidgetLayerSimpleTexture).xdb"/><Placement><X><Pos>28</Pos><Size>644</Size></X><Y><Pos>98</Pos><Size>36</Size></Y></Placement><Visible>false</Visible><Enabled>true</Enabled><TabOrder>1</TabOrder><TransparentInput>false</TransparentInput><Cursor1Layer href="ComposeCursor.(WidgetLayerSimpleTexture).xdb"/><Cursor2Layer href="ComposeCursorHidden.(WidgetLayerSimpleTexture).xdb"/><CursorWidth>2</CursorWidth><CursorChangeTimeMs>500</CursorChangeTimeMs><ReactionEsc>compose_escape</ReactionEsc><ReactionEnter>compose_enter</ReactionEnter><ReactionChanged>compose_changed</ReactionChanged><reactionPaste>compose_changed</reactionPaste><TextStyle><multiline>false</multiline><wrapText>false</wrapText><ellipsis>false</ellipsis><Align>ALIGNY_MIDDLE</Align></TextStyle><isPassword>false</isPassword><maxSymbolsCount>1500</maxSymbolsCount><canPaste>true</canPaste><filterAlias/><globalClassName>EditLineGlobal</globalClassName><selectionClassName>EditLineSelection</selectionClassName><selectionLayer href="ComposeSelection.(WidgetLayerSimpleTexture).xdb"/></WidgetEditLine>''')
        elif name == 'DragHandle':
            write(resource(name), '''<?xml version="1.0" encoding="UTF-8"?>
<WidgetPanel><Name>DragHandle</Name><Priority>200</Priority><Placement><X><Pos>12</Pos><Size>448</Size></X><Y><Pos>8</Pos><Size>32</Size></Y></Placement><TransparentInput>false</TransparentInput><PickChildrenOnly>false</PickChildrenOnly></WidgetPanel>''')
        elif name == 'ResizeHandle':
            write(resource(name), '''<?xml version="1.0" encoding="UTF-8"?>
<WidgetPanel><Name>ResizeHandle</Name><Priority>300</Priority><BackLayer href="SettingsButtonNormal.(WidgetLayerTiledTexture).xdb"/><Placement><X><Pos>668</Pos><Size>24</Size></X><Y><Pos>358</Pos><Size>24</Size></Y></Placement><Visible>true</Visible><TransparentInput>false</TransparentInput><PickChildrenOnly>false</PickChildrenOnly></WidgetPanel>''')
        elif name == 'ResizeGrip':
            write(resource(name), '''<?xml version="1.0" encoding="UTF-8"?>
<WidgetTextView><Name>ResizeGrip</Name><Priority>310</Priority><Placement><X><Pos>668</Pos><Size>24</Size></X><Y><Pos>358</Pos><Size>24</Size></Y></Placement><Visible>true</Visible><TransparentInput>true</TransparentInput></WidgetTextView>''')
        elif name in BUTTONS:
            x, y, width, height = (604, 4, 88, 30) if name == 'Settings' else (510, 4, 88, 30) if name == 'Clear' else (12, 78, 84, 26)
            write(name + '.txt', BUTTONS[name], 'utf-16')
            skinned = name not in ('Previous', 'Next')
            highlight = '<LayerHighlight href="SettingsButtonHighlighted.(WidgetLayerTiledTexture).xdb"/>' if skinned else ''
            normal = '<LayerMain href="SettingsButtonNormal.(WidgetLayerTiledTexture).xdb"/>' if skinned else ''
            pressed = '<LayerMain href="SettingsButtonPressed.(WidgetLayerTiledTexture).xdb"/>' if skinned else ''
            write(name + '.(WidgetButton).xdb', '''<?xml version="1.0" encoding="UTF-8"?>
<WidgetButton><Name>''' + name + '''</Name><Priority>250</Priority><Placement><X><Pos>''' + str(x) + '''</Pos><Size>''' + str(width) + '''</Size></X><Y><Pos>''' + str(y) + '''</Pos><Size>''' + str(height) + '''</Size></Y></Placement><Visible>''' + ('true' if name in ('Settings', 'Clear', 'Compose') else 'false') + '''</Visible><IgnoreDblClick>true</IgnoreDblClick><TextTag>button_label</TextTag><Variants><Item><TextFileRef href="''' + name + '''.txt"/>''' + highlight + '''<StateNormal>''' + normal + '''<FormatFileRef href="ButtonFormat.txt"/></StateNormal><StatePushed>''' + pressed + '''<FormatFileRef href="ButtonPressedFormat.txt"/></StatePushed><ReactionOnUp>true</ReactionOnUp><Reaction>button_click</Reaction></Item></Variants><TextStyle><Align>ALIGNY_MIDDLE</Align></TextStyle></WidgetButton>''')
        else:
            y, height = (12, 30) if name == 'Title' else (40, 24) if name == 'Status' else (70, 28) if name in ('SettingsTitle', 'SettingsHint', 'FontLabel', 'DisplayLabel', 'SettingsFooter') else (64 + (int(name[4:]) - 1) * 24, 24) if name.startswith('Line') else (274, 24)
            write(name + '.(WidgetTextView).xdb', '''<?xml version="1.0" encoding="UTF-8"?>
<WidgetTextView><Name>''' + name + '''</Name><Priority>220</Priority><Placement><X><Pos>18</Pos><Size>864</Size></X><Y><Pos>''' + str(y) + '''</Pos><Size>''' + str(height) + '''</Size></Y></Placement><TransparentInput>true</TransparentInput></WidgetTextView>''')
    for path in destination.glob('*.xdb'):
        for node in ET.parse(path).iter():
            ref = node.get('href')
            if ref and not ref.startswith('/'):
                assert (path.parent / ref).is_file(), ref
    return destination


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
    PACKAGE.mkdir(parents=True, exist_ok=True)
    obsolete_instructions = PACKAGE / '使用说明.txt'
    if obsolete_instructions.is_file():
        obsolete_backup = BACKUP / PACKAGE.name / obsolete_instructions.name
        obsolete_backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(obsolete_instructions, obsolete_backup)
        obsolete_instructions.unlink()
    csc = compiler()
    arguments = [str(csc), '/nologo', '/codepage:65001', '/optimize+', '/debug-', '/platform:anycpu', '/r:System.Windows.Forms.dll', '/r:System.Drawing.dll', '/r:System.Web.Extensions.dll', '/r:System.Security.dll']
    sources = [str(HERE / name) for name in ['Program.cs', 'Companion.cs', 'AppLifetime.cs', 'Transport.cs', 'Distribution.cs', 'GameDiscovery.cs', 'UiTheme.cs', 'DeepSeekSettings.cs', 'TranslationServices.cs', 'GameGlossary.cs']]
    with tempfile.TemporaryDirectory(prefix='cbreturn-build-') as work:
        work = Path(work)
        clean_addon = generate_addon(work / 'Addon')
        resources = sorted(clean_addon.iterdir(), key=lambda path: path.name)
        resource_args = ['/resource:' + str(path) + ',' + RESOURCE_PREFIX + path.name for path in resources]
        icon = work / 'ChatBridgeReturn.ico'
        artwork = make_icon(icon)
        resource_args += ['/resource:' + str(icon) + ',ChatBridgeReturn.Branding.Icon',
                          '/resource:' + str(artwork) + ',ChatBridgeReturn.Branding.Artwork']
        for target, output in [('winexe', PACKAGE / 'LB_Allods_ChatBridge.exe'), ('exe', HERE / 'ChatBridgeReturn.TestHost.exe')]:
            temporary = output.with_name(output.stem + '.' + uuid.uuid4().hex + '.exe')
            subprocess.run(arguments + ['/target:' + target, '/win32icon:' + str(icon), '/out:' + str(temporary)] + resource_args + sources, check=True)
            atomic_bytes(output, temporary.read_bytes())
            temporary.unlink()
        for source in resources:
            atomic_bytes(ADDON / source.name, source.read_bytes())
    archive = SHARE.with_name(SHARE.name + '.' + uuid.uuid4().hex + '.new')
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as output:
        for name in ('LB_Allods_ChatBridge.exe',):
            output.write(PACKAGE / name, name)
    atomic_bytes(SHARE, archive.read_bytes())
    archive.unlink()
    print(PACKAGE)
    print(SHARE)


if __name__ == '__main__':
    main()
