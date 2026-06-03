"""
测试异步任务队列模块
"""

import pytest
import asyncio
from app.tasks.queue import TaskQueue, Task, TaskStatus, TaskPriority


class TestTask:
    """Task 数据类测试"""

    def test_create_task(self):
        task = Task(id="abc", name="test_task")
        assert task.id == "abc"
        assert task.name == "test_task"
        assert task.status == TaskStatus.PENDING
        assert task.progress == 0.0
        assert task.result is None
        assert task.error is None
        assert task.metadata == {}

    def test_to_dict(self):
        task = Task(id="abc", name="test", status=TaskStatus.COMPLETED, progress=100)
        d = task.to_dict()
        assert d["id"] == "abc"
        assert d["name"] == "test"
        assert d["status"] == "completed"
        assert d["progress"] == 100.0

    def test_task_with_metadata(self):
        task = Task(id="abc", name="test", metadata={"key": "value"})
        assert task.metadata == {"key": "value"}


class TestTaskStatus:
    """TaskStatus 枚举测试"""

    def test_status_values(self):
        assert TaskStatus.PENDING.value == "pending"
        assert TaskStatus.RUNNING.value == "running"
        assert TaskStatus.COMPLETED.value == "completed"
        assert TaskStatus.FAILED.value == "failed"
        assert TaskStatus.CANCELLED.value == "cancelled"


class TestTaskQueue:
    """TaskQueue 测试"""

    @pytest.fixture
    def queue(self):
        return TaskQueue(max_workers=2)

    @pytest.mark.asyncio
    async def test_submit_task(self, queue):
        async def dummy_task(_update_progress=None):
            return "done"

        await queue.start()
        try:
            task = await queue.submit(name="dummy", coro_func=dummy_task)
            assert task.name == "dummy"
            assert task.status in (TaskStatus.PENDING, TaskStatus.RUNNING, TaskStatus.COMPLETED)
        finally:
            await queue.stop()

    @pytest.mark.asyncio
    async def test_successful_task(self, queue):
        async def success_task(x=10, _update_progress=None):
            return x * 2

        await queue.start()
        try:
            task = await queue.submit(name="multiply", coro_func=success_task, x=5)
            # 等待任务完成
            for _ in range(20):
                await asyncio.sleep(0.1)
                t = queue.get_task(task.id)
                if t and t.status == TaskStatus.COMPLETED:
                    break

            assert task.status == TaskStatus.COMPLETED
            assert task.result == 10
            assert task.progress == 100.0
        finally:
            await queue.stop()

    @pytest.mark.asyncio
    async def test_failed_task(self, queue):
        async def failing_task(_update_progress=None):
            raise ValueError("boom")

        await queue.start()
        try:
            task = await queue.submit(name="fail", coro_func=failing_task)
            for _ in range(20):
                await asyncio.sleep(0.1)
                t = queue.get_task(task.id)
                if t and t.status == TaskStatus.FAILED:
                    break

            assert task.status == TaskStatus.FAILED
            assert "boom" in task.error
        finally:
            await queue.stop()

    @pytest.mark.asyncio
    async def test_get_task(self, queue):
        async def dummy(_update_progress=None):
            return "ok"

        await queue.start()
        try:
            task = await queue.submit(name="dummy", coro_func=dummy)
            retrieved = queue.get_task(task.id)
            assert retrieved is task
            assert queue.get_task("nonexistent") is None
        finally:
            await queue.stop()

    @pytest.mark.asyncio
    async def test_get_all_tasks(self, queue):
        async def dummy(_update_progress=None):
            await asyncio.sleep(0.5)
            return "ok"

        await queue.start()
        try:
            task1 = await queue.submit(name="task1", coro_func=dummy)
            task2 = await queue.submit(name="task2", coro_func=dummy)
            tasks = queue.get_all_tasks()
            assert len(tasks) >= 2
            task_ids = [t.id for t in tasks]
            assert task1.id in task_ids
            assert task2.id in task_ids
        finally:
            await queue.stop()

    @pytest.mark.asyncio
    async def test_progress_update(self, queue):
        async def progress_task(_update_progress=None):
            if _update_progress:
                _update_progress(50)
            await asyncio.sleep(0.1)
            if _update_progress:
                _update_progress(100)
            return "done"

        await queue.start()
        try:
            task = await queue.submit(name="progress", coro_func=progress_task)
            for _ in range(20):
                await asyncio.sleep(0.1)
                t = queue.get_task(task.id)
                if t and t.status == TaskStatus.COMPLETED:
                    break

            assert task.status == TaskStatus.COMPLETED
            assert task.progress == 100.0
        finally:
            await queue.stop()

    @pytest.mark.asyncio
    async def test_start_stop(self, queue):
        await queue.start()
        assert queue._running is True
        assert len(queue._workers) == 2
        await queue.stop()
        assert queue._running is False


class TestTaskPriority:
    """TaskPriority 枚举测试"""

    @pytest.fixture
    def queue(self):
        return TaskQueue(max_workers=2)

    def test_priority_values(self):
        assert TaskPriority.CRITICAL.value == 0
        assert TaskPriority.HIGH.value == 1
        assert TaskPriority.NORMAL.value == 2
        assert TaskPriority.LOW.value == 3
        assert TaskPriority.BATCH.value == 4

    def test_priority_order(self):
        """数字越小优先级越高"""
        assert TaskPriority.CRITICAL < TaskPriority.HIGH < TaskPriority.NORMAL

    @pytest.mark.asyncio
    async def test_submit_with_priority(self, queue):
        results = []

        async def slow_task(label, _update_progress=None):
            await asyncio.sleep(0.2)
            results.append(label)
            return label

        await queue.start()
        try:
            # 先提交一个低优先级的慢任务占住 worker
            low_task = await queue.submit(name="low", coro_func=slow_task, priority=TaskPriority.LOW)
            await asyncio.sleep(0.05)  # 让 worker 开始处理

            # 再提交一个高优先级任务
            critical_task = await queue.submit(name="critical", coro_func=slow_task, priority=TaskPriority.CRITICAL)

            # 验证任务已提交且优先级正确
            assert critical_task.priority == TaskPriority.CRITICAL
            assert low_task.priority == TaskPriority.LOW
        finally:
            await queue.stop()

    def test_task_to_dict_includes_priority(self):
        task = Task(id="abc", name="test", priority=TaskPriority.HIGH)
        d = task.to_dict()
        assert d["priority"] == "HIGH"

    @pytest.mark.asyncio
    async def test_cancel_task(self, queue):
        async def dummy(_update_progress=None):
            await asyncio.sleep(10)
            return "done"

        # 不启动 worker，让任务保持在 pending 状态
        task = await queue.submit(name="cancel_me", coro_func=dummy)
        assert task.status == TaskStatus.PENDING

        cancelled = queue.cancel_task(task.id)
        assert cancelled is True
        assert task.status == TaskStatus.CANCELLED

        # 已取消的任务不能再次取消
        cancelled_again = queue.cancel_task(task.id)
        assert cancelled_again is False

    @pytest.mark.asyncio
    async def test_cancel_running_task(self, queue):
        async def dummy(_update_progress=None):
            await asyncio.sleep(10)
            return "done"

        await queue.start()
        try:
            task = await queue.submit(name="running_task", coro_func=dummy)
            await asyncio.sleep(0.1)

            # running 状态的任务不能被 cancel
            if task.status == TaskStatus.RUNNING:
                cancelled = queue.cancel_task(task.id)
                assert cancelled is False
        finally:
            await queue.stop()
