# Plateforme expérimentale — Étude comparative de l'autoscaling Kubernetes pour applications académiques

## Contexte

Ce dépôt contient le code source et les artefacts techniques du prototype expérimental développé dans le cadre d'un mémoire de Master 2 Recherche en Informatique, option Ingénierie Logicielle et Système d'Information Informatisé.

Le projet met en œuvre une étude comparative empirique de sept stratégies d'autoscaling Kubernetes, évaluées face à quatre scénarios de charge représentatifs d'une application académique (consultation de notes, inscriptions, publication de résultats, période creuse).

## Problématique

La littérature documente individuellement les mécanismes d'autoscaling de Kubernetes (HPA, VPA, Cluster Autoscaler, KEDA), mais peu de travaux étudient leurs *combinaisons* ni ne traitent spécifiquement des **applications académiques**, dont les profils de charge saisonniers et les contraintes budgétaires des institutions publiques créent pourtant des défis opérationnels distincts.

Ce prototype alimente une évaluation quantitative de ces stratégies sur les quatre familles de métriques des *Four Golden Signals* (Google SRE) : temps de réponse, stabilité, utilisation des ressources, simplicité opérationnelle.

## Stratégies évaluées

| ID  | Stratégie                 | Mécanisme principal                                   |
| --- | ------------------------- | ----------------------------------------------------- |
| S1  | HPA (CPU)                 | Scaling horizontal sur utilisation CPU                |
| S2  | HPA (Custom Metrics)      | Scaling horizontal sur latence P95 et RPS             |
| S3  | VPA (In-Place)            | Scaling vertical avec redimensionnement sans redémarrage |
| S4  | HPA + VPA                 | Combinaison horizontale (CPU) et verticale (mémoire)  |
| S5  | HPA + Cluster Autoscaler  | Scaling des pods + scaling des nodes                  |
| S6  | KEDA                      | Scaling événementiel avec scale-to-zero               |
| S7  | Baseline                  | Aucun autoscaling (2 réplicas fixes, référence)       |

## Scénarios de charge

| ID  | Scénario                  | Durée  | VUs max | Profil dominant                          |
| --- | ------------------------- | ------ | ------- | ---------------------------------------- |
| L1  | Charge normale            | 15 min | 50      | Consultations et modifications régulières |
| L2  | Pic d'inscriptions        | 20 min | 200     | Écritures massives en base               |
| L3  | Publication de résultats  | 15 min | 300     | Lectures brutales et simultanées         |
| L4  | Période creuse            | 20 min | 10      | Trafic minimal + traitements batch       |

## Stack technique

- **Back-end :** FastAPI (Python 3.14)
- **Front-end :** React + Vite
- **Base de données :** PostgreSQL
- **Orchestration :** Kubernetes via kind (cluster multi-nodes local)
- **Observabilité :** Prometheus, Grafana, Metrics Server, Prometheus Adapter
- **Autoscaling :** HPA, VPA, Cluster Autoscaler (provider kind), KEDA
- **Test de charge :** k6
- **CI/CD :** GitHub Actions
- **Conteneurisation :** Docker (builds multi-étapes)

## Structure du dépôt

```
app_memoire/
├── backend/          # API REST FastAPI (endpoints /api/students, /api/grades, /api/compute)
├── frontend/         # Interface React + Vite
├── database/         # Scripts de seeding (5 000 étudiants, 50 matières, 100 000 notes)
├── docker/           # Configurations Docker transverses
├── k8s/              # Manifestes Kubernetes
│   ├── cluster/      # Configuration du cluster kind
│   ├── base/         # Ressources applicatives (Namespace, ConfigMap, Secret, Deployments, Services, StatefulSet PostgreSQL)
│   └── autoscaling/  # Stratégies S1 à S7 (un sous-dossier par stratégie)
├── observability/    # Valeurs Helm et configurations (kube-prometheus-stack, Prometheus Adapter, KEDA)
├── loadtest/         # Scripts k6 (scénarios L1 à L4)
├── scripts/          # Scripts d'orchestration des 140 exécutions expérimentales
├── .github/workflows/ # Pipelines CI/CD
└── docs/             # Notes techniques internes
```
## Reproductibilité

L'ensemble de la plateforme est conçu pour s'exécuter sur une machine unique, sans dépendance cloud. Les versions exactes des outils seront documentées au fur et à mesure dans les dossiers concernés.

> **Statut du projet :** en cours de développement. Les instructions d'installation, d'exécution et de reproduction des expériences seront ajoutées au fur et à mesure de l'avancement.

## Licence

Ce projet est distribué sous licence MIT (fichier `LICENSE` à venir).

## Auteur

*À compléter ultérieurement.*