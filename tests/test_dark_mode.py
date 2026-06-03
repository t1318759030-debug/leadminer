"""
暗色模式测试 — 验证 CSS 变量、模板结构和 JS 逻辑

架构说明：CSS 变量在 base.css，主题切换逻辑在 base.js，HTML 结构在 base.html。
测试按职责分别检查对应文件。
"""
import pytest
from pathlib import Path

BASE_TEMPLATE = Path(__file__).parent.parent / "app" / "templates" / "base.html"
BASE_CSS = Path(__file__).parent.parent / "app" / "static" / "css" / "base.css"
BASE_JS = Path(__file__).parent.parent / "app" / "static" / "js" / "base.js"


class TestDarkModeCSS:
    """暗色模式 CSS 变量测试"""

    def test_base_template_exists(self):
        assert BASE_TEMPLATE.exists()

    def test_base_css_exists(self):
        assert BASE_CSS.exists()

    def test_base_js_exists(self):
        assert BASE_JS.exists()

    def test_css_variables_defined(self):
        """CSS 变量系统在 base.css 中定义"""
        content = BASE_CSS.read_text(encoding="utf-8")
        assert ":root" in content
        assert "--c-bg" in content
        assert "--c-text" in content
        assert "--c-primary" in content

    def test_dark_mode_media_query(self):
        """暗色模式媒体查询在 base.css 中"""
        content = BASE_CSS.read_text(encoding="utf-8")
        assert "prefers-color-scheme: dark" in content
        assert "data-theme" in content

    def test_dark_mode_manual_override(self):
        """手动切换样式 [data-theme='dark'] 在 base.css 中"""
        content = BASE_CSS.read_text(encoding="utf-8")
        assert '[data-theme="dark"]' in content

    def test_dark_mode_background_color(self):
        """暗色背景色定义在 base.css 中"""
        content = BASE_CSS.read_text(encoding="utf-8")
        assert "#0d1117" in content or "#161b22" in content

    def test_theme_toggle_button(self):
        """主题切换按钮在 base.html 中"""
        content = BASE_TEMPLATE.read_text(encoding="utf-8")
        assert "themeToggle" in content
        assert "themeIcon" in content

    def test_theme_toggle_js(self):
        """主题切换 JS 逻辑在 base.js 中"""
        content = BASE_JS.read_text(encoding="utf-8")
        assert "localStorage" in content
        assert "'theme'" in content
        assert "data-theme" in content

    def test_sun_moon_icons(self):
        """日月图标：moon 在 HTML，sun 在 JS 切换逻辑中"""
        html = BASE_TEMPLATE.read_text(encoding="utf-8")
        js = BASE_JS.read_text(encoding="utf-8")
        assert "bi-moon-fill" in html
        assert "bi-sun-fill" in js

    def test_mobile_menu_btn(self):
        """移动端菜单按钮在 base.html 中"""
        content = BASE_TEMPLATE.read_text(encoding="utf-8")
        assert "mobileMenuBtn" in content

    def test_mobile_sidebar_transform(self):
        """移动端侧边栏 transform 在 base.css 中"""
        content = BASE_CSS.read_text(encoding="utf-8")
        assert "translateX(-100%)" in content or "translateX(-100" in content
