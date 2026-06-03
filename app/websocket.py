"""
WebSocket 实时推送服务
支持搜索进度推送、任务状态通知、实时数据更新
"""
import asyncio
import json
import time
from typing import Any
from fastapi import WebSocket, WebSocketDisconnect
from loguru import logger


class ConnectionManager:
    """WebSocket 连接管理器"""

    def __init__(self):
        self._connections: dict[str, list[WebSocket]] = {}
        self._user_connections: dict[str, list[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, channel: str, user_id: str = "anonymous"):
        await websocket.accept()
        self._connections.setdefault(channel, []).append(websocket)
        self._user_connections.setdefault(user_id, []).append(websocket)
        logger.info(f"WebSocket 连接已建立: channel={channel}, user={user_id}")

    def disconnect(self, websocket: WebSocket, channel: str, user_id: str = "anonymous"):
        if channel in self._connections:
            self._connections[channel] = [ws for ws in self._connections[channel] if ws != websocket]
        if user_id in self._user_connections:
            self._user_connections[user_id] = [ws for ws in self._user_connections[user_id] if ws != websocket]

    async def broadcast(self, channel: str, message: dict):
        if channel not in self._connections:
            return
        dead = []
        for ws in self._connections[channel]:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._connections[channel].remove(ws)

    async def send_to_user(self, user_id: str, message: dict):
        if user_id not in self._user_connections:
            return
        dead = []
        for ws in self._user_connections[user_id]:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._user_connections[user_id].remove(ws)

    async def broadcast_all(self, message: dict):
        for channel in self._connections:
            await self.broadcast(channel, message)

    @property
    def active_connections(self) -> int:
        return sum(len(conns) for conns in self._connections.values())


# 全局连接管理器
ws_manager = ConnectionManager()


def register_websocket_routes(app):
    """注册 WebSocket 路由"""

    @app.websocket("/ws/search/{task_id}")
    async def search_progress(websocket: WebSocket, task_id: str):
        await ws_manager.connect(websocket, f"search:{task_id}")
        try:
            while True:
                data = await websocket.receive_text()
                if data == "ping":
                    await websocket.send_json({"type": "pong"})
        except WebSocketDisconnect:
            ws_manager.disconnect(websocket, f"search:{task_id}")

    @app.websocket("/ws/notifications")
    async def notifications(websocket: WebSocket):
        await ws_manager.connect(websocket, "notifications")
        try:
            while True:
                data = await websocket.receive_text()
                if data == "ping":
                    await websocket.send_json({"type": "pong"})
        except WebSocketDisconnect:
            ws_manager.disconnect(websocket, "notifications")

    @app.websocket("/ws/tasks")
    async def task_status(websocket: WebSocket):
        await ws_manager.connect(websocket, "tasks")
        try:
            while True:
                data = await websocket.receive_text()
                if data == "ping":
                    await websocket.send_json({"type": "pong"})
        except WebSocketDisconnect:
            ws_manager.disconnect(websocket, "tasks")

    @app.get("/api/ws/stats")
    async def websocket_stats():
        return {
            "active_connections": ws_manager.active_connections,
            "channels": list(ws_manager._connections.keys()),
        }
