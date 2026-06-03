let searchResults = [];
let currentCompanyId = null;
let currentPage = 1;
const pageSize = 20;
let filteredResults = [];

/* ============================================================
   搜索历史管理（localStorage，最多20条）
   ============================================================ */
const HISTORY_KEY = 'leadminer_search_history';
const MAX_HISTORY = 20;

function getSearchHistory() {
    try {
        return JSON.parse(localStorage.getItem(HISTORY_KEY)) || [];
    } catch { return []; }
}

function addSearchHistory(keyword) {
    if (!keyword.trim()) return;
    let history = getSearchHistory();
    history = history.filter(h => h !== keyword.trim());
    history.unshift(keyword.trim());
    if (history.length > MAX_HISTORY) history = history.slice(0, MAX_HISTORY);
    try { localStorage.setItem(HISTORY_KEY, JSON.stringify(history)); } catch {}
}

function showHistorySuggestions() {
    const input = document.getElementById('keywords');
    const dropdown = document.getElementById('historyDropdown');
    const val = input.value.trim().toLowerCase();
    let history = getSearchHistory();
    if (val) {
        history = history.filter(h => h.toLowerCase().includes(val));
    }
    if (!history.length) {
        dropdown.style.display = 'none';
        return;
    }
    const clearBtn = document.createElement('div');
    clearBtn.style.cssText = 'padding:8px 12px;font-size:0.72rem;color:var(--c-text-muted);font-weight:600;display:flex;justify-content:space-between;align-items:center';
    clearBtn.innerHTML = '<span>搜索历史</span>';
    const clearBtnInner = document.createElement('button');
    clearBtnInner.textContent = '清除';
    clearBtnInner.style.cssText = 'background:none;border:none;color:var(--c-danger);cursor:pointer;font-size:0.72rem;font-weight:500';
    clearBtnInner.addEventListener('click', (e) => clearSearchHistory(e));
    clearBtn.appendChild(clearBtnInner);
    dropdown.innerHTML = '';
    dropdown.appendChild(clearBtn);

    history.slice(0, 8).forEach(h => {
        const item = document.createElement('div');
        item.style.cssText = 'padding:8px 12px;cursor:pointer;font-size:0.84rem;color:var(--c-text);display:flex;align-items:center;gap:8px;transition:background 0.1s';
        item.addEventListener('mouseenter', () => item.style.background = 'var(--c-bg)');
        item.addEventListener('mouseleave', () => item.style.background = 'transparent');
        item.addEventListener('click', () => selectHistory(h));
        item.innerHTML = `<i class="bi bi-clock-history" style="color:var(--c-text-muted);font-size:0.78rem"></i><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(h)}</span>`;
        dropdown.appendChild(item);
    });
    dropdown.style.display = 'block';
}

function selectHistory(keyword) {
    document.getElementById('keywords').value = keyword;
    document.getElementById('historyDropdown').style.display = 'none';
    handleSearch(new Event('submit'));
}

function clearSearchHistory(e) {
    e.stopPropagation();
    try { localStorage.removeItem(HISTORY_KEY); } catch {}
    document.getElementById('historyDropdown').style.display = 'none';
}

/* 点击外部关闭历史下拉 */
document.addEventListener('click', (e) => {
    const dropdown = document.getElementById('historyDropdown');
    const input = document.getElementById('keywords');
    if (dropdown && !dropdown.contains(e.target) && e.target !== input) {
        dropdown.style.display = 'none';
    }
});

/* Ctrl+K 快捷键聚焦搜索框 */
document.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
        e.preventDefault();
        const input = document.getElementById('keywords');
        if (input) { input.focus(); input.select(); }
    }
});

async function handleSearch(e) {
    e.preventDefault();
    const kw = document.getElementById('keywords').value.trim();
    if (!kw) { showToast('请输入搜索关键词', 'error'); return; }

    const keywords = kw.split(/[\n,，]+/).map(s => s.trim()).filter(Boolean);
    const location = document.getElementById('location').value.trim() || null;
    const industry = document.getElementById('industry').value.trim() || null;
    const limit = +document.getElementById('limitSelect').value;
    const platforms = Array.from(document.querySelectorAll('input[name="platform"]:checked')).map(cb => cb.value);

    const btn = document.getElementById('searchBtn');
    const status = document.getElementById('searchStatus');
    const statsBar = document.getElementById('statsBar');

    btn.disabled = true;
    btn.innerHTML = '<span class="spin"></span> 搜索中...';
    status.style.display = 'block';
    document.getElementById('skeletonLoader').style.display = 'block';
    statsBar.style.display = 'none';

    try {
        const resp = await csrfFetch('/api/search/', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({keywords, location, industry, limit, platforms}),
        });

        if (!resp.ok) {
            const errData = await resp.json().catch(() => null);
            if (resp.status >= 500) throw {type: 'server', message: errData?.detail || '服务器内部错误，请稍后重试'};
            if (resp.status >= 400) throw {type: 'business', message: errData?.detail || errData?.message || '请求参数有误'};
            throw {type: 'server', message: `请求失败 (${resp.status})`};
        }

        const data = await resp.json();
        searchResults = data.data || [];
        filteredResults = [...searchResults];
        currentPage = 1;

        addSearchHistory(kw);

        const pns = [...new Set(searchResults.map(r => r.source_platform))];
        const pn = {search_engine:'搜索引擎',aiqicha:'爱企查',gsxt:'工商系统',wangshang114:'网上114',tianyancha:'天眼查',qichacha:'企查查',scrape_graph:'AI提取'};
        const withPhone = searchResults.filter(r => r.phone).length;

        document.getElementById('statTotal').textContent = `${data.total || searchResults.length} 家企业`;
        document.getElementById('statPlatforms').textContent = `来源: ${pns.map(p => pn[p]||p).join(' + ')}`;
        const phoneTag = document.getElementById('statPhones');
        if (withPhone > 0) {
            phoneTag.textContent = `${withPhone} 家有电话`;
            phoneTag.style.display = 'inline-flex';
        } else {
            phoneTag.style.display = 'none';
        }
        statsBar.style.display = 'block';
        status.style.display = 'none';
        document.getElementById('skeletonLoader').style.display = 'none';
        renderResults(searchResults);
        updatePagination();
        showToast(`搜索完成，找到 ${searchResults.length} 家企业`, 'success');
    } catch (err) {
        status.style.display = 'none';
        document.getElementById('skeletonLoader').style.display = 'none';
        if (err.type === 'server') showToast('服务器错误: ' + err.message, 'error');
        else if (err.type === 'business') showToast('请求错误: ' + err.message, 'error');
        else if (err instanceof TypeError) showToast('网络错误: 无法连接服务器，请检查网络', 'error');
        else showToast('搜索失败: ' + (err.message || '未知错误'), 'error');
    } finally {
        btn.disabled = false;
        btn.innerHTML = '<i class="bi bi-search"></i> 搜索';
    }
}

function renderResults(results) {
    filteredResults = results;
    const el = document.getElementById('results');
    if (!results.length) {
        el.innerHTML = '<div class="empty"><div class="empty-icon"><i class="bi bi-inbox"></i></div><p>未找到匹配企业</p><small>试试换个关键词或扩大搜索范围</small></div>';
        document.getElementById('pagination').style.display = 'none';
        return;
    }
    const start = (currentPage - 1) * pageSize;
    const pageResults = results.slice(start, start + pageSize);
    const pn = {search_engine:'搜索引擎',aiqicha:'爱企查',gsxt:'工商系统',wangshang114:'网上114',tianyancha:'天眼查',qichacha:'企查查',scrape_graph:'AI提取'};
    const pnTag = {search_engine:'tag-gray',aiqicha:'tag-blue',gsxt:'tag-green',wangshang114:'tag-orange',tianyancha:'tag-blue',qichacha:'tag-blue',scrape_graph:'tag-info'};
    const sc = {'存续':'tag-green','在业':'tag-green','正常':'tag-green','注销':'tag-red','吊销':'tag-red'};

    const verifiedIcons = {
        aiqicha: '<i class="bi bi-patch-check-fill" style="color:var(--c-primary);font-size:0.72rem" title="爱企查验证"></i>',
        gsxt: '<i class="bi bi-patch-check-fill" style="color:var(--c-success);font-size:0.72rem" title="工商系统验证"></i>',
        tianyancha: '<i class="bi bi-patch-check-fill" style="color:var(--c-info);font-size:0.72rem" title="天眼查验证"></i>',
        qichacha: '<i class="bi bi-patch-check-fill" style="color:var(--c-info);font-size:0.72rem" title="企查查验证"></i>',
    };

    el.innerHTML = pageResults.map((c) => `
        <div class="co-card" data-id="${esc(c.id || '')}">
            <div class="co-card-header">
                <div class="co-name">${esc(c.name)} ${verifiedIcons[c.source_platform] || ''}</div>
                <span class="tag ${pnTag[c.source_platform]||'tag-gray'}">${esc(pn[c.source_platform]||c.source_platform)}</span>
            </div>
            <div class="co-meta">
                ${c.industry ? `<span class="co-meta-item"><i class="bi bi-briefcase"></i>${esc(c.industry)}</span>` : ''}
                ${c.address ? `<span class="co-meta-item"><i class="bi bi-geo-alt"></i>${esc(c.address)}</span>` : ''}
                ${c.legal_person ? `<span class="co-meta-item"><i class="bi bi-person"></i>${esc(c.legal_person)}</span>` : ''}
                ${c.registered_capital ? `<span class="co-meta-item"><i class="bi bi-cash-coin"></i>${esc(c.registered_capital)}</span>` : ''}
                ${c.phone ? `<span class="co-meta-item" style="color:var(--c-success);font-weight:600"><i class="bi bi-telephone-fill" style="color:var(--c-success)"></i>${esc(c.phone)}</span>` : ''}
                ${c.email ? `<span class="co-meta-item"><i class="bi bi-envelope"></i>${esc(c.email)}</span>` : ''}
                ${c.status ? `<span class="tag ${sc[c.status]||'tag-gray'}">${esc(c.status)}</span>` : ''}
            </div>
            ${c.description ? `<div class="co-desc">${esc(c.description)}</div>` : ''}
        </div>
    `).join('');

    el.onclick = (e) => {
        const card = e.target.closest('.co-card');
        if (card) showDetail(card.dataset.id);
    };
}

function sortResults(by) {
    if (!searchResults.length) return;
    if (by === 'name') {
        searchResults.sort((a, b) => (a.name || '').localeCompare(b.name || ''));
    } else if (by === 'hasPhone') {
        searchResults.sort((a, b) => (b.phone ? 1 : 0) - (a.phone ? 1 : 0));
    }
    currentPage = 1;
    renderResults(searchResults);
    updatePagination();
}

function goToPage(page) {
    const totalPages = Math.ceil(filteredResults.length / pageSize);
    if (page < 1 || page > totalPages) return;
    currentPage = page;
    renderResults(filteredResults);
    updatePagination();
    document.getElementById('results').scrollIntoView({behavior: 'smooth', block: 'start'});
}

function updatePagination() {
    const total = filteredResults.length;
    const totalPages = Math.ceil(total / pageSize);
    const pagination = document.getElementById('pagination');
    if (total <= pageSize) {
        pagination.style.display = 'none';
        return;
    }
    pagination.style.display = 'block';
    document.getElementById('pageInfo').textContent = `第 ${currentPage} / ${totalPages} 页（共 ${total} 条）`;
    document.getElementById('prevPageBtn').disabled = currentPage <= 1;
    document.getElementById('nextPageBtn').disabled = currentPage >= totalPages;
}

function showDetail(id) {
    const c = searchResults.find(r => r.id === id);
    if (!c) return;
    currentCompanyId = c.id || null;
    document.getElementById('modalTitle').textContent = c.name;

    const info = [
        ['统一信用代码', c.unified_credit_code],
        ['法定代表人', c.legal_person],
        ['注册资本', c.registered_capital],
        ['经营状态', c.status],
        ['成立日期', c.establishment_date],
        ['所属行业', c.industry],
    ].filter(r => r[1]);

    const contact = [
        ['电话', c.phone],
        ['邮箱', c.email],
        ['地址', c.address],
        ['官网', c.website ? `<a href="${safeUrl(c.website)}" target="_blank" rel="noopener" style="color:var(--c-primary);text-decoration:none">${esc(c.website)}</a>` : null],
    ].filter(r => r[1]);

    let html = '<div class="info-grid">';

    if (info.length) {
        html += '<div><div class="info-section-title"><i class="bi bi-building"></i> 工商信息</div>';
        info.forEach(([k, v]) => {
            html += `<div class="info-row"><span class="info-label">${k}</span><span class="info-value">${esc(v)}</span></div>`;
        });
        html += '</div>';
    }

    if (contact.length) {
        html += '<div><div class="info-section-title"><i class="bi bi-telephone"></i> 联系方式</div>';
        contact.forEach(([k, v]) => {
            html += `<div class="info-row"><span class="info-label">${k}</span><span class="info-value">${v}</span></div>`;
        });
        html += '</div>';
    }

    html += '</div>';

    if (c.description) {
        html += `<div style="margin-top:4px"><div class="info-section-title"><i class="bi bi-card-text"></i> 企业简介</div><p style="font-size:0.84rem;color:var(--c-text-secondary);line-height:1.7">${esc(c.description)}</p></div>`;
    }

    if (c.source_url) {
        html += `<div style="margin-top:12px;padding-top:12px;border-top:1px solid var(--c-border-light)"><span style="font-size:0.72rem;color:var(--c-text-muted)">来源: </span><a href="${safeUrl(c.source_url)}" target="_blank" rel="noopener" style="font-size:0.72rem;color:var(--c-primary);text-decoration:none">${esc(c.source_url).substring(0, 60)}...</a></div>`;
    }

    document.getElementById('modalBody').innerHTML = html;
    document.getElementById('detailModal').classList.add('show');
}

function closeModal() {
    document.getElementById('detailModal').classList.remove('show');
}

async function addToLeads() {
    if (!currentCompanyId) {
        showToast('请先搜索企业，搜索结果会自动保存到数据库', 'error');
        return;
    }
    try {
        const r = await csrfFetch(`/api/leads/${currentCompanyId}`, {method: 'POST'});
        const d = await r.json();
        if (r.ok && d.success) { showToast('已加入线索管理！可在线索管理页面查看', 'success'); closeModal(); }
        else if (d.message && d.message.includes('已在线索管理')) { showToast('该企业已在线索管理中', 'info'); }
        else showToast(d.message || '操作失败', 'error');
    } catch (e) {
        if (e instanceof TypeError) showToast('网络错误: 无法连接服务器', 'error');
        else showToast('操作失败: ' + e.message, 'error');
    }
}

function copyCompanyInfo() {
    const c = searchResults.find(r => r.id === currentCompanyId);
    if (!c) return;
    const lines = [
        `企业名称: ${c.name}`,
        c.unified_credit_code ? `信用代码: ${c.unified_credit_code}` : '',
        c.legal_person ? `法定代表人: ${c.legal_person}` : '',
        c.phone ? `电话: ${c.phone}` : '',
        c.email ? `邮箱: ${c.email}` : '',
        c.address ? `地址: ${c.address}` : '',
    ].filter(Boolean);
    navigator.clipboard.writeText(lines.join('\n')).then(() => showToast('已复制到剪贴板', 'success')).catch(() => copyText(lines.join('\n')));
}

function exportResults() {
    if (!searchResults.length) { showToast('没有可导出的搜索结果', 'error'); return; }
    // CSV export on client side
    const headers = ['企业名称','信用代码','行业','法定代表人','注册资本','电话','邮箱','地址','状态','来源'];
    const rows = searchResults.map(c => [
        c.name, c.unified_credit_code||'', c.industry||'', c.legal_person||'',
        c.registered_capital||'', c.phone||'', c.email||'', c.address||'',
        c.status||'', c.source_platform||''
    ]);
    const bom = '﻿';
    const csv = bom + [headers, ...rows].map(r => r.map(v => `"${(v||'').replace(/"/g,'""')}"`).join(',')).join('\n');
    const blob = new Blob([csv], {type:'text/csv;charset=utf-8'});
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = `搜索结果_${new Date().toISOString().slice(0,10)}.csv`;
    a.click(); URL.revokeObjectURL(url);
    showToast('已导出 CSV 文件', 'success');
}

document.getElementById('detailModal').addEventListener('click', function(e) {
    if (e.target === this) closeModal();
});

function toggleAdvanced() {
    const panel = document.getElementById('advancedOptions');
    const icon = document.getElementById('advToggleIcon');
    const text = document.getElementById('advToggleText');
    if (panel.style.display === 'none') {
        panel.style.display = 'block';
        icon.className = 'bi bi-chevron-up';
        text.textContent = '收起高级选项';
    } else {
        panel.style.display = 'none';
        icon.className = 'bi bi-chevron-down';
        text.textContent = '高级选项';
    }
}

function toggleFilterBar() {
    const bar = document.getElementById('filterBar');
    bar.style.display = bar.style.display === 'none' ? 'block' : 'none';
}

function clearFilters() {
    document.getElementById('filterHasPhone').checked = false;
    document.getElementById('filterHasEmail').checked = false;
    document.getElementById('filterActive').checked = false;
    document.getElementById('filterCount').textContent = '';
    renderResults(searchResults);
}

function applyFilters() {
    if (!searchResults.length) return;
    let filtered = [...searchResults];

    if (document.getElementById('filterHasPhone').checked) {
        filtered = filtered.filter(r => r.phone);
    }
    if (document.getElementById('filterHasEmail').checked) {
        filtered = filtered.filter(r => r.email);
    }
    if (document.getElementById('filterActive').checked) {
        filtered = filtered.filter(r => r.status === '存续' || r.status === '在业');
    }

    document.getElementById('filterCount').textContent = filtered.length !== searchResults.length ? '（筛选 ' + filtered.length + '/' + searchResults.length + '）' : '';
    renderResults(filtered);
}

function safeUrl(url) {
    if (!url) return '';
    const u = url.trim().toLowerCase();
    if (u.startsWith('http://') || u.startsWith('https://')) return url;
    return '';
}

function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(() => showToast('已复制到剪贴板', 'success'));
    } else {
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.style.position = 'fixed';
        ta.style.left = '-9999px';
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        document.body.removeChild(ta);
        showToast('已复制到剪贴板', 'success');
    }
}
