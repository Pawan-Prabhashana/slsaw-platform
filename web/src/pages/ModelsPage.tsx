import { Loaded } from '../components/State'
import type { HazardReport, ModelReports, RiskEvaluation } from '../lib/api'
import { LANGUAGE_LABEL, percent } from '../lib/format'
import { useModels } from '../lib/hooks'

export function ModelsPage() {
  const models = useModels()
  return (
    <div className="page">
      <h1>How good are the models?</h1>
      <p className="lede">
        The disaster and headline scores come from data the model had not seen. Each is shown next to a simple method, because
        a model that cannot beat a simple method is not worth running.
      </p>
      <Loaded query={models} waiting="Loading results.">
        {(data) => (
          <>
            <Hazard name="Flood model" report={data.flood.flood} />
            <Hazard name="Landslide model" report={data.flood.landslide} />
            <News report={data.news} />
          </>
        )}
      </Loaded>
    </div>
  )
}

function Hazard({ name, report }: { name: string; report: HazardReport }) {
  const rows: [string, RiskEvaluation][] = [
    ...report.rolling_origin.map((r): [string, RiskEvaluation] => [r.years ?? '', r]),
    ['2012-2014, held out', report.holdout],
    ['2025-2026, different source', report.recent_2025_26.era5],
    ['2025-2026, forecast-model rain', report.recent_2025_26.ifs],
  ]
  return (
    <section>
      <h2>{name}</h2>
      <p>
        Share of real event days caught when warning on the riskiest 10% of district-days. The simple method ranks days
        by rainfall over three days.
      </p>
      <div className="table-scroll">
        <table className="scores">
          <thead>
            <tr>
              <th>Tested on</th>
              <th>Event days caught</th>
              <th className="num">Model</th>
              <th className="num">Rain only</th>
              <th className="num">ROC AUC</th>
              <th className="num">Event days</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(([label, r]) => (
              <tr key={label}>
                <td>{label}</td>
                <td>
                  <Compare model={r.model.recall_at_10pct_alerts} baseline={r.rain_3d_baseline.recall_at_10pct_alerts} />
                </td>
                <td className="num">{percent(r.model.recall_at_10pct_alerts)}</td>
                <td className="num">{percent(r.rain_3d_baseline.recall_at_10pct_alerts)}</td>
                <td className="num">{r.model.roc_auc.toFixed(2)}</td>
                <td className="num">{r.positives}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {name.startsWith('Landslide') && (
        <p className="fine">The 2025-2026 landslide rows rest on 12 event days, so read them as encouraging, not proven.</p>
      )}
    </section>
  )
}

function Compare({ model, baseline }: { model: number; baseline: number }) {
  return (
    <span className="compare" aria-hidden="true">
      <i className="bar" style={{ width: `${model * 100}%` }} />
      <i className="tick" style={{ left: `${baseline * 100}%` }} />
    </span>
  )
}

function News({ report }: { report: ModelReports['news'] }) {
  const languages = Object.entries(LANGUAGE_LABEL) as [keyof typeof LANGUAGE_LABEL, string][]
  return (
    <section>
      <h2>News models</h2>
      <p>
        Five-fold cross-validation on {report.gold} headlines. The labels were written by a large language model and have
        not been checked by a person yet, so these figures measure agreement with that labeller.
      </p>
      <div className="table-scroll">
        <table className="scores">
          <thead>
            <tr>
              <th>Task</th>
              <th className="num">Accuracy</th>
              <th className="num">Simple method</th>
              {languages.map(([key, name]) => (
                <th key={key} className="num">
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(['topic', 'outlook'] as const).map((task) => (
              <tr key={task}>
                <td>{task === 'topic' ? 'Topic, 13 classes' : 'Risk, neutral or opportunity'}</td>
                <td className="num">{percent(report[task].model.accuracy)}</td>
                <td className="num">{percent(report[task].tfidf_baseline.accuracy)}</td>
                {languages.map(([key]) => (
                  <td key={key} className="num">
                    {percent(report[task].model.accuracy_by_language[key])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        Matching stories across languages: {percent(report.stories.cross_language.precision)} precision and{' '}
        {percent(report.stories.cross_language.recall)} recall on {report.stories.cross_language.pairs} headline pairs.
        Within one language: {percent(report.stories.same_language.precision)} and{' '}
        {percent(report.stories.same_language.recall)} on {report.stories.same_language.pairs}. The cut-offs were chosen on
        the same pairs, so expect slightly lower figures in use.
      </p>
    </section>
  )
}
