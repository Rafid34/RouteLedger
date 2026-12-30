"""Local mock gateway with server-controlled routing."""

import json
import logging
from math import ceil
import os
from contextlib import asynccontextmanager
from pathlib import Path
from time import perf_counter, time
from uuid import UUID, uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import TypeAdapter

from app.contracts import ChatRequest
from app.docs import install_docs
from app.ledger import Ledger
from app.metrics import Metrics
from app.providers import LiteLLMMock, Provider, UnbilledRejection
from app.routing import Budget, Preview, decide

MAX_BYTES = 65_536
logger = logging.getLogger("routeledger")
logger.setLevel(logging.INFO)
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        {"error": {"type": "server_error" if status >= 500 else "invalid_request_error",
                   "code": code, "message": message}},
        status_code=status,
    )


def check_body(request: Request) -> JSONResponse | None:
    """This first lab accepts fixed-length JSON only. No chunked uploads."""
    media = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if media != "application/json":
        return error(415, "invalid_media_type", "Send application/json.")
    length = request.headers.get("content-length", "")
    if "transfer-encoding" in request.headers or not length.isdecimal():
        return error(411, "length_required", "Send a fixed-length JSON request.")
    if len(length) > 10 or int(length) > MAX_BYTES:
        return error(413, "body_too_large", "Request exceeds 65536 bytes.")
    return None


@asynccontextmanager
async def lifespan(app: FastAPI):
    if os.getenv("ROUTELEDGER_MODE", "mock") != "mock":
        raise RuntimeError("RouteLedger only supports ROUTELEDGER_MODE=mock")
    if app.state.provider is None:
        app.state.provider = LiteLLMMock()
    app.state.cap = TypeAdapter(Budget).validate_python(os.getenv("ROUTELEDGER_CAP_USD", "0.02"))
    app.state.ledger = Ledger(Path(os.getenv("ROUTELEDGER_DB_PATH", "routeledger.sqlite3")))
    app.state.ready = True
    try:
        yield
    finally:
        app.state.ready = False


def create_app(provider: Provider | None = None) -> FastAPI:
    gateway = FastAPI(
        title="RouteLedger local lab", lifespan=lifespan, docs_url=None, redoc_url=None
    )
    install_docs(gateway)
    gateway.state.ready = False
    gateway.state.provider = provider
    metrics = Metrics()

    @gateway.middleware("http")
    async def identify(request: Request, call_next):
        start = perf_counter()
        request.state.started = start
        request.state.request_id = uuid4().hex
        try:
            correlation = UUID(request.headers.get("x-correlation-id", "")).hex
        except ValueError:
            correlation = request.state.request_id

        response = check_body(request) if request.method == "POST" else None
        if response is None:
            response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Correlation-ID"] = correlation
        response.headers["Cache-Control"] = "no-store"
        if request.method == "POST" and request.url.path == "/v1/chat/completions":
            metrics.requests.labels(str(response.status_code)).inc()
            metrics.latency.observe(perf_counter() - start)
        # Only fixed route templates and operational metadata may enter the log.
        logger.info(json.dumps({
            "event": "http_request",
            "request_id": request.state.request_id,
            "correlation_id": correlation,
            "route": getattr(request.scope.get("route"), "path", "other"),
            "status": response.status_code,
            "elapsed_ms": round((perf_counter() - start) * 1000, 3),
        }))
        return response

    @gateway.exception_handler(RequestValidationError)
    async def invalid_chat(request: Request, exc: RequestValidationError):
        # Validation details can contain the original prompt.
        return error(400, "invalid_request", "Check the documented request fields.")

    @gateway.get("/health")
    async def health():
        return {"status": "ok"}

    @gateway.get("/ready")
    async def ready():
        if not gateway.state.ready:
            return JSONResponse({"status": "unavailable"}, status_code=503)
        return {"status": "ready"}

    @gateway.post(
        "/v1/router/preview",
        responses={"4XX": {"description": "Invalid simulation request"}},
    )
    async def preview(options: Preview):
        """Simulate a decision without dispatching, charging or logging prompts."""
        return decide(options)

    @gateway.post(
        "/v1/chat/completions",
        responses={
            "4XX": {"description": "Invalid fixed-length JSON or unsupported chat input"},
            400: {"description": "Invalid chat request"},
            411: {"description": "Fixed content length required"},
            413: {"description": "Body exceeds 65536 bytes"},
            415: {"description": "Send application/json"},
        },
    )
    async def chat(body: ChatRequest, request: Request):
        request_id = request.state.request_id
        ledger = gateway.state.ledger
        policy = Preview(chat=body, budget_usd=gateway.state.cap)

        def select(remaining_budget, unavailable=()):
            elapsed = ceil((perf_counter() - request.state.started) * 1000)
            # One millisecond also excludes every deployment on an expired deadline.
            return decide(Preview(chat=body, unavailable=list(unavailable), budget_usd=remaining_budget,
                                  deadline_ms=max(1, policy.deadline_ms - elapsed)))

        decision = ledger.start(request_id, select, policy.budget_usd)
        tier = decision["selected"]
        if tier is None:
            return error(503, "no_eligible_model", "No model meets the request limits.")

        for sequence in (1, 2):
            started = perf_counter()

            def finish(**outcome):
                return ledger.finish(request_id, sequence, round((perf_counter() - started) * 1000),
                                     **outcome)

            metrics.attempts.labels(tier).inc()
            if sequence == 2:
                metrics.fallbacks.inc()
            try:
                result = await gateway.state.provider.complete(
                    tier, decision["input_tokens_estimate"], body.max_completion_tokens
                )
            except UnbilledRejection:
                finish(error_code="unbilled_rejection")
                if sequence == 1:
                    retry = ledger.plan_fallback(request_id, lambda funds: select(funds, [tier]))
                    tier = retry["selected"]
                    if tier is not None:
                        continue
                return error(503, "unbilled_rejection", "The provider rejected the attempt.")
            except TimeoutError:
                finish(error_code="provider_timeout")
                return error(504, "provider_timeout", "The provider timed out.")
            except Exception:
                finish(error_code="provider_error")
                return error(502, "provider_error", "The provider attempt failed.")
            if result.usage is None:
                finish(served=result.tier, error_code="missing_usage")
                return error(502, "missing_usage", "The provider returned incomplete usage.")
            charge = finish(served=result.tier, usage=result.usage)
            metrics.cost.inc(charge)
            metrics.tokens.labels("input").inc(result.usage.prompt_tokens)
            metrics.tokens.labels("output").inc(result.usage.completion_tokens)
            break
        return {
            "id": f"chatcmpl-{request.state.request_id}",
            "object": "chat.completion",
            "created": int(time()),
            "model": result.tier,
            "usage_source": "simulated",
            "usage": {
                "prompt_tokens": result.usage.prompt_tokens,
                "completion_tokens": result.usage.completion_tokens,
                "total_tokens": result.usage.prompt_tokens + result.usage.completion_tokens,
            },
            "choices": [{
                "index": 0,
                "message": {"role": "assistant", "content": result.text},
                "finish_reason": "stop",
            }],
        }

    @gateway.get("/v1/router/explain")
    def explain(request_id: str):
        receipt = gateway.state.ledger.receipt(request_id)
        if receipt is None:
            return error(404, "unknown_request", "No receipt for this request ID.")
        return receipt

    @gateway.get("/metrics")
    def prometheus_metrics():
        return Response(generate_latest(metrics.registry), headers={"Content-Type": CONTENT_TYPE_LATEST})

    @gateway.get("/v1/costs")
    def costs():
        return gateway.state.ledger.costs()

    return gateway


app = create_app()
