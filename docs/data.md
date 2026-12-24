# Data sources

Nothing here needs an API key.

## Training

| Data | Used for | Source and licence |
| --- | --- | --- |
| Disaster loss and damage dataset, 1974-2014 | Flood and landslide labels | Disaster Management Centre, via [HDX](https://data.humdata.org/dataset/disaster-loss-and-damage-dataset-for-sri-lanka), CC BY |
| Internal Displacement Updates, 2025-2026 | Independent check, Ditwah figures | IDMC, via [HDX](https://data.humdata.org/dataset/lka-idmc-idu-events), CC BY-IGO |
| ERA5 hourly precipitation, 1995-2026 | Rainfall features | Copernicus/ECMWF, via the [Open-Meteo open-data bucket](https://github.com/open-meteo/open-data), CC BY 4.0 |
| District boundaries and population | Map, place names, grid weights | Survey Department and Department of Census and Statistics, via OCHA [COD-AB](https://data.humdata.org/dataset/cod-ab-lka) and [COD-PS](https://data.humdata.org/dataset/cod-ps-lka), CC BY-IGO |
| Headlines in `data/labels` | News models | Public feeds of the outlets named in each row |

## Live

| Data | Refresh | Source |
| --- | --- | --- |
| News | 5 minutes | RSS feeds listed in [`outlets.yaml`](../src/slsaw/ingestion/outlets.yaml) |
| Rainfall forecast | 6 hours | ECMWF IFS 0.25°, Open-Meteo open-data bucket, CC BY 4.0 |
| Port calls | 30 minutes, about a week behind | [IMF PortWatch](https://portwatch.imf.org), IMF terms of use |
| Exchange rate | 30 minutes, daily values | [exchange-api](https://github.com/fawazahmed0/exchange-api), CC0 |
| Earthquakes | 30 minutes | USGS, public domain |
| Disaster alerts | 30 minutes | GDACS |
| Search trends | 30 minutes | Google Trends public feed |

## Notes

- The disaster file on HDX has an `.xls` name but holds tab-separated text.
- Only headlines, short feed summaries and links are stored, and the dashboard links to the publisher. Article
  pages are never fetched.
- Some publishers refuse requests from data centres (HTTP 403). The connector records that and does not try to
  get around it, so the number of working feeds depends on where you run it.
- The headline files exist for research on these models. If you publish one of the outlets and want its rows
  removed, open an issue.
