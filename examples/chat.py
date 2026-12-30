"""Run this in a second terminal while the lab server is listening."""

import json
from urllib.request import Request, urlopen

url = "http://127.0.0.1:8000/v1/chat/completions"
body = {
    "model": "auto",
    "messages": [{"role": "user", "content": "What is a cache?"}],
    "max_completion_tokens": 128,
}
request = Request(
    url,
    data=json.dumps(body).encode(),
    headers={"Content-Type": "application/json"},
)
with urlopen(request, timeout=5) as response:
    request_id = response.headers["X-Request-ID"]
    print("Request ID", request_id)
    print(json.dumps(json.load(response), indent=2))

for route in (f"router/explain?request_id={request_id}", "costs"):
    with urlopen(f"http://127.0.0.1:8000/v1/{route}", timeout=5) as response:
        print(json.dumps(json.load(response), indent=2))
