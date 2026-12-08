document.addEventListener('DOMContentLoaded', () => {
    const form = document.getElementById('accountDetailsForm');
    if (!form) return;

    const usernameEl = document.getElementById('editUsername');
    const emailEl = document.getElementById('editEmail');
    const phoneEl = document.getElementById('editPhone');
    const areaEl = document.getElementById('editNeighborhood');
    const confirmWrap = document.getElementById('sensitiveConfirmWrap');
    const confirmPwEl = document.getElementById('accountCurrentPassword');
    const saveBtn = document.getElementById('saveAccountBtn');
    const discardBtn = document.getElementById('discardAccountBtn');
    const errBox = document.getElementById('accountInlineError');

    const initial = {
        username: usernameEl ? usernameEl.value : '',
        email: emailEl ? emailEl.value : '',
        phone: phoneEl ? phoneEl.value : '',
        area: areaEl ? areaEl.value : ''
    };

    function updateDirtyState() {
        const dirty = (
            (usernameEl && usernameEl.value !== initial.username) ||
            (emailEl && emailEl.value !== initial.email) ||
            (phoneEl && phoneEl.value !== initial.phone) ||
            (areaEl && areaEl.value !== initial.area)
        );
        const sensitiveDirty = (
            (emailEl && emailEl.value.trim().toLowerCase() !== initial.email.trim().toLowerCase()) ||
            (phoneEl && phoneEl.value.trim() !== initial.phone.trim())
        );
        if (saveBtn) saveBtn.disabled = !dirty;
        if (discardBtn) discardBtn.disabled = !dirty;
        if (confirmWrap) confirmWrap.classList.toggle('d-none', !sensitiveDirty);
        if (confirmPwEl) confirmPwEl.required = sensitiveDirty;
        if (errBox) {
            errBox.classList.add('d-none');
            errBox.textContent = '';
        }
    }

    [usernameEl, emailEl, phoneEl, areaEl].forEach(el => {
        if (el) el.addEventListener('input', updateDirtyState);
    });

    if (discardBtn) {
        discardBtn.addEventListener('click', () => {
            if (usernameEl) usernameEl.value = initial.username;
            if (emailEl) emailEl.value = initial.email;
            if (phoneEl) phoneEl.value = initial.phone;
            if (areaEl) areaEl.value = initial.area;
            if (confirmPwEl) confirmPwEl.value = '';
            updateDirtyState();
        });
    }

    form.addEventListener('submit', (e) => {
        if (usernameEl && !/^[A-Za-z0-9_]{3,20}$/.test(usernameEl.value.trim())) {
            e.preventDefault();
            if (errBox) {
                errBox.textContent = 'Username must be 3–20 characters (letters, numbers, underscores only).';
                errBox.classList.remove('d-none');
            }
            return;
        }
        if (saveBtn) {
            saveBtn.disabled = true;
            saveBtn.textContent = 'Saving...';
        }
    });
});
