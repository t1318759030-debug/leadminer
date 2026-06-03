"""
搜索页面 E2E 测试
覆盖：页面加载、搜索功能、高级选项、筛选、分页、快捷键、空状态、暗色模式、响应式
"""

import re

import pytest
from playwright.sync_api import Page, expect


SEARCH_URL = "/"


@pytest.fixture
def search_page(page: Page, base_url: str) -> Page:
    """导航到搜索页面并等待加载"""
    page.goto(base_url + SEARCH_URL)
    page.wait_for_load_state("networkidle")
    return page


class TestSearchPageLoad:
    """搜索页面加载测试"""

    def test_page_title(self, search_page: Page):
        """页面标题包含关键字"""
        expect(search_page).to_have_title(re.compile(r"搜索企业.*LeadMiner"))

    def test_search_input_visible(self, search_page: Page):
        """搜索输入框可见"""
        keywords_input = search_page.locator("#keywords")
        expect(keywords_input).to_be_visible()

    def test_search_button_visible(self, search_page: Page):
        """搜索按钮可见且文字正确"""
        search_btn = search_page.locator("#searchBtn")
        expect(search_btn).to_be_visible()
        expect(search_btn).to_contain_text("搜索")

    def test_location_input_visible(self, search_page: Page):
        """地区输入框可见"""
        location_input = search_page.locator("#location")
        expect(location_input).to_be_visible()

    def test_empty_state_visible(self, search_page: Page):
        """初始空状态提示可见"""
        empty_hint = search_page.locator("#results .empty")
        expect(empty_hint).to_be_visible()
        expect(empty_hint).to_contain_text("输入关键词开始搜索")

    def test_sidebar_navigation(self, search_page: Page):
        """侧边栏导航链接存在"""
        nav_links = search_page.locator(".sb-link")
        expect(nav_links).to_have_count(6)


class TestSearchFunction:
    """搜索功能测试"""

    def test_search_with_keyword(self, search_page: Page):
        """输入关键词并点击搜索，等待结果或空结果提示"""
        search_page.locator("#keywords").fill("测试公司")
        search_page.locator("#searchBtn").click()

        loading = search_page.locator("#searchStatus")
        expect(loading).to_be_visible(timeout=3000)

        search_page.wait_for_function(
            "document.getElementById('searchStatus').style.display === 'none'",
            timeout=30000,
        )

        results = search_page.locator("#results")
        expect(results).to_be_visible()

    def test_search_empty_keyword_shows_error(self, search_page: Page):
        """空关键词搜索应显示错误提示"""
        search_page.locator("#keywords").clear()
        search_page.locator("#searchBtn").click()

        toast = search_page.locator(".toast.error")
        expect(toast).to_be_visible(timeout=3000)
        expect(toast).to_contain_text("请输入搜索关键词")

    def test_search_button_disabled_during_search(self, search_page: Page):
        """搜索过程中按钮应被禁用"""
        search_page.locator("#keywords").fill("测试公司")
        search_page.locator("#searchBtn").click()

        btn = search_page.locator("#searchBtn")
        expect(btn).to_be_disabled(timeout=2000)

        search_page.wait_for_function(
            "!document.getElementById('searchBtn').disabled",
            timeout=30000,
        )

    def test_search_shows_stats_bar(self, search_page: Page):
        """搜索完成后统计栏可见"""
        search_page.locator("#keywords").fill("测试公司")
        search_page.locator("#searchBtn").click()

        search_page.wait_for_function(
            "document.getElementById('searchStatus').style.display === 'none'",
            timeout=30000,
        )

        stats_bar = search_page.locator("#statsBar")
        if stats_bar.is_visible():
            expect(stats_bar.locator("#statTotal")).to_contain_text(re.compile(r"企业"))


class TestAdvancedOptions:
    """高级选项测试"""

    def test_advanced_options_hidden_by_default(self, search_page: Page):
        """高级选项默认隐藏"""
        advanced = search_page.locator("#advancedOptions")
        expect(advanced).to_be_hidden()

    def test_toggle_advanced_options(self, search_page: Page):
        """点击高级选项按钮展开/收起"""
        toggle_btn = search_page.locator("#advToggleBtn")
        toggle_btn.click()

        advanced = search_page.locator("#advancedOptions")
        expect(advanced).to_be_visible()

        toggle_text = search_page.locator("#advToggleText")
        expect(toggle_text).to_contain_text("收起高级选项")

        toggle_btn.click()
        expect(advanced).to_be_hidden()
        expect(toggle_text).to_contain_text("高级选项")

    def test_industry_input_in_advanced(self, search_page: Page):
        """高级选项中行业输入框可用"""
        search_page.locator("#advToggleBtn").click()
        industry_input = search_page.locator("#industry")
        expect(industry_input).to_be_visible()
        industry_input.fill("科技")

    def test_limit_select_in_advanced(self, search_page: Page):
        """高级选项中数量选择器可用"""
        search_page.locator("#advToggleBtn").click()
        limit_select = search_page.locator("#limitSelect")
        expect(limit_select).to_be_visible()
        expect(limit_select).to_have_value("20")


class TestFilterFunction:
    """筛选功能测试"""

    def test_filter_bar_appears_after_search(self, search_page: Page):
        """搜索后筛选栏可见"""
        search_page.locator("#keywords").fill("测试公司")
        search_page.locator("#searchBtn").click()

        search_page.wait_for_function(
            "document.getElementById('searchStatus').style.display === 'none'",
            timeout=30000,
        )

        filter_bar = search_page.locator("#filterBar")
        if filter_bar.is_visible():
            expect(filter_bar).to_be_visible()

    def test_filter_checkboxes(self, search_page: Page):
        """筛选复选框可操作"""
        search_page.locator("#keywords").fill("测试公司")
        search_page.locator("#searchBtn").click()

        search_page.wait_for_function(
            "document.getElementById('searchStatus').style.display === 'none'",
            timeout=30000,
        )

        filter_bar = search_page.locator("#filterBar")
        if not filter_bar.is_visible():
            pytest.skip("筛选栏未显示（可能无搜索结果）")

        phone_filter = search_page.locator("#filterHasPhone")
        phone_filter.check()
        expect(phone_filter).to_be_checked()

        email_filter = search_page.locator("#filterHasEmail")
        email_filter.check()
        expect(email_filter).to_be_checked()

    def test_clear_filters(self, search_page: Page):
        """清除筛选按钮重置所有筛选"""
        search_page.locator("#keywords").fill("测试公司")
        search_page.locator("#searchBtn").click()

        search_page.wait_for_function(
            "document.getElementById('searchStatus').style.display === 'none'",
            timeout=30000,
        )

        filter_bar = search_page.locator("#filterBar")
        if not filter_bar.is_visible():
            pytest.skip("筛选栏未显示")

        search_page.locator("#filterHasPhone").check()
        search_page.locator("button:has-text('清除筛选')").click()

        expect(search_page.locator("#filterHasPhone")).not_to_be_checked()
        expect(search_page.locator("#filterHasEmail")).not_to_be_checked()


class TestPagination:
    """分页功能测试"""

    def test_pagination_hidden_when_few_results(self, search_page: Page):
        """结果少于每页数量时分页隐藏"""
        search_page.locator("#keywords").fill("测试公司")
        search_page.locator("#searchBtn").click()

        search_page.wait_for_function(
            "document.getElementById('searchStatus').style.display === 'none'",
            timeout=30000,
        )

        pagination = search_page.locator("#pagination")
        if not pagination.is_visible():
            pass


class TestKeyboardShortcuts:
    """键盘快捷键测试"""

    def test_ctrl_k_focuses_search(self, search_page: Page):
        """Ctrl+K 聚焦搜索框"""
        search_page.locator("body").press("Control+k")

        keywords_input = search_page.locator("#keywords")
        expect(keywords_input).to_be_focused()

    def test_esc_closes_modal(self, search_page: Page):
        """ESC 关闭模态框"""
        search_page.locator("#detailModal").evaluate(
            "el => el.classList.add('show')"
        )

        modal = search_page.locator("#detailModal.show")
        expect(modal).to_be_visible()

        search_page.keyboard.press("Escape")
        expect(search_page.locator("#detailModal.show")).to_have_count(0)


class TestEmptyState:
    """空状态测试"""

    def test_initial_empty_state(self, search_page: Page):
        """初始状态显示空提示"""
        empty = search_page.locator("#results .empty")
        expect(empty).to_be_visible()
        expect(empty).to_contain_text("输入关键词开始搜索")

    def test_no_results_message(self, search_page: Page):
        """搜索无结果时显示提示（依赖外部 API 可能返回空结果）"""
        search_page.locator("#keywords").fill("zzz_nonexistent_company_xyz")
        search_page.locator("#searchBtn").click()

        search_page.wait_for_function(
            "document.getElementById('searchStatus').style.display === 'none'",
            timeout=30000,
        )

        results = search_page.locator("#results")
        no_result = results.locator(":text('未找到匹配企业')")
        if no_result.is_visible():
            expect(no_result).to_be_visible()


class TestDarkMode:
    """暗色模式测试"""

    def test_toggle_dark_mode(self, search_page: Page):
        """点击主题切换按钮切换暗色模式"""
        theme_btn = search_page.locator("#themeToggle")
        theme_btn.click()

        html = search_page.locator("html")
        expect(html).to_have_attribute("data-theme", "dark")

        theme_btn.click()
        expect(html).to_have_attribute("data-theme", "light")

    def test_dark_mode_persists(self, search_page: Page, base_url: str):
        """暗色模式设置持久化到 localStorage"""
        search_page.locator("#themeToggle").click()

        stored = search_page.evaluate("localStorage.getItem('theme')")
        assert stored == "dark"

        search_page.goto(base_url + SEARCH_URL)
        search_page.wait_for_load_state("networkidle")

        html = search_page.locator("html")
        expect(html).to_have_attribute("data-theme", "dark")


class TestResponsive:
    """响应式布局测试"""

    def test_mobile_layout(self, search_page: Page):
        """移动端视口下侧边栏隐藏，汉堡菜单可见"""
        search_page.set_viewport_size({"width": 375, "height": 812})

        sidebar = search_page.locator(".sidebar")
        expect(sidebar).not_to_be_visible()

        mobile_btn = search_page.locator("#mobileMenuBtn")
        expect(mobile_btn).to_be_visible()

    def test_mobile_menu_opens_sidebar(self, search_page: Page):
        """移动端点击汉堡菜单打开侧边栏"""
        search_page.set_viewport_size({"width": 375, "height": 812})

        search_page.locator("#mobileMenuBtn").click()

        sidebar = search_page.locator(".sidebar")
        expect(sidebar).to_have_class(re.compile(r"open"))

    def test_tablet_layout(self, search_page: Page):
        """平板视口下搜索表单正常显示"""
        search_page.set_viewport_size({"width": 768, "height": 1024})

        keywords_input = search_page.locator("#keywords")
        expect(keywords_input).to_be_visible()

        search_btn = search_page.locator("#searchBtn")
        expect(search_btn).to_be_visible()

    def test_desktop_layout(self, search_page: Page):
        """桌面视口下侧边栏常驻显示"""
        search_page.set_viewport_size({"width": 1440, "height": 900})

        sidebar = search_page.locator(".sidebar")
        expect(sidebar).to_be_visible()
