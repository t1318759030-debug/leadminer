"""
异步任务队列
借鉴 PentAGI 的 queue/ 设计

功能：
- 提交耗时任务到后台执行
- 查询任务状态和进度
- WebSocket 实时推送（基础版用轮询替代）
- 支持搜索、验证、批量处理等长任务
"""

import asyncio
import time
import uuid
import heapq
from enum import Enum
from typing import Optional, Callable, Any
from dataclasses import dataclass, field
from loguru import logger


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskPriority(int, Enum):
    """任务优先级（数字越小优先级越高）"""
    CRITICAL = 0   # 紧急任务（用户主动触发）
    HIGH = 1       # 高优先级（API 调用）
    NORMAL = 2     # 普通任务（后台搜索）
    LOW = 3        # 低优先级（定时任务）
    BATCH = 4      # 批量任务（批量验证）


@dataclass
class Task:
    """任务对象"""
    id: str
    name: str
    status: TaskStatus = TaskStatus.PENDING
    priority: TaskPriority = TaskPriority.NORMAL
    progress: float = 0.0  # 0-100
    result: Any = None
    error: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "status": self.status.value,
            "priority": self.priority.name if isinstance(self.priority, TaskPriority) else str(self.priority),
            "progress": self.progress,
            "result": self.result,
            "error": self.error,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "metadata": self.metadata,
        }


class TaskQueue:
    """
    异步任务队列（支持优先级）

    参考 PentAGI 的内存异步队列设计：
    - 后台 worker 自动处理任务
    - 支持优先级（CRITICAL > HIGH > NORMAL > LOW > BATCH）
    - 支持进度更新
    - 任务结果缓存
    """

    def __init__(self, max_workers: int = 5, task_ttl: float = 3600):
        self._queue: list = []
        self._lock = asyncio.Lock()
        self._event = asyncio.Event()
        self._tasks: dict[str, Task] = {}
        self._max_workers = max_workers
        self._workers: list[asyncio.Task] = []
        self._running = False
        self._counter = 0
        self._task_ttl = task_ttl

    async def start(self):
        """启动 worker 池"""
        if self._running:
            return

        self._running = True
        for i in range(self._max_workers):
            worker = asyncio.create_task(self._worker_loop(i))
            self._workers.append(worker)

        logger.info(f"任务队列已启动，{self._max_workers} 个 worker")

    async def stop(self):
        """停止 worker 池"""
        self._running = False
        for worker in self._workers:
            worker.cancel()

        await asyncio.gather(*self._workers, return_exceptions=True)
        self._workers.clear()
        logger.info("任务队列已停止")

    async def submit(
        self,
        name: str,
        coro_func: Callable,
        *args,
        priority: TaskPriority = TaskPriority.NORMAL,
        metadata: Optional[dict] = None,
        **kwargs,
    ) -> Task:
        """
        提交任务到队列

        Args:
            name: 任务名称
            coro_func: 异步函数
            *args: 函数参数
            priority: 任务优先级
            metadata: 附加元数据
            **kwargs: 函数关键字参数

        Returns:
            Task: 任务对象
        """
        task_id = str(uuid.uuid4())[:8]
        task = Task(id=task_id, name=name, priority=priority, metadata=metadata or {})
        self._tasks[task_id] = task

        async with self._lock:
            self._counter += 1
            # (priority_value, counter, task_data) - counter 确保 FIFO 同优先级
            heapq.heappush(self._queue, (priority.value, self._counter, (task, coro_func, args, kwargs)))
            self._event.set()

        logger.info(f"任务已提交: {task_id} ({name}) [优先级: {priority.name}]")
        return task

    async def _worker_loop(self, worker_id: int):
        """Worker 循环，持续处理队列中的任务"""
        logger.info(f"Worker {worker_id} 已启动")

        while self._running:
            try:
                async with self._lock:
                    if not self._queue:
                        self._event.clear()

                await self._event.wait()

                async with self._lock:
                    if not self._queue:
                        continue
                    _, _, item = heapq.heappop(self._queue)
                    if not self._queue:
                        self._event.clear()

                task, coro_func, args, kwargs = item
                try:
                    await self._execute_task(task, coro_func, args, kwargs)
                except Exception as e:
                    task.status = TaskStatus.FAILED
                    task.error = str(e)
                    task.finished_at = time.time()
                    logger.error(f"任务失败: {task.id} ({task.name}): {e}")

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Worker {worker_id} 异常: {e}")

    async def _execute_task(
        self,
        task: Task,
        coro_func: Callable,
        args: tuple,
        kwargs: dict,
    ):
        """执行单个任务"""
        task.status = TaskStatus.RUNNING
        task.started_at = time.time()
        logger.info(f"开始执行任务: {task.id} ({task.name})")

        # 注入进度更新回调
        kwargs["_update_progress"] = lambda p: self._update_progress(task.id, p)

        try:
            result = await coro_func(*args, **kwargs)
            task.result = result
            task.status = TaskStatus.COMPLETED
            task.progress = 100.0
            task.finished_at = time.time()
            logger.info(f"任务完成: {task.id} ({task.name})，耗时 {task.finished_at - task.started_at:.2f}s")
        except Exception as e:
            task.status = TaskStatus.FAILED
            task.error = str(e)
            task.finished_at = time.time()
            raise

    def _update_progress(self, task_id: str, progress: float):
        """更新任务进度"""
        task = self._tasks.get(task_id)
        if task and task.status == TaskStatus.RUNNING:
            task.progress = min(max(progress, 0), 100)

    def get_task(self, task_id: str) -> Optional[Task]:
        """查询任务状态"""
        return self._tasks.get(task_id)

    def get_all_tasks(self) -> list[Task]:
        """获取所有任务（按创建时间降序）"""
        self._cleanup_expired()
        return sorted(
            self._tasks.values(),
            key=lambda t: t.created_at,
            reverse=True,
        )

    def _cleanup_expired(self):
        """清理过期的已完成任务"""
        now = time.time()
        expired = [
            tid for tid, task in self._tasks.items()
            if task.finished_at and (now - task.finished_at) > self._task_ttl
        ]
        for tid in expired:
            del self._tasks[tid]
        if expired:
            logger.debug(f"已清理 {len(expired)} 个过期任务")

    def cancel_task(self, task_id: str) -> bool:
        """取消 pending 状态的任务"""
        task = self._tasks.get(task_id)
        if task and task.status == TaskStatus.PENDING:
            task.status = TaskStatus.CANCELLED
            logger.info(f"任务已取消: {task_id}")
            return True
        return False


# 全局任务队列
task_queue = TaskQueue(max_workers=5)
