let currentLeadId = null;
let focusedCardIndex = -1;
let allCards = [];
let batchMode = false;
/** @type {Set<string>} */
let selectedLeads = new Set();
/** @type {Map<string, object>} */
const leadsById = new Map();
const stageOrder = ['new', 'contacted', 'interested', 'quoted', 'won', 'lost'];
const stageLabels = {new:'新线索', contacted:'已联系', interested:'有意向', quoted:'已报价', won:'已成交', lost:'已丢失'};

async function loadKanban() {
    try {
        const resp = await csrfFetch('/api/leads/kanban');
        const data = await resp.json();
        if (!data.success) { showToast('加载失败', 'error'); return; }

        for (const [stage, info] of Object.entries(data.data)) {
            const col = document.querySelector(`.kb-cards[data-stage="${stage}"]`);
            const count = document.getElementById(`count-${stage}`);
            if (!col) continue;

            if (info.leads.length) {
                col.innerHTML = '';
                info.leads.forEach(l => {
                    leadsById.set(String(l.id), l);
                    const scoreColor = l.score >= 70 ? 'var(--c-success)' : l.score >= 40 ? 'var(--c-warning)' : 'var(--c-text-muted)';
                    const checked = selectedLeads.has(String(l.id)) ? 'checked' : '';
                    const card = document.createElement('div');
                    card.className = `kb-card${selectedLeads.has(String(l.id)) ? ' selected' : ''}`;
                    card.draggable = !batchMode;
                    card.dataset.leadId = l.id;
                    card.tabIndex = 0;
                    card.innerHTML = `
                        ${batchMode ? `<div style="display:flex;align-items:center;gap:6px;margin-bottom:4px"><input type="checkbox" ${checked} style="cursor:pointer"><span class="kb-card-name" style="margin:0">${esc(l.company_name)}</span></div>` : `<div class="kb-card-name">${esc(l.company_name)}</div>`}
                        <div class="kb-card-meta">
                            ${l.phone ? `<i class="bi bi-telephone"></i><span>${esc(l.phone)}</span>` : '<span style="color:var(--c-text-muted)">暂无电话</span>'}
                            ${l.notes ? `<span style="margin-left:auto;max-width:60px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(l.notes)}">${esc(l.notes)}</span>` : ''}
                        </div>
                        <div class="kb-card-score">
                            <div class="kb-card-score-bar" style="width:${l.score||0}%;background:${scoreColor}"></div>
                        </div>`;
                    card.addEventListener('click', (e) => {
                        if (batchMode) toggleSelectLead(e, String(l.id));
                        else showLeadDetail(l);
                    });
                    card.addEventListener('keydown', (e) => handleCardKeydown(e, l));
                    if (batchMode) {
                        const cb = card.querySelector('input[type="checkbox"]');
                        if (cb) cb.addEventListener('click', (e) => { e.stopPropagation(); toggleSelectLead(e, String(l.id)); });
                    }
                    col.appendChild(card);
                });
            } else {
                col.innerHTML = `<div style="text-align:center;padding:32px 12px;color:var(--c-text-muted)">
                    <i class="bi bi-inbox" style="font-size:1.6rem;opacity:0.3;display:block;margin-bottom:8px"></i>
                    <div style="font-size:0.76rem">拖拽线索到此处</div>
                    <div style="font-size:0.68rem;margin-top:4px;opacity:0.7">或用键盘 1-6 移动</div>
                </div>`;
            }
            if (count) count.textContent = info.count;
        }

        document.querySelectorAll('.kb-card[draggable]').forEach(card => {
            card.addEventListener('dragstart', e => {
                e.dataTransfer.setData('text/plain', card.dataset.leadId);
                e.dataTransfer.effectAllowed = 'move';
                card.classList.add('dragging');
                document.querySelectorAll('.kb-col').forEach(c => c.style.transition = 'box-shadow 0.2s');
            });
            card.addEventListener('dragend', () => {
                card.classList.remove('dragging');
                document.querySelectorAll('.kb-col').forEach(c => c.style.boxShadow = '');
            });
        });

        updateBatchCount();
    } catch (e) {
        showToast('加载看板失败', 'error');
    }
}

// Drop zones
document.querySelectorAll('.kb-cards').forEach(col => {
    col.addEventListener('dragover', e => {
        e.preventDefault();
        e.dataTransfer.dropEffect = 'move';
        col.classList.add('drag-over');
        col.closest('.kb-col').style.boxShadow = '0 0 0 2px var(--c-primary), var(--shadow-md)';
    });
    col.addEventListener('dragleave', e => {
        if (!col.contains(e.relatedTarget)) {
            col.classList.remove('drag-over');
            col.closest('.kb-col').style.boxShadow = '';
        }
    });
    col.addEventListener('drop', async e => {
        e.preventDefault();
        col.classList.remove('drag-over');
        col.closest('.kb-col').style.boxShadow = '';
        const leadId = e.dataTransfer.getData('text/plain');
        const stage = col.dataset.stage;
        if (!leadId) return;
        try {
            await csrfFetch(`/api/leads/${leadId}`, {
                method: 'PUT',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({stage}),
            });
            showToast('已更新线索阶段', 'success');
            loadKanban();
        } catch (err) {
            showToast('更新失败', 'error');
        }
    });
});

function showLeadDetail(lead) {
    currentLeadId = lead.id;
    document.getElementById('detail-name').textContent = lead.company_name;
    document.getElementById('detail-phone').textContent = lead.phone || '暂无';
    document.getElementById('detail-email').textContent = lead.email || '暂无';
    const score = lead.score || 0;
    document.getElementById('detail-score').textContent = score;
    const scoreBar = document.getElementById('detail-score-bar');
    scoreBar.style.width = score + '%';
    scoreBar.style.background = score >= 70 ? 'var(--c-success)' : score >= 40 ? 'var(--c-warning)' : 'var(--c-text-muted)';
    document.getElementById('detail-notes').value = lead.notes || '';
    document.getElementById('detail-next-action').value = lead.next_action || '';
    document.getElementById('leadModal').classList.add('show');
}

function closeLeadModal() {
    document.getElementById('leadModal').classList.remove('show');
}

async function saveLead() {
    if (!currentLeadId) return;
    const stage = document.querySelector(`[data-lead-id="${currentLeadId}"]`)?.closest('.kb-cards')?.dataset.stage || 'new';
    try {
        await csrfFetch(`/api/leads/${currentLeadId}`, {
            method: 'PUT',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                stage,
                notes: document.getElementById('detail-notes').value,
                next_action: document.getElementById('detail-next-action').value,
            }),
        });
        showToast('已保存', 'success');
        closeLeadModal();
        loadKanban();
    } catch (e) { showToast('保存失败', 'error'); }
}

async function deleteLead() {
    showDeleteConfirm();
}

function showDeleteConfirm() {
    if (!currentLeadId) return;
    document.getElementById('deleteConfirmModal').classList.add('show');
}

function closeDeleteConfirm() {
    document.getElementById('deleteConfirmModal').classList.remove('show');
}

async function confirmDelete() {
    if (!currentLeadId) return;
    closeDeleteConfirm();
    try {
        await csrfFetch(`/api/leads/${currentLeadId}`, {method: 'DELETE'});
        showToast('已删除', 'success');
        closeLeadModal();
        loadKanban();
    } catch (e) { showToast('删除失败', 'error'); }
}

/* 键盘导航：卡片内键盘操作 */
function handleCardKeydown(e, lead) {
    if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        showLeadDetail(lead);
    }
    if (e.key >= '1' && e.key <= '6') {
        e.preventDefault();
        const targetStage = stageOrder[parseInt(e.key) - 1];
        if (targetStage) moveLeadToStage(lead.id, targetStage);
    }
}

/* 移动线索到指定阶段 */
async function moveLeadToStage(leadId, stage) {
    try {
        await csrfFetch(`/api/leads/${leadId}`, {
            method: 'PUT',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({stage}),
        });
        showToast(`已移动到「${stageLabels[stage] || stage}」`, 'success');
        loadKanban();
    } catch (err) {
        showToast('移动失败', 'error');
    }
}

/* 全局键盘导航：方向键选择卡片 */
document.addEventListener('keydown', (e) => {
    allCards = Array.from(document.querySelectorAll('.kb-card[tabindex]'));
    if (!allCards.length) return;
    if (document.querySelector('.modal-overlay.show')) return;

    if (e.key === 'ArrowDown' || e.key === 'ArrowRight') {
        e.preventDefault();
        focusedCardIndex = Math.min(focusedCardIndex + 1, allCards.length - 1);
        allCards[focusedCardIndex].focus();
    } else if (e.key === 'ArrowUp' || e.key === 'ArrowLeft') {
        e.preventDefault();
        focusedCardIndex = Math.max(focusedCardIndex - 1, 0);
        allCards[focusedCardIndex].focus();
    }
});

document.getElementById('leadModal').addEventListener('click', function(e) {
    if (e.target === this) closeLeadModal();
});

/**
 * @param {Event} e
 * @param {string} leadId
 */
function toggleSelectLead(e, leadId) {
    e.stopPropagation();
    if (selectedLeads.has(leadId)) {
        selectedLeads.delete(leadId);
    } else {
        selectedLeads.add(leadId);
    }
    loadKanban();
}

function toggleBatchMode() {
    batchMode = !batchMode;
    selectedLeads.clear();
    const actions = document.getElementById('batchActions');
    const btn = document.getElementById('batchModeBtn');
    if (batchMode) {
        actions.style.display = 'flex';
        btn.style.background = 'var(--c-primary-light)';
        btn.style.borderColor = 'var(--c-primary)';
        btn.style.color = 'var(--c-primary)';
    } else {
        actions.style.display = 'none';
        btn.style.background = '';
        btn.style.borderColor = '';
        btn.style.color = '';
    }
    loadKanban();
}

function updateBatchCount() {
    const el = document.getElementById('batchCount');
    if (el) el.textContent = selectedLeads.size ? `已选 ${selectedLeads.size} 条` : '';
}

async function batchMoveStage() {
    const targetStage = document.getElementById('batchTargetStage').value;
    if (!targetStage) { showToast('请选择目标阶段', 'error'); return; }
    if (!selectedLeads.size) { showToast('请先选择线索', 'error'); return; }

    const ids = Array.from(selectedLeads);
    let successCount = 0;
    for (const id of ids) {
        try {
            await csrfFetch(`/api/leads/${id}`, {
                method: 'PUT',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({stage: targetStage}),
            });
            successCount++;
        } catch {}
    }
    showToast(`已移动 ${successCount}/${ids.length} 条线索到「${stageLabels[targetStage]}」`, successCount === ids.length ? 'success' : 'info');
    selectedLeads.clear();
    loadKanban();
}

async function batchDelete() {
    if (!selectedLeads.size) { showToast('请先选择线索', 'error'); return; }
    const count = selectedLeads.size;
    if (!window.confirm(`确定删除 ${count} 条线索？此操作不可恢复。`)) return;

    const ids = Array.from(selectedLeads);
    let successCount = 0;
    for (const id of ids) {
        try {
            await csrfFetch(`/api/leads/${id}`, {method: 'DELETE'});
            successCount++;
        } catch {}
    }
    showToast(`已删除 ${successCount}/${ids.length} 条线索`, successCount === ids.length ? 'success' : 'info');
    selectedLeads.clear();
    loadKanban();
}

loadKanban();
