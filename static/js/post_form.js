document.addEventListener('DOMContentLoaded', () => {
    const desc = document.getElementById('description');
    const counter = document.getElementById('charCounter');
    if (desc && counter) {
        desc.addEventListener('input', () => {
            counter.textContent = `${desc.value.length} / 1000 characters`;
        });
    }

    const catSelect = document.getElementById('category_id');
    const urgencySelect = document.getElementById('urgency');
    const emWarning = document.getElementById('emergencyWarning');

    function checkEmergencyNotice() {
        if (!catSelect || !urgencySelect || !emWarning) return;
        const isUrgent = urgencySelect.value === 'urgent';
        const selectedOpt = catSelect.options[catSelect.selectedIndex];
        const isEmergencyCat = selectedOpt && selectedOpt.getAttribute('data-emergency') === 'true';
        emWarning.classList.toggle('d-none', !(isUrgent || isEmergencyCat));
    }

    if (catSelect && urgencySelect && emWarning) {
        catSelect.addEventListener('change', checkEmergencyNotice);
        urgencySelect.addEventListener('change', checkEmergencyNotice);
    }

    const detectBtn = document.getElementById('detectLocationBtn');
    if (detectBtn) {
        detectBtn.addEventListener('click', () => {
            if (!navigator.geolocation) return;
            detectBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin me-1"></i> Locating...';
            navigator.geolocation.getCurrentPosition(
                pos => {
                    const latInput = document.getElementById('latitude');
                    const lngInput = document.getElementById('longitude');
                    if (latInput) latInput.value = pos.coords.latitude.toFixed(6);
                    if (lngInput) lngInput.value = pos.coords.longitude.toFixed(6);
                    detectBtn.innerHTML = '<i class="fa-solid fa-check me-1"></i> Coordinates Set';
                    detectBtn.classList.replace('btn-outline-secondary', 'btn-outline-success');
                },
                () => {
                    alert('Could not retrieve location. You may enter cross streets or coordinates manually.');
                    detectBtn.innerHTML = '<i class="fa-solid fa-crosshairs me-1"></i> Use My Current Location';
                }
            );
        });
    }
});
