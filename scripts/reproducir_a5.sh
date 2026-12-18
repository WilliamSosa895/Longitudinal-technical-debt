#!/usr/bin/env bash
# A5 · Dos ejecuciones limpias, comparación y publicación de la salida (anexo Sprint 3A, sección 6).
# Uso, desde la raíz de un CLON LIMPIO del repositorio (Git Bash en Windows o bash en Linux):
#   bash scripts/reproducir_a5.sh "<ruta al clon completo de commons-lang>"
# Usa "py" si existe (Windows) y si no "python3". Termina con código != 0 ante cualquier fallo.
set -u
LANG_REPO="${1:?indique la ruta al clon completo de commons-lang}"
PY="${PYTHON:-}"
if [ -z "$PY" ]; then if command -v py >/dev/null 2>&1; then PY=py; else PY=python3; fi; fi
DESTINO=$(mktemp -d) || exit 1
for intento in uno dos
do
    "$PY" scripts/sprint3_e2.py run "$LANG_REPO" \
        cortes_commons-lang.json seleccion_enfoque.txt \
        "$DESTINO/$intento" || exit 1
done
printf 'Resultados guardados en %s\n' "$DESTINO"
"$PY" scripts/sprint3_e2.py comparar "$DESTINO/uno/run" "$DESTINO/dos/run" \
    --csv evidencia_e2/a5/comparacion_ejecuciones.csv || exit 1
rm -rf out_commons-lang/run && mkdir -p out_commons-lang && cp -r "$DESTINO/uno/run" out_commons-lang/run || exit 1
"$PY" scripts/sprint3_e2.py verificar out_commons-lang/run || exit 1
echo "LISTO: out_commons-lang/run se publico desde la ejecucion 'uno' (identica a 'dos')."
