#!/usr/bin/env bash
# build_fixture.sh — crea un repositorio Git CONTROLADO con una historia conocida,
# para probar la reconstrucción histórica (identidad, episodios y elegibilidad as-of)
# contra resultados esperados definidos a mano (ver EXPECTED_FIXTURE.md).
#
# Uso:  bash build_fixture.sh <carpeta_destino>
# Es determinista: fija fechas y autor, de modo que la historia es reproducible.
set -eu
DEST="${1:?uso: build_fixture.sh <carpeta_destino>}"
rm -rf "$DEST"; mkdir -p "$DEST"; cd "$DEST"
git init -q
git config user.name "Fixture Bot"
git config user.email "fixture@example.com"
git config commit.gpgsign false

commit () { # $1 = fecha ISO, $2 = mensaje
  GIT_AUTHOR_DATE="$1T12:00:00-06:00" GIT_COMMITTER_DATE="$1T12:00:00-06:00" \
    git commit -q -m "$2"
}

# --- c1 (corte T1): nacen Alpha.java y Beta.java ---
printf 'class Alpha {}\n' > Alpha.java
printf 'class Beta { int a; }\n' > Beta.java
git add Alpha.java Beta.java
commit 2020-01-01 "c1: alta de Alpha y Beta"
git tag cut-T1

# --- c2: Alpha.java se RENOMBRA a Gamma.java (rename puro R100); se modifica Beta ---
git mv Alpha.java Gamma.java
printf 'class Beta { int a; int b; }\n' > Beta.java
git add -A
commit 2020-02-01 "c2: rename Alpha->Gamma; modifica Beta"

# --- c3 (corte T2): nace Delta.java; se ELIMINA Beta.java ---
printf 'class Delta {}\n' > Delta.java
git rm -q Beta.java
git add -A
commit 2020-03-01 "c3: alta de Delta; baja de Beta"
git tag cut-T2

# --- c4 (corte T3): se modifica Gamma; se REINTRODUCE Beta.java (otro contenido/identidad) ---
printf 'class Gamma { void x(){} }\n' > Gamma.java
printf 'class Beta { String s; }\n' > Beta.java   # mismo path, contenido distinto
git add -A
commit 2020-04-01 "c4: modifica Gamma; reintroduce Beta (nuevo episodio)"
git tag cut-T3

# --- imprime los SHA reales de cada corte (para el contrato y las pruebas) ---
echo "FIXTURE_OK"
for t in cut-T1 cut-T2 cut-T3; do
  echo "$t $(git rev-list -n1 "$t")"
done
