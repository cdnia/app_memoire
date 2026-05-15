# Validation du pipeline CI/CD (étape 8 du chapitre 3)

> **Document de validation académique.** Trace les choix techniques, les
> résultats empiriques et les points de vigilance de la pipeline CI mise
> en place à l'étape 8 du chapitre 3 du mémoire (section 3.1.4.8).
> Référence pour la reproductibilité de l'environnement et pour la
> rédaction du chapitre.

## 1. Introduction et périmètre

L'étape 8 vise à automatiser, via GitHub Actions, le build et le push des
images Docker du backend et du frontend vers le registry GitHub Container
Registry (GHCR), ainsi qu'à instaurer un linting YAML sur l'intégralité du
dépôt.

Le périmètre **exclut explicitement** :

- Le déploiement automatique sur le cluster `kind` local (relèverait du CD,
  pas du CI ; le cluster est local et inaccessible aux runners GitHub).
- L'exécution des tests d'autoscaling (étape 10 du chapitre 3).
- Les tests unitaires backend (hors périmètre de cette étape, le backend
  applicatif étant volontairement minimal et destiné à servir de cible
  pour les expérimentations d'autoscaling).

## 2. Architecture du pipeline CI

```
            push master      pull_request master     workflow_dispatch
                 |                  |                       |
                 +------------------+-----------------------+
                                    |
                                    v
          +-------------------------+-------------------------+
          |                         |                         |
          v                         v                         v
    build-backend.yml         build-frontend.yml         lint.yml
    (paths: backend/**)       (paths: frontend/**)       (pas de filtre)
          |                         |                         |
          v                         v                         v
    checkout                  checkout                   checkout
    setup buildx              setup buildx               setup python 3.13
    login ghcr.io             login ghcr.io              pip install
    meta tags                 meta tags                  yamllint==1.38.0
    build + push              build + push               yamllint .
          |                         |                         |
          v                         v                         v
   ghcr.io/cdnia/             ghcr.io/cdnia/              0 erreur
   app_memoire-backend        app_memoire-frontend        9 warnings
   :latest                    :latest                     attendus
   :master                    :master                     (line-length
   :sha-<short>               :sha-<short>                Grafana JSON)
   + 2 attestations           + 2 attestations
   OCI (provenance, SBOM)     OCI (provenance, SBOM)
```

## 3. Inventaire des workflows

Trois workflows sous `.github/workflows/` :

| Workflow | Trigger | Filtre `paths` | Durée premier run | Statut |
|----------|---------|----------------|-------------------|--------|
| `build-backend.yml` | push, PR, dispatch | `backend/**` + self | 57 s | ✓ |
| `build-frontend.yml` | push, PR, dispatch | `frontend/**` + self | 45 s | ✓ |
| `lint.yml` | push, PR, dispatch | (aucun) | 14 s | ✓ |

Un fichier de configuration yamllint à la racine : `.yamllint`.

## 4. Choix techniques et justifications

Les arbitrages clés effectués en sub-step 8a, formalisés comme décisions
D62 à D81, sont récapitulés ci-dessous.

### 4.1 Registry et authentification

- **D62 — Registry GHCR** (et non Docker Hub). Gratuit, intégré à
  GitHub, authentification native via `GITHUB_TOKEN` sans personal
  access token à gérer. Docker Hub impose des limites de pull strictes
  sur le tier gratuit depuis 2020.
- **D69 — `GITHUB_TOKEN` natif** plutôt qu'un PAT. La permission
  `packages: write` au niveau du job suffit. Doctrine officielle
  GitHub documentée à
  <https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry>.

### 4.2 Triggers, concurrence et filtres

- **D63 — Triggers** : `push` master + `pull_request` master +
  `workflow_dispatch`. Pas de `schedule` (sur-builds inutiles pour un
  projet local). Pas de trigger sur tags (pas de stratégie SemVer
  utilisée).
- **D70 — Concurrence** : `concurrency.group: <workflow>-<ref>` avec
  `cancel-in-progress: true`. Un push successif rapide annule le build
  précédent sur la même branche, économisant des minutes Actions.
- **D71 — Deux workflows séparés** (backend/frontend) plutôt qu'une
  matrix unique. Permet d'appliquer un filtre `paths:` par workflow,
  ce qui est impossible avec une matrix (les `paths` sont au niveau du
  workflow). Un changement de pur frontend ne déclenche pas le build
  backend.

### 4.3 Stratégie de tags

- **D64 — Tags générés par `docker/metadata-action@v6`** :
  - `sha-<7chars>` toujours (tag immuable) ;
  - `<branche>` sur push (`master` en pratique) ;
  - `latest` uniquement sur la branche par défaut
    (`enable={{is_default_branch}}`) ;
  - `pr-<num>` sur PR (mais non pushé, voir D67).

### 4.4 Build options

- **D67 — Push conditionnel** : `push: ${{ github.event_name !=
  'pull_request' }}`. Sur PR le build est effectué (validation que le
  Dockerfile passe en CI) mais l'image n'est pas pushée (évite de
  polluer le registry avec des artefacts éphémères).
- **D68 — Single-arch `linux/amd64`** uniquement. Le cluster `kind` du
  mémoire tourne sur HP ZBook 15 G6 (Intel Core i9-9880H), aucun usage
  arm64 prévu. Multi-arch ralentirait le build d'un facteur ~3 sans
  bénéfice.
- **D66 — Cache GitHub Actions** via `cache-from`/`cache-to: type=gha`,
  scope `backend`/`frontend` séparés. Premier run : cache vide, build
  complet. Runs ultérieurs : couches Python et Node réutilisées.
- **D75 — Attestations SLSA gardées activées** (`provenance` et `sbom`
  par défaut de `docker/build-push-action@v7`). Apparaissent comme
  manifests « untagged » sur la page Packages, normales (cf. L62).

### 4.5 Configuration yamllint

- **D76 — Profil `default` étendu**, quatre overrides :
  - `line-length: max: 200, level: warning` (les manifestes Kubernetes
    et Helm contiennent des annotations et commentaires longs) ;
  - `truthy.check-keys: false` (la clé `on:` des workflows GitHub
    Actions est interprétée comme un booléen par YAML 1.1) ;
  - `document-start: disable` (les manifestes K8s n'ont pas le `---`
    initial) ;
  - `comments-indentation: disable` (Helm values.yaml mêle des niveaux
    de commentaires variables).
- **D77 — Ignore** : `**/node_modules/`, `k8s/observability/charts/`
  (chartes Helm vendues, binaires `.tgz`), `.venv/`, `__pycache__/`.
- **D80 — Pas de `--strict`** : conformément à la doc officielle
  yamllint, `--strict` ferait retourner exit code 2 sur warnings
  seuls. Sans `--strict`, seules les erreurs (exit code 1) bloquent
  la CI. Les warnings restent visibles dans les logs mais
  informationnels.
- **D81 — Pinning explicite** : `yamllint==1.38.0` (release du 13
  janvier 2026). Cohérent avec la doctrine de pinning du reste de la
  stack (`kind 0.31.0`, `Helm 4.1.4`, `kubectl 1.35.0`).

### 4.6 Versions d'actions utilisées

Toutes pinnées au tag majeur, conformément à la recommandation Docker
(<https://docs.docker.com/build/ci/github-actions/>) qui assure les
patchs sans casser le contrat d'API :

| Action | Version pinnée |
|--------|----------------|
| `actions/checkout` | `@v6` |
| `actions/setup-python` | `@v6` |
| `docker/setup-buildx-action` | `@v4` |
| `docker/login-action` | `@v4` |
| `docker/metadata-action` | `@v6` |
| `docker/build-push-action` | `@v7` |

## 5. Résultats empiriques

### 5.1 Premier run de chaque workflow

| Workflow | Commit déclencheur | Durée | Step le plus long |
|----------|--------------------|-------|-------------------|
| build-backend | `6842ca2` | 57 s | Build and push (36 s) |
| build-frontend | `15443a2` | 45 s | Build and push (24 s) |
| lint (run #1) | `15d4934` | 17 s | ÉCHEC (erreur structurelle) |
| lint (run #2 fix) | `61f935f` | 14 s | Install yamllint (5 s) |

### 5.2 Images publiées sur GHCR

À la fin de l'étape 8, deux images sont disponibles sur
`ghcr.io/cdnia/` :

```
ghcr.io/cdnia/app_memoire-backend:latest
ghcr.io/cdnia/app_memoire-backend:master
ghcr.io/cdnia/app_memoire-backend:sha-6842ca2
ghcr.io/cdnia/app_memoire-frontend:latest
ghcr.io/cdnia/app_memoire-frontend:master
ghcr.io/cdnia/app_memoire-frontend:sha-15443a2
```

Plus deux manifests untagged par image (attestations SLSA provenance et
SBOM, cf. D75).

Architecture des images : `linux/amd64` (D68). La page « OS / Arch » de
GHCR affiche un second manifest `unknown/unknown` qui correspond aux
attestations OCI sans plateforme matérielle (cf. L62).

### 5.3 Cas particulier : échec du premier run lint

Le premier run du workflow `lint.yml` (commit `15d4934`) a échoué en 17
secondes avec deux erreurs et neuf warnings. Cause racine unique : le
fichier `k8s/cluster/kind-config.yaml` n'avait pas de saut de ligne
terminal (`\n` final manquant après `workload: observability`). La
règle `new-line-at-end-of-file` est en `level: error` dans le profil
`default` de yamllint, donc bloquante même sans `--strict` (logique
POSIX : un fichier texte sans `\n` final n'a pas de dernière ligne
valide).

Fix : un seul byte ajouté à `kind-config.yaml`
(`printf '\n' >> k8s/cluster/kind-config.yaml`).

Commit du fix : `61f935f fix: Add trailing newline to kind-config.yaml`.

Run lint #2 sur le fix : succès en 14 secondes.

## 6. Points de vigilance et limitations connues

### 6.1 Neuf warnings persistants sur le dashboard Grafana

Le fichier `k8s/observability/40-grafana-dashboard-app-memoire.yaml`
émet neuf warnings `line-length` (entre 218 et 448 caractères) sur les
lignes 100, 139, 198, 237, 276, 353, 389, 536, 577.

Ces lignes correspondent aux requêtes PromQL/LogQL et aux légendes de
panels embarquées dans le JSON Grafana stocké sous forme de ConfigMap.
Wrapper ces lignes en YAML block scalars casserait le JSON (Grafana
n'évaluerait plus les requêtes). Les warnings sont donc **acceptés
comme inhérents à la nature du fichier**, conformément à D80 (warnings
informationnels, non bloquants).

### 6.2 Visibilité des packages

Par défaut, les packages publiés sur GHCR sont **privés**. Pour rendre
le package public (utile pour la reproductibilité externe du mémoire),
aller dans les paramètres du package sur la page GitHub correspondante
(panneau de droite « Package settings » > « Change visibility »).

À ce stade de l'étape 8, les deux packages restent privés. La décision
de publication finale sera prise en clôture de mémoire.

### 6.3 Pas de déploiement automatique

La CI s'arrête au `push` de l'image sur GHCR. Le déploiement sur le
cluster `kind` reste manuel via `scripts/deploy-app.sh`, conformément
au périmètre fixé. Étendre la CI vers du CD nécessiterait soit un
runner self-hosted sur la machine du cluster (rejeté pour des raisons
de portée du mémoire), soit une exécution périodique de
`scripts/deploy-app.sh` côté machine locale.

### 6.4 Granularité du déclenchement

Les filtres `paths` du workflow backend et frontend reposent sur le
chemin des fichiers modifiés. Une modification touchant uniquement la
documentation (fichiers `.md`) ne déclenche **aucun** workflow build.
C'est le comportement souhaité, mais signifie qu'une mise à jour de
documentation seule ne re-tague pas `latest` (le commit n'a alors pas
de nouvelle image associée). Pour forcer un rebuild sans modification
de code, utiliser `workflow_dispatch` depuis l'UI GitHub Actions.

## 7. Reproductibilité depuis un fork

Pour qu'un fork de ce dépôt fasse fonctionner les trois workflows :

1. **Activer GitHub Actions** dans l'onglet Actions du fork.
2. **Aucun secret supplémentaire à configurer** : `GITHUB_TOKEN` est
   injecté automatiquement par GitHub, et `packages: write` est
   suffisant pour pousser sur ghcr.io sous le namespace du fork.
3. Pousser un changement (ou déclencher manuellement via
   `workflow_dispatch`).
4. Le nom de l'image sera automatiquement
   `ghcr.io/<owner-du-fork>/<repo>-{backend,frontend}` grâce au calcul
   dynamique de `IMAGE_NAME` via `${GITHUB_REPOSITORY,,}` (bash 4+
   parameter expansion qui force le lowercase, requis par la spec
   OCI image name).

## 8. Évolutions futures (hors périmètre étape 8)

Les améliorations suivantes pourraient être envisagées au-delà du
périmètre du mémoire :

- **`kubeconform`** : validation des manifestes K8s contre le schéma
  de l'API Server. Pertinent surtout après l'étape 9 (autoscaling),
  où la densité de manifestes augmentera.
- **Tests pytest backend** : exécutés en CI avant le build d'image.
  Nécessite l'écriture préalable de tests unitaires.
- **Scan de vulnérabilités** : `trivy` ou `grype` sur les images
  buildées, pour la dimension sécurité de la chaîne d'approvisionnement.
- **Multi-arch (amd64 + arm64)** : si l'environnement de test évolue
  vers des runners ou des clusters arm64.

---

*Document généré à la clôture de la sub-step 8e du chapitre 3.*