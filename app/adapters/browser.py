"""
Playwright 浏览器管理器
提供异步浏览器实例，用于渲染 JavaScript 页面
"""

import asyncio
from loguru import logger
from playwright.async_api import async_playwright, Browser, Page


class BrowserManager:
    """Playwright 浏览器管理器（单例模式）"""

    _instance = None
    _browser: Browser | None = None
    _playwright = None

    @classmethod
    async def get_browser(cls) -> Browser:
        """获取浏览器实例（懒加载）"""
        if cls._browser is None or not cls._browser.is_connected():
            cls._playwright = await async_playwright().start()
            cls._browser = await cls._playwright.chromium.launch(
                headless=True,
                args=[
                    "--no-sandbox",
                    "--disable-blink-features=AutomationControlled",
                    "--disable-dev-shm-usage",
                ],
            )
            logger.info("[浏览器] Playwright Chromium 已启动")
        return cls._browser

    @classmethod
    async def new_page(cls, user_agent: str | None = None) -> Page:
        """创建新页面"""
        browser = await cls.get_browser()
        context = await browser.new_context(
            user_agent=user_agent or "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            viewport={"width": 1920, "height": 1080},
            locale="zh-CN",
        )
        page = await context.new_page()
        return page

    @classmethod
    async def close(cls):
        """关闭浏览器"""
        if cls._browser:
            await cls._browser.close()
            cls._browser = None
        if cls._playwright:
            await cls._playwright.stop()
            cls._playwright = None
        logger.info("[浏览器] 已关闭")


async def fetch_page_content(url: str, wait_selector: str | None = None, timeout: int = 30000) -> str:
    """
    用 Playwright 获取页面 HTML（处理 JavaScript 渲染）

    Args:
        url: 目标 URL
        wait_selector: 等待某个 CSS 选择器出现
        timeout: 超时时间（毫秒）

    Returns:
        渲染后的 HTML 内容
    """
    page = None
    try:
        page = await BrowserManager.new_page()
        await page.goto(url, wait_until="domcontentloaded", timeout=timeout)

        if wait_selector:
            try:
                await page.wait_for_selector(wait_selector, timeout=10000)
            except Exception:
                pass  # 超时也继续，可能部分内容已加载

        # 额外等待一小段时间让动态内容加载
        await asyncio.sleep(2)

        content = await page.content()
        return content

    except Exception as e:
        logger.error(f"[浏览器] 获取页面失败 {url}: {e}")
        return ""
    finally:
        if page:
            await page.close()


async def search_and_scrape(url: str, search_input: str | None = None,
                            search_text: str | None = None,
                            result_selector: str | None = None,
                            timeout: int = 30000) -> str:
    """
    用 Playwright 执行搜索并获取结果页面

    Args:
        url: 目标网站 URL
        search_input: 搜索框的 CSS 选择器
        search_text: 要搜索的文本
        result_selector: 结果区域的 CSS 选择器
        timeout: 超时时间

    Returns:
        搜索结果页面的 HTML
    """
    page = None
    try:
        page = await BrowserManager.new_page()
        await page.goto(url, wait_until="domcontentloaded", timeout=timeout)

        if search_input and search_text:
            # 填写搜索框
            await page.fill(search_input, search_text)
            await page.press(search_input, "Enter")
            await asyncio.sleep(3)

        if result_selector:
            try:
                await page.wait_for_selector(result_selector, timeout=10000)
            except Exception:
                pass

        content = await page.content()
        return content

    except Exception as e:
        logger.error(f"[浏览器] 搜索失败 {url}: {e}")
        return ""
    finally:
        if page:
            await page.close()
