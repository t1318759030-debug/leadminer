// Chart.js 加载检测
const chartJsAvailable = typeof Chart !== 'undefined';
// Chart.js instances
let trendChartInstance = null;
let industryChartInstance = null;

async function loadSearchTrend() {
    try {
        const resp = await csrfFetch('/api/dashboard/charts/search-trend');
        const d = await resp.json();
        const el = document.getElementById('trendChart');
        if (!el) return;

        if (!d.data || !d.data.length) {
            el.parentElement.innerHTML = '<div style="text-align:center;padding:48px;color:var(--c-text-muted)"><i class="bi bi-graph-up" style="font-size:2rem;opacity:0.3;display:block;margin-bottom:12px"></i><div style="font-size:0.88rem;color:var(--c-text-secondary);font-weight:500">暂无搜索趋势数据</div><div style="font-size:0.78rem;margin-top:4px">开始搜索后这里会显示趋势图</div></div>';
            return;
        }

        if (!chartJsAvailable) {
            renderTrendFallback(el, d);
            return;
        }

        if (trendChartInstance) trendChartInstance.destroy();

        const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
        const gridColor = isDark ? 'rgba(255,255,255,0.06)' : '#f0f2f5';
        const textColor = isDark ? '#8b949e' : '#5c6370';

        trendChartInstance = new Chart(el.getContext('2d'), {
            type: 'line',
            data: {
                labels: d.labels,
                datasets: [{
                    label: '搜索次数',
                    data: d.data,
                    borderColor: '#f59e0b',
                    backgroundColor: 'rgba(245,158,11,0.1)',
                    fill: true,
                    tension: 0.4,
                    pointRadius: 2,
                    pointHoverRadius: 5,
                    borderWidth: 2,
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: {
                    y: { beginAtZero: true, grid: { color: gridColor }, ticks: { color: textColor } },
                    x: { grid: { display: false }, ticks: { color: textColor, maxTicksLimit: 8 } }
                }
            }
        });
    } catch (e) {
        console.error('加载搜索趋势失败:', e);
        const el = document.getElementById('trendChart');
        if (el) el.parentElement.innerHTML = '<div style="text-align:center;padding:32px;color:var(--c-text-muted)"><i class="bi bi-exclamation-circle" style="font-size:1.4rem;opacity:0.4;display:block;margin-bottom:8px"></i><div style="font-size:0.82rem">趋势图加载失败</div></div>';
    }
}

/* 搜索趋势降级：文字统计替代图表 */
function renderTrendFallback(el, d) {
    const maxVal = Math.max(...d.data);
    el.parentElement.innerHTML = `
        <div style="padding:16px 0">
            <div style="display:flex;justify-content:space-between;margin-bottom:12px">
                <span style="font-size:0.82rem;font-weight:600;color:var(--c-text)">搜索趋势（文字模式）</span>
                <span style="font-size:0.72rem;color:var(--c-text-muted)">图表库加载失败，显示文字统计</span>
            </div>
            ${d.labels.slice(-7).map((label, i) => {
                const idx = d.labels.length - 7 + i;
                const val = d.data[idx] || 0;
                const pct = maxVal > 0 ? (val / maxVal) * 100 : 0;
                return `<div class="bar-row"><span class="bar-label">${label}</span><div class="bar-track"><div class="bar-fill" style="width:${pct}%;background:#f59e0b"></div></div><span class="bar-value">${val}</span></div>`;
            }).join('')}
        </div>`;
}

async function loadIndustryDist() {
    try {
        const resp = await csrfFetch('/api/dashboard/charts/industry-dist');
        const d = await resp.json();
        const el = document.getElementById('industryChart');
        if (!el) return;

        if (!d.data || !d.data.length || (d.data.length === 1 && d.data[0] === 1 && d.labels[0] === '暂无数据')) {
            el.parentElement.innerHTML = '<div style="text-align:center;padding:48px;color:var(--c-text-muted)"><i class="bi bi-pie-chart" style="font-size:2rem;opacity:0.3;display:block;margin-bottom:12px"></i><div style="font-size:0.88rem;color:var(--c-text-secondary);font-weight:500">暂无行业分布数据</div><div style="font-size:0.78rem;margin-top:4px">搜索更多企业后会显示行业分布</div></div>';
            return;
        }

        if (!chartJsAvailable) {
            renderIndustryFallback(el, d);
            return;
        }

        if (industryChartInstance) industryChartInstance.destroy();

        const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
        const textColor = isDark ? '#8b949e' : '#5c6370';

        industryChartInstance = new Chart(el.getContext('2d'), {
            type: 'doughnut',
            data: {
                labels: d.labels,
                datasets: [{
                    data: d.data,
                    backgroundColor: ['#f59e0b', '#5b5fc7', '#3fb950', '#58a6ff', '#f85149', '#8b5cf6', '#ec4899', '#14b8a6', '#f97316', '#6366f1'],
                    borderWidth: 0,
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { position: 'right', labels: { color: textColor, padding: 8, font: { size: 11 } } }
                },
                cutout: '55%',
            }
        });
    } catch (e) {
        console.error('加载行业分布失败:', e);
        const el = document.getElementById('industryChart');
        if (el) el.parentElement.innerHTML = '<div style="text-align:center;padding:32px;color:var(--c-text-muted)"><i class="bi bi-exclamation-circle" style="font-size:1.4rem;opacity:0.4;display:block;margin-bottom:8px"></i><div style="font-size:0.82rem">行业分布图加载失败</div></div>';
    }
}

/* 行业分布降级：文字列表替代图表 */
function renderIndustryFallback(el, d) {
    const colors = ['#f59e0b', '#5b5fc7', '#3fb950', '#58a6ff', '#f85149', '#8b5cf6', '#ec4899', '#14b8a6', '#f97316', '#6366f1'];
    const total = d.data.reduce((a, b) => a + b, 0);
    el.parentElement.innerHTML = `
        <div style="padding:16px 0">
            <div style="font-size:0.72rem;color:var(--c-text-muted);margin-bottom:12px">图表库加载失败，显示文字统计</div>
            ${d.labels.map((label, i) => {
                const val = d.data[i] || 0;
                const pct = total > 0 ? ((val / total) * 100).toFixed(1) : 0;
                return `<div style="display:flex;align-items:center;gap:8px;margin-bottom:8px">
                    <span style="width:10px;height:10px;border-radius:2px;background:${colors[i % colors.length]};flex-shrink:0"></span>
                    <span style="font-size:0.82rem;color:var(--c-text);flex:1">${esc(label)}</span>
                    <span style="font-size:0.78rem;font-weight:600;color:var(--c-text)">${val}</span>
                    <span style="font-size:0.72rem;color:var(--c-text-muted)">${pct}%</span>
                </div>`;
            }).join('')}
        </div>`;
}

async function loadFunnel() {
    try {
        const resp = await csrfFetch('/api/dashboard/charts/funnel');
        const d = await resp.json();
        const el = document.getElementById('funnelChart');
        if (!el) return;

        const allZero = Object.values(d).every(v => !v || v === 0);
        if (allZero) {
            el.innerHTML = '<div style="text-align:center;padding:48px;color:var(--c-text-muted)"><i class="bi bi-funnel" style="font-size:2rem;opacity:0.3;display:block;margin-bottom:12px"></i><div style="font-size:0.88rem;color:var(--c-text-secondary);font-weight:500">暂无转化数据</div><div style="font-size:0.78rem;margin-top:4px">添加线索后会显示转化漏斗</div></div>';
            return;
        }

        const labels = {new:'新线索', contacted:'已联系', interested:'有意向', quoted:'已报价', won:'已成交', lost:'已丢失'};
        const colors = {new:'#6b7280', contacted:'#3b82f6', interested:'#8b5cf6', quoted:'#f59e0b', won:'#10b981', lost:'#ef4444'};

        const maxVal = Math.max(1, ...Object.values(d));
        el.innerHTML = Object.entries(labels).map(([k, label]) => {
            const count = d[k] || 0;
            const pct = (count / maxVal) * 100;
            return `<div class="bar-row">
                <span class="bar-label">${label}</span>
                <div class="bar-track"><div class="bar-fill" style="width:${pct}%;background:${colors[k]}"></div></div>
                <span class="bar-value">${count}</span>
            </div>`;
        }).join('');
    } catch (e) {
        console.error('加载漏斗失败:', e);
    }
}

async function loadDashboard() {
    try {
        const resp = await csrfFetch('/api/dashboard/stats');
        const d = await resp.json();
        if (!d.success) { showToast('加载看板失败', 'error'); return; }

        // Animate stat numbers
        animateNum('s-companies', d.companies);
        animateNum('s-contacts', d.contacts);
        animateNum('s-leads', d.leads);
        animateNum('s-searches', d.searches);

        // Stage distribution
        const stageEl = document.getElementById('stageChart');
        const stages = d.stage_distribution || {};
        const stageLabels = {new:'新线索', contacted:'已联系', interested:'有意向', quoted:'已报价', won:'已成交', lost:'已丢失'};
        const stageColors = {new:'#6b7280', contacted:'#3b82f6', interested:'#8b5cf6', quoted:'#f59e0b', won:'#10b981', lost:'#ef4444'};
        const maxCount = Math.max(1, ...Object.values(stages));

        const stageAllZero = Object.values(stages).every(v => !v || v === 0);
        if (stageAllZero) {
            stageEl.innerHTML = '<div style="text-align:center;padding:48px;color:var(--c-text-muted)"><i class="bi bi-kanban" style="font-size:2rem;opacity:0.3;display:block;margin-bottom:12px"></i><div style="font-size:0.88rem;color:var(--c-text-secondary);font-weight:500">暂无阶段分布数据</div><div style="font-size:0.78rem;margin-top:4px">添加线索后会显示阶段分布</div></div>';
        } else {
            stageEl.innerHTML = Object.entries(stageLabels).map(([k, label]) => {
            const count = stages[k] || 0;
            const pct = maxCount > 0 ? (count / maxCount) * 100 : 0;
            return `
                <div class="bar-row">
                    <span class="bar-label">${label}</span>
                    <div class="bar-track">
                        <div class="bar-fill" style="width:${pct}%;background:${stageColors[k]}"></div>
                    </div>
                    <span class="bar-value">${count}</span>
                </div>`;
        }).join('');
        }

        // Recent searches
        const searchEl = document.getElementById('recentSearches');
        if (d.recent_searches?.length) {
            searchEl.innerHTML = d.recent_searches.map(s => `
                <div style="display:flex;justify-content:space-between;align-items:center;padding:10px 0;border-bottom:1px solid var(--c-border-light)">
                    <div style="min-width:0;flex:1">
                        <div style="font-size:0.84rem;font-weight:600;color:var(--c-text);white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(Array.isArray(s.keywords) ? s.keywords.join(', ') : s.keywords)}</div>
                        <div style="font-size:0.7rem;color:var(--c-text-muted);margin-top:2px">${formatDate(s.searched_at)}</div>
                    </div>
                    <span class="tag tag-blue" style="flex-shrink:0;margin-left:8px">${s.result_count || 0} 条</span>
                </div>
            `).join('');
        } else {
            searchEl.innerHTML = `
                <div style="text-align:center;padding:32px;color:var(--c-text-muted)">
                    <i class="bi bi-clock-history" style="font-size:1.6rem;opacity:0.3;display:block;margin-bottom:8px"></i>
                    <div style="font-size:0.82rem">暂无搜索记录</div>
                </div>`;
        }

        // Recent companies
        const coEl = document.getElementById('recentCompanies');
        if (d.recent_companies?.length) {
            coEl.innerHTML = `<table class="tbl"><thead><tr>
                <th>企业名称</th><th>行业</th><th>地区</th><th>来源</th><th>收录时间</th>
            </tr></thead><tbody>
                ${d.recent_companies.map(c => `<tr>
                    <td style="font-weight:600">${esc(c.name)}</td>
                    <td>${esc(c.industry || '-')}</td>
                    <td>${esc(c.address || '-')}</td>
                    <td><span class="tag tag-gray">${esc(c.source_platform || '-')}</span></td>
                    <td style="color:var(--c-text-muted);font-size:0.78rem">${formatDate(c.created_at)}</td>
                </tr>`).join('')}
            </tbody></table>`;
        } else {
            coEl.innerHTML = `
                <div style="text-align:center;padding:48px;color:var(--c-text-muted)">
                    <i class="bi bi-building" style="font-size:2rem;opacity:0.3;display:block;margin-bottom:12px"></i>
                    <div style="font-size:0.88rem;color:var(--c-text-secondary);font-weight:500">暂无企业数据</div>
                    <div style="font-size:0.78rem;margin-top:4px"><a href="/" style="color:var(--c-primary);text-decoration:none">去搜索试试 &rarr;</a></div>
                </div>`;
        }
        // Load charts
        loadSearchTrend();
        loadIndustryDist();
        loadFunnel();
    } catch (e) {
        showToast('加载看板数据失败', 'error');
    }
}

function animateNum(id, target) {
    const el = document.getElementById(id);
    if (!el) return;
    const duration = 600;
    const startTime = performance.now();
    function update(now) {
        const elapsed = now - startTime;
        const progress = Math.min(elapsed / duration, 1);
        const eased = 1 - Math.pow(1 - progress, 3);
        el.textContent = Math.round(target * eased);
        if (progress < 1) requestAnimationFrame(update);
    }
    requestAnimationFrame(update);
}

/** @type {number|null} */
let autoRefreshTimer = null;

function startAutoRefresh() {
    if (autoRefreshTimer) clearInterval(autoRefreshTimer);
    autoRefreshTimer = setInterval(() => {
        loadDashboard();
    }, 5 * 60 * 1000);
}

document.addEventListener('visibilitychange', () => {
    if (document.hidden) {
        if (autoRefreshTimer) { clearInterval(autoRefreshTimer); autoRefreshTimer = null; }
    } else {
        startAutoRefresh();
    }
});

loadDashboard();
startAutoRefresh();
