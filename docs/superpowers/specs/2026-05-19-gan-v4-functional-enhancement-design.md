# GAN 对抗迭代 v4.0 — 功能增强规格

> 生成时间：2026-05-19 | 迭代顺序：E(智能推荐) → F(触达转化) → G(自动化监控)

---

## 当前状态基线

| 指标 | 值 |
|------|------|
| 版本 | v2.0（v3.0 架构迭代已完成） |
| 适配器 | 8 个（天眼查/企查查/爱企查/引擎/114/工商/ScrapeGraph/阿里巴巴） |
| 工具 | 6 个（MultiSearch/Browser/TechStack/Subdomain/VectorMemory/CompanyGraph） |
| 智能体 | 3 个（Discoverer/Verifier/Scorer） |
| 提示词 | 14 个模板 + 5 个行业变体 |
| 验证 | 8 级（格式/工商/交叉/域名/号码/人工/经营范围/官网） |
| 模型 | Company/Contact/LeadStage/FollowUp/Verification/DataSource/SearchHistory |

---

## 功能缺口分析

| 当前能力 | 缺口 | 增强方向 |
|---------|------|---------|
| 搜索找到企业 | 不知道哪些最值得跟进 | 智能推荐引擎 |
| 8 个数据源适配器 | 没有竞品分析能力 | 竞争情报模块 |
| 14 个提示词模板 | 没有触达话术生成 | 触达模板生成 |
| 线索阶段管理 | 没有转化率分析 | 漏斗分析 |
| 跟进记录 | 没有智能提醒 | 跟进自动化 |
| 定时任务 | 没有实时监控 | 变更监控 + 通知 |

---

## Sprint E：智能推荐与分析引擎

### E1. AI 推荐引擎

**问题**：用户搜索到一批企业后，不知道哪些最值得优先跟进。

**方案**：基于已有高质量线索的画像特征，推荐相似企业。

```
services/recommendation.py:
- RecommendationService
  - recommend_similar(company_id, limit=10) -> list[CompanyResult]
  - recommend_by_profile(industry, location, capital_range, limit=10) -> list[CompanyResult]
  - get_lead_profile() -> dict  # 分析已有线索的共性特征

算法：
1. 从已成交(won)和有意向(interested)的线索中提取画像
2. 画像维度：行业、地区、注册资本范围、成立年限、经营范围关键词
3. 在数据库中匹配相似企业（排除已在线索中的）
4. LLM 辅助：分析经营范围相似度（语义匹配，非关键词匹配）

API:
POST /api/recommendation/similar/{company_id}
POST /api/recommendation/by-profile
GET  /api/recommendation/lead-profile
```

**验收**：给定一个高质量线索，推荐出 5-10 家相似企业，命中率 ≥ 60%（人工抽样）。

### E2. 竞争情报模块

**问题**：用户想了解目标企业的竞争格局，但当前没有竞品分析能力。

**方案**：基于企业信息，自动发现竞品和供应链关系。

```
services/competitive_intel.py:
- CompetitiveIntelService
  - analyze_competitors(company_id) -> CompetitorReport
  - find_supply_chain(company_id) -> SupplyChainReport
  - get_industry_landscape(industry, location) -> IndustryLandscape

数据来源：
1. 同行业同地区的企业（数据库内匹配）
2. 经营范围相似度分析（LLM 语义匹配）
3. 公司关系图谱（已有 CompanyGraph 工具）
4. 搜索引擎补充（搜索"XX行业竞争对手"）

模型：
models/competitive_report.py:
- CompetitorReport(id, company_id, competitors: JSON, analysis: Text, created_at)
- SupplyChainRelation(id, source_company_id, target_company_id, relation_type, confidence)

API:
POST /api/competitive/competitors/{company_id}
POST /api/competitive/supply-chain/{company_id}
GET  /api/competitive/landscape?industry=XX&location=XX
```

**验收**：给定一家企业，能识别出 3-5 家主要竞品，并给出竞争关系分析。

### E3. 行业洞察报告

**问题**：用户想快速了解一个行业的整体情况，但当前只能逐条搜索。

**方案**：自动聚合行业数据，生成结构化洞察报告。

```
services/industry_insight.py:
- IndustryInsightService
  - generate_report(industry, location) -> IndustryReport
  - get_hot_keywords(industry) -> list[str]
  - get_growth_trend(industry) -> dict

报告内容：
1. 行业概览（企业数量、平均注册资本、地域分布）
2. 头部企业 Top 10
3. 行业热词和趋势
4. 新注册企业增长趋势
5. 推荐进入策略

API:
POST /api/insight/report
GET  /api/insight/hot-keywords?industry=XX
GET  /api/insight/growth-trend?industry=XX
```

**验收**：输入"软件开发+上海"，30 秒内生成包含 5 个章节的行业洞察报告。

---

## Sprint F：触达与转化闭环

### F1. 触达话术生成器

**问题**：用户找到目标企业后，不知道怎么写邮件/打电话。

**方案**：AI 根据企业信息和销售阶段，生成个性化触达话术。

```
services/outreach_generator.py:
- OutreachGeneratorService
  - generate_email(company_id, product_desc, tone) -> EmailDraft
  - generate_call_script(company_id, product_desc) -> CallScript
  - generate_wechat_message(company_id, product_desc) -> WechatMessage
  - refine_draft(draft_id, feedback) -> RefinedDraft

提示词模板（新增）：
- outreach_email: 邮件触达模板
- outreach_call: 电话话术模板
- outreach_wechat: 微信消息模板
- outreach_followup: 跟进话术模板

模型：
models/outreach.py:
- OutreachDraft(id, company_id, type, content, product_desc, tone, created_at)

API:
POST /api/outreach/email
POST /api/outreach/call-script
POST /api/outreach/wechat
POST /api/outreach/refine
GET  /api/outreach/history/{company_id}
```

**验收**：给定企业和产品描述，生成 3 种触达话术，内容个性化（引用企业名称、行业、痛点）。

### F2. 跟进智能提醒

**问题**：跟进记录有 next_reminder 字段，但没有智能推荐跟进时机。

**方案**：基于线索阶段和历史跟进模式，推荐最佳跟进时机和内容。

```
services/follow_up_advisor.py:
- FollowUpAdvisorService
  - get_pending_reminders() -> list[Reminder]
  - suggest_next_action(company_id) -> ActionSuggestion
  - auto_schedule(company_id) -> datetime

逻辑：
1. 新线索 → 24h 内首次联系
2. 已联系无回复 → 3 天后再次跟进
3. 有意向 → 1 周内报价
4. 已报价 → 3 天后确认
5. 超过 30 天无跟进 → 标记为"需激活"

API:
GET  /api/follow-ups/reminders
GET  /api/follow-ups/suggest/{company_id}
POST /api/follow-ups/auto-schedule/{company_id}
```

**验收**：能自动识别需要跟进的线索，推荐跟进时机准确率 ≥ 80%。

### F3. 销售漏斗分析

**问题**：有线索阶段管理，但没有转化率统计和瓶颈分析。

**方案**：自动计算各阶段转化率，识别瓶颈，预测成交概率。

```
services/funnel_analytics.py:
- FunnelAnalyticsService
  - get_funnel_stats() -> FunnelStats
  - get_conversion_rates() -> dict
  - get_bottleneck_analysis() -> BottleneckReport
  - predict_close_probability(company_id) -> float

统计维度：
1. 各阶段数量和占比
2. 阶段间转化率（new→contacted→interested→quoted→won）
3. 平均停留时间
4. 瓶颈阶段识别（转化率最低的阶段）
5. 预测模型：基于企业特征预测成交概率

API:
GET  /api/analytics/funnel
GET  /api/analytics/conversion-rates
GET  /api/analytics/bottleneck
POST /api/analytics/predict/{company_id}
```

**验收**：漏斗数据准确，瓶颈识别合理，预测模型 AUC ≥ 0.7。

---

## Sprint G：自动化与监控增强

### G1. 企业变更监控

**问题**：已收录企业的工商信息可能变更（注销、法人变更等），但当前只有定时任务。

**方案**：主动监控企业变更，检测到变化时触发通知。

```
services/change_monitor.py:
- ChangeMonitorService
  - watch_company(company_id) -> WatchStatus
  - unwatch_company(company_id) -> None
  - check_changes(company_id) -> list[ChangeRecord]
  - get_watched_companies() -> list[Company]

模型：
models/change_monitor.py:
- CompanyWatch(id, company_id, watch_fields: JSON, last_snapshot: JSON, created_at)
- ChangeRecord(id, company_id, field_name, old_value, new_value, detected_at)

监控字段：
- 经营状态（存续→注销/吊销）
- 法定代表人
- 注册资本
- 注册地址
- 经营范围

API:
POST /api/monitor/watch/{company_id}
DELETE /api/monitor/watch/{company_id}
GET  /api/monitor/changes
GET  /api/monitor/watchlist
```

**验收**：监控中的企业发生变更时，能在 24h 内检测到并记录。

### G2. 智能搜索触发

**问题**：用户需要手动搜索，不能设置条件自动搜索。

**方案**：定义搜索规则，当条件满足时自动触发搜索。

```
services/search_trigger.py:
- SearchTriggerService
  - create_trigger(rule) -> Trigger
  - delete_trigger(trigger_id) -> None
  - evaluate_triggers() -> list[TriggerResult]
  - get_triggers() -> list[Trigger]

模型：
models/search_trigger.py:
- SearchTrigger(id, name, keywords: JSON, location, industry, conditions: JSON, is_active, last_run, created_at)

触发条件示例：
- 每周搜索新增的"软件开发+上海"企业
- 当某行业新注册企业 > 10 家时触发
- 当竞品企业发生变更时触发

API:
POST /api/triggers/
DELETE /api/triggers/{id}
GET  /api/triggers/
POST /api/triggers/{id}/run
```

**验收**：创建触发规则后，能按规则自动执行搜索并保存结果。

### G3. 通知推送系统

**问题**：没有统一的通知机制，用户不知道发生了什么。

**方案**：统一通知中心，支持多种推送渠道。

```
services/notification.py:
- NotificationService
  - notify(user_id, event_type, data) -> None
  - get_notifications(limit=20) -> list[Notification]
  - mark_read(notification_id) -> None
  - configure_channel(channel, config) -> None

通知类型：
- 企业变更通知
- 搜索完成通知
- 跟进提醒通知
- 竞品动态通知

推送渠道：
- 站内通知（默认）
- Webhook（可配置 URL）
- 邮件（可配置 SMTP）

模型：
models/notification.py:
- Notification(id, type, title, content, data: JSON, is_read, created_at)
- NotificationChannel(id, channel_type, config: JSON, is_active)

API:
GET  /api/notifications/
POST /api/notifications/{id}/read
POST /api/notifications/configure
```

**验收**：关键事件能触发通知，站内通知可查看，Webhook 可推送。

---

## GAN 对抗迭代执行方式

### 角色分工

| 角色 | 职责 | 输出 |
|------|------|------|
| **Generator** | 实现功能代码 + 测试 | 代码文件 + 测试文件 |
| **Evaluator** | 审查代码质量、安全性、边界情况 | 审查报告 + 改进建议 |
| **Refiner** | 根据 Evaluator 反馈改进代码 | 修改后的代码 |

### 迭代流程

```
Generator 实现 → Evaluator 审查 → 发现问题？
  ├─ 是 → Refiner 修复 → Evaluator 复审 → 通过？
  └─ 否 → 标记完成，进入下一个任务
```

### 评估标准

| 维度 | 权重 | 目标分 |
|------|------|--------|
| 功能完整 | 0.30 | 8/10 |
| 代码质量 | 0.25 | 8/10 |
| 安全性 | 0.20 | 8/10 |
| 测试覆盖 | 0.15 | 8/10 |
| API 设计 | 0.10 | 8/10 |

**通过阈值**：加权总分 ≥ 7.5

---

## 执行约束

- **向后兼容**：所有 API 接口不破坏性变更
- **测试先行**：每个功能先写测试再实现
- **每个 Sprint 后运行验证**：pytest 确认全部通过
- **文件大小**：每个文件 ≤ 300 行
- **函数大小**：每个函数 ≤ 50 行
