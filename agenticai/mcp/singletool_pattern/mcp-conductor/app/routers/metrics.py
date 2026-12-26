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

for collector in (GC_COLLECTOR, PLATFORM_COLLECTOR, PROCESS_COLLECTOR):
    try:
        REGISTRY.unregister(collector)
    except KeyError:
        pass


CPU_USAGE = Gauge(
    name="cpu_usage_percent",
    documentation="CPU usage, in percentage",
    multiprocess_mode="max",
)
CPU_MEMORY_USED = Gauge(
    name="cpu_memory_used_bytes",
    documentation="CPU used memory, in bytes",
    multiprocess_mode="max",
)
CPU_MEMORY_TOTAL = Gauge(
    name="cpu_memory_total_bytes",
    documentation="CPU total memory, in bytes",
    multiprocess_mode="max",
)
CPU_LOAD = Gauge(
    name="cpu_load_percent",
    documentation="CPU load, in percentage (1m, 5m, 15m).",
    labelnames=["duration"],
    multiprocess_mode="max",
)


def system_usage_metrics() -> Callable[[metrics.Info], None]:
    def instrumentation(info: metrics.Info) -> None:
        cpu_count = psutil.cpu_count()
        CPU_USAGE.set(psutil.cpu_percent())
        CPU_MEMORY_USED.set(psutil.virtual_memory().used)
        CPU_MEMORY_TOTAL.set(psutil.virtual_memory().total)
        if hasattr(psutil, "getloadavg"):
            CPU_LOAD.labels("1m").set(
                psutil.getloadavg()[0] / (cpu_count or 1) * 100
            )
            CPU_LOAD.labels("5m").set(
                psutil.getloadavg()[1] / (cpu_count or 1) * 100
            )
            CPU_LOAD.labels("15m").set(
                psutil.getloadavg()[2] / (cpu_count or 1) * 100
            )

    return instrumentation


def prometheus_metrics(app) -> None:
    instrumentation = Instrumentator()
    instrumentation.add(metrics.latency())
    instrumentation.add(metrics.requests())
    instrumentation.add(metrics.request_size())
    instrumentation.add(system_usage_metrics())
    instrumentation.instrument(app).expose(app)
