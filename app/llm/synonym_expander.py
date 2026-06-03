"""
关键词同义词扩展
输入"软件开发" -> 输出 ["软件开发", "软件技术", "信息技术", "网络科技", "互联网服务"]
"""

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
        import yaml
        p = Path(path)
        if p.exists():
            with open(p, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            self._synonyms.update(data)

    def expand(self, keywords: list[str]) -> list[str]:
        """扩展关键词列表，返回去重后的结果"""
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
        """添加或覆盖同义词映射"""
        self._synonyms[keyword] = synonyms


# 全局实例
synonym_expander = SynonymExpander()
