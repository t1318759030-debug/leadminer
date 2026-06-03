/* ============================================================
   GLOBAL UTILITIES
   ============================================================ */

/**
 * @param {string} name
 * @returns {string|null}
 */
function getCookie(name) {
    const m = document.cookie.match(new RegExp('(^| )' + name + '=([^;]+)'));
    return m ? decodeURIComponent(m[2]) : null;
}

/**
 * @returns {string}
 */
function generateRequestId() {
    return 'req_' + Date.now().toString(36) + '_' + Math.random().toString(36).slice(2, 8);
}

/**
 * @param {string} url
 * @param {RequestInit} [options]
 * @returns {Promise<Response>}
 */
async function csrfFetch(url, options = {}) {
    const method = (options.method || 'GET').toUpperCase();
    const needsCsrf = ['POST', 'PUT', 'DELETE', 'PATCH'].includes(method);
    const headers = new Headers(options.headers || {});

    if (needsCsrf) {
        const token = getCookie('csrf_token');
        if (token) headers.set('X-CSRF-Token', token);
    }

    headers.set('X-Request-ID', generateRequestId());

    const opts = { ...options, headers };

    try {
        const resp = await fetch(url, opts);

        if (resp.status === 401) {
            showToast('登录已过期，请重新登录', 'error');
            return resp;
        }

        return resp;
    } catch (err) {
        if (method === 'GET' && !options._retried) {
            return csrfFetch(url, { ...options, _retried: true });
        }
        throw err;
    }
}

function esc(t) {
    if (!t) return '';
    const d = document.createElement('div');
    d.textContent = t;
    return d.innerHTML;
}

function showToast(message, type = 'info') {
    const container = document.getElementById('toastContainer');
    const icons = { success: 'bi-check-circle-fill', error: 'bi-exclamation-circle-fill', info: 'bi-info-circle-fill' };
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.innerHTML = `<i class="bi ${icons[type] || icons.info} toast-icon"></i><span>${esc(message)}</span>`;
    container.appendChild(toast);
    setTimeout(() => {
        toast.classList.add('removing');
        setTimeout(() => toast.remove(), 300);
    }, 3000);
}

function formatDate(d) {
    if (!d) return '-';
    const dt = new Date(d);
    if (isNaN(dt)) return d;
    const mm = String(dt.getMonth() + 1).padStart(2, '0');
    const dd = String(dt.getDate()).padStart(2, '0');
    const hh = String(dt.getHours()).padStart(2, '0');
    const mi = String(dt.getMinutes()).padStart(2, '0');
    return `${mm}-${dd} ${hh}:${mi}`;
}

/* ESC to close modals */
document.addEventListener('keydown', e => {
    if (e.key === 'Escape') {
        document.querySelectorAll('.modal-overlay.show').forEach(m => m.classList.remove('show'));
    }
});

/* Dark mode toggle */
(function() {
    const saved = localStorage.getItem('theme');
    if (saved === 'dark') {
        document.documentElement.setAttribute('data-theme', 'dark');
        const icon = document.getElementById('themeIcon');
        if (icon) icon.className = 'bi bi-sun-fill';
    }
    const btn = document.getElementById('themeToggle');
    if (btn) {
        btn.addEventListener('click', function() {
            const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
            document.documentElement.setAttribute('data-theme', isDark ? 'light' : 'dark');
            localStorage.setItem('theme', isDark ? 'light' : 'dark');
            const icon = document.getElementById('themeIcon');
            icon.className = isDark ? 'bi bi-moon-fill' : 'bi bi-sun-fill';
        });
    }
})();

/* Mobile menu */
(function() {
    const mobileBtn = document.getElementById('mobileMenuBtn');
    const sidebar = document.querySelector('.sidebar');
    const overlay = document.getElementById('sidebarOverlay');
    if (mobileBtn && sidebar) {
        mobileBtn.addEventListener('click', () => {
            const isOpen = sidebar.classList.toggle('open');
            if (overlay) overlay.classList.toggle('show', isOpen);
            mobileBtn.setAttribute('aria-expanded', isOpen);
        });
    }
    function closeSidebar() {
        if (sidebar) sidebar.classList.remove('open');
        if (overlay) overlay.classList.remove('show');
        if (mobileBtn) mobileBtn.setAttribute('aria-expanded', 'false');
    }
    if (overlay) {
        overlay.addEventListener('click', closeSidebar);
    }
    document.addEventListener('click', (e) => {
        if (sidebar.classList.contains('open') && !sidebar.contains(e.target) && !mobileBtn.contains(e.target)) {
            closeSidebar();
        }
    });
    /* 侧边栏链接点击后自动关闭（移动端） */
    sidebar.querySelectorAll('.sb-link').forEach(link => {
        link.addEventListener('click', () => {
            if (window.innerWidth <= 768) closeSidebar();
        });
    });
})();
