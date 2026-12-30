"""Process-local metrics for the mock gateway."""

from prometheus_client import CollectorRegistry, Counter, Histogram


class Metrics:
    def __init__(self):
        self.registry = CollectorRegistry()

        def counter(name, description, *labels):
            return Counter(name, description, labels, namespace="routeledger", registry=self.registry)

        self.requests = counter("requests", "Chat POST responses by HTTP status.", "status")
        self.attempts = counter("attempts", "Provider dispatches.", "tier")
        self.fallbacks = counter("fallbacks", "Second provider dispatches.")
        self.tokens = counter("tokens", "Settled simulated tokens.", "direction")
        self.cost = counter("cost_nano_usd", "Settled simulated cost in nano-USD.")
        self.latency = Histogram("routeledger_chat_duration_seconds", "Local chat response latency.",
                                 registry=self.registry)
