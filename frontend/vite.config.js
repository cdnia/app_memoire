// ----------------------------------------------------------------------
// Configuration Vite du front-end.
// ----------------------------------------------------------------------
// Documentation : https://vite.dev/config/
//
// Point particulier : server.port = 3000 fixe le port de
// développement à 3000 au lieu du 5173 par défaut de Vite. Ce choix
// reflète la convention historique des projets React (Create React App
// utilisait le port 3000 depuis 2016) et s'aligne avec la
// configuration CORS côté backend FastAPI, qui autorise explicitement
// http://localhost:3000 et http://127.0.0.1:3000.
//
// server.strictPort = true indique à Vite de *sortir en erreur* si le
// port 3000 est déjà occupé, au lieu d'essayer silencieusement le port
// suivant (3001, 3002, etc.). Sans ce garde-fou, le front pourrait
// démarrer sur 3001 sans que l'utilisateur s'en aperçoive, et toutes
// les requêtes fetch vers le backend seraient bloquées par CORS car
// 3001 n'est pas dans la liste allow_origins.
// ----------------------------------------------------------------------
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
      host: '127.0.0.1',
      port: 3000,
      strictPort: true,
    },
})
