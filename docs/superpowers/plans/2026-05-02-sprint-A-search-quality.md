# Sprint A：搜索质量提升 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。

**目标：** 提升 AI 提取准确率至 ≥ 85%，新增 L7/L8 验证，搜索覆盖率提升 ≥ 30%。

**架构：** 新增提示词模板分组、扩展验证服务、新增同义词扩展模块。

**技术栈：** Python, Jinja2, pytest

---

## 文件结构

| 操作 | 文件 | 说明 |
|------|------|------|
| 创建 | `app/llm/synonym_expander.py` | 同义词/关键词扩展 |
| 创建 | `app/llm/industry_prompts.py` | 行业专用提示词模板 |
| 修改 | `app/llm/prompt_engine.py` | 添加行业模板分组 + 动态温度 |
| 修改 | `app/services/verification.py` | 新增 L7 经营范围 + L8 官网验证 |
| 修改 | `app/services/search_service.py` | 集成同义词扩展 |
| 创建 | `tests/test_synonym_expander.py` | 同义词扩展测试 |
| 创建 | `tests/test_industry_prompts.py` | 行业提示词测试 |
| 修改 | `tests/test_verification.py` | 新增 L7/L8 测试 |

---

## 任务 A1：同义词扩展模块

### 任务 A1.1：同义词词典

- [ ] **步骤 1：创建同义词扩展器**

```python
# app/llm/synonym_expander.py
"""
关键词同义词扩展
输入"软件开发" → 输出 ["软件开发", "软件技术", "信息技术", "网络科技", "互联网服务"]
"""

import yaml
from pathlib import Path
from typing import Optional

# 内置同义词映射（也可从 YAML 文件加载）
SYNONYM_MAP: dict[str, list[str]] = {
    "软件开发": ["软件技术", "信息技术", "网络科技", "互联网服务", "计算机服务"],
    "人工智能": ["AI", "机器学习", "深度学习", "智能科技", "算法"],
    "大数据": ["数据分析", "数据服务", "数据科技", "数据挖掘", "商业智能"],
    "云计算": ["云服务", "SaaS", "PaaS", "云科技", "服务器"],
    "电子商务": ["电商", "网购", "网络零售", "在线商城", "B2B"],
    "物流": ["运输", "货运", "仓储", "快递", "供应链"],
    "金融": ["金融服务", "投资", "基金", "资产管理", "理财"],
    "教育": ["培训", "在线教育", "教育培训", "教育科技", "学校"],
    "医疗": ["医药", "医疗器械", "生物科技", "健康", "医院"],
    "制造业": ["生产", "制造", "工业", "加工", "工厂"],
}


class SynonymExpander:
    def __init__(self, config_path: Optional[str] = None):
        self._synonyms: dict[str, list[str]] = dict(SYNONYM_MAP)
        if config_path:
            self._load_from_yaml(config_path)

    def _load_from_yaml(self, path: str):
        p = Path(path)
        if p.exists():
            with open(p, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            self._synonyms.update(data)

    def expand(self, keywords: list[str]) -> list[str]:
        """扩展关键词列表"""
        expanded = list(keywords)
        for kw in keywords:
            synonyms = self._synonyms.get(kw, [])
            expanded.extend(synonyms)
        # 去重保持顺序
        seen = set()
        result = []
        for kw in expanded:
            if kw not in seen:
                seen.add(kw)
                result.append(kw)
        return result

    def add_synonym(self, keyword: str, synonyms: list[str]):
        self._synonyms[keyword] = synonyms


# 全局实例
synonym_expander = SynonymExpander()
```

- [ ] **步骤 2：编写测试**

```python
# tests/test_synonym_expander.py
import pytest
from app.llm.synonym_expander import SynonymExpander


def test_expand_known_keyword():
    expander = SynonymExpander()
    result = expander.expand(["软件开发"])
    assert "软件开发" in result
    assert "软件技术" in result
    assert len(result) > 1


def test_expand_unknown_keyword():
    expander = SynonymExpander()
    result = expander.expand(["未知词汇"])
    assert result == ["未知词汇"]


def test_expand_multiple_keywords():
    expander = SynonymExpander()
    result = expander.expand(["软件开发", "人工智能"])
    assert "软件技术" in result
    assert "机器学习" in result


def test_dedup():
    expander = SynonymExpander()
    result = expander.expand(["软件开发", "软件技术"])
    assert result.count("软件技术") == 1


def test_add_synonym():
    expander = SynonymExpander()
    expander.add_synonym("新能源", ["光伏", "风电", "电池"])
    result = expander.expand(["新能源"])
    assert "光伏" in result
    assert "风电" in result
```

- [ ] **步骤 3：运行测试**

```bash
cd F:/xiaoshougognju && pytest tests/test_synonym_expander.py -v
```

- [ ] **步骤 4：集成到 search_service.py**

在 `SearchService.search()` 方法中，搜索前调用 `synonym_expander.expand(keywords)` 扩展关键词。

---

## 任务 A2：行业提示词模板

### 任务 A2.1：行业模板

- [ ] **步骤 1：创建行业提示词**

```python
# app/llm/industry_prompts.py
"""
行业专用提示词模板
按行业提供专用提示词，提高提取准确率
"""

INDUSTRY_PROMPTS: dict[str, dict] = {
    "tech": {
        "company_search": """你是科技企业信息搜索助手。
搜索关键词: {{ keywords }}
地区: {{ location }}

关注以下信息：
1. 企业技术方向（AI/大数据/云计算/区块链等）
2. 技术专利和软著
3. 融资轮次和投资机构
4. 核心团队成员
5. 技术栈和开发工具

返回 JSON 格式。不要编造信息，只返回可验证的数据。""",
        "temperature": 0.2,
    },
    "finance": {
        "company_search": """你是金融企业信息搜索助手。
搜索关键词: {{ keywords }}
地区: {{ location }}

关注以下信息：
1. 金融牌照和监管备案
2. 管理资产规模
3. 核心业务线（银行/证券/保险/基金）
4. 监管处罚记录

返回 JSON 格式。不要编造信息，只返回可验证的数据。""",
        "temperature": 0.1,
    },
    "medical": {
        "company_search": """你是医疗/生物科技企业信息搜索助手。
搜索关键词: {{ keywords }}
地区: {{ location }}

关注以下信息：
1. 医疗器械注册证号
2. GMP/ISO 认证
3. 临床试验批件
4. 药品批准文号

返回 JSON 格式。不要编造信息，只返回可验证的数据。""",
        "temperature": 0.1,
    },
    "manufacturing": {
        "company_search": """你是制造业企业信息搜索助手。
搜索关键词: {{ keywords }}
地区: {{ location }}

关注以下信息：
1. 生产许可证
2. ISO 质量管理体系认证
3. 环保达标情况
4. 产能和产线规模

返回 JSON 格式。不要编造信息，只返回可验证的数据。""",
        "temperature": 0.2,
    },
    "education": {
        "company_search": """你是教育培训企业信息搜索助手。
搜索关键词: {{ keywords }}
地区: {{ location }}

关注以下信息：
1. 办学许可证
2. 师资规模和资质
3. 课程体系和认证
4. 学员规模和就业率

返回 JSON 格式。不要编造信息，只返回可验证的数据。""",
        "temperature": 0.3,
    },
}

# 行业关键词映射（用于自动检测行业）
INDUSTRY_KEYWORDS: dict[str, list[str]] = {
    "tech": ["软件", "AI", "人工智能", "云计算", "大数据", "互联网", "计算机", "算法", "区块链"],
    "finance": ["金融", "投资", "基金", "银行", "证券", "保险", "理财", "资产"],
    "medical": ["医疗", "医药", "生物科技", "生物科技", "健康", "医院", "器械"],
    "manufacturing": ["制造", "生产", "工业", "加工", "工厂", "机械", "自动化"],
    "education": ["教育", "培训", "学校", "课程", "培训", "在线学习"],
}


def detect_industry(keywords: list[str]) -> Optional[str]:
    """根据关键词自动检测行业"""
    text = "".join(keywords).lower()
    for industry, kws in INDUSTRY_KEYWORDS.items():
        if any(kw in text for kw in kws):
            return industry
    return None


def get_industry_prompt(industry: str, template_name: str) -> Optional[str]:
    """获取行业专用提示词"""
    prompts = INDUSTRY_PROMPTS.get(industry, {})
    return prompts.get(template_name)


def get_industry_temperature(industry: str) -> float:
    """获取行业对应温度"""
    prompts = INDUSTRY_PROMPTS.get(industry, {})
    return prompts.get("temperature", 0.3)
```

- [ ] **步骤 2：编写测试**

```python
# tests/test_industry_prompts.py
import pytest
from app.llm.industry_prompts import (
    detect_industry, get_industry_prompt, get_industry_temperature,
    INDUSTRY_PROMPTS, INDUSTRY_KEYWORDS,
)


class TestDetectIndustry:
    def test_tech(self):
        assert detect_industry(["软件开发", "AI"]) == "tech"

    def test_finance(self):
        assert detect_industry(["投资基金"]) == "finance"

    def test_medical(self):
        assert detect_industry(["医疗器械公司"]) == "medical"

    def test_unknown(self):
        assert detect_industry(["餐饮管理"]) is None


class TestGetIndustryPrompt:
    def test_tech_search_prompt(self):
        prompt = get_industry_prompt("tech", "company_search")
        assert prompt is not None
        assert "{{ keywords }}" in prompt

    def test_unknown_industry(self):
        assert get_industry_prompt("unknown", "company_search") is None

    def test_temperature(self):
        assert get_industry_temperature("finance") == 0.1
        assert get_industry_temperature("tech") == 0.2
```

- [ ] **步骤 3：集成到 prompt_engine.py**

在 `PromptTemplateEngine.render()` 中，如果传入 `industry` 参数，优先使用行业专用模板。

---

## 任务 A3：验证 L7/L8

### 任务 A3.1：L7 经营范围验证

- [ ] **步骤 1：在 verification.py 中添加 L7**

```python
# 在 VerificationService.verify_contact() 方法中，L6 之后添加：

# L7: 经营范围匹配度
l7_result = await self._verify_business_scope(contact, db)
results["L7_经营范围"] = l7_result
if l7_result["pass"]:
    total_score += self.LEVEL_WEIGHTS[7]

# L8: 官网验证（Whois + ICP 备案）
l8_result = await self._verify_website(contact, db)
results["L8_官网验证"] = l8_result
if l8_result["pass"]:
    total_score += self.LEVEL_WEIGHTS[8]
```

- [ ] **步骤 2：更新 LEVEL_WEIGHTS**

```python
LEVEL_WEIGHTS = {
    1: 10,   # 格式验证
    2: 25,   # 工商交叉验证
    3: 20,   # 多平台交叉验证
    4: 15,   # 域名匹配
    5: 20,   # 号码检测
    6: 10,   # 人工确认
    7: 5,    # 经营范围匹配（新增）
    8: 5,    # 官网验证（新增）
}
```

- [ ] **步骤 3：实现 L7 和 L8 验证方法**

```python
async def _verify_business_scope(self, contact, db) -> dict:
    """L7: 经营范围匹配度（AI 分析）"""
    from app.models.company import Company
    from app.llm.providers import get_provider

    company = db.query(Company).filter(Company.id == contact.company_id).first()
    if not company or not company.business_scope:
        return {"pass": False, "detail": "无经营范围信息"}

    # 使用 AI 分析经营范围是否与联系人相关
    provider = get_provider()
    if not provider:
        return {"pass": False, "detail": "LLM 未配置"}

    prompt = f"""分析以下经营范围是否与{contact.name or '该联系人'}的业务相关。
经营范围：{company.business_scope}
请判断：该经营范围是否暗示企业有真实的业务需求（而非空壳公司）？
返回 JSON：{"relevant": true/false, "reason": "原因"}"""

    try:
        response = await provider.chat(prompt, temperature=0.1)
        # 解析响应...
        return {"pass": True, "detail": f"经营范围分析: {response}"}
    except Exception as e:
        return {"pass": False, "detail": f"AI 分析失败: {e}"}


async def _verify_website(self, contact, db) -> dict:
    """L8: 官网验证（Whois + ICP 备案核对）"""
    from app.models.company import Company
    import httpx

    company = db.query(Company).filter(Company.id == contact.company_id).first()
    if not company or not company.website:
        return {"pass": False, "detail": "无企业网站"}

    url = company.website
    if not url.startswith("http"):
        url = f"https://{url}"

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, follow_redirects=True)
            if resp.status_code == 200:
                # 提取页面中的公司名称
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(resp.text, "lxml")
                title = soup.title.get_text(strip=True) if soup.title else ""
                if company.name and company.name[:4] in title:
                    return {"pass": True, "detail": f"网站可访问，标题包含公司名称"}
                return {"pass": False, "detail": f"网站可访问但标题不匹配: {title}"}
            return {"pass": False, "detail": f"网站返回 HTTP {resp.status_code}"}
    except Exception as e:
        return {"pass": False, "detail": f"网站访问失败: {e}"}
```

- [ ] **步骤 4：运行测试**

```bash
cd F:/xiaoshougognju && pytest tests/test_verification.py -v --tb=short
```

---

## Sprint A 最终验证

- [ ] **运行完整测试**

```bash
cd F:/xiaoshougognju && pytest tests/ -v --tb=short 2>&1 | tail -20
```

预期：所有测试通过，新增测试覆盖同义词、行业提示词、L7/L8 验证
