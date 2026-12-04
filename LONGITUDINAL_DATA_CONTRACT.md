# Contrato de datos longitudinales — propuesta de William (E2)

**Proyecto Guiado · Sprint 3 · William y Yatana**
**Estado:** propuesta inicial desde E2 para revisión de Yatana (E3) y la dirección. Versión 0.1 (2026-12-02).
**Piloto de desarrollo/regresión:** Apache Commons Lang. No contiene datos confirmatorios.

> Esta versión la propone William a partir de E2 y del extractor `sprint3_e2.py`. Las reglas que
> dependen de E3 se marcan como **[pendiente con Yatana]**. Las diferencias legítimas de medición
> se documentan, no se ocultan. El esquema no se cambia unilateralmente después de acordado.

## 1. Estructura de una observación

Una observación = un archivo **identificable** en un corte histórico exacto. Clave y campos propuestos:

| Campo | Nombre real propuesto | Tipo | Regla de validación |
|---|---|---|---|
| `project_id` | `project_id` | texto | No vacío; un repositorio = un `project_id` estable (p. ej. `commons-lang`). |
| `artifact_id` | `artifact_id` | texto | Identidad lógica persistente; **no** es el path y **no** depende del orden de filas. En el piloto se ancla al path de T5 (F001…F030) sólo como etiqueta de desarrollo. |
| `episode_id` | `episode_id` | texto | `<path>#ep<n>`; un episodio = vida continua entre un alta y su baja. No fusiona reintroducciones ambiguas. |
| `path_at_decision` | `path_at_decision` | texto | Ruta del archivo en el **árbol del corte**; debe existir (`git cat-file -e decision_sha:path`). |
| `decision_sha` | `decision_sha` | hex(40) | SHA **completo** del commit del corte; debe resolver y, si se da un tag, corresponder al tag. |
| `decision_time` | `decision_time` | fecha ISO + TZ | Fecha del *committer* del commit del corte, con zona horaria explícita; una fecha sola no prueba disponibilidad. |
| `eligibility_status` | `eligibility_status` | enum | `elegible` / `no_elegible`; con `motivo` ∈ {`no_nacido`, `eliminado`, `incertidumbre`}. |
| `identity_status` | `identity_status` | enum | `sustentada`, `sustentada_renombre`, `indeterminado_reintroduccion`, `indeterminado`. |
| `evidence_status` | `evidence_status` | enum | `observado`, `ausente`, `no_aplicable`, `no_verificable` (por campo). |
| `provenance_ref` | `provenance_ref` | texto | SHAs de los eventos de identidad + manifiesto con hashes SHA-256. |

**Clave de integración (propuesta):** `project_id + artifact_id + episode_id + decision_sha` — **inequívoca por identidad, episodio y corte**. No usar fecha ni ruta como sustituto. Las relaciones E3 (co-change) requieren además la identidad del **archivo asociado** y el mismo corte. **[pendiente con Yatana]** confirmar que su integrador consume esta clave con `episode_id`.

**Equivalencia con columnas actuales:**

| Campo común | E2 actual (`D3_EVOLUTION_DATASET_CORREGIDO`) | E3 (Yatana) | E1 |
|---|---|---|---|
| clave | `artifact_id` + `decision_time` (path-anclado) → **añadir `episode_id`** | por confirmar | por confirmar |
| métricas | `prior_commits`, `lines_added`, `lines_deleted`, `churn`, `days_since_last_change`, `distinct_contributors` | `ccd_k2`, `max_conf_k2`, `top_partner` | `ncloc`, `code_smells`, `sqale_index`, … |

## 2. Reglas acordadas / pendientes

| Decisión | Regla propuesta por William (E2) | Estado |
|---|---|---|
| Universo por corte | Universo elegible = **árbol del corte** (`git ls-tree -r`), verificado por tag/SHA. **No** seleccionar desde T5 para cortes anteriores. En el piloto: 513 (.java) en T3/3.18.0, 526 en T4/3.19.0, 527 en T5/3.20.0. | Propuesta firme |
| Ramas, ancestría y fechas | Corte = **SHA exacto** del tag de release; features con `committer date ≤ decision_time`; una fecha sola no prueba disponibilidad. | Propuesta firme |
| Identidad y episodios | Distinguir **alta, renombre/movimiento, baja, copia, reintroducción e indeterminado**. El renombre es continuación; la **reintroducción abre episodio nuevo** y NO hereda la historia del archivo eliminado. `--follow` no sigue de forma fiable cadenas de renombres → se usa un caminador por saltos. Si la evidencia no basta, **estado indeterminado**. | Propuesta firme |
| Métricas E2 | Conservar las existentes; `prior_commits` cuenta **sólo el episodio vivo**; documentar unidades, merges, autoría y eventos usados por SHA. | Propuesta firme |
| Medidas E3 (M1/M2) | Conservar; documentar k, universo, merges, commits masivos, denominadores e historias vacías. | **[pendiente con Yatana]** |
| Métricas E1 | Mismo snapshot y procedencia verificable; distinguir ausente de cero observado. | **[pendiente con Yatana]** |
| Integración | Unicidad por la clave; compatibilidad de identidad y SHA; rechazar llaves duplicadas; impedir publicación válida ante errores bloqueantes (fail-closed). | **[pendiente con Yatana]** (coordinar con su integrador) |
| Reproducibilidad | Versiones, comandos, manifiestos con hashes SHA-256; escritura en *staging* y promoción sólo si pasan las invariantes; cambio de esquema sólo por acuerdo. | Propuesta firme |

## 3. Ejemplo de datos de prueba (repositorio controlado)

Se entrega un repositorio Git **controlado** (no commons-lang) para verificar el esquema con resultados
esperados definidos a mano, y un *runner* de autoprueba.

- **Constructor:** `scripts/build_fixture.sh` (determinista: fija fechas y autor).
- **Historia:** alta de Alpha y Beta (corte T1) → rename Alpha→Gamma y modificación de Beta → alta de Delta y baja de Beta (corte T2) → modificación de Gamma y **reintroducción** de Beta (corte T3).
- **Resultado esperado** (ver `EXPECTED_FIXTURE.md`): universo T1 = {Alpha, Beta}; universo T2 = {Gamma, Delta}; Delta no elegible en T1 (no nacido); Beta no elegible en T2 (eliminado); Gamma = identidad por renombre desde Alpha (`prior_commits` 2 en T2, 3 en T3); **Beta en T3 = reintroducción, `prior_commits` = 1** (no hereda la Beta eliminada), episodio `#ep2`.
- **Caso inválido (negativo):** repositorio inexistente, tag/SHA inexistente y **discrepancia tag/SHA** → la ejecución aborta con código ≠ 0 y no publica dataset.
- **Ejecutar:** `py scripts/sprint3_e2.py --selftest` → **13/13 PASS** (positivas y negativas).

## 4. Pendientes

- **[pendiente con Yatana]** confirmar la clave con `episode_id` en su integrador y las reglas E3/E1.
- La selección de 30 archivos del Sprint 2 es **cohorte de desarrollo/regresión**, no muestra confirmatoria; la dirección fija el conjunto común de evaluación.
- Si Yatana no confirma a tiempo, William entrega esta propuesta y el ejemplo de prueba para revisión de la dirección, sin asumir E3.
