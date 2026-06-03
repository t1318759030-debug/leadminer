"""
可观测性集成
借鉴 PentAGI 的 observability/ 设计（OpenTelemetry + Langfuse）

轻量方案：
- 使用 Langfuse Python SDK 记录 LLM 调用和搜索步骤
- 每个搜索操作创建 trace，子步骤创建 span
- 自动记录耗时、token 数、成本估算
- 不需要完整 OTEL 栈，Python SDK 直连即可

v2.1 升级：
- 集成 Prometheus 指标记录
- 结构化 JSON 日志格式
- Trace ID 传播
- 性能基线记录
"""

import time
import json
import uuid
import statistics
from typing import Optional
from contextlib import contextmanager
from contextvars import ContextVar
from loguru import logger


_request_id_var: ContextVar[str] = ContextVar("request_id", default="")
_trace_id_var: ContextVar[str] = ContextVar("trace_id", default="")


def set_request_id(request_id: str) -> None:
    _request_id_var.set(request_id)


def get_request_id() -> str:
    return _request_id_var.get()


def set_trace_id(trace_id: str) -> None:
    _trace_id_var.set(trace_id)


def get_trace_id() -> str:
    return _trace_id_var.get()


def _log_enricher(message: dict) -> None:
    """loguru 日志增强器：注入 request_id 和 trace_id"""
    request_id = _request_id_var.get("")
    trace_id = _trace_id_var.get("")
    if request_id:
        message["request_id"] = request_id
    if trace_id:
        message["trace_id"] = trace_id


logger = logger.patch(_log_enricher)


def setup_structured_logging(json_format: bool = False) -> None:
    """配置结构化日志

    Args:
        json_format: 是否使用 JSON 格式输出日志，生产环境建议开启
    """
    import sys
    from loguru import logger as _logger

    _logger.remove()

    if json_format:
        _logger.add(
            sys.stderr,
            format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level:<8} | {name}:{function}:{line} | {message}",
            serialize=True,
        )
    else:
        _logger.add(
            sys.stderr,
            format=(
                "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
                "<level>{level:<8}</level> | "
                "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
                "{extra} | "
                "<level>{message}</level>"
            ),
        )


class ObservableSpan:
    """可观测性 span（轻量版，不需要 Langfuse SDK 也能工作）"""

    def __init__(self, name: str, parent: Optional["ObservableSpan"] = None):
        self.name = name
        self.parent = parent
        self.start_time = time.monotonic()
        self.end_time: Optional[float] = None
        self.metadata: dict = {}
        self.output: Optional[dict] = None
        self.error: Optional[str] = None
        self.children: list["ObservableSpan"] = []

    def update(self, **kwargs) -> None:
        self.metadata.update(kwargs)

    def end(self, output: Optional[dict] = None, error: Optional[str] = None) -> None:
        self.end_time = time.monotonic()
        self.output = output
        self.error = error
        if self.parent:
            self.parent.children.append(self)

        try:
            from app.metrics import record_search, record_llm_call
            span_type = self.metadata.get("type", "")
            if span_type == "search" and "platform" in self.metadata:
                status = "error" if error else "success"
                record_search(platform=self.metadata["platform"], status=status)
            elif span_type == "llm" and "provider" in self.metadata:
                status = "error" if error else "success"
                prompt_tokens = self.metadata.get("prompt_tokens", 0)
                completion_tokens = self.metadata.get("completion_tokens", 0)
                record_llm_call(
                    provider=self.metadata["provider"],
                    model=self.metadata.get("model", "unknown"),
                    status=status,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                )
        except Exception:
            pass

    @property
    def duration(self) -> float:
        if self.end_time is None:
            return time.monotonic() - self.start_time
        return self.end_time - self.start_time

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "duration": round(self.duration, 3),
            "metadata": self.metadata,
            "error": self.error,
            "children": [c.to_dict() for c in self.children],
        }


class ObservableTrace:
    """可观测性 trace（跟踪一次完整操作的 span 树）"""

    def __init__(self, name: str, metadata: Optional[dict] = None, trace_id: Optional[str] = None):
        self.name = name
        self.metadata = metadata or {}
        self.trace_id = trace_id or str(uuid.uuid4())
        self.root_span = ObservableSpan(name)
        self._current_span = self.root_span

        set_trace_id(self.trace_id)

    def span(self, name: str) -> ObservableSpan:
        span = ObservableSpan(name, parent=self._current_span)
        self._current_span = span
        return span

    @contextmanager
    def track(self, name: str, **metadata):
        span = self.span(name)
        span.update(**metadata)
        try:
            yield span
        except Exception as e:
            span.end(error=str(e))
            raise
        else:
            span.end()

    def summary(self) -> dict:
        return {
            "trace": self.name,
            "trace_id": self.trace_id,
            "metadata": self.metadata,
            "total_duration": round(self.root_span.duration, 3),
            "spans": self.root_span.to_dict(),
        }

    def to_langfuse(self) -> Optional[dict]:
        try:
            from langfuse import Langfuse
        except ImportError:
            logger.debug("Langfuse SDK 未安装，跳过导出")
            return None

        return self.summary()


class PerformanceBaseline:
    """性能基线记录器

    记录关键操作的耗时分布，用于检测性能退化。
    """

    def __init__(self, max_samples: int = 1000) -> None:
        self._samples: dict[str, list[float]] = {}
        self._max_samples = max_samples

    def record(self, operation: str, duration: float) -> None:
        if operation not in self._samples:
            self._samples[operation] = []
        samples = self._samples[operation]
        samples.append(duration)
        if len(samples) > self._max_samples:
            samples.pop(0)

    def get_baseline(self, operation: str) -> Optional[dict]:
        samples = self._samples.get(operation)
        if not samples or len(samples) < 3:
            return None
        return {
            "operation": operation,
            "sample_count": len(samples),
            "p50": round(statistics.median(samples), 3),
            "p95": round(sorted(samples)[int(len(samples) * 0.95)], 3),
            "p99": round(sorted(samples)[int(len(samples) * 0.99)], 3),
            "avg": round(statistics.mean(samples), 3),
            "max": round(max(samples), 3),
        }

    def check_regression(self, operation: str, duration: float, threshold_pct: float = 50.0) -> Optional[dict]:
        """检测性能退化

        Args:
            operation: 操作名称
            duration: 本次耗时
            threshold_pct: 退化阈值百分比

        Returns:
            退化信息字典，无退化返回 None
        """
        baseline = self.get_baseline(operation)
        if baseline is None:
            return None
        p95 = baseline["p95"]
        if p95 > 0 and duration > p95 * (1 + threshold_pct / 100):
            return {
                "operation": operation,
                "current_duration": round(duration, 3),
                "baseline_p95": p95,
                "regression_pct": round((duration - p95) / p95 * 100, 1),
            }
        return None


class ObservabilityService:
    """
    可观测性服务

    参考 PentAGI 的 observability/obs.go：
    - 自动记录搜索步骤、LLM 调用、工具执行
    - 支持 Langfuse 导出
    - 本地 trace 存储（最近 N 条）
    - Prometheus 指标集成
    - 性能基线检测
    """

    def __init__(self, max_traces: int = 100) -> None:
        self._traces: list[ObservableTrace] = []
        self._max_traces = max_traces
        self.baseline = PerformanceBaseline()

    def start_trace(self, name: str, **metadata) -> ObservableTrace:
        trace = ObservableTrace(name, metadata)
        self._traces.append(trace)
        if len(self._traces) > self._max_traces:
            self._traces.pop(0)
        return trace

    def get_recent_traces(self, limit: int = 10) -> list[dict]:
        return [t.summary() for t in self._traces[-limit:]]

    def get_stats(self) -> dict:
        if not self._traces:
            return {"total_traces": 0}

        total_duration = sum(t.root_span.duration for t in self._traces)
        errors = sum(1 for t in self._traces if t.root_span.error)

        return {
            "total_traces": len(self._traces),
            "avg_duration": round(total_duration / len(self._traces), 3),
            "error_rate": round(errors / len(self._traces) * 100, 1),
            "success_rate": round((len(self._traces) - errors) / len(self._traces) * 100, 1),
        }

    def record_performance(self, operation: str, duration: float) -> None:
        """记录性能数据并检测退化"""
        self.baseline.record(operation, duration)
        regression = self.baseline.check_regression(operation, duration)
        if regression:
            logger.warning(
                f"性能退化检测: {regression['operation']} | "
                f"当前={regression['current_duration']}s | "
                f"基线P95={regression['baseline_p95']}s | "
                f"退化={regression['regression_pct']}%"
            )


observability = ObservabilityService()
