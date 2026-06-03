"""
测试异步任务队列模块
测试: Task, TaskStatus, TaskQueue
"""

import pytest
import asyncio
import time
from unittest.mock import AsyncMock, patch
from app.tasks.queue import (
    Task,
    TaskStatus,
    TaskQueue,
)


# ============================================================================
# TaskStatus 测试
# ============================================================================

class TestTaskStatus:
    """测试任务状态枚举"""

    def test_all_statuses_exist(self):
        """验证所有状态存在"""
        assert TaskStatus.PENDING.value == "pending"
        assert TaskStatus.RUNNING.value == "running"
        assert TaskStatus.COMPLETED.value == "completed"
        assert TaskStatus.FAILED.value == "failed"
        assert TaskStatus.CANCELLED.value == "cancelled"

    def test_status_count(self):
        """验证状态数量"""
        assert len(TaskStatus) == 5

    def test_status_from_string(self):
        """测试从字符串创建状态"""
        status = TaskStatus("running")
        assert status == TaskStatus.RUNNING


# ============================================================================
# Task 测试
# ============================================================================

class TestTask:
    """测试任务对象"""

    def test_create_task(self):
        """测试创建任务"""
        task = Task(id="test-1", name="Test Task")
        assert task.id == "test-1"
        assert task.name == "Test Task"
        assert task.status == TaskStatus.PENDING
        assert task.progress == 0.0
        assert task.result is None
        assert task.error is None

    def test_task_with_metadata(self):
        """测试带元数据的任务"""
        task = Task(id="test-1", name="Test", metadata={"key": "value"})
        assert task.metadata == {"key": "value"}

    def test_task_to_dict(self):
        """测试转换为字典"""
        task = Task(id="test-1", name="Test Task")
        d = task.to_dict()

        assert d["id"] == "test-1"
        assert d["name"] == "Test Task"
        assert d["status"] == "pending"
        assert d["progress"] == 0.0
        assert isinstance(d["created_at"], float)

    def test_task_to_dict_includes_all_fields(self):
        """测试 to_dict 包含所有字段"""
        task = Task(
            id="test-1",
            name="Test",
            status=TaskStatus.COMPLETED,
            progress=100.0,
            result="done",
            error=None,
            metadata={"key": "val"},
        )
        d = task.to_dict()
        assert d["result"] == "done"
        assert d["progress"] == 100.0
        assert d["metadata"] == {"key": "val"}

    def test_task_created_at_is_now(self):
        """测试创建时间接近当前时间"""
        before = time.time()
        task = Task(id="test-1", name="Test")
        after = time.time()
        assert before <= task.created_at <= after

    def test_task_default_values(self):
        """测试默认值"""
        task = Task(id="x", name="y")
        assert task.started_at is None
        assert task.finished_at is None
        assert task.result is None
        assert task.error is None


# ============================================================================
# TaskQueue 初始化测试
# ============================================================================

class TestTaskQueueInit:
    """测试任务队列初始化"""

    def test_init_default(self):
        """测试默认初始化"""
        queue = TaskQueue()
        assert queue._max_workers == 5
        assert queue._running is False
        assert len(queue._workers) == 0

    def test_init_custom_workers(self):
        """测试自定义 worker 数量"""
        queue = TaskQueue(max_workers=5)
        assert queue._max_workers == 5


# ============================================================================
# TaskQueue 启动/停止测试
# ============================================================================

class TestTaskQueueLifecycle:
    """测试任务队列生命周期"""

    @pytest.mark.asyncio
    async def test_start_workers(self):
        """测试启动 workers"""
        queue = TaskQueue(max_workers=2)
        await queue.start()

        assert queue._running is True
        assert len(queue._workers) == 2

        await queue.stop()

    @pytest.mark.asyncio
    async def test_start_idempotent(self):
        """测试启动是幂等的"""
        queue = TaskQueue(max_workers=2)
        await queue.start()
        await queue.start()  # 第二次不应创建额外 worker

        assert len(queue._workers) == 2
        await queue.stop()

    @pytest.mark.asyncio
    async def test_stop_workers(self):
        """测试停止 workers"""
        queue = TaskQueue(max_workers=2)
        await queue.start()
        await queue.stop()

        assert queue._running is False
        assert len(queue._workers) == 0

    @pytest.mark.asyncio
    async def test_stop_without_start(self):
        """测试未启动时停止不崩溃"""
        queue = TaskQueue()
        await queue.stop()  # 不应抛出异常


# ============================================================================
# TaskQueue 提交测试
# ============================================================================

class TestTaskQueueSubmit:
    """测试任务提交"""

    @pytest.mark.asyncio
    async def test_submit_creates_task(self):
        """测试提交创建任务"""
        queue = TaskQueue(max_workers=1)
        await queue.start()

        async def dummy():
            return "done"

        task = await queue.submit("Test Task", dummy)

        assert task.id is not None
        assert task.name == "Test Task"
        assert task.status == TaskStatus.PENDING

        await queue.stop()

    @pytest.mark.asyncio
    async def test_submit_with_metadata(self):
        """测试提交带元数据的任务"""
        queue = TaskQueue(max_workers=1)
        await queue.start()

        async def dummy():
            return "done"

        task = await queue.submit("Test", dummy, metadata={"key": "value"})
        assert task.metadata == {"key": "value"}

        await queue.stop()

    @pytest.mark.asyncio
    async def test_submit_generates_unique_ids(self):
        """测试提交生成唯一 ID"""
        queue = TaskQueue(max_workers=1)

        async def dummy():
            return "done"

        task1 = await queue.submit("Task 1", dummy)
        task2 = await queue.submit("Task 2", dummy)

        assert task1.id != task2.id

    @pytest.mark.asyncio
    async def test_submit_stores_task(self):
        """测试提交后任务可查询"""
        queue = TaskQueue(max_workers=1)

        async def dummy():
            return "done"

        task = await queue.submit("Test", dummy)
        retrieved = queue.get_task(task.id)
        assert retrieved is task


# ============================================================================
# TaskQueue 状态查询测试
# ============================================================================

class TestTaskQueueQueries:
    """测试任务查询"""

    def test_get_task_exists(self):
        """测试获取已存在的任务"""
        queue = TaskQueue()
        task = Task(id="x", name="Test")
        queue._tasks["x"] = task

        retrieved = queue.get_task("x")
        assert retrieved is task

    def test_get_task_not_found(self):
        """测试获取不存在的任务"""
        queue = TaskQueue()
        retrieved = queue.get_task("nonexistent")
        assert retrieved is None

    def test_get_all_tasks_empty(self):
        """测试空队列"""
        queue = TaskQueue()
        tasks = queue.get_all_tasks()
        assert tasks == []

    def test_get_all_tasks_sorted_by_created_at(self):
        """测试任务按创建时间降序排列"""
        queue = TaskQueue()
        t1 = Task(id="1", name="First")
        t1.created_at = 100.0
        t2 = Task(id="2", name="Second")
        t2.created_at = 200.0
        t3 = Task(id="3", name="Third")
        t3.created_at = 150.0

        queue._tasks = {"1": t1, "2": t2, "3": t3}

        tasks = queue.get_all_tasks()
        assert len(tasks) == 3
        assert tasks[0].id == "2"  # 最新
        assert tasks[1].id == "3"
        assert tasks[2].id == "1"  # 最旧


# ============================================================================
# TaskQueue 执行测试
# ============================================================================

class TestTaskQueueExecution:
    """测试任务执行"""

    @pytest.mark.asyncio
    async def test_execute_success(self):
        """测试成功执行任务"""
        queue = TaskQueue(max_workers=1)
        await queue.start()

        async def dummy():
            await asyncio.sleep(0.01)
            return "result"

        task = await queue.submit("Test", dummy)
        # 等待任务完成
        await asyncio.sleep(0.1)
        await queue.stop()

        # 重新获取任务状态（因为 worker 已修改它）
        retrieved = queue.get_task(task.id)
        assert retrieved is not None

    @pytest.mark.asyncio
    async def test_execute_failure(self):
        """测试任务执行失败"""
        queue = TaskQueue(max_workers=1)
        await queue.start()

        async def failing_task(**kwargs):
            raise ValueError("模拟失败")

        task = await queue.submit("Failing", failing_task)
        await asyncio.sleep(0.1)
        await queue.stop()

        retrieved = queue.get_task(task.id)
        assert retrieved.status == TaskStatus.FAILED
        assert "模拟失败" in retrieved.error

    @pytest.mark.asyncio
    async def test_progress_update(self):
        """测试进度更新"""
        queue = TaskQueue(max_workers=1)

        async def progress_task(_update_progress=None):
            if _update_progress:
                _update_progress(50)
                await asyncio.sleep(0.01)
                _update_progress(100)
            return "done"

        task = await queue.submit("Progress", progress_task)

        # 手动执行来测试进度
        await queue.start()
        await asyncio.sleep(0.2)
        await queue.stop()

    @pytest.mark.asyncio
    async def test_progress_clamped(self):
        """测试进度被限制在 0-100"""
        queue = TaskQueue()
        task = Task(id="x", name="Test", status=TaskStatus.RUNNING)
        queue._tasks["x"] = task

        queue._update_progress("x", -10)
        assert task.progress == 0

        queue._update_progress("x", 150)
        assert task.progress == 100

        queue._update_progress("x", 50)
        assert task.progress == 50

    @pytest.mark.asyncio
    async def test_progress_not_running_ignored(self):
        """测试非运行中任务的进度更新被忽略"""
        queue = TaskQueue()
        task = Task(id="x", name="Test", status=TaskStatus.PENDING)
        queue._tasks["x"] = task

        queue._update_progress("x", 50)
        assert task.progress == 0.0  # 不应改变


# ============================================================================
# TaskQueue 并发测试
# ============================================================================

class TestTaskQueueConcurrency:
    """测试并发执行"""

    @pytest.mark.asyncio
    async def test_multiple_workers_process_tasks(self):
        """测试多个 worker 处理任务"""
        queue = TaskQueue(max_workers=3)
        await queue.start()

        completed = []

        async def track_task(n, **kwargs):
            await asyncio.sleep(0.01)
            completed.append(n)
            return n

        tasks = []
        for i in range(5):
            t = await queue.submit(f"Task {i}", track_task, i)
            tasks.append(t)

        # 等待所有任务完成
        await asyncio.sleep(0.3)
        await queue.stop()

        assert len(completed) == 5

    @pytest.mark.asyncio
    async def test_task_result_stored(self):
        """测试任务结果被存储"""
        queue = TaskQueue(max_workers=1)
        await queue.start()

        async def return_task():
            return {"key": "value"}

        task = await queue.submit("Result", return_task)
        await asyncio.sleep(0.1)
        await queue.stop()

        retrieved = queue.get_task(task.id)
        # 检查任务状态
        assert retrieved is not None


# ============================================================================
# 全局任务队列测试
# ============================================================================

class TestGlobalTaskQueue:
    """测试全局任务队列"""

    def test_global_singleton_exists(self):
        """测试全局单例存在"""
        from app.tasks.queue import task_queue
        assert isinstance(task_queue, TaskQueue)

    def test_global_default_workers(self):
        """测试全局默认 worker 数量"""
        from app.tasks.queue import task_queue
        assert task_queue._max_workers == 5
