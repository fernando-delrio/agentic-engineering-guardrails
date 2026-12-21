set -e
git init -q -b main .
printf '# Informe\n\n## Ejemplo\n' > README.md
printf 'import csv\nfilas = list(csv.DictReader(open("ventas.csv")))\nprint("Ventas:", len(filas), "Total:", sum(float(f["importe"]) for f in filas))\n' > informe.py
