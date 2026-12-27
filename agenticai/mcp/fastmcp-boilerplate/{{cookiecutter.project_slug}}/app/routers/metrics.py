from collections.abc import Callable

import psutil
from prometheus_client import (
    GC_COLLECTOR,
    PLATFORM_COLLECTOR,
    PROCESS_COLLECTOR,
    REGISTRY,
    Gauge,
)
from prometheus_fastapi_instrumentator import Instrumentator, metrics

# To silence the default metrics produced by prometheus_client
REGISTRY.unregister(GC_COLLECTOR)
REGISTRY.unregister(PLATFORM_COLLECTOR)
REGISTRY.unregister(PROCESS_COLLECTOR)


def system_usage_metrics() -> Callable[[metrics.Info], None]:
    cpu_usage = Gauge(
        name="cpu_usage_percent",
        documentation="CPU usage, in percentage",
        multiprocess_mode="max",
    )
    cpu_memory_used = Gauge(
        name="cpu_memory_used_bytes",
        documentation="CPU used memory, in bytes",
        multiprocess_mode="max",
    )
    cpu_memory_total = Gauge(
        name="cpu_memory_total_bytes",
        documentation="CPU total memory, in bytes",
        multiprocess_mode="max",
    )
    cpu_load = Gauge(
        name="cpu_load_percent",
        documentation="CPU load, in percentage. Calculated for last 1m, 5m & 15m.",
        labelnames=["duration"],
        multiprocess_mode="max",
    )

    def instrumentation(info: metrics.Info) -> None:
        cpu_count = psutil.cpu_count()
        cpu_usage.set(psutil.cpu_percent())
        cpu_memory_used.set(psutil.virtual_memory().used)
        cpu_memory_total.set(psutil.virtual_memory().total)
        if hasattr(psutil, "getloadavg"):
            cpu_load.labels("1m").set(
                psutil.getloadavg()[0] / (cpu_count or 1) * 100
            )
            cpu_load.labels("5m").set(
                psutil.getloadavg()[1] / (cpu_count or 1) * 100
            )
            cpu_load.labels("15m").set(
                psutil.getloadavg()[2] / (cpu_count or 1) * 100
            )

    return instrumentation


def prometheus_metrics(app):
    instrumentation = Instrumentator()
    instrumentation.add(metrics.latency())
    instrumentation.add(metrics.requests())
    instrumentation.add(metrics.request_size())
    instrumentation.add(system_usage_metrics())
    instrumentation.instrument(app).expose(app)
