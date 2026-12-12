// Mode simulasi hanya kalau diminta (VITE_USE_DEMO=true); default memakai backend dan model asli.
export const demoMode = import.meta.env.VITE_USE_DEMO === 'true';

export async function predictFlood(photo, signal) {
  if (demoMode) return createDemoResult(photo.url);

  const body = new FormData();
  body.append('photo', photo.file);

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
