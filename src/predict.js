// Mode simulasi hanya kalau diminta (VITE_USE_DEMO=true); default memakai backend dan model asli.
export const demoMode = import.meta.env.VITE_USE_DEMO === 'true';

export async function predictFlood(photo, signal) {
  if (demoMode) return createDemoResult(photo.url);

  const body = new FormData();
  body.append('photo', await shrinkPhoto(photo.file), 'foto.jpg');

  let response;
  try {
    response = await fetch('/api/predict', { method: 'POST', body, signal });
  } catch {
    throw new Error('Backend tidak dapat dijangkau. Coba lagi.');
  }

  const result = await response.json().catch(() => null);
  if (!response.ok) {
    const message = typeof result?.detail === 'string' ? result.detail : 'Foto gagal dianalisis. Coba lagi.';
    throw new Error(message);
  }

  if (
    typeof result?.overlay_data_url !== 'string' ||
    !result.overlay_data_url.startsWith('data:image/png;base64,') ||
    !Number.isFinite(result.flood_percentage) ||
    result.flood_percentage < 0 || result.flood_percentage > 100 ||
    typeof result.is_low_light !== 'boolean'
  ) {
    throw new Error('Format hasil analisis dari backend tidak sesuai.');
  }

  return result;
}

// Backend tetap mengecilkan foto ke 1200 px, jadi foto HP (3-8 MB) dikecilkan dulu di browser:
// upload lebih cepat dan tidak kena batas ukuran request di Vercel.
const UPLOAD_MAX_SIDE = 1600;

async function shrinkPhoto(file) {
  try {
    const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' });
    const scale = Math.min(1, UPLOAD_MAX_SIDE / Math.max(bitmap.width, bitmap.height));
    if (scale === 1 && file.size < 1.5 * 1024 * 1024) {
      bitmap.close();
      return file;
    }
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    canvas.getContext('2d').drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close();
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.9));
    return blob ?? file;
  } catch {
    return file;
  }
}

export async function createDemoResult(url, demoPercentage = 35) {
  const image = new Image();
  image.src = url;
  await image.decode().catch(() => {
    throw new Error('Foto tidak bisa dibuka. Pilih foto lain.');
  });

  const canvas = document.createElement('canvas');
  const scale = Math.min(1, 1000 / Math.max(image.naturalWidth, image.naturalHeight));
  canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
  canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
  const context = canvas.getContext('2d');
  context.drawImage(image, 0, 0, canvas.width, canvas.height);

  const overlayHeight = canvas.height * demoPercentage / 100;
  context.fillStyle = 'rgba(44, 145, 236, 0.48)';
  context.fillRect(0, canvas.height - overlayHeight, canvas.width, overlayHeight);

  return {
    overlay_data_url: canvas.toDataURL('image/png'),
    flood_percentage: demoPercentage,
    is_low_light: false,
  };
}
