"""Look and feel of the web application: page styles and small HTML building blocks."""
from html import escape

INK, TEAL, ACCENT = "#16204a", "#3a4cb0", "#d1431c"

CSS = """
<style>
.block-container{padding-top:2.2rem;padding-bottom:2rem;max-width:1500px}
[data-testid="stHeader"]{background:transparent}
h3{letter-spacing:-.01em}

/* sidebar navigation */
[data-testid="stSidebar"] [role="radiogroup"]{gap:2px;width:100%}
[data-testid="stSidebar"] [role="radiogroup"] label{width:100%;margin:0;padding:9px 12px;border-radius:8px}
[data-testid="stSidebar"] [role="radiogroup"] label>div>div:first-child:not([data-testid]){display:none}
[data-testid="stSidebar"] [role="radiogroup"] label:hover{background:rgba(255,255,255,.09)}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked){background:#ffd9b8}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) *{color:#16204a!important;font-weight:650}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:focus-visible){outline:2px solid #ffd9b8;outline-offset:2px}

/* banner */
.hw{container-type:inline-size}
.hero{position:relative;overflow:hidden;border-radius:18px;background:#16204a;color:#fff}
.hero .art{position:absolute;inset:0;background:url(./app/static/img/value_ridges.png) no-repeat}
.hero .txt{position:relative;z-index:1}
.hero .ttl{overflow-wrap:normal;word-break:normal;hyphens:manual}
.hero .who{font-size:15px;line-height:1.55;color:#dfe4f7}.hero .who b{color:#fff}
.hero.home{min-height:470px;display:flex;flex-direction:column;justify-content:space-between}
.hero.home .art{left:40%;background-size:auto 118%;background-position:27% 20%;
  -webkit-mask-image:linear-gradient(to right,transparent,#000 38%);mask-image:linear-gradient(to right,transparent,#000 38%)}
.hero.home .txt{padding:38px 40px 24px;max-width:min(660px,62%)}
.hero.home .ttl{font-size:clamp(26px,4.4cqi,46px);font-weight:800;line-height:1.06;letter-spacing:-.02em;margin:0 0 20px;text-wrap:balance}
.hero .cap{position:absolute;right:22px;top:16px;z-index:1;font-size:13px;color:#c3cbea}
.hero.home .who{max-width:490px}
.hero.page .art{left:54%;background-size:auto 250%;background-position:var(--x,27%) 42%;
  -webkit-mask-image:linear-gradient(to right,transparent 4%,#000 55%);mask-image:linear-gradient(to right,transparent 4%,#000 55%)}
.hero.page .txt{padding:26px 34px 22px;max-width:min(860px,72%)}
.hero.page .ttl{font-size:clamp(25px,3.6cqi,38px);font-weight:800;line-height:1.08;letter-spacing:-.015em;margin:0 0 6px}
.hero.page .sub{font-size:17px;line-height:1.45;color:#ffd9b8;margin:0 0 16px}
.hero.page .who{font-size:14px}
.note{margin:10px 0 4px;padding:10px 16px;border-radius:10px;background:#fff0e0;color:#5c4400;font-size:14.5px;line-height:1.45}

/* key figures: one strip at the foot of the banner */
.kpis{position:relative;z-index:1;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));background:rgba(10,15,40,.80)}
.kpi{padding:16px 22px 18px}.kpi+.kpi{border-left:1px solid rgba(255,255,255,.16)}
.kpi:first-child{padding-left:40px}
.kpi .v{font-size:clamp(21px,2.8cqi,31px);font-weight:800;line-height:1.1;color:#fff}.kpi .l{font-size:14px;color:#c3cbea}

/* price ruler */
.ruler{background:#fff;border:1px solid #dde0ec;border-radius:14px;padding:18px 22px 12px;margin-top:6px;color:#16204a}
.ruler .h{font-size:19px;font-weight:700}.ruler .s{font-size:14.5px;color:#535b7d;margin-bottom:34px}
.ruler .track{position:relative;height:46px;border-bottom:2px solid #16204a}
.ruler .track i{position:absolute;bottom:0;width:2px;height:30px;margin-left:-1px;opacity:.55;border-radius:1px}
.ruler .me{position:absolute;bottom:-2px;width:4px;height:56px;margin-left:-2px;background:#d1431c;border-radius:2px}
.ruler .me span{position:absolute;bottom:58px;left:50%;transform:translateX(-50%);white-space:nowrap;font-size:14.5px;font-weight:700;color:#d1431c}
.ruler .me.r span{left:auto;right:0;transform:none}.ruler .me.f span{left:0;transform:none}
.ruler .ax{position:relative;height:24px;margin-top:5px;font-size:13.5px;color:#535b7d}
.ruler .ax span{position:absolute;transform:translateX(-50%);white-space:nowrap}
[data-testid="stDeckGlJsonChart"]{background:#16204a;border-radius:14px;overflow:hidden}

/* result panel, best-value cards, gauge, legends */
.panel{background:#16204a linear-gradient(150deg,#3a4cb0,#16204a 60%);color:#fff;border-radius:14px;padding:20px 22px;margin-bottom:14px}
.panel .l{font-size:14px;color:#c3cbea}.panel .v{font-size:34px;font-weight:700;line-height:1.15}
.panel .s{font-size:14.5px;color:#dfe4f7;margin-top:8px;line-height:1.5}
.deals{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:4px 0 14px}
.deal{position:relative;background:#fff;border:1px solid #dde0ec;border-radius:14px;padding:18px 20px;color:#16204a}
.deal .off{position:absolute;right:18px;top:14px;font-size:26px;font-weight:800;color:#0c5a24}
.deal .p{font-size:24px;font-weight:700}.deal .d{font-size:14.5px;color:#535b7d;line-height:1.5}
.tag{display:inline-block;padding:2px 10px;border-radius:99px;font-size:13.5px;font-weight:650}
.gauge{background:#fff;border:1px solid #dde0ec;border-radius:12px;padding:20px 24px 16px;color:#16204a;margin:8px 0 12px}
.gauge .verdict{font-size:30px;font-weight:700;line-height:1.1}
.gauge .sub{font-size:15.5px;color:#535b7d;margin:4px 0 40px}
.bar{position:relative;height:18px;border-radius:9px;display:flex;overflow:visible}
.bar i{display:block;height:100%}.bar i:first-child{border-radius:9px 0 0 9px}.bar i.last{border-radius:0 9px 9px 0}
.pin{position:absolute;top:-8px;width:4px;height:34px;margin-left:-2px;background:#16204a;border-radius:2px}
.pin span{position:absolute;bottom:37px;left:50%;transform:translateX(-50%);white-space:nowrap;font-size:14px;font-weight:650}
.pin.r span{left:auto;right:0;transform:none}.pin.f span{left:0;transform:none}
.ticks{position:relative;height:22px;margin-top:8px;font-size:13.5px;color:#535b7d}
.ticks span{position:absolute;transform:translateX(-50%);white-space:nowrap}
.leg{font-size:14px;margin:0 0 14px;line-height:1.7}.leg i{display:inline-block;width:14px;height:14px;border-radius:4px;
  margin-right:8px;vertical-align:-2px;border:1px solid rgba(0,0,0,.25)}
.leg .ramp{height:12px;border-radius:6px;margin:4px 0 2px}.leg .ends{display:flex;justify-content:space-between}
.foot{font-size:14px;color:#535b7d;line-height:1.5}
iframe[title*="folium"]{border-radius:12px}

@media(max-width:800px){.deals{grid-template-columns:minmax(0,1fr)}}
@container (max-width:760px){.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}
  .kpi{padding:12px 18px}.kpi:first-child{padding-left:18px}.kpi+.kpi{border-left:0}
  .hero.home{min-height:0}.hero.home .txt,.hero.page .txt{max-width:100%;padding:24px 20px}
  .hero.home .txt{padding-top:170px}.hero.home .art{left:0;background-size:auto 260px;background-position:38% 0;
    -webkit-mask-image:linear-gradient(#000 90px,transparent 185px);mask-image:linear-gradient(#000 90px,transparent 185px)}
  .hero .cap{display:none}.hero.page .art{left:0;opacity:.28}}
</style>
"""

TAGS = {"Underpriced": ("#d8f0de", "#0c5a24"), "Fair": ("#fbeebb", "#5c4400"), "Overpriced": ("#fadcdc", "#8e1014")}


def hero(title, course, area, members, supervisor, figures):
    """Banner of the first page. The picture is the predicted land value drawn as ridgelines."""
    return (f"<div class='hw'><div class='hero home'><div class='art'></div><div class='cap'>Predicted land value, north to south</div>"
            f"<div class='txt'><div class='ttl'>{escape(title).replace('ML-Based', 'ML‑Based')}</div>"
            f"<div class='who'>{escape(course)}<br>Study area: {escape(area)}<br>"
            f"<b>Group members:</b> {escape(members)}<br><b>Supervisor:</b> {escape(supervisor)}</div></div>"
            f"{kpis(figures)}</div></div>")


def page_hero(name, purpose, title, members, supervisor, x=27):
    """Banner of the other pages: page name and purpose, then project title, members and supervisor."""
    return (f"<div class='hw'><div class='hero page'><div class='art' style='--x:{x}%'></div><div class='txt'>"
            f"<div class='ttl'>{escape(name)}</div><div class='sub'>{escape(purpose)}</div>"
            f"<div class='who'><b>{escape(title)}</b><br>{escape(members)}<br>Supervisor: {escape(supervisor)}</div></div></div></div>")


def note(text):
    return f"<div class='note'>{escape(text)}</div>"


def kpis(items):
    return "<div class='kpis'>" + "".join(
        f"<div class='kpi'><div class='v'>{escape(v)}</div><div class='l'>{escape(l)}</div></div>"
        for v, l in items) + "</div>"


def result(unit, total, area, zoning, index, lat, lon):
    return (f"<div class='panel'><div class='l'>Predicted value</div><div class='v'>{unit:,.0f} TL/m²</div>"
            f"<div class='s'>Total for {area:,.0f} m²: <b>{total:,.0f} TL</b><br>"
            f"Price index: <b>{index:,.0f}</b> (median = 100)<br>{escape(str(zoning))}<br>"
            f"{lat:.5f}, {lon:.5f}</div></div>")


def tag(cls):
    bg, fg = TAGS[cls]
    return f"<span class='tag' style='background:{bg};color:{fg}'>{escape(cls)}</span>"


def _off(ratio):
    return f"<div class='off' title='Below the predicted value'>−{(1 - ratio) * 100:.0f}%</div>" if ratio < 0.995 else ""


def popup(r, color):
    """Listing card shown in the map popup (inline styles: it is drawn inside the map frame)."""
    pos = min(100, max(0, r.value_ratio / 2 * 100))
    return (f"<div style='font:14px/1.5 \"Source Sans\",\"Segoe UI\",sans-serif;color:{INK};width:230px'>"
            f"<div style='font-size:20px;font-weight:700'>{r.price_try:,.0f} TL</div>"
            f"<div>Listing #{int(r.id)} · {escape(str(r.zoning_status))}<br>{r.area_m2:,.0f} m² · {escape(str(r.get('listing_date', '')))}</div>"
            f"<div style='display:flex;justify-content:space-between;margin-top:8px'><span>Asking<br><b>{r.unit_tl_m2:,.0f}</b> TL/m²</span>"
            f"<span style='text-align:right'>Predicted<br><b>{r.pred_tl_m2:,.0f}</b> TL/m²</span></div>"
            f"<div style='position:relative;height:8px;border-radius:4px;background:#ebedf6;margin:10px 0 6px'>"
            f"<div style='position:absolute;left:50%;top:-3px;width:2px;height:14px;background:{INK}'></div>"
            f"<div style='position:absolute;left:{pos:.0f}%;top:-3px;width:14px;height:14px;margin-left:-7px;border-radius:50%;"
            f"background:{color};border:2px solid #fff;box-shadow:0 0 0 1px {INK}'></div></div>"
            f"<b>{escape(str(r.value_class))}</b>, asking / predicted = {r.value_ratio:.2f}</div>")


def ruler(values, colors, mine=None):
    """All asking prices (TL/m²) as ticks on a log scale, with the selected place marked."""
    from math import floor, ceil, log10
    lo, hi = floor(log10(min(values)) * 2) / 2, ceil(log10(max(values)) * 2) / 2
    pos = lambda v: min(100.0, max(0.0, (log10(v) - lo) / (hi - lo) * 100))
    ticks = "".join(f"<i style='left:{pos(v):.2f}%;background:{c}'></i>" for v, c in zip(values, colors))
    ax = "".join(f"<span style='left:{pos(10 ** k):.1f}%'>{10 ** k:,}</span>" for k in range(ceil(lo), floor(hi) + 1)
                 if 3 < pos(10 ** k) < 97)
    me, text = "", "Each line is one listing, coloured by value class. Click the map to place your point on the scale."
    if mine:
        p = pos(mine); side = " r" if p > 85 else " f" if p < 15 else ""
        share = sum(v < mine for v in values) / len(values) * 100
        me = f"<div class='me{side}' style='left:{p:.2f}%'><span>Selected place {mine:,.0f} TL/m²</span></div>"
        text = f"The predicted value here is higher than the asking price of {share:.0f}% of the listings."
    return (f"<div class='ruler'><div class='h'>Where this place stands among {len(values)} listings</div><div class='s'>{text}</div>"
            f"<div class='track'>{ticks}{me}</div><div class='ax'>{ax}</div><div class='foot'>Asking price, TL/m² (log scale)</div></div>")


def deals(rows):
    """Cards for the best-value listings (rows of the listing table)."""
    return "<div class='deals'>" + "".join(
        f"<div class='deal'>{tag(r.value_class)}{_off(r.value_ratio)}<div class='p'>{r.price_try:,.0f} TL</div>"
        f"<div class='d'>Listing #{int(r.id)} · {escape(str(r.zoning_status))} · {r.area_m2:,.0f} m²<br>"
        f"Asking {r.unit_tl_m2:,.0f}, predicted {r.pred_tl_m2:,.0f} TL/m²</div></div>"
        for r in rows.itertuples()) + "</div>"


def gauge(ratio, band, label, asking_total, pred_total):
    """Asking price on a scale around the predicted value; the fair band is in the middle."""
    half = max(0.5, band * 2)                       # the scale covers 1 ± half of the predicted value
    pos = lambda r: min(100.0, max(0.0, (r - 1 + half) / (2 * half) * 100))
    lo, hi, p = pos(1 - band), pos(1 + band), pos(ratio)
    diff = (ratio - 1) * 100
    sub = (f"{abs(diff):.0f}% {'above' if diff > 0 else 'below'} the predicted value"
           if abs(diff) >= 0.5 else "Equal to the predicted value")
    side = " r" if p > 80 else " f" if p < 20 else ""
    return (f"<div class='gauge'><div class='verdict' style='color:{TAGS[label][1]}'>{label}</div>"
            f"<div class='sub'>{sub}. Fair band: ±{band:.0%}</div>"
            f"<div class='bar'><i style='width:{lo}%;background:#1a9641'></i>"
            f"<i style='width:{hi - lo}%;background:#f0c419'></i>"
            f"<i class='last' style='width:{100 - hi}%;background:#d7191c'></i>"
            f"<div class='pin{side}' style='left:{p}%'><span>Asking {asking_total:,.0f} TL</span></div></div>"
            f"<div class='ticks'><span style='left:{lo}%'>{pred_total * (1 - band):,.0f}</span>"
            f"<span style='left:{hi}%'>{pred_total * (1 + band):,.0f}</span></div></div>")


def legend(title, items):
    return f"<div class='leg'><b>{escape(title)}</b>" + "".join(
        f"<div><i style='background:{c}'></i>{escape(t)}</div>" for t, c in items) + "</div>"


def ramp(title, vmin, vmax, stops):
    return (f"<div class='leg'><b>{escape(title)}</b><div class='ramp' style='background:linear-gradient(to right,{stops})'>"
            f"</div><div class='ends'><span>{vmin:,.0f}</span><span>{vmax:,.0f}</span></div></div>")
