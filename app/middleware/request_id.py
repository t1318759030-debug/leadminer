"""
请求ID中间件

为每个请求生成唯一ID，支持从上游传入。
将 request_id 注入日志上下文和响应头。
"""

import uuid

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from app.observability import set_request_id, get_request_id


class RequestIDMiddleware(BaseHTTPMiddleware):
    """
    请求ID中间件

    - 优先使用上游传入的 X-Request-ID
    - 未传入时自动生成 UUID4
    - 将 request_id 写入响应头 X-Request-ID
    - 将 request_id 注入日志上下文（通过 ContextVar）
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())

        set_request_id(request_id)

        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response
