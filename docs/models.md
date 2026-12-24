# Models

Numbers come from `models/reports/*.json`, written by the training scripts. The dashboard shows them too.

## Flood and landslide risk

**Question.** Will a district report a significant flood or landslide today or tomorrow, given the rain?

**Labels.** DMC records from 1995 to 2014. A day counts when a district records a death, at least 5 damaged houses
or at least 50 people affected. Smaller entries are dropped because how many get logged varies widely by year.

**Features.** Rain over 1 to 30 days, how unusual that is for the district, ground wetness, rain in neighbouring
districts, season, location and population density. Rainfall is averaged over ERA5 grid cells by overlap area.

**Model.** Five LightGBM models per hazard, averaged. More rain can never lower the score (monotone constraints).
Probabilities are calibrated on out-of-time predictions.

**Testing.** Each test period is predicted by a model trained only on earlier years. Choices were made on
2004-2011. The table shows the share of event days caught when warning on the riskiest 10% of district-days.

| Tested on | Flood model | 3-day rain | Landslide model | 3-day rain |
| --- | --- | --- | --- | --- |
| 2004-2005 | 53% | 40% | 61% | 34% |
| 2006-2007 | 58% | 44% | 66% | 43% |
| 2008-2009 | 45% | 41% | 63% | 37% |
| 2010-2011 | 46% | 38% | 78% | 44% |
| 2012-2014 | 36% | 32% | 54% | 32% |
| 2025-2026, IDMC labels | 65% | 55% | 100% (12 days) | 33% |
| 2025-2026, ECMWF forecast-model rain | 70% | 54% | 100% (12 days) | 33% |

![Recall against alert budget](images/recall.png)

The last row matters most for live use: the service runs on forecast-model rain, and accuracy holds up when the
rain comes from there instead of the reanalysis used in training.

![Cyclone Ditwah](images/ditwah.png)

**Limits**

- Most high-risk days pass without a reported event. Average precision for floods in 2025-2026 is 0.16, about 14
  times chance. Ranking by 3-day rain does as well on that measure (0.16), and better with forecast-model rain
  (0.20). The model earns its place by catching more events at a given alert budget, not on the very top days.
- 2012-2014 is the weakest period (ROC AUC 0.76). Rain alone does equally badly there.
- The test rain is what fell, or a stitched series of short-range forecasts. Error grows with lead time and has
  not been measured, so treat days 4 to 7 as a guide.
- The 2025-2026 landslide result rests on 12 event days.
- Districts are large. The model says nothing about which town or river.
- Rivers, reservoirs and tides are not modelled.

**Alert levels.** A score must pass an island-wide cut (top 10%, 3% and 0.5% of district-days since 1995) and a cut
for the district itself (top 20%, 8% and 2%). Without the second, hill districts sat at high landslide risk one day
in six.

## News

**Encoder.** [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) (MIT), 8-bit ONNX, on CPU.

**Topic and outlook.** Logistic regression on the embeddings, five-fold cross-validation.

| Task | Accuracy | Macro F1 | TF-IDF accuracy | English | Sinhala | Tamil |
| --- | --- | --- | --- | --- | --- | --- |
| Topic, 13 classes | 76% | 0.71 | 59% | 79% | 66% | 78% |
| Outlook, 3 classes | 81% | 0.74 | 78% | 80% | 87% | 76% |

**The labels are the weak point.** `headlines.csv` was labelled by a large language model in one pass, with no human
check, so these scores measure agreement with that labeller. Tamil rests on 50 headlines. Correcting the file by hand
and running `python -m training.news_train` is the most useful improvement anyone could make.

**Stories across languages.** E5 places all Sinhala sentences close together whatever they say. Subtracting each
language's average vector removes that, and the same story then lines up across languages. On 81 cross-language pairs
this gives 95% precision and 95% recall; within a language, 87% and 69% on 114 pairs. The pairs were picked from
similar-looking headlines and the cut-offs were tuned on them, so expect somewhat lower figures in use.

**What was tried and dropped**

- Per-language centring for the classifiers: cost about four points of topic accuracy.
- The NLPC-UOM Sinhala news categories as extra training data: no gain.
- Soil moisture from ERA5: gaps in the public bucket.

## Anomaly checks

Port calls are compared with the past year using the median and median absolute deviation, so one bad week in the
history does not hide the next. News volume uses a negative binomial test and counts only outlets whose feed covers the
whole window.

## Questions and answers

Search combines BM25 and vector search with reciprocal rank fusion. A report is used only when it is close in meaning, or
shares a content word that is not a place name. With a language model configured, the reply must cite the numbered reports.
If it cites nothing, or a number that does not exist, it is discarded. This checks that citations exist, not that each
sentence is faithful to its source, so the interface tells readers to check.
