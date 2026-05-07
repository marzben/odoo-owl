# Odoo Shift - Guide d'utilisation avec une base de donnees reelle

## Table des matieres

1. [Prerequis](#prerequis)
2. [Installation](#installation)
3. [Configuration](#configuration)
4. [Connexion a une base de donnees reelle](#connexion-a-une-base-de-donnees-reelle)
5. [Workflow complet de migration](#workflow-complet-de-migration)
6. [Reference des commandes CLI](#reference-des-commandes-cli)
7. [Modes d'execution](#modes-dexecution)
8. [Validation et securite](#validation-et-securite)
9. [Reprise apres echec (Checkpoints)](#reprise-apres-echec-checkpoints)
10. [Interface web](#interface-web)
11. [Environnement de test avec Docker](#environnement-de-test-avec-docker)
12. [Bonnes pratiques en production](#bonnes-pratiques-en-production)
13. [Depannage](#depannage)

---

## Prerequis

| Composant | Version minimale | Notes |
|-----------|-----------------|-------|
| Python | 3.11+ | Requis |
| PostgreSQL | 14+ | Serveur cible |
| Odoo (source) | 12.0 a 19.0 | Base a migrer |
| Docker | (optionnel) | Pour environnement de test |

**Permissions PostgreSQL requises :**

L'utilisateur de connexion doit avoir :
- `SELECT` sur toutes les tables (pour les snapshots)
- `SELECT` sur `information_schema` et `pg_catalog` (introspection)
- Pour la migration : `CREATE`, `ALTER`, `DROP`, `INSERT`, `UPDATE`, `DELETE` sur le schema `public`
- Idealement un role superuser ou equivalent pour la migration

---

## Installation

```bash
# Cloner le projet
git clone <url-du-repo> odoo-shift
cd odoo-shift

# Creer un environnement virtuel
python3 -m venv .venv
source .venv/bin/activate    # Linux/macOS
# .venv\Scripts\activate     # Windows

# Installer en mode developpement
pip install -e .

# Verifier l'installation
oshift --version
```

Apres installation, la commande `oshift` est disponible globalement dans le venv.

---

## Configuration

### Fichier oshift.toml

Copiez le template et adaptez :

```bash
cp oshift.toml.example oshift.toml
```

Le fichier `oshift.toml` est recherche dans le repertoire courant puis dans les repertoires parents. Voici la configuration complete avec explications :

```toml
# Odoo Shift Configuration

[database]
# Timeout de connexion en secondes (defaut: 10)
connect_timeout = 10
# Timeout des requetes SQL en millisecondes (defaut: 300000 = 5 min, 0 = illimite)
statement_timeout = 300000

[analysis]
# Score minimum pour considerer un renommage automatique (0.0 - 1.0)
rename_threshold = 0.70
# Score en dessous duquel on demande confirmation a l'utilisateur
rename_confirm_threshold = 0.50
# Poids des signaux pour la detection de renommage (doit totaliser 1.0)
[analysis.weights]
name_similarity = 0.30      # Similarite textuelle du nom
same_ttype = 0.25           # Meme type de champ Odoo
same_relation = 0.15        # Meme relation (many2one, etc.)
xmlid_similarity = 0.20     # Correspondance des XML IDs
same_attributes = 0.10      # Attributs identiques (required, index, etc.)

[migration]
# Mode par defaut : "live", "dry_run", "explain"
default_mode = "dry_run"
# Activer les checkpoints SQLite pour la reprise
enable_checkpoints = true
# Chemin de la base SQLite de checkpoints
checkpoint_db = ".oshift_checkpoints.db"
# Niveau d'isolation des transactions
isolation_level = "serializable"

[validation]
# Executer les checks avant migration
pre_checks = true
# Executer les checks apres migration
post_checks = true
# Echouer la migration si un pre-check a des warnings
strict_pre_checks = false

[reporting]
# Format par defaut des rapports : "html", "json", "markdown"
default_format = "html"
# Repertoire de sortie des rapports
output_dir = "./reports"

[web]
# Adresse de l'interface web
host = "127.0.0.1"
# Port de l'interface web
port = 8080
```

### Recommandations pour la production

```toml
[database]
connect_timeout = 30          # Plus tolerant en prod
statement_timeout = 600000    # 10 minutes pour grosses tables

[migration]
default_mode = "dry_run"      # TOUJOURS dry_run par defaut
enable_checkpoints = true     # TOUJOURS actif en prod

[validation]
strict_pre_checks = true      # Bloquer si problemes detectes
```

---

## Connexion a une base de donnees reelle

### Format de l'URL de connexion

```
postgresql://UTILISATEUR:MOT_DE_PASSE@HOTE:PORT/NOM_BASE
```

**Exemples :**

```bash
# Base locale
postgresql://odoo:odoo@localhost:5432/production_v15

# Serveur distant
postgresql://odoo_admin:SecurePass123@192.168.1.50:5432/odoo_prod

# Avec options SSL
postgresql://odoo:pass@db.example.com:5432/odoo?sslmode=require
```

### Verifier la connexion

Avant d'utiliser Odoo Shift, testez manuellement la connexion :

```bash
# Avec psql
psql "postgresql://odoo:odoo@localhost:5432/production_v15" -c "SELECT version();"

# Verifier les permissions
psql "postgresql://odoo:odoo@localhost:5432/production_v15" -c "SELECT count(*) FROM ir_module_module;"
```

### Securite des mots de passe

- Odoo Shift redacte automatiquement les mots de passe dans les logs
- Ne stockez **jamais** les URLs avec mots de passe dans des fichiers versiones
- Utilisez des variables d'environnement :

```bash
export OSHIFT_SOURCE_DB="postgresql://odoo:secret@localhost:5432/odoo15"
export OSHIFT_TARGET_DB="postgresql://odoo:secret@localhost:5432/odoo16"

oshift snapshot "$OSHIFT_SOURCE_DB" -v 15.0 -o snapshots/source.json
```

---

## Workflow complet de migration

Le processus se deroule en 6 etapes sequentielles :

```
┌──────────┐    ┌──────────┐    ┌─────────┐    ┌──────┐    ┌─────────┐    ┌──────────┐
│ VALIDATE │ -> │ SNAPSHOT │ -> │ ANALYZE │ -> │ PLAN │ -> │ MIGRATE │ -> │ VALIDATE │
│  (pre)   │    │          │    │         │    │      │    │         │    │  (post)  │
└──────────┘    └──────────┘    └─────────┘    └──────┘    └─────────┘    └──────────┘
```

### Principe fondamental

La migration s'applique **sur la base source** (celle qui contient vos donnees).
La base cible ne sert que de **reference** pour savoir a quoi le schema doit ressembler apres migration.

```
Serveur A (votre production)         Serveur B (reference)
┌───────────────────────────┐        ┌───────────────────────────┐
│  Odoo 15 avec vos donnees │        │  Odoo 16 vierge           │
│  → on prend un snapshot   │        │  → on prend un snapshot   │
│  → on applique la migr.   │        │  (jamais modifie)         │
└───────────────────────────┘        └───────────────────────────┘
         │                                    │
         ▼                                    ▼
   snapshot_source.json               snapshot_target.json
         │                                    │
         └────────────── analyze ─────────────┘
                            │
                            ▼
                      analysis.json
                            │
                            ▼
                        plan.json (SQL pour transformer A)
                            │
                            ▼
              oshift migrate plan.json --db "URL_SERVEUR_A"
```

**Concretement :**
- Les deux serveurs n'ont **pas besoin d'etre accessibles en meme temps** pour la migration
- Les snapshots sont des fichiers JSON autonomes (peuvent etre copies entre machines)
- Seul le `oshift snapshot` a besoin d'acceder au serveur distant
- Le `oshift migrate` ne touche que la base source (celle a transformer)

**Workflow pour serveurs distants :**
```bash
# 1. Snapshot depuis le serveur de production (serveur A)
oshift snapshot "postgresql://odoo:pass@serveur-a.prod:5432/odoo15" \
    -v 15.0 -o snapshots/source.json

# 2. Snapshot depuis la reference (serveur B, peut etre local ou distant)
oshift snapshot "postgresql://odoo:pass@serveur-b.ref:5432/odoo16" \
    -v 16.0 -o snapshots/target.json

# 3-4. Analyse et plan (100% local, aucun acces DB requis)
oshift analyze snapshots/source.json snapshots/target.json -o analysis.json
oshift plan analysis.json -o plan.json

# 5. Migration sur le serveur A (transforme son schema)
oshift migrate plan.json --db "postgresql://odoo:pass@serveur-a.prod:5432/odoo15" --dry-run
oshift migrate plan.json --db "postgresql://odoo:pass@serveur-a.prod:5432/odoo15" --yes
```

> **La base de reference (serveur B) peut etre detruite apres le snapshot.**
> Vous pouvez meme la creer temporairement en local avec Docker juste pour prendre le snapshot.

---

### Travailler avec des serveurs distants

L'outil s'installe **une seule fois** sur votre poste de travail. Il se connecte
aux bases distantes via le reseau PostgreSQL (port 5432).

```
┌─────────────────────────────────────────────────────────────────────┐
│  Votre poste local (oshift installe ici uniquement)                │
│                                                                     │
│  oshift snapshot ──→ serveur-A:5432 (production)  → source.json    │
│  oshift snapshot ──→ serveur-B:5432 (reference)   → target.json    │
│  oshift analyze source.json target.json           → analysis.json  │
│  oshift plan analysis.json                        → plan.json      │
│  oshift migrate plan.json --db serveur-A:5432     → execute le SQL │
└─────────────────────────────────────────────────────────────────────┘
```

**Aucune installation requise sur les serveurs distants.**

#### Acces direct (port 5432 ouvert)

```bash
# Tout depuis votre poste local
oshift snapshot "postgresql://odoo:pass@192.168.1.10:5432/prod_v15" -v 15.0 -o source.json
oshift snapshot "postgresql://odoo:pass@192.168.1.20:5432/ref_v16"  -v 16.0 -o target.json
oshift analyze source.json target.json -o analysis.json
oshift plan analysis.json -o plan.json
oshift migrate plan.json --db "postgresql://odoo:pass@192.168.1.10:5432/prod_v15" --yes
```

#### Port PostgreSQL bloque par un firewall : tunnel SSH

Si le port 5432 n'est pas accessible depuis votre reseau, utilisez un tunnel SSH :

```bash
# Terminal 1 : tunnel vers le serveur de production
ssh -N -L 5415:localhost:5432 user@serveur-prod.example.com &

# Terminal 2 : tunnel vers le serveur de reference
ssh -N -L 5416:localhost:5432 user@serveur-ref.example.com &

# Maintenant les bases sont accessibles sur localhost
oshift snapshot "postgresql://odoo:pass@localhost:5415/prod_v15" -v 15.0 -o source.json
oshift snapshot "postgresql://odoo:pass@localhost:5416/ref_v16"  -v 16.0 -o target.json

# Analyse et plan (local, pas besoin de tunnel)
oshift analyze source.json target.json -o analysis.json
oshift plan analysis.json -o plan.json

# Migration (le tunnel vers le serveur prod doit etre actif)
oshift migrate plan.json --db "postgresql://odoo:pass@localhost:5415/prod_v15" --dry-run
oshift migrate plan.json --db "postgresql://odoo:pass@localhost:5415/prod_v15" --yes

# Fermer les tunnels
kill %1 %2
```

#### Aucun acces reseau : copie manuelle des snapshots

En dernier recours, si ni le port 5432 ni SSH ne sont possibles depuis votre poste :

```bash
# Sur le serveur distant : installer oshift et prendre le snapshot
pip install -e .
oshift snapshot "postgresql://odoo:pass@localhost:5432/prod_v15" -v 15.0 -o /tmp/source.json

# Depuis votre poste : recuperer le fichier
scp user@serveur-prod:/tmp/source.json ./snapshots/source.json

# Le reste se fait en local
oshift analyze snapshots/source.json snapshots/target.json -o analysis.json
oshift plan analysis.json -o plan.json

# Pour la migration, il faut un acces reseau au serveur
# → soit tunnel SSH, soit executer oshift migrate directement sur le serveur
```

#### Resume : quand faut-il un acces reseau ?

| Commande | Acces DB requis ? | Serveur concerne |
|----------|-------------------|------------------|
| `oshift snapshot` | Oui (SELECT) | Source OU Reference |
| `oshift analyze` | Non | Aucun (fichiers locaux) |
| `oshift plan` | Non | Aucun (fichiers locaux) |
| `oshift migrate` | Oui (DDL + DML) | Source uniquement |
| `oshift validate` | Oui (SELECT) | Source uniquement |
| `oshift report` | Non | Aucun (fichiers locaux) |

---

### Etape 0 : Preparer l'environnement

```bash
# Creer les repertoires de travail
mkdir -p snapshots reports

# Copier et adapter la configuration
cp oshift.toml.example oshift.toml
```

### Etape 1 : Valider la base source (pre-migration)

```bash
oshift validate "postgresql://odoo:pass@localhost:5432/odoo_prod" --phase pre
```

Cette commande verifie :
- Le module `base` est installe
- Pas de modules en attente de mise a jour
- Pas de doublons dans les XML IDs
- Integrite des cles etrangeres
- Pas de valeurs NULL dans les champs requis
- Avertissement si des crons sont actifs

**Si des erreurs sont detectees, corrigez-les avant de continuer.**

### Etape 2 : Capturer les snapshots

```bash
# Snapshot de la base SOURCE (votre base de production actuelle)
oshift snapshot "postgresql://odoo:pass@localhost:5432/odoo_prod_v15" \
    -v 15.0 \
    -o snapshots/source_v15.json

# Snapshot de la base CIBLE (une instance Odoo vierge de la version cible)
oshift snapshot "postgresql://odoo:pass@localhost:5432/odoo_fresh_v16" \
    -v 16.0 \
    -o snapshots/target_v16.json
```

**Important :** La base cible doit etre une instance Odoo propre de la version souhaitee, initialisee avec les memes modules que la source. Elle sert de **reference** pour connaitre le schema attendu.

**Creer une base de reference temporaire avec Docker :**

Si vous n'avez pas d'instance cible, creez-en une localement juste pour le snapshot :

```bash
# Lancer un PostgreSQL + Odoo 16 temporaire
docker run -d --name pg_ref -e POSTGRES_USER=odoo -e POSTGRES_PASSWORD=odoo \
    -e POSTGRES_DB=ref16 -p 5499:5432 postgres:14

# Attendre que PostgreSQL soit pret
sleep 5

# Initialiser Odoo 16 avec les memes modules que votre production
# (adapter la liste de modules a votre cas)
docker run --rm --link pg_ref:db -e HOST=db -e USER=odoo -e PASSWORD=odoo \
    odoo:16.0 --init base,sale,purchase,account,stock --stop-after-init -d ref16

# Prendre le snapshot
oshift snapshot "postgresql://odoo:odoo@localhost:5499/ref16" -v 16.0 -o snapshots/target.json

# Detruire la reference (plus besoin)
docker stop pg_ref && docker rm pg_ref
```

### Etape 3 : Analyser les differences

```bash
oshift analyze snapshots/source_v15.json snapshots/target_v16.json \
    -o analysis.json
```

Le resultat montre un tableau recapitulatif :
```
┌─────────────────────┬───────┐
│ Metric              │ Count │
├─────────────────────┼───────┤
│ Models Added        │   42  │
│ Models Removed      │   12  │
│ Models Renamed      │    5  │
│ Fields Added        │  318  │
│ Fields Removed      │  156  │
│ Fields Renamed      │   23  │
│ Fields Type Changed │    8  │
│ Total Changes       │  564  │
└─────────────────────┴───────┘
```

### Etape 4 : Generer le plan de migration

```bash
# Mode non-interactif (accepte tout)
oshift plan analysis.json -o plan.json

# Mode interactif (demande confirmation pour les operations risquees)
oshift plan analysis.json -s snapshots/source_v15.json --interactive -o plan.json
```

L'option `-s` / `--source-snapshot` permet de filtrer les vues SQL (tables virtuelles) pour eviter des operations inutiles.

En mode `--interactive`, chaque operation destructive est presentee avec son SQL pour approbation.

### Etape 5 : Executer la migration

**TOUJOURS commencer par un dry-run :**

```bash
# 1. Mode EXPLAIN : voir le SQL sans rien executer
oshift migrate plan.json --db "postgresql://odoo:pass@localhost:5432/odoo_prod_v15" --explain

# 2. Mode DRY_RUN : execute le SQL puis fait un ROLLBACK
oshift migrate plan.json --db "postgresql://odoo:pass@localhost:5432/odoo_prod_v15" --dry-run

# 3. Mode LIVE : execute reellement (ATTENTION : irreversible)
oshift migrate plan.json --db "postgresql://odoo:pass@localhost:5432/odoo_prod_v15" --yes
```

### Etape 6 : Valider apres migration

```bash
oshift validate "postgresql://odoo:pass@localhost:5432/odoo_prod_v15" \
    --phase post \
    --plan plan.json \
    --pre-snapshot snapshots/source_v15.json
```

Verifie :
- Toutes les contraintes PostgreSQL sont valides
- Coherence ir_model / ir_model_fields / ir_model_data
- Pas de violations NOT NULL dans les tables critiques
- Coherence des sequences
- Nombre de lignes stable (pas de perte de donnees)
- XML IDs intacts
- L'administrateur est toujours accessible

---

## Reference des commandes CLI

### Commande globale

```
oshift [OPTIONS] COMMANDE [ARGS]
```

| Option | Court | Description |
|--------|-------|-------------|
| `--verbose` | `-v` | Activer la sortie detaillee (niveau DEBUG) |
| `--version` | `-V` | Afficher la version |
| `--help` | | Afficher l'aide |

---

### oshift snapshot

Capture un snapshot complet de la base de donnees (metadonnees ORM + schema PostgreSQL).

```
oshift snapshot [OPTIONS] DB_URL
```

| Parametre | Type | Requis | Description |
|-----------|------|--------|-------------|
| `DB_URL` | string | Oui | URL de connexion PostgreSQL (argument positionnel) |

| Option | Court | Defaut | Description |
|--------|-------|--------|-------------|
| `--version` | `-v` | auto-detecte | Version Odoo (12.0, 13.0, ..., 19.0) |
| `--output` | `-o` | `snapshot.json` | Chemin du fichier de sortie |

**Exemple :**
```bash
oshift snapshot "postgresql://odoo:odoo@localhost:5432/prod" -v 16.0 -o snapshots/prod_v16.json
```

**Ce qui est capture :**
- Modeles ORM (ir_model)
- Champs (ir_model_fields)
- XML IDs (ir_model_data)
- Vues (ir_ui_view)
- Modules installes
- Schema PostgreSQL (tables, colonnes, index, contraintes)
- Version Odoo

---

### oshift analyze

Compare deux snapshots et detecte les differences de schema.

```
oshift analyze [OPTIONS] SOURCE_FILE TARGET_FILE
```

| Parametre | Type | Requis | Description |
|-----------|------|--------|-------------|
| `SOURCE_FILE` | Path | Oui | Fichier JSON du snapshot source |
| `TARGET_FILE` | Path | Oui | Fichier JSON du snapshot cible |

| Option | Court | Defaut | Description |
|--------|-------|--------|-------------|
| `--sv` | | `None` | Forcer la version source |
| `--tv` | | `None` | Forcer la version cible |
| `--output` | `-o` | `analysis.json` | Chemin du fichier de sortie |

**Exemple :**
```bash
oshift analyze snapshots/v15.json snapshots/v16.json --sv 15.0 --tv 16.0 -o analysis.json
```

**Fonctionnalites de l'analyse :**
- Detection intelligente des renommages (fuzzy matching + XML IDs)
- Renommages connus par version (ex: `payment.acquirer` -> `payment.provider` en v15->v16)
- Detection des changements de type de champ
- Seuils configurables dans `oshift.toml`

---

### oshift plan

Genere un plan de migration ordonne a partir d'une analyse.

```
oshift plan [OPTIONS] ANALYSIS_FILE
```

| Parametre | Type | Requis | Description |
|-----------|------|--------|-------------|
| `ANALYSIS_FILE` | Path | Oui | Fichier JSON de l'analyse |

| Option | Court | Defaut | Description |
|--------|-------|--------|-------------|
| `--output` | `-o` | `plan.json` | Chemin du fichier de sortie |
| `--source-snapshot` | `-s` | `None` | Snapshot source (filtre les vues SQL) |
| `--interactive` | `-i` | `False` | Revoir les operations interactivement |

**Exemple :**
```bash
oshift plan analysis.json -s snapshots/v15.json -i -o plan.json
```

**Le plan contient :**
- Operations ordonnees par dependances
- SQL genere pour chaque operation
- Marquage des operations destructives
- Marquage des operations necessitant confirmation

---

### oshift migrate

Execute un plan de migration contre une base de donnees.

```
oshift migrate [OPTIONS] PLAN_FILE
```

| Parametre | Type | Requis | Description |
|-----------|------|--------|-------------|
| `PLAN_FILE` | Path | Oui | Fichier JSON du plan de migration |

| Option | Court | Defaut | Description |
|--------|-------|--------|-------------|
| `--db` | | **REQUIS** | URL de la base cible |
| `--dry-run` | | `False` | Executer puis ROLLBACK |
| `--explain` | | `False` | Afficher le SQL sans executer |
| `--yes` | `-y` | `False` | Passer la confirmation |
| `--resume` | | `None` | Reprendre depuis un ID d'execution |
| `--on-failure` | | `"abort"` | Action en cas d'echec : `abort` ou `skip` |

**Exemples :**
```bash
# Voir le SQL genere
oshift migrate plan.json --db "postgresql://odoo:pass@localhost/db" --explain

# Tester sans modifier la base
oshift migrate plan.json --db "postgresql://odoo:pass@localhost/db" --dry-run

# Executer pour de vrai
oshift migrate plan.json --db "postgresql://odoo:pass@localhost/db" --yes

# Continuer apres un echec partiel
oshift migrate plan.json --db "postgresql://odoo:pass@localhost/db" --yes --resume "exec_abc123"

# Sauter les operations en echec au lieu d'arreter
oshift migrate plan.json --db "postgresql://odoo:pass@localhost/db" --yes --on-failure skip
```

---

### oshift validate

Lance les checks de validation sur une base.

```
oshift validate [OPTIONS] DB_URL
```

| Parametre | Type | Requis | Description |
|-----------|------|--------|-------------|
| `DB_URL` | string | Oui | URL de la base a valider |

| Option | Court | Defaut | Description |
|--------|-------|--------|-------------|
| `--phase` | `-p` | `"pre"` | Phase de validation : `pre` ou `post` |
| `--plan` | | `None` | Plan de migration (pour post-checks) |
| `--pre-snapshot` | | `None` | Snapshot pre-migration (pour post-checks) |

**Exemples :**
```bash
# Avant migration
oshift validate "postgresql://odoo:pass@localhost/db" -p pre

# Apres migration
oshift validate "postgresql://odoo:pass@localhost/db" -p post --plan plan.json --pre-snapshot snapshots/v15.json
```

---

### oshift report

Genere un rapport de migration.

```
oshift report [OPTIONS]
```

| Option | Court | Defaut | Description |
|--------|-------|--------|-------------|
| `--analysis` | `-a` | `None` | Fichier d'analyse JSON |
| `--plan` | | `None` | Fichier de plan JSON |
| `--format` | `-f` | `"html"` | Format : `html`, `json`, `markdown` |
| `--output` | `-o` | auto | Chemin de sortie (auto-nomme selon format) |
| `--serve` | | `False` | Lancer l'interface web a la place |

**Exemples :**
```bash
oshift report -a analysis.json --plan plan.json -f html -o reports/migration_v15_v16.html
oshift report -a analysis.json -f markdown -o reports/rapport.md
oshift report --serve
```

---

### oshift web

Lance l'interface web interactive.

```
oshift web [OPTIONS]
```

| Option | Court | Defaut | Description |
|--------|-------|--------|-------------|
| `--host` | | `127.0.0.1` | Adresse d'ecoute |
| `--port` | | `8080` | Port d'ecoute |

**Exemples :**
```bash
oshift web                              # http://127.0.0.1:8080
oshift web --host 0.0.0.0 --port 9000   # Accessible depuis le reseau
```

---

## Modes d'execution

| Mode | Flag | Comportement | Risque | Utilisation |
|------|------|-------------|--------|-------------|
| **EXPLAIN** | `--explain` | Affiche le SQL sans l'executer | Aucun | Revue du SQL genere |
| **DRY_RUN** | `--dry-run` | Execute le SQL puis fait ROLLBACK | Aucun | Test complet sans modification |
| **LIVE** | (defaut) | Execute et COMMIT les changements | **Eleve** | Migration reelle |

### Ordre recommande

1. `--explain` : Lire et verifier le SQL
2. `--dry-run` : S'assurer que le SQL s'execute sans erreur
3. `--yes` (LIVE) : Executer sur une copie de prod
4. `--yes` (LIVE) : Executer en production

---

## Validation et securite

### Pre-checks (avant migration)

| Check | Severite | Description |
|-------|----------|-------------|
| base_module_installed | CRITICAL | Le module `base` doit etre installe |
| no_pending_upgrades | WARNING | Pas de modules en `to upgrade/install/remove` |
| cron_disabled | WARNING | Crons actifs (risque d'interference) |
| duplicate_xmlids | WARNING | XML IDs en double dans ir_model_data |
| null_required_fields | WARNING | Valeurs NULL dans des champs marques requis |
| foreign_key_integrity | ERROR | Cles etrangeres orphelines |

### Post-checks (apres migration)

| Check | Severite | Description |
|-------|----------|-------------|
| constraints_valid | ERROR | Contraintes PostgreSQL invalides |
| ir_model_coherence | WARNING | Modeles sans table correspondante |
| not_null_violations | CRITICAL | NULL dans tables critiques (res_users, res_partner...) |
| sequence_consistency | WARNING | Sequences desynchronisees des max IDs |
| row_counts | WARNING | Perte de lignes par rapport au snapshot |
| xmlids_intact | WARNING | XML IDs pointant vers des enregistrements supprimes |
| admin_access | ERROR | Utilisateur admin inaccessible |

---

## Reprise apres echec (Checkpoints)

Odoo Shift utilise une base SQLite independante (`.oshift_checkpoints.db`) pour tracker la progression :

- Chaque operation executee avec succes est enregistree
- En cas de crash ou d'echec, utilisez `--resume` pour reprendre :

```bash
# Premiere tentative (echoue a l'operation 47)
oshift migrate plan.json --db "postgresql://..." --yes
# Sortie : "Execution ID: exec_20240115_143022"
# Sortie : "Status: partial - 46/120 completed, 1 failed"

# Corriger le probleme, puis reprendre
oshift migrate plan.json --db "postgresql://..." --yes --resume "exec_20240115_143022"
```

**Fonctionnement :**
- Le fichier `.oshift_checkpoints.db` survit aux rollbacks PostgreSQL
- Les operations deja reussies sont sautees automatiquement
- Un savepoint PostgreSQL est cree pour chaque operation individuelle
- En cas d'echec d'une operation, seule cette operation est rollbackee (pas la transaction entiere)

---

## Interface web

```bash
oshift web
# Ouvrir http://127.0.0.1:8080
```

L'interface web permet de :
- Visualiser les resultats d'analyse
- Explorer les operations du plan de migration
- Suivre la progression en temps reel
- Generer des rapports HTML

Pour y charger des resultats :
```bash
# Generer l'analyse
oshift analyze snapshots/v15.json snapshots/v16.json -o analysis.json

# Lancer le web et upload analysis.json dans l'interface
oshift web
```

---

## Environnement de test avec Docker

Le projet inclut un `docker-compose.yml` pour tester avec de vraies bases Odoo.

### Demarrage rapide

```bash
# 1. Lancer les bases PostgreSQL
docker compose up -d pg15 pg16

# 2. Initialiser Odoo 15 et 16 (modules: base, sale, purchase, account, stock)
docker compose up odoo15-init odoo16-init
# Attendre la fin de l'initialisation (les containers s'arretent seuls)

# 3. Verifier que les bases sont pretes
psql "postgresql://odoo:odoo@localhost:5415/odoo15" -c "SELECT count(*) FROM ir_module_module WHERE state='installed';"
psql "postgresql://odoo:odoo@localhost:5416/odoo16" -c "SELECT count(*) FROM ir_module_module WHERE state='installed';"
```

### URLs de connexion Docker

| Base | URL | Port |
|------|-----|------|
| Odoo 15 | `postgresql://odoo:odoo@localhost:5415/odoo15` | 5415 |
| Odoo 16 | `postgresql://odoo:odoo@localhost:5416/odoo16` | 5416 |

### Script de demo automatise

```bash
chmod +x scripts/demo.sh
./scripts/demo.sh
```

Ce script enchaine automatiquement : Docker -> Init -> Tests -> Snapshots -> Analyse -> Interface web.

### Nettoyage

```bash
docker compose down -v    # Supprime les containers ET les volumes
```

---

## Bonnes pratiques en production

### Avant la migration

1. **Faire un backup complet** de la base de production :
   ```bash
   pg_dump -Fc -h localhost -U odoo production_db > backup_$(date +%Y%m%d).dump
   ```

2. **Travailler sur une copie** :
   ```bash
   createdb -h localhost -U odoo migration_test
   pg_restore -h localhost -U odoo -d migration_test backup_20240115.dump
   ```

3. **Desactiver les crons** dans Odoo avant la migration :
   ```sql
   UPDATE ir_cron SET active = false;
   ```

4. **Couper les connexions** a la base (sauf la votre) :
   ```sql
   SELECT pg_terminate_backend(pid) FROM pg_stat_activity
   WHERE datname = 'production_db' AND pid <> pg_backend_pid();
   ```

### Pendant la migration

5. **Toujours utiliser --dry-run d'abord** sur la copie
6. **Verifier les logs** : utilisez `--verbose` pour le detail complet
7. **Utiliser --on-failure skip** avec precaution (peut laisser la base incomplete)

### Apres la migration

8. **Lancer les post-checks** immediatement
9. **Tester l'application** : demarrer Odoo et verifier les fonctionnalites
10. **Mettre a jour les modules** si necessaire :
    ```bash
    ./odoo-bin -d production_db -u all --stop-after-init
    ```

### Schema type d'une migration production

```bash
# 1. Backup
pg_dump -Fc production_db > backup.dump

# 2. Creer une copie de travail
createdb migration_copy
pg_restore -d migration_copy backup.dump

# 3. Validation pre-migration
oshift validate "postgresql://odoo:pass@localhost/migration_copy" -p pre

# 4. Snapshot source
oshift snapshot "postgresql://odoo:pass@localhost/migration_copy" -v 15.0 -o snapshots/source.json

# 5. Snapshot reference (instance vierge v16 avec memes modules)
oshift snapshot "postgresql://odoo:pass@localhost/odoo16_ref" -v 16.0 -o snapshots/target.json

# 6. Analyse
oshift analyze snapshots/source.json snapshots/target.json -o analysis.json

# 7. Plan interactif
oshift plan analysis.json -s snapshots/source.json -i -o plan.json

# 8. Test explain
oshift migrate plan.json --db "postgresql://odoo:pass@localhost/migration_copy" --explain

# 9. Test dry-run
oshift migrate plan.json --db "postgresql://odoo:pass@localhost/migration_copy" --dry-run

# 10. Migration reelle sur la copie
oshift migrate plan.json --db "postgresql://odoo:pass@localhost/migration_copy" --yes

# 11. Post-validation
oshift validate "postgresql://odoo:pass@localhost/migration_copy" -p post \
    --plan plan.json --pre-snapshot snapshots/source.json

# 12. Si tout est bon : migrer la production (apres maintenance)
oshift migrate plan.json --db "postgresql://odoo:pass@localhost/production_db" --yes

# 13. Post-validation production
oshift validate "postgresql://odoo:pass@localhost/production_db" -p post \
    --plan plan.json --pre-snapshot snapshots/source.json
```

---

## Depannage

### Note sur les messages d'erreur

Les erreurs s'affichent sous forme d'un message clair :

```
Error: Failed to connect: connection failed: ...FATAL: role "test" does not exist
```

Utilisez `oshift --verbose <commande>` pour le mode debug avec traceback complet.

### Attention : flag `-v`

Le flag `-v` a deux significations selon sa position :
- **Avant** la commande : `oshift -v snapshot ...` = mode **verbose** (debug)
- **Apres** `snapshot` : `oshift snapshot -v 15.0 ...` = specifier la **version** Odoo

Pour eviter la confusion, utilisez les formes longues :
```bash
oshift --verbose snapshot --version 16.0 "postgresql://..."
```

### Erreurs de connexion

| Erreur | Cause | Solution |
|--------|-------|----------|
| `connection refused` | PostgreSQL ne tourne pas ou mauvais port | Verifier `pg_isready -h host -p port` |
| `authentication failed` | Mauvais user/password | Verifier les credentials dans pg_hba.conf |
| `database does not exist` | Nom de base incorrect | Lister avec `psql -l` |
| `timeout expired` | Serveur lent ou distant | Augmenter `connect_timeout` dans oshift.toml |
| `SSL required` | Serveur exige SSL | Ajouter `?sslmode=require` a l'URL |
| `role "xxx" does not exist` | Utilisateur PostgreSQL inexistant | Creer le role : `CREATE ROLE xxx LOGIN PASSWORD 'pass';` |

### Erreurs de snapshot

| Erreur | Cause | Solution |
|--------|-------|----------|
| `relation "ir_module_module" does not exist` | Pas une base Odoo | Verifier que c'est bien une base Odoo initialisee |
| `permission denied` | Droits insuffisants | Accorder SELECT au role |
| `statement timeout` | Tables trop volumineuses | Augmenter `statement_timeout` |

### Erreurs de migration

| Erreur | Cause | Solution |
|--------|-------|----------|
| `could not serialize access` | Conflit de transaction | Relancer (pas d'autre session active) |
| `column already exists` | Schema deja partiellement migre | Utiliser `--resume` |
| `cannot drop ... because other objects depend on it` | Dependance non resolue | Revoir le plan, verifier les dependances |
| `deadlock detected` | Autre processus actif sur la base | Couper les autres connexions |

### Performances

- **Snapshots lents** : Normal sur les grosses bases (>1000 tables). Le `statement_timeout` doit etre suffisant.
- **Migration lente** : Les operations sur les grosses tables (ALTER, UPDATE) peuvent prendre du temps. Augmentez le timeout.
- **VACUUM en fin de migration** : Les operations VACUUM sont differees apres le COMMIT car elles ne peuvent pas tourner dans une transaction.

---

## Versions Odoo supportees

| Source | Cible | Renommages connus | Status |
|--------|-------|-------------------|--------|
| 12.0 | 13.0 | Oui | Supporte |
| 13.0 | 14.0 | Oui | Supporte |
| 14.0 | 15.0 | Oui | Supporte |
| 15.0 | 16.0 | Oui (payment.acquirer -> payment.provider, etc.) | Supporte |
| 16.0 | 17.0 | Oui | Supporte |
| 17.0 | 18.0 | Oui | Supporte |
| 18.0 | 19.0 | Oui | Supporte |

Les migrations multi-versions (ex: 14.0 -> 17.0) sont supportees : Odoo Shift aggrege automatiquement les renommages connus de chaque version intermediaire.

---

## Glossaire

| Terme | Definition |
|-------|-----------|
| **Snapshot** | Capture complete du schema d'une base (ORM + PostgreSQL) |
| **Analyse** | Comparaison de deux snapshots produisant un diff |
| **Plan** | Liste ordonnee d'operations SQL a executer |
| **Checkpoint** | Point de sauvegarde dans la progression (SQLite) |
| **Savepoint** | Point de restauration PostgreSQL au sein d'une transaction |
| **Dry-run** | Execution complete suivie d'un ROLLBACK |
| **XML ID** | Identifiant externe Odoo (ir_model_data) |
| **ORM** | Object-Relational Mapping d'Odoo (ir_model, ir_model_fields) |
