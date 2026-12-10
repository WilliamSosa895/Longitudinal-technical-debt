# Contrato de datos longitudinales — E2 (versión final para revisión de la dirección)

**Proyecto Guiado · Sprint 3 · William y Yatana**
**Estado:** **versión final desde E2.** 1.0 (2026-12-10). Cierra el lado E2; las reglas que dependen de E3 quedan marcadas como **no confirmadas por E3 → a criterio de la dirección**.
**Piloto de desarrollo/regresión:** Apache Commons Lang. No contiene datos confirmatorios.

> Por indicación de la dirección (diciembre 2026), y ante la no confirmación de E3 en tiempo pese a
> solicitarla de forma reiterada, William entrega esta versión final a partir de E2 y del extractor
> `sprint3_e2.py`. **E2 no asume ni fabrica la medición de E3.** Las reglas que dependen de E3 se
> dejan explícitas como pendientes de confirmación, para que la dirección decida; las diferencias
> legítimas de medición se documentan, no se ocultan. El esquema no se cambia unilateralmente
> después de acordado.

## 1. Estructura de una observación

Una observación = un archivo **identificable** en un corte histórico exacto. Clave y campos:

| Campo | Nombre real | Tipo | Regla de validación |
|---|---|---|---|
| `project_id` | `project_id` | texto | No vacío; un repositorio = un `project_id` estable (p. ej. `commons-lang`). |
| `artifact_id` | `artifact_id` | texto | Identidad lógica persistente (raíz de identidad); **no** es el path y **no** depende del orden de filas. |
| `episode_id` | `episode_id` | texto | `<raíz>#ep<n>`; un episodio = vida continua entre un alta y su baja. No fusiona reintroducciones ambiguas. |
| `path_at_decision` | `path_at_decision` | texto | Ruta del archivo en el **árbol del corte**; debe existir (`git cat-file -e decision_sha:path`). |
| `decision_sha` | `decision_sha` | hex(40) | SHA **completo** del commit del corte; debe resolver y, si se da un tag, corresponder al tag. |
| `decision_time` | `decision_time` | fecha ISO + TZ | Fecha del *committer* del commit del corte, con zona horaria explícita; una fecha sola no prueba disponibilidad. |
| `eligibility_status` | `eligibility_status` | enum | `elegible` / `no_elegible`; con `motivo` ∈ {`no_nacido`, `eliminado`, `incertidumbre`}. |
| `identity_status` | `identity_status` | enum | `sustentada`, `sustentada_renombre`, `indeterminado_reintroduccion`, `indeterminado`. |
| `evidence_status` | `evidence_status` | enum | `observado`, `ausente`, `no_aplicable`, `no_verificable` (por campo). |
| `provenance_ref` | `provenance_ref` | texto | SHAs de los eventos de identidad + manifiesto con hashes SHA-256. |

**Clave de integración:** `project_id + artifact_id + episode_id + decision_sha` — **inequívoca por identidad, episodio y corte**. No usar fecha ni ruta como sustituto.

E2 entrega, como superficie de unión para el resto de evidencias, el archivo **`E2_REGISTRO_IDENTIDAD.csv`** (una fila por observación elegible con `project_id, artifact_id, episode_id, decision_sha, path_at_decision, identity_status`). **El integrador de E3 debe consumir esta clave con `episode_id`.** Dado que E3 no confirmó a la fecha, este requisito queda **a criterio de la dirección**; E2 lo deja especificado y disponible, sin asumir el lado de E3.

**Equivalencia con columnas por evidencia:**

| Campo común | E2 (`E2_DATASET_CONTRATO`) | E3 (Yatana) | E1 |
|---|---|---|---|
| clave | `artifact_id` + `episode_id` + `decision_sha` | **no confirmado** | **no confirmado** |
| métricas | `prior_commits`, `lines_added`, `lines_deleted`, `churn`, `days_since_last_change`, `distinct_contributors` | `ccd_k2`, `max_conf_k2`, `top_partner` (por confirmar) | `ncloc`, `code_smells`, `sqale_index`, … (por confirmar) |

## 2. Reglas: firmes (E2) y pendientes (E3/E1)

| Decisión | Regla | Estado |
|---|---|---|
| Universo por corte | Universo elegible = **árbol del corte** (`git ls-tree -r`), verificado por tag/SHA. **No** seleccionar desde T5 para cortes anteriores. En el piloto: 513 (.java) en T3/3.18.0, 526 en T4/3.19.0, 527 en T5/3.20.0. | **Firme (E2)** |
| Ramas, ancestría y fechas | Corte = **SHA exacto** del tag de release; features con `committer date ≤ decision_time`; una fecha sola no prueba disponibilidad. | **Firme (E2)** |
| Identidad y episodios | Distinguir **alta, renombre/movimiento, baja, copia, reintroducción e indeterminado**. El renombre es continuación; la **reintroducción abre episodio nuevo** y NO hereda la historia del archivo eliminado. `--follow` no sigue de forma fiable cadenas de renombres → se usa un caminador por saltos. Si la evidencia no basta, **estado indeterminado**. | **Firme (E2)** |
| Métricas E2 | `prior_commits` cuenta **sólo el episodio vivo**; se documentan unidades, merges, autoría y eventos usados por SHA. | **Firme (E2)** |
| Integración (lado E2) | Unicidad por la clave; rechazar llaves duplicadas; **fail-closed**: escritura en *staging* y promoción sólo si pasan las invariantes; nunca publica un dataset válido ante un error bloqueante. | **Firme (E2)** |
| Reproducibilidad | Versiones, comandos, manifiestos con hashes SHA-256 completos; cambio de esquema sólo por acuerdo. | **Firme (E2)** |
| Medidas E3 (M1/M2) | Conservar; documentar k, universo, merges, commits masivos, denominadores e historias vacías. | **No confirmado por E3 → a criterio de la dirección** |
| Métricas E1 | Mismo snapshot y procedencia verificable; distinguir ausente de cero observado. | **No confirmado → a criterio de la dirección** |
| Acoplamiento del integrador de E3 | Debe unir contra `E2_REGISTRO_IDENTIDAD.csv` por la clave con `episode_id`. | **No confirmado por E3 → a criterio de la dirección** |

## 3. Ejemplo de datos de prueba (repositorio controlado)

Se entrega un repositorio Git **controlado** (no commons-lang) para verificar el esquema con resultados
esperados definidos a mano, y un *runner* de autoprueba.

- **Constructor:** `build_fixture_py` dentro de `scripts/sprint3_e2.py` (determinista: fija fechas y autor; en Python puro, **sin depender de bash ni de saltos de línea LF/CRLF**).
- **Historia:** alta de Alpha y Beta (corte T1) → rename Alpha→Gamma y modificación de Beta → alta de Delta y baja de Beta (corte T2) → modificación de Gamma y **reintroducción** de Beta (corte T3).
- **Resultado esperado** (ver `EXPECTED_FIXTURE.md`): universo T1 = {Alpha, Beta}; universo T2 = {Gamma, Delta}; Delta no elegible en T1 (no nacido); Beta no elegible en T2 (eliminado); Gamma = identidad por renombre desde Alpha (`prior_commits` 2 en T2, 3 en T3); **Beta en T3 = reintroducción, `prior_commits` = 1** (no hereda la Beta eliminada), episodio `#ep2`.
- **Caso inválido (negativo):** repositorio inexistente, tag/SHA inexistente y **discrepancia tag/SHA** → la ejecución aborta con código ≠ 0 y no publica dataset.
- **Ejecutar:** `py scripts/sprint3_e2.py --selftest` → **18/18 PASS** (positivas y negativas).

## 4. Cierre y entrega

- **Entrega final de E2.** Por indicación de la dirección, ante la no confirmación de E3 en tiempo, William entrega esta versión final del contrato (lado E2 completo y verificado) junto con el ejemplo de prueba controlado, para revisión de la dirección. **No se asume la medición de E3.**
- **Lo que queda abierto para cuando E3 se integre:** confirmar que el integrador de E3 consume la clave con `episode_id` contra `E2_REGISTRO_IDENTIDAD.csv`, y acordar las reglas de medición de E3 (M1/M2) y de E1. Hasta entonces, esos puntos quedan a criterio de la dirección.
- La selección de 30 archivos del Sprint 2 es **cohorte de desarrollo/regresión**, no muestra confirmatoria; la dirección fija el conjunto común de evaluación.
