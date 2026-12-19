"""Deterministic neutral DXT5 artwork for the game's themed nine-slice layers.

Only geometric pixels are generated here. No game, player data, image package
or network service is needed. The binary envelope matches the existing local
UITexture resources: zlib, one little-endian mip offset/length pair, DXT5 data.
"""
from pathlib import Path
import argparse
import math
import struct
import zlib
import xml.etree.ElementTree as ET

# The game requires nonzero tiled centers to be powers of two >= 32.
# Use the same padded/real-size contract as the official MainFrame texture:
# an 80px logical shape (8+64+8) stored in a power-of-two 128px DXT5 image.
# AOUIEditor ignores MiddleX/Y while drawing, so its preview alone cannot
# detect invalid 16px centers that can leave large game panels unfilled.
SLICE_EDGE = 8
SLICE_MIDDLE = 64
REAL_SIZE = SLICE_EDGE*2+SLICE_MIDDLE
SIZE = 128
NAMES = ('ModernFrame', 'ModernButton', 'ModernFill')
SKIN_ART_NAMES = ('GildedFrame', 'ObsidianFrame', 'HudSurface')


def _inside(x, y, inset=0, radius=6):
    """Rounded rectangle coverage; coordinates refer to pixel sample centers."""
    if x < inset or y < inset or x >= REAL_SIZE-inset or y >= REAL_SIZE-inset:
        return False
    cx = min(max(x, inset+radius), REAL_SIZE-inset-radius)
    cy = min(max(y, inset+radius), REAL_SIZE-inset-radius)
    return (x-cx)**2+(y-cy)**2 <= radius**2


def _pixels(name):
    pixels = []
    for y in range(SIZE):
        for x in range(SIZE):
            outer = inner = inner2 = inner3 = 0
            for sy in range(4):
                for sx in range(4):
                    px, py = x+(sx+.5)/4, y+(sy+.5)/4
                    outer += _inside(px, py)
                    inner += _inside(px, py, 1, 5)
                    if name == 'GildedFrame':
                        inner2 += _inside(px, py, 2.6, 4.2)
                        inner3 += _inside(px, py, 3.6, 3.4)
            if name == 'ModernFrame':
                alpha, grey = round(255*(outer-inner)/16), 255
            elif name == 'ModernButton':
                alpha = round(255*outer/16)
                # A bright fine rim and a quiet solid center accept Color tint
                # without baking any particular theme into the texture.
                grey = round((255*(outer-inner)+176*inner)/outer) if outer else 255
            elif name == 'GildedFrame':
                # Double gilded filigree border with subtle corner diamonds
                # inside the 8px nine-slice corner region and transparent center.
                rim_outer = outer - inner
                rim_inner = inner2 - inner3
                corner_accent = 0
                if x < REAL_SIZE and y < REAL_SIZE:
                    dx = min(x, REAL_SIZE - 1 - x)
                    dy = min(y, REAL_SIZE - 1 - y)
                    if 2 <= dx <= 6 and 2 <= dy <= 6 and abs(dx - dy) <= 1 and (dx + dy) <= 9:
                        corner_accent = 14
                cov = min(16, rim_outer + round(rim_inner * 0.65) + corner_accent)
                alpha = round(255 * cov / 16)
                # Warm gilded highlight at top, richer antique gold on inner rim.
                if rim_outer >= rim_inner and rim_outer > 0:
                    grey = 255 if y < SLICE_EDGE else 224
                elif corner_accent > 0:
                    grey = 248
                else:
                    grey = 186
            elif name == 'ObsidianFrame':
                # Crisp modern 1px rim with a soft top-edge specular highlight.
                alpha = round(255*(outer-inner)/16)
                grey = 255 if y < SLICE_EDGE else 196
            elif name == 'HudSurface':
                # Translucent smoked glass surface with gentle top-bar reinforcement.
                alpha = round((212 if y < SLICE_EDGE else 178) * outer / 16)
                grey = 255
            else:
                alpha, grey = round(255*outer/16), 255
            pixels.append((grey, grey, grey, alpha))
    return pixels


def _rgb565(rgb):
    r, g, b = rgb[:3]
    return (round(r*31/255)<<11) | (round(g*63/255)<<5) | round(b*31/255)


def _rgb888(value):
    r, g, b = (value>>11)&31, (value>>5)&63, value&31
    return (r*255//31, g*255//63, b*255//31)


def _colors(first, second):
    a, b = _rgb888(first), _rgb888(second)
    return (a, b, tuple((2*x+y)//3 for x, y in zip(a, b)),
            tuple((x+2*y)//3 for x, y in zip(a, b)))


def _encode(pixels):
    data = bytearray()
    # Fixed alpha endpoints make fully empty, solid and antialiased blocks
    # use the same standard eight-entry DXT5 palette.
    alphas = (255, 0, 218, 182, 145, 109, 72, 36)
    for block_y in range(0, SIZE, 4):
        for block_x in range(0, SIZE, 4):
            block = [pixels[(block_y+y)*SIZE+block_x+x] for y in range(4) for x in range(4)]
            alpha_bits = sum(min(range(8), key=lambda n: abs(alphas[n]-pixel[3])) << (3*i)
                             for i, pixel in enumerate(block))
            data.extend(bytes((255, 0))+alpha_bits.to_bytes(6, 'little'))
            visible = [p for p in block if p[3]] or [(255, 255, 255, 0)]
            first = _rgb565(max(visible, key=lambda p: sum(p[:3])))
            second = _rgb565(min(visible, key=lambda p: sum(p[:3])))
            if first == second:
                second = 0 if first else 1
            palette = _colors(first, second)
            color_bits = sum(min(range(4), key=lambda n: sum((palette[n][c]-pixel[c])**2 for c in range(3))) << (2*i)
                             for i, pixel in enumerate(block))
            data.extend(struct.pack('<HHI', first, second, color_bits))
    assert len(data) == SIZE*SIZE
    return zlib.compress(struct.pack('<II', 0, len(data))+data, 9)


def _decode(binary):
    """Small independent decoder used to check the generated asset contract."""
    raw = zlib.decompress(binary)
    assert struct.unpack('<II', raw[:8]) == (0, SIZE*SIZE)
    assert len(raw) == 8+SIZE*SIZE
    pixels = [None]*(SIZE*SIZE)
    at = 8
    for block_y in range(0, SIZE, 4):
        for block_x in range(0, SIZE, 4):
            a, b = raw[at:at+2]
            if a > b:
                alphas = (a, b)+tuple(((7-i)*a+i*b)//7 for i in range(1, 7))
            else:
                alphas = (a, b)+tuple(((5-i)*a+i*b)//5 for i in range(1, 5))+(0, 255)
            alpha_bits = int.from_bytes(raw[at+2:at+8], 'little')
            first, second, color_bits = struct.unpack('<HHI', raw[at+8:at+16])
            colors = _colors(first, second)
            for i in range(16):
                rgb = colors[(color_bits>>(2*i))&3]
                alpha = alphas[(alpha_bits>>(3*i))&7]
                pixels[(block_y+i//4)*SIZE+block_x+i%4] = rgb+(alpha,)
            at += 16
    return pixels


def generate_modern_art(destination, write_bytes, write_text):
    """Write neutral 80px-in-128px DXT5 resources via callbacks accepting (Path, content)."""
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    for name in NAMES + SKIN_ART_NAMES:
        binary_name = name+'.(UITexture).bin'
        binary = _encode(_pixels(name))
        write_bytes(destination/binary_name, binary)
        write_text(destination/(name+'.(UITexture).xdb'),
                   '<?xml version="1.0" encoding="UTF-8"?><UITexture>'
                   '<mipSW>-1</mipSW><mipsNumber>1</mipsNumber><generateMipChain>false</generateMipChain>'
                   '<type>DXT5</type><width>'+str(SIZE)+'</width><height>'+str(SIZE)+'</height>'
                   '<realWidth>'+str(REAL_SIZE)+'</realWidth><realHeight>'+str(REAL_SIZE)+'</realHeight>'
                   '<disableLODControl>false</disableLODControl><alphaTex>true</alphaTex>'
                   '<binaryFileSize>'+str(len(binary))+'</binaryFileSize><binaryFile href="'+binary_name+'"/>'
                   '<wrap>false</wrap></UITexture>')
        write_text(destination/(name+'.(UISingleTexture).xdb'),
                   '<?xml version="1.0" encoding="UTF-8"?><UISingleTexture><singleTexture href="'+
                   name+'.(UITexture).xdb"/></UISingleTexture>')
    validate_modern_art(destination)


def validate_modern_art(destination):
    """Decode, inspect alpha/contrast and resolve every generated XDB link."""
    destination = Path(destination)
    for name in NAMES + SKIN_ART_NAMES:
        binary = (destination/(name+'.(UITexture).bin')).read_bytes()
        texture = ET.parse(destination/(name+'.(UITexture).xdb')).getroot()
        assert texture.findtext('type') == 'DXT5'
        assert int(texture.findtext('binaryFileSize')) == len(binary)
        assert all(texture.findtext(n) == str(SIZE) for n in ('width', 'height'))
        assert all(texture.findtext(n) == str(REAL_SIZE) for n in ('realWidth', 'realHeight'))
        for suffix in ('.(UITexture).xdb', '.(UISingleTexture).xdb'):
            for node in ET.parse(destination/(name+suffix)).iter():
                ref = node.get('href')
                assert not ref or (destination/ref).is_file()
        pixels = _decode(binary)
        sample = lambda x, y: pixels[y*SIZE+x]
        assert sample(0, 0)[3] == 0, name+' lost its transparent rounded corner'
        assert all(sample(x, y)[3] == 0 for y in range(SIZE) for x in range(SIZE)
                   if x >= REAL_SIZE or y >= REAL_SIZE), name+' has visible power-of-two padding'
        if name == 'HudSurface':
            assert 100 <= sample(REAL_SIZE//2, REAL_SIZE//2)[3] <= 230, 'hud surface lost its translucent center'
            assert sample(REAL_SIZE//2, 0)[3] > 0 and sample(REAL_SIZE-1, REAL_SIZE//2)[3] > 0, 'hud surface lost its visible edges'
            assert any(0 < p[3] < 255 for p in pixels), name+' lost edge antialiasing'
            continue
        assert sample(REAL_SIZE-1, REAL_SIZE//2)[3] == 255, name+' lost its right edge'
        assert sample(REAL_SIZE//2, REAL_SIZE-1)[3] == 255, name+' lost its bottom edge'
        assert sample(REAL_SIZE//2, 0)[3] == 255, name+' lost its visible top edge'
        assert any(0 < p[3] < 255 for p in pixels), name+' lost edge antialiasing'
        if name in ('ModernFrame', 'ObsidianFrame', 'GildedFrame'):
            assert sample(REAL_SIZE//2, REAL_SIZE//2)[3] == sample(8, 8)[3] == 0, name+' center is opaque'
            if name == 'ModernFrame':
                assert sample(REAL_SIZE//2, 1)[3] == 0, 'frame rim exceeds one design pixel'
                assert sample(REAL_SIZE//2, 0)[:3] == (255, 255, 255), 'frame tint base is not white'
        else:
            assert sample(REAL_SIZE//2, REAL_SIZE//2)[3] == 255, name+' center is not solid'
            if name == 'ModernButton':
                assert max(sample(REAL_SIZE//2, REAL_SIZE//2)[:3])-min(sample(REAL_SIZE//2, REAL_SIZE//2)[:3]) <= 4, 'button base is not neutral'
                assert 168 <= sample(REAL_SIZE//2, REAL_SIZE//2)[0] <= 184, 'button center tone changed'
                assert sample(REAL_SIZE//2, 0)[0] > sample(REAL_SIZE//2, REAL_SIZE//2)[0]+50, 'button rim lacks contrast'
            else:
                assert sample(REAL_SIZE//2, REAL_SIZE//2) == (255, 255, 255, 255), 'fill tint base is not white'
    return True


def _main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    generate_modern_art(args.destination, lambda p, b: p.write_bytes(b),
                        lambda p, t: p.write_text(t, encoding='utf-8'))
    print('PASS: three neutral 80px DXT5 assets (128px padded, valid 64px tile centers), transparent corners/frame center, solid button/fill, fine rim, antialiasing and XDB links')


if __name__ == '__main__':
    _main()
