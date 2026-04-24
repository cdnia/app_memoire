// ----------------------------------------------------------------------
// Composant racine de l'application.
// ----------------------------------------------------------------------
// Organise la barre de navigation et les trois routes principales de
// l'interface d'administration académique :
//
//   - /students : liste et gestion des étudiants
//   - /grades   : consultation des notes par étudiant
//   - /compute  : déclenchement du calcul intensif pour les
//                 expérimentations d'autoscaling
//
// La route « / » redirige vers /students pour éviter une page vide au
// chargement initial. Toute URL non reconnue renvoie une page 404
// minimaliste définie en fin de <Routes>.
//
// NavLink expose la prop render `isActive` qui permet de styliser le
// lien correspondant à la route courante ; on la branche sur la classe
// CSS `active` dans src/App.css.
// ----------------------------------------------------------------------
import { NavLink, Navigate, Route, Routes } from 'react-router'
import Students from './views/Students.jsx'
import Grades from './views/Grades.jsx'
import Compute from './views/Compute.jsx'
import './App.css'

function NotFound() {
  return (
    <section>
      <h1>404 — page introuvable</h1>
      <p>L'URL demandée ne correspond à aucune vue connue.</p>
    </section>
  )
}

export default function App() {
  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="app-brand">Academic API — console</div>
        <nav className="app-nav">
          <NavLink to="/students" className={({ isActive }) => (isActive ? 'active' : '')}>
            Étudiants
          </NavLink>
          <NavLink to="/grades" className={({ isActive }) => (isActive ? 'active' : '')}>
            Notes
          </NavLink>
          <NavLink to="/compute" className={({ isActive }) => (isActive ? 'active' : '')}>
            Calcul intensif
          </NavLink>
        </nav>
      </header>

      <main className="app-main">
        <Routes>
          <Route path="/" element={<Navigate to="/students" replace />} />
          <Route path="/students" element={<Students />} />
          <Route path="/grades" element={<Grades />} />
          <Route path="/compute" element={<Compute />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </main>
    </div>
  )
}