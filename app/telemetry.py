"""
OpenTelemetry 分布式追踪
自动追踪 HTTP 请求、数据库查询、LLM 调用
"""
from loguru import logger


def setup_telemetry(app=None):
    """配置 OpenTelemetry（优雅降级：依赖不存在时跳过）"""
    try:
        from opentelemetry import trace
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
        from opentelemetry.sdk.resources import Resource, SERVICE_NAME
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

        resource = Resource.create({
            SERVICE_NAME: "leadminer",
            "service.version": "3.0.0",
            "deployment.environment": "production",
        })

        provider = TracerProvider(resource=resource)

        try:
            from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
            import os
            otlp_endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
            if otlp_endpoint:
                exporter = OTLPSpanExporter(endpoint=otlp_endpoint)
                provider.add_span_processor(BatchSpanProcessor(exporter))
                logger.info(f"OpenTelemetry OTLP exporter 已配置: {otlp_endpoint}")
        except Exception:
            pass

        provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
        trace.set_tracer_provider(provider)

        if app:
            FastAPIInstrumentor.instrument_app(app)
            logger.info("OpenTelemetry FastAPI instrumentation 已启用")

        try:
            SQLAlchemyInstrumentor().instrument()
            logger.info("OpenTelemetry SQLAlchemy instrumentation 已启用")
        except Exception:
            pass

        try:
            HTTPXClientInstrumentor().instrument()
            logger.info("OpenTelemetry HTTPX instrumentation 已启用")
        except Exception:
            pass

        logger.info("OpenTelemetry 分布式追踪已启用")
        return trace.get_tracer("leadminer")

    except ImportError as e:
        logger.info(f"OpenTelemetry 未安装，跳过追踪配置: {e}")
        return None
    except Exception as e:
        logger.warning(f"OpenTelemetry 配置失败: {e}")
        return None
