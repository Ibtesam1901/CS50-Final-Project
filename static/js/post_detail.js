document.addEventListener('DOMContentLoaded', () => {
    const copyBtn = document.getElementById('copyPostLinkBtn');
    if (copyBtn) {
        copyBtn.addEventListener('click', () => {
            if (navigator.clipboard) {
                navigator.clipboard.writeText(window.location.href).then(() => {
                    alert('Post link copied to clipboard!');
                }).catch(() => {});
            }
        });
    }

    const cfgEl = document.getElementById('postDetailConfig');
    if (!cfgEl) return;
    const cfg = JSON.parse(cfgEl.textContent || '{}');

    const chatBox = document.getElementById('chatMessages');
    const scrollToBottom = () => {
        if (chatBox) chatBox.scrollTop = chatBox.scrollHeight;
    };
    scrollToBottom();

    function escapeHtml(str) {
        const div = document.createElement('div');
        div.textContent = str;
        return div.innerHTML;
    }

    if (cfg.canChat) {
        const postId = cfg.postId;
        const currentUserId = cfg.currentUserId;
        const initialStatus = cfg.postStatus;
        const chatForm = document.getElementById('chatForm');
        const chatInput = document.getElementById('chatInput');
        const chatSendBtn = document.getElementById('chatSendBtn');
        const chatSendError = document.getElementById('chatSendError');
        const chatRetryBtn = document.getElementById('chatRetryBtn');
        const csrfTokenEl = document.getElementById('chatCsrfToken');
        const csrfToken = csrfTokenEl ? csrfTokenEl.value : '';

        let lastMessageId = 0;
        document.querySelectorAll('#chatMessages [data-message-id]').forEach(el => {
            const mid = parseInt(el.getAttribute('data-message-id'), 10);
            if (mid > lastMessageId) lastMessageId = mid;
        });

        let lastSentText = '';
        let isPolling = false;

        async function pollChatMessages() {
            if (isPolling) return;
            isPolling = true;
            try {
                const res = await fetch(`/api/threads/${postId}/messages?after=${lastMessageId}`, { credentials: 'same-origin' });
                if (res.status === 401) return;
                if (res.ok) {
                    const data = await res.json();
                    if (data.status === 'ok') {
                        if (data.post_status && data.post_status !== initialStatus) {
                            window.location.reload();
                            return;
                        }
                        if (data.messages && data.messages.length > 0) {
                            const noMsg = document.getElementById('noMessagesPlaceholder');
                            if (noMsg) noMsg.remove();
                            const isAtBottom = chatBox ? (chatBox.scrollHeight - chatBox.scrollTop - chatBox.clientHeight < 80) : true;

                            data.messages.forEach(m => {
                                if (m.id > lastMessageId) lastMessageId = m.id;
                                if (document.querySelector(`[data-message-id="${m.id}"]`)) return;

                                const isMe = (m.sender_id === currentUserId);
                                const lastMsgEl = chatBox.lastElementChild;
                                const prevSender = lastMsgEl ? parseInt(lastMsgEl.getAttribute('data-sender-id') || '0', 10) : 0;
                                const sameSender = (prevSender === m.sender_id);
                                const timeStr = (window.formatLocalTime && m.created_at)
                                    ? window.formatLocalTime(m.created_at)
                                    : (m.created_at ? m.created_at.substring(11, 16) : '');
                                const seenHtml = isMe ? `<span class="seen-status">${m.is_read ? '· Seen' : '· Sent'}</span>` : '';
                                const senderLabel = (!isMe && !sameSender) ? `<div class="small fw-semibold text-muted mb-1">${escapeHtml(m.sender_username)}</div>` : '';

                                const msgDiv = document.createElement('div');
                                msgDiv.className = `${sameSender ? 'mt-1' : 'mt-3'} d-flex flex-column ${isMe ? 'align-items-end' : 'align-items-start'}`;
                                msgDiv.setAttribute('data-message-id', m.id);
                                msgDiv.setAttribute('data-sender-id', m.sender_id);
                                msgDiv.innerHTML = `
                                    ${senderLabel}
                                    <div class="px-3 py-2 ${isMe ? 'chat-bubble-sent' : 'chat-bubble-received'}">${escapeHtml(m.content)}</div>
                                    <div class="d-flex align-items-center gap-1 text-muted mt-1 small">
                                        <time class="local-time" datetime="${m.created_at}Z" title="${m.created_at} UTC">${timeStr}</time>
                                        ${seenHtml}
                                    </div>
                                `;
                                chatBox.appendChild(msgDiv);
                            });
                            if (isAtBottom) scrollToBottom();
                        }
                        if (data.last_read_id) {
                            document.querySelectorAll('#chatMessages .seen-status').forEach(el => {
                                el.textContent = '· Seen';
                            });
                        }
                    }
                }
            } catch (err) {
                console.warn('Chat poll error:', err);
            } finally {
                isPolling = false;
            }
        }

        let chatInterval = setInterval(pollChatMessages, 3000);
        document.addEventListener('visibilitychange', () => {
            clearInterval(chatInterval);
            if (!document.hidden) {
                pollChatMessages();
                chatInterval = setInterval(pollChatMessages, 3000);
            } else {
                chatInterval = setInterval(pollChatMessages, 15000);
            }
        });

        if (chatForm) {
            chatForm.addEventListener('submit', async (e) => {
                e.preventDefault();
                const text = chatInput.value.trim();
                if (!text) return;
                lastSentText = text;
                chatSendBtn.disabled = true;
                if (chatSendError) chatSendError.classList.add('d-none');
                const idempotencyKey = 'msg_' + Date.now() + '_' + Math.random().toString(36).substring(2, 9);

                try {
                    const res = await fetch(`/post/${postId}/messages`, {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                            'X-CSRFToken': csrfToken,
                            'X-Requested-With': 'XMLHttpRequest'
                        },
                        body: JSON.stringify({ content: text, idempotency_key: idempotencyKey, csrf_token: csrfToken })
                    });
                    if (res.ok) {
                        const data = await res.json();
                        chatInput.value = '';
                        if (data.id && data.id > lastMessageId) lastMessageId = data.id;
                        pollChatMessages();
                    } else if (chatSendError) {
                        chatSendError.classList.remove('d-none');
                    }
                } catch (err) {
                    if (chatSendError) chatSendError.classList.remove('d-none');
                } finally {
                    chatSendBtn.disabled = !chatInput.value.trim();
                }
            });

            chatInput.addEventListener('input', () => {
                chatSendBtn.disabled = !chatInput.value.trim();
            });
            chatInput.addEventListener('keydown', (e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    if (chatInput.value.trim() && !chatSendBtn.disabled) {
                        chatForm.dispatchEvent(new Event('submit', { cancelable: true }));
                    }
                }
            });
        }

        if (chatRetryBtn) {
            chatRetryBtn.addEventListener('click', () => {
                if (chatInput && lastSentText) {
                    chatInput.value = lastSentText;
                    if (chatForm) chatForm.dispatchEvent(new Event('submit'));
                }
            });
        }
    }

    if (cfg.postLat !== null && cfg.postLat !== undefined && cfg.postLng !== null && cfg.postLng !== undefined) {
        const mapEl = document.getElementById('postMap');
        if (!mapEl || typeof L === 'undefined') return;
        const pMap = L.map('postMap', { zoomControl: true, scrollWheelZoom: false }).setView([cfg.postLat, cfg.postLng], 14);
        const pTiles = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
            maxZoom: 18,
            attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        });
        pTiles.on('tileerror', () => {
            const errEl = document.getElementById('postMapError');
            if (errEl) errEl.classList.remove('d-none');
        });
        pTiles.addTo(pMap);

        const css = getComputedStyle(document.documentElement);
        L.circle([cfg.postLat, cfg.postLng], {
            color: css.getPropertyValue('--redwood-700').trim() || '#7A3F30',
            fillColor: css.getPropertyValue('--fawn').trim() || '#DFA477',
            fillOpacity: 0.25,
            radius: 150
        }).addTo(pMap);

        L.marker([cfg.postLat, cfg.postLng]).addTo(pMap)
            .bindPopup(`<strong>${escapeHtml(cfg.postTitle || '')}</strong><br><small class="text-muted">Approx. location in ${escapeHtml(cfg.postNeighborhood || '')}</small>`)
            .openPopup();
    }
});
