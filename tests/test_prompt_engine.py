"""
测试提示词模板引擎模块
测试: PromptTemplateEngine, _TemplateLoader, BUILTIN_TEMPLATES
"""

import pytest
import tempfile
import os
from pathlib import Path
from unittest.mock import patch
from jinja2 import TemplateNotFound
from app.llm.prompt_engine import (
    PromptTemplateEngine,
    _TemplateLoader,
    BUILTIN_TEMPLATES,
)


# ============================================================================
# BUILTIN_TEMPLATES 测试
# ============================================================================

class TestBuiltinTemplates:
    """测试内置模板"""

    def test_builtin_templates_not_empty(self):
        """测试内置模板不为空"""
        assert len(BUILTIN_TEMPLATES) > 0

    def test_expected_templates_exist(self):
        """测试预期的模板存在"""
        expected = [
            "company_search",
            "contact_extraction",
            "company_verify",
            "lead_scoring",
            "industry_analysis",
        ]
        for name in expected:
            assert name in BUILTIN_TEMPLATES, f"缺少模板: {name}"

    def test_template_content_not_empty(self):
        """测试模板内容不为空"""
        for name, content in BUILTIN_TEMPLATES.items():
            assert content.strip(), f"模板 {name} 内容为空"

    def test_templates_have_jinja_variables(self):
        """测试模板包含 Jinja2 变量"""
        for name, content in BUILTIN_TEMPLATES.items():
            assert "{{" in content, f"模板 {name} 缺少 Jinja2 变量"


# ============================================================================
# PromptTemplateEngine 测试
# ============================================================================

class TestPromptTemplateEngineRender:
    """测试模板渲染"""

    def test_render_builtin_template(self):
        """测试渲染内置模板"""
        engine = PromptTemplateEngine()
        result = engine.render(
            "company_search",
            keywords="科技公司",
            location="北京",
            industry="互联网",
        )
        assert "科技公司" in result
        assert "北京" in result
        assert "互联网" in result

    def test_render_with_missing_variables(self):
        """测试渲染缺少变量（Jinja2 应该保留未填充变量）"""
        engine = PromptTemplateEngine()
        result = engine.render("company_search")
        # Jinja2 默认保留未定义变量
        assert "{{" in result or "关键词" in result

    def test_render_nonexistent_template(self):
        """测试渲染不存在的模板抛出异常"""
        engine = PromptTemplateEngine()
        with pytest.raises(ValueError, match="模板不存在"):
            engine.render("nonexistent_template")

    def test_render_company_verify(self):
        """测试渲染企业验证模板"""
        engine = PromptTemplateEngine()
        result = engine.render(
            "company_verify",
            company_a="公司A",
            credit_code_a="123",
            company_b="公司B",
            credit_code_b="456",
        )
        assert "公司A" in result
        assert "123" in result
        assert "公司B" in result
        assert "456" in result

    def test_render_lead_scoring(self):
        """测试渲染线索评分模板"""
        engine = PromptTemplateEngine()
        result = engine.render(
            "lead_scoring",
            company_name="测试公司",
            industry="互联网",
            region="深圳",
            capital="1000万",
            scope="软件开发",
            contact="张三",
        )
        assert "测试公司" in result
        assert "互联网" in result
        assert "深圳" in result

    def test_render_industry_analysis(self):
        """测试渲染行业分析模板"""
        engine = PromptTemplateEngine()
        result = engine.render(
            "industry_analysis",
            company_name="测试公司",
            industry="制造业",
            scope="生产",
            tech_stack="Python",
        )
        assert "制造业" in result
        assert "Python" in result

    def test_render_contact_extraction(self):
        """测试渲染联系人提取模板"""
        engine = PromptTemplateEngine()
        result = engine.render(
            "contact_extraction",
            page_content="联系人：张三，电话：13800138000",
        )
        assert "联系人：张三" in result or "13800138000" in result


# ============================================================================
# 文件系统模板测试
# ============================================================================

class TestPromptTemplateEngineFilesystem:
    """测试文件系统模板"""

    def test_render_file_template(self):
        """测试渲染文件系统模板"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 创建模板文件
            template_path = Path(tmpdir) / "custom_template.txt"
            template_path.write_text("Hello {{ name }}!", encoding="utf-8")

            engine = PromptTemplateEngine(template_dir=tmpdir)
            result = engine.render("custom_template", name="World")
            assert result == "Hello World!"

    def test_file_template_overrides_builtin(self):
        """测试文件系统模板优先于内置模板"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 覆盖内置模板
            template_path = Path(tmpdir) / "company_search.txt"
            template_path.write_text("自定义模板: {{ keywords }}", encoding="utf-8")

            engine = PromptTemplateEngine(template_dir=tmpdir)
            result = engine.render("company_search", keywords="测试")
            assert "自定义模板" in result

    def test_fallback_to_builtin_when_file_not_found(self):
        """测试文件不存在时回退到内置模板"""
        with tempfile.TemporaryDirectory() as tmpdir:
            engine = PromptTemplateEngine(template_dir=tmpdir)
            result = engine.render(
                "company_search",
                keywords="测试",
                location="北京",
                industry="互联网",
            )
            assert "测试" in result

    def test_list_templates_with_file_templates(self):
        """测试列出模板包含文件模板"""
        with tempfile.TemporaryDirectory() as tmpdir:
            Path(tmpdir, "custom1.txt").write_text("{{ var }}", encoding="utf-8")
            Path(tmpdir, "custom2.txt").write_text("{{ var }}", encoding="utf-8")

            engine = PromptTemplateEngine(template_dir=tmpdir)
            templates = engine.list_templates()

            assert "custom1" in templates
            assert "custom2" in templates
            # 内置模板也应该在列表中
            assert "company_search" in templates

    def test_list_templates_sorted(self):
        """测试模板列表已排序"""
        engine = PromptTemplateEngine()
        templates = engine.list_templates()
        assert templates == sorted(templates)

    def test_template_count(self):
        """测试模板数量"""
        with tempfile.TemporaryDirectory() as tmpdir:
            Path(tmpdir, "extra.txt").write_text("test", encoding="utf-8")
            engine = PromptTemplateEngine(template_dir=tmpdir)
            count = engine.template_count
            # 内置模板数 + 文件模板数
            assert count >= len(BUILTIN_TEMPLATES) + 1

    def test_nonexistent_dir_does_not_crash(self):
        """测试不存在的模板目录不崩溃"""
        engine = PromptTemplateEngine(template_dir="/nonexistent/path")
        # 应该能正常渲染内置模板
        result = engine.render("company_search", keywords="test", location="", industry="")
        assert "test" in result


# ============================================================================
# get_template 测试
# ============================================================================

class TestGetTemplate:
    """测试获取模板原文"""

    def test_get_builtin_template_source(self):
        """测试获取内置模板原文"""
        engine = PromptTemplateEngine()
        source = engine.get_template("company_search")
        assert "{{ keywords }}" in source

    def test_get_file_template_source(self):
        """测试获取文件模板原文"""
        with tempfile.TemporaryDirectory() as tmpdir:
            template_path = Path(tmpdir) / "custom.txt"
            template_path.write_text("custom content {{ x }}", encoding="utf-8")

            engine = PromptTemplateEngine(template_dir=tmpdir)
            source = engine.get_template("custom")
            assert source == "custom content {{ x }}"

    def test_get_nonexistent_template(self):
        """测试获取不存在的模板抛出异常"""
        engine = PromptTemplateEngine()
        with pytest.raises(ValueError, match="模板不存在"):
            engine.get_template("nonexistent")

    def test_get_template_without_template_dir(self):
        """测试无模板目录时仍能获取内置模板"""
        engine = PromptTemplateEngine(template_dir=None)
        source = engine.get_template("contact_extraction")
        assert "{{ page_content }}" in source


# ============================================================================
# 缓存测试
# ============================================================================

class TestTemplateCaching:
    """测试模板缓存"""

    def test_render_caches_result(self):
        """测试渲染结果被缓存"""
        engine = PromptTemplateEngine()
        result1 = engine.render("company_search", keywords="test", location="", industry="")
        result2 = engine.render("company_search", keywords="test", location="", industry="")

        assert result1 == result2
        assert "company_search" in engine._cache


# ============================================================================
# _TemplateLoader 测试
# ============================================================================

class TestTemplateLoader:
    """测试自定义模板加载器"""

    def test_loader_with_builtin(self):
        """测试加载内置模板"""
        loader = _TemplateLoader(None, BUILTIN_TEMPLATES)
        source, path, uptodate = loader.get_source(None, "company_search.txt")
        assert "{{ keywords }}" in source
        assert path == "<builtin>"
        assert uptodate() is True

    def test_loader_with_file(self):
        """测试加载文件模板"""
        with tempfile.TemporaryDirectory() as tmpdir:
            template_path = Path(tmpdir) / "test.txt"
            template_path.write_text("{{ x }}", encoding="utf-8")

            loader = _TemplateLoader(Path(tmpdir), BUILTIN_TEMPLATES)
            source, path, uptodate = loader.get_source(None, "test.txt")
            assert source == "{{ x }}"
            assert "<builtin>" not in path

    def test_loader_not_found(self):
        """测试模板不存在时抛出异常"""
        loader = _TemplateLoader(None, {})
        with pytest.raises(TemplateNotFound):
            loader.get_source(None, "nonexistent.txt")

    def test_loader_file_overrides_builtin(self):
        """测试文件优先于内置模板"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 创建与内置模板同名的文件
            template_path = Path(tmpdir) / "company_search.txt"
            template_path.write_text("custom override", encoding="utf-8")

            loader = _TemplateLoader(Path(tmpdir), BUILTIN_TEMPLATES)
            source, path, _ = loader.get_source(None, "company_search.txt")
            assert source == "custom override"
