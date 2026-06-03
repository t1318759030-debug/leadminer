"""
浏览器工具（激活现有但未使用的 Playwright 组件）
模仿 PentAGI 的 browser.go 设计

功能：
- 打开网页并提取内容（支持 JS 渲染）
- 自动截图
- 提取页面链接
- 绕过反爬机制
"""

from typing import Optional
from loguru import logger

try:
    from playwright.async_api import async_playwright
    HAS_PLAYWRIGHT = True
except ImportError:
    async_playwright = None
    HAS_PLAYWRIGHT = False

from app.tools.base import BaseTool, ToolResult, ToolType
from app.config import settings


class BrowserTool(BaseTool):
    """
    Playwright 浏览器工具

    参考 PentAGI 的 browser.go：
    - 通过 Playwright 打开网页
    - 提取页面内容（文本/markdown）
    - 可选截图
    - 提取页面链接
    """

    name = "browser"
    description = "打开浏览器查看网页，提取内容和链接。支持 JS 渲染页面，可用于获取动态内容和截图。"
    tool_type = ToolType.SEARCH_NETWORK

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "网页URL"},
                "extract_links": {"type": "boolean", "description": "是否提取链接", "default": False},
                "screenshot": {"type": "boolean", "description": "是否截图", "default": False},
                "wait_selector": {"type": "string", "description": "等待特定元素出现的CSS选择器"},
            },
            "required": ["url"],
        }

    async def execute(
        self,
        url: str,
        extract_links: bool = False,
        screenshot: bool = False,
        wait_selector: Optional[str] = None,
        **kwargs,
    ) -> ToolResult:
        """打开网页并提取内容"""
        if not HAS_PLAYWRIGHT:
            return ToolResult(
                success=False,
                error="Playwright 未安装，请运行: pip install playwright && playwright install chromium",
            )

        result_data: dict = {"url": url}

        try:
            async with async_playwright() as pw:
                browser = await pw.chromium.launch(headless=True)
                context = await browser.new_context(
                    user_agent=settings.USER_AGENT,
                    viewport={"width": 1920, "height": 1080},
                )
                page = await context.new_page()

                # 导航到页面
                response = await page.goto(url, wait_until="networkidle", timeout=30000)
                result_data["status_code"] = response.status

                # 等待特定元素（如果有）
                if wait_selector:
                    try:
                        await page.wait_for_selector(wait_selector, timeout=10000)
                    except Exception as e:
                        logger.warning(f"等待元素失败: {e}")

                # 提取文本内容
                text_content = await page.evaluate("() => document.body.innerText")
                result_data["text_content"] = text_content[:5000]  # 限制长度

                # 提取标题
                title = await page.title()
                result_data["title"] = title

                # 提取链接
                if extract_links:
                    links = await page.evaluate("""() => {
                        return Array.from(document.querySelectorAll('a[href]')).map(a => ({
                            text: a.innerText.trim(),
                            href: a.href
                        })).filter(l => l.href.startsWith('http'))
                    }""")
                    result_data["links"] = links[:50]  # 最多 50 个链接

                # 截图
                if screenshot:
                    import base64
                    screenshot_bytes = await page.screenshot(full_page=True)
                    result_data["screenshot_base64"] = base64.b64encode(screenshot_bytes).decode("ascii")

                await browser.close()

            return ToolResult(success=True, data=result_data)

        except Exception as e:
            logger.error(f"浏览器操作失败: {e}")
            return ToolResult(success=False, error=str(e))
