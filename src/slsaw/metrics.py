"""Prometheus metrics shared by the API and the workers."""

from prometheus_client import Counter, Gauge, Histogram

ARTICLES_FETCHED = Counter("slsaw_articles_fetched_total", "Articles read from feeds", ["outlet"])
FEED_ERRORS = Counter("slsaw_feed_errors_total", "Feed reads that failed", ["outlet"])
ARTICLES_PROCESSED = Counter("slsaw_articles_processed_total", "Articles enriched", ["language", "topic"])
DEAD_LETTERS = Counter("slsaw_dead_letters_total", "Messages that could not be parsed")
BATCH_FAILURES = Counter("slsaw_batch_failures_total", "Batches that failed and were retried")
BATCH_SECONDS = Histogram("slsaw_process_batch_seconds", "Time to enrich and store one batch")
JOB_SECONDS = Histogram("slsaw_job_seconds", "Scheduled job duration", ["task"])
JOB_FAILURES = Counter("slsaw_job_failures_total", "Scheduled jobs that raised", ["task"])
JOB_LAST_SUCCESS = Gauge("slsaw_job_last_success_timestamp", "Unix time of the last good run", ["task"])
REQUEST_SECONDS = Histogram("slsaw_http_request_seconds", "API latency", ["method", "route", "status"])
