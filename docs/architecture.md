# Architecture

## Roles

| Role | Command | Work |
| --- | --- | --- |
| ingest | `slsaw ingest` | Reads feeds every 5 minutes, publishes new articles |
| process | `slsaw process` | Enriches articles, builds stories |
| analyse | `slsaw analyse` | Refreshes signals, risk and insights on a schedule |
| api | `slsaw api` | Serves the API, the dashboard and live updates |
| lite | `slsaw lite` | All of the above in one process, in memory |

`Store` and `Bus` are small interfaces with two implementations each. Lite mode swaps Elasticsearch and
Kafka for in-memory versions and runs the same code otherwise.

## Path of an article

1. `ingest` parses the feed, cleans the text, normalises the URL and derives a stable id from it.
2. The article goes to `slsaw.articles.raw`.
3. `process` takes up to 64 at a time, skips ids already stored, then encodes titles, labels topic and
   outlook, finds districts and attaches each article to a story.
4. Stories are written, then articles, then the Kafka offset is committed.
5. Updated stories go to `slsaw.stories.updated`, which each API instance forwards to browsers as
   server-sent events.

## Failure behaviour

| Failure | What happens |
| --- | --- |
| Elasticsearch is down | The batch is retried with growing delays and the offset stays put. Tested by stopping it mid-stream. |
| `process` dies between the two writes | The batch is redelivered. Attaching an article to a story that already holds it changes nothing. |
| A message cannot be parsed | It goes to `slsaw.articles.dead`, once, and the rest of the batch continues. |
| A feed fails or refuses | The other feeds continue. The status shows on the Signals page. |
| A signal source fails | The last good reading stays, and the failure is recorded. |
| The language model is down or invents a citation | The answer falls back to quoted headlines. |

## Limits

- **One story processor at a time.** Story grouping needs articles in order, so the raw topic has one
  partition. One CPU core encodes a few hundred headlines a second, far more than Sri Lanka publishes. To go
  further, partition by topic and merge stories across partitions.
- **Elasticsearch runs without authentication** in `compose.yaml` and is bound to localhost. Turn security on
  and set `SLSAW_ELASTIC_API_KEY` before exposing it.
- **No user accounts.** The API is read-only apart from `/ask`, which is rate limited per address.

## Operations

`/health/live` and `/health/ready` serve orchestrators, and every role exposes Prometheus metrics.
`docker compose --profile monitoring up` starts Prometheus with five alerts: no news read, stale risk forecast,
rejected messages, stuck processor and worker down.
