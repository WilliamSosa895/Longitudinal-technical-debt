# Sprint 3 — E2: reconstrucción histórica con identidad por episodios y cohortes as-of

**Estudiante:** William Tehuatle Sosa · **Rama:** `sprint3-e2` · **Piloto:** Apache Commons Lang.
**Punto de partida:** `sprint2-e2` (commit `37094cc`). Esta rama **no** sobrescribe el baseline.

## A4 — Regeneración completa de E2

`scripts/sprint3_e2.py run` regenera, por corte y **conforme a la identidad por episodios**, las seis
métricas (`prior_commits`, `lines_added`, `lines_deleted`, `churn`, `days_since_last_change`,
`distinct_contributors`), en formato de contrato (`E2_DATASET_CONTRATO.csv`). Se conserva el valor
heredado (`--follow`) en `prior_commits_follow_heredado` y las diferencias se listan en
`E2_DIFERENCIAS_vs_HEREDADO.csv` (p. ej. ClassUtils: 206 nuevo vs 208 heredado, por la reintroducción).
Se exporta `E2_REGISTRO_IDENTIDAD.csv` (clave `project_id + artifact_id + episode_id + decision_sha`)
para que la línea E3 lo consuma. El `artifact_id` es la **raíz de identidad** (estable, independiente del
orden de entrada y del path actual).

## A5 — Pruebas y reproducibilidad

`--selftest` ejecuta **18 pruebas** (positivas y negativas) sobre el repositorio controlado: elegibilidad
as-of, identidad/episodios, reintroducción, fallo seguro, **determinismo (dos corridas idénticas)**,
**identificadores estables ante reordenamiento**, **igual nº de commits con distinto conjunto de SHAs**,
**SHA crudo / detached HEAD aceptado** y **universo invariante ante commits posteriores al corte**.

## Qué resuelve este sprint (A1, A2, A3)

- **A1 — Generación segura (fail-closed).** `scripts/sprint3_e2.py` valida repositorio, tag, SHA y su
  **correspondencia**; distingue un error de Git de una ruta ausente; escribe en *staging* y **promueve**
  el directorio de ejecución sólo si pasan todas las invariantes; conserva hashes **SHA-256 completos**.
  Una ejecución fallida no deja un resultado consumible ni se confunde con la anterior.
- **A2 — Identidad por episodios.** Clasifica cada archivo como alta, renombre/movimiento, baja o
  **reintroducción**, y asigna `episode_id`. Una reintroducción **no hereda** la historia del archivo
  eliminado; `prior_commits` cuenta sólo el **episodio vivo**. Como `git --follow` no sigue de forma
  fiable las cadenas de renombres, se usa un **caminador por saltos** que sí alcanza episodios antiguos
  (p. ej. la reintroducción de 2002 de `ClassUtils`).
- **A3 — Cohortes as-of.** El universo elegible se obtiene del **árbol de cada corte** (T3/T4/T5),
  verificando tags/SHAs; no se selecciona retrospectivamente desde T5. Distingue inexistencia,
  eliminación y no-nacido.

## Reproducción

Requisitos: Git, Python 3 (`py` en Windows), un clon de `commons-lang` en `repos/commons-lang`.

```bash
# 1) Autoprueba con el repositorio de prueba controlado (no requiere commons-lang):
py scripts/sprint3_e2.py --selftest                      # -> 13/13 PASS

# 2) Universo as-of + identidad de los casos de enfoque sobre commons-lang:
py scripts/sprint3_e2.py run repos/commons-lang \
      cortes_commons-lang.json seleccion_enfoque.txt out_commons-lang

# 3) Consultas puntuales (demo):
py scripts/sprint3_e2.py identity repos/commons-lang rel/commons-lang-3.20.0 \
      src/main/java/org/apache/commons/lang3/ClassUtils.java
```

## Salidas (en `out_commons-lang/run/`)

| Archivo | Contenido |
|---|---|
| `E2_UNIVERSO_T3/T4/T5.csv` | universo elegible (.java) del árbol de cada corte |
| `E2_IDENTIDAD_ENFOQUE.csv` | identidad, episodio y `prior_commits` de los 30 casos por corte |
| `RUN_MANIFEST.json` | SHAs de los cortes, universo por corte y **hashes SHA-256** de cada salida |

## Resultados del piloto (desarrollo/regresión)

- Universo elegible: **513** (.java) en 3.18.0, **526** en 3.19.0, **527** en 3.20.0.
- `StringUtils`: identidad por renombre; `prior_commits` **700** en T3 y **716** en T5 (crece as-of).
- `ClassUtils` (caso F003): **indeterminado_reintroduccion** (episodio `#ep2`); `prior_commits` **195** en T3,
  **206** en T5 (acotado al episodio vivo; no cuenta la Classutils de 2002 anterior al borrado).
- `ByteSupplier` (caso F020): **no elegible (no_nacido)** en 3.18.0; elegible con `prior_commits = 1` en 3.19.0.

> Los 30 archivos son **casos de desarrollo/regresión**, no muestra confirmatoria. La verificación de
> conformidad del piloto no comprueba la hipótesis de la tesina.

## Pendientes

- Acordar con Yatana la clave con `episode_id` y las reglas E3/E1 del contrato.
- Regeneración E2 completa (A4) y el instrumento de tesina (A6, con la dirección).
