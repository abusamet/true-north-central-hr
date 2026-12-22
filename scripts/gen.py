import math, json
exec(open('scripts/build_tokens.py').read().split("NAVY = ")[0])

NAVY='#0a1f44'; GOLD='#c9a227'
NL,NC,NH = oklch(NAVY)
GL,GC,GH = oklch(GOLD)

def in_gamut(L,C,H):
    A=C*math.cos(math.radians(H)); B=C*math.sin(math.radians(H))
    l_=L+0.3963377774*A+0.2158037573*B
    m_=L-0.1055613458*A-0.0638541728*B
    s_=L-0.0894841775*A-1.2914855480*B
    l,m,s=l_**3,m_**3,s_**3
    R=+4.0767416621*l-3.3077115913*m+0.2309699292*s
    G=-1.2684380046*l+2.6097574011*m-0.3413193965*s
    Bq=-0.0041960863*l-0.7034186147*m+1.7076147010*s
    return all(-0.001<=v<=1.001 for v in (R,G,Bq))

def fit(L,C,H):
    if in_gamut(L,C,H): return from_oklch(L,C,H)
    lo,hi=0.0,C
    for _ in range(40):
        mid=(lo+hi)/2
        if in_gamut(L,mid,H): lo=mid
        else: hi=mid
    return from_oklch(L,lo,H)

# L ladders: brand hex pinned at navy-900 and gold-500
NAVY_L={50:0.970,100:0.935,200:0.875,300:0.800,400:0.715,500:0.620,
        600:0.520,700:0.420,800:0.330,900:NL,950:0.175}
NAVY_W={50:0.18,100:0.30,200:0.48,300:0.66,400:0.82,500:0.95,
        600:1.05,700:1.10,800:1.08,900:1.00,950:0.90}
GOLD_L={50:0.975,100:0.945,200:0.895,300:0.828,400:0.778,500:GL,
        600:0.645,700:0.545,800:0.445,900:0.345}
GOLD_W={50:0.14,100:0.26,200:0.46,300:0.70,400:0.86,500:1.00,
        600:1.00,700:0.96,800:0.88,900:0.78}
# neutrals: navy-tinted, very low chroma
NEU_L={0:1.000,50:0.985,100:0.962,200:0.925,300:0.868,400:0.760,500:0.640,
       600:0.530,700:0.430,800:0.335,900:0.248,950:0.180}
NEU_C=0.0085

navy={k: (NAVY if k==900 else fit(v, NC*NAVY_W[k], NH)) for k,v in NAVY_L.items()}
gold={k: (GOLD if k==500 else fit(v, GC*GOLD_W[k], GH)) for k,v in GOLD_L.items()}
neu ={k: ('#ffffff' if k==0 else fit(v, NEU_C*(1.0 if 0.2<v<0.95 else 0.5), NH)) for k,v in NEU_L.items()}

# semantic hues chosen to sit beside navy/gold without colliding with gold (H~90)
SEM={'success':152.0,'warning':62.0,'danger':27.0,'info':245.0}
SEMC={'success':0.115,'warning':0.135,'danger':0.155,'info':0.120}

def pick_text(H,C,bg,target=5.5,dark=False):
    """lightest (in light mode) / darkest (in dark mode) step still clearing target,
    so the hue survives instead of collapsing to near-black."""
    if not dark:
        rng = [x/1000 for x in range(700,199,-5)]   # light -> dark
    else:
        rng = [x/1000 for x in range(420,961,5)]    # dark  -> light
    for L in rng:
        c = fit(L,C,H)
        if contrast(c,bg)>=target: return c
    return fit(0.28 if not dark else 0.94, C, H)

sem_light={}; sem_dark={}
for name,H in SEM.items():
    C=SEMC[name]
    bg_l = fit(0.965, C*0.22, H)
    bd_l = fit(0.855, C*0.55, H)
    tx_l = pick_text(H,C,bg_l,5.2,dark=False)
    sem_light[name]={'bg':bg_l,'border':bd_l,'text':tx_l}
    bg_d = fit(0.285, C*0.42, H)
    bd_d = fit(0.420, C*0.70, H)
    tx_d = pick_text(H,C,bg_d,5.2,dark=True)
    sem_dark[name]={'bg':bg_d,'border':bd_d,'text':tx_d}

out={'navy':navy,'gold':gold,'neutral':neu,'sem_light':sem_light,'sem_dark':sem_dark}
json.dump(out, open('tokens.json','w'), indent=2)

for label,d in (('NAVY',navy),('GOLD',gold),('NEUTRAL',neu)):
    print(label, ' '.join(f'{k}:{v}' for k,v in d.items()))
print()
for name in SEM:
    l,d=sem_light[name],sem_dark[name]
    print(f"{name:8s} light bg{l['bg']} bd{l['border']} tx{l['text']} ({contrast(l['text'],l['bg']):.2f}:1)"
          f"  dark bg{d['bg']} bd{d['border']} tx{d['text']} ({contrast(d['text'],d['bg']):.2f}:1)")
