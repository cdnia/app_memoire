# Validation end-to-end de la stack d'observabilité

**Sous-étape 7l du chapitre 3 § 3.1.4 « Réalisation »**
**Date des tests : 7 mai 2026**
**Sommet git testé : `83de40e` (sub-step 7k clôturée)**

---

## 1. Contexte

L'étape 7 du plan d'implémentation a déployé une stack d'observabilité
complète sur le cluster `kind` local, articulée autour de trois piliers :

- **Prometheus** comme base de séries temporelles, alimentée par
  `kube-prometheus-stack` (sub-steps 7d-7e), des `ServiceMonitor`
  applicatifs (sub-steps 7f-7g) et le `prometheus-postgres-exporter`
  (sub-step 7h).
- **Loki** comme base de logs (sub-step 7i-1), alimentée par un
  `Grafana Alloy` déployé en `DaemonSet` (sub-step 7i-2) qui lit
  les logs des pods depuis `/var/log/pods/` et les pousse vers Loki.
- **Grafana** comme couche de visualisation, configuré avec trois
  datasources (Prometheus auto, Alertmanager auto, Loki via ConfigMap
  provisionné en sub-step 7i-3) et un dashboard custom de 13 panels
  construit en trois sous-passes incrémentales (7j-α, 7j-β, 7j-γ).

Chaque sub-step a été validée individuellement par des contrôles
programmatiques (API Prometheus, API Loki, API Grafana) au moment
de son intégration. La présente sous-étape 7l vérifie que ces trois
piliers fonctionnent **conjointement** sur un scénario réaliste,
et constitue le pré-requis empirique pour les expériences
d'autoscaling du chapitre 3 § 3.2.

---

## 2. Procédure

Trois tests séquentiels ont été exécutés sur le cluster déployé
au sommet `83de40e` :

### Test T1 — Pipeline métriques applicatives

**Méthode.** Une boucle shell lancée depuis l'intérieur du cluster
(via `kubectl exec` sur le pod Prometheus, qui dispose d'un client
HTTP et peut atteindre le `Service` ClusterIP du backend) émet
**100 requêtes `GET /api/students`** échelonnées sur ~3 minutes
(`sleep 1.8` entre chaque).

**Vérifications programmatiques.**

- Cumulé `http_requests_total` côté Prometheus = **100** post-injection
  (baseline = 0, le compteur in-memory de `prometheus_client` est
  réinitialisé à chaque restart de pod backend).
- Quantile P95 de la latence backend, calculé via
  `histogram_quantile(0.95, sum by (le) (rate(...)))` sur l'histogramme
  `http_request_duration_highr_seconds_bucket` : **24.8 ms** —
  ordre de grandeur attendu pour un endpoint SQLAlchemy lisant
  ~5000 lignes en SELECT léger.
- Décomposition par pod : trafic réparti `0.0741 req/s` sur
  `backend-...-98cq8` et `0.0630 req/s` sur `backend-...-qhzn7`,
  soit une asymétrie de ~52/48 cohérente avec le round-robin du
  `Service` ClusterIP de Kubernetes.

**Vérifications visuelles** (dashboard Grafana
`http://localhost:3001/d/app-memoire-overview`).

- Panel « Backend RPS » : courbe en cloche entre 21:25 et 21:35,
  pic à `0.185 req/s` et `0.153 req/s` selon le pod.
- Panel « Backend Latence P50/P95/P99 » : trois quantiles en
  ordre croissant correct, P50 à 24 ms (Mean) / 87 ms (Max),
  P95 à 57 ms / 228 ms, P99 à 112 ms / 246 ms.
- Panel « PostgreSQL Transactions/sec » : pic à **34.1 ops/s** au
  Max contre une baseline de ~1.30 ops/s — chaque requête HTTP
  a déclenché plusieurs transactions internes (SELECT principal
  plus métadonnées SQLAlchemy).

### Test T2 — Pipeline logs

**Méthode.** Une boucle de **5 requêtes `GET /api/notexists`**
émises également depuis le pod Prometheus. L'endpoint étant
inexistant, FastAPI retourne `404 Not Found`, ce qui produit
côté Uvicorn une ligne de log identifiable :
`INFO: <ip>:<port> - "GET /api/notexists HTTP/1.1" 404 Not Found`.

**Vérifications programmatiques.**

- Côté HTTP : les 5 requêtes ont bien retourné `404`.
- Côté Loki : interrogation de l'API
  `query_range` avec la requête LogQL
  `{namespace="app-memoire"} |= "404"` sur une fenêtre de 10 minutes.
  **Résultat : 2 streams** retournés, un par pod backend, avec les
  labels `pod`, `container=backend` et `detected_level=info`
  parfaitement propagés par Alloy lors de la lecture des fichiers
  `/var/log/pods/...`.
- Les lignes 404 retrouvées dans Loki ont des timestamps
  (`21:47:08.319` et `21:47:13.349`) qui correspondent exactement
  à la fenêtre d'injection (`21:47:08` → `21:47:14`).

**Note méthodologique.** Le filtre LogQL `|= "404"` est un filtre
par sous-chaîne textuelle ; il matche également des lignes dont
le timestamp contient `.404` (millisecondes). Pour un filtrage
strict du code HTTP, il faudrait recourir à `|~ "404 Not Found"`.
Cette particularité ne remet pas en cause la validation : les
lignes 404 explicites injectées sont présentes dans le résultat
avec les bons labels et timestamps.

### Test T3 — Régression Grafana sous trafic

**Méthode.** Pendant toute la durée des tests T1 et T2 (~5 minutes),
un `kubectl port-forward -n monitoring svc/kps-grafana 3001:80`
était maintenu actif sur l'hôte CachyOS, et un onglet navigateur
affichait le dashboard custom avec rafraîchissement automatique
toutes les 30 secondes.

**Contexte historique.** Lors de la sub-step 7j-β (commit `d7193ae`),
une injection de 50 requêtes similaire avait provoqué un
`Liveness probe failed: context deadline exceeded` sur le pod
Grafana, suivi d'un kill par le kubelet et de la chute du
port-forward. Le sous-dimensionnement initial (50m/128Mi requests,
200m/512Mi limits) avait été identifié comme cause racine et
corrigé par le commit `207acb1` qui a doublé les ressources
(100m/256Mi requests, 500m/1Gi limits).

**Résultat.** Le port-forward est resté stable durant l'intégralité
des tests T1+T2. Aucun `error: lost connection to pod`, aucune
interruption d'affichage du dashboard. Le pod Grafana n'a pas
incrémenté son compteur de restart pendant la fenêtre de test.
Le patch préventif `207acb1` est confirmé efficace sous trafic
applicatif réel.

---

## 3. Conclusion

Les trois piliers de la stack d'observabilité communiquent
correctement entre eux et le pipeline complet
`application → scrape Prometheus / log shipping Alloy → Grafana`
fonctionne de bout en bout. La stack est apte à servir de support
de mesure pour les expériences d'autoscaling du chapitre 3 § 3.2,
qui utiliseront k6 comme générateur de charge à la place de la
boucle `wget` minimaliste de cette validation.

L'incident de sous-dimensionnement Grafana observé en sub-step 7j-β,
puis corrigé en `207acb1`, illustre l'importance de tests
end-to-end sous charge — qui ne sont pas remplaçables par une
simple validation pièce par pièce. Cette leçon est conservée
pour la conception des scénarios de charge du chapitre 3 § 3.2.

---

## 4. Reproductibilité

Pour reproduire ces tests :

1. Déployer l'application : `./scripts/deploy.sh`
2. Déployer la stack d'observabilité : `./scripts/deploy-observability.sh`
3. Ouvrir un port-forward Grafana :
   `kubectl port-forward -n monitoring svc/kps-grafana 3001:80`
4. Ouvrir le dashboard dans un navigateur :
   `http://localhost:3001/d/app-memoire-overview`
   (login `admin` / `memoire-m2-2026`)
5. Exécuter les boucles `wget` documentées en section 2 depuis
   l'onglet de terminal de l'hôte.

L'historique git complet de la construction de la stack est
disponible entre les commits `39fe34c` (création du namespace
monitoring) et `83de40e` (script de déploiement idempotent),
soit 16 commits documentant chaque sous-étape de l'étape 7.
