# Odoo Shift - Demarrage rapide

## Installation en 30 secondes

```bash
cd odoo-shift
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
cp oshift.toml.example oshift.toml
oshift --version
```

## Principe cle

La migration s'applique **sur la base source** (votre production). La base "cible"
n'est qu'une reference temporaire pour savoir a quoi le schema doit ressembler.

```
Base source (vos donnees) --snapshot--> compare avec --> snapshot reference (vierge)
                                            |
                                            v
                                     Plan SQL genere
                                            |
                                            v
                              S'applique sur la base source
```

## Migration complete (copier-coller)

```bash
# Variables (a adapter)
SOURCE_DB="postgresql://odoo:odoo@localhost:5432/ma_base_v15"
TARGET_DB="postgresql://odoo:odoo@localhost:5432/reference_v16"
SOURCE_VERSION="15.0"
TARGET_VERSION="16.0"

# 1. Validation pre-migration
oshift validate "$SOURCE_DB" -p pre

# 2. Snapshots
oshift snapshot "$SOURCE_DB" --version $SOURCE_VERSION -o snapshots/source.json
oshift snapshot "$TARGET_DB" --version $TARGET_VERSION -o snapshots/target.json

# 3. Analyse
oshift analyze snapshots/source.json snapshots/target.json -o analysis.json

# 4. Plan
oshift plan analysis.json -s snapshots/source.json -i -o plan.json

# 5. Test (dry-run)
oshift migrate plan.json --db "$SOURCE_DB" --dry-run

# 6. Execution reelle
oshift migrate plan.json --db "$SOURCE_DB" --yes

# 7. Validation post-migration
oshift validate "$SOURCE_DB" -p post --plan plan.json --pre-snapshot snapshots/source.json
```

## Avec Docker (environnement de test)

```bash
# Lancer les bases de test
docker compose up -d pg15 pg16
docker compose up odoo15-init odoo16-init

# Utiliser les URLs de test
# Odoo 15 : postgresql://odoo:odoo@localhost:5415/odoo15
# Odoo 16 : postgresql://odoo:odoo@localhost:5416/odoo16

# Ou lancer le script demo complet
./scripts/demo.sh
```

## Aide-memoire des commandes

| Commande | Ce qu'elle fait |
|----------|----------------|
| `oshift snapshot DB_URL` | Capture le schema complet |
| `oshift analyze SRC TGT` | Compare deux snapshots |
| `oshift plan ANALYSIS` | Genere le SQL de migration |
| `oshift migrate PLAN --db URL` | Execute le plan |
| `oshift validate DB_URL` | Verifie l'integrite |
| `oshift report` | Genere un rapport |
| `oshift web` | Interface web interactive |

## Les 3 modes d'execution

```bash
oshift migrate plan.json --db "..." --explain   # Voir le SQL (rien ne se passe)
oshift migrate plan.json --db "..." --dry-run   # Execute puis ROLLBACK
oshift migrate plan.json --db "..." --yes       # Execute pour de vrai
```

## En cas de probleme

```bash
# Reprendre apres un echec
oshift migrate plan.json --db "..." --yes --resume "exec_ID_affiche"

# Sauter les erreurs
oshift migrate plan.json --db "..." --yes --on-failure skip

# Mode verbose pour debug
oshift --verbose migrate plan.json --db "..." --dry-run
```

## Documentation complete

Voir [GUIDE_UTILISATION.md](./GUIDE_UTILISATION.md) pour le guide detaille.
