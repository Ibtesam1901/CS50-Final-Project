document.addEventListener('DOMContentLoaded', () => {
    const cfgEl = document.getElementById('feedPageConfig');
    if (!cfgEl) return;
    const cfg = JSON.parse(cfgEl.textContent || '{}');
    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    const csrfToken = csrfMeta ? csrfMeta.getAttribute('content') : '';

    let map = null;
    let markersLayer = null;
    let userMarker = null;
    let currentLat = cfg.userLat;
    let currentLng = cfg.userLng;
    const DEFAULT_CENTER = cfg.defaultCenter || { lat: 14.4644, lng: 75.9218, zoom: 13 };

    function placeUserBeacon(lat, lng) {
        if (!map) return;
        if (userMarker) map.removeLayer(userMarker);
        const css = getComputedStyle(document.documentElement);
        const beige = css.getPropertyValue('--almond').trim() || '#F5DFC5';
        const dark = css.getPropertyValue('--redwood-900').trim() || '#3A1F17';
        const userIcon = L.divIcon({
            html: `<div style="background-color: ${beige}; width: 18px; height: 18px; border-radius: 50%; border: 3px solid ${dark};"></div>`,
            className: 'user-live-pin',
            iconSize: [18, 18],
            iconAnchor: [9, 9]
        });
        userMarker = L.marker([lat, lng], { icon: userIcon }).addTo(map).bindPopup('<strong>Your Location</strong>');
    }

    async function loadMapPins() {
        try {
            const url = currentLat && currentLng ? `/api/posts?lat=${currentLat}&lng=${currentLng}` : '/api/posts';
            const res = await fetch(url);
            const posts = await res.json();
            markersLayer.clearLayers();

            const css = getComputedStyle(document.documentElement);
            const rosy = css.getPropertyValue('--redwood-700').trim() || '#7A3F30';
            const moss = css.getPropertyValue('--cambridge-blue').trim() || '#A1B5A8';
            const beige = css.getPropertyValue('--almond').trim() || '#F5DFC5';

            const bounds = [];
            if (currentLat && currentLng) bounds.push([currentLat, currentLng]);

            posts.forEach(p => {
                if (p.latitude && p.longitude) {
                    const marker = L.circleMarker([p.latitude, p.longitude], {
                        radius: p.urgency === 'urgent' ? 12 : 9,
                        fillColor: p.post_type === 'request' ? rosy : moss,
                        color: beige,
                        weight: 2,
                        opacity: 1,
                        fillOpacity: 0.92
                    });
                    const distanceBadge = p.distance_km !== null
                        ? `<div class="badge bg-success-subtle text-success border mb-1"><i class="fa-solid fa-person-walking me-1"></i>${p.distance_km} km away</div>`
                        : '';
                    marker.bindPopup(`
                        <div style="min-width: 210px;">
                            <div class="d-flex justify-content-between align-items-center mb-1">
                                <span class="badge ${p.post_type === 'request' ? 'badge-request' : 'badge-offer'} text-uppercase">${p.post_type}</span>
                                <span class="badge bg-secondary">${p.category}</span>
                            </div>
                            ${p.urgency === 'urgent' ? '<span class="badge bg-danger mb-1">Urgent</span>' : ''}
                            <h6 class="fw-bold my-1">${p.title}</h6>
                            ${distanceBadge}
                            <p class="small mb-1"><i class="fa-solid fa-location-dot text-danger"></i> ${p.location_details || p.neighborhood}</p>
                            <div class="small text-muted mb-2">Posted by ${p.username}</div>
                            <a href="/post/${p.id}" class="btn btn-sm btn-primary w-100 fw-semibold">View post</a>
                        </div>
                    `);
                    markersLayer.addLayer(marker);
                    bounds.push([p.latitude, p.longitude]);
                }
            });

            const fitBtn = document.getElementById('fitAllPinsBtn');
            if (fitBtn) {
                fitBtn.addEventListener('click', () => {
                    if (bounds.length > 1) map.fitBounds(bounds, { padding: [50, 50] });
                });
            }
            const centerBtn = document.getElementById('recenterMapToUserBtn');
            if (centerBtn && currentLat && currentLng) {
                centerBtn.addEventListener('click', () => {
                    map.setView([currentLat, currentLng], 15);
                    if (userMarker) userMarker.openPopup();
                });
            }
        } catch (err) {
            console.error('Error fetching map pins:', err);
        }
    }

    function initMap() {
        if (map || typeof L === 'undefined') return;
        const centerLat = currentLat || DEFAULT_CENTER.lat;
        const centerLng = currentLng || DEFAULT_CENTER.lng;
        map = L.map('neighborhoodMap').setView([centerLat, centerLng], currentLat ? 14 : DEFAULT_CENTER.zoom);
        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
            maxZoom: 19,
            attribution: '&copy; OpenStreetMap contributors | NeighborGrid'
        }).addTo(map);
        markersLayer = L.layerGroup().addTo(map);
        if (currentLat && currentLng) placeUserBeacon(currentLat, currentLng);
        loadMapPins();
    }

    const viewFeedBtn = document.getElementById('viewFeedBtn');
    const viewMapBtn = document.getElementById('viewMapBtn');
    const feedSection = document.getElementById('feedSection');
    const mapSection = document.getElementById('mapSection');
    const recenterBtn = document.getElementById('recenterLocBtn');

    if (viewMapBtn && viewFeedBtn && feedSection && mapSection) {
        viewMapBtn.addEventListener('click', () => {
            viewMapBtn.classList.add('active');
            viewFeedBtn.classList.remove('active');
            mapSection.classList.remove('d-none');
            feedSection.classList.add('d-none');
            initMap();
            setTimeout(() => { if (map) map.invalidateSize(); }, 200);
        });
        viewFeedBtn.addEventListener('click', () => {
            viewFeedBtn.classList.add('active');
            viewMapBtn.classList.remove('active');
            feedSection.classList.remove('d-none');
            mapSection.classList.add('d-none');
        });
    }

    if (recenterBtn) {
        recenterBtn.addEventListener('click', () => {
            if (!navigator.geolocation) return;
            recenterBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin me-1"></i> Pinpointing...';
            navigator.geolocation.getCurrentPosition(
                async (pos) => {
                    currentLat = pos.coords.latitude;
                    currentLng = pos.coords.longitude;
                    await fetch('/api/user/location', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
                        body: JSON.stringify({ latitude: currentLat, longitude: currentLng })
                    });
                    window.location.reload();
                },
                (err) => {
                    alert('Could not update live coordinates: ' + err.message);
                    recenterBtn.innerHTML = '<i class="fa-solid fa-location-crosshairs me-1 text-warning"></i> Pin My Exact GPS Location';
                }
            );
        });
    }
});
