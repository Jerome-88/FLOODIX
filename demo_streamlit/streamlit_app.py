"""Floodix versi Streamlit: analisis foto genangan + peta laporan, dalam satu aplikasi.

Model, overlay, dan laporan contoh dipakai langsung dari folder backend/ (kode yang sama dengan API),
jadi persentase genangan di sini sama persis dengan versi React + FastAPI.

Jalankan lokal (dari root repo):
    streamlit run demo_streamlit/streamlit_app.py
"""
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

st.set_page_config(page_title="Floodix", page_icon="🌊", layout="wide")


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


# ---------- tampilan ----------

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


CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Overpass:wght@400;600;800&display=swap');
:root { --sea:#bfe3ee; --land:#fbfbf2; --ink:#13242e; --muted:#4b5e67; --line:#d8dccd; --route:#d6127e; }
html, body, .stApp, .stMarkdown p, .stMarkdown span, label p, button p, input, [data-testid="stCaptionContainer"] { font-family:'Overpass', system-ui, sans-serif !important; }
.stApp { background: var(--land); color: var(--ink); }
#MainMenu, footer, [data-testid="stDecoration"] { visibility: hidden; }
.block-container { padding-top: 3.2rem; max-width: 1240px; }
h1, h2, h3 { font-family:'Overpass', system-ui, sans-serif !important; font-weight:800 !important; letter-spacing:-.02em; color: var(--ink); }
.brandbar { display:flex; align-items:baseline; gap:14px; border-bottom:2px solid var(--ink); padding-bottom:10px; margin-bottom:18px; }
.brandbar b { font-size:1.6rem; font-weight:800; letter-spacing:-.03em; }
.brandbar span { color: var(--muted); }
.hero { background: var(--sea); border:2px solid var(--ink); border-radius:10px; padding:22px 26px; margin-bottom:18px; }
.hero h1 { font-size:2.3rem; line-height:1.05; margin:0 0 8px; padding:0; }
.hero p { margin:0; color: var(--ink); max-width: 60ch; }
.chip { display:inline-block; margin-bottom:6px; padding:2px 10px; border-radius:999px; background:var(--c); color:#fff; font-size:.8rem; font-weight:600; }
.pct { font-size:2.6rem; font-weight:800; line-height:1; letter-spacing:-.03em; }
.muted { color: var(--muted); font-size:.9rem; }
.caution { background:#fff3d6; border-radius:8px; padding:8px 12px; margin-top:10px; }
.stats { display:flex; gap:12px; flex-wrap:wrap; margin-bottom:12px; }
.stat { flex:1 1 160px; background:#fff; border:1px solid var(--line); border-radius:10px; padding:10px 14px; }
.stat b { display:block; font-size:1.5rem; font-weight:800; }
.stat span { color: var(--muted); font-size:.85rem; }
.card { background:#fff; border:1px solid var(--line); border-radius:10px; padding:12px 14px; }
.card.sel { box-shadow: inset 0 0 0 1px var(--ink); background:#eef7fa; }
.card strong { display:block; line-height:1.2; }
.legend { display:flex; gap:14px; flex-wrap:wrap; font-size:.85rem; color: var(--muted); margin:6px 0 4px; }
.legend i { display:inline-block; width:10px; height:10px; border-radius:50%; background:var(--c); margin-right:5px; }
.stTabs [data-baseweb="tab"] { font-weight:600; font-size:1rem; }
.stButton button[kind="primary"] { background: var(--ink); border-color: var(--ink); }
.stat b.name { font-size:1.05rem; line-height:1.25; padding-top:4px; }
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
</style>
"""


def base_map(center, zoom, **kw):
    m = folium.Map(location=center, zoom_start=zoom, tiles=None, **kw)
    folium.TileLayer(TILES, attr=TILES_ATTR, max_zoom=19).add_to(m)
    m.get_root().header.add_child(folium.Element(MAP_CSS))
    return m


def header():
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown('<div class="brandbar"><b>Floodix</b><span>Deteksi genangan dari foto jalan</span></div>',
                unsafe_allow_html=True)
    st.markdown('<div class="hero"><h1>Laporkan genangan dengan satu foto</h1>'
                '<p>Unggah foto jalan, model menandai bagian yang tergenang dan menghitung persentasenya. '
                'Laporan masuk ke peta supaya warga lain tahu jalan mana yang sedang tergenang.</p></div>',
                unsafe_allow_html=True)


def report_map(reports, selected_id, key, height=640):
    if reports:
        lats, lons = [r["lat"] for r in reports], [r["lon"] for r in reports]
        center = ((min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2)
    else:
        center = JAKARTA_CENTER
    m = base_map(center, 12, control_scale=True)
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


def page_analysis():
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.subheader("1. Unggah foto jalan")
        up = st.file_uploader("Foto JPG atau PNG, maksimal 10 MB", type=["jpg", "jpeg", "png"])
        if up is None:
            st.session_state.pop("result", None)
            st.image(str(ROOT / "src" / "assets" / "contoh-overlay.jpg"),
                     caption="Contoh hasil deteksi: bagian biru adalah area yang dianggap tergenang.")
            return
        data = up.getvalue()
        key = hash(data)
        if st.session_state.get("result_key") != key:
            bgr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
            if bgr is None:
                st.error("File bukan gambar yang valid. Pakai JPG atau PNG.")
                return
            with st.spinner("Menganalisis foto..."):
                st.session_state.result = analyse(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
            st.session_state.result_key = key
            st.session_state.reported = False
        res = st.session_state.result
        c1, c2 = st.columns(2)
        c1.image(res["photo"], caption="Foto asli", use_container_width=True)
        c2.image(res["overlay"], caption="Area tergenang (biru)", use_container_width=True)

    with right:
        st.subheader("2. Hasil")
        st.markdown(f'<div class="pct">{fmt(res["pct"])}%</div><p class="muted">area foto tergenang</p>'
                    f'{chip(res["pct"])}', unsafe_allow_html=True)
        if res["dark"]:
            st.markdown('<p class="caution">Foto gelap. Periksa hasil dengan hati-hati.</p>',
                        unsafe_allow_html=True)

        st.subheader("3. Laporkan ke peta")
        if st.session_state.get("reported"):
            st.success("Laporan terkirim. Buka tab **Peta genangan** untuk melihatnya.")
            return
        st.caption("Ketuk peta di titik lokasi foto.")
        loc = st.session_state.get("pick", CAMPUS)
        m = base_map(loc, 16)
        folium.CircleMarker(loc, radius=9, color="#fff", weight=2, fill=True, fill_color="#d6127e",
                            fill_opacity=1).add_to(m)
        got = st_folium(m, height=300, use_container_width=True, key="picker", returned_objects=["last_clicked"])
        click = (got or {}).get("last_clicked")
        if click and (click["lat"], click["lng"]) != tuple(loc):
            st.session_state.pick = (click["lat"], click["lng"])
            st.rerun()
        place = name_for_point(*loc)
        st.markdown(f'<p class="muted"><b>{html.escape(place or "Titik terpilih")}</b><br>'
                    f'{loc[0]:.5f}, {loc[1]:.5f}</p>', unsafe_allow_html=True)
        if st.button("Kirim laporan", type="primary", use_container_width=True):
            store = report_store()
            report = {"id": uuid.uuid4().hex, "lat": loc[0], "lon": loc[1], "place": place,
                      "created": time.time(), "demo": False, **res}
            with store["lock"]:
                store["reports"].insert(0, report)
                del store["reports"][MAX_REPORTS:]
            st.session_state.reported = True
            st.session_state.selected = report["id"]
            st.session_state.mine = st.session_state.get("mine", set()) | {report["id"]}
            st.rerun()


def page_map():
    store = report_store()
    with store["lock"]:
        reports = sorted(store["reports"], key=lambda r: -r["created"])
    if not reports:
        st.info("Belum ada laporan.")
        return
    ids = [r["id"] for r in reports]
    if st.session_state.get("selected") not in ids:
        st.session_state.selected = ids[0]

    day = [r for r in reports if time.time() - r["created"] < 86400]
    wide = [r for r in day if r["pct"] >= 25]
    st.markdown(
        '<div class="stats">'
        f'<div class="stat"><b>{len(day)}</b><span>laporan 24 jam terakhir</span></div>'
        f'<div class="stat"><b>{len(wide)}</b><span>genangan luas (≥ 25%)</span></div>'
        f'<div class="stat"><b class="name">{html.escape(title(reports[0]).split(",")[0])}</b>'
        f'<span>laporan terbaru, {time_ago(reports[0]["created"])}</span></div></div>',
        unsafe_allow_html=True)

    left, right = st.columns([3, 2], gap="large")
    with left:
        st.markdown('<div class="legend">' + "".join(
            f'<span><i style="--c:{c}"></i>{label} ({"≥ " + str(lo) if lo else "< 5"}%)</span>'
            for _, label, lo, c in reversed(SEVERITY)) + "</div>", unsafe_allow_html=True)
        got = report_map(reports, st.session_state.selected, key="peta")
        click = (got or {}).get("last_object_clicked")
        if click:
            hit = min(reports, key=lambda r: (r["lat"] - click["lat"]) ** 2 + (r["lon"] - click["lng"]) ** 2)
            if hit["id"] != st.session_state.selected and st.session_state.get("last_click") != click:
                st.session_state.last_click = click
                st.session_state.selected = hit["id"]
                st.rerun()

    with right:
        r = next(x for x in reports if x["id"] == st.session_state.selected)
        mine = r["id"] in st.session_state.get("mine", set())
        kind = "Laporan kamu" if mine else "Laporan contoh" if r["demo"] else "Laporan warga"
        st.markdown(f'<p class="muted">{kind} - {time_ago(r["created"])}</p>', unsafe_allow_html=True)
        st.subheader(title(r))
        st.markdown(f'{chip(r["pct"])} &nbsp;<b>{fmt(r["pct"])}%</b> area foto tergenang', unsafe_allow_html=True)
        st.image(r["overlay"], caption="Overlay genangan", use_container_width=True)
        st.markdown(f'<p class="muted">{r["lat"]:.5f}, {r["lon"]:.5f}</p>', unsafe_allow_html=True)
        if r["demo"]:
            st.caption("Laporan contoh: foto dari dataset uji, lokasinya titik rawan genangan di Jakarta. "
                       "Persentase dan overlay adalah hasil model sungguhan.")

    st.subheader("Laporan terbaru")
    cols = st.columns(3)
    for i, r in enumerate(reports[:12]):
        with cols[i % 3]:
            sel = " sel" if r["id"] == st.session_state.selected else ""
            tag = " - Contoh" if r["demo"] else ""
            st.markdown(f'<div class="card{sel}"><strong>{html.escape(title(r))}</strong>'
                        f'<span class="muted">{time_ago(r["created"])}{tag}</span><br>'
                        f'{chip(r["pct"])} <b>{fmt(r["pct"])}%</b></div>', unsafe_allow_html=True)
            if st.button("Lihat di peta", key=f"lihat-{r['id']}", use_container_width=True):
                st.session_state.selected = r["id"]
                st.rerun()


header()
report_store()  # siapkan laporan contoh sekali saat aplikasi pertama dibuka
tab_analysis, tab_map = st.tabs(["Analisis foto", "Peta genangan"])
with tab_analysis:
    page_analysis()
with tab_map:
    page_map()
