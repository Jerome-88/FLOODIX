# Image untuk Hugging Face Spaces (Docker, CPU basic). Port 7860 sesuai aturan HF.
FROM python:3.13-slim

RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# HF menjalankan container sebagai user 1000
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user PATH=/home/user/.local/bin:$PATH
WORKDIR /home/user/app

COPY --chown=user requirements.txt .
# torch versi CPU dulu supaya tidak ikut mengunduh paket CUDA yang besar
RUN pip install --no-cache-dir torch==2.11.0 --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt

COPY --chown=user . .

# Disk Space tidak permanen: laporan hilang saat restart, jadi laporan contoh diisi ulang tiap start.
ENV FLOODIX_DATA_DIR=/home/user/app/data
EXPOSE 7860
CMD ["sh", "-c", "python seed_demo.py && uvicorn app:app --host 0.0.0.0 --port 7860"]
