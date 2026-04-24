// ----------------------------------------------------------------------
// Helper centralisé d'appels HTTP vers le backend FastAPI.
// ----------------------------------------------------------------------
// Objectif : factoriser trois responsabilités récurrentes côté front —
// la construction de l'URL (préfixage par VITE_API_URL), la négociation
// du content-type JSON, et la traduction des statuts HTTP non-2xx en
// erreurs JavaScript exploitables dans un try/catch côté appelant.
//
// Les vues (Students, Grades, Compute) ne manipulent jamais
// directement window.fetch — elles passent toutes par fetchJson. Cela
// garantit un comportement uniforme sur l'ensemble de l'application :
// même format d'erreur, même gestion des réponses vides, même
// sérialisation JSON des payloads.
//
// VITE_API_URL est défini dans frontend/.env (non committé) et
// documenté dans frontend/.env.example. En production, une autre
// valeur (URL publique du backend) sera injectée au build.
// ----------------------------------------------------------------------

const API_URL = import.meta.env.VITE_API_URL

if (!API_URL) {
  throw new Error(
    'VITE_API_URL is not defined. Create frontend/.env from .env.example.'
  )
}

/**
 * Fabrique un message d'erreur lisible à partir de la réponse HTTP.
 *
 * FastAPI renvoie systématiquement un corps JSON {"detail": "..."}
 * pour les erreurs métier (404, 409, 422), et pour les 422 de
 * validation Pydantic, "detail" est une liste d'objets. On gère les
 * deux cas pour fournir un message utilisable par la vue.
 */
async function buildErrorMessage(response) {
  let detail = `HTTP ${response.status}`
  try {
    const body = await response.json()
    if (typeof body.detail === 'string') {
      detail = `HTTP ${response.status}: ${body.detail}`
    } else if (Array.isArray(body.detail) && body.detail.length > 0) {
      // Violation Pydantic : liste d'objets {loc, msg, type}.
      // On agrège les messages pour donner un résumé lisible.
      const messages = body.detail
        .map((v) => `${v.loc?.join('.') ?? '?'}: ${v.msg ?? 'invalid'}`)
        .join(' · ')
      detail = `HTTP ${response.status}: ${messages}`
    }
  } catch {
    // Corps non-JSON ou vide : on garde juste le code HTTP.
  }
  return detail
}

/**
 * Exécute une requête HTTP vers le backend et renvoie le corps JSON.
 *
 * @param {string} path - chemin relatif (ex. "/api/students")
 * @param {object} options - options fetch standards, avec en plus :
 *   - body: objet JS (sera sérialisé en JSON automatiquement)
 * @returns {Promise<any>} le corps JSON parsé, ou null si 204
 * @throws {Error} si la réponse HTTP est non-2xx
 */
export async function fetchJson(path, options = {}) {
  const { body, headers, ...rest } = options

  const finalHeaders = {
    Accept: 'application/json',
    ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
    ...headers,
  }

  const response = await fetch(`${API_URL}${path}`, {
    ...rest,
    headers: finalHeaders,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })

  if (!response.ok) {
    throw new Error(await buildErrorMessage(response))
  }

  // 204 No Content : pas de corps à parser.
  if (response.status === 204) {
    return null
  }

  return response.json()
}
