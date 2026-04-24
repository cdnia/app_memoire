// ----------------------------------------------------------------------
// Vue « Notes ».
// ----------------------------------------------------------------------
// Consultation des notes d'un étudiant. L'utilisateur choisit un
// étudiant dans un dropdown, la table des notes se recharge avec les
// matières associées. La moyenne est calculée côté client sur les
// notes affichées.
//
// Deux requêtes initiales en parallèle :
//   - GET /api/students pour alimenter le dropdown.
//   - GET /api/subjects pour résoudre les subject_id des notes en
//     couples (code, nom), évitant N requêtes séquentielles quand le
//     tableau est rendu.
//
// Le premier étudiant de la liste est automatiquement sélectionné au
// chargement pour éviter une page vide lors de la navigation vers
// /grades. L'utilisateur peut ensuite changer la sélection.
// ----------------------------------------------------------------------
import { useEffect, useState } from 'react'
import { fetchJson } from '../api.js'

export default function Grades() {
  const [students, setStudents] = useState([])
  const [subjectsById, setSubjectsById] = useState({})
  const [selectedStudentId, setSelectedStudentId] = useState(null)
  const [grades, setGrades] = useState([])

  const [bootstrapLoading, setBootstrapLoading] = useState(true)
  const [gradesLoading, setGradesLoading] = useState(false)
  const [error, setError] = useState(null)

  // Chargement initial : students + subjects en parallèle.
  useEffect(() => {
    let cancelled = false
    setBootstrapLoading(true)
    setError(null)

    Promise.all([fetchJson('/api/students'), fetchJson('/api/subjects')])
      .then(([studentsData, subjectsData]) => {
        if (cancelled) return
        setStudents(studentsData)
        // On indexe les matières par id pour faire du O(1) dans le
        // rendu du tableau des notes plus bas.
        const byId = {}
        for (const s of subjectsData) {
          byId[s.id] = s
        }
        setSubjectsById(byId)
        // Auto-sélection du premier étudiant.
        if (studentsData.length > 0) {
          setSelectedStudentId(studentsData[0].id)
        }
        setBootstrapLoading(false)
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err.message)
          setBootstrapLoading(false)
        }
      })

    return () => {
      cancelled = true
    }
  }, [])

  // Chargement des notes à chaque changement d'étudiant sélectionné.
  useEffect(() => {
    if (selectedStudentId === null) {
      setGrades([])
      return
    }
    let cancelled = false
    setGradesLoading(true)
    setError(null)

    fetchJson(`/api/grades?student_id=${selectedStudentId}`)
      .then((data) => {
        if (!cancelled) {
          setGrades(data)
          setGradesLoading(false)
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err.message)
          setGradesLoading(false)
        }
      })

    return () => {
      cancelled = true
    }
  }, [selectedStudentId])

  // Moyenne simple des scores affichés, calculée côté client.
  const average =
    grades.length > 0
      ? grades.reduce((sum, g) => sum + g.score, 0) / grades.length
      : null

  return (
    <section>
      <h1>Notes</h1>

      {error && <div className="alert alert-error">{error}</div>}

      {bootstrapLoading ? (
        <p>Chargement…</p>
      ) : (
        <>
          <div className="toolbar">
            <label>
              Étudiant :{' '}
              <select
                value={selectedStudentId ?? ''}
                onChange={(e) => setSelectedStudentId(Number(e.target.value))}
                disabled={students.length === 0}
              >
                {students.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.first_name} {s.last_name} ({s.cohort}, {s.enrollment_year})
                  </option>
                ))}
              </select>
            </label>
            <span className="toolbar-count">
              {gradesLoading
                ? 'Chargement…'
                : `${grades.length} note(s)`}
            </span>
            {average !== null && (
              <span className="toolbar-count">
                Moyenne : <strong>{average.toFixed(2)}</strong> / 20
              </span>
            )}
          </div>

          {!gradesLoading && grades.length > 0 && (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Matière</th>
                  <th>Année acad.</th>
                  <th>Note</th>
                </tr>
              </thead>
              <tbody>
                {grades.map((g) => {
                  const subject = subjectsById[g.subject_id]
                  const label = subject
                    ? `${subject.code} — ${subject.name}`
                    : `#${g.subject_id}`
                  return (
                    <tr key={g.id}>
                      <td>{label}</td>
                      <td>{g.academic_year}</td>
                      <td>{g.score.toFixed(2)}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          )}

          {!gradesLoading && grades.length === 0 && !error && selectedStudentId !== null && (
            <p>Aucune note enregistrée pour cet étudiant.</p>
          )}
        </>
      )}
    </section>
  )
}
