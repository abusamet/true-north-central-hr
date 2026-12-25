import json, math
exec(open('scripts/build_tokens.py').read().split("NAVY = ")[0])
T=json.load(open('tokens.json'))
navy={int(k):v for k,v in T['navy'].items()}
gold={int(k):v for k,v in T['gold'].items()}
mint={int(k):v for k,v in T['mint'].items()}
neu ={int(k):v for k,v in T['neutral'].items()}

def row(label,fg,bg,req,kind='text'):
    c=contrast(fg,bg)
    ok='PASS' if c>=req else 'FAIL'
    return (label,fg,bg,round(c,2),req,kind,ok)

rows=[]
W=neu[0]
# --- light mode text ---
rows+=[row('Body text on page',neu[900],neu[50],4.5),
       row('Body text on card',neu[900],W,4.5),
       row('Secondary text on card',neu[700],W,4.5),
       row('Muted text on card',neu[600],W,4.5),
       row('Muted text on page tint',neu[600],neu[100],4.5),
       row('Heading navy on card',navy[900],W,4.5),
       row('Link navy-700 on card',navy[700],W,4.5)]
# --- buttons ---
rows+=[row('Primary btn: white on navy-900','#ffffff',navy[900],4.5),
       row('Primary btn hover: white on navy-800','#ffffff',navy[800],4.5),
       row('Secondary btn: navy-900 on navy-50',navy[900],navy[50],4.5),
       row('Gold fill: navy-900 on gold-500',navy[900],gold[500],4.5),
       row('Gold fill hover: navy-900 on gold-400',navy[900],gold[400],4.5)]
# --- the prohibited pairs ---
rows+=[row('PROHIBITED gold-500 text on white',gold[500],W,4.5),
       row('PROHIBITED white text on gold-500','#ffffff',gold[500],4.5)]
# --- gold as text where it must work ---
rows+=[row('Gold-700 text on white',gold[700],W,4.5),
       row('Gold-600 text on white',gold[600],W,4.5),
       row('Gold-500 KEY NUMBER on navy-900',gold[500],navy[900],4.5),
       row('Gold-400 KEY NUMBER on navy-900',gold[400],navy[900],4.5)]
# --- focus ring: WCAG 2.2 non-text contrast 3:1 ---
rows+=[row('Focus ring gold-500 on white',gold[500],W,3.0,'non-text'),
       row('Focus ring gold-600 on white',gold[600],W,3.0,'non-text'),
       row('Focus ring gold-700 on white',gold[700],W,3.0,'non-text'),
       row('Focus ring gold-500 on navy-900',gold[500],navy[900],3.0,'non-text'),
       row('Focus ring gold-400 on navy-900',gold[400],navy[900],3.0,'non-text')]
# --- borders / non-text ---
rows+=[row('Input border on white',neu[300],W,3.0,'non-text'),
       row('Input border neu-400 on white',neu[400],W,3.0,'non-text'),
       row('Hairline divider on white',neu[200],W,3.0,'non-text')]
# --- dark mode ---
D=navy[950]
rows+=[row('DARK body text navy-100 on navy-950',navy[100],D,4.5),
       row('DARK secondary navy-200 on navy-950',navy[200],D,4.5),
       row('DARK muted navy-400 on navy-950',navy[400],D,4.5),
       row('DARK body on elevated navy-900',navy[100],navy[900],4.5),
       row('DARK gold-500 accent on navy-950',gold[500],D,4.5),
       row('DARK gold-400 accent on navy-950',gold[400],D,4.5),
       row('DARK primary btn navy-900 on gold-500',navy[900],gold[500],4.5),
       row('DARK input border navy-700 on navy-950',navy[700],D,3.0,'non-text'),
       row('DARK focus ring gold-400 on navy-950',gold[400],D,3.0,'non-text')]
# --- print: true black on white ---
rows+=[row('PRINT black on white','#000000','#ffffff',4.5)]

for name,s in T['sem_light'].items():
    rows.append(row(f'{name} text on {name} bg (light)',s['text'],s['bg'],4.5))
    rows.append(row(f'{name} border on white (light)',s['border'],W,3.0,'non-text'))
for name,s in T['sem_dark'].items():
    rows.append(row(f'{name} text on {name} bg (dark)',s['text'],s['bg'],4.5))

fails=[r for r in rows if r[6]=='FAIL' and not r[0].startswith('PROHIBITED')]
print(f'{len(rows)} pairs checked, {len(fails)} unexpected failures\n')
for r in rows:
    flag = '  <-- ' + ('EXPECTED FAIL' if r[0].startswith('PROHIBITED') else 'FAIL') if r[6]=='FAIL' else ''
    print(f'{r[0]:44s} {r[1]} on {r[2]}  {r[3]:6.2f}:1  need {r[4]}  {r[5]:8s}{flag}')
json.dump(rows, open('contrast.json','w'), indent=1)
