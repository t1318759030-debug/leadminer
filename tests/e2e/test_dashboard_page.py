"""
数据看板页面 E2E 测试
覆盖：页面加载、统计卡片、图表渲染、刷新按钮、响应式
"""

import re

import pytest
from playwright.sync_api import Page, expect


DASHBOARD_URL = "/dashboard"


@pytest.fixture
def dashboard_page(page: Page, base_url: str) -> Page:
    """导航到数据看板页面并等待加载"""
    page.goto(base_url + DASHBOARD_URL)
    page.wait_for_load_state("networkidle")
    page.wait_for_function(
        "() => document.getElementById('s-companies') && document.getElementById('s-companies').textContent !== '-'",
        timeout=15000,
    )
    return page


class TestDashboardPageLoad:
    """数据看板页面加载测试"""

    def test_page_title(self, dashboard_page: Page):
        """页面标题正确"""
        expect(dashboard_page).to_have_title(re.compile(r"数据看板.*LeadMiner"))

    def test_stat_cards_visible(self, dashboard_page: Page):
        """四个统计卡片可见"""
        stat_cards = dashboard_page.locator(".stat")
        expect(stat_cards).to_have_count(4)

    def test_companies_stat_visible(self, dashboard_page: Page):
        """企业总数统计可见"""
        companies = dashboard_page.locator("#s-companies")
        expect(companies).to_be_visible()
        expect(companies).not_to_have_text("-")

    def test_contacts_stat_visible(self, dashboard_page: Page):
        """联系人统计可见"""
        contacts = dashboard_page.locator("#s-contacts")
        expect(contacts).to_be_visible()
        expect(contacts).not_to_have_text("-")

    def test_leads_stat_visible(self, dashboard_page: Page):
        """活跃线索统计可见"""
        leads = dashboard_page.locator("#s-leads")
        expect(leads).to_be_visible()
        expect(leads).not_to_have_text("-")

    def test_searches_stat_visible(self, dashboard_page: Page):
        """搜索次数统计可见"""
        searches = dashboard_page.locator("#s-searches")
        expect(searches).to_be_visible()
        expect(searches).not_to_have_text("-")

    def test_stat_labels(self, dashboard_page: Page):
        """统计标签文字正确"""
        labels = ["企业总数", "联系人", "活跃线索", "搜索次数"]
        for label in labels:
            label_el = dashboard_page.locator(f".stat-label:has-text('{label}')")
            expect(label_el).to_be_visible()


class TestCharts:
    """图表渲染测试"""

    def test_stage_distribution_section(self, dashboard_page: Page):
        """线索阶段分布区域可见"""
        stage_chart = dashboard_page.locator("#stageChart")
        expect(stage_chart).to_be_visible()

    def test_recent_searches_section(self, dashboard_page: Page):
        """最近搜索区域可见"""
        recent = dashboard_page.locator("#recentSearches")
        expect(recent).to_be_visible()

    def test_trend_chart_canvas(self, dashboard_page: Page):
        """搜索趋势图 canvas 存在"""
        trend_canvas = dashboard_page.locator("#trendChart")
        expect(trend_canvas).to_be_visible()

    def test_industry_chart_section(self, dashboard_page: Page):
        """行业分布区域可见（有数据时显示 canvas，无数据时显示空状态）"""
        industry_card = dashboard_page.locator(".card-title:has-text('行业分布')")
        expect(industry_card).to_be_visible()
        industry_section = dashboard_page.locator("#industryChart")
        empty_state = dashboard_page.locator("text=暂无行业分布数据")
        has_chart = industry_section.count() > 0 and industry_section.is_visible()
        has_empty = empty_state.count() > 0 and empty_state.is_visible()
        assert has_chart or has_empty, "行业分布区域应显示图表或空状态提示"

    def test_funnel_section(self, dashboard_page: Page):
        """转化漏斗区域可见"""
        funnel = dashboard_page.locator("#funnelChart")
        expect(funnel).to_be_visible()

    def test_recent_companies_section(self, dashboard_page: Page):
        """最近收录企业区域可见"""
        recent_co = dashboard_page.locator("#recentCompanies")
        expect(recent_co).to_be_visible()

    def test_chart_cards_have_titles(self, dashboard_page: Page):
        """图表卡片有标题"""
        titles = ["线索阶段分布", "最近搜索", "搜索趋势", "行业分布 Top10", "转化漏斗"]
        for title in titles:
            card_title = dashboard_page.locator(f".card-title:has-text('{title}')")
            expect(card_title).to_be_visible()


class TestRefreshButton:
    """刷新按钮测试"""

    def test_refresh_button_visible(self, dashboard_page: Page):
        """刷新按钮可见"""
        refresh_btn = dashboard_page.locator("button:has-text('刷新')")
        expect(refresh_btn).to_be_visible()

    def test_refresh_button_clickable(self, dashboard_page: Page):
        """刷新按钮可点击"""
        refresh_btn = dashboard_page.locator("button:has-text('刷新')")
        refresh_btn.click()

        dashboard_page.wait_for_timeout(2000)

        companies = dashboard_page.locator("#s-companies")
        expect(companies).not_to_have_text("-")

    def test_stat_numbers_are_numeric(self, dashboard_page: Page):
        """统计数字是数字"""
        stat_ids = ["s-companies", "s-contacts", "s-leads", "s-searches"]
        for stat_id in stat_ids:
            text = dashboard_page.locator(f"#{stat_id}").inner_text()
            assert text.strip().isdigit(), f"#{stat_id} 内容不是数字: {text}"


class TestDashboardResponsive:
    """数据看板响应式测试"""

    def test_mobile_stat_grid(self, dashboard_page: Page):
        """移动端统计卡片 2 列布局"""
        dashboard_page.set_viewport_size({"width": 375, "height": 812})

        stat_grid = dashboard_page.locator(".stat-grid")
        grid_style = stat_grid.evaluate(
            "el => window.getComputedStyle(el).gridTemplateColumns"
        )
        columns = grid_style.split()
        assert len(columns) == 2, f"移动端统计卡片应为 2 列，实际 {len(columns)} 列"

    def test_mobile_chart_grid(self, dashboard_page: Page):
        """移动端图表单列布局"""
        dashboard_page.set_viewport_size({"width": 375, "height": 812})

        chart_grids = dashboard_page.locator(".chart-grid")
        for i in range(chart_grids.count()):
            grid_style = chart_grids.nth(i).evaluate(
                "el => window.getComputedStyle(el).gridTemplateColumns"
            )
            columns = grid_style.split()
            assert len(columns) == 1, f"移动端图表应为 1 列，实际 {len(columns)} 列"

    def test_desktop_stat_grid(self, dashboard_page: Page):
        """桌面端统计卡片 4 列布局"""
        dashboard_page.set_viewport_size({"width": 1440, "height": 900})

        stat_grid = dashboard_page.locator(".stat-grid")
        grid_style = stat_grid.evaluate(
            "el => window.getComputedStyle(el).gridTemplateColumns"
        )
        columns = grid_style.split()
        assert len(columns) == 4, f"桌面端统计卡片应为 4 列，实际 {len(columns)} 列"
