// ----------------------------------------------------------------------
// Point d'entrée de l'application React.
// ----------------------------------------------------------------------
// createRoot monte le composant racine <App /> dans la div #root
// définie dans index.html.
//
// <BrowserRouter> de react-router v7 (mode déclaratif « library mode »)
// enveloppe toute l'application et fournit le contexte de routing aux
// composants enfants. Il active l'API HTML5 pushState/popState pour
// gérer les changements d'URL sans rechargement de page.
//
// <StrictMode> ne modifie pas l'UI ; il active en développement des
// vérifications supplémentaires (double rendu des composants, détection
// des effets non idempotents, etc.) qui aident à repérer des bugs
// latents avant qu'ils n'apparaissent en production.
// ----------------------------------------------------------------------
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import './index.css'
import App from './App.jsx'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
)
