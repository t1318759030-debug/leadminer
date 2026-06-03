"""
关键词同义词扩展模块测试
"""
import pytest
from app.llm.synonym_expander import SynonymExpander


# ---- 单元测试 ----


def test_expand_known_keyword():
    """已知关键词能正确扩展同义词"""
    expander = SynonymExpander()
    result = expander.expand(["软件开发"])
    assert "软件开发" in result
    assert "软件技术" in result
    assert len(result) > 1


def test_expand_unknown_keyword():
    """未知关键词原样返回"""
    expander = SynonymExpander()
    result = expander.expand(["未知词汇"])
    assert result == ["未知词汇"]


def test_expand_multiple_keywords():
    """多个关键词同时扩展"""
    expander = SynonymExpander()
    result = expander.expand(["软件开发", "人工智能"])
    assert "软件技术" in result
    assert "机器学习" in result


def test_dedup():
    """去重：输入输出都不应出现重复"""
    expander = SynonymExpander()
    result = expander.expand(["软件开发", "软件技术"])
    assert result.count("软件技术") == 1
    assert len(result) == len(set(result))


def test_add_synonym():
    """动态添加同义词后能正确扩展"""
    expander = SynonymExpander()
    expander.add_synonym("新能源", ["光伏", "风电", "电池"])
    result = expander.expand(["新能源"])
    assert "光伏" in result
    assert "风电" in result
    assert "电池" in result


def test_add_synonym_overwrites_existing():
    """覆盖已有的同义词映射"""
    expander = SynonymExpander()
    expander.add_synonym("软件开发", ["编程", "编码"])
    result = expander.expand(["软件开发"])
    assert "编程" in result
    assert "编码" in result


# ---- 边界情况 ----


def test_expand_empty_list():
    """空输入返回空输出"""
    expander = SynonymExpander()
    result = expander.expand([])
    assert result == []


def test_expand_empty_string_keyword():
    """空字符串关键词应被保留"""
    expander = SynonymExpander()
    result = expander.expand([""])
    assert "" in result


def test_expand_with_duplicates_in_input():
    """输入本身有重复项，去重后只保留一份"""
    expander = SynonymExpander()
    result = expander.expand(["软件开发", "软件开发"])
    assert result.count("软件开发") == 1


def test_expand_preserves_order():
    """扩展后原始关键词保持原有相对顺序"""
    expander = SynonymExpander()
    result = expander.expand(["软件开发", "人工智能"])
    kw1_idx = result.index("软件开发")
    kw2_idx = result.index("人工智能")
    assert kw1_idx < kw2_idx


def test_global_instance():
    """全局单例可用"""
    from app.llm.synonym_expander import synonym_expander
    result = synonym_expander.expand(["大数据"])
    assert "数据分析" in result


def test_add_synonym_empty_list():
    """添加空同义词列表不影响扩展"""
    expander = SynonymExpander()
    expander.add_synonym("测试关键词", [])
    result = expander.expand(["测试关键词"])
    assert result == ["测试关键词"]


# ---- YAML 配置加载 ----


def test_load_synonyms_from_yaml(tmp_path):
    """从 YAML 文件加载额外同义词"""
    yaml_content = """
测试词: [同义A, 同义B]
"""
    yaml_file = tmp_path / "synonyms.yaml"
    yaml_file.write_text(yaml_content, encoding="utf-8")

    expander = SynonymExpander(config_path=str(yaml_file))
    result = expander.expand(["测试词"])
    assert "同义A" in result
    assert "同义B" in result


def test_load_from_nonexistent_yaml():
    """YAML 文件不存在时不报错，使用内置映射"""
    expander = SynonymExpander(config_path="/nonexistent/path.yaml")
    result = expander.expand(["软件开发"])
    assert "软件技术" in result


def test_yaml_overrides_builtin(tmp_path_factory):
    """YAML 加载会覆盖内置同义词"""
    yaml_content = """
软件开发: [编程, 编码, 写代码]
"""
    yaml_file = tmp_path_factory.mktemp("yaml") / "synonyms.yaml"
    yaml_file.write_text(yaml_content, encoding="utf-8")

    expander = SynonymExpander(config_path=str(yaml_file))
    result = expander.expand(["软件开发"])
    # 内置同义词被覆盖
    assert "编程" in result
    assert "编码" in result
    # 原来的内置词不在了（因为被完全覆盖）
    assert "软件技术" not in result
