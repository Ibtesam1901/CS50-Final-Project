document.addEventListener('DOMContentLoaded', () => {
    const grid = document.getElementById('recoveryCodesGrid');
    const copyBtn = document.getElementById('copyRecoveryCodesBtn');
    const dlBtn = document.getElementById('downloadRecoveryCodesBtn');
    const checkbox = document.getElementById('savedConfirmed');
    const continueBtn = document.getElementById('continueAfterCodesBtn');

    const rawCodes = grid ? (grid.getAttribute('data-codes') || '') : '';

    if (copyBtn && rawCodes) {
        copyBtn.addEventListener('click', () => {
            if (navigator.clipboard) {
                navigator.clipboard.writeText(rawCodes).then(() => {
                    copyBtn.innerHTML = '<i class="fa-solid fa-check me-1" aria-hidden="true"></i> Copied!';
                }).catch(() => {});
            }
        });
    }

    if (dlBtn && rawCodes) {
        dlBtn.addEventListener('click', () => {
            const content = 'NeighborGrid Recovery Codes (each single-use)\n==========================================\n' + rawCodes + '\n';
            const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = 'neighborgrid-recovery-codes.txt';
            document.body.appendChild(a);
            a.click();
            a.remove();
            URL.revokeObjectURL(url);
        });
    }

    if (checkbox && continueBtn) {
        checkbox.addEventListener('change', () => {
            continueBtn.disabled = !checkbox.checked;
        });
    }
});
