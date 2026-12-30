# Lab 01 · What happens before the model call?

**Time** · Allow a 60-90 minute first session and up to five hours to rebuild the lab, handle errors and add tests. You only need Python basics, dictionaries, a terminal and the idea that HTTP requests receive status codes and a response body.

## Your assignment

Read [the design](architecture.md) first. Sketch the JSON shape of a valid reply and the outcome of an invalid request. To practice implementing it yourself, use a separate working copy and start with the tests. The supplied code is a complete reference for this phase only.

A model provider can charge money or return unpredictable results. A constant local reply isolates the first problem. Can a client and server agree on the contract before any model is involved?

| File | Question it answers |
|---|---|
| `app/contracts.py` | Which inputs should ever reach the provider? |
| `app/main.py` | How are IDs assigned, resources initialized, invalid requests handled and responses returned? |
| `tests/test_gateway.py` | How do we demonstrate the contract including startup and shutdown? |
| `examples/chat.py` | How does an ordinary client call the service? |
| `requirements-dev.txt` | Which direct dependencies were tested together? |
| `.env.example`, `.gitignore` | Which configuration is safe to show? What stays out of version control? |

## Read the code in four steps

1. **Message and ChatRequest.** FastAPI uses the Pydantic body type to validate JSON before entering the endpoint. Strict fields prevent accidental string-to-number conversion. Check that content contains text without stripping indentation from Python examples. Reject unknown options to prevent silent changes in meaning.
2. **Lifespan.** The app is ready only while startup has succeeded and shutdown has not started. Real deployments use this signal to drain traffic. Later, acquire provider clients and connection pools here, then release them in the cleanup block.
3. **Middleware.** Request handling runs before and after the endpoint. A client may supply a UUID correlation ID to connect related calls. The gateway always makes a unique request ID. It records the route template and elapsed time to form the response. This timing excludes network delivery and will require different handling for streaming.
4. **Response and tests.** The response deliberately contains one choice without token counts. HTTPX sends in-process test requests. LifespanManager explicitly runs startup and shutdown. The separate command-line client checks the real socket.

## Local contract

Follow the [quick start](../README.md#quick-start). `ROUTELEDGER_MODE` is optional. Only `mock` is accepted. If you use an environment variable, set it in your process before startup. The application does not load files automatically. Always bind to loopback and keep Uvicorn access logging off for this exercise.

- `model` must be `auto`. Include 1 to 32 messages, at least one from a user. Roles can be system, user or assistant. Each message has 1 to 16,000 nonblank or mixed characters.
- `max_completion_tokens` defaults to 128 and permits 1 to 1,024. The local constant is independent of tokenization. `stream` defaults to false. Do not send tools, images or arbitrary provider fields.
- The lab accepts fixed-length JSON up to 65,536 bytes. It checks Content-Length and relies on the ASGI server for HTTP framing. A production ingress must also cap actual bytes before buffering, limit slow uploads and enforce concurrency. No streaming or chunked request bodies are supported.
- Expect HTTP 400 on malformed or unsupported chat fields, 411 without a fixed length, 413 on oversize and 415 on incorrect content type. The sanitized 400 replaces FastAPI's default detailed validation response. The OpenAPI document lists the validation and transport errors.

### Try it in PowerShell

```powershell
$payload = @{
  model = 'auto'
  messages = @(@{role = 'user'; content = 'What is a cache?'})
} | ConvertTo-Json -Depth 4
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/v1/chat/completions' -Method Post -ContentType 'application/json' -Body $payload
```

The following is a shortened example with variable fields represented by placeholders.

```json
{
  "id": "chatcmpl-<request-id>",
  "object": "chat.completion",
  "model": "mock-local",
  "choices": [{"index": 0, "message": {"role": "assistant", "content": "OK"}, "finish_reason": "stop"}]
}
```

The real reply includes `created` in Unix seconds. Change the messages array to an empty list and verify that the server sends an error instead of a completion. Check the terminal for one structured log entry per request.

## Troubleshooting

| Symptom | Check |
|---|---|
| Python launcher unavailable on Windows | Use the installed Python 3.12 executable in place of `py -3.12`. Verify its version. |
| Cannot import app or a dependency | Run from the directory containing `app`. Use the virtual environment's Python for both installation and tests. |
| Connection refused | Keep the first terminal running. Match host and port in the second terminal. |
| Startup fails because mode is invalid | Clear the environment variable or set it to `mock`. |
| Unsupported input | Start with the exact request from the README and change one field at a time. |

## Exercises and exit check

- Add a case for assistant-only messages and one for the thirty-third message. Predict the HTTP code before running pytest.
- Send two requests with the same valid correlation UUID. Explain which identifiers stay the same.
- Change the fixed text and watch the relevant test fail. Restore it. Explain why counting tokens for this fixed string would be misleading in a billing report.
- Explain when a process should remain alive while refusing traffic. Draw the boundary where the Phase 2 provider contract belongs.

Suggested first commit message is `feat: validate local chat requests and expose readiness`. Phase 2 should preserve these public behaviors while extracting the fake provider and proving the SDK adapter against a local stub.
