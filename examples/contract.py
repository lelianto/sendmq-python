"""Exercise the installed SDK against a disposable SendMQ workspace."""

import json
import os

from sendmq import APIError, Client

client = Client(os.environ["SENDMQ_API_KEY"], os.environ["SENDMQ_API_URL"])
target = os.environ["SENDMQ_TARGET_URL"]
job = {
    "url": target, "body": {"sdk": "python"},
    "tags": ["sdk-python"], "metadata": {"sdk": "python"},
}
created = client.create_job(job, idempotency_key="sdk-python-job")
job_id = created["id"]
assert client.create_job(job, idempotency_key="sdk-python-job")["id"] == job_id
assert client.get_job(job_id)["metadata"]["sdk"] == "python"
try:
    client.retry_job(job_id)
except APIError as error:
    assert (error.status, error.code) == (409, "INVALID_STATE_TRANSITION")
else:
    raise AssertionError("retry should reject a job that has not failed")
assert [row["id"] for row in client.list_jobs(tag="sdk-python")["jobs"]] == [job_id]
event = client.publish_webhook({
    "event_type": "sdk.contract", "payload": {"sdk": "python"},
    "endpoint_ids": [os.environ["SENDMQ_ENDPOINT_ID"]],
}, idempotency_key="sdk-python-event")
schedule = client.create_schedule({
    "url": target, "method": "GET", "schedule_type": "cron",
    "status": "paused", "expression": "cron(0 9 * * ? *)", "timezone": "UTC",
})
assert client.get_schedule(schedule["id"])["status"] == "paused"
print(json.dumps({"job_id": job_id, "delivery_id": event["deliveries"][0]["id"]}))
