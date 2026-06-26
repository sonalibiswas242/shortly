"""Load test: run this to measure YOUR real throughput and latency.

Usage (after `docker compose up`):
    pip install locust
    locust -f loadtest/locustfile.py --host http://localhost:8000

Then open http://localhost:8089, set users + spawn rate, and run.
The numbers Locust reports (requests/sec, p50/p95/p99 latency) are the ones
you put on your resume -- they are real and you can defend them.

The traffic mix below is read-heavy (9 redirects per 1 create), which is
realistic for a URL shortener and shows off the Redis cache.
"""

import random

from locust import HttpUser, between, task


class ShortlyUser(HttpUser):
    wait_time = between(0.0, 0.05)

    def on_start(self):
        self.codes = []

    @task(1)
    def shorten(self):
        url = f"https://example.com/{random.randint(1, 10**9)}"
        resp = self.client.post("/api/shorten", json={"url": url})
        if resp.ok:
            self.codes.append(resp.json()["code"])

    @task(9)
    def redirect(self):
        if not self.codes:
            return
        code = random.choice(self.codes)
        # name= groups all redirects under one row in the Locust report
        self.client.get(f"/{code}", allow_redirects=False, name="/[code]")
