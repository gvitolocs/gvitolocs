# Draws every card of the profile README into src/: the hand-made ones (hero, links, ecosystem, terminal, workflow) and
# the ones from live GitHub data (stats, heatmap, months). Run: GH_TOKEN=... python draw.py && python build.py (build.py
# embeds the fonts). A GitHub Action runs both every night, so the numbers stay current.
# For local runs without an API token: GH_CAL_JSON=path/to/calendar.json python draw.py
import base64, datetime as dt, json, math, os, subprocess, urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

# ---- Hatsune Miku light blue palette ---------------------------------------------------------------
BG, DOT, SURF, BORDER, SOFT = '#0b1214', '#162428', '#111c20', '#1f343a', '#27424a'
TXT, TXT2, MUT, SUB = '#eef9f8', '#b4d1d0', '#7ea3a3', '#5e8384'
AC, INK, INK2 = '#5ce1e6', '#071618', '#0d5f64'
HEAT = ['#142024', '#164246', '#1e7176', '#2aa8ad', '#5ce1e6']
HEAT_FG = [SOFT, TXT, TXT, TXT, INK]

HEAD = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{a}">
<style>
/*FONTS*/
.s{{font-family:'SG',-apple-system,'Segoe UI',Helvetica,Arial,sans-serif}}
.m{{font-family:'JB',ui-monospace,SFMono-Regular,Menlo,monospace}}
.up{{animation:up .7s cubic-bezier(.2,.8,.2,1) both}}
@keyframes up{{from{{opacity:0;transform:translateY(12px)}}}}
{css}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}
</style>
'''
DOTS = f'<defs><pattern id="g" width="22" height="22" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1.2" fill="{DOT}"/></pattern></defs>'


def card(w_, h_):
    return (f'<rect width="{w_}" height="{h_}" rx="22" fill="{BG}"/>'
            f'<rect width="{w_}" height="{h_}" rx="22" fill="url(#g)"/>'
            f'<rect x=".5" y=".5" width="{w_-1}" height="{h_-1}" rx="21.5" fill="none" stroke="{BORDER}"/>')


# ---- exact text metrics ---------------------------------------------------------------------------
# Widths come from the real outlines (instantiated at the target weight, since both fonts are variable),
# so pills, chips and tiles are sized to their content instead of guessed from character counts.
_FONTS, _UP = {}, {'SG': 'SchibstedGrotesk.woff2', 'JB': 'JetBrainsMono.woff2'}


def _face(kind, weight):
    key = (kind, weight)
    if key not in _FONTS:
        f = TTFont(os.path.join('fonts', _UP[kind]))
        axis = f['fvar'].axes[0]
        if weight and weight != axis.defaultValue:
            f = instancer.instantiateVariableFont(f, {axis.axisTag: min(max(weight, axis.minValue), axis.maxValue)}, updateFontNames=False)
        cmap, hmtx = f.getBestCmap(), f['hmtx']
        upem = f['head'].unitsPerEm
        _FONTS[key] = {c: hmtx[g][0] / upem for c, g in ((c, cmap.get(ord(c))) for c in map(chr, range(32, 0x2122))) if g}
    return _FONTS[key]


def tw(text, kind='SG', size=16, weight=400, ls=0.0):
    """Advance width of `text` in px. Kerning is ignored on purpose: it only ever shrinks the run,
    so this figure is an upper bound and nothing measured with it can overlap or clip."""
    adv = _face(kind, weight)
    pen = sum(adv.get(c, adv[' ']) for c in text) * size
    return max(0.0, pen - ls) + ls * len(text)


def fit(text, kind, size, weight, avail, ls=0.0):
    """Largest size at or below `size` that keeps `text` inside `avail` px."""
    w_ = tw(text, kind, size, weight, ls)
    return (size, w_) if w_ <= avail else (size * avail / w_, tw(text, kind, size * avail / w_, weight, ls))


def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def clip(text, avail, kind='SG', size=16, weight=400, ls=0.0):
    """Guard against a string that would still run past the card edge after `fit`."""
    while len(text) > 3 and tw(text, kind, size, weight, ls) > avail:
        text = text[:-3].rstrip() + '...'
    return text


CREST = f'''<path d="M46 18 H154 V122 C154 152 130 170 100 182 C70 170 46 152 46 122 Z" fill="none" stroke="{TXT}" stroke-width="9"/>
<clipPath id="crin"><path d="M62 34 H138 V120 C138 142 121 156 100 165 C79 156 62 142 62 120 Z"/></clipPath>
<g clip-path="url(#crin)"><rect x="62" y="34" width="38" height="10" fill="{AC}"/><rect x="100" y="34" width="38" height="10" fill="{TXT}"/>
<path d="M96 52 H72 V140 H96 V100 H84" fill="none" stroke="{TXT}" stroke-width="12" stroke-linejoin="miter"/>
<path d="M106 52 L118 140 L130 52" fill="none" stroke="{TXT}" stroke-width="12" stroke-linejoin="miter"/></g>'''


def w(name, s):
    os.makedirs('src', exist_ok=True)
    ET.fromstring(s)  # fail loudly on an unbalanced tag or an unescaped &
    open(f'src/{name}.svg', 'w').write(s)


# ---- project / university marks -------------------------------------------------------------------
# Every logo goes into an <image> as a base64 data URI of the untouched file: its own colours are never
# retouched, and because a data URI is an isolated document its ids and <style> rules cannot collide with
# the ids, classes or CSS of the card around it.
def icon(name):
    raw = open(os.path.join('icons', name), 'rb').read()
    return f'data:{"image/svg+xml" if name.endswith(".svg") else "image/png"};base64,{base64.b64encode(raw).decode()}'


# ---- hero -----------------------------------------------------------------------------------------
NAME = 'Giuseppe'
chips = [('systems & full-stack', 1), ('Pokoin founder', 0), ('Verus · Kani · TLA+', 0)]
cx, cs = 208, []
for i, (t, hot) in enumerate(chips):
    cw = tw(t, 'JB', 14) + 30
    cs.append(f'<g class="up" style="animation-delay:{.45 + i*.08:.2f}s"><rect x="{cx:.0f}" y="214" width="{cw:.0f}" height="36" rx="18" '
              f'fill="{AC if hot else SURF}" stroke="{AC if hot else SOFT}"/>'
              f'<text x="{cx + 15:.1f}" y="237" class="m" font-size="14" fill="{INK if hot else TXT}">{esc(t)}</text></g>')
    cx += cw + 12

hx, hy, hsize, hls = 206, 118, 68, -2.4
greet = "Hi, I'm"
gw = tw(greet, 'SG', hsize, 800, hls)
px = hx + gw + 18
pad = 20
pill_w = tw(NAME, 'SG', hsize, 800, hls) + pad * 2
sub = 'Computer Engineering MSc in Aarhus. Building Pokoin, LucinaOS & verified Rust systems.'
ssize, _ = fit(sub, 'SG', 23, 400, 920)
sub = clip(sub, 920, 'SG', ssize, 400)
stamp = 'gvitolo.me'
stx, stw = 1043, tw(stamp, 'JB', 19, 700) + 56

hero_aria = f"Hi, I'm {NAME}. Computer Engineering MSc in Aarhus. Building Pokoin, LucinaOS and verified Rust systems."
w('hero', HEAD.format(w=1200, h=300, a=esc(hero_aria),
  css='.st{transform-box:fill-box;transform-origin:center;animation:st .6s cubic-bezier(.34,1.56,.64,1) .7s both}@keyframes st{from{opacity:0;transform:rotate(-14deg) scale(.6)}}')
  + DOTS + card(1200, 300) + f'''
<g class="up" transform="translate(40,52) scale(.72)">{CREST}</g>
<text x="{hx}" y="{hy}" class="s up" font-size="{hsize}" font-weight="800" letter-spacing="{hls}" fill="{TXT}" style="animation-delay:.1s">{esc(greet)}</text>
<rect x="{px:.1f}" y="60" width="{pill_w:.1f}" height="76" rx="12" fill="{AC}" class="up" style="animation-delay:.2s"/>
<text x="{px + pad:.1f}" y="{hy}" class="s up" font-size="{hsize}" font-weight="800" letter-spacing="{hls}" fill="{INK}" style="animation-delay:.2s">{NAME}</text>
<text x="208" y="176" class="s up" font-size="{ssize:.1f}" fill="{TXT2}" style="animation-delay:.3s">{esc(sub)}</text>
{''.join(cs)}
<g class="st"><g transform="rotate(-4 1040 70)"><rect x="{stx - stw / 2:.1f}" y="44" width="{stw:.1f}" height="50" rx="10" fill="{AC}"/><text x="{stx}" y="76" class="m" font-size="19" font-weight="700" fill="{INK}" text-anchor="middle">{stamp}</text></g></g>
</svg>''')

# ---- link buttons ---------------------------------------------------------------------------------
BTNS = [('btn-site', 'gvitolo.me', '', 1), ('btn-pokoin', 'pokoin.com', 'marketplace', 0),
        ('btn-linkedin', 'LinkedIn', 'gvitolocs', 0), ('btn-hypemeter', 'Hypemeter', 'live app', 0)]
for name, label, bsub, hot in BTNS:
    lw = tw(label, 'JB', 17, 700)
    subw = tw(bsub, 'JB', 14, 400) + 14 if bsub else 0
    bw = int(round(lw + subw + 44))
    fg, bg, bd = (INK, AC, AC) if hot else (TXT, SURF, SOFT)
    sc = INK2 if hot else MUT
    tsp = f'<tspan font-weight="400" fill="{sc}" font-size="14" dx="14">{esc(bsub)}</tspan>' if bsub else ''
    w(name, HEAD.format(w=bw, h=46, a=esc(label + (' ' + bsub if bsub else '')), css='') + f'''<rect x="1" y="1" width="{bw-2}" height="44" rx="12" fill="{bg}" stroke="{bd}"/>
<text x="22" y="29" class="m" font-size="17" font-weight="700" fill="{fg}">{esc(label)}{tsp}</text>
</svg>''')

# ---- ecosystem: six marks, colours exactly as supplied (1200x236) ---------------------------------
ECO = [('Pokoin', 'marketplace', 'pokoin.svg'), ('Tmelnik', 'travel app', 'tmelnik-128.png'),
       ('LucinaNet', 'Rust browser', 'lucinanet.svg'), ('CardRails', 'card scanner', 'cardrails-favicon.svg'),
       ('CRAFT-IT4SD', 'EU Horizon', 'craftit-asterisk.svg'), ('Aarhus Univ.', 'CS & Eng MSc', 'au-original.png')]
EW, EY, IY = 170, 70, 86  # tile width, tile top, top of the 56px icon box (centre at IY+28)
ec_defs, ec = [], []
for i, (nm, sb, ic) in enumerate(ECO):
    tx = 48 + i * (EW + 16.8)
    mx = tx + EW / 2
    if ic == 'tmelnik-128.png':  # circular crest, clipped to its own circle
        mark = f'<image href="{icon(ic)}" x="{mx - 28}" y="{IY}" width="56" height="56" clip-path="url(#e{i})"/>'
        ec_defs.append(f'<clipPath id="e{i}"><circle cx="{mx}" cy="{IY + 28}" r="28"/></clipPath>')
    elif ic == 'au-original.png':  # dark navy mark on a light pill, so it keeps contrast on the dark card
        mark = (f'<rect x="{mx - 29}" y="{IY - 1}" width="58" height="58" rx="12" fill="{TXT}"/>'
                f'<image href="{icon(ic)}" x="{mx - 24}" y="{IY + 4}" width="48" height="48"/>')
    elif ic == 'pokoin.svg':  # 32x32 pixel coin, nearest-neighbour so the pixels stay square
        mark = f'<image href="{icon(ic)}" x="{mx - 28}" y="{IY}" width="56" height="56" style="image-rendering:pixelated"/>'
    else:
        mark = f'<image href="{icon(ic)}" x="{mx - 28}" y="{IY}" width="56" height="56"/>'
    nsz, _ = fit(nm, 'SG', 16, 800, EW - 16)
    ssz, _ = fit(sb, 'JB', 12, 400, EW - 16)
    ec.append(f'''<g class="up" style="animation-delay:{.1 + i*.07:.2f}s"><rect x="{tx:.1f}" y="{EY}" width="{EW}" height="132" rx="14" fill="{SURF}" stroke="{SOFT}"/>
{mark}
<text x="{mx:.1f}" y="{EY + 98}" class="s" font-size="{nsz:.1f}" font-weight="800" fill="{TXT}" text-anchor="middle">{esc(nm)}</text>
<text x="{mx:.1f}" y="{EY + 118}" class="m" font-size="{ssz:.1f}" fill="{MUT}" text-anchor="middle">{esc(sb)}</text></g>''')
eco_aria = 'Projects and affiliations: ' + ', '.join(f'{n} ({s})' for n, s, _ in ECO)
w('ecosystem', HEAD.format(w=1200, h=236, a=esc(eco_aria), css='') + '<defs>' + ''.join(ec_defs) + '</defs>'
  + DOTS + card(1200, 236) + f'''
<text x="48" y="44" class="m up" font-size="14" font-weight="600" fill="{AC}" letter-spacing=".5">{esc(clip('ECOSYSTEM · PROJECTS & AFFILIATIONS', 900, 'JB', 14, 600, .5))}</text>
{''.join(ec)}
</svg>''')

# ---- terminal -------------------------------------------------------------------------------------
lines = [('$', 'whoami', 'p'), ('', f'{NAME.lower()}  ·  computer engineering msc  ·  builder', 'b'),
         ('', 'I build full-stack products and formally verify the core in Rust.', 'o'),
         ('$', 'cat now.txt', 'p'),
         ('→', 'founder of Pokoin (pokoin.com) — Rust, Axum, k3s & PostgreSQL', 'n'),
         ('→', 'building LucinaOS & Secretary — Rust OS, browser & verified crates', 'n'),
         ('→', 'full-stack dev on CRAFT-IT4SD at Aarhus University', 'n'),
         ('→', 'checking AI-written code with Verus, Kani & TLA+ before it ships', 'n')]
y, out = 112, []
for i, (p, t, k) in enumerate(lines):
    if k == 'p' and i:
        y += 12
    d = .4 + i * .35
    pc = AC if p == '$' else SUB
    tc = {'p': TXT, 'b': TXT, 'o': TXT2, 'n': TXT2}[k]
    fw = '700' if k in 'pb' else '400'
    out.append(f'<g class="ty" style="animation-delay:{d:.2f}s">' + (f'<text x="64" y="{y}" class="m" font-size="18" font-weight="700" fill="{pc}">{esc(p)}</text>' if p else '')
               + f'<text x="{90 if p else 64}" y="{y}" class="m" font-size="18" font-weight="{fw}" fill="{tc}">{esc(t)}</text></g>')
    y += 34
TH = y + 52
out.append(f'<g class="ty" style="animation-delay:{.4 + len(lines)*.35:.2f}s"><text x="64" y="{y + 12}" class="m" font-size="18" font-weight="700" fill="{AC}">$</text><rect x="90" y="{y - 3}" width="11" height="20" fill="{AC}" class="bl"/></g>')
term_aria = ('whoami: ' + NAME + ', computer engineering MSc and builder. Now: founder of Pokoin, building LucinaOS and Secretary, '
             'full-stack dev on CRAFT-IT4SD at Aarhus University, checking AI-written code with Verus, Kani and TLA+ before it ships.')
w('terminal', HEAD.format(w=1200, h=TH + 20, a=esc(term_aria),
  css='.ty{animation:ty .5s steps(18) both}@keyframes ty{from{clip-path:inset(0 100% 0 0)}}.bl{animation:bl 1.1s steps(1) infinite}@keyframes bl{50%{opacity:0}}')
  + DOTS + card(1200, TH + 20) + f'''
<rect x="24" y="24" width="1152" height="{TH - 28}" rx="14" fill="{SURF}" stroke="{BORDER}"/>
<circle cx="50" cy="52" r="6" fill="#ff6b6b"/><circle cx="70" cy="52" r="6" fill="{SOFT}"/><circle cx="90" cy="52" r="6" fill="{AC}"/>
<text x="600" y="57" class="m" font-size="14" fill="{SUB}" text-anchor="middle">gvitolocs@aarhus: ~</text>
<line x1="24" y1="76" x2="1176" y2="76" stroke="{BORDER}"/>
{''.join(out)}
</svg>''')

# ---- live GitHub numbers --------------------------------------------------------------------------
LOGIN = 'gvitolocs'
if os.environ.get('GH_CAL_JSON'):
    with open(os.environ['GH_CAL_JSON']) as fh:
        cal = json.load(fh)['data']['user']['contributionsCollection']['contributionCalendar']
else:
    token = os.environ.get('GH_TOKEN') or subprocess.run(['gh', 'auth', 'token'], capture_output=True, text=True).stdout.strip()
    q = '{ user(login:"%s"){ contributionsCollection{ contributionCalendar{ totalContributions weeks{ contributionDays{ date contributionCount } } } } } }' % LOGIN
    req = urllib.request.Request('https://api.github.com/graphql', json.dumps({'query': q}).encode(),
                                 {'Authorization': f'bearer {token}', 'User-Agent': 'profile-readme'})
    cal = json.load(urllib.request.urlopen(req))['data']['user']['contributionsCollection']['contributionCalendar']

weeks = [[(dt.date.fromisoformat(d['date']), d['contributionCount']) for d in wk['contributionDays']] for wk in cal['weeks']]
days = [d for wk in weeks for d in wk]
today = days[-1][0]
fmt = lambda n: f'{n:,}'
mon = lambda d: d.strftime('%b')

months = defaultdict(int)
for d, n in days:
    months[(d.year, d.month)] += n
full = {k: v for k, v in months.items() if k != (today.year, today.month)}
bk = max(full, key=full.get)
stamp_line = f'redrawn every night · {today.day} {today.strftime("%b %Y")}'

# stats: 3 tiles, each filled by its number and 2 short lines
yr = [(d, n) for d, n in days if d > today - dt.timedelta(days=365)]
bd_day, bd_n = max(yr, key=lambda x: x[1])
tiles = [(fmt(cal['totalContributions']), ['contributions in', 'the last year'], 1),
         (fmt(full[bk]), ['my most productive month,', dt.date(bk[0], bk[1], 1).strftime('%B %Y')], 0),
         (fmt(bd_n), ['my record for a single day,', f'{bd_day.day} {bd_day.strftime("%b %Y")}'], 0)]
ts = []
for i, (big, small, hot) in enumerate(tiles):
    tx = 48 + i * 376
    fg, sc = (INK, INK2) if hot else (TXT, MUT)
    l1, l2 = clip(small[0], 308, 'JB', 14), clip(small[1], 308, 'JB', 14)
    ts.append(f'''<g class="up" style="animation-delay:{.15 + i*.1:.2f}s"><rect x="{tx}" y="108" width="352" height="168" rx="16" fill="{AC if hot else SURF}" stroke="{AC if hot else BORDER}"/>
<text x="{tx+22}" y="182" class="s" font-size="{min(66, 66 * 308 / max(tw(big, "SG", 66, 800, -2.4), 1)):.1f}" font-weight="800" letter-spacing="-2.4" fill="{fg}">{big}</text>
<text x="{tx+22}" y="220" class="m" font-size="14" fill="{sc}">{esc(l1)}</text><text x="{tx+22}" y="242" class="m" font-size="14" fill="{sc}">{esc(l2)}</text></g>''')
stats_aria = f'On GitHub: {tiles[0][0]} contributions in the last year, {tiles[1][0]} in my most productive month, {tiles[2][0]} as my record for a single day.'
w('stats', HEAD.format(w=1200, h=316, a=esc(stats_aria), css='') + DOTS + card(1200, 316) + f'''
<text x="48" y="72" class="s up" font-size="34" font-weight="800" letter-spacing="-1" fill="{TXT}">On GitHub</text>
<text x="1152" y="70" class="m up" font-size="14" fill="{SUB}" text-anchor="end">{esc(stamp_line)}</text>
{''.join(ts)}
</svg>''')

# heatmap: the last 26 weeks, one cell per day with its count
last = weeks[-26:]
vals = sorted(n for wk in last for _, n in wk if n)
cut = [vals[int(len(vals) * f)] for f in (.25, .5, .75)] if vals else [1, 2, 3]


def shade(n):
    if not n:
        return HEAT[0], SOFT
    return HEAT[1 + sum(n > c for c in cut)], HEAT_FG[1 + sum(n > c for c in cut)]


cells, labels, seen = [], [], set()
for ci, wk in enumerate(last):
    x = 48 + ci * 42.4
    for d, n in wk:
        if d.month not in seen and (d.day <= 7 or ci == 0):
            seen.add(d.month)
            labels.append(f'<text x="{x:.1f}" y="112" class="m" font-size="14" fill="{MUT}">{mon(d)}</text>')
        y = 128 + ((d.weekday() + 1) % 7) * 42.4
        bg, fg = shade(n)
        cells.append(f'<g class="pop" style="animation-delay:{ci*.025:.3f}s"><rect x="{x:.1f}" y="{y:.1f}" width="38" height="38" rx="7" fill="{bg}"/>'
                     + (f'<text x="{x+19:.1f}" y="{y+24:.1f}" class="m" font-size="{12 if n < 100 else 11}" font-weight="600" fill="{fg}" text-anchor="middle">{n}</text>' if n else '')
                     + '</g>')
six = sum(n for wk in last for _, n in wk)
legend = ''.join(f'<rect x="{1000 + k*22}" y="453" width="16" height="16" rx="4" fill="{c}"/>' for k, c in enumerate(HEAT))
w('heatmap', HEAD.format(w=1200, h=490, a=esc(f'{fmt(six)} contributions in the last 6 months, shown per day.'),
  css='.pop{transform-box:fill-box;transform-origin:center;animation:pop .45s cubic-bezier(.34,1.56,.64,1) both}@keyframes pop{from{opacity:0;transform:scale(.4)}}')
  + DOTS + card(1200, 490) + f'''
<text x="48" y="72" class="s up" font-size="34" font-weight="800" letter-spacing="-1" fill="{AC}">{fmt(six)}<tspan fill="{TXT}" font-size="22" font-weight="600" letter-spacing="0" dx="10">contributions in the last 6 months</tspan></text>
{''.join(labels)}{''.join(cells)}
<text x="48" y="466" class="m" font-size="14" fill="{SUB}">contributions per day</text>
<text x="990" y="466" class="m" font-size="14" fill="{SUB}" text-anchor="end">less</text>{legend}<text x="1112" y="466" class="m" font-size="14" fill="{SUB}">more</text>
</svg>''')

# months: the last 12 months as bars, the current month marked "so far"
keys = sorted(months)[-12:]
top = max(months[k] for k in keys) or 1
bars = []
for i, k in enumerate(keys):
    n = months[k]
    h = max(3, 190 * n / top)
    x = 48 + i * 92.5
    y = 300 - h
    hot = k == bk
    bars.append(f'''<rect x="{x+12:.1f}" y="{y:.1f}" width="66" height="{h:.1f}" rx="6" fill="{AC if hot else BORDER}" class="bar" style="animation-delay:{.1 + i*.06:.2f}s"/>
<text x="{x+45:.1f}" y="{y-10:.1f}" class="m up" font-size="14" font-weight="600" fill="{AC if hot else TXT2}" text-anchor="middle" style="animation-delay:{.5 + i*.06:.2f}s">{fmt(n)}</text>
<text x="{x+45:.1f}" y="326" class="m" font-size="14" fill="{MUT}" text-anchor="middle">{dt.date(k[0], k[1], 1).strftime("%b")}</text>'''
                + (f'<text x="{x+45:.1f}" y="346" class="m" font-size="12" fill="{SUB}" text-anchor="middle">so far</text>' if k == (today.year, today.month) else ''))
first = next(months[k] for k in keys if months[k])
w('months', HEAD.format(w=1200, h=370, a=esc(f'Contributions per month over the last 12 months, from {first} to {fmt(full[bk])}.'),
  css='.bar{transform-box:fill-box;transform-origin:bottom;animation:gr .9s cubic-bezier(.2,.8,.2,1) both}@keyframes gr{from{transform:scaleY(0)}}')
  + DOTS + card(1200, 370) + f'''
<text x="48" y="72" class="s up" font-size="34" font-weight="800" letter-spacing="-1" fill="{TXT}">From {first} to <tspan fill="{AC}">{fmt(full[bk])}</tspan> a month</text>
<line x1="48" y1="300.5" x2="1152" y2="300.5" stroke="{BORDER}"/>
{''.join(bars)}
</svg>''')

# ---- project showcase (two columns, 580x230) ------------------------------------------------------
PROJECTS = [
    ('card-pokoin', 'POKOIN · MARKETPLACE', '26 ms', 'median feed', .58,
     '52.9M price rows · 118 Verus obligations · Rust + k3s', 'visit →', 'pokoin.svg'),
    ('card-lucina', 'LUCINAOS · RUST KERNEL', '42', 'Verus proof sets', .44,
     '~690 planted bugs rejected · 21 TLA+ configs', 'repo →', ''),
]
for name, header, big, blurb, bar, caption, pill, ic in PROJECTS:
    bw = max(8, 484 * bar)
    pw = tw(pill, 'JB', 15, 700) + 32
    ppx = 532 - pw
    mark = (f'<image href="{icon(ic)}" x="48" y="38" width="36" height="36" style="image-rendering:pixelated"/>' if ic else '')
    hdr = 96 if ic else 48  # the header starts after the mark when there is one
    head_t = clip(header, ppx - hdr - 16, 'JB', 14, 600, .5)
    cap_t = clip(caption, 508, 'JB', 14)
    bigsz = min(64, 64 * 500 / max(tw(big, 'SG', 64, 800, -2.4) + 14 + tw(blurb, 'JB', 18), 1))
    w(name, HEAD.format(w=580, h=230, a=esc(f'{name.split("-")[1].title()}: {big} {blurb}. {caption}'),
      css='.bar{transform-box:fill-box;transform-origin:left;animation:gr 1.2s cubic-bezier(.2,.8,.2,1) .4s both}@keyframes gr{from{transform:scaleX(0)}}')
      + DOTS + card(580, 230) + f'''
{mark}<text x="{hdr}" y="60" class="m up" font-size="14" font-weight="600" fill="{MUT}" letter-spacing=".5">{esc(head_t)}</text>
<text x="46" y="128" class="s up" font-size="{bigsz:.1f}" font-weight="800" letter-spacing="-2.4" fill="{TXT}" style="animation-delay:.1s">{esc(big)}<tspan class="m" font-size="18" font-weight="400" letter-spacing="0" fill="{MUT}" dx="14">{esc(blurb)}</tspan></text>
<rect x="48" y="152" width="484" height="10" rx="5" fill="{DOT}"/><rect x="48" y="152" width="{bw:.1f}" height="10" rx="5" fill="{AC}" class="bar"/>
<text x="48" y="194" class="m" font-size="14" fill="{SUB}">{esc(cap_t)}</text>
<g class="up" style="animation-delay:.5s"><rect x="{ppx:.1f}" y="40" width="{pw:.1f}" height="36" rx="10" fill="{AC}"/><text x="{ppx + pw/2:.1f}" y="64" class="m" font-size="15" font-weight="700" fill="{INK}" text-anchor="middle">{esc(pill)}</text></g>
</svg>''')

# ---- workflow banner (1200x440) -------------------------------------------------------------------
steps = [('01', 'Model', 'TLA+ & Stateright'), ('02', 'Build', 'Rust & TypeScript'), ('03', 'Prove', 'Verus invariants'),
         ('04', 'Fuzz', 'Kani harnesses'), ('05', 'Ship', 'k3s & Postgres'), ('06', 'Bench', '26 ms · 284 req/s')]
SW, SH, SR = 170, 140, 14
peri = 2 * (SW + SH) - 8 * SR + 2 * math.pi * SR
seg = peri * .19
sb = []
for i, (num, name_, detail) in enumerate(steps):
    x = 48 + i * (SW + 16.8)
    dsz, _ = fit(name_, 'SG', 22, 800, SW - 32)
    tsz, _ = fit(detail, 'JB', 13, 400, SW - 32)
    sb.append(f'''<g class="up" style="animation-delay:{.2 + i*.09:.2f}s"><rect x="{x:.1f}" y="248" width="{SW}" height="{SH}" rx="{SR}" fill="{SURF}" stroke="{BORDER}"/>
<rect x="{x + 1:.1f}" y="249" width="{SW-2}" height="{SH-2}" rx="{SR-1}" class="sw" style="animation-delay:{-i*peri/6/3.6:.2f}s"/>
<text x="{x+16}" y="282" class="m" font-size="13" font-weight="600" fill="{SUB}">{num}</text>
<text x="{x+16}" y="316" class="s" font-size="{dsz:.1f}" font-weight="800" letter-spacing="-.4" fill="{TXT}">{esc(name_)}</text>
<text x="{x+16}" y="346" class="m" font-size="{tsz:.1f}" fill="{MUT}">{esc(clip(detail, SW - 32, "JB", tsz))}</text>
<rect x="{x+16}" y="362" width="{seg:.0f}" height="3" rx="1.5" fill="{AC}"/></g>''')
wf_lines = ['From Rust kernels and browsers to production marketplaces and embedded tooling —',
            'every critical invariant is modeled and checked before it ships.']
wf_lines = [clip(t, 1104, 'SG', 19) for t in wf_lines]
wf_aria = 'Systems and formal verification work: build from scratch, prove the core. Model in TLA+ and Stateright, build in Rust and TypeScript, prove invariants with Verus, fuzz with Kani harnesses, ship on k3s and Postgres, benchmark at 26 ms and 284 requests per second.'
wf_css = ('.sw{fill:none;stroke:' + AC + ';stroke-width:2;stroke-linecap:round;stroke-dasharray:'
          + f'{seg:.0f} {peri - seg:.0f}' + ';animation:sw 3.6s linear infinite}'
          + '@keyframes sw{to{stroke-dashoffset:-' + f'{peri:.0f}' + '}}')
w('workflow', HEAD.format(w=1200, h=440, a=esc(wf_aria), css=wf_css)
  + DOTS + card(1200, 440) + f'''
<text x="48" y="64" class="m up" font-size="14" font-weight="600" fill="{MUT}" letter-spacing=".5">{esc(clip("SYSTEMS & FORMAL VERIFICATION · AARHUS, DENMARK", 900, "JB", 14, 600, .5))}</text>
<text x="48" y="122" class="s up" font-size="42" font-weight="800" letter-spacing="-1.4" fill="{TXT}" style="animation-delay:.08s">Build from scratch, <tspan fill="{AC}">prove the core</tspan></text>
<text x="48" y="168" class="s up" font-size="19" fill="{TXT2}" style="animation-delay:.16s">{esc(wf_lines[0])}</text>
<text x="48" y="196" class="s up" font-size="19" fill="{TXT2}" style="animation-delay:.2s">{esc(wf_lines[1])}</text>
{''.join(sb)}
<text x="1152" y="420" class="m" font-size="15" font-weight="700" fill="{AC}" text-anchor="end">github.com/gvitolocs →</text>
</svg>''')

print('drawn', today, '| last year:', cal['totalContributions'], '| top month:', full[bk], '| 6 months:', six)
for f in sorted(os.listdir('src')):
    ET.parse(os.path.join('src', f))
print('src/*.svg parsed as valid XML:', len(os.listdir('src')))
