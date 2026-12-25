import math, json

# ---------- color conversion ----------
def srgb_to_lin(c):
    c = c/255.0
    return c/12.92 if c <= 0.04045 else ((c+0.055)/1.055)**2.4

def lin_to_srgb(c):
    c = max(0.0, min(1.0, c))
    v = 12.92*c if c <= 0.0031308 else 1.055*(c**(1/2.4)) - 0.055
    return round(max(0.0, min(1.0, v))*255)

def hex_to_rgb(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i+2], 16) for i in (0,2,4))

def rgb_to_hex(r,g,b):
    return '#%02x%02x%02x' % (r,g,b)

def rgb_to_oklab(r,g,b):
    R,G,B = srgb_to_lin(r), srgb_to_lin(g), srgb_to_lin(b)
    l = 0.4122214708*R + 0.5363325363*G + 0.0514459929*B
    m = 0.2119034982*R + 0.6806995451*G + 0.1073969566*B
    s = 0.0883024619*R + 0.2817188376*G + 0.6299787005*B
    l_,m_,s_ = l**(1/3) if l>0 else 0, m**(1/3) if m>0 else 0, s**(1/3) if s>0 else 0
    L = 0.2104542553*l_ + 0.7936177850*m_ - 0.0040720468*s_
    A = 1.9779984951*l_ - 2.4285922050*m_ + 0.4505937099*s_
    Bb= 0.0259040371*l_ + 0.7827717662*m_ - 0.8086757660*s_
    return L, A, Bb

def oklab_to_rgb(L,A,Bb):
    l_ = L + 0.3963377774*A + 0.2158037573*Bb
    m_ = L - 0.1055613458*A - 0.0638541728*Bb
    s_ = L - 0.0894841775*A - 1.2914855480*Bb
    l,m,s = l_**3, m_**3, s_**3
    R = +4.0767416621*l - 3.3077115913*m + 0.2309699292*s
    G = -1.2684380046*l + 2.6097574011*m - 0.3413193965*s
    B = -0.0041960863*l - 0.7034186147*m + 1.7076147010*s
    return lin_to_srgb(R), lin_to_srgb(G), lin_to_srgb(B)

def oklch(h):
    L,A,B = rgb_to_oklab(*hex_to_rgb(h))
    C = math.hypot(A,B); H = math.degrees(math.atan2(B,A)) % 360
    return L,C,H

def from_oklch(L,C,H):
    A = C*math.cos(math.radians(H)); B = C*math.sin(math.radians(H))
    return rgb_to_hex(*oklab_to_rgb(L,A,B))

def rel_lum(h):
    r,g,b = hex_to_rgb(h)
    return 0.2126*srgb_to_lin(r) + 0.7152*srgb_to_lin(g) + 0.0722*srgb_to_lin(b)

def contrast(h1,h2):
    a,b = rel_lum(h1), rel_lum(h2)
    hi,lo = max(a,b), min(a,b)
    return (hi+0.05)/(lo+0.05)

NAVY = '#0a1428'
GOLD = '#ffc247'
for name,hx in (('NAVY',NAVY),('GOLD',GOLD)):
    L,C,H = oklch(hx)
    print(f'{name} {hx}  OKLCH L={L:.4f} C={C:.4f} H={H:.1f}  relLum={rel_lum(hx):.5f}')

print()
print('white-on-navy  %.2f:1' % contrast('#ffffff', NAVY))
print('navy-on-white  %.2f:1' % contrast(NAVY, '#ffffff'))
print('gold-on-white  %.2f:1' % contrast(GOLD, '#ffffff'))
print('navy-on-gold   %.2f:1' % contrast(NAVY, GOLD))
print('gold-on-navy   %.2f:1' % contrast(GOLD, NAVY))
print('white-on-gold  %.2f:1' % contrast('#ffffff', GOLD))
