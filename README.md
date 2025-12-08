# Sri Lanka Situational Awareness Platform (SLSAW)

> **ModelX Final Competition – Real-Time Situational Awareness for Sri Lankan Businesses**

This repository contains a competition-grade, production-style prototype of a real-time
situational awareness platform focused on **Sri Lanka**.

The platform continuously ingests and interprets public signals (news, social indicators,
and open data) to produce three core outputs:

- **National Activity Indicators** – major developments and narratives at the national level.
- **Operational Environment Indicators** – conditions affecting operations (floods, outages,
  traffic, weather, disruptions).
- **Risk & Opportunity Insights** – early warnings and emerging positive trends derived from
  aggregated real-time data.

## High-Level Architecture (Planned)

- **Ingestion Layer** – scrapers, RSS readers, and API clients for Sri Lankan news, social media,
  and open datasets, normalised into a common event schema.
- **Streaming / Processing Layer** – near real-time pipeline (Kafka + Python processors initially)
  for cleaning, enrichment (NLP, entities, sentiment), classification, scoring, and anomaly detection.
- **Storage Layer** – Elasticsearch/OpenSearch indices for events and higher-level insights/stories.
- **Backend API** – FastAPI-based service for querying latest events, summaries, and risk/opportunity
  feeds.
- **Frontend Dashboard** – React-based, map-centric dashboard showing category summaries, live events,
  risk panels, and emerging signals across Sri Lanka.
- **Infrastructure** – Docker & Docker Compose for local dev; design ready to evolve into an AWS/K8s
  deployment.

## Quickstart (Local Development)

### 1. Clone & environment

```bash
# Assuming you are already inside your local folder
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```
