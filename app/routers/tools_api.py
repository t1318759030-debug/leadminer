"""
工具系统 API 路由
提供工具执行、智能体搜索、任务队列等接口
"""

from fastapi import APIRouter, Request
from pydantic import BaseModel
from typing import Optional
from loguru import logger

from app.tools.registry import registry
from app.tools.executor import ToolExecutor
from app.tools.register import register_all_tools
from app.agents.collaborative_search import CollaborativeSearch
from app.tasks.queue import task_queue, TaskStatus
from app.llm.providers import router as llm_router, LLMMessage, OpenAIProvider, GroqProvider
from app.config import settings
from app.rate_limit import limiter

router = APIRouter()
tool_executor = ToolExecutor(registry)
collaborative_search = CollaborativeSearch()


# --- 请求/响应模型 ---

class ToolExecuteRequest(BaseModel):
    tool_name: str
    params: dict = {}


class ToolExecuteResponse(BaseModel):
    success: bool
    data: Optional[dict] = None
    error: Optional[str] = None
    tool_name: str


class CollaborativeSearchRequest(BaseModel):
    query: str


class CollaborativeSearchResponse(BaseModel):
    query: str
    companies: list[dict]
    agents_used: list[str]
    total_time: float
    count: int


class TaskStatusResponse(BaseModel):
    task_id: str
    status: str
    progress: float
    result: Optional[dict] = None
    error: Optional[str] = None


class LLMChatRequest(BaseModel):
    message: str
    provider: Optional[str] = None
    model: Optional[str] = None


class LLMChatResponse(BaseModel):
    content: str
    provider: str
    model: str


# --- 工具相关 ---

@router.get("/", summary="工具系统概览")
async def tools_overview():
    """获取工具系统概览（工具数量、任务数量、LLM状态）"""
    return {
        "success": True,
        "tools_count": registry.count,
        "tasks_count": len(task_queue.get_all_tasks()),
        "llm_providers": llm_router.available_providers,
    }


@router.get("/tools/list", summary="获取所有可用工具列表")
async def list_tools():
    """获取所有已注册的工具及其类型"""
    tools = []
    for name, tool in registry.get_all().items():
        tools.append({
            "name": name,
            "type": tool.tool_type.value,
            "description": tool.description,
            "llm_definition": tool.to_llm_definition(),
        })
    return {"tools": tools, "count": registry.count}


@router.post("/tools/execute", response_model=ToolExecuteResponse, summary="执行指定工具")
@limiter.limit("10/minute")
async def execute_tool(request: Request, req: ToolExecuteRequest):
    """执行指定工具"""
    result = await tool_executor.execute(req.tool_name, **req.params)
    return ToolExecuteResponse(
        success=result.success,
        data=result.data if result.success else None,
        error=result.error,
        tool_name=result.tool_name,
    )


# --- 智能体搜索 ---

@router.post("/agents/search", response_model=CollaborativeSearchResponse, summary="协作搜索")
async def agent_search(req: CollaborativeSearchRequest):
    """执行多智能体协作搜索"""
    result = await collaborative_search.search(req.query)
    return CollaborativeSearchResponse(
        query=result.query,
        companies=result.companies,
        agents_used=result.agents_used,
        total_time=result.total_time,
        count=len(result.companies),
    )


@router.post("/agents/search/async", summary="异步协作搜索（后台执行）")
async def agent_search_async(req: CollaborativeSearchRequest):
    """提交协作搜索到异步队列"""
    task = await task_queue.submit(
        name=f"协作搜索: {req.query}",
        coro_func=collaborative_search.search,
        query=req.query,
    )
    return {"task_id": task.id, "status": task.status.value, "message": "搜索任务已提交到后台"}


# --- 任务状态 ---

@router.get("/tasks/{task_id}", response_model=TaskStatusResponse, summary="查询任务状态")
async def get_task_status(task_id: str):
    """查询异步任务的状态和结果"""
    task = task_queue.get_task(task_id)
    if not task:
        return {"error": "任务不存在"}

    return TaskStatusResponse(
        task_id=task.id,
        status=task.status.value,
        progress=task.progress,
        result=task.result.to_dict() if task.result and hasattr(task.result, "to_dict") else task.result,
        error=task.error,
    )


@router.get("/tasks", summary="获取所有任务")
async def list_tasks():
    """获取所有任务列表"""
    tasks = task_queue.get_all_tasks()
    return {
        "tasks": [t.to_dict() for t in tasks],
        "count": len(tasks),
    }


# --- LLM 对话 ---

@router.post("/llm/chat", response_model=LLMChatResponse, summary="LLM 对话")
async def llm_chat(req: LLMChatRequest):
    """直接与 LLM 对话"""
    if not llm_router.available_providers:
        return {"error": "没有可用的 LLM 提供商"}

    messages = [LLMMessage(role="user", content=req.message)]
    response = await llm_router.chat(
        messages,
        provider=req.provider,
        model=req.model,
    )

    return LLMChatResponse(
        content=response.content,
        provider=req.provider or llm_router.default_provider,
        model=response.model,
    )


# --- 启动时注册工具 ---

async def on_startup():
    """应用启动时注册 LLM 提供商和启动任务队列"""
    if settings.SCRAPEGRAPH_API_KEY:
        llm_router.register(
            OpenAIProvider(
                api_key=settings.SCRAPEGRAPH_API_KEY,
                base_url=settings.SCRAPEGRAPH_API_BASE,
            ),
            as_default=True,
        )

    if settings.GROQ_API_KEY:
        llm_router.register(GroqProvider(settings.GROQ_API_KEY))

    logger.info(f"LLM 提供商已注册: {llm_router.available_providers}")

    await task_queue.start()
