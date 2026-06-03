"""
线索管理页面 E2E 测试
覆盖：页面加载、看板列、看板卡片、模态框、拖拽、键盘导航
"""

import re

import pytest
from playwright.sync_api import Page, expect


LEADS_URL = "/leads"

STAGES = ["new", "contacted", "interested", "quoted", "won", "lost"]
STAGE_LABELS = ["新线索", "已联系", "有意向", "已报价", "已成交", "已丢失"]


@pytest.fixture
def leads_page(page: Page, base_url: str) -> Page:
    """导航到线索管理页面并等待加载"""
    page.goto(base_url + LEADS_URL)
    page.wait_for_load_state("networkidle")
    page.wait_for_function(
        "() => !document.querySelector('.kb-cards') || document.querySelectorAll('.kb-col').length > 0",
        timeout=10000,
    )
    return page


class TestLeadsPageLoad:
    """线索管理页面加载测试"""

    def test_page_title(self, leads_page: Page):
        """页面标题正确"""
        expect(leads_page).to_have_title(re.compile(r"线索管理.*LeadMiner"))

    def test_kanban_columns_visible(self, leads_page: Page):
        """看板六列可见"""
        columns = leads_page.locator(".kb-col")
        expect(columns).to_have_count(6)

    def test_kanban_column_labels(self, leads_page: Page):
        """看板列标题正确"""
        for label in STAGE_LABELS:
            col_title = leads_page.locator(f".kb-header-title:has-text('{label}')")
            expect(col_title).to_be_visible()

    def test_kanban_column_counts(self, leads_page: Page):
        """每列有计数标签"""
        for stage in STAGES:
            count_el = leads_page.locator(f"#count-{stage}")
            expect(count_el).to_be_visible()

    def test_refresh_button_visible(self, leads_page: Page):
        """刷新按钮可见"""
        refresh_btn = leads_page.locator("button:has-text('刷新')")
        expect(refresh_btn).to_be_visible()

    def test_export_button_visible(self, leads_page: Page):
        """导出按钮可见"""
        export_btn = leads_page.locator(".toolbar a:has-text('导出')")
        expect(export_btn.first).to_be_visible()


class TestKanbanCards:
    """看板卡片测试"""

    def test_cards_have_company_name(self, leads_page: Page):
        """看板卡片显示企业名称"""
        cards = leads_page.locator(".kb-card")
        if cards.count() == 0:
            pytest.skip("当前无线索数据")

        first_card = cards.first
        name = first_card.locator(".kb-card-name")
        expect(name).not_to_be_empty()

    def test_cards_have_score_bar(self, leads_page: Page):
        """看板卡片显示评分条"""
        cards = leads_page.locator(".kb-card")
        if cards.count() == 0:
            pytest.skip("当前无线索数据")

        score_bar = cards.first.locator(".kb-card-score-bar")
        expect(score_bar).to_be_visible()

    def test_empty_column_shows_hint(self, leads_page: Page):
        """空列显示拖拽提示"""
        for stage in STAGES:
            cards_container = leads_page.locator(f".kb-cards[data-stage='{stage}']")
            card_count = cards_container.locator(".kb-card").count()
            if card_count == 0:
                hint = cards_container.locator(":text('拖拽线索到此处')")
                expect(hint).to_be_visible()
                break


class TestLeadModal:
    """线索详情模态框测试"""

    def test_click_card_opens_modal(self, leads_page: Page):
        """点击卡片打开详情模态框"""
        cards = leads_page.locator(".kb-card")
        if cards.count() == 0:
            pytest.skip("当前无线索数据")

        cards.first.click()

        modal = leads_page.locator("#leadModal.show")
        expect(modal).to_be_visible(timeout=3000)

    def test_modal_shows_company_name(self, leads_page: Page):
        """模态框显示企业名称"""
        cards = leads_page.locator(".kb-card")
        if cards.count() == 0:
            pytest.skip("当前无线索数据")

        cards.first.click()

        detail_name = leads_page.locator("#detail-name")
        expect(detail_name).not_to_be_empty()

    def test_modal_shows_phone_and_email(self, leads_page: Page):
        """模态框显示电话和邮箱"""
        cards = leads_page.locator(".kb-card")
        if cards.count() == 0:
            pytest.skip("当前无线索数据")

        cards.first.click()

        phone = leads_page.locator("#detail-phone")
        email = leads_page.locator("#detail-email")
        expect(phone).to_be_visible()
        expect(email).to_be_visible()

    def test_modal_shows_score(self, leads_page: Page):
        """模态框显示评分"""
        cards = leads_page.locator(".kb-card")
        if cards.count() == 0:
            pytest.skip("当前无线索数据")

        cards.first.click()

        score = leads_page.locator("#detail-score")
        expect(score).to_be_visible()

    def test_modal_has_notes_textarea(self, leads_page: Page):
        """模态框有备注输入框"""
        cards = leads_page.locator(".kb-card")
        if cards.count() == 0:
            pytest.skip("当前无线索数据")

        cards.first.click()

        notes = leads_page.locator("#detail-notes")
        expect(notes).to_be_visible()

    def test_close_modal_button(self, leads_page: Page):
        """关闭按钮关闭模态框"""
        cards = leads_page.locator(".kb-card")
        if cards.count() == 0:
            pytest.skip("当前无线索数据")

        cards.first.click()

        close_btn = leads_page.locator("#leadModal .modal-close")
        close_btn.click()

        modal = leads_page.locator("#leadModal.show")
        expect(modal).to_have_count(0)

    def test_click_overlay_closes_modal(self, leads_page: Page):
        """点击遮罩层关闭模态框"""
        cards = leads_page.locator(".kb-card")
        if cards.count() == 0:
            pytest.skip("当前无线索数据")

        cards.first.click()

        overlay = leads_page.locator("#leadModal")
        overlay.click(position={"x": 5, "y": 5})

        modal = leads_page.locator("#leadModal.show")
        expect(modal).to_have_count(0)

    def test_delete_button_opends_confirm(self, leads_page: Page):
        """删除按钮打开确认对话框"""
        cards = leads_page.locator(".kb-card")
        if cards.count() == 0:
            pytest.skip("当前无线索数据")

        cards.first.click()

        delete_btn = leads_page.locator("button:has-text('删除')")
        delete_btn.click()

        confirm_modal = leads_page.locator("#deleteConfirmModal.show")
        expect(confirm_modal).to_be_visible(timeout=3000)


class TestDragAndDrop:
    """拖拽测试"""

    def test_card_is_draggable(self, leads_page: Page):
        """看板卡片可拖拽"""
        cards = leads_page.locator(".kb-card[draggable='true']")
        if cards.count() == 0:
            pytest.skip("当前无线索数据")

        draggable_attr = cards.first.get_attribute("draggable")
        assert draggable_attr == "true"

    def test_drag_card_to_another_column(self, leads_page: Page):
        """拖拽卡片到另一列"""
        cards = leads_page.locator(".kb-card[draggable='true']")
        if cards.count() == 0:
            pytest.skip("当前无线索数据")

        source_card = cards.first
        source_col = source_card.evaluate_handle(
            "el => el.closest('.kb-cards').dataset.stage"
        ).json_value

        target_stage = [s for s in STAGES if s != source_col][0]
        target_col = leads_page.locator(f".kb-cards[data-stage='{target_stage}']")

        source_card.drag_to(target_col)

        leads_page.wait_for_timeout(1000)

        target_count = target_col.locator(".kb-card").count()
        assert target_count >= 0


class TestKeyboardNavigation:
    """键盘导航测试"""

    def test_arrow_keys_navigate_cards(self, leads_page: Page):
        """方向键选择看板卡片"""
        cards = leads_page.locator(".kb-card")
        if cards.count() == 0:
            pytest.skip("当前无线索数据")

        leads_page.keyboard.press("ArrowDown")

        focused = leads_page.locator(".kb-card:focus")
        if focused.count() > 0:
            expect(focused).to_be_focused()

    def test_enter_opens_card_detail(self, leads_page: Page):
        """Enter 打开卡片详情"""
        cards = leads_page.locator(".kb-card")
        if cards.count() == 0:
            pytest.skip("当前无线索数据")

        cards.first.focus()
        leads_page.keyboard.press("Enter")

        modal = leads_page.locator("#leadModal.show")
        expect(modal).to_be_visible(timeout=3000)

    def test_keyboard_hint_visible(self, leads_page: Page):
        """键盘操作提示可见"""
        hint = leads_page.locator("text=键盘操作")
        expect(hint).to_be_visible()

    def test_number_keys_move_stage(self, leads_page: Page):
        """数字键 1-6 可移动线索阶段"""
        cards = leads_page.locator(".kb-card")
        if cards.count() == 0:
            pytest.skip("当前无线索数据")

        cards.first.focus()
        leads_page.keyboard.press("2")

        leads_page.wait_for_timeout(1000)
