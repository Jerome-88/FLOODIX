import base64
import json
import math
import os
import re
import shutil
import sqlite3
import threading
import time
import uuid
from contextlib import asynccontextmanager, closing
from pathlib import Path

import cv2
import numpy as np
from fastapi import APIRouter, FastAPI, File, HTTPException, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from predict import FloodPredictor

HERE = Path(__file__).resolve().parent
SPECS = {"m4": "app_spec.json", "m2": "app_spec_m2.json"}
MODEL_NAME = os.getenv("FLOODIX_MODEL", "m4")
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_MASK_SIDE = 1024    # mask ke frontend maksimal segini piksel sisi panjang
MAX_OVERLAY_SIDE = 1024
MAX_PHOTO_SIDE = 1200
DATA_DIR = Path(os.getenv("FLOODIX_DATA_DIR", HERE / "data"))
ANALYSIS_DIR = DATA_DIR / "analyses"
ANALYSIS_TTL_SECONDS = 60 * 60      # analisis yang tidak dilaporkan dibuang setelah 1 jam
MEDIA_DIR = DATA_DIR / "media"
DB_PATH = DATA_DIR / "floodix.db"
HEX32 = re.compile(r"[0-9a-f]{32}")
MEDIA_TYPES = {"photo.jpg": "image/jpeg", "overlay.png": "image/png"}
MAX_REPORTS = 500
report_lock = threading.Lock()

state = {}
infer_lock = threading.Lock()   # satu inferensi dalam satu waktu


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    state["fp"] = FloodPredictor(HERE / SPECS[MODEL_NAME])
    yield
    state.clear()


app = FastAPI(title="Floodix API", lifespan=lifespan)
router = APIRouter(prefix="/api")

origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex=os.getenv("CORS_ORIGIN_REGEX") or None,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["*"],
)

def decode_image(data: bytes) -> np.ndarray:
    bgr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if bgr is None:
        raise HTTPException(400, "File bukan gambar yang valid (pakai JPG/PNG).")
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)

def make_overlay_png(img_rgb: np.ndarray, mask: np.ndarray,
                     alpha: float = 0.45, color=(0, 120, 255)) -> bytes:
    h, w = mask.shape
    s = min(1.0, MAX_OVERLAY_SIDE / max(h, w))
    if s < 1:
        size = (round(w * s), round(h * s))
        img_rgb = cv2.resize(img_rgb, size, interpolation=cv2.INTER_AREA)
        mask = cv2.resize(mask.astype(np.uint8), size, interpolation=cv2.INTER_NEAREST).astype(bool)
    out = img_rgb.copy()
    out[mask] = (img_rgb[mask].astype(np.float32) * (1 - alpha)
                 + np.array(color, np.float32) * alpha).astype(np.uint8)
    ok, buf = cv2.imencode(".png", cv2.cvtColor(out, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_PNG_COMPRESSION, 3])
    if not ok:
        raise HTTPException(500, "Gagal membuat overlay.")
    return buf.tobytes()

def png_to_data_url(png: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(png).decode()

def encode_photo_jpg(img_rgb: np.ndarray) -> bytes:
    # re-encode: ukuran terkendali dan metadata EXIF (termasuk GPS) ikut terbuang
    h, w = img_rgb.shape[:2]
    s = min(1.0, MAX_PHOTO_SIDE / max(h, w))
    if s < 1:
        img_rgb = cv2.resize(img_rgb, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", cv2.cvtColor(img_rgb, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise HTTPException(500, "Gagal menyimpan foto.")
    return buf.tobytes()

def cleanup_analyses() -> None:
    if not ANALYSIS_DIR.exists():
        return
    cutoff = time.time() - ANALYSIS_TTL_SECONDS
    for d in ANALYSIS_DIR.iterdir():
        if d.is_dir() and d.stat().st_mtime < cutoff:
            shutil.rmtree(d, ignore_errors=True)

def save_analysis(photo_jpg: bytes, overlay_png: bytes, flood_percentage: float) -> str:
    cleanup_analyses()
    analysis_id = uuid.uuid4().hex
    d = ANALYSIS_DIR / analysis_id
    d.mkdir(parents = True)
    (d / "photo.jpg").write_bytes(photo_jpg)
    (d / "overlay.png").write_bytes(overlay_png)
    (d / "meta.json").write_text(json.dumps({"flood_percentage": flood_percentage}))
    return analysis_id

def init_db() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB_PATH)) as db, db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS reports (
                id TEXT PRIMARY KEY,
                analysis_id TEXT NOT NULL UNIQUE,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                flood_percentage REAL NOT NULL,
                created_at REAL NOT NULL
                )""")
        # kolom tambahan; database lama dimigrasi di tempat
        have = {r[1] for r in db.execute("PRAGMA table_info(reports)")}
        if "place_name" not in have:
            db.execute("ALTER TABLE reports ADD COLUMN place_name TEXT")
        if "is_demo" not in have:
            db.execute("ALTER TABLE reports ADD COLUMN is_demo INTEGER NOT NULL DEFAULT 0")

COLUMNS = "id, latitude, longitude, flood_percentage, created_at, place_name, is_demo"
MAX_PLACE_NAME = 120

def row_to_report(row) -> dict:
    rid, lat, lon, pct, created, place, demo = row
    return {
        "id": rid,
        "latitude": lat,
        "longitude": lon,
        "flood_percentage": pct,
        "photo_url": f"/api/media/{rid}/photo.jpg",
        "overlay_url": f"/api/media/{rid}/overlay.png",
        "created_at": created,
        "place_name": place,
        "is_demo": bool(demo),
    }

class ReportIn(BaseModel):
    analysis_id: str
    latitude: float
    longitude: float
    place_name: str | None = None

@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # frontend membaca 'detail' sebagai string, bukan daftar
    return JSONResponse(status_code=422, content={"detail": "Data permintaan tidak valid."})


@router.post("/reports")
def create_report(body: ReportIn):
    if not (math.isfinite(body.latitude) and math.isfinite(body.longitude)
            and -90 <= body.latitude <= 90 and -180 <= body.longitude <= 180):
        raise HTTPException(400, "Kordinat tidak valid.")
    if not HEX32.fullmatch(body.analysis_id):
        raise HTTPException(404, "Hasil analisis tidak ditemukan atau sudah kedaluwarsa.")

    with report_lock, closing(sqlite3.connect(DB_PATH)) as db:
        existing = db.execute(f"SELECT {COLUMNS} FROM reports WHERE analysis_id = ?",
                              (body.analysis_id,)).fetchone()
        if existing:        # kirim ulang -> laporan yang sama, tidak duplikat
            return row_to_report(existing)

        src = ANALYSIS_DIR / body.analysis_id
        meta = src / "meta.json"
        if not meta.is_file() or time.time() - meta.stat().st_mtime > ANALYSIS_TTL_SECONDS:
            raise HTTPException(404, "Hasil analsis tidak ditemukan atau sudah kedaluwarsa.")
        pct = json.loads(meta.read_text())["flood_percentage"]
        pct = json.loads((src / "meta.json").read_text())["flood_percentage"]
        if pct <= 0:
            raise HTTPException(400, "Tidak ada genangan terdeteksi, laporan tidak dapat disimpan.")

        place = " ".join((body.place_name or "").split())[:MAX_PLACE_NAME] or None
        report_id = uuid.uuid4().hex
        dst = MEDIA_DIR / report_id
        created = time.time()
        try:
            dst.mkdir(parents=True)
            shutil.copy2(src / "photo.jpg", dst / "photo.jpg")
            shutil.copy2(src / "overlay.png", dst / "overlay.png")
            with db:
                db.execute("INSERT INTO reports (id, analysis_id, latitude, longitude, flood_percentage, created_at, "
                           "place_name, is_demo) VALUES (?, ?, ?, ?, ?, ?, ?, 0)",
                           (report_id, body.analysis_id, body.latitude, body.longitude, pct, created, place))
        except (OSError, sqlite3.Error):
            shutil.rmtree(dst, ignore_errors=True)  # buang sisa; analisis tetap utuh, bisa dicoba lagi
            raise HTTPException(500, "Gagal menyimpan laporan, coba lagi.")

        shutil.rmtree(src, ignore_errors=True)     # baru dibuang setelah laporan pasti tersimpan
        return JSONResponse(status_code=201,
                            content=row_to_report((report_id, body.latitude, body.longitude, pct, created, place, 0)))

@router.get("/reports")
def list_reports():
    with closing(sqlite3.connect(DB_PATH)) as db:
        rows = db.execute(f"SELECT {COLUMNS} FROM reports ORDER BY created_at DESC LIMIT ?",
                          (MAX_REPORTS,)).fetchall()
    return JSONResponse([row_to_report(r) for r in rows], headers={"Cache-Control": "no-store"})

@router.get("/media/{report_id}/{filename}")
def get_media(report_id: str, filename: str):
    if not HEX32.fullmatch(report_id) or filename not in MEDIA_TYPES:
        raise HTTPException(404, "Media tidak ditemukan.")
    path = MEDIA_DIR / report_id / filename
    if not path.is_file():
        raise HTTPException(404, "Media tidak ditemukan.")
    return FileResponse(path, media_type=MEDIA_TYPES[filename],
                        headers={"Cache-Control": "public, max-age=31536000, immutable"})

@app.get("/health")
def health():
    return {"status": "ok", "model": MODEL_NAME, "loaded": "fp" in state,
            "run_id": state["fp"].spec.get("run_id") if "fp" in state else None}


@router.post("/predict")
def predict(photo: UploadFile = File(...)):
    data = photo.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Ukuran foto maksimal 10 MB.")
    img = decode_image(data)

    t0 = time.perf_counter()
    with infer_lock:
        out = state["fp"].predict(img, with_attention=False)
    ms = (time.perf_counter() - t0) * 1000

    flood_percentage = round(out["flood_percent"], 2)
    overlay_png = make_overlay_png(img, out["mask"])
    analysis_id = save_analysis(encode_photo_jpg(img), overlay_png, flood_percentage)

    return {
        "analysis_id": analysis_id,
        "overlay_data_url": png_to_data_url(overlay_png),
        "flood_percentage": flood_percentage,
        "is_low_light": bool(out["is_dark"]),
        "confidence": round(out["confidence"], 4),
        "brightness": round(out["brightness"], 1),
        "warning": out["warning"],
        "model": MODEL_NAME,
        "inference_ms": round(ms, 1),
    }

app.include_router(router)