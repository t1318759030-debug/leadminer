# Sprint C：前端体验重构 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。

**目标：** 视觉风格升级为 Bento + 深蓝金配色，数据看板添加图表，搜索页重构，响应式适配，暗色模式。

**架构：** 保持 Jinja2 模板 + 原生 CSS/JS，引入 Chart.js CDN 做图表，CSS 变量支持暗色模式切换。

**技术栈：** HTML/CSS/JS, Chart.js CDN, Jinja2

---

## 文件结构

| 操作 | 文件 | 说明 |
|------|------|------|
| 修改 | `app/templates/base.html` | 添加暗色模式 CSS 变量 + 主题切换按钮 |
| 修改 | `app/templates/dashboard.html` | 添加 Chart.js 图表（折线图/饼图/漏斗） |
| 修改 | `app/templates/search.html` | 渐进式表单 + 卡片视图 + 筛选侧边栏 |
| 修改 | `app/routers/dashboard.py` | 新增图表数据 API |
| 创建 | `app/static/css/dark-mode.css` | 暗色模式专用 CSS（可选，也可用 CSS 变量内联） |

---

## 任务 C1：暗色模式

### 任务 C1.1：CSS 变量暗色模式

- [ ] **步骤 1：在 base.html 中添加暗色模式变量**

在现有的 `:root { ... }` 之后添加：

```css
/* Dark mode — 深蓝主色 + 金色点缀 */
@media (prefers-color-scheme: dark) {
    :root:not([data-theme="light"]) {
        --c-bg: #0d1117;
        --c-surface: #161b22;
        --c-surface-elevated: #1c2333;
        --c-sidebar: #010409;
        --c-sidebar-hover: #161b22;
        --c-sidebar-active: #1c2333;
        --c-border: #30363d;
        --c-border-light: #21262d;
        --c-divider: #21262d;

        --c-text: #e6edf3;
        --c-text-secondary: #8b949e;
        --c-text-muted: #6e7681;
        --c-text-inverse: #0d1117;
        --c-text-inverse-muted: #8b949e;

        --c-primary: #f59e0b;
        --c-primary-hover: #d97706;
        --c-primary-light: rgba(245,158,11,0.12);
        --c-primary-ghost: rgba(245,158,11,0.08);
        --c-success: #3fb950;
        --c-success-light: rgba(63,185,80,0.12);
        --c-warning: #d29922;
        --c-warning-light: rgba(210,153,34,0.12);
        --c-danger: #f85149;
        --c-danger-light: rgba(248,81,73,0.12);
        --c-info: #58a6ff;
        --c-info-light: rgba(88,166,255,0.12);

        --shadow-xs: 0 1px 2px rgba(0,0,0,0.2);
        --shadow-sm: 0 1px 3px rgba(0,0,0,0.3);
        --shadow-md: 0 4px 12px rgba(0,0,0,0.4);
        --shadow-lg: 0 8px 24px rgba(0,0,0,0.5);
    }
}

/* Manual toggle support */
:root[data-theme="dark"] {
    --c-bg: #0d1117;
    --c-surface: #161b22;
    --c-surface-elevated: #1c2333;
    --c-sidebar: #010409;
    --c-sidebar-hover: #161b22;
    --c-sidebar-active: #1c2333;
    --c-border: #30363d;
    --c-border-light: #21262d;
    --c-divider: #21262d;
    --c-text: #e6edf3;
    --c-text-secondary: #8b949e;
    --c-text-muted: #6e7681;
    --c-text-inverse: #0d1117;
    --c-text-inverse-muted: #8b949e;
    --c-primary: #f59e0b;
    --c-primary-hover: #d97706;
    --c-primary-light: rgba(245,158,11,0.12);
    --c-primary-ghost: rgba(245,158,11,0.08);
    --c-success: #3fb950;
    --c-success-light: rgba(63,185,80,0.12);
    --c-warning: #d29922;
    --c-warning-light: rgba(210,153,34,0.12);
    --c-danger: #f85149;
    --c-danger-light: rgba(248,81,73,0.12);
    --c-info: #58a6ff;
    --c-info-light: rgba(88,166,255,0.12);
}
```

- [ ] **步骤 2：在 topbar 添加主题切换按钮**

在 `base.html` 的 `<div class="topbar-right">` 中添加：

```html
<button class="btn-icon" id="themeToggle" title="切换主题" aria-label="切换暗色模式">
    <i class="bi bi-moon-fill" id="themeIcon"></i>
</button>
```

- [ ] **步骤 3：添加切换 JS**

在 base.html 底部 `<script>` 中添加：

```javascript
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
```

---

## 任务 C2：数据看板图表

### 任务 C2.1：图表数据 API

- [ ] **步骤 1：在 dashboard.py 添加图表 API**

```python
# app/routers/dashboard.py 新增端点

@router.get("/charts/search-trend")
async def search_trend_chart():
    """最近 30 天搜索量趋势"""
    from datetime import datetime, timedelta
    db = SessionLocal()
    try:
        days = []
        counts = []
        for i in range(29, -1, -1):
            day = datetime.now() - timedelta(days=i)
            start = day.replace(hour=0, minute=0, second=0)
            end = day.replace(hour=23, minute=59, second=59)
            count = db.query(SearchHistory).filter(
                SearchHistory.searched_at >= start,
                SearchHistory.searched_at <= end,
            ).count()
            days.append(day.strftime("%m-%d"))
            counts.append(count)
        return {"labels": days, "data": counts}
    finally:
        db.close()


@router.get("/charts/industry-dist")
async def industry_distribution():
    """行业分布"""
    db = SessionLocal()
    try:
        # 按行业分组统计
        from sqlalchemy import func
        rows = db.query(Company.industry, func.count(Company.id)).filter(
            Company.industry.isnot(None)
        ).group_by(Company.industry).order_by(func.count(Company.id).desc()).limit(10).all()
        return {
            "labels": [r[0] for r in rows],
            "data": [r[1] for r in rows],
        }
    finally:
        db.close()


@router.get("/charts/funnel")
async def conversion_funnel():
    """转化漏斗"""
    db = SessionLocal()
    try:
        funnel = {}
        for stage in LEAD_STAGES:
            funnel[stage] = db.query(LeadStage).filter(LeadStage.stage == stage).count()
        return funnel
    finally:
        db.close()
```

### 任务 C2.2：前端图表

- [ ] **步骤 1：在 dashboard.html 引入 Chart.js**

在 `{% block extra_css %}` 后添加：

```html
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
```

- [ ] **步骤 2：替换简单条形图为 Chart.js 折线图 + 饼图 + 漏斗图**

在 dashboard.html 中添加图表容器并初始化：

```javascript
// 搜索趋势折线图
async function loadSearchTrend() {
    const resp = await fetch('/api/dashboard/charts/search-trend');
    const d = await resp.json();
    const ctx = document.getElementById('trendChart').getContext('2d');
    new Chart(ctx, {
        type: 'line',
        data: {
            labels: d.labels,
            datasets: [{
                label: '搜索次数',
                data: d.data,
                borderColor: '#5b5fc7',
                backgroundColor: 'rgba(91,95,199,0.1)',
                fill: true,
                tension: 0.4,
            }]
        },
        options: {
            responsive: true,
            plugins: { legend: { display: false } },
            scales: {
                y: { beginAtZero: true, grid: { color: '#f0f2f5' } },
                x: { grid: { display: false } }
            }
        }
    });
}

// 行业分布饼图
async function loadIndustryDist() {
    const resp = await fetch('/api/dashboard/charts/industry-dist');
    const d = await resp.json();
    const ctx = document.getElementById('industryChart').getContext('2d');
    new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels: d.labels,
            datasets: [{
                data: d.data,
                backgroundColor: ['#5b5fc7', '#f59e0b', '#1a9f62', '#2d8cf0', '#d1365b', '#8b5cf6', '#ec4899', '#14b8a6', '#f97316', '#6366f1'],
            }]
        },
        options: {
            responsive: true,
            plugins: { legend: { position: 'right' } }
        }
    });
}

// 转化漏斗
async function loadFunnel() {
    const resp = await fetch('/api/dashboard/charts/funnel');
    const d = await resp.json();
    const labels = {new:'新线索', contacted:'已联系', interested:'有意向', quoted:'已报价', won:'已成交', lost:'已丢失'};
    const colors = {new:'#6b7280', contacted:'#3b82f6', interested:'#8b5cf6', quoted:'#f59e0b', won:'#10b981', lost:'#ef4444'};

    const el = document.getElementById('funnelChart');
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
}
```

---

## 任务 C3：搜索页重构

### 任务 C3.1：渐进式搜索表单

- [ ] **步骤 1：重构 search.html**

关键改动：
1. 搜索表单分两层：基础（关键词+地区）+ 高级（行业+平台选择，点击展开）
2. 结果展示从纯表格改为卡片网格视图
3. 添加排序和分页控件

---

## 任务 C4：响应式适配

### 任务 C4.1：移动端响应式

- [ ] **步骤 1：在 base.html 添加移动端 CSS**

```css
/* Mobile sidebar toggle */
@media (max-width: 768px) {
    .sidebar {
        transform: translateX(-100%);
        transition: transform 0.3s var(--ease-out);
        width: 260px;
    }
    .sidebar.open { transform: translateX(0); }
    .main { margin-left: 0; }
    .mobile-menu-btn { display: inline-flex !important; }
    .stat-grid { grid-template-columns: repeat(2, 1fr); }
    .kanban-board { grid-template-columns: 1fr; }
    .co-card { padding: 12px 14px; }
    .form-row { flex-direction: column; gap: 8px; }
    .form-group { width: 100%; }
    /* Touch-friendly: min 44px click targets */
    .btn-p, .btn-ghost, .sb-link, .btn-icon {
        min-height: 44px;
    }
}
```

- [ ] **步骤 2：在 base.html 添加移动端菜单按钮**

```html
<button class="btn-icon mobile-menu-btn" id="mobileMenuBtn" style="display:none" aria-label="打开菜单">
    <i class="bi bi-list"></i>
</button>
```

```javascript
// Mobile menu
const mobileBtn = document.getElementById('mobileMenuBtn');
const sidebar = document.querySelector('.sidebar');
if (mobileBtn && sidebar) {
    mobileBtn.addEventListener('click', () => sidebar.classList.toggle('open'));
}
```

---

## Sprint C 最终验证

- [ ] **视觉检查清单**

打开 http://localhost:8000，逐项检查：
- [ ] 暗色模式切换正常，配色协调
- [ ] 数据看板有折线图/饼图/漏斗图
- [ ] 搜索页有渐进式表单和卡片视图
- [ ] 移动端 375px 下布局正常
- [ ] 所有按钮 hover 有过渡效果
- [ ] 不用 emoji 当图标（用 Bootstrap Icons）

- [ ] **Commit**

```bash
cd F:/xiaoshougognju
git add -A
git commit -m "feat(Sprint C): 前端体验重构 — 暗色模式、数据看板图表、搜索页重构、响应式适配"
```
