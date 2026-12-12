"""Floodix versi Streamlit: analisis foto genangan + peta laporan, dalam satu aplikasi.

Model, overlay, dan laporan contoh dipakai langsung dari folder backend/ (kode yang sama dengan API),
jadi persentase genangan di sini sama persis dengan versi React + FastAPI. Tampilan meniru versi React
(src/style.css): pita laut, panel putih, warna tingkat genangan yang sama.

Jalankan lokal (dari root repo):
    streamlit run demo_streamlit/streamlit_app.py
"""
import base64
import html
import json
import math
import sys
import threading
import time
import uuid
from pathlib import Path

import cv2
import folium
import numpy as np
import streamlit as st
from streamlit_folium import st_folium

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app import HERE, MODEL_NAME, SPECS, encode_photo_jpg, make_overlay_png  # noqa: E402
from predict import FloodPredictor  # noqa: E402
from seed_demo import DEMO, DEMO_DIR  # noqa: E402

ASSETS = ROOT / "src" / "assets"
LOCATIONS_JSON = ROOT / "src" / "data" / "jakarta-locations.json"
CAMPUS = (-6.20201, 106.78113)
JAKARTA_CENTER = (-6.200, 106.830)
MAX_REPORTS = 200
TILES = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
TILES_ATTR = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'

SEVERITY = [  # sama dengan src/reports.js
    ("luas", "Genangan luas", 25, "#d6127e"),
    ("sedang", "Genangan sedang", 5, "#a8551b"),
    ("kecil", "Genangan kecil", 0, "#3d8fc6"),
]

st.set_page_config(page_title="Floodix", page_icon=str(ASSETS / "floodix.ico"), layout="wide")


# ---------- sumber daya bersama (dimuat sekali untuk semua pengunjung) ----------

@st.cache_resource(show_spinner="Memuat model...")
def load_model():
    return FloodPredictor(HERE / SPECS[MODEL_NAME]), threading.Lock()


def analyse(img_rgb):
    fp, lock = load_model()
    with lock:  # satu inferensi dalam satu waktu, seperti di backend
        out = fp.predict(img_rgb, with_attention=False)
    return {
        "photo": encode_photo_jpg(img_rgb),
        "overlay": make_overlay_png(img_rgb, out["mask"]),
        "pct": round(out["flood_percent"], 2),
        "dark": bool(out["is_dark"]),
    }


@st.cache_resource(show_spinner="Menyiapkan laporan contoh...")
def report_store():
    """Laporan disimpan di memori server: hilang kalau aplikasi restart, laporan contoh dibuat ulang."""
    now = time.time()
    reports = []
    for name, place, lat, lon, hours_ago in DEMO:
        bgr = cv2.imread(str(DEMO_DIR / name), cv2.IMREAD_COLOR)
        if bgr is None:
            continue
        res = analyse(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        reports.append({"id": uuid.uuid4().hex, "lat": lat, "lon": lon, "place": place,
                        "created": now - hours_ago * 3600, "demo": True, **res})
    return {"reports": reports, "lock": threading.Lock()}


@st.cache_resource(show_spinner=False)
def naming_index():
    rows = json.loads(LOCATIONS_JSON.read_text(encoding="utf-8"))
    streets = [r for r in rows if r[3] == "street" and r[0].lower().startswith(("jalan", "gang", "jl"))]
    areas = [r for r in rows if r[3] == "area"]
    pack = lambda rs: ([r[0] for r in rs], np.array([[r[1], r[2]] for r in rs], dtype=np.float64))
    return pack(streets), pack(areas)


def name_for_point(lat, lon):
    """Jalan terdekat (<= 250 m) + daerah terdekat (<= 2 km), sama dengan nameForPoint di src/locations.js."""
    scale = math.cos(math.radians(lat))
    parts = []
    for (names, coords), limit in zip(naming_index(), (250, 2000)):
        d = np.hypot(coords[:, 0] - lat, (coords[:, 1] - lon) * scale) * 111_320
        i = int(np.argmin(d))
        if d[i] <= limit and names[i] not in parts:
            parts.append(names[i])
    return ", ".join(parts)


@st.cache_data(show_spinner=False)
def asset_uri(name):
    mime = {"webp": "image/webp", "jpg": "image/jpeg", "png": "image/png"}[name.rsplit(".", 1)[1]]
    return f"data:{mime};base64," + base64.b64encode((ASSETS / name).read_bytes()).decode()


def data_uri(data, mime):
    return f"data:{mime};base64," + base64.b64encode(data).decode()


# ---------- bantuan tampilan ----------

def severity_of(pct):
    return next(s for s in SEVERITY if pct >= s[2])


def chip(pct):
    _, label, _, color = severity_of(pct)
    return f'<span class="chip" style="--c:{color}">{label}</span>'


def time_ago(ts):
    s = time.time() - ts
    if s < 60:
        return "baru saja"
    if s < 3600:
        return f"{int(s // 60)} menit lalu"
    if s < 86400:
        return f"{int(s // 3600)} jam lalu"
    return f"{int(s // 86400)} hari lalu"


def title(r):
    return r["place"] or f'{r["lat"]:.4f}, {r["lon"]:.4f}'


def fmt(pct):
    return f"{pct:.1f}".replace(".", ",")


def md(text):
    st.markdown(text, unsafe_allow_html=True)


CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Overpass:wght@400;600;700;800&display=swap');
:root { --sea:#bfe3ee; --sea-deep:#9fd2e2; --land:#fbfbf2; --ink:#13242e; --muted:#4b5e67; --line:#d8dccd;
  --contour:#a8551b; --route:#d6127e; }
html, body, .stApp, .stMarkdown p, .stMarkdown span, .stMarkdown div, label p, button p, input,
[data-testid="stCaptionContainer"], [data-testid="stFileUploaderDropzoneInstructions"] span {
  font-family:'Overpass', system-ui, sans-serif !important; }
.stApp { background: var(--land); color: var(--ink); }
[data-testid="stHeader"], #MainMenu, footer, [data-testid="stDecoration"], [data-testid="stToolbar"] { display:none !important; }
[data-testid="stMain"] { overflow-x: clip; }
.block-container { padding: 0 max(16px, 4vw) 64px !important; max-width: 1272px; }
.stMarkdown h1, .stMarkdown h2, .stMarkdown h3 { font-family:'Overpass', system-ui, sans-serif !important;
  font-weight:800 !important; letter-spacing:-.02em; color: var(--ink); padding:0; margin:0; }
.stMarkdown a { color: inherit; }
[data-testid="stHeadingWithActionElements"] a, .stMarkdown h1 a, .stMarkdown h2 a { display:none !important; }

/* kepala halaman */
.topbar { margin-inline: calc(50% - 50vw); padding-inline: calc(50vw - 50%); border-bottom:2px solid var(--ink); }
.topbar-in { display:flex; justify-content:space-between; align-items:center; gap:12px; min-height:64px; }
.brand { display:flex; align-items:center; gap:10px; font-size:1.35rem; font-weight:800; letter-spacing:-.03em;
  color:var(--ink) !important; text-decoration:none !important; }
.brand-mark { display:grid; justify-items:start; place-content:center; gap:3px; width:30px; height:30px; border-radius:50%;
  background:var(--sea); box-shadow: inset 0 0 0 2px var(--ink); }
.brand-mark i { width:14px; height:2px; border-radius:2px; background:var(--ink); }
.brand-mark i:nth-child(2) { width:10px; } .brand-mark i:nth-child(3) { width:6px; }
.nav { display:flex; gap:clamp(2px, 2vw, 20px); }
.nav a { padding:10px 6px; color:var(--muted) !important; font-size:.9375rem; font-weight:600; text-decoration:none !important; }
.nav a:hover { color:var(--ink) !important; }
.nav a.on { color:var(--ink) !important; box-shadow: inset 0 -3px var(--route); }

/* pita laut selebar layar */
.band { margin-inline: calc(50% - 50vw); padding-inline: calc(50vw - 50%); background: var(--sea); }
.hero { display:grid; grid-template-columns: minmax(0,1fr) minmax(0,1.05fr); align-items:center;
  gap: clamp(24px, 4vw, 64px); padding-block: clamp(32px, 5vw, 64px); }
.hero h1 { font-size: clamp(2.25rem, 4.4vw, 3.25rem) !important; line-height:1.05; max-width:14ch; }
.hero-copy p { margin-top:18px; max-width:44ch; font-size: clamp(1.0625rem, 1.4vw, 1.1875rem); }
.actions { display:flex; flex-wrap:wrap; gap:10px; margin-top:26px; }
.btn { display:inline-flex; justify-content:center; align-items:center; min-height:44px; padding:8px 20px;
  border:2px solid var(--ink); border-radius:6px; font-size:.9375rem; font-weight:700; text-decoration:none !important; }
.btn.primary { color:#fff !important; background:var(--ink); }
.btn.primary:hover { background:#24404d; border-color:#24404d; }
.btn.secondary { color:var(--ink) !important; background:transparent; }
.btn.secondary:hover { background:#fff; }
.hero-photo .pair { display:grid; grid-template-columns: repeat(2, minmax(0,1fr)); gap:10px; }
.hero-photo img { display:block; width:100%; height: clamp(260px, 36vw, 470px); object-fit:cover;
  border:2px solid var(--ink); border-radius:6px; background:var(--sea-deep); }
.hero-photo .cap { display:grid; grid-template-columns: repeat(2, minmax(0,1fr)); gap:10px; margin-top:8px;
  font-size:.875rem; font-weight:600; }
.section-title, .st-key-sec_analisis h2 { font-size: clamp(2rem, 3.4vw, 2.6rem) !important; padding-top: clamp(28px, 4vw, 52px) !important;
  margin-bottom: 6px !important; }
.st-key-sec_analisis h2 { font-family:'Overpass', system-ui, sans-serif !important; font-weight:800 !important; letter-spacing:-.02em; color:var(--ink); padding-bottom:0 !important; }

/* panel putih */
.st-key-panel_upload, .st-key-panel_result, .st-key-panel_detail { background:#fff; border:1px solid var(--line);
  border-radius:8px; padding: clamp(16px, 2vw, 24px); }
.panel-title { font-size:1.125rem; font-weight:800; margin-bottom:4px; }
.step { font-size:.95rem; font-weight:800; margin-top:6px; }
[data-testid="stFileUploaderDropzone"] { display:flex !important; flex-direction:column !important; align-items:center !important;
  justify-content:center !important; gap:8px; min-height:190px; border:2px dashed #9fb6bd !important; border-radius:6px;
  background:#f3f9fa; text-align:center; }
[data-testid="stFileUploaderDropzone"]::before { content:'Tarik foto ke sini'; font-weight:800; font-size:1rem; }
[data-testid="stFileUploaderDropzone"]:hover { border-color: var(--ink) !important; background: var(--sea); }
[data-testid="stFileUploaderDropzone"] > * { margin:0 !important; }
[data-testid="stFileUploaderDropzone"] button { border:2px solid var(--ink); font-weight:700; }
.empty { display:grid; justify-items:center; align-content:center; gap:6px; min-height:420px; padding:20px;
  border-radius:6px; text-align:center; background: repeating-linear-gradient(135deg, #f6f7ef 0 12px, var(--land) 12px 24px); }
.empty b { font-weight:800; } .empty span { max-width:34ch; color:var(--muted); font-size:.9375rem; }
.empty .ico { display:grid; place-items:center; width:44px; height:44px; border-radius:50%; background:var(--sea); font-size:20px; }
.pair-result { display:grid; grid-template-columns: repeat(2, minmax(0,1fr)); gap:10px; }
.pair-result img { display:block; width:100%; height:400px; object-fit:contain; border-radius:6px; background:var(--ink); }
.pair-result span { display:block; margin-top:6px; color:var(--muted); font-size:.85rem; }
.summary { display:flex; flex-wrap:wrap; align-items:center; gap:10px 16px; margin-top:16px; padding:14px 16px;
  border-radius:8px; background:#eef7fa; }
.pct { font-size:2.4rem; font-weight:800; line-height:1; letter-spacing:-.03em; }
.chip { display:inline-block; padding:3px 10px; border-radius:999px; background:var(--c); color:#fff; font-size:.8rem; font-weight:700; }
.muted { color: var(--muted); font-size:.9rem; }
.caution { margin-top:10px; padding:8px 12px; border-radius:8px; background:#fff3d6; }
.done { margin-top:4px; padding:14px 16px; border-radius:8px; background:#eef7fa; }
.done a { font-weight:700; }
.stButton button[kind="primary"] { min-height:44px; background:var(--ink); border:2px solid var(--ink); font-weight:700; }
.stButton button[kind="primary"]:hover { background:#24404d; border-color:#24404d; }
.stButton button[kind="primary"]:disabled { background:#dfe3d8; border-color:#dfe3d8; color:#4d5f58; }
.stButton button[kind="primary"]:disabled p { color:#4d5f58; }
.stButton button[kind="secondary"] { border:1px solid var(--line); background:#fff; }

/* peta */
.map-intro { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:end; gap:20px 48px;
  padding-block: clamp(28px, 4vw, 48px); margin-bottom:22px; }
.map-intro h1 { font-size: clamp(2.25rem, 4.4vw, 3.25rem) !important; line-height:1.05; }
.map-intro p { margin-top:10px; max-width:46ch; font-size:1.0625rem; }
.stats { display:flex; gap:10px; flex-wrap:wrap; }
.stat { min-width:130px; padding:10px 14px; border:2px solid var(--ink); border-radius:6px; background:var(--land); }
.stat b { display:block; font-size:1.5rem; font-weight:800; line-height:1.1; }
.stat b.name { font-size:1rem; line-height:1.3; padding-top:4px; }
.stat span { color:var(--muted); font-size:.8rem; }
.legend { display:flex; gap:14px; flex-wrap:wrap; font-size:.85rem; color:var(--muted); margin:0 0 8px; }
.legend i { display:inline-block; width:10px; height:10px; border-radius:50%; background:var(--c); margin-right:5px; }
.detail-img { display:block; width:100%; max-height:420px; object-fit:contain; border-radius:6px; background:var(--ink); margin-top:12px; }
.card { background:#fff; border:1px solid var(--line); border-radius:8px; padding:12px 14px; }
.card.sel { box-shadow: inset 0 0 0 1px var(--ink); background:#eef7fa; }
.card strong { display:block; line-height:1.25; }
.credit { margin-top:40px; color:var(--muted); font-size:.8rem; }

@media (max-width: 760px) {
  .hero { grid-template-columns: 1fr; }
  .pair-result img { height:260px; }
  .empty { min-height:220px; }
  .map-intro { align-items:start; }
}
</style>
"""

# Peta folium tampil di iframe sendiri, jadi gaya label pin harus ditanam ke dalam peta.
MAP_CSS = """
<link href="https://fonts.googleapis.com/css2?family=Overpass:wght@600&display=swap" rel="stylesheet">
<style>
.leaflet-tooltip.pin-label { background:#fff; border:1px solid #13242e; border-radius:4px; box-shadow:none;
  color:#13242e; font:600 11px/1.2 'Overpass', sans-serif; padding:1px 5px; }
.leaflet-tooltip.pin-label.active { background:#13242e; color:#fff; }
.leaflet-tooltip.pin-label::before { display:none; }
.leaflet-container { font-family:'Overpass', sans-serif; }
</style>
"""


def base_map(center, zoom, **kw):
    m = folium.Map(location=center, zoom_start=zoom, tiles=None, **kw)
    folium.TileLayer(TILES, attr=TILES_ATTR, max_zoom=19).add_to(m)
    m.get_root().header.add_child(folium.Element(MAP_CSS))
    return m


def topbar(view):
    on = lambda v: ' class="on"' if v == view else ""
    md(f'<div class="topbar"><div class="topbar-in">'
       f'<a class="brand" href="?view=analisis" target="_self"><span class="brand-mark"><i></i><i></i><i></i></span>Floodix</a>'
       f'<nav class="nav"><a{on("analisis")} href="?view=analisis" target="_self">Analisis foto</a>'
       f'<a{on("peta")} href="?view=peta" target="_self">Peta genangan</a></nav></div></div>')


# ---------- halaman analisis ----------

def hero():
    md('<section class="band hero"><div class="hero-copy">'
       '<h1>Laporkan genangan dengan satu foto</h1>'
       '<p>Floodix menandai area yang tergenang di foto kamu, lalu menaruhnya di peta supaya warga lain tahu '
       'jalan mana yang sebaiknya dihindari.</p>'
       '<div class="actions"><a class="btn primary" href="#analisis" target="_self">Analisis foto</a>'
       '<a class="btn secondary" href="?view=peta" target="_self">Lihat peta genangan</a></div></div>'
       '<figure class="hero-photo" style="margin:0"><div class="pair">'
       f'<img src="{asset_uri("contoh-genangan.webp")}" alt="Jalan yang tergenang air">'
       f'<img src="{asset_uri("contoh-overlay.jpg")}" alt="Foto yang sama dengan area genangan disorot biru">'
       '</div><figcaption class="cap"><span>Foto asli</span><span>Deteksi Floodix: 59% area foto tergenang</span>'
       '</figcaption></figure></section>')


def page_analysis():
    hero()
    with st.container(key="sec_analisis"):
        st.header("Analisis foto", anchor="analisis")
    left, right = st.columns([0.85, 1.15], gap="medium")

    with left.container(key="panel_upload"):
        md('<p class="panel-title">Unggah foto dan pilih lokasi</p>')
        up = st.file_uploader("Foto jalan", type=["jpg", "jpeg", "png", "webp"], label_visibility="collapsed")
        res = None
        if up is not None:
            data = up.getvalue()
            key = hash(data)
            if st.session_state.get("result_key") != key:
                bgr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
                if bgr is None:
                    st.error("File bukan gambar yang valid. Pakai JPG, PNG, atau WebP.")
                else:
                    with st.spinner("Menganalisis foto..."):
                        st.session_state.result = analyse(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
                    st.session_state.result_key = key
                    st.session_state.reported = None
            res = st.session_state.get("result") if st.session_state.get("result_key") == key else None
        location_picker(res)

    with right.container(key="panel_result"):
        md('<p class="panel-title">Hasil analisis</p>')
        if res is None:
            md('<div class="empty"><span class="ico"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" '
               'stroke="#13242e" stroke-width="2" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/>'
               '<circle cx="8.5" cy="9.5" r="1.5"/><path d="M21 16l-5-5-9 9"/></svg></span><b>Belum ada foto</b>'
               '<span>Unggah foto jalan di panel kiri. Area yang tergenang akan ditandai biru di sini.</span></div>')
            return
        md('<div class="pair-result">'
           f'<div><img src="{data_uri(res["photo"], "image/jpeg")}" alt="Foto asli"><span>Foto asli</span></div>'
           f'<div><img src="{data_uri(res["overlay"], "image/png")}" alt="Area tergenang disorot biru">'
           '<span>Area tergenang (biru)</span></div></div>'
           f'<div class="summary"><span class="pct">{fmt(res["pct"])}%</span>'
           f'<span class="muted">area foto tergenang</span>{chip(res["pct"])}</div>'
           + ('<p class="caution">Foto gelap. Periksa hasil dengan hati-hati.</p>' if res["dark"] else ""))


def location_picker(res):
    md('<p class="step">Lokasi foto</p><p class="muted">Ketuk peta di titik lokasi foto diambil.</p>')
    loc = st.session_state.get("pick", CAMPUS)
    m = base_map(loc, 16)
    folium.CircleMarker(loc, radius=9, color="#fff", weight=2, fill=True, fill_color="#d6127e",
                        fill_opacity=1).add_to(m)
    got = st_folium(m, height=260, use_container_width=True, key="picker", returned_objects=["last_clicked"])
    click = (got or {}).get("last_clicked")
    if click and (click["lat"], click["lng"]) != tuple(loc):
        st.session_state.pick = (click["lat"], click["lng"])
        st.rerun()
    place = name_for_point(*loc)
    md(f'<p class="muted"><b>{html.escape(place or "Titik terpilih")}</b><br>{loc[0]:.5f}, {loc[1]:.5f}</p>')

    sent = st.session_state.get("reported")
    if res is not None and sent:
        md(f'<div class="done">Laporan terkirim. <a href="?view=peta&id={sent}" target="_self">Lihat di peta</a></div>')
        return
    if st.button("Kirim laporan", type="primary", use_container_width=True, disabled=res is None,
                 help=None if res else "Unggah foto dulu"):
        store = report_store()
        report = {"id": uuid.uuid4().hex, "lat": loc[0], "lon": loc[1], "place": place,
                  "created": time.time(), "demo": False, **res}
        with store["lock"]:
            store["reports"].insert(0, report)
            del store["reports"][MAX_REPORTS:]
        st.session_state.reported = report["id"]
        st.rerun()


# ---------- halaman peta ----------

def report_map(reports, selected_id, key, height=600):
    lats, lons = [r["lat"] for r in reports], [r["lon"] for r in reports]
    m = base_map(((min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2), 12, control_scale=True)
    for r in reports:
        color = severity_of(r["pct"])[3]
        active = r["id"] == selected_id
        folium.CircleMarker(
            (r["lat"], r["lon"]), radius=11 if active else 8, color="#13242e" if active else "#fff",
            weight=3 if active else 2, fill=True, fill_color=color, fill_opacity=1,
            tooltip=folium.Tooltip(html.escape(title(r).split(",")[0]), permanent=True, direction="right",
                                   offset=(10, 0), class_name="pin-label active" if active else "pin-label"),
        ).add_to(m)
    return st_folium(m, height=height, use_container_width=True, key=key,
                     returned_objects=["last_object_clicked"])


def page_map():
    store = report_store()
    with store["lock"]:
        reports = sorted(store["reports"], key=lambda r: -r["created"])
    ids = [r["id"] for r in reports]
    asked = st.query_params.get("id")
    if asked in ids and st.session_state.get("asked") != asked:  # datang dari "Lihat di peta" setelah melapor
        st.session_state.asked = asked
        st.session_state.selected = asked
    if st.session_state.get("selected") not in ids:
        st.session_state.selected = ids[0] if ids else None

    day = [r for r in reports if time.time() - r["created"] < 86400]
    latest = (f'<div class="stat"><b class="name">{html.escape(title(reports[0]).split(",")[0])}</b>'
              f'<span>terbaru, {time_ago(reports[0]["created"])}</span></div>') if reports else ""
    md('<section class="band map-intro"><div><h1>Peta genangan</h1>'
       '<p>Laporan foto dari warga. Warna titik menunjukkan seberapa luas genangan di foto.</p></div>'
       f'<div class="stats"><div class="stat"><b>{len(day)}</b><span>laporan 24 jam</span></div>'
       f'<div class="stat"><b>{sum(r["pct"] >= 25 for r in day)}</b><span>genangan luas</span></div>'
       f'{latest}</div></section>')
    if not reports:
        st.info("Belum ada laporan.")
        return

    left, right = st.columns([1.6, 1], gap="medium")
    with left:
        md('<div class="legend">' + "".join(
            f'<span><i style="--c:{c}"></i>{label} ({"≥ " + str(lo) if lo else "< 5"}%)</span>'
            for _, label, lo, c in reversed(SEVERITY)) + "</div>")
        got = report_map(reports, st.session_state.selected, key="peta")
        click = (got or {}).get("last_object_clicked")
        if click and st.session_state.get("last_click") != click:
            st.session_state.last_click = click
            hit = min(reports, key=lambda r: (r["lat"] - click["lat"]) ** 2 + (r["lon"] - click["lng"]) ** 2)
            if hit["id"] != st.session_state.selected:
                st.session_state.selected = hit["id"]
                st.rerun()

    with right.container(key="panel_detail"):
        r = next(x for x in reports if x["id"] == st.session_state.selected)
        mine = r["id"] in {st.session_state.get("reported"), st.session_state.get("asked")}
        kind = "Laporan kamu" if mine else "Laporan contoh" if r["demo"] else "Laporan warga"
        md(f'<p class="muted">{kind}, {time_ago(r["created"])}</p>'
           f'<h3 style="font-size:1.5rem;line-height:1.15;margin-top:4px">{html.escape(title(r))}</h3>'
           f'<div class="summary"><span class="pct">{fmt(r["pct"])}%</span>'
           f'<span class="muted">area foto tergenang</span>{chip(r["pct"])}</div>'
           f'<img class="detail-img" src="{data_uri(r["overlay"], "image/png")}" alt="Overlay genangan">'
           f'<p class="muted" style="margin-top:8px">{r["lat"]:.5f}, {r["lon"]:.5f}</p>'
           + ('<p class="muted" style="margin-top:8px">Laporan contoh: foto dari dataset uji, lokasinya titik rawan '
              'genangan di Jakarta. Persentase dan overlay adalah hasil model sungguhan.</p>' if r["demo"] else ""))

    md('<h2 class="section-title" style="font-size:1.6rem !important">Laporan terbaru</h2>')
    cols = st.columns(3)
    for i, r in enumerate(reports[:12]):
        with cols[i % 3]:
            sel = " sel" if r["id"] == st.session_state.selected else ""
            tag = ", contoh" if r["demo"] else ""
            md(f'<div class="card{sel}"><strong>{html.escape(title(r))}</strong>'
               f'<span class="muted">{time_ago(r["created"])}{tag}</span><br>'
               f'{chip(r["pct"])} <b>{fmt(r["pct"])}%</b></div>')
            if st.button("Lihat di peta", key=f"lihat-{r['id']}", use_container_width=True):
                st.session_state.selected = r["id"]
                st.rerun()


md(CSS)
view = "peta" if st.query_params.get("view") == "peta" else "analisis"
topbar(view)
report_store()  # siapkan laporan contoh sekali saat aplikasi pertama dibuka
if view == "peta":
    page_map()
else:
    page_analysis()
md('<p class="credit">Peta © kontributor OpenStreetMap. Model: DINOv2-S + decoder, dilatih pada dataset banjir Parepare '
   'dan foto jalan kering Mapillary Vistas.</p>')
