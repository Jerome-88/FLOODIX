import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { CircleMarker, MapContainer, Popup, TileLayer, Tooltip, useMap, useMapEvents } from 'react-leaflet';
import { createDemoResult, demoMode, predictFlood } from './predict.js';
import { listReports, saveReport, severityLevels, severityOf, timeAgo } from './reports.js';
import { campus, findLocation, nameForPoint } from './locations.js';
import referencePhoto from '../backend/contoh/input/2022111801_136.jpg';
import referenceOverlay from './assets/contoh-overlay.jpg';
import '@fontsource/overpass/latin-400.css';
import '@fontsource/overpass/latin-600.css';
import '@fontsource/overpass/latin-800.css';
import 'leaflet/dist/leaflet.css';
import './style.css';

const imageTypes = ['image/jpeg', 'image/png', 'image/webp'];
const maxPhotoBytes = 10_000_000;

const exampleLocations = [
  { id: 'A', latitude: -6.201, longitude: 106.779, flood_percentage: 35 },
  { id: 'B', latitude: -6.204, longitude: 106.781, flood_percentage: 22 },
  { id: 'C', latitude: -6.200, longitude: 106.783, flood_percentage: 54 },
].map((location) => ({ ...location, id: `demo-${location.id}`, label: `Titik contoh ${location.id}`, photo_url: referencePhoto, example: true }));

function StreetTiles() {
  return <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" maxNativeZoom={19} maxZoom={20} />;
}

function SelectMapLocation({ onSelect }) {
  useMapEvents({ click: ({ latlng }) => onSelect([latlng.lat, latlng.wrap().lng]) });
  return null;
}

function LocationPicker({ location, onSelect, disabled }) {
  const [query, setQuery] = useState('');
  const [matches, setMatches] = useState(null);
  const [message, setMessage] = useState('');
  const [selectedName, setSelectedName] = useState('');
  const [searchedPoint, setSearchedPoint] = useState(null);
  const [searching, setSearching] = useState(false);
  const searchRequest = useRef(null);
  const naming = useRef(null);

  useEffect(() => () => searchRequest.current?.abort(), []);

  function resetSearch() {
    searchRequest.current?.abort();
    searchRequest.current = null;
    setSearching(false);
    setMatches(null);
    setMessage('');
  }

  function selectPoint(coordinates, name = '') {
    if (disabled) return;
    resetSearch();
    onSelect(coordinates, name);
    setSelectedName(name);
    const request = Symbol();
    naming.current = request;
    if (coordinates && !name) {
      nameForPoint(coordinates)
        .then((found) => {
          if (naming.current !== request || !found) return;
          setSelectedName(found);
          onSelect(coordinates, found);
        })
        .catch(() => {});
    }
  }

  function choosePlace(place) {
    setSearchedPoint({ coordinates: place.coordinates, zoom: place.zoom ?? 17 });
    if (place.area) {
      selectPoint(null, place.name);
      setMessage(`Peta diarahkan ke ${place.name}. Ketuk titik kejadian untuk memilih lokasi laporan.`);
    } else {
      selectPoint(place.coordinates, place.coordinateInput ? '' : place.name);
    }
  }

  async function search(event) {
    event.preventDefault();
    if (disabled || searching || !query.trim()) return;
    resetSearch();
    const request = new AbortController();
    searchRequest.current = request;
    setSearching(true);
    try {
      const results = await findLocation(query, request.signal);
      if (request.signal.aborted) return;
      if (results[0]?.coordinateInput) {
        choosePlace(results[0]);
      } else if (results.length) {
        setMatches(results);
      } else {
        setMessage('Lokasi tidak ditemukan. Coba nama jalan atau tempat lain di Jakarta, atau ketuk titik di peta.');
      }
    } catch (cause) {
      if (!request.signal.aborted) setMessage(cause.message);
    } finally {
      if (searchRequest.current === request) {
        searchRequest.current = null;
        setSearching(false);
      }
    }
  }

  return (
    <div className="location-picker">
      <h4>Lokasi kejadian</h4>
      <p className="muted">Ketuk titik di peta atau masukkan lokasi. Analisis mulai otomatis setelah foto dan titik siap.</p>
      <form className="location-search" onSubmit={search}>
        <label htmlFor="location-query">Nama lokasi atau koordinat</label>
        <div>
          <input id="location-query" type="text" value={query} disabled={disabled} maxLength={160} placeholder="Mis. Kopi Kenangan atau Jl. Panjang" onChange={(event) => { setQuery(event.target.value); resetSearch(); }} />
          <button className="secondary" type="submit" disabled={disabled || searching || !query.trim()}>{searching ? 'Mencari…' : 'Cari'}</button>
        </div>
      </form>
      {(searching || message) && <p className="muted" role="status">{searching ? 'Mencari lokasi…' : message}</p>}
      {matches && (
        <ul className="location-matches" aria-label="Hasil pencarian lokasi">
          {matches.map((place) => (
            <li key={`${place.name}:${place.coordinates.join(',')}`}>
              <button type="button" disabled={disabled} onClick={() => choosePlace(place)}>
                <strong>{place.name}</strong><span>{place.address}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <p className="muted location-credit">Indeks Jakarta • © <a href="https://www.openstreetmap.org/copyright">kontributor OpenStreetMap</a></p>
      <div className="map-frame">
        <MapContainer center={location ?? campus} zoom={17} scrollWheelZoom={false}>
          <StreetTiles />
          <SelectMapLocation onSelect={selectPoint} />
          {searchedPoint && <FocusMap latitude={searchedPoint.coordinates[0]} longitude={searchedPoint.coordinates[1]} target={searchedPoint} />}
          {location && <CircleMarker center={location} radius={8} pathOptions={{ color: '#13242e', fillColor: '#d6127e', weight: 2, fillOpacity: 0.95 }} />}
        </MapContainer>
      </div>
      <button className="sample-button" type="button" disabled={disabled} onClick={() => choosePlace({ coordinates: campus, name: 'BINUS Anggrek' })}>Pakai lokasi contoh BINUS Anggrek</button>
      <p className="muted" role="status">{location ? `${selectedName || 'Titik terpilih'} • ${location.map((value) => value.toFixed(5)).join(', ')}` : 'Lokasi belum dipilih.'}</p>
    </div>
  );
}

function FocusMap({ latitude, longitude, target }) {
  const map = useMap();
  useEffect(() => {
    if (target) map.setView([latitude, longitude], target.zoom);
    else map.panTo([latitude, longitude]);
  }, [map, latitude, longitude, target]);
  return null;
}

function reportTitle(location) {
  return location.place_name ?? location.label ?? `${location.latitude.toFixed(4)}, ${location.longitude.toFixed(4)}`;
}

function shortName(location) {
  return reportTitle(location).split(',')[0];
}

// Label nama di kanan titik; kalau ada titik lain terlalu dekat di sebelah kanannya (timur), label pindah ke kiri.
function placeLabels(locations) {
  const sides = {};
  for (const location of locations) {
    const clash = locations.some((other) => other !== location &&
      Math.abs(other.latitude - location.latitude) < 0.012 &&
      other.longitude >= location.longitude && other.longitude - location.longitude < 0.05);
    sides[location.id] = clash ? 'left' : 'right';
  }
  return sides;
}

function FitReports({ locations }) {
  const map = useMap();
  const fitted = useRef(false);
  useEffect(() => {
    if (fitted.current || !locations.length) return;
    fitted.current = true;
    if (locations.length === 1) map.setView([locations[0].latitude, locations[0].longitude], 15);
    else map.fitBounds(locations.map((location) => [location.latitude, location.longitude]), { padding: [36, 36], maxZoom: 15 });
  }, [map, locations]);
  return null;
}

function FlyTo({ location }) {
  const map = useMap();
  const target = location ? [location.latitude, location.longitude] : null;
  const id = location?.id;
  useEffect(() => {
    if (target) map.flyTo(target, Math.max(map.getZoom(), 14), { duration: 0.6 });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, id]);
  return null;
}

function SeverityChip({ percentage }) {
  const level = severityOf(percentage);
  return <span className="severity-chip" style={{ '--level': level.color }}>{level.label}</span>;
}

function MapStats({ locations, now }) {
  const recent = locations.filter((location) => now / 1000 - location.created_at <= 24 * 3600);
  const wide = recent.filter((location) => severityOf(location.flood_percentage).key === 'luas');
  const latest = locations.reduce((a, b) => ((b.created_at ?? 0) > (a?.created_at ?? 0) ? b : a), null);
  return (
    <dl className="map-stats">
      <div><dt>Laporan 24 jam terakhir</dt><dd>{recent.length}</dd></div>
      <div><dt>Genangan luas</dt><dd>{wide.length}</dd></div>
      <div><dt>Laporan terbaru</dt><dd className="small">{latest ? timeAgo(latest.created_at, now) : '–'}</dd></div>
    </dl>
  );
}

function FloodMap({ reports, selectedId, onSelect, loadError, justReported }) {
  const [autoNames, setAutoNames] = useState({});
  const raw = demoMode ? [...reports, ...exampleLocations] : reports;
  const locations = raw.map((location) => (location.place_name || location.label || !autoNames[location.id]
    ? location : { ...location, place_name: autoNames[location.id] }));
  const unnamed = raw.filter((location) => !location.place_name && !location.label && !(location.id in autoNames));
  const unnamedKey = unnamed.map((location) => location.id).join(',');

  useEffect(() => {
    if (!unnamed.length) return;
    let current = true;
    Promise.all(unnamed.map((location) => nameForPoint([location.latitude, location.longitude]).catch(() => '')))
      .then((names) => {
        if (!current) return;
        setAutoNames((previous) => ({ ...previous, ...Object.fromEntries(unnamed.map((location, i) => [location.id, names[i] || null])) }));
      });
    return () => { current = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [unnamedKey]);
  const sorted = [...locations].sort((a, b) => (b.created_at ?? 0) - (a.created_at ?? 0));
  const selected = locations.find((location) => location.id === selectedId) ?? null;
  const shownDetail = selected ?? sorted[0];
  const [now, setNow] = useState(Date.now());
  const hasDemo = locations.some((location) => location.is_demo || location.example);
  const labelSide = placeLabels(locations);

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 60_000);
    return () => clearInterval(timer);
  }, []);

  return (
    <section className="map-page" aria-labelledby="map-title">
      <div className="map-intro">
        <div>
          <h1 id="map-title">Pantau genangan</h1>
          <p>Laporan warga yang dianalisis Floodix. Pilih titik untuk melihat foto dan area genangannya.</p>
        </div>
        <MapStats locations={locations} now={now} />
      </div>
      {justReported && selected?.id === justReported && <p className="notice" role="status">Laporan kamu sudah tampil di peta dan bisa dilihat warga lain.</p>}
      {loadError && <p className="error" role="status">{loadError}</p>}
      <div className="map-layout">
        <div className="map-column">
          <div className="map-frame">
            <MapContainer center={campus} zoom={12} scrollWheelZoom={false}>
              <StreetTiles />
              <FitReports locations={locations} />
              <FlyTo location={selected} />
              {sorted.slice().reverse().map((location) => {
                const level = severityOf(location.flood_percentage);
                const active = shownDetail?.id === location.id;
                return (
                  <CircleMarker
                    key={location.id}
                    center={[location.latitude, location.longitude]}
                    radius={active ? 13 : { kecil: 7, sedang: 9, luas: 11 }[level.key]}
                    pathOptions={{ color: '#fff', weight: active ? 3 : 2, fillColor: level.color, fillOpacity: 0.92 }}
                    eventHandlers={{ click: () => onSelect(location.id) }}
                  >
                    <Tooltip permanent direction={labelSide[location.id] ?? 'right'} offset={[labelSide[location.id] === 'left' ? -10 : 10, 0]} className={`pin-label${active ? ' active' : ''}`}>{shortName(location)}</Tooltip>
                    <Popup>{reportTitle(location)} • {formatPercentage(location.flood_percentage)}%</Popup>
                  </CircleMarker>
                );
              })}
            </MapContainer>
            <ul className="map-legend" aria-label="Keterangan warna titik">
              {severityLevels.map((level, index) => (
                <li key={level.key}><i style={{ background: level.color }} />{level.label} <span>{index < severityLevels.length - 1 ? `${level.min}–${severityLevels[index + 1].min}%` : `≥ ${level.min}%`}</span></li>
              ))}
            </ul>
          </div>
          <p className="muted map-footnote">Persentase adalah luas area foto yang tertutup genangan, bukan kedalaman air.</p>
        </div>
        {shownDetail ? <LocationDetail key={shownDetail.id} location={shownDetail} now={now} isOwn={shownDetail.id === justReported} /> : (
          <aside className="panel map-detail empty-detail">
            <h2>Belum ada laporan</h2>
            <p className="muted">Laporan genangan yang ditandai dari halaman Analisis foto akan muncul di sini.</p>
          </aside>
        )}
      </div>

      {sorted.length > 0 && (
        <section className="report-list" aria-labelledby="report-list-title">
          <h2 id="report-list-title">Laporan terbaru</h2>
          <ul>
            {sorted.map((location) => (
              <li key={location.id}>
                <button type="button" aria-pressed={shownDetail?.id === location.id} onClick={() => { onSelect(location.id); window.scrollTo({ top: 0, behavior: 'smooth' }); }}>
                  <img src={location.overlay_url ?? location.photo_url} alt="" loading="lazy" />
                  <span className="report-card-body">
                    <strong>{reportTitle(location)}</strong>
                    <span className="muted">{timeAgo(location.created_at, now)}{(location.is_demo || location.example) ? ' • Contoh' : ''}</span>
                    <span className="report-card-meta"><SeverityChip percentage={location.flood_percentage} /> {formatPercentage(location.flood_percentage)}%</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
          {hasDemo && <p className="muted map-footnote">Laporan berlabel “Contoh” adalah data demonstrasi: foto dari dataset banjir Parepare yang dianalisis model Floodix, ditempatkan di titik rawan genangan Jakarta.</p>}
        </section>
      )}
    </section>
  );
}

function LocationDetail({ location, now, isOwn }) {
  const [overlay, setOverlay] = useState(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!location.example) return;
    let current = true;
    createDemoResult(location.photo_url, location.flood_percentage)
      .then((result) => { if (current) setOverlay(result.overlay_data_url); })
      .catch(() => { if (current) setFailed(true); });
    return () => { current = false; };
  }, [location.example, location.flood_percentage, location.photo_url]);

  const overlayUrl = location.overlay_url ?? overlay;

  const isDemo = location.is_demo || location.example;

  return (
    <aside className="panel map-detail" aria-labelledby="point-title">
      <p className="mode">{isOwn ? 'Laporan kamu' : isDemo ? 'Laporan contoh' : demoMode ? 'Data simulasi' : 'Laporan warga'}{location.created_at ? ` • ${timeAgo(location.created_at, now)}` : ''}</p>
      <h2 id="point-title">{reportTitle(location)}</h2>
      <div className="detail-summary">
        <SeverityChip percentage={location.flood_percentage} />
        <p><strong>{formatPercentage(location.flood_percentage)}%</strong> area foto tergenang</p>
      </div>
      <div className="photos comparison">
        <figure><img src={location.photo_url} alt="Foto pada titik genangan" /><figcaption>{location.example ? 'Foto ilustrasi' : 'Foto laporan'}</figcaption></figure>
        <figure>
          {overlayUrl && <img src={overlayUrl} alt="Sorotan genangan pada foto" />}
          {!overlayUrl && <p className="muted" role="status">{failed ? 'Overlay gagal dimuat.' : 'Memuat overlay…'}</p>}
          <figcaption>{demoMode ? 'Overlay simulasi' : 'Overlay genangan'}</figcaption>
        </figure>
      </div>
      <p className="muted map-note">{location.latitude.toFixed(5)}, {location.longitude.toFixed(5)}{location.created_at ? ` • ${new Date(location.created_at * 1000).toLocaleString('id-ID', { dateStyle: 'medium', timeStyle: 'short' })}` : ''}</p>
      {location.example && <p className="muted map-note">Titik contoh memakai foto ilustrasi yang sama.</p>}
      {location.is_demo && <p className="muted map-note">Laporan contoh: fotonya dari dataset banjir Parepare, bukan dari lokasi ini.</p>}
    </aside>
  );
}

function formatPercentage(value) {
  return new Intl.NumberFormat('id-ID', { maximumFractionDigits: 1 }).format(value);
}

function App() {
  const [view, setViewState] = useState(() => (window.location.hash === '#peta' ? 'map' : 'analysis'));
  function setView(next) {
    setViewState(next);
    window.history.replaceState(null, '', next === 'map' ? '#peta' : window.location.pathname);
  }
  const [photo, setPhoto] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [location, setLocation] = useState(null);
  const [locationName, setLocationName] = useState('');
  const [justReported, setJustReported] = useState(null);
  const [retry, setRetry] = useState(0);
  const [reports, setReports] = useState([]);
  const [selectedReport, setSelectedReport] = useState(null);
  const [mapError, setMapError] = useState('');
  const [reportError, setReportError] = useState('');
  const [saving, setSaving] = useState(false);
  const [marked, setMarked] = useState(false);
  const input = useRef(null);
  const demoPhotos = useRef([]);
  const busy = loading || saving;
  const hasLocation = Boolean(location);

  useEffect(() => {
    if (photo) return () => URL.revokeObjectURL(photo.url);
  }, [photo]);

  useEffect(() => {
    const urls = demoPhotos.current;
    return () => urls.forEach((url) => URL.revokeObjectURL(url));
  }, []);

  useEffect(() => {
    if (!photo || !hasLocation) {
      setLoading(false);
      setResult(null);
      return;
    }
    const request = new AbortController();
    setLoading(true);
    setError('');
    predictFlood(photo, request.signal)
      .then((next) => { if (!request.signal.aborted) setResult(next); })
      .catch((cause) => { if (!request.signal.aborted) setError(cause.message); })
      .finally(() => { if (!request.signal.aborted) setLoading(false); });
    return () => request.abort();
  }, [photo, hasLocation, retry]);

  useEffect(() => {
    if (view !== 'map' || demoMode) return;
    const request = new AbortController();
    let timer;

    async function refreshReports() {
      try {
        const next = await listReports(request.signal);
        if (!request.signal.aborted) {
          setReports(next);
          setMapError('');
        }
      } catch {
        if (!request.signal.aborted) setMapError('Peta belum bisa diperbarui. Mencoba lagi dalam 5 detik.');
      } finally {
        if (!request.signal.aborted) timer = setTimeout(refreshReports, 5000);
      }
    }

    refreshReports();
    return () => {
      request.abort();
      clearTimeout(timer);
    };
  }, [view]);

  function setPhotoFile(file) {
    if (!file) return;
    setError('');
    setResult(null);
    setMarked(false);
    setReportError('');
    if (!imageTypes.includes(file.type) || file.size > maxPhotoBytes) {
      setPhoto(null);
      setError('Pilih foto JPEG, PNG, atau WebP dengan ukuran maksimal 10 MB.');
      return;
    }

    setPhoto({ file, url: URL.createObjectURL(file) });
  }

  async function markFlood() {
    if (busy || marked || !location || !(result?.flood_percentage > 0)) return;
    setSaving(true);
    setReportError('');
    try {
      let report;
      if (demoMode) {
        const photoUrl = URL.createObjectURL(photo.file);
        demoPhotos.current.push(photoUrl);
        report = {
          id: `local-${demoPhotos.current.length}`,
          label: `Simulasi ${demoPhotos.current.length}`,
          place_name: locationName || null,
          created_at: Date.now() / 1000,
          latitude: location[0],
          longitude: location[1],
          flood_percentage: result.flood_percentage,
          photo_url: photoUrl,
          overlay_url: result.overlay_data_url,
        };
      } else {
        if (typeof result.analysis_id !== 'string' || !result.analysis_id) throw new Error('Hasil dari backend belum memiliki ID analisis untuk menyimpan laporan.');
        report = await saveReport(result.analysis_id, location, locationName);
      }
      setReports((previous) => [report, ...previous.filter((entry) => entry.id !== report.id)]);
      setSelectedReport(report.id);
      setJustReported(report.id);
      setMarked(true);
      setView('map');
      window.scrollTo(0, 0);
    } catch (cause) {
      setReportError(cause.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <a className="skip-link" href="#main-content">Lewati ke konten</a>
      <header className="site-header">
        <div className="header-content">
          <button type="button" className="brand" onClick={() => setView('analysis')}>
            <span className="brand-mark" aria-hidden="true"><i /><i /><i /></span>
            Floodix
          </button>
          <nav aria-label="Navigasi utama">
            <button type="button" aria-current={view === 'analysis' ? 'page' : undefined} onClick={() => setView('analysis')}>Analisis foto</button>
            <button type="button" aria-current={view === 'map' ? 'page' : undefined} onClick={() => setView('map')}>Peta genangan</button>
          </nav>
        </div>
      </header>

      <main id="main-content" tabIndex={-1}>
        {view === 'map' ? <FloodMap reports={reports} selectedId={selectedReport} onSelect={setSelectedReport} loadError={mapError} justReported={justReported} /> : (
          <>
            <section className="hero" aria-labelledby="page-title">
              <div className="hero-copy">
                <h1 id="page-title">Laporkan genangan dengan satu foto</h1>
                <p>Floodix menandai area yang tergenang di foto kamu, lalu menaruhnya di peta supaya warga lain tahu jalan mana yang sebaiknya dihindari.</p>
                <div className="hero-actions">
                  <a className="primary" href="#analisis">Analisis foto</a>
                  <button className="secondary" type="button" onClick={() => { setView('map'); window.scrollTo(0, 0); }}>Lihat peta genangan</button>
                </div>
              </div>
              <figure className="hero-photo">
                <div>
                  <img src={referencePhoto} width="720" height="1280" alt="Jalan yang tergenang air" />
                  <img src={referenceOverlay} width="576" height="1024" alt="Foto yang sama dengan area genangan disorot biru oleh Floodix" />
                </div>
                <figcaption><span>Foto asli</span><span>Deteksi Floodix: 59% area foto tergenang</span></figcaption>
              </figure>
            </section>

            <section className="analysis" id="analisis" aria-labelledby="analysis-title" tabIndex={-1}>
              <div className="analysis-heading">
                <h2 id="analysis-title">Analisis foto</h2>
                {demoMode && <p className="mode">Mode simulasi</p>}
              </div>
              <div className="workspace">
                <section className="panel upload" aria-labelledby="upload-title">
                  <div className="panel-heading">
                    <h3 id="upload-title">Unggah foto dan pilih lokasi</h3>
                  </div>
                  <div
                    className={`dropzone${dragging ? ' dragging' : ''}`}
                    onDragOver={(event) => {
                      event.preventDefault();
                      if (!busy) setDragging(true);
                    }}
                    onDragLeave={(event) => {
                      if (!event.currentTarget.contains(event.relatedTarget)) setDragging(false);
                    }}
                    onDrop={(event) => {
                      event.preventDefault();
                      setDragging(false);
                      if (!busy) setPhotoFile(event.dataTransfer.files[0]);
                    }}
                  >
                    {photo ? <img className="thumbnail" src={photo.url} alt="" /> : <span className="upload-symbol" aria-hidden="true"><i /></span>}
                    <p className="drop-title">{photo ? photo.file.name : 'Tarik foto ke sini'}</p>
                    <p className="muted" id="photo-hint">JPG, PNG, atau WebP • Maks. 10 MB</p>
                    <input
                      ref={input}
                      type="file"
                      hidden
                      accept={imageTypes.join(',')}
                      disabled={busy}
                      onChange={(event) => {
                        setPhotoFile(event.target.files[0]);
                        event.target.value = '';
                      }}
                    />
                    <button className="secondary" type="button" disabled={busy} aria-describedby="photo-hint" onClick={() => input.current?.click()}>{photo ? 'Ganti foto' : 'Pilih foto'}</button>
                  </div>
                  <LocationPicker location={location} onSelect={(coordinates, name) => { setLocation(coordinates); setLocationName(name || ''); }} disabled={saving || marked} />
                </section>

                <section className="panel results" aria-labelledby="result-heading" aria-busy={loading}>
                  <div className="panel-heading">
                    <h3 id="result-heading">{result && demoMode ? 'Hasil simulasi' : 'Hasil analisis'}</h3>
                    {loading && <p className="muted" role="status">Sedang menganalisis foto…</p>}
                  </div>
                  {error && <p className="error" role="alert">{error}</p>}
                  {error && photo && hasLocation && <button className="secondary" type="button" disabled={busy} onClick={() => setRetry((value) => value + 1)}>Coba analisis lagi</button>}
                  {result && (
                    <div className="result-summary" role="status">
                      <p><strong>{formatPercentage(result.flood_percentage)}%</strong> {demoMode ? 'area contoh pada gambar' : 'piksel pada gambar terdeteksi tergenang'}</p>
                      {result.is_low_light && <p className="caution">Foto gelap. Periksa hasil dengan hati-hati.</p>}
                    </div>
                  )}
                  {result?.flood_percentage > 0 && (
                    <div className="mark-actions">
                      <button className="primary" type="button" disabled={busy || marked} onClick={markFlood}>{marked ? 'Sudah ditandai' : saving ? 'Menyimpan…' : 'Tandai genangan'}</button>
                      {demoMode && <p className="muted">Pin simulasi berlaku di tab ini sampai halaman dimuat ulang.</p>}
                      {reportError && <p className="error" role="alert">{reportError}</p>}
                    </div>
                  )}
                  {photo ? (
                    <div className={`photos${result ? ' comparison' : ''}`}>
                      <figure>
                        <img src={photo.url} alt="Foto yang diunggah" />
                        <figcaption>Foto asli</figcaption>
                      </figure>
                      {result && (
                        <figure>
                          <img src={result.overlay_data_url} alt={demoMode ? 'Contoh sorotan pada foto' : 'Foto dengan area genangan disorot'} />
                          <figcaption>{demoMode ? 'Overlay simulasi' : 'Overlay genangan'}</figcaption>
                        </figure>
                      )}
                    </div>
                  ) : (
                    <div className="empty-result">
                      <span className="preview-symbol" aria-hidden="true"><i /></span>
                      <p>Belum ada hasil</p>
                      <span>Unggah foto dan pilih lokasi untuk melihat overlay genangan di sini.</span>
                    </div>
                  )}
                </section>
              </div>
            </section>
          </>
        )}
      </main>
    </>
  );
}

createRoot(document.getElementById('root')).render(<App />);
