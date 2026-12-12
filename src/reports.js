// Tingkat genangan dari persen area foto. Ini luas genangan di foto, bukan kedalaman air.
export const severityLevels = [
  { key: 'kecil', label: 'Genangan kecil', min: 0, color: '#3d8fc6' },
  { key: 'sedang', label: 'Genangan sedang', min: 5, color: '#a8551b' },
  { key: 'luas', label: 'Genangan luas', min: 25, color: '#d6127e' },
];

export function severityOf(percentage) {
  return [...severityLevels].reverse().find((level) => percentage >= level.min) ?? severityLevels[0];
}

const relativeTime = new Intl.RelativeTimeFormat('id-ID', { numeric: 'auto' });

export function timeAgo(seconds, now = Date.now()) {
  if (!Number.isFinite(seconds)) return '';
  const diff = seconds * 1000 - now;
  const minutes = Math.round(diff / 60000);
  if (Math.abs(minutes) < 1) return 'baru saja';
  if (Math.abs(minutes) < 60) return relativeTime.format(minutes, 'minute');
  const hours = Math.round(minutes / 60);
  if (Math.abs(hours) < 24) return relativeTime.format(hours, 'hour');
  return relativeTime.format(Math.round(hours / 24), 'day');
}

async function reportRequest(options) {
  const response = await fetch('/api/reports', options);
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(typeof payload?.detail === 'string' ? payload.detail : 'Laporan genangan belum bisa diakses.');
  }
  return payload;
}

function isReport(report) {
  return typeof report?.id === 'string' && report.id.length > 0 &&
    Number.isFinite(report.latitude) && Math.abs(report.latitude) <= 90 &&
    Number.isFinite(report.longitude) && Math.abs(report.longitude) <= 180 &&
    Number.isFinite(report.flood_percentage) && report.flood_percentage > 0 && report.flood_percentage <= 100 &&
    typeof report.photo_url === 'string' && report.photo_url.length > 0 &&
    typeof report.overlay_url === 'string' && report.overlay_url.length > 0 &&
    (report.place_name == null || typeof report.place_name === 'string') &&
    (report.is_demo == null || typeof report.is_demo === 'boolean');
}

export async function listReports(signal) {
  const reports = await reportRequest({ signal, cache: 'no-store' });
  if (!Array.isArray(reports) || !reports.every(isReport)) {
    throw new Error('Format daftar laporan dari backend tidak sesuai.');
  }
  return reports;
}

export async function saveReport(analysisId, [latitude, longitude], placeName) {
  const report = await reportRequest({
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ analysis_id: analysisId, latitude, longitude, place_name: placeName || null }),
  });
  if (!isReport(report)) throw new Error('Format laporan dari backend tidak sesuai.');
  return report;
}
