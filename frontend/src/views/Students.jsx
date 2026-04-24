// ----------------------------------------------------------------------
// Vue « Étudiants ».
// ----------------------------------------------------------------------
// Fonctionnalités :
//   - Tableau des étudiants avec filtre par cohorte (L1/L2/L3) branché
//     sur GET /api/students[?cohort=...].
//   - Formulaire de création branché sur POST /api/students, avec
//     restitution inline des erreurs backend (409 email existant, 422
//     validation Pydantic).
//
// Patterns React :
//   - useEffect déclenche le chargement initial et se relance quand le
//     filtre change, ce qui transforme la prop de filtre en source de
//     vérité : pas de fetch manuel depuis le onChange du select.
//   - États loading/data/error séparés pour que la vue puisse rendre
//     les trois scénarios sans ambiguïté.
//   - Les apparences (tableau, formulaire, messages d'erreur) sont
//     stylées dans App.css avec les variables CSS globales, pas en CSS
//     inline, pour rester cohérent avec le reste de l'application.
// ----------------------------------------------------------------------
import { useEffect, useState } from 'react'
import { fetchJson } from '../api.js'

const EMPTY_FORM = {
  first_name: '',
  last_name: '',
  email: '',
  cohort: 'L1',
  enrollment_year: new Date().getFullYear(),
}

export default function Students() {
  const [students, setStudents] = useState([])
  const [cohortFilter, setCohortFilter] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const [formOpen, setFormOpen] = useState(false)
  const [formData, setFormData] = useState(EMPTY_FORM)
  const [formError, setFormError] = useState(null)
  const [formSubmitting, setFormSubmitting] = useState(false)

  // Chargement initial et à chaque changement du filtre.
  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError(null)

    const path = cohortFilter
      ? `/api/students?cohort=${cohortFilter}`
      : '/api/students'

    fetchJson(path)
      .then((data) => {
        if (!cancelled) {
          setStudents(data)
          setLoading(false)
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err.message)
          setLoading(false)
        }
      })

    // Nettoyage : si l'utilisateur change de filtre avant la fin de la
    // requête en cours, on ignore son résultat pour éviter les
    // interleavings qui afficheraient les anciens résultats.
    return () => {
      cancelled = true
    }
  }, [cohortFilter])

  async function handleSubmit(e) {
    e.preventDefault()
    setFormSubmitting(true)
    setFormError(null)
    try {
      const created = await fetchJson('/api/students', {
        method: 'POST',
        body: {
          ...formData,
          enrollment_year: Number(formData.enrollment_year),
        },
      })
      // Ajout local optimiste : si l'étudiant correspond au filtre
      // courant, on l'insère en tête du tableau. Sinon, on laisse la
      // liste telle quelle (sinon il apparaîtrait alors qu'il est
      // filtré).
      if (!cohortFilter || created.cohort === cohortFilter) {
        setStudents((prev) => [created, ...prev])
      }
      setFormData(EMPTY_FORM)
      setFormOpen(false)
    } catch (err) {
      setFormError(err.message)
    } finally {
      setFormSubmitting(false)
    }
  }

function updateField(field, value) {
  setFormData((prev) => ({ ...prev, [field]: value }))
  // Dès que l'utilisateur modifie un champ après une erreur, on efface
  // le message : l'ancien reproche (« email déjà existant », « 422 »)
  // n'a plus de sens en cours de correction. Cela suit la convention
  // UX des formulaires Web et évite l'affichage résiduel observé
  // quand une validation native HTML5 bloque le submit en amont sans
  // déclencher handleSubmit.
  setFormError(null)
}
  return (
    <section>
      <h1>Étudiants</h1>

      {error && <div className="alert alert-error">{error}</div>}

      <div className="toolbar">
        <label>
          Cohorte :{' '}
          <select
            value={cohortFilter}
            onChange={(e) => setCohortFilter(e.target.value)}
          >
            <option value="">(toutes)</option>
            <option value="L1">L1</option>
            <option value="L2">L2</option>
            <option value="L3">L3</option>
          </select>
        </label>
        <span className="toolbar-count">
          {loading ? 'Chargement…' : `${students.length} étudiant(s)`}
        </span>
        <button
          type="button"
          className="btn btn-primary"
          onClick={() => {
            setFormOpen((v) => !v)
            setFormError(null)
          }}
        >
          {formOpen ? 'Annuler' : 'Ajouter un étudiant'}
        </button>
      </div>

      {formOpen && (
        <form className="form-panel" onSubmit={handleSubmit}>
          <div className="form-grid">
            <label>
              Prénom
              <input
                type="text"
                value={formData.first_name}
                onChange={(e) => updateField('first_name', e.target.value)}
                required
              />
            </label>
            <label>
              Nom
              <input
                type="text"
                value={formData.last_name}
                onChange={(e) => updateField('last_name', e.target.value)}
                required
              />
            </label>
            <label>
              Email
              <input
                type="email"
                value={formData.email}
                onChange={(e) => updateField('email', e.target.value)}
                required
              />
            </label>
            <label>
              Cohorte
              <select
                value={formData.cohort}
                onChange={(e) => updateField('cohort', e.target.value)}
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
                value={formData.enrollment_year}
                onChange={(e) => updateField('enrollment_year', e.target.value)}
                required
              />
            </label>
          </div>

          {formError && (
            <div className="alert alert-error">{formError}</div>
          )}

          <div className="form-actions">
            <button
              type="submit"
              className="btn btn-primary"
              disabled={formSubmitting}
            >
              {formSubmitting ? 'Envoi…' : 'Créer'}
            </button>
          </div>
        </form>
      )}

      {!loading && students.length > 0 && (
        <table className="data-table">
          <thead>
            <tr>
              <th>ID</th>
              <th>Nom</th>
              <th>Cohorte</th>
              <th>Année</th>
              <th>Email</th>
            </tr>
          </thead>
          <tbody>
            {students.map((s) => (
              <tr key={s.id}>
                <td>{s.id}</td>
                <td>{s.first_name} {s.last_name}</td>
                <td>{s.cohort}</td>
                <td>{s.enrollment_year}</td>
                <td className="cell-email">{s.email}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {!loading && students.length === 0 && !error && (
        <p>Aucun étudiant à afficher.</p>
      )}
    </section>
  )
}
