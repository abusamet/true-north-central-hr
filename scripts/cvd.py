import json, math
exec(open('scripts/build_tokens.py').read().split("NAVY = ")[0])
T=json.load(open('tokens.json')); SL=T['sem_light']

# Vienot 1999 LMS simulation for dichromacy
def rgb2lms(r,g,b):
    R,G,B=srgb_to_lin(r),srgb_to_lin(g),srgb_to_lin(b)
    return (17.8824*R+43.5161*G+4.1193*B,
            3.4557*R+27.1554*G+3.8671*B,
            0.02996*R+0.18431*G+1.4670*B)
def lms2rgb(L,M,S):
    R= 0.0809*L-0.1305*M+0.1167*S
    G=-0.0102*L+0.0540*M-0.1136*S
    B=-0.0004*L-0.0041*M+0.6935*S
    return lin_to_srgb(R),lin_to_srgb(G),lin_to_srgb(B)
def sim(hx,kind):
    L,M,S=rgb2lms(*hex_to_rgb(hx))
    if kind=='prot': L=2.02344*M-2.52581*S
    elif kind=='deut': M=0.494207*L+1.24827*S
    else: S=-0.395913*L+0.801109*M
    return rgb_to_hex(*lms2rgb(L,M,S))

def lab(hx):
    return rgb_to_oklab(*hex_to_rgb(hx))
def dE(a,b):
    la,aa,ba=lab(a); lb,ab,bb=lab(b)
    return math.hypot(math.hypot(la-lb,aa-ab),ba-bb)*100

names=list(SL)
print('Semantic TEXT colours under simulated colour-vision deficiency')
print('(pairwise OKLab distance; <6 = likely confusable at a glance)\n')
for kind,label in (('none','normal vision'),('deut','deuteranopia'),('prot','protanopia'),('trit','tritanopia')):
    print(f'-- {label} --')
    cols={n:(SL[n]['text'] if kind=='none' else sim(SL[n]['text'],kind)) for n in names}
    print('   ', '  '.join(f'{n}:{cols[n]}' for n in names))
    worst=None
    for i in range(len(names)):
        for j in range(i+1,len(names)):
            d=dE(cols[names[i]],cols[names[j]])
            if worst is None or d<worst[0]: worst=(d,names[i],names[j])
            if d<6: print(f'    CONFUSABLE {names[i]} vs {names[j]}: dE {d:.1f}')
    print(f'    closest pair: {worst[1]} vs {worst[2]} dE {worst[0]:.1f}\n')
