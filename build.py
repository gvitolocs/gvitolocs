# Inline subset copies of the profile fonts (Schibsted Grotesk, JetBrains Mono) into each SVG, so GitHub shows the real
# type. Run: python build.py (needs fonttools + brotli). Reads src/*.svg, writes img/*.svg
import base64, glob, io, os, re
from fontTools import subset
from fontTools.ttLib import TTFont
MEDIA = 'fonts'  # both fonts are SIL Open Font License
FONTS = {'SG': 'SchibstedGrotesk.woff2', 'JB': 'JetBrainsMono.woff2'}
os.makedirs('img', exist_ok=True)


def face(name, text):
    # recalcTimestamp=False keeps head.modified at the source value; otherwise every run stamps the current time in and
    # the nightly action commits a diff even when nothing was redrawn.
    f = TTFont(os.path.join(MEDIA, FONTS[name]), recalcTimestamp=False)
    s = subset.Subsetter(subset.Options(flavor='woff2', layout_features=['kern']))
    s.populate(text=text)
    s.subset(f)
    b = io.BytesIO()
    f.flavor = 'woff2'
    f.save(b)
    return "@font-face{font-family:'%s';src:url(data:font/woff2;base64,%s) format('woff2');font-weight:100 900}" % (name, base64.b64encode(b.getvalue()).decode())


for src in sorted(glob.glob('src/*.svg')):
    svg = open(src).read()
    text = ''.join(re.findall(r'>([^<>]+)<', re.sub(r'<style>.*?</style>', '', svg, flags=re.S))) + ' …·→'
    used = [n for n in FONTS if f"'{n}'" in svg]
    svg = svg.replace('/*FONTS*/', ''.join(face(n, text) for n in used))
    out = 'img/' + os.path.basename(src)
    open(out, 'w').write(svg)
    print(out, round(len(svg) / 1024), 'KB')
