document.addEventListener('DOMContentLoaded', () => {
    const cfgEl = document.getElementById('mapPageConfig');
    const mapEl = document.getElementById('fullMohallaMap');
    if (!cfgEl || !mapEl || typeof L === 'undefined') return;

    const cfg = JSON.parse(cfgEl.textContent || '{}');
    const DEFAULT_CENTER = cfg.defaultCenter || { lat: 14.4644, lng: 75.9218, zoom: 13 };
    const userLat = cfg.userLat;
    const userLng = cfg.userLng;

    const map = L.map('fullMohallaMap').setView(
        [userLat || DEFAULT_CENTER.lat, userLng || DEFAULT_CENTER.lng],
        userLat ? 14 : DEFAULT_CENTER.zoom
    );

    const tiles = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 19,
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
    });
    tiles.on('tileerror', () => {
        const errEl = document.getElementById('mapTileError');
        if (errEl) errEl.classList.remove('d-none');
    });
    tiles.addTo(map);

    const markersLayer = L.layerGroup().addTo(map);
    let allPosts = [];

    const css = getComputedStyle(document.documentElement);
    const C_DARK = css.getPropertyValue('--redwood-900').trim() || '#3A1F17';
    const C_MOSS = css.getPropertyValue('--cambridge-blue').trim() || '#A1B5A8';
    const C_BEIGE = css.getPropertyValue('--almond').trim() || '#F5DFC5';
    const C_ROSY = css.getPropertyValue('--redwood-700').trim() || '#7A3F30';

    if (userLat && userLng) {
        L.circleMarker([userLat, userLng], {
            radius: 9,
            fillColor: C_BEIGE,
            color: C_DARK,
            weight: 2,
            fillOpacity: 0.95
        }).addTo(map).bindPopup('<strong>Your area</strong>');
    }

    function escapeHtml(str) {
        if (!str) return '';
        const d = document.createElement('div');
        d.textContent = str;
        return d.innerHTML;
    }

    function renderMarkers() {
        markersLayer.clearLayers();
        const catFilter = document.getElementById('mapCategoryFilter');
        const urgFilter = document.getElementById('mapUrgencyFilter');
        const catVal = catFilter ? catFilter.value : 'all';
        const urgVal = urgFilter ? urgFilter.value : 'all';
        const bounds = [];

        allPosts.forEach(p => {
            if (catVal !== 'all' && String(p.category_id) !== catVal) return;
            if (urgVal !== 'all' && p.urgency !== urgVal) return;
            if (typeof p.latitude !== 'number' || typeof p.longitude !== 'number') return;

            const isReq = p.post_type === 'request';
            const marker = L.circleMarker([p.latitude, p.longitude], {
                radius: p.urgency === 'urgent' ? 11 : 8,
                fillColor: isReq ? C_ROSY : C_MOSS,
                color: C_BEIGE,
                weight: 2,
                fillOpacity: 0.92
            });

            marker.bindPopup(`
                <div style="min-width: 190px;">
                    <span class="badge ${isReq ? 'badge-request' : 'badge-offer'} mb-1">${isReq ? 'Request' : 'Offer'}</span>
                    <div class="fw-bold mb-1">${escapeHtml(p.title)}</div>
                    <div class="small text-muted mb-2">${escapeHtml(p.neighborhood)} &middot; by ${escapeHtml(p.username)}</div>
                    <a href="/post/${p.id}" class="btn btn-sm btn-primary w-100">View post</a>
                </div>
            `);
            markersLayer.addLayer(marker);
            bounds.push([p.latitude, p.longitude]);
        });
        return bounds;
    }

    fetch('/api/posts')
        .then(r => r.json())
        .then(data => {
            allPosts = Array.isArray(data) ? data : [];
            const bounds = renderMarkers();
            if (bounds.length > 1) {
                map.fitBounds(bounds, { padding: [40, 40] });
            }
        })
        .catch(err => console.warn('Could not load map posts:', err));

    const catEl = document.getElementById('mapCategoryFilter');
    const urgEl = document.getElementById('mapUrgencyFilter');
    const fitEl = document.getElementById('mapFitPinsBtn');
    if (catEl) catEl.addEventListener('change', renderMarkers);
    if (urgEl) urgEl.addEventListener('change', renderMarkers);
    if (fitEl) {
        fitEl.addEventListener('click', () => {
            const bounds = renderMarkers();
            if (bounds.length > 0) map.fitBounds(bounds, { padding: [40, 40] });
            else map.setView([DEFAULT_CENTER.lat, DEFAULT_CENTER.lng], DEFAULT_CENTER.zoom);
        });
    }
});
