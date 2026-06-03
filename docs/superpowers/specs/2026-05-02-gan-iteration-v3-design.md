# GAN 对抗迭代规格 — B2B 销售客户搜索工具 v3.0

> 生成时间：2026-05-02 | 迭代顺序：B(架构) → A(搜索质量) → D(新功能) → C(前端体验)

---

## 当前状态基线

| 指标 | 值 |
|------|------|
| 测试 | 424 passed, 5 skipped, 0 failed (98.6%) |
| 代码量 | 6361 行 Python |
| 适配器 | 8 个（天眼查/企查查/爱企查/引擎/114/工商/ScrapeGraph/阿里巴巴） |
| 模块 | adapters(10) + services(2) + routers(5) + tools(5) + agents(2) + llm(3) + models(6) + tasks(2) |
| 前端 | Jinja2 模板（search/leads/dashboard）+ 原生 HTML/CSS/JS |
| 数据库 | SQLite + SQLAlchemy |

---

## Sprint B：代码架构重构

### B1. 大文件拆分

**问题**：tianyancha.py(422行)、qichacha.py(378行)、search_service.py(374行) 超过 300 行阈值，职责混杂。

**方案**：将每个大适配器的解析逻辑抽到独立的 parser 模块。

```
adapters/
├── tianyancha.py          # 只剩 search/get_detail 路由逻辑（~120 行）
├── qichacha.py            # 同上（~120 行）
├── parsers/
│   ├── tianyancha_parser.py   # _parse_web_card, _parse_api_item, _extract_from_text
│   ├── qichacha_parser.py
│   └── common_parser.py       # 通用提取：电话/邮箱/地址正则
```

**验收**：每个适配器主文件 ≤ 150 行，每个 parser 文件 ≤ 200 行，所有测试通过。

### B2. 重复代码消除

**问题**：tianyancha.py 和 qichacha.py 的 `_parse_web_card`、`_extract_from_text` 有 80%+ 相似度的重复代码（正则提取电话/邮箱/地址/法人/注册资本）。

**方案**：提取到 `adapters/parsers/common_parser.py`，两个 adapter 共用。

```python
# common_parser.py
def extract_phone(text: str) -> str: ...
def extract_email(text: str) -> str: ...
def extract_address(text: str) -> str: ...
def extract_legal_person(text: str) -> str: ...
def extract_company_name(text: str) -> list[str]: ...
```

**验收**：重复代码减少 80%+，测试覆盖 parser 的所有提取逻辑。

### B3. 错误处理统一化

**问题**：当前错误处理分散在各处，search_service.py 用 try/except 吞异常，router 层也有 try/except，格式不一致。

**方案**：引入统一的错误处理中间件。

```python
# app/exceptions.py
class PlatformError(Exception): ...
class ParseError(Exception): ...
class RateLimitError(Exception): ...

# 全局异常处理器（main.py）
@app.exception_handler(PlatformError)
@app.exception_handler(ParseError)
```

**验收**：所有 adapter 抛出自定义异常，router 层不再需要 try/except（由全局处理器接管）。

### B4. 适配器连接池

**问题**：每个 adapter 在 `__init__` 创建 httpx.AsyncClient，没有复用连接池。

**方案**：改为共享 httpx.AsyncClient 实例，adapter 关闭时不关闭客户端。

```python
# 在 registry 或 main.py 中创建共享 client
shared_client = httpx.AsyncClient(timeout=30.0, ...)
# adapter 接收共享 client
def __init__(self, client: httpx.AsyncClient):
    self.client = client
```

**验收**：启动日志显示共享连接池，adapter 关闭时只解引用不关连接。

---

## Sprint A：搜索质量提升

### A1. 提示词工程优化

**问题**：当前 5 个提示词模板（company_search、contact_extraction、company_verify、lead_scoring、industry_analysis）是基础版，缺少：
- 行业特定变体
- 多语言支持
- Few-shot 示例

**方案**：

1. **行业模板分组**：按行业创建专用提示词（科技/制造/金融/医疗/教育）
2. **Few-shot 注入**：每个模板附带 2-3 个高质量示例
3. **动态温度调整**：搜索类低温(0.1-0.3)，分析类中温(0.5-0.7)

```yaml
# prompts/company_search.yaml
temperature: 0.2
max_tokens: 2000
examples:
  - input: "上海软件开发公司"
    output: [{name: "上海XX软件科技有限公司", phone: "...", industry: "软件信息"}]
industry_overrides:
  medical: "关注医疗器械注册证号"
  finance: "关注金融牌照和监管备案"
```

**验收**：AI 提取准确率（手动抽样 50 条，正确率 ≥ 85%）。

### A2. 交叉验证增强

**问题**：当前 6 级验证逻辑在 services/verification.py(300行) 中，验证维度不够丰富。

**方案**：新增验证维度：

| 验证级别 | 当前 | 新增 |
|---------|------|------|
| L1 名称验证 | ✅ | - |
| L2 法人验证 | ✅ | - |
| L3 资本验证 | ✅ | - |
| L4 电话验证 | ✅ | + 号段归属地校验 |
| L5 邮箱验证 | ✅ | + SMTP 握手验证 |
| L6 地址验证 | ✅ | + 地图 API 地理编码验证 |
| L7 经营范围 | ❌ | ✅ AI 分析经营范围匹配度 |
| L8 官网验证 | ❌ | ✅ 网站 Whois + ICP 备案核对 |

**验收**：新增 L7/L8 验证，测试覆盖所有验证级别。

### A3. 搜索覆盖率优化

**问题**：当前 adapter 的搜索策略有限（直接关键词 + 地区拆分），覆盖率不足。

**方案**：

1. **同义词扩展**：输入"软件开发" → 自动扩展 ["软件技术", "信息技术", "网络科技", "互联网服务"]
2. **行业分类树**：按国标行业分类，搜索上级分类时自动包含子分类
3. **智能分页**：搜索结果少于目标值时自动增加搜索策略深度

**验收**：同样关键词下，搜索结果数量提升 30%+，且不显著增加搜索时间（< 30s）。

---

## Sprint D：新功能

### D1. 批量搜索

**方案**：支持上传 CSV/Excel 文件，包含多组关键词，批量执行搜索。

```
POST /api/search/batch
Content-Type: multipart/form-data
- file: CSV/Excel 文件
- columns: 关键词列名映射
- location_column: 地区列（可选）
- industry_column: 行业列（可选）

Response:
{ task_id: "...", total_batches: 50, estimated_time: "15min" }
```

- 复用现有异步任务队列（app/tasks/queue.py）
- 每批次并发数限制为 3（避免封 IP）
- 进度实时推送 via WebSocket 或轮询

**验收**：100 组关键词的批量搜索能在 30 分钟内完成，不丢失任何结果。

### D2. 线索跟进时间线

**方案**：为每个线索添加跟进记录（类似 CRM 的时间线功能）。

```
models/follow_up.py:
- FollowUp(company_id, type: "call"|"email"|"meeting"|"note", content, created_at)

POST /api/leads/{id}/follow-ups
GET  /api/leads/{id}/follow-ups
```

- 前端：在 leads 页面右侧添加跟进面板
- 支持快速笔记、下次跟进提醒

**验收**：能为线索添加/查看/删除跟进记录，前端时间线展示正常。

### D3. 定时监控

**方案**：激活当前被注释的 APScheduler 定时任务，并新增"企业状态变更监控"。

- 每天凌晨 2 点：验证未验证线索（原注释代码取消注释）
- 每周一次：检查已收录企业的工商状态变更（存续→注销等）
- 每月一次：更新联系人信息（电话/邮箱是否变更）

通过 `.env` 配置开关：
```
SCHEDULER_AUTO_VERIFY=true
SCHEDULER_STATUS_MONITOR=true
SCHEDULER_CONTACT_REFRESH=false
```

**验收**：定时任务可通过 .env 开关控制，日志记录执行情况。

---

## Sprint C：前端体验重构

### C1. 视觉方向

选择 **Bento 格子布局 + 滚动叙事** 风格，区别于默认模板感。

| 维度 | 决策 |
|------|------|
| 色彩 | 深蓝主色(#1a365d) + 金色点缀(#f59e0b) + 灰阶背景 |
| 字体 | Inter(英文) + 思源黑体(中文)，标题用 Playfair Display |
| 布局 | Bento 格子卡片 + 非对称网格打破单调 |
| 动效 | 数字滚动（已有）+ 卡片入场渐显 + hover 微抬升 |
| 图标 | Lucide SVG 图标（不用 emoji） |

### C2. 数据看板升级

**当前**：纯文字统计 + 简单条形图。

**升级后**：
1. **搜索趋势折线图** — 最近 30 天搜索量变化
2. **行业分布饼图** — 按行业分类的企业占比
3. **地区热力图** — 中国地图着色显示企业分布
4. **转化率漏斗** — 新线索→已联系→有意向→已成交
5. **Top 关键词云** — 最常用的搜索关键词

使用 **Chart.js CDN**（不引入重框架，轻量级）。

### C3. 搜索页面重构

**当前**：简单的表单 + 表格展示结果。

**升级后**：
1. **渐进式表单** — 基础搜索（关键词+地区）→ 高级选项（行业+平台选择）
2. **结果卡片视图** — 网格/列表切换，卡片展示企业关键信息
3. **筛选侧边栏** — 按行业/地区/状态/来源快速过滤
4. **分页 + 排序** — 按名称/注册资本/成立时间排序
5. **快速操作** — 一键验证、一键加入线索、一键导出

### C4. 响应式适配

**当前**：未做响应式。

**要求**：
- 375px（手机）：单列布局，搜索表单全屏
- 768px（平板）：两列网格
- 1024px+（桌面）：三列 Bento 布局
- 所有交互元素 touch-friendly（最小 44px 点击区域）

### C5. 暗色模式

- 通过 CSS 变量切换，`prefers-color-scheme: dark` 自动检测
- 所有颜色通过 CSS custom properties 定义
- 切换按钮在导航栏右上角

---

## GAN 评估标准

| 维度 | 权重 | 目标分 | 评估方式 |
|------|------|--------|---------|
| **架构质量** | 0.25 | 8/10 | 文件大小 ≤ 300 行、重复代码 < 10%、测试通过率 100% |
| **搜索质量** | 0.25 | 8/10 | AI 提取准确率 ≥ 85%、覆盖率提升 ≥ 30% |
| **功能完整** | 0.20 | 8/10 | 批量搜索/跟进/定时任务全部可用 |
| **前端体验** | 0.15 | 8/10 | 视觉设计检查清单、响应式测试、暗色模式 |
| **测试覆盖** | 0.15 | 8/10 | 新增功能测试覆盖 ≥ 80%、总测试数 ≥ 500 |

**通过阈值**：加权总分 ≥ 7.5

---

## 执行约束

- **保持向后兼容**：所有 API 接口不破坏性变更
- **测试先行**：每个 Sprint 先写测试再实现（TDD）
- **每次 Sprint 后运行验证**：pytest + 手动验证前端
- **Git commit 粒度**：每个小任务一个 commit
