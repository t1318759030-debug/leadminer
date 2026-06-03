"""
Prometheus 指标定义

导入失败时静默降级，不影响主流程运行。
所有指标通过 /metrics 端点暴露给 Prometheus 采集。
"""

from typing import Optional

try:
    from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
    PROMETHEUS_AVAILABLE = True
except ImportError:
    PROMETHEUS_AVAILABLE = False


class _NoopMetric:
    """Prometheus 不可用时的空操作指标，所有方法调用均安全忽略"""

    def labels(self, *args, **kwargs) -> "_NoopMetric":
        return self

    def inc(self, *args, **kwargs) -> None:
        pass

    def dec(self, *args, **kwargs) -> None:
        pass

    def observe(self, *args, **kwargs) -> None:
        pass

    def set(self, *args, **kwargs) -> None:
        pass

    def time(self) -> "_NoopTimer":
        return _NoopTimer()


class _NoopTimer:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


def _counter(name: str, documentation: str, labelnames: tuple[str, ...] = ()) -> Counter | _NoopMetric:
    if PROMETHEUS_AVAILABLE:
        return Counter(name, documentation, labelnames=labelnames)
    return _NoopMetric()


def _histogram(name: str, documentation: str, labelnames: tuple[str, ...] = (), buckets: Optional[tuple] = None) -> Histogram | _NoopMetric:
    if PROMETHEUS_AVAILABLE:
        kwargs: dict = {"name": name, "documentation": documentation, "labelnames": labelnames}
        if buckets is not None:
            kwargs["buckets"] = buckets
        return Histogram(**kwargs)
    return _NoopMetric()


def _gauge(name: str, documentation: str, labelnames: tuple[str, ...] = ()) -> Gauge | _NoopMetric:
    if PROMETHEUS_AVAILABLE:
        return Gauge(name, documentation, labelnames=labelnames)
    return _NoopMetric()


REQUEST_COUNT = _counter(
    "http_requests_total",
    "HTTP 请求总数",
    labelnames=("method", "endpoint", "status"),
)

REQUEST_DURATION = _histogram(
    "http_request_duration_seconds",
    "HTTP 请求耗时分布",
    labelnames=("method", "endpoint"),
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0),
)

SEARCH_COUNT = _counter(
    "search_requests_total",
    "搜索请求总数",
    labelnames=("platform", "status"),
)

ACTIVE_SCRAPERS = _gauge(
    "active_scrapers",
    "当前活跃爬虫数量",
)

DB_POOL_USAGE = _gauge(
    "db_pool_usage",
    "数据库连接池使用率",
    labelnames=("state",),
)

LLM_CALL_COUNT = _counter(
    "llm_calls_total",
    "LLM 调用总数",
    labelnames=("provider", "model", "status"),
)

LLM_TOKEN_USAGE = _counter(
    "llm_tokens_total",
    "LLM Token 使用量",
    labelnames=("provider", "model", "type"),
)


def get_metrics_output() -> tuple[bytes, str]:
    """生成 Prometheus 采集格式的指标数据

    Returns:
        (指标字节数据, Content-Type)
    """
    if PROMETHEUS_AVAILABLE:
        return generate_latest(), CONTENT_TYPE_LATEST
    return b"# prometheus_client not installed\n", "text/plain; version=0.0.4"


def record_request(method: str, endpoint: str, status: int, duration: float) -> None:
    """记录 HTTP 请求指标"""
    REQUEST_COUNT.labels(method=method, endpoint=endpoint, status=str(status)).inc()
    REQUEST_DURATION.labels(method=method, endpoint=endpoint).observe(duration)


def record_search(platform: str, status: str) -> None:
    """记录搜索指标"""
    SEARCH_COUNT.labels(platform=platform, status=status).inc()


def record_llm_call(provider: str, model: str, status: str, prompt_tokens: int = 0, completion_tokens: int = 0) -> None:
    """记录 LLM 调用指标"""
    LLM_CALL_COUNT.labels(provider=provider, model=model, status=status).inc()
    if prompt_tokens > 0:
        LLM_TOKEN_USAGE.labels(provider=provider, model=model, type="prompt").inc(prompt_tokens)
    if completion_tokens > 0:
        LLM_TOKEN_USAGE.labels(provider=provider, model=model, type="completion").inc(completion_tokens)


def update_db_pool_metrics(checked_in: int, checked_out: int, overflow: int, pool_size: int) -> None:
    """更新数据库连接池指标"""
    DB_POOL_USAGE.labels(state="checked_in").set(checked_in)
    DB_POOL_USAGE.labels(state="checked_out").set(checked_out)
    DB_POOL_USAGE.labels(state="overflow").set(overflow)
    DB_POOL_USAGE.labels(state="pool_size").set(pool_size)
