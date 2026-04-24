// ----------------------------------------------------------------------
// Vue « Calcul intensif ».
// ----------------------------------------------------------------------
// Interface de déclenchement des trois endpoints POST /api/compute/*
// exposés par le backend FastAPI. C'est la vue la plus importante du
// mémoire : elle permet de générer une charge CPU calibrée sur
// l'application, ce qui sera exploité par les scripts k6 pour mesurer
// le comportement des différentes stratégies d'autoscaling étudiées.
//
// Les trois endpoints partagent le même payload PromoQuery :
//   - cohort : "L1", "L2" ou "L3"
//   - enrollment_year : année d'inscription (int)
//   - cpu_load_factor : 1 à 1000, contrôle la durée du calcul
//
// Le cpu_load_factor est l'élément clé : factor=1 répond en ~10ms,
// factor=1000 répond en ~10s sur un CPU moderne. Il permet de
// simuler un éventail de scénarios (requête rapide vs requête
// coûteuse) sans modifier le code côté serveur.
//
// La durée est mesurée côté client via performance.now(), ce qui
// inclut le coût réseau en plus du calcul. Pour les expérimentations
// k6 sur cluster, les mesures seront faites à la fois côté client
// (histogrammes k6) et côté serveur (métriques Prometheus).
// ----------------------------------------------------------------------
import { useState } from 'react'
import { fetchJson } from '../api.js'

const ENDPOINTS = {
  average: {
    path: '/api/compute/promo-average',
    label: 'Moyenne',
  },
  statistics: {
    path: '/api/compute/promo-statistics',
    label: 'Statistiques',
  },
  ranking: {
    path: '/api/compute/promo-ranking',
    label: 'Classement',
  },
}

// Libellés lisibles pour les champs de résultat structuré. L'ordre
// du dictionnaire détermine l'ordre d'affichage dans la grille.
const FIELD_LABELS = {
  cohort: 'Cohorte',
  enrollment_year: "Année d'inscription",
  student_count: "Nombre d'étudiants",
  grade_count: 'Nombre de notes',
  average: 'Moyenne',
  mean: 'Moyenne',
  median: 'Médiane',
  stddev: 'Écart-type',
  min: 'Minimum',
  max: 'Maximum',
  p25: 'P25',
  p75: 'P75',
  p90: 'P90',
}

function formatValue(key, value) {
  // Les moyennes, écarts-type et percentiles méritent 2 décimales.
  const twoDecimals = new Set([
    'average',
    'mean',
    'median',
    'stddev',
    'min',
    'max',
    'p25',
    'p75',
    'p90',
  ])
  if (twoDecimals.has(key) && typeof value === 'number') {
    return value.toFixed(2)
  }
  return String(value)
}

export default function Compute() {
  const [cohort, setCohort] = useState('L1')
  const [enrollmentYear, setEnrollmentYear] = useState(2024)
  const [cpuLoadFactor, setCpuLoadFactor] = useState(1)

  const [lastEndpoint, setLastEndpoint] = useState(null)
  const [result, setResult] = useState(null)
  const [durationMs, setDurationMs] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  async function runCompute(endpointKey) {
    const endpoint = ENDPOINTS[endpointKey]
    setLoading(true)
    setError(null)

    const start = performance.now()
    try {
      const data = await fetchJson(endpoint.path, {
        method: 'POST',
        body: {
          cohort,
          enrollment_year: Number(enrollmentYear),
          cpu_load_factor: Number(cpuLoadFactor),
        },
      })
      setResult(data)
      setLastEndpoint(endpointKey)
      setDurationMs(performance.now() - start)
    } catch (err) {
      setError(err.message)
      setResult(null)
      setLastEndpoint(null)
    } finally {
      setLoading(false)
    }
  }

  return (
    <section>
      <h1>Calcul intensif</h1>

      {error && <div className="alert alert-error">{error}</div>}

      <fieldset className="form-panel">
        <legend>Paramètres de la promotion</legend>
        <div className="form-grid">
          <label>
            Cohorte
            <select
              value={cohort}
              onChange={(e) => setCohort(e.target.value)}
              disabled={loading}
            >
              <option value="L1">L1</option>
              <option value="L2">L2</option>
              <option value="L3">L3</option>
            </select>
          </label>
          <label>
            Année d'inscription
            <input
              type="number"
              min="2000"
              max="2100"
              value={enrollmentYear}
              onChange={(e) => setEnrollmentYear(e.target.value)}
              disabled={loading}
            />
          </label>
        </div>

        <div className="slider-row">
          <label htmlFor="cpu-slider">
            Charge CPU (cpu_load_factor) :{' '}
            <strong>{cpuLoadFactor}</strong>
          </label>
          <div className="slider-controls">
            <input
              id="cpu-slider"
              type="range"
              min="1"
              max="1000"
              step="1"
              value={cpuLoadFactor}
              onChange={(e) => setCpuLoadFactor(Number(e.target.value))}
              disabled={loading}
            />
            <input
              type="number"
              min="1"
              max="1000"
              step="1"
              value={cpuLoadFactor}
              onChange={(e) => setCpuLoadFactor(Number(e.target.value))}
              disabled={loading}
              className="slider-number"
            />
          </div>
          <p className="slider-hint">
            factor=1 ≈ 10 ms côté backend, factor=1000 ≈ 10 s.
          </p>
        </div>
      </fieldset>

      <div className="compute-actions">
        {Object.entries(ENDPOINTS).map(([key, { label }]) => (
          <button
            key={key}
            type="button"
            className="btn btn-primary"
            onClick={() => runCompute(key)}
            disabled={loading}
          >
            {loading && lastEndpoint === key ? 'Calcul…' : label}
          </button>
        ))}
      </div>

      {loading && (
        <p className="compute-hint">
          Calcul en cours (factor = {cpuLoadFactor})…
        </p>
      )}

      {result && lastEndpoint && !loading && (
        <div className="form-panel result-panel">
          <h2>
            Résultat : {ENDPOINTS[lastEndpoint].label.toLowerCase()}
          </h2>

          <dl className="result-grid">
            {Object.entries(FIELD_LABELS)
              .filter(([key]) => key in result)
              .map(([key, label]) => (
                <div className="result-row" key={key}>
                  <dt>{label}</dt>
                  <dd>{formatValue(key, result[key])}</dd>
                </div>
              ))}
          </dl>

          {lastEndpoint === 'ranking' && Array.isArray(result.ranking) && (
            <table className="data-table ranking-table">
              <thead>
                <tr>
                  <th>Rang</th>
                  <th>Étudiant</th>
                  <th>Moyenne</th>
                </tr>
              </thead>
              <tbody>
                {result.ranking.map((r) => (
                  <tr key={r.student_id}>
                    <td>{r.rank}</td>
                    <td>
                      {r.first_name} {r.last_name}
                    </td>
                    <td>{r.average.toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          <details className="json-details">
            <summary>Voir le JSON brut</summary>
            <pre>{JSON.stringify(result, null, 2)}</pre>
          </details>

          {durationMs !== null && (
            <p className="duration-line">
              Durée côté client :{' '}
              <strong>{(durationMs / 1000).toFixed(3)}</strong> s
            </p>
          )}
        </div>
      )}
    </section>
  )
}
