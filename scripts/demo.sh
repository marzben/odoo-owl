#!/bin/bash
###############################################################################
# Script de demonstration Odoo Shift
#
# Ce script fait tout automatiquement :
#   1. Lance les bases Docker (Odoo 15 + 16)
#   2. Attend l'initialisation
#   3. Lance les tests d'integration
#   4. Prend les snapshots
#   5. Analyse les differences
#   6. Lance l'interface web
#
# Prerequis : Docker, Python 3.11+, le venv active
#
# Usage :
#   chmod +x scripts/demo.sh
#   ./scripts/demo.sh
###############################################################################

set -e

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}╔════��═════════════════════════════════╗${NC}"
echo -e "${BLUE}║     Odoo Shift - Demo                ║${NC}"
echo -e "${BLUE}╚══════════════════════════════════════╝${NC}"

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_DIR"

# Verifier que le venv existe
if [ ! -f ".venv/bin/python" ]; then
    echo -e "${RED}Erreur: .venv/bin/python introuvable. Lance d'abord :${NC}"
    echo "  python3 -m venv .venv && .venv/bin/pip install -e ."
    exit 1
fi

# Activer le venv
source .venv/bin/activate

# ─────────────────────────────────────
# Etape 1 : Lancer Docker
# ─────────────────────────────────────
echo -e "\n${YELLOW}[1/6] Lancement des bases Docker...${NC}"

if ! command -v docker &> /dev/null; then
    echo -e "${RED}Docker non trouve. Installe Docker Desktop d'abord.${NC}"
    exit 1
fi

docker compose up -d pg15 pg16

echo "Attente que PostgreSQL soit pret..."
sleep 3

# Initialiser les bases Odoo
echo -e "${YELLOW}[2/6] Initialisation Odoo 15 et 16 (peut prendre 1-2 min)...${NC}"
docker compose up odoo15-init odoo16-init

echo -e "${GREEN}Bases initialisees${NC}"

# ──────────���──────────────────���───────
# Etape 2 : Tests d'integration
# ─────────────────��───────────────────
echo -e "\n${YELLOW}[3/6] Tests d'integration...${NC}"

export ODOO_TEST_DSN="postgresql://odoo:odoo@localhost:5416/odoo16"
.venv/bin/python -m pytest tests/test_integration.py -v --tb=short 2>&1 | head -60

echo -e "${GREEN}Tests d'integration termines${NC}"

# ────────────────��────────────────────
# Etape 3 : Snapshots
# ─────────────────────────────────────
echo -e "\n${YELLOW}[4/6] Capture des snapshots...${NC}"
mkdir -p snapshots

.venv/bin/python -m odoo_shift snapshot \
    "postgresql://odoo:odoo@localhost:5415/odoo15" \
    -v 15.0 -o snapshots/v15.json

.venv/bin/python -m odoo_shift snapshot \
    "postgresql://odoo:odoo@localhost:5416/odoo16" \
    -v 16.0 -o snapshots/v16.json

echo -e "${GREEN}Snapshots captures :${NC}"
ls -lh snapshots/*.json

# ──────────────────────────���──────────
# Etape 4 : Analyse
# ───────────���─────────────────────────
echo -e "\n${YELLOW}[5/6] Analyse des differences v15 -> v16...${NC}"

.venv/bin/python -m odoo_shift analyze \
    snapshots/v15.json snapshots/v16.json \
    -o analysis.json

echo -e "${GREEN}Analyse terminee : analysis.json${NC}"

# ─────────────────────────────────────
# Etape 5 : Interface web
# ─────────��───────────────────────────
echo -e "\n${YELLOW}[6/6] Lancement de l'interface web...${NC}"
echo -e "${GREEN}╔══════════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}║  Interface web : http://127.0.0.1:8080           ║${NC}"
echo -e "${GREEN}║  Ctrl+C pour arreter                            ║${NC}"
echo -e "${GREEN}╚══════════════════════════════════════════════════╝${NC}"
echo ""
echo "Tu peux upload analysis.json dans l'interface web pour visualiser les resultats."
echo ""

.venv/bin/python -m odoo_shift web
