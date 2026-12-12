export const campus = [-6.20201, 106.78113];
const geocoderUrl = import.meta.env?.VITE_GEOCODER_URL;
const searchCache = new Map();
let jakartaIndex;
const jakartaIndexUrl = new URL('./data/jakarta-locations.json', import.meta.url);

const localPlaces = [
  { name: 'BINUS Anggrek', address: 'Jl. Kebon Jeruk Raya No. 27, Kemanggisan, Jakarta Barat', coordinates: campus },
  { name: 'BINUS Syahdan', address: 'Jl. K. H. Syahdan No. 9, Kemanggisan, Palmerah, Jakarta Barat', coordinates: [-6.200367, 106.785442] },
  { name: 'BINUS Kijang', address: 'Jl. Kemanggisan Ilir III No. 45, Palmerah, Jakarta Barat', coordinates: [-6.19392, 106.788] },
  { name: 'Jakarta Barat', address: 'Wilayah administrasi, DKI Jakarta', coordinates: [-6.16667, 106.75], area: true, zoom: 12 },
  { name: 'Jakarta Utara', address: 'Wilayah administrasi, DKI Jakarta', coordinates: [-6.13611, 106.90417], area: true, zoom: 12 },
  { name: 'Kopi Kenangan · SPBU Jalan Panjang', address: 'Jl. Panjang No. 45C, Kebon Jeruk, Jakarta Barat', coordinates: [-6.19622, 106.76930] },
  { name: 'Jalan Panjang', address: 'Titik acuan dekat SPBU No. 45C, Kebon Jeruk, Jakarta Barat', coordinates: [-6.19622, 106.76930], area: true, zoom: 17 },
];

export async function findLocation(query, signal) {
  const text = query.trim();
  if (!text) return [];

  const coordinateMatch = text.match(/^([+-]?\d+(?:\.\d+)?)\s*[,;]\s*([+-]?\d+(?:\.\d+)?)$/);
  if (coordinateMatch) {
    const [, lat, lng] = coordinateMatch;
    const coordinates = [Number(lat), Number(lng)];
    if (Math.abs(coordinates[0]) > 90 || Math.abs(coordinates[1]) > 180) {
      throw new Error('Gunakan lintang antara −90 dan 90, serta bujur antara −180 dan 180.');
    }
    return [{ name: 'Koordinat manual', coordinates, coordinateInput: true }];
  }

  const words = normalize(text).split(' ').filter(Boolean);
  if (!words.length) return [];
  if (text.length < 3) throw new Error('Ketik sedikitnya 3 karakter untuk mencari lokasi.');
  const exactPlaces = localPlaces.filter(({ name }) => normalize(name) === words.join(' '));
  if (exactPlaces.length) return exactPlaces;

  if (geocoderUrl) {
    try {
      const matches = await searchPlaces(text, signal);
      if (matches.length || signal?.aborted) return matches;
    } catch (cause) {
      if (signal?.aborted) throw cause;
      const fallback = await searchJakarta(words);
      if (fallback.length) return fallback;
      throw cause;
    }
  }

  return searchJakarta(words);
}

async function searchJakarta(words) {
  if (!jakartaIndex) {
    jakartaIndex = loadJakartaIndex().catch(() => {
      jakartaIndex = null;
      throw new Error('Indeks lokasi gagal dimuat. Klik Cari untuk mencoba lagi atau pilih titik di peta.');
    });
  }

  const index = await jakartaIndex;
  const exactMatches = matchJakarta(index, words);
  if (exactMatches.length || words.length === 1) return exactMatches;

  const withoutMall = words.filter((word) => word !== 'mal');
  return withoutMall.length && withoutMall.length < words.length ? matchJakarta(index, withoutMall) : [];
}

let jakartaRows;

function loadJakartaRows() {
  if (!jakartaRows) {
    jakartaRows = fetch(jakartaIndexUrl)
      .then((response) => {
        if (!response.ok) throw new Error('Indeks lokasi tidak tersedia.');
        return response.json();
      })
      .catch((cause) => {
        jakartaRows = null;
        throw cause;
      });
  }
  return jakartaRows;
}

let namingIndex;

// Nama untuk titik yang dipilih dengan mengetuk peta: jalan terdekat (<= 250 m) dan daerah terdekat (<= 2 km),
// dari indeks OpenStreetMap Jakarta. Mengembalikan '' kalau tidak ada yang cukup dekat.
export async function nameForPoint([latitude, longitude]) {
  if (!namingIndex) {
    const rows = await loadJakartaRows();
    namingIndex = {
      streets: rows.filter(([name, , , kind]) => kind === 'street' && /^(jalan|gang|jl)\b/i.test(name)),
      areas: rows.filter(([, , , kind]) => kind === 'area'),
    };
  }
  const scale = Math.cos((latitude * Math.PI) / 180);
  const nearest = (rows) => {
    let best = null;
    let bestDistance = Infinity;
    for (const row of rows) {
      const distance = Math.hypot(row[1] - latitude, (row[2] - longitude) * scale) * 111_320;
      if (distance < bestDistance) [best, bestDistance] = [row, distance];
    }
    return [best?.[0], bestDistance];
  };
  const [street, streetDistance] = nearest(namingIndex.streets);
  const [area, areaDistance] = nearest(namingIndex.areas);
  const parts = [];
  if (street && streetDistance <= 250) parts.push(street);
  if (area && areaDistance <= 2000 && area !== street) parts.push(area);
  return parts.join(', ');
}

async function loadJakartaIndex() {
  const rows = await loadJakartaRows();
  return [
    ...localPlaces,
    ...rows.map(([name, lat, lng, kind, address]) => ({
      name,
      coordinates: [lat, lng],
      address: address || `Titik peta ${lat.toFixed(4)}, ${lng.toFixed(4)}`,
      area: kind !== 'place',
      zoom: kind === 'street' ? 17 : 15,
    })),
  ].map((place) => ({ place, title: normalize(place.name), address: normalize(place.address) }));
}

function matchJakarta(index, words) {
  const phrase = words.join(' ');
  const matches = [];
  const seen = new Set();
  for (const { place, title, address } of index) {
    const searchable = `${title} ${address}`;
    if (!words.every((word) => searchable.includes(word))) continue;
    const key = `${title}:${place.coordinates.map((coordinate) => coordinate.toFixed(3)).join(',')}`;
    if (seen.has(key)) continue;
    seen.add(key);
    const rank = words[0] === 'jalan' && place.zoom === 17 ? 0 :
      localPlaces.includes(place) && title.startsWith(phrase) ? 0 :
      title === phrase ? 1 : title.startsWith(phrase) ? 2 :
      words.every((word) => title.includes(word)) ? 3 : 4;
    matches.push({ place, rank });
  }

  return matches.sort((a, b) => a.rank - b.rank).slice(0, 6).map(({ place }) => place);
}

async function searchPlaces(query, signal) {
  const text = query.replace(/\bjl\.?\s+/gi, 'Jalan ');
  const key = text.toLowerCase();
  if (searchCache.has(key)) return searchCache.get(key);

  const url = new URL(geocoderUrl, globalThis.location?.origin);
  url.searchParams.set('q', text);
  url.searchParams.set('lat', String(campus[0]));
  url.searchParams.set('lon', String(campus[1]));
  url.searchParams.set('countrycode', 'ID');
  url.searchParams.set('limit', '6');
  const timeout = AbortSignal.timeout(8000);

  let payload;
  try {
    const response = await fetch(url, { signal: signal ? AbortSignal.any([signal, timeout]) : timeout });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    payload = await response.json();
    if (!Array.isArray(payload.features)) throw new Error('Respons tidak valid');
  } catch {
    throw new Error('Pencarian lokasi sedang tidak tersedia. Ketuk peta atau masukkan koordinat.');
  }

  const matches = new Map();
  for (const feature of payload.features) {
    const [lng, lat] = feature.geometry?.coordinates ?? [];
    if (!Number.isFinite(lat) || !Number.isFinite(lng) || Math.abs(lat) > 90 || Math.abs(lng) > 180) continue;

    const { name, street, housenumber, district, city, county, state, type } = feature.properties ?? {};
    const title = name || street || city || county;
    if (!title) continue;
    const streetAddress = [street, housenumber].filter(Boolean).join(' ');
    const address = [...new Set([streetAddress, district, city, county, state])].filter((part) => part && part !== title).join(', ');
    const area = ['street', 'locality', 'district', 'city', 'county', 'state', 'country'].includes(type);
    const zoom = type === 'street' ? 17 : type === 'city' || type === 'county' ? 12 : 15;
    matches.set(`${title}:${lat},${lng}`, { name: title, address, coordinates: [lat, lng], area, zoom });
  }

  const results = [...matches.values()];
  if (searchCache.size >= 32) searchCache.delete(searchCache.keys().next().value);
  searchCache.set(key, results);
  return results;
}

function normalize(text) {
  return text.toLowerCase().replace(/[^a-z0-9]+/g, ' ').replace(/\bjl\b/g, 'jalan').replace(/\bjkt\b/g, 'jakarta').replace(/\bmall\b/g, 'mal').trim();
}
