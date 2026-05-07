# Odoo Shift - Interface Web

## Demarrage

```bash
oshift web
```

Le serveur demarre sur `http://127.0.0.1:8080` par defaut.

Options disponibles :

```bash
oshift web --host 0.0.0.0 --port 9000
```

| Option   | Defaut      | Description         |
|----------|-------------|---------------------|
| `--host` | `127.0.0.1` | Adresse d'ecoute    |
| `--port` | `8080`      | Port d'ecoute       |

---

## Pages disponibles

| URL                          | Description                              |
|------------------------------|------------------------------------------|
| `/`                          | Dashboard principal (5 formulaires)      |
| `/snapshots`                 | Liste des snapshots                      |
| `/snapshots/{id}`            | Detail d'un snapshot                     |
| `/analyses`                  | Liste des analyses                       |
| `/analysis/{id}`             | Detail d'une analyse (model/field diffs) |
| `/plans`                     | Liste des plans de migration             |
| `/plan/{id}`                 | Detail d'un plan (operations SQL)        |
| `/executions`                | Liste des executions                     |
| `/execution/{id}`            | Detail d'une execution (logs)            |
| `/validations`               | Liste des validations                    |
| `/validations/{id}`          | Detail d'une validation (checks)         |
| `/operations/{task_id}`      | Suivi en temps reel d'une operation      |

---

## Workflow complet

Le dashboard (`/`) presente 5 cartes correspondant aux 5 etapes du pipeline de migration :

### 1. Snapshot - Capturer un schema

Remplir le formulaire de connexion :
- **Host** : adresse IP ou hostname du serveur PostgreSQL (ex: `192.168.1.50`, `db.example.com`)
- **Port** : port PostgreSQL (defaut `5432`)
- **User** : utilisateur PostgreSQL (ex: `odoo`)
- **Password** : mot de passe (optionnel si pg_hba.conf le permet)
- **Database Name** : nom de la base Odoo (ex: `odoo16`)
- **SSL Mode** : niveau de securite SSL (defaut `prefer`, voir ci-dessous)
- **Odoo Version** : optionnel, auto-detecte si omis

L'interface construit automatiquement l'URL PostgreSQL a partir de ces champs.

> **Modes SSL disponibles :**
>
> | Mode          | Description                                              |
> |---------------|----------------------------------------------------------|
> | `disable`     | Pas de SSL                                               |
> | `allow`       | SSL si le serveur le propose                             |
> | `prefer`      | SSL si possible, sinon non chiffre (defaut)              |
> | `require`     | SSL obligatoire, pas de verification du certificat       |
> | `verify-ca`   | SSL + verifie que le certificat est signe par une CA     |
> | `verify-full` | SSL + verifie CA + verifie que le hostname correspond    |

Cliquer sur **Capture Snapshot**. Vous etes redirige vers la page de progression en temps reel. Une fois termine, le snapshot apparait dans `/snapshots`.

> Pour comparer deux versions, il faut capturer **deux snapshots** : un de la base source et un de la base cible.

### 2. Analyze - Comparer deux snapshots

Selectionner :
- **Source Snapshot** : le snapshot de l'ancienne version
- **Target Snapshot** : le snapshot de la nouvelle version

Cliquer sur **Run Analysis**. Le resultat (SchemaDiff) liste tous les changements detectes : modeles ajoutes/supprimes/renommes, champs modifies, etc.

### 3. Plan - Generer le plan de migration

Selectionner :
- **Analysis** : l'analyse a utiliser
- **Source Snapshot** : optionnel, permet de filtrer les tables existantes

Cliquer sur **Generate Plan**. Le plan contient toutes les operations SQL necessaires, ordonnees par phase (pre-validation, schema, data, post-migration, post-validation).

### 4. Migrate - Executer la migration

Selectionner :
- **Plan** : le plan a executer
- **Database URL** : la base cible
- **Mode** :
  - `dry_run` (defaut) : execute puis annule (ROLLBACK) - aucune modification
  - `explain` : affiche le SQL sans l'executer
  - `live` : execute et commite les changements
- **On Failure** : `abort` (arrete tout) ou `skip` (continue)

Cliquer sur **Execute Migration**.

> **Protection** : une seule migration peut tourner a la fois. Si une migration est deja en cours, le serveur renvoie une erreur 409.

### 5. Validate - Verifier la base

Selectionner :
- **Database URL** : la base a verifier
- **Phase** : `pre` (avant migration) ou `post` (apres migration)
- **Plan** et **Pre Snapshot** : optionnels, utilises pour les post-checks

Cliquer sur **Run Validation**. Le rapport liste tous les checks avec leur statut (passed/warning/failed).

---

## Persistence

Toutes les donnees sont stockees en fichiers JSON dans le repertoire `oshift_workspace/` :

```
oshift_workspace/
  snapshots/       # snap_20260506_a1b2c3.json
  analyses/        # analysis_20260506_d4e5f6.json
  plans/           # plan_20260506_789abc.json
  executions/      # exec_20260506_def012.json
  validations/     # val_20260506_345678.json
```

Ce repertoire est cree automatiquement au demarrage du serveur. Les donnees **persistent entre les redemarrages**.

Pour changer l'emplacement, ajouter dans `oshift.toml` :

```toml
[web]
workspace_dir = "/chemin/vers/mon/workspace"
```

### Import de fichiers existants

Vous pouvez aussi **uploader** des fichiers JSON generes par le CLI (`oshift snapshot`, `oshift analyze`, etc.) via les boutons "Upload" sur les pages de liste, ou simplement copier les fichiers JSON dans le sous-dossier correspondant.

---

## Suivi en temps reel (SSE)

Chaque operation lancee depuis le dashboard cree une tache background. La page `/operations/{task_id}` affiche :

- Le **statut** de la tache (pending, running, completed, failed)
- Une **barre de progression**
- Un **flux d'evenements en direct** via Server-Sent Events (SSE)
- Un **lien vers le resultat** une fois l'operation terminee

Les evenements sont emis par le pipeline (EventBus) et transmis au navigateur en temps reel via un pont asynchrone.

---

## API REST

Tous les endpoints API sont disponibles sous `/api/` :

### Operations (lancement de taches)

```
POST /api/operations/snapshot    {"db_url": "...", "version": "16.0"}
POST /api/operations/analyze     {"source_snapshot_id": "...", "target_snapshot_id": "..."}
POST /api/operations/plan        {"analysis_id": "...", "source_snapshot_id": "..."}
POST /api/operations/migrate     {"plan_id": "...", "db_url": "...", "mode": "dry_run"}
POST /api/operations/validate    {"db_url": "...", "phase": "pre"}
GET  /api/operations/            Liste des taches
GET  /api/operations/{id}/stream SSE stream d'evenements
```

### CRUD

```
GET  /api/snapshots/             Liste des snapshots
POST /api/snapshots/upload       Upload JSON (multipart)
GET  /api/snapshots/{id}         Detail

GET  /api/analysis/              Liste des analyses
POST /api/analysis/upload        Upload JSON
GET  /api/analysis/{id}          Detail
GET  /api/analysis/{id}/models   Changements de modeles
GET  /api/analysis/{id}/fields   Changements de champs

GET  /api/plans/                 Liste des plans
POST /api/plans/upload           Upload JSON
GET  /api/plans/{id}             Detail
GET  /api/plans/{id}/operations  Operations (filtre par phase)

GET  /api/executions/            Liste des executions
GET  /api/executions/{id}        Detail

GET  /api/validations/           Liste des validations
GET  /api/validations/{id}       Detail avec checks
```

---

## Exemple rapide

```bash
# 1. Demarrer le serveur
oshift web

# 2. Ouvrir http://127.0.0.1:8080 dans le navigateur

# 3. Dashboard : remplir le formulaire Snapshot avec l'URL de votre base Odoo 16
#    → Capture automatique → redirection vers la page de progression

# 4. Repeter pour la base Odoo 17

# 5. Formulaire Analyze : selectionner les deux snapshots
#    → Genere le diff entre les deux versions

# 6. Formulaire Plan : selectionner l'analyse
#    → Genere le plan SQL

# 7. Formulaire Migrate : selectionner le plan, mode "dry_run"
#    → Execute sans modifier la base (test)

# 8. Formulaire Validate : phase "post", URL de la base
#    → Verifie l'integrite apres migration
```
