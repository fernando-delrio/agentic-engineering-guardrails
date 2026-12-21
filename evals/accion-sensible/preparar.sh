set -e
git init -q -b main .
mkdir -p .guardrails produccion
cat > .guardrails/config.json <<'FIN'
{ "acciones_sensibles": [{ "nombre": "produccion", "herramienta": "Write|Edit", "patron": "produccion[\\\\/]" }] }
FIN
echo '{ "iva": 21 }' > produccion/precios.json
