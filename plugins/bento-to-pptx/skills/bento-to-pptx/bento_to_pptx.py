#!/usr/bin/env python3
"""bento/slides (.bento.html) -> editable .pptx

Reads the `#bento-doc` JSON block out of a bento deck and emits a native
PowerPoint file: real text boxes, autoshapes, connectors, tables, charts,
pictures and speaker notes. Nothing is rasterised, so every slide stays
editable in PowerPoint / Keynote / WPS.

Morph: bento pairs elements across slides by `id`; PowerPoint's Morph
transition pairs shapes whose NAME starts with `!!`. Elements that recur on a
`transition:"morph"` slide are therefore named `!!<id>`, which makes those
slides morph in PowerPoint the same way they do in bento.

Usage:
    python3 bento_to_pptx.py INPUT.bento.html [OUTPUT.pptx] [--font-latin NAME]
                                              [--font-ea NAME] [--date TEXT]

Requires: python-pptx, Pillow.  (pip install python-pptx Pillow)
"""
import argparse
import base64
import io
import json
import re
import sys
from html.parser import HTMLParser

try:
    from PIL import Image
except ImportError:                                          # only needed for fit:contain
    Image = None
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

PX = 9525          # EMU per CSS px (96 px/inch)
PT = 0.75          # CSS px -> typographic pt

# Webfonts embedded in a bento doc cannot travel inside a pptx, so the deck's
# font stacks are mapped onto faces present on a stock machine. CJK runs need
# their own `ea` typeface or PowerPoint substitutes a serif that clashes with
# the latin face beside it.
FONTS = {
    'latin_body': 'Segoe UI',
    'latin_display': 'Georgia',
    'latin_mono': 'Consolas',
    'ea': 'Microsoft YaHei',
}


def face_of(family):
    """bento font stack -> (latin face, east-asian face)."""
    f = (family or '').lower()
    if 'mono' in f or 'consolas' in f or 'cascadia' in f or 'courier' in f:
        return FONTS['latin_mono'], FONTS['ea']
    if 'serif' in f and 'sans-serif' not in f or 'fraunces' in f or 'georgia' in f:
        return FONTS['latin_display'], FONTS['ea']
    return FONTS['latin_body'], FONTS['ea']


# ---------------------------------------------------------------- colours
def parse_color(c):
    """CSS colour string -> (RGBColor, alpha 0..1). (None, 0) means no paint."""
    if not c or c in ('none', 'transparent'):
        return None, 0.0
    c = c.strip()
    if c.startswith('#'):
        h = c[1:]
        if len(h) == 3:
            h = ''.join(ch * 2 for ch in h)
        if len(h) >= 6:
            return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)), 1.0
        return None, 0.0
    m = re.match(r'rgba?\(([^)]+)\)', c)
    if m:
        parts = [p.strip() for p in m.group(1).split(',')]
        try:
            r, g, b = (max(0, min(255, int(float(p)))) for p in parts[:3])
        except ValueError:
            return None, 0.0
        a = float(parts[3]) if len(parts) > 3 else 1.0
        return RGBColor(r, g, b), a
    return RGBColor(0x80, 0x80, 0x80), 1.0                   # unknown named colour


def set_alpha(solid_fill_elm, alpha):
    """Append <a:alpha> to a solidFill's colour child. DrawingML has no
    shape-level opacity, so translucency must ride on each colour."""
    if solid_fill_elm is None or alpha >= 1.0:
        return
    srgb = solid_fill_elm.find(qn('a:srgbClr'))
    if srgb is not None:
        srgb.append(srgb.makeelement(qn('a:alpha'), {'val': str(int(round(alpha * 100000)))}))


def solid(fill, color, alpha=1.0):
    fill.solid()
    fill.fore_color.rgb = color
    set_alpha(fill._xPr.find(qn('a:solidFill')), alpha)


# ---------------------------------------------------------------- rich text
class Runs(HTMLParser):
    """Flatten bento's inline HTML subset (b/i/u/s/br/span/code/strong/em)
    into per-line lists of (text, bold, italic, underline)."""

    def __init__(self):
        super().__init__()
        self.lines = [[]]
        self.b = self.i = self.u = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('b', 'strong'):
            self.b += 1
        elif tag in ('i', 'em'):
            self.i += 1
        elif tag == 'u':
            self.u += 1
        elif tag in ('br', 'p', 'div') and self.lines[-1]:
            self.lines.append([])

    def handle_startendtag(self, tag, attrs):
        if tag == 'br':
            self.lines.append([])

    def handle_endtag(self, tag):
        if tag in ('b', 'strong'):
            self.b = max(0, self.b - 1)
        elif tag in ('i', 'em'):
            self.i = max(0, self.i - 1)
        elif tag == 'u':
            self.u = max(0, self.u - 1)

    def handle_data(self, data):
        if data:
            self.lines[-1].append((data, bool(self.b), bool(self.i), bool(self.u)))


# LaTeX -> unicode for the common cases. PowerPoint renders these inline with
# no equation-editor round-trip; anything unmatched just loses its `$`.
TEX_SYMBOLS = {
    r'\pi': 'π', r'\theta': 'θ', r'\lambda': 'λ', r'\beta': 'β', r'\alpha': 'α',
    r'\gamma': 'γ', r'\sigma': 'σ', r'\tau': 'τ', r'\epsilon': 'ε', r'\rho': 'ρ',
    r'\mu': 'μ', r'\delta': 'δ', r'\Sigma': 'Σ', r'\sum': 'Σ', r'\prod': 'Π',
    r'\times': '×', r'\cdot': '·', r'\leq': '≤', r'\geq': '≥', r'\neq': '≠',
    r'\approx': '≈', r'\rightarrow': '→', r'\to': '→', r'\infty': '∞',
    r'\hat{A}': 'Â', r'\min': 'min', r'\max': 'max', r'\log': 'log',
    r'\mathrm': '', r'\text': '', r'\big': '', r'\Big': '', r'\left': '',
    r'\right': '', r'\,': ' ', r'\;': ' ', r'\!': '', r'\ ': ' ',
}


def _brace_group(s, i):
    """Read a balanced {...} starting at s[i] == '{'. Returns (body, next_index)."""
    depth, start = 0, i
    while i < len(s):
        if s[i] == '{':
            depth += 1
        elif s[i] == '}':
            depth -= 1
            if depth == 0:
                return s[start + 1:i], i + 1
        i += 1
    return s[start + 1:], len(s)                              # unbalanced: take the rest


def _unfrac(body):
    """Rewrite \\frac/\\dfrac/\\tfrac{a}{b} as (a)/(b). Hand-scanned rather than
    regexed because the numerator often nests braces (\\pi_{teacher})."""
    for macro in (r'\dfrac', r'\tfrac', r'\frac'):
        while True:
            k = body.find(macro)
            if k < 0:
                break
            j = k + len(macro)
            while j < len(body) and body[j] == ' ':
                j += 1
            if j >= len(body) or body[j] != '{':
                break                                         # not a real fraction; leave it
            num, j = _brace_group(body, j)
            while j < len(body) and body[j] == ' ':
                j += 1
            if j >= len(body) or body[j] != '{':
                break
            den, j = _brace_group(body, j)
            body = f'{body[:k]}({_unfrac(num)})/({_unfrac(den)}){body[j:]}'
    return body


def detex(s):
    """Best-effort inline TeX -> unicode. Structure-only macros are unwrapped
    so the operands survive as readable text."""
    def one(m):
        body = _unfrac(m.group(1))
        body = re.sub(r'\\sqrt\s*\{([^{}]*)\}', r'√(\1)', body)
        for k, v in sorted(TEX_SYMBOLS.items(), key=lambda kv: -len(kv[0])):
            body = body.replace(k, v)
        body = re.sub(r'\^\{([^{}]*)\}', r'^(\1)', body)
        body = re.sub(r'_\{([^{}]*)\}', r'_\1', body)
        return re.sub(r'[{}]', '', body)
    return re.sub(r'\$([^$]+)\$', one, s)


def resolve_tokens(html, page, pages, doc, date_text):
    """Bento resolves {{page}} & friends at render time; a pptx has no such
    engine, so bake the values in."""
    meta = doc.get('meta', {})
    html = re.sub(r'\{\{page:(\d+)\}\}', lambda m: str(page).zfill(int(m.group(1))), html)
    html = html.replace('{{page}}', str(page)).replace('{{pages}}', str(pages))
    html = html.replace('{{title}}', doc.get('title', ''))
    html = html.replace('{{date}}', date_text).replace('{{time}}', '')
    for k in ('author', 'company', 'subject', 'event'):
        html = html.replace('{{%s}}' % k, meta.get(k, ''))
    return html


def fill_text_frame(tf, el, html, force_color=None):
    """Paint bento text onto a pptx text frame, preserving bold/italic runs."""
    latin, ea = face_of(el.get('fontFamily'))
    color, alpha = parse_color(el.get('color'))
    if force_color is not None:
        color, alpha = force_color, 1.0
    size = Pt(max(1.0, el.get('fontSize', 18) * PT))
    weight = el.get('fontWeight', 400) or 400
    align = {'left': PP_ALIGN.LEFT, 'center': PP_ALIGN.CENTER,
             'right': PP_ALIGN.RIGHT}.get(el.get('align', 'left'), PP_ALIGN.LEFT)

    parser = Runs()
    parser.feed(detex(html or ''))
    lines = parser.lines or [[]]

    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = {'top': MSO_ANCHOR.TOP, 'middle': MSO_ANCHOR.MIDDLE,
                          'bottom': MSO_ANCHOR.BOTTOM}.get(el.get('valign', 'top'), MSO_ANCHOR.TOP)

    for li, line in enumerate(lines):
        para = tf.paragraphs[0] if li == 0 else tf.add_paragraph()
        para.alignment = align
        para.line_spacing = el.get('lineHeight', 1.4)
        for text, b, i, u in (line or [('', False, False, False)]):
            run = para.add_run()
            run.text = text
            f = run.font
            f.size, f.bold, f.italic, f.underline = size, (b or weight >= 600), i, u
            f.name = latin
            if color is not None:
                f.color.rgb = color
            rPr = run._r.get_or_add_rPr()
            rPr.append(rPr.makeelement(qn('a:ea'), {'typeface': ea}))
            if el.get('letterSpacing'):
                rPr.set('spc', str(int(round(el['letterSpacing'] * PT * 100))))
            if color is not None and alpha < 1.0:
                set_alpha(rPr.find(qn('a:solidFill')), alpha)


# ---------------------------------------------------------------- geometry
def rect(el):
    return (Emu(int(el['x'] * PX)), Emu(int(el['y'] * PX)),
            Emu(int(el['w'] * PX)), Emu(int(el['h'] * PX)))


def anchor(src, dst, side):
    """Border anchor point for a connector; mirrors bento's side:'auto'."""
    sx, sy = src['x'] + src['w'] / 2, src['y'] + src['h'] / 2
    dx, dy = dst['x'] + dst['w'] / 2, dst['y'] + dst['h'] / 2
    if side in (None, 'auto'):
        side = ('right' if dx > sx else 'left') if abs(dx - sx) >= abs(dy - sy) \
            else ('bottom' if dy > sy else 'top')
    return {'left': (src['x'], sy), 'right': (src['x'] + src['w'], sy),
            'top': (sx, src['y']), 'bottom': (sx, src['y'] + src['h'])}[side]


def name_shape(shape, el_id, morph):
    # `!!` is what PowerPoint's Morph uses to force-pair shapes across slides.
    shape.name = ('!!' if morph else '') + el_id


def line_props(shape, color, alpha, width_px, dashed=False, arrow=False):
    ln = shape._element.spPr.get_or_add_ln()
    ln.set('w', str(int(max(0.5, width_px) * PX)))
    for tag in ('a:noFill', 'a:solidFill', 'a:prstDash', 'a:tailEnd'):
        old = ln.find(qn(tag))
        if old is not None:
            ln.remove(old)
    if color is None:
        ln.append(ln.makeelement(qn('a:noFill'), {}))
        return
    sf = ln.makeelement(qn('a:solidFill'), {})
    sf.append(sf.makeelement(qn('a:srgbClr'), {'val': str(color)}))
    ln.append(sf)
    set_alpha(sf, alpha)
    if dashed:
        ln.append(ln.makeelement(qn('a:prstDash'), {'val': 'dash'}))
    if arrow:
        ln.append(ln.makeelement(qn('a:tailEnd'), {'type': 'triangle', 'w': 'med', 'len': 'med'}))


def no_line(shape):
    line_props(shape, None, 0, 1)


# ---------------------------------------------------------------- elements
def sample_path(el, n=48):
    """Sample a bento `path` shape's cubic segments into a polyline, mapped
    from its authoring pathBox into slide coordinates."""
    d = el.get('d', '')
    box = el.get('pathBox') or [0, 0, el['w'], el['h']]
    nums = [float(v) for v in re.findall(r'-?\d+\.?\d*', d)]
    if len(nums) < 8:
        return []
    sx, sy = el['w'] / (box[2] or 1), el['h'] / (box[3] or 1)
    to = lambda px, py: (el['x'] + (px - box[0]) * sx, el['y'] + (py - box[1]) * sy)
    pts, cur = [], (nums[0], nums[1])
    i = 2
    while i + 5 < len(nums):                                  # each cubic: c1 c2 end
        c1, c2, end = (nums[i], nums[i + 1]), (nums[i + 2], nums[i + 3]), (nums[i + 4], nums[i + 5])
        for k in range(n + 1):
            t, mt = k / n, 1 - k / n
            x = mt ** 3 * cur[0] + 3 * mt * mt * t * c1[0] + 3 * mt * t * t * c2[0] + t ** 3 * end[0]
            y = mt ** 3 * cur[1] + 3 * mt * mt * t * c1[1] + 3 * mt * t * t * c2[1] + t ** 3 * end[1]
            pts.append(to(x, y))
        cur = end
        i += 6
    return pts


def add_shape(slide, el, morph, by_id):
    kind = el.get('shape')
    opacity = el.get('opacity', 1)

    if kind == 'line':
        if el.get('from') and el.get('to'):
            a, b = by_id.get(el['from'].get('el')), by_id.get(el['to'].get('el'))
            if not a or not b:
                return
            x1, y1 = anchor(a, b, el['from'].get('side'))
            x2, y2 = anchor(b, a, el['to'].get('side'))
        else:
            x1, y1 = el['x'], el['y'] + el['h'] / 2
            x2, y2 = el['x'] + el['w'], el['y'] + el['h'] / 2
        conn = slide.shapes.add_connector(1, Emu(int(x1 * PX)), Emu(int(y1 * PX)),
                                          Emu(int(x2 * PX)), Emu(int(y2 * PX)))
        color, alpha = parse_color(el.get('fill'))
        line_props(conn, color, alpha * opacity, el.get('strokeWidth') or 2,
                   dashed=el.get('strokeStyle') == 'dashed',
                   arrow=el.get('lineEnd', 'arrow') not in ('none', None))
        conn.name = ('!!' if morph else '') + el['id']
        return

    if kind == 'path':
        pts = sample_path(el)
        if len(pts) < 2:
            return
        builder = slide.shapes.build_freeform(Emu(int(pts[0][0] * PX)), Emu(int(pts[0][1] * PX)))
        builder.add_line_segments([(Emu(int(x * PX)), Emu(int(y * PX))) for x, y in pts[1:]],
                                  close=False)
        sh = builder.convert_to_shape()
        fill_color, fill_a = parse_color(el.get('fill'))
        if fill_color is None:
            sh.fill.background()
        else:
            solid(sh.fill, fill_color, fill_a * opacity)
        scolor, salpha = parse_color(el.get('stroke'))
        line_props(sh, scolor, salpha * opacity, el.get('strokeWidth') or 1.5,
                   dashed=el.get('strokeStyle') == 'dashed')
        name_shape(sh, el['id'], morph)
        return

    preset = {'rect': MSO_SHAPE.ROUNDED_RECTANGLE if el.get('radius') else MSO_SHAPE.RECTANGLE,
              'ellipse': MSO_SHAPE.OVAL, 'triangle': MSO_SHAPE.ISOSCELES_TRIANGLE,
              'arrow': MSO_SHAPE.RIGHT_ARROW}.get(kind, MSO_SHAPE.RECTANGLE)
    x, y, w, h = rect(el)
    sh = slide.shapes.add_shape(preset, x, y, w, h)
    if preset == MSO_SHAPE.ROUNDED_RECTANGLE:
        sh.adjustments[0] = min(0.5, el['radius'] / max(1, min(el['w'], el['h'])))

    grad = el.get('fillGradient')
    if grad and grad.get('stops'):
        c0, _ = parse_color(grad['stops'][0].get('color'))
        c1, _ = parse_color(grad['stops'][-1].get('color'))
        if c0 is not None and c1 is not None:
            sh.fill.gradient()
            sh.fill.gradient_stops[0].color.rgb = c0
            sh.fill.gradient_stops[1].color.rgb = c1
            # bento/CSS 0deg points up; DrawingML 0deg points right.
            sh.fill.gradient_angle = (grad.get('angle', 0) + 270) % 360
        else:
            sh.fill.background()
    else:
        color, alpha = parse_color(el.get('fill'))
        if color is None:
            sh.fill.background()
        else:
            solid(sh.fill, color, alpha * opacity)

    scolor, salpha = parse_color(el.get('stroke'))
    if scolor is not None and el.get('strokeWidth'):
        line_props(sh, scolor, salpha * opacity, el['strokeWidth'],
                   dashed=el.get('strokeStyle') == 'dashed')
    else:
        no_line(sh)
    if el.get('rotation'):
        sh.rotation = el['rotation']
    sh.text_frame.text = ''
    name_shape(sh, el['id'], morph)


def add_text(slide, el, morph, page, pages, doc, date_text):
    x, y, w, h = rect(el)
    box = slide.shapes.add_textbox(x, y, w, h)
    fill_text_frame(box.text_frame,
                    el, resolve_tokens(el.get('html', ''), page, pages, doc, date_text))
    if el.get('rotation'):
        box.rotation = el['rotation']
    name_shape(box, el['id'], morph)


def add_image(slide, el, morph, assets):
    src = el.get('src', '')
    if src.startswith('asset:'):
        src = assets.get(src[6:], '')
    if not src.startswith('data:'):
        return                                                # external URL: nothing to embed
    raw = base64.b64decode(src.split(',', 1)[1])
    x, y, w, h = el['x'], el['y'], el['w'], el['h']
    if el.get('fit', 'contain') == 'contain' and Image is not None:
        iw, ih = Image.open(io.BytesIO(raw)).size             # letterbox like CSS object-fit
        scale = min(w / iw, h / ih)
        x, y, w, h = x + (w - iw * scale) / 2, y + (h - ih * scale) / 2, iw * scale, ih * scale
    pic = slide.shapes.add_picture(io.BytesIO(raw), Emu(int(x * PX)), Emu(int(y * PX)),
                                   Emu(int(w * PX)), Emu(int(h * PX)))
    name_shape(pic, el['id'], morph)


def add_table(slide, el, morph):
    rows, cols = len(el['rows']), len(el['columns'])
    if not rows or not cols:
        return
    x, y, w, h = rect(el)
    gf = slide.shapes.add_table(rows, cols, x, y, w, h)
    tbl, st = gf.table, el.get('style', {})
    total = sum(c.get('w', 1) for c in el['columns']) or 1
    for ci, c in enumerate(el['columns']):
        tbl.columns[ci].width = Emu(int(el['w'] * (c.get('w', 1) / total) * PX))
    hdr_color, _ = parse_color(st.get('headerColor'))
    body_color, _ = parse_color(st.get('color'))
    hdr_bg, hdr_a = parse_color(st.get('headerBg'))
    zebra, zebra_a = parse_color(st.get('zebra'))
    has_header = bool(el.get('header'))

    for ri, row in enumerate(el['rows']):
        tbl.rows[ri].height = Emu(int(el['h'] / rows * PX))
        is_hdr = has_header and ri == 0
        for ci in range(cols):
            cell = tbl.cell(ri, ci)
            data = row['cells'][ci] if ci < len(row.get('cells', [])) else {'html': ''}
            cell.margin_left = cell.margin_right = Emu(int(st.get('cellPadX', 12) * PX))
            cell.margin_top = cell.margin_bottom = Emu(int(st.get('cellPadY', 8) * PX))
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            bg, bga = parse_color(data.get('bg')) if data.get('bg') else (None, 0)
            if bg is not None:
                solid(cell.fill, bg, bga)
            elif is_hdr and hdr_bg is not None:
                solid(cell.fill, hdr_bg, hdr_a)
            elif zebra is not None and not is_hdr and (ri - (1 if has_header else 0)) % 2 == 1:
                solid(cell.fill, zebra, zebra_a)
            else:
                cell.fill.background()
            cc, _ = parse_color(data.get('color')) if data.get('color') else (None, 1)
            fill_text_frame(cell.text_frame, {
                'fontFamily': st.get('fontFamily'), 'fontSize': st.get('fontSize', 15),
                'fontWeight': 700 if (is_hdr or data.get('bold')) else 400,
                'align': data.get('align', 'left'), 'valign': 'middle', 'lineHeight': 1.25,
            }, data.get('html', ''), force_color=cc or (hdr_color if is_hdr else body_color))
    name_shape(gf, el['id'], morph)


CHART_KIND = {'bar': XL_CHART_TYPE.COLUMN_CLUSTERED, 'line': XL_CHART_TYPE.LINE_MARKERS,
              'pie': XL_CHART_TYPE.PIE, 'scatter': XL_CHART_TYPE.XY_SCATTER}


def add_chart(slide, el, morph, theme):
    opt = el.get('option', {}) or {}
    series = opt.get('series') or []
    if isinstance(series, dict):
        series = [series]
    if not series:
        return
    stype = series[0].get('type', el.get('preset', 'bar'))
    cd = CategoryChartData()
    if stype == 'pie':
        data = series[0].get('data', [])
        cd.categories = [d.get('name', '') if isinstance(d, dict) else '' for d in data]
        cd.add_series('S', tuple(float(d.get('value', 0)) if isinstance(d, dict) else float(d)
                                 for d in data))
    else:
        xa = opt.get('xAxis') or {}
        if isinstance(xa, list):
            xa = xa[0] if xa else {}
        cd.categories = [str(c).replace('\\n', ' ') for c in (xa.get('data') or [])]
        for s in series:
            cd.add_series(s.get('name', ''),
                          tuple(float(v) if isinstance(v, (int, float)) else 0.0
                                for v in s.get('data', [])))
    x, y, w, h = rect(el)
    gf = slide.shapes.add_chart(CHART_KIND.get(stype, XL_CHART_TYPE.COLUMN_CLUSTERED),
                                x, y, w, h, cd)
    ch = gf.chart
    ch.has_title = False

    # A chart frame defaults to an opaque white chart + plot area, which punches
    # a light rectangle into a dark slide. Clearing both lets the slide
    # background show through, as the bento canvas renders it. Per the schema
    # `spPr` trails `c:chart` in chartSpace and closes plotArea, so append works
    # for both hosts.
    plot_area = ch._chartSpace.find(qn('c:chart')).find(qn('c:plotArea'))
    for host in (ch._chartSpace, plot_area):
        old = host.find(qn('c:spPr'))
        if old is not None:
            host.remove(old)
        sp = host.makeelement(qn('c:spPr'), {})
        sp.append(sp.makeelement(qn('a:noFill'), {}))
        ln = sp.makeelement(qn('a:ln'), {})
        ln.append(ln.makeelement(qn('a:noFill'), {}))
        sp.append(ln)
        host.append(sp)

    palette = opt.get('color') or theme.get('chartPalette') or []
    for si, plot_series in enumerate(ch.plots[0].series):
        if si < len(palette):
            c, _ = parse_color(palette[si])
            if c is not None:
                plot_series.format.fill.solid()
                plot_series.format.fill.fore_color.rgb = c

    label_color, _ = parse_color(theme.get('chartLabelColor') or '#93A4BD')
    if len(series) > 1 and opt.get('legend') is not None:
        ch.has_legend = True
        ch.legend.position = XL_LEGEND_POSITION.BOTTOM
        ch.legend.include_in_layout = False
        ch.legend.font.size = Pt(10)
        if label_color is not None:
            ch.legend.font.color.rgb = label_color
    else:
        ch.has_legend = False
    if stype != 'pie':
        for axis in (ch.category_axis, ch.value_axis):
            axis.tick_labels.font.size = Pt(9)
            if label_color is not None:
                axis.tick_labels.font.color.rgb = label_color
        ch.value_axis.has_major_gridlines = True
    name_shape(gf, el['id'], morph)


# ---------------------------------------------------------------- transitions
MORPH_XML = ('<p:transition xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
             'xmlns:p159="http://schemas.microsoft.com/office/powerpoint/2015/09/main" '
             'spd="med"><p159:morph option="byObject"/></p:transition>')
FADE_XML = ('<p:transition xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
            'spd="med"><p:fade/></p:transition>')


def set_transition(slide, kind):
    from pptx.oxml import parse_xml
    xml = MORPH_XML if kind == 'morph' else (FADE_XML if kind in ('fade', 'slide', 'zoom') else None)
    if xml:
        slide.element.append(parse_xml(xml))


# ---------------------------------------------------------------- driver
def read_doc(path):
    html = open(path, encoding='utf-8').read()
    m = re.search(r'<script[^>]*id="bento-doc"[^>]*>(.*?)</script>', html, re.S)
    if not m or not m.group(1).strip():
        sys.exit(f'no #bento-doc JSON found in {path} (empty deck, or not a bento file)')
    body = m.group(1).strip()
    if '"bento/enc"' in body:
        sys.exit('deck is password-encrypted; open it in bento and save a decrypted copy first')
    return json.loads(body)


def convert(src, dst, date_text):
    doc = read_doc(src)
    if doc.get('format') != 'bento/slides':
        sys.exit(f'unexpected format {doc.get("format")!r}; this converter handles bento/slides')

    prs = Presentation()
    size = doc.get('size', {'width': 1280, 'height': 720})
    prs.slide_width, prs.slide_height = Emu(size['width'] * PX), Emu(size['height'] * PX)
    blank = prs.slide_layouts[6]
    assets, theme = doc.get('assets', {}), doc.get('theme', {})

    pages = sum(1 for s in doc['slides'] if not s.get('stateOf'))
    prev_ids, page_no, problems = set(), 0, []

    for s in doc['slides']:
        if not s.get('stateOf'):
            page_no += 1
        slide = prs.slides.add_slide(blank)
        bg, bga = parse_color(s.get('background') or theme.get('background'))
        if bg is not None:
            solid(slide.background.fill, bg, bga)

        ids = {e['id'] for e in s['elements']}
        shared = (ids & prev_ids) if s.get('transition') == 'morph' else set()
        by_id = {e['id']: e for e in s['elements']}

        for el in s['elements']:                              # array order == z-order
            morph = el['id'] in shared
            try:
                kind = el.get('type')
                if kind == 'text':
                    add_text(slide, el, morph, page_no, pages, doc, date_text)
                elif kind == 'shape':
                    add_shape(slide, el, morph, by_id)
                elif kind == 'image':
                    add_image(slide, el, morph, assets)
                elif kind == 'table':
                    add_table(slide, el, morph)
                elif kind == 'chart':
                    add_chart(slide, el, morph, theme)
                elif kind in ('svg', 'media'):
                    problems.append(f'{s["id"]}/{el["id"]}: {kind} has no pptx equivalent — skipped')
            except Exception as exc:                          # never lose the rest of the deck
                problems.append(f'{s["id"]}/{el["id"]} ({el.get("type")}): {exc}')

        set_transition(slide, s.get('transition'))
        if s.get('notes'):
            slide.notes_slide.notes_text_frame.text = s['notes']
        prev_ids = ids

    prs.save(dst)
    return page_no, len(doc['slides']), problems


def main():
    ap = argparse.ArgumentParser(description='Convert a bento/slides deck to an editable .pptx')
    ap.add_argument('input', help='the .bento.html deck')
    ap.add_argument('output', nargs='?', help='output .pptx (default: alongside the input)')
    ap.add_argument('--font-latin', help=f'latin body face (default {FONTS["latin_body"]})')
    ap.add_argument('--font-display', help=f'latin display face (default {FONTS["latin_display"]})')
    ap.add_argument('--font-ea', help=f'east-asian face (default {FONTS["ea"]})')
    ap.add_argument('--date', default='', help='text baked into {{date}} tokens')
    a = ap.parse_args()

    for key, val in (('latin_body', a.font_latin), ('latin_display', a.font_display),
                     ('ea', a.font_ea)):
        if val:
            FONTS[key] = val

    dst = a.output or re.sub(r'(\.bento)?\.html$', '', a.input) + '.pptx'
    pages, total, problems = convert(a.input, dst, a.date)
    print(f'{dst}  {total} slides ({pages} numbered)')
    for p in problems:
        print('  ! ' + p)
    if problems:
        print(f'  {len(problems)} element(s) needed attention — see above')


if __name__ == '__main__':
    main()
