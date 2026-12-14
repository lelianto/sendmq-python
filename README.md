# SendMQ Python SDK

The package requires Python 3.10 or newer and uses the standard library. Install the wheel from [GitHub Releases](https://github.com/lelianto/sendmq-python/releases/tag/v0.1.0).

```sh
python -m pip install https://github.com/lelianto/sendmq-python/releases/download/v0.1.0/sendmq-0.1.0-py3-none-any.whl
```

From a SendMQ monorepo checkout, use `python -m pip install ./sdk/python`.

```python
import os
from sendmq import Client

client = Client(os.environ["SENDMQ_API_KEY"])
job = client.create_job(
    {
        "url": os.environ["SENDMQ_TARGET_URL"],
        "body": {"invoice_id": "inv-42"},
        "metadata": {"invoice_id": "inv-42"},
        "tags": ["payments"],
    },
    idempotency_key="invoice:42",
)
print(client.get_job(job["id"])["status"])
page = client.list_jobs(tag="payments", limit=20)
```

The client supports enqueue, job status, filtered listing, retry, webhook publish, and schedule create/get. Pass `page["next_page_cursor"]` as `before` to fetch the next page. Use keys with the scopes required by each operation. `APIError` exposes `status`, `code`, and `request_id`. Use an application-generated idempotency key and reuse it if retrying an ambiguous job submission or webhook publish. The client does not follow redirects.

Pass an explicit loopback HTTP origin such as `http://127.0.0.1:8080` for local testing. Use HTTPS for other origins. Keep API keys in server-side configuration and keep credentials or personal data out of job labels.

[SendMQ API documentation](https://sendmq.com/docs)
