/*
 * The map requests corridor, crash, and optional bike-route records from
 * NYC Open Data. It contains no hard-coded example locations or outcomes.
 */
(() => {
  const CORRIDOR_URL = 'https://data.cityofnewyork.us/resource/36nr-7fbp.geojson?$limit=250';
  const INTERSECTION_URL = 'https://data.cityofnewyork.us/resource/tmt9-43em.geojson?$limit=500';
  const BIKE_URL = 'https://data.cityofnewyork.us/resource/mzxg-pwib.geojson?$limit=5000';
  const CRASH_BASE = 'https://data.cityofnewyork.us/resource/h9gi-nx95.json';
  const mapStatus = document.querySelector('#map-status');
  const corridorCount = document.querySelector('#corridor-count');
  const crashCount = document.querySelector('#crash-count');
  const crashWindow = document.querySelector('#crash-window');
  const clusterCount = document.querySelector('#cluster-count');
  const intersectionCount = document.querySelector('#intersection-count');
  const clusterButton = document.querySelector('#toggle-clusters');
  const intersectionButton = document.querySelector('#toggle-intersections');
  const crashButton = document.querySelector('#toggle-crashes');
  const bikeButton = document.querySelector('#toggle-bike');
  const corridorState = { text: 'Loading official corridors…' };
  const clusterState = { text: 'Cluster centroids not shown' };
  const intersectionState = { text: 'Priority intersections not shown' };
  const crashState = { text: 'Loading recent crash records…' };
  let corridorLayer, crashLayer, bikeLayer, clusterLayer, intersectionLayer;
  let crashLoading = false, clusterLoading = false, intersectionLoading = false, crashSourceMode = 'live';

  // Canvas keeps tens of thousands of crash circles from creating tens of
  // thousands of separate SVG nodes in the browser.
  const map = L.map('map', { scrollWheelZoom: true, zoomControl: false, preferCanvas: true }).setView([40.7128, -73.96], 10);
  // Keep Leaflet's native, keyboard-accessible zoom buttons in the map's lower-right corner.
  L.control.zoom({ position: 'bottomright' }).addTo(map);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'
  }).addTo(map);

  function updateMapStatus() {
    mapStatus.textContent = `${corridorState.text} · ${clusterState.text} · ${intersectionState.text} · ${crashState.text}`;
  }

  function cityApi(url) {
    // A timeout turns a stalled public endpoint into a readable error state.
    return fetch(url, {
      headers: { Accept: 'application/json' },
    signal: AbortSignal.timeout(12000)
    }).then(response => {
      if (!response.ok) throw new Error(`NYC Open Data responded ${response.status}`);
      return response.json();
    });
  }

  // Build popup content with text nodes so public dataset values are never
  // interpreted as HTML. The popup explains what a cluster centroid means.
  function clusterPopup(properties) {
    const box = document.createElement('div');
    box.className = 'cluster-popup';
    const heading = document.createElement('strong');
    heading.textContent = 'DBSCAN cluster centroid · 75 m / minimum 5';
    box.appendChild(heading);
    const addLine = (label, value) => {
      const row = document.createElement('p');
      const lead = document.createElement('b');
      lead.textContent = `${label}: `;
      row.append(lead, document.createTextNode(String(value)));
      box.appendChild(row);
    };
    const years = String(properties.train_years || 'not listed');
    const yearCount = Number(properties.train_year_count || years.split(',').filter(Boolean).length);
    const holdoutCount = Number(properties.holdout_2025_events || 0);
    const corridorDistance = Number(properties.distance_to_priority_corridor_m);
    const intersectionDistance = Number(properties.distance_to_priority_intersection_m);
    const beyondBoth = corridorDistance > 25 && intersectionDistance > 25;
    const repeatScreen = yearCount >= 2 && holdoutCount >= 1 && beyondBoth;
    addLine('Screen status', repeatScreen ? 'Meets the 429-candidate time + distance screen' : 'Primary-model centroid; does not meet all candidate-screen rules');
    addLine('2022–24 crash events', Number(properties.train_events || 0).toLocaleString());
    addLine('Pedestrian injuries / deaths in training years', `${Number(properties.train_injuries || 0)} / ${Number(properties.train_deaths || 0)}`);
    addLine('Training years with events', years);
    addLine('2025 nearby holdout events', holdoutCount.toLocaleString());
    addLine('Centroid distance to current DOT corridor', `${Number.isFinite(corridorDistance) ? corridorDistance.toFixed(1) : 'not available'} m`);
    addLine('Centroid distance to current DOT intersection', `${Number.isFinite(intersectionDistance) ? intersectionDistance.toFixed(1) : 'not available'} m`);
    if (properties.street_names) addLine('Street names in source records (clues only)', properties.street_names);
    const note = document.createElement('small');
    note.textContent = 'This dot marks the cluster center, not every crash or the full cluster boundary. Check source reports and the street in person; this is not a safety verdict.';
    box.appendChild(note);
    return box;
  }

  async function loadClusterLayer() {
    if (clusterLoading) return;
    clusterLoading = true;
    clusterButton.disabled = true;
    clusterButton.textContent = 'Loading model centroids…';
    clusterState.text = 'Loading primary 75 m / 5 GeoJSON…';
    updateMapStatus();
    try {
      const response = await fetch('research/dbscan_primary.geojson', { headers: { Accept: 'application/geo+json, application/json' } });
      if (!response.ok) throw new Error(`Cluster file responded ${response.status}`);
      const geojson = await response.json();
      const primary = geojson.features || [];
      if (primary.length !== 1127) throw new Error(`Expected 1,127 primary-setting centroids; found ${primary.length}`);

      // SVG is reserved for the 1,127 clusters so each dot can receive a
      // keyboard focus target; the much larger live crash layer stays canvas.
      const clusterRenderer = L.svg({ padding: 0.4 });
      clusterLayer = L.geoJSON({ type: 'FeatureCollection', features: primary }, {
        renderer: clusterRenderer,
        pointToLayer: (feature, latlng) => {
          const p = feature.properties || {};
          const yearCount = Number(p.train_year_count || 0);
          const holdoutCount = Number(p.holdout_2025_events || 0);
          const beyondBoth = Number(p.distance_to_priority_corridor_m) > 25 && Number(p.distance_to_priority_intersection_m) > 25;
          const candidate = yearCount >= 2 && holdoutCount >= 1 && beyondBoth;
          const eventCount = Number(p.train_events || 5);
          const radius = Math.min(10, Math.max(4, 3.5 + Math.log2(Math.max(1, eventCount) / 5)));
          const summary = `Cluster centroid; ${eventCount} training crash events; years ${p.train_years || 'not listed'}; ${holdoutCount} nearby 2025 events; ${candidate ? 'meets' : 'does not meet'} the candidate screen.`;
          return L.circleMarker(latlng, {
            renderer: clusterRenderer, radius, keyboard: true, title: summary,
            color: candidate ? '#705222' : '#425653', weight: 1.2,
            fillColor: candidate ? '#e5b94b' : '#9aaca2', fillOpacity: .82
          });
        },
        onEachFeature: (feature, layer) => {
          const p = feature.properties || {};
          layer.bindPopup(clusterPopup(p), { maxWidth: 350, minWidth: 240 });
          layer.on('add', () => {
            const path = layer.getElement?.();
            if (!path) return;
            if (path.dataset.keyboardPopupReady === 'true') return;
            path.dataset.keyboardPopupReady = 'true';
            const years = String(p.train_years || 'not listed');
            const holdout = Number(p.holdout_2025_events || 0);
            const isCandidate = Number(p.train_year_count || 0) >= 2 && holdout >= 1 &&
              Number(p.distance_to_priority_corridor_m) > 25 && Number(p.distance_to_priority_intersection_m) > 25;
            path.setAttribute('tabindex', '0');
            path.setAttribute('role', 'button');
            path.setAttribute('aria-label', `Cluster centroid. ${Number(p.train_events || 0)} training crash events. Training years ${years}. ${holdout} nearby 2025 events. ${isCandidate ? 'Meets' : 'Does not meet'} the candidate screen. Press Enter to read details.`);
            path.addEventListener('keydown', event => {
              if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); layer.openPopup(); }
            });
          });
        }
      });
      clusterCount.textContent = primary.length.toLocaleString();
      clusterLayer.addTo(map);
      clusterButton.textContent = 'Hide model centroids';
      clusterButton.setAttribute('aria-pressed', 'true');
      clusterState.text = `${primary.length.toLocaleString()} model centroids shown; candidate status in popup`;
    } catch (error) {
      clusterState.text = 'Cluster GeoJSON could not load';
      clusterButton.textContent = 'Retry model centroids';
      clusterButton.setAttribute('aria-pressed', 'false');
      console.error('Could not load the primary DBSCAN cluster GeoJSON:', error);
    } finally {
      clusterLoading = false;
      clusterButton.disabled = false;
      updateMapStatus();
    }
  }

  clusterButton.addEventListener('click', () => {
    if (clusterLayer) {
      const showing = map.hasLayer(clusterLayer);
      if (showing) map.removeLayer(clusterLayer); else clusterLayer.addTo(map);
      clusterButton.setAttribute('aria-pressed', String(!showing));
      clusterButton.textContent = showing ? 'Show model centroids' : 'Hide model centroids';
      clusterState.text = showing ? 'Cluster centroids hidden' : 'Primary 75 m / 5 centroids shown';
      updateMapStatus();
      return;
    }
    loadClusterLayer();
  });

  async function loadIntersectionLayer() {
    if (intersectionLoading) return;
    intersectionLoading = true;
    intersectionButton.disabled = true;
    intersectionButton.textContent = 'Loading DOT intersections…';
    intersectionState.text = 'Loading current NYC DOT intersection layer…';
    updateMapStatus();
    try {
      const data = await cityApi(INTERSECTION_URL);
      intersectionLayer = L.geoJSON(data, {
        pointToLayer: (_feature, latlng) => L.circleMarker(latlng, { radius: 5, color: '#4c3268', weight: 1.4, fillColor: '#b99bd4', fillOpacity: .9 }),
        onEachFeature: (feature, layer) => {
          const props = feature.properties || {};
          const box = document.createElement('div');
          const title = document.createElement('strong');
          title.textContent = 'NYC DOT Vision Zero Priority Intersection';
          box.appendChild(title);
          const descriptor = Object.entries(props).find(([key, value]) => /street|intersection|name/i.test(key) && value);
          const line = document.createElement('p');
          line.textContent = descriptor ? String(descriptor[1]) : 'Name not listed in the public layer';
          box.appendChild(line);
          const caveat = document.createElement('small');
          caveat.textContent = 'Current official map layer; it may not match the historical period of every crash.';
          box.appendChild(caveat);
          layer.bindPopup(box);
        }
      });
      intersectionCount.textContent = data.features.length.toLocaleString();
      intersectionLayer.addTo(map);
      intersectionButton.textContent = 'Hide DOT priority intersections';
      intersectionButton.setAttribute('aria-pressed', 'true');
      intersectionState.text = `${data.features.length.toLocaleString()} current priority intersections shown`;
    } catch (error) {
      intersectionState.text = 'Priority intersection data could not load';
      intersectionButton.textContent = 'Retry DOT intersections';
      intersectionButton.setAttribute('aria-pressed', 'false');
      console.error('Could not load NYC DOT priority intersections:', error);
    } finally {
      intersectionLoading = false;
      intersectionButton.disabled = false;
      updateMapStatus();
    }
  }

  intersectionButton.addEventListener('click', () => {
    if (intersectionLayer) {
      const showing = map.hasLayer(intersectionLayer);
      if (showing) map.removeLayer(intersectionLayer); else intersectionLayer.addTo(map);
      intersectionButton.textContent = showing ? 'Show DOT priority intersections' : 'Hide DOT priority intersections';
      intersectionButton.setAttribute('aria-pressed', String(!showing));
      intersectionState.text = showing ? 'Priority intersections hidden' : 'Current priority intersections shown';
      updateMapStatus();
      return;
    }
    loadIntersectionLayer();
  });

  cityApi(CORRIDOR_URL).then(data => {
    corridorLayer = L.geoJSON(data, {
      style: () => ({ className: 'corridor-line', color: '#d45b43', weight: 3.5, opacity: .88 }),
      onEachFeature: (_feature, layer) => {
        layer.bindPopup('<strong>NYC DOT Vision Zero Priority Corridor</strong><br><small>This official line shows a corridor selected for pedestrian-safety attention. It is not an AI risk score.</small>');
      }
    }).addTo(map);
    corridorCount.textContent = data.features.length.toLocaleString();
    const bounds = corridorLayer.getBounds();
    if (bounds.isValid()) map.fitBounds(bounds.pad(.07));
    corridorState.text = `${data.features.length} official corridors loaded`;
    updateMapStatus();
  }).catch(error => {
    corridorCount.textContent = '—';
    corridorState.text = 'Corridors could not load';
    updateMapStatus();
    console.error('Could not load NYC DOT corridor data:', error);
  });

  function renderCrashLayer(records, sourceMode, dateWindow) {
    crashSourceMode = sourceMode;
    const points = records.map(record => ({
      type: 'Feature',
      properties: record,
      geometry: { type: 'Point', coordinates: [Number(record.longitude), Number(record.latitude)] }
    })).filter(point => Number.isFinite(point.geometry.coordinates[0]) && Number.isFinite(point.geometry.coordinates[1]));

    crashLayer = L.geoJSON({ type: 'FeatureCollection', features: points }, {
      pointToLayer: (_feature, latlng) => L.circleMarker(latlng, {
        radius: 5, color: '#fff', weight: 1.4, fillColor: '#754d91', fillOpacity: .9
      }),
      onEachFeature: (feature, layer) => {
        const p = feature.properties;
        const date = p.crash_date ? new Date(p.crash_date).toLocaleDateString() : 'Date not listed';
        const street = p.on_street_name || p.borough || 'Street name not listed';
        const provenance = sourceMode === 'snapshot' ? 'Dated NYC Open Data snapshot; not live or current.' : 'Police-reported NYC Open Data record; may be revised.';
        layer.bindPopup(`<strong>Pedestrian-involved injury/fatal crash</strong><br>${street}<br>${date}<br>Injured: ${p.number_of_pedestrians_injured || 0} · Killed: ${p.number_of_pedestrians_killed || 0}<br><small>${provenance}</small>`);
      }
    }).addTo(map);
    crashCount.textContent = points.length.toLocaleString();
    crashWindow.textContent = dateWindow;
    crashState.text = sourceMode === 'snapshot'
      ? `${points.length.toLocaleString()} dated snapshot records loaded · not live`
      : `${points.length.toLocaleString()} latest crash records loaded live`;
    crashButton.textContent = sourceMode === 'snapshot' ? 'Hide dated crash context' : 'Hide recent crash context';
    crashButton.setAttribute('aria-pressed', 'true');
    updateMapStatus();
  }

  async function loadRecentCrashRecords() {
    if (crashLoading) return;
    crashLoading = true;
    crashButton.disabled = true;
    crashButton.textContent = 'Loading city records…';
    crashState.text = 'Loading recent crash records…';
    updateMapStatus();

    // Request only the latest 800 matching events for a responsive context map.
    // The fixed research analysis separately uses all qualifying 2022–2025 rows.
    const queryThrough = new Date();
    const since = new Date(queryThrough);
    since.setFullYear(since.getFullYear() - 5);
    const startDate = since.toISOString().slice(0, 10);
    const endDate = queryThrough.toISOString().slice(0, 10);
    crashWindow.textContent = `${startDate} to ${endDate} · loading`;
    const where = `crash_date >= '${startDate}T00:00:00' AND crash_date <= '${endDate}T23:59:59.999' AND latitude IS NOT NULL AND longitude IS NOT NULL AND latitude != '0' AND longitude != '0' AND (number_of_pedestrians_injured > 0 OR number_of_pedestrians_killed > 0)`;
    const params = new URLSearchParams({
      '$select': 'crash_date,latitude,longitude,number_of_pedestrians_injured,number_of_pedestrians_killed,on_street_name',
      '$where': where,
      '$order': 'crash_date DESC',
      '$limit': '800'
    });

    try {
      const records = await cityApi(`${CRASH_BASE}?${params}`);
      const windowLabel = `Latest 800 within ${startDate} to ${endDate} · live API`;
      renderCrashLayer(records, 'live', windowLabel);
    } catch (error) {
      console.warn('Live NYC pedestrian crash request failed; trying dated NYC source snapshot:', error);
      try {
        const snapshotResponse = await fetch('crash-snapshot.json', { headers: { Accept: 'application/json' } });
        if (!snapshotResponse.ok) throw new Error(`Snapshot responded ${snapshotResponse.status}`);
        const snapshot = await snapshotResponse.json();
        const metadata = snapshot.metadata || {};
        if (!Array.isArray(snapshot.records) || !snapshot.records.length || !metadata.snapshot_date) {
          throw new Error('Snapshot is missing dated NYPD records or metadata');
        }
        const start = metadata.selected_date_start || 'date not listed';
        const end = metadata.selected_date_end || 'date not listed';
        const label = `Dated snapshot · queried ${metadata.snapshot_date} · ${snapshot.records.length.toLocaleString()} records (${start} to ${end}) · not live/current`;
        renderCrashLayer(snapshot.records, 'snapshot', label);
      } catch (snapshotError) {
        crashCount.textContent = '—';
        crashWindow.textContent = `${startDate} to ${endDate} · live data and dated snapshot unavailable`;
        crashState.text = 'Crash records could not load';
        crashButton.textContent = 'Retry crash records';
        crashButton.setAttribute('aria-pressed', 'false');
        updateMapStatus();
        console.error('Could not load live or snapshot NYC pedestrian crash records:', snapshotError);
      }
    } finally {
      crashLoading = false;
      crashButton.disabled = false;
    }
  }

  // Load the recent crash points on page open; the button only hides or retries them.
  loadRecentCrashRecords();
  crashButton.addEventListener('click', () => {
    if (crashLayer) {
      const showing = map.hasLayer(crashLayer);
      if (showing) map.removeLayer(crashLayer); else crashLayer.addTo(map);
      crashButton.setAttribute('aria-pressed', String(!showing));
      const noun = crashSourceMode === 'snapshot' ? 'dated crash context' : 'recent crash context';
      crashButton.textContent = showing ? `Show ${noun}` : `Hide ${noun}`;
      return;
    }
    loadRecentCrashRecords();
  });

  bikeButton.addEventListener('click', async () => {
    if (bikeLayer) {
      const showing = map.hasLayer(bikeLayer);
      if (showing) map.removeLayer(bikeLayer); else bikeLayer.addTo(map);
      bikeButton.setAttribute('aria-pressed', String(!showing));
      bikeButton.textContent = showing ? 'Show bike routes' : 'Hide bike routes';
      return;
    }
    bikeButton.disabled = true;
    bikeButton.textContent = 'Loading bike routes…';
    try {
      const data = await cityApi(BIKE_URL);
      bikeLayer = L.geoJSON(data, {
        style: () => ({ className: 'bike-route-line', color: '#438d70', weight: 2.4, opacity: .8, dashArray: '6 5' }),
        onEachFeature: (feature, layer) => {
          const p = feature.properties || {};
          const details = Object.entries(p).filter(([key, value]) => /street|route|facility|bike|boro/i.test(key) && value).slice(0, 3).map(([key, value]) => `${key.replaceAll('_', ' ')}: ${value}`).join('<br>');
          layer.bindPopup(`<strong>NYC DOT bicycle route</strong>${details ? `<br>${details}` : ''}<br><small>Official bike-route layer for context; imagery still needs checking.</small>`);
        }
      }).addTo(map);
      bikeButton.textContent = 'Hide bike routes';
      bikeButton.setAttribute('aria-pressed', 'true');
    } catch (error) {
      mapStatus.textContent = 'The bike-route API is temporarily unavailable. Use the source list below.';
      bikeButton.textContent = 'Try bike routes again';
      console.error('Could not load NYC DOT bike routes:', error);
    } finally {
      bikeButton.disabled = false;
    }
  });

})();
