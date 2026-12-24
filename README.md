# SLSAW: situational awareness for Sri Lanka

[![CI](https://github.com/Pawan-Prabhashana/slsaw-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/Pawan-Prabhashana/slsaw-platform/actions/workflows/ci.yml)

A live picture of what could disrupt a business in Sri Lanka today. It reads news in English, Sinhala
and Tamil, forecasts flood and landslide risk for all 25 districts, and watches the ports and the rupee.
No API keys, no paid services.

![Overview: district risk map, conditions and what needs attention](docs/images/overview.png)

## What it does

- **Groups the same story across three languages.** "Dengue cases pass 121,000" and "2026 වසරේ ඩෙංගු
  රෝගීන් 121,218යි" become one story with two sources.
- **Forecasts flood and landslide risk** per district for the week ahead, with the reasons for each score.
  The models learned from 20 years of Disaster Management Centre records.
- **Replays Cyclone Ditwah.** Trained only on data up to 2014, the flood model puts all 25 districts at
  high or severe risk on 27 November 2025.
- **Answers questions with sources.** Works without a language model. Add a free local one for written
  answers; anything it cannot cite is thrown away.
- **Watches measurements too:** ship calls at Colombo and Hambantota, the rupee, earthquakes, disaster
  alerts and search trends.

## Run it

You need Docker, with about 4 GB of memory available to it.

```bash
git clone https://github.com/Pawan-Prabhashana/slsaw-platform.git
cd slsaw-platform
docker compose up --build
```

Open <http://localhost:8000>. News appears within a minute; the first load also reads about two weeks of
older reports. The API documentation is at <http://localhost:8000/docs>.

To try it without Kafka and Elasticsearch, run the single-container mode. It keeps everything in memory
and uses about 650 MB:

```bash
docker build -t slsaw .
docker run --rm -p 8000:8000 slsaw
```

## How it works

```mermaid
flowchart LR
  feeds["News feeds<br/>14 outlets, 3 languages"] --> ingest
  ingest -->|raw articles| kafka[(Kafka)]
  kafka --> process["process<br/>language, topic, outlook,<br/>places, story"]
  process --> es[(Elasticsearch<br/>keywords and vectors)]
  process -->|story updates| kafka
  rain["ERA5 and ECMWF rainfall"] --> analyse["analyse<br/>risk, signals, insights"]
  open["Ports, rupee, hazards"] --> analyse
  analyse <--> es
  es --> api["FastAPI"]
  kafka -->|live updates| api
  api --> web["React dashboard"]
```

One image runs every role. Delivery is at-least-once and writes are idempotent, so a crash or an
Elasticsearch outage delays articles but does not lose or duplicate them. Details are in
[docs/architecture.md](docs/architecture.md).

## How good are the models?

Scores are on data each model had not seen, next to a simple method.

| Task | Test | Model | Simple method |
| --- | --- | --- | --- |
| Flood days caught, warning on 10% of days | 2025-2026, 199 event days | 65% | 55% (3-day rain) |
| Landslide days caught, same budget | 2012-2014, 56 event days | 54% | 32% (3-day rain) |
| News topic, 13 classes | 621 headlines, cross-validated | 76% | 59% (TF-IDF) |
| Risk, neutral or opportunity | same headlines | 81% | 78% (TF-IDF) |

Read these with two cautions. The flood gain over plain rainfall is real but modest, and most high-risk
days pass without a reported flood. The headline labels came from a language model and have not been checked
by a person yet. [docs/models.md](docs/models.md) has the full results, including where the models do badly.

![Event days caught against share of days on alert](docs/images/recall.png)

## Develop

You need [uv](https://docs.astral.sh/uv/) and Node 22 or later. On a Mac, LightGBM also needs
`brew install libomp`.

```bash
make setup   # install dependencies
make test    # 86 Python and 10 web tests
make lint    # ruff, mypy, eslint
make lite    # run without Docker on http://127.0.0.1:8000
make train   # download the public data and retrain
```

| Path | Contents |
| --- | --- |
| `src/slsaw/ingestion` | Connectors: feeds, rainfall, ports, currency, hazards |
| `src/slsaw/streaming` | Kafka and in-memory bus, article processor |
| `src/slsaw/ml` | Encoder, classifiers, story grouping, flood risk, anomaly checks |
| `src/slsaw/storage` | Elasticsearch and in-memory stores |
| `src/slsaw/services` | Insight rules and the question answering |
| `src/slsaw/api` | FastAPI application |
| `training` | Dataset building, training, evaluation |
| `web` | React and TypeScript dashboard |

Settings are environment variables, listed in [.env.example](.env.example).

## Data and licence

Code is MIT. Data comes from the Disaster Management Centre, OCHA, IDMC, ECMWF through Open-Meteo, IMF
PortWatch and others, each under its own terms: see [docs/data.md](docs/data.md).

SLSAW is an independent project, not an official warning service. In an emergency in Sri Lanka, follow the
Disaster Management Centre or call 117.
