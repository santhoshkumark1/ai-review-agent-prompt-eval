"""Shared Streamlit helpers: import path, theme, hero, highlighted document views and finding cards."""
from __future__ import annotations

import html
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import plotly.graph_objects as go  # noqa: E402
import plotly.io as pio  # noqa: E402
import streamlit as st  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

STATIC = Path(__file__).resolve().parent / "static"
ACCENT, MUTED, GRID = "#c9a96e", "#8b93a7", "rgba(255,255,255,0.06)"
# One fixed color per error type, used for highlights, cards and charts.
TYPE_COLORS = {
    "missing_requirement": "#d9707f", "invented_content": "#e2b65c", "incorrect_ordering": "#9fb4d9",
    "duplicate_information": "#b48ee0", "inconsistent_value": "#ef8f5b", "incorrect_categorization": "#6f8fd6",
    "formatting_difference": "#8b93a7", "unsupported_claim": "#5bb89a",
}
REVIEWER_COLORS = {"deterministic": "#c9a96e", "v1": "#6f8fd6", "v2": "#5bb89a", "v3": "#d9707f"}

pio.templates["signal"] = go.layout.Template(layout=dict(
    title=dict(font=dict(family="Space Grotesk, Inter, sans-serif", size=15, color="#e6e9f2"), x=0.01, xanchor="left",
               y=0.97, yanchor="top", yref="container"),
    colorway=["#c9a96e", "#6f8fd6", "#5bb89a", "#d9707f", "#9fb4d9", "#d9a55b"],
))
PLOT_LAYOUT = dict(
    template="plotly_dark+signal", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="Inter, sans-serif", color="#aab2c5", size=12), margin=dict(l=10, r=16, t=84, b=10),
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title_text="", bgcolor="rgba(0,0,0,0)"),
    hoverlabel=dict(bgcolor="#141b2e", bordercolor="#2a3352", font=dict(color="#e6e9f2")),
    xaxis=dict(gridcolor=GRID, zeroline=False, linecolor=GRID), yaxis=dict(gridcolor=GRID, zeroline=False, linecolor=GRID),
)

_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500;600&display=swap');
:root { --accent:#c9a96e; --accent2:#9fb4d9; --panel:#11182b; --panel2:#141b2e; --line:rgba(255,255,255,.08);
        --muted:#8b93a7; --text:#e6e9f2; --good:#5bb89a; --bad:#d9707f; }
[data-testid="stAppViewContainer"] {
  background:
    radial-gradient(1200px 500px at 15% -10%, rgba(201,169,110,.16), transparent 60%),
    radial-gradient(900px 420px at 95% 0%, rgba(159,180,217,.10), transparent 60%),
    #0a0e1a;
}
[data-testid="stHeader"] { background: transparent; }
[data-testid="stSidebar"] { border-right: 1px solid var(--line); }
.block-container { padding-top: 2.2rem; max-width: 1400px; }

/* hero */
.hero { position:relative; padding:28px 30px 24px; border-radius:20px; margin-bottom:22px; overflow:hidden;
  background: linear-gradient(135deg, rgba(201,169,110,.20), rgba(159,180,217,.06) 55%, rgba(20,27,46,.6));
  border:1px solid rgba(201,169,110,.28); box-shadow: 0 20px 60px -30px rgba(201,169,110,.55); }
.hero:after { content:""; position:absolute; inset:0; pointer-events:none;
  background-image: linear-gradient(var(--line) 1px, transparent 1px), linear-gradient(90deg, var(--line) 1px, transparent 1px);
  background-size: 28px 28px; mask-image: linear-gradient(90deg, transparent 35%, #000 100%); opacity:.55; }
.hero .eyebrow { font: 600 11px/1 Inter, sans-serif; letter-spacing:.18em; text-transform:uppercase; color:var(--accent2); }
.hero h1 { font-family:'Space Grotesk', sans-serif !important; font-size:2.4rem !important; font-weight:700 !important;
  margin:.35rem 0 .2rem !important; padding:0 !important; line-height:1.1 !important;
  background: linear-gradient(90deg, #fff 10%, #e9d8b4 55%, #c9a96e);
  -webkit-background-clip:text; background-clip:text; color:transparent; }
.hero p { color:#b7bfd3; margin:0 0 14px; font-size:.98rem; }
.pills { display:flex; flex-wrap:wrap; gap:8px; position:relative; z-index:1; }
.pill { font:500 12px/1 Inter, sans-serif; padding:7px 11px; border-radius:999px; border:1px solid var(--line);
  background: rgba(10,14,26,.55); color:#cfd5e4; display:inline-flex; align-items:center; gap:7px; }
.pill .dot { width:7px; height:7px; border-radius:50%; background:var(--good); box-shadow:0 0 10px var(--good); }
.pill.warn .dot { background:#e2b65c; box-shadow:0 0 10px #e2b65c; }

/* KPI cards */
.kpis { display:grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap:14px; margin: 4px 0 10px; }
@media (max-width: 900px) { .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
.kpi { position:relative; padding:16px 16px 12px; border-radius:16px; background: linear-gradient(180deg, var(--panel2), var(--panel));
  border:1px solid var(--line); overflow:hidden; transition: transform .15s ease, border-color .15s ease; }
.kpi:hover { transform: translateY(-2px); border-color: rgba(201,169,110,.45); }
.kpi:before { content:""; position:absolute; left:0; top:0; right:0; height:2px; background: var(--c, var(--accent)); opacity:.9; }
.kpi .label { font:600 11px/1.2 Inter, sans-serif; letter-spacing:.08em; text-transform:uppercase; color:var(--muted); }
.kpi .value { font:600 1.65rem/1.15 'JetBrains Mono', ui-monospace, monospace; color:var(--text); margin:8px 0 2px; white-space:nowrap; }
.kpi .sub { font:500 12px/1.3 Inter, sans-serif; color:var(--muted); min-height:16px; }
.kpi .sub.up { color: var(--good); } .kpi .sub.down { color: var(--bad); }

/* section titles */
.section { display:flex; align-items:baseline; gap:12px; margin: 30px 0 6px; }
.section h3 { font-family:'Space Grotesk', sans-serif; font-size:1.3rem; margin:0; padding:0; color:var(--text); }
.section span { color: var(--muted); font-size:.85rem; }
.section:before { content:""; width:4px; height:18px; border-radius:2px; align-self:center;
  background: linear-gradient(180deg, var(--accent), var(--accent2)); }

/* built-in widgets */
[data-testid="stMetric"] { background: linear-gradient(180deg, var(--panel2), var(--panel)); border:1px solid var(--line);
  border-radius:16px; padding:14px 16px; }
[data-testid="stMetricValue"] { font-family:'JetBrains Mono', monospace; }
[data-testid="stPlotlyChart"] { background: linear-gradient(180deg, rgba(20,27,46,.75), rgba(17,24,43,.75));
  border:1px solid var(--line); border-radius:16px; padding:6px 10px; }
[data-testid="stDataFrame"] { border:1px solid var(--line); border-radius:14px; overflow:hidden; }
[data-testid="stTabs"] button[role="tab"] { font-weight:600; }
[data-testid="stExpander"] details { border-radius:14px; border:1px solid var(--line); background: var(--panel); }
[data-testid="stAlert"] { border-radius:14px; }
.stButton button[kind="primary"], .stFormSubmitButton button[kind="primary"] {
  background: linear-gradient(90deg, var(--accent), #a8854c); border:0; color:#15110a !important;
  box-shadow: 0 8px 24px -10px rgba(201,169,110,.8); }
.stButton button[kind="secondary"] { border-radius:12px; border:1px solid var(--line); background: var(--panel); }
.stButton button[kind="secondary"]:hover { border-color: var(--accent); color:#fff; }

/* document view */
.doc { font: 500 12.5px/1.55 'JetBrains Mono', ui-monospace, monospace; background: var(--panel); border:1px solid var(--line);
  border-radius:14px; padding:12px 0; overflow-x:auto; }
.doc .ln { display:flex; gap:10px; padding:2px 14px; white-space:pre-wrap; word-break:break-word; border-left:3px solid transparent; }
.doc .ln .no { color:#4c5672; min-width:22px; text-align:right; user-select:none; }
.doc .ln.hit { background: color-mix(in srgb, var(--c) 14%, transparent); border-left-color: var(--c); }
.doc .tag { font:600 10px/1 Inter, sans-serif; padding:3px 6px; border-radius:6px; background: var(--c); color:#0a0e1a;
  margin-left:auto; white-space:nowrap; align-self:center; }
.doc .doc-title { font:600 11px/1 Inter, sans-serif; letter-spacing:.08em; text-transform:uppercase; color:var(--muted); padding:0 14px 8px; }
.finding { border:1px solid var(--line); border-left:4px solid var(--c); border-radius:14px; padding:12px 14px; margin:8px 0;
  background: linear-gradient(180deg, var(--panel2), var(--panel)); }
.finding .top { display:flex; gap:10px; align-items:center; flex-wrap:wrap; }
.finding .type { font:700 12px/1 Inter, sans-serif; color: var(--c); text-transform:uppercase; letter-spacing:.06em; }
.finding .rid { font:600 12px/1 'JetBrains Mono', monospace; color:#cfd5e4; background:#1b2440; padding:3px 7px; border-radius:6px; }
.finding .conf { margin-left:auto; color:var(--muted); font-size:12px; }
.finding .ev { font: 12px/1.45 'JetBrains Mono', monospace; color:#cfd5e4; margin-top:8px; }
.finding .ev b { font-family: Inter, sans-serif; color: var(--muted); font-weight:600; display:inline-block; min-width:92px; }
.finding .fix { margin-top:8px; font: 12px/1.45 'JetBrains Mono', monospace; }
.finding .fix del { color:#e79aa5; background:rgba(217,112,127,.12); text-decoration: line-through; }
.finding .fix ins { color:#8fd9bd; background:rgba(91,184,154,.12); text-decoration:none; }
.finding .why { color:#b7bfd3; font-size:13px; margin-top:6px; }
.pipe { display:flex; gap:0; margin: 2px 0 14px; border:1px solid var(--line); border-radius:16px; overflow:hidden;
  background: linear-gradient(180deg, var(--panel2), var(--panel)); }
.pipe .step { flex:1; padding:12px 16px; position:relative; border-right:1px solid var(--line); }
.pipe .step:last-child { border-right:0; }
.pipe .step .n { font:700 10px/1 Inter, sans-serif; letter-spacing:.12em; color:var(--muted); text-transform:uppercase; }
.pipe .step .t { font:600 15px/1.2 'Space Grotesk', sans-serif; color:var(--text); margin-top:6px; display:flex; align-items:center; gap:8px; }
.pipe .step .d { font:500 12px/1.3 Inter, sans-serif; color:#aab2c5; margin-top:3px; }
.pipe .dot { width:8px; height:8px; border-radius:50%; background:var(--good); box-shadow:0 0 10px var(--good); }
.pipe .warn .dot { background:#e2b65c; box-shadow:0 0 10px #e2b65c; } .pipe .bad .dot { background:var(--bad); box-shadow:0 0 10px var(--bad); }
.chips { display:flex; flex-wrap:wrap; gap:8px; margin: 0 0 16px; }
.chip { font:600 12px/1 Inter, sans-serif; padding:7px 10px; border-radius:10px; border:1px solid color-mix(in srgb, var(--c) 50%, transparent);
  background: color-mix(in srgb, var(--c) 12%, transparent); color:#e6e9f2; display:inline-flex; gap:8px; align-items:center; }
.chip b { color: var(--c); font-family:'JetBrains Mono', monospace; }
.chip.zero { opacity:.35; }
.diff .ln.add { background: rgba(91,184,154,.12); border-left-color:#5bb89a; }
.diff .ln.del { background: rgba(217,112,127,.12); border-left-color:#d9707f; text-decoration: line-through; color:#c78f99; }
.diff .ln .sign { color:#4c5672; min-width:12px; }
.badge { font:600 11px/1 Inter, sans-serif; padding:4px 8px; border-radius:999px; border:1px solid var(--line); color:#cfd5e4; }
.badge.warn { border-color:#e2b65c; color:#e2b65c; } .badge.ok { border-color: var(--good); color: var(--good); }
.badge.bad { border-color: var(--bad); color: var(--bad); }
</style>
"""




def page_header(title: str, subtitle: str | None = None, pills: list[tuple[str, str]] | None = None) -> None:
    """Page config, theme CSS, logo and a hero banner. pills: [(text, 'ok'|'warn')]."""
    st.set_page_config(page_title=f"{title} · AI Review Agent", page_icon=str(STATIC / "mark.svg"), layout="wide")
    st.logo(str(STATIC / "logo.svg"), icon_image=str(STATIC / "mark.svg"), size="large")
    st.html(_CSS)
    pills = pills or []
    pill_html = "".join(f'<span class="pill {"warn" if kind == "warn" else ""}"><span class="dot"></span>{html.escape(t)}</span>'
                        for t, kind in pills)
    st.html(f"""
    <div class="hero">
      <div class="eyebrow">Prompt engineering &amp; evaluation</div>
      <h1>{html.escape(title)}</h1>
      {f"<p>{html.escape(subtitle)}</p>" if subtitle else ""}
      <div class="pills">{pill_html}</div>
    </div>""")


def section(title: str, note: str | None = None) -> None:
    st.html(f'<div class="section"><h3>{html.escape(title)}</h3>{f"<span>{html.escape(note)}</span>" if note else ""}</div>')


def kpi_cards(cards: list[dict]) -> None:
    """cards: [{label, value, sub?, color?}]"""
    parts = [f'<div class="kpi" style="--c:{c.get("color", ACCENT)}"><div class="label">{html.escape(c["label"])}</div>'
             f'<div class="value">{html.escape(str(c["value"]))}</div><div class="sub">{html.escape(c.get("sub", ""))}</div></div>'
             for c in cards]
    st.html(f'<div class="kpis">{"".join(parts)}</div>')


def _squash(s: str) -> str:
    return " ".join(s.replace("*", "").split()).lower()


def doc_view(title: str, text: str, marks: list[tuple[str, str]]) -> None:
    """Render a document with numbered lines; lines containing a marked quote are highlighted.
    marks: [(quote, error_type)]. All document text is HTML-escaped."""
    lines = text.splitlines()
    out = [f'<div class="doc"><div class="doc-title">{html.escape(title)}</div>']
    for n, line in enumerate(lines, 1):
        hit = next((t for q, t in marks if q.strip() and (_squash(q) in _squash(line) or (_squash(line) and _squash(line) in _squash(q)
                                                                                           and len(_squash(line)) > 12))), None)
        cls, style, tag = "ln", "", ""
        if hit:
            cls, style = "ln hit", f' style="--c:{TYPE_COLORS[hit]}"'
            tag = f'<span class="tag">{hit.replace("_", " ")}</span>'
        out.append(f'<div class="{cls}"{style}><span class="no">{n}</span><span>{html.escape(line) or "&nbsp;"}</span>{tag}</div>')
    out.append("</div>")
    st.html("".join(out))


def finding_card(i: int, f: dict, status: str = "") -> None:
    c = f["suggested_correction"]
    color = TYPE_COLORS[f["error_type"]]
    fix = ""
    if c["action"] == "insert":
        fix = f'<b>insert</b> <ins>{html.escape(c["replace_with"])}</ins>'
    elif c["action"] == "delete":
        fix = f'<b>delete</b> <del>{html.escape(c["find"])}</del>'
    elif c["action"] == "move":
        fix = f'<b>move</b> {html.escape(c["find"][:90])} to its source position'
    else:
        fix = f'<b>replace</b> <del>{html.escape(c["find"])}</del> → <ins>{html.escape(c["replace_with"]) or "(remove)"}</ins>'
    badge = ""
    if status:
        kind = {"applied": "ok", "pending_approval": "warn", "rejected_by_user": "bad"}.get(status, "")
        badge = f'<span class="badge {kind}">{html.escape(status.replace("_", " "))}</span>'
    src = f'<div class="ev"><b>Source</b>{html.escape(f["source_evidence"])}</div>' if f["source_evidence"] else ""
    gen = f'<div class="ev"><b>Generated</b>{html.escape(f["generated_evidence"])}</div>' if f["generated_evidence"] else ""
    st.html(f"""<div class="finding" style="--c:{color}"><div class="top"><span class="rid">#{i}</span>
      <span class="type">{f["error_type"].replace("_", " ")}</span>{f'<span class="rid">{html.escape(f["requirement_id"])}</span>' if f["requirement_id"] else ""}
      {badge}<span class="conf">confidence {f["confidence"]:.2f}</span></div>{src}{gen}<div class="fix">{fix}</div>
      {f'<div class="why">{html.escape(f["explanation"])}</div>' if f.get("explanation") else ""}</div>""")


def pipeline(steps: list[tuple[str, str, str]]) -> None:
    """steps: [(name, detail, 'ok'|'warn'|'bad')] shown as a numbered strip."""
    parts = [f'<div class="step {kind}"><div class="n">Step {i}</div><div class="t"><span class="dot"></span>{html.escape(name)}</div>'
             f'<div class="d">{html.escape(detail)}</div></div>' for i, (name, detail, kind) in enumerate(steps, 1)]
    st.html(f'<div class="pipe">{"".join(parts)}</div>')


def type_chips(types: list[str]) -> None:
    parts = []
    for t, color in TYPE_COLORS.items():
        n = types.count(t)
        parts.append(f'<span class="chip {"zero" if not n else ""}" style="--c:{color}"><b>{n}</b>{t.replace("_", " ")}</span>')
    st.html(f'<div class="chips">{"".join(parts)}</div>')


def findings_donut(types: list[str]) -> go.Figure:
    labels = [t for t in TYPE_COLORS if t in types]
    fig = go.Figure(go.Pie(labels=[t.replace("_", " ") for t in labels], values=[types.count(t) for t in labels], hole=0.62,
                           marker=dict(colors=[TYPE_COLORS[t] for t in labels], line=dict(color="#0a0e1a", width=2)),
                           textinfo="value", sort=False, domain=dict(x=[0.08, 0.92], y=[0.04, 0.86])))
    fig.update_layout(**{**PLOT_LAYOUT, "margin": dict(l=10, r=10, t=44, b=16)}, title="By error type", height=320, showlegend=False,
                      annotations=[dict(text=f"<b>{len(types)}</b><br>findings", showarrow=False, font=dict(size=15, color="#e6e9f2"))])
    return fig


def diff_view(before: str, after: str) -> None:
    """Line diff of the generated document vs the corrected one (green = added/changed, red = removed)."""
    import difflib

    out = ['<div class="doc diff"><div class="doc-title">Changes applied to the generated document</div>']
    for line in difflib.ndiff(before.splitlines(), after.splitlines()):
        tag, text = line[:2], line[2:]
        if tag == "? ":
            continue
        cls = {"+ ": "ln add", "- ": "ln del"}.get(tag, "ln")
        out.append(f'<div class="{cls}"><span class="sign">{tag.strip()}</span><span>{html.escape(text) or "&nbsp;"}</span></div>')
    out.append("</div>")
    st.html("".join(out))
