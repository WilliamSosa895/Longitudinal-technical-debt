# Contrato de datos longitudinales — E2

**Proyecto Guiado · Sprint 3A · William Tehuatle Sosa**
**Versión:** 2.0 (2026-12-18). Sustituye a la 1.0 (2026-12-10, commit `8e64f02`), cuyo historial se
conserva en Git. Incorpora las reglas que el Sprint 3A fijó y verificó (A1–A5).
**Estado:** el lado **E2 está implementado y verificado**; las reglas que dependen de E3 y E1 siguen
**no confirmadas → a criterio de la dirección**. E2 no asume ni fabrica la medición de E3.
**Piloto de desarrollo/regresión:** Apache Commons Lang (30 rutas). No contiene datos confirmatorios.

> El esquema no se cambia unilateralmente después de acordado. Toda diferencia de medición se documenta
> con sus SHA, sin sustituir valores en silencio.

## 1. Observación y clave

Una observación = **un archivo identificable en un corte histórico exacto**.

**Clave de integración:** `project_id + artifact_id + episode_id + decision_sha`. Debe ser **completa y
única** en cada fila elegible; si dos rutas compartieran clave, la ejecución **no publica** (código 3).
No se usa la fecha ni la ruta como sustituto de la clave.

| Campo | Tipo | Regla |
|---|---|---|
| `project_id` | texto | Se toma de la **configuración** (`cortes_*.json`), nunca del nombre de la carpeta. |
| `artifact_id` | texto | **Ruta raíz del linaje** (donde ocurrió el alta verdadera). No depende del orden de filas ni del nombre actual. |
| `episode_id` | texto | `<ruta raíz>#ep<n>`; `n` = número de altas verdaderas en esa ruta hasta la raíz (1, 2, 3…). |
| `path_at_decision` | texto | Ruta en el **árbol del corte**. |
| `decision_sha` | hex(40) | SHA completo del commit del corte; si se da un tag, debe resolver exactamente a ese SHA. |
| `decision_time` | ISO-8601 con zona | Instante del *committer* del corte, en forma canónica (UTC como `+00:00`, aunque Git lo escriba `Z`). |
| `eligibility_status` | `elegible` / `no_elegible` | |
| `motivo` | enum | `no_nacido`, `eliminado`, `trasladado`, `fecha_discordante`, `incertidumbre` (vacío si es elegible). |
| `identity_status` | enum | `sustentada`, `sustentada_renombre`, `indeterminado_reintroduccion`, `indeterminado`. |
| `change_type` | texto | Razón legible: alta, renombres desde la raíz, reintroducción, ruta reutilizada, copia candidata, traslado. |
| 6 métricas | entero | `prior_commits`, `lines_added`, `lines_deleted`, `churn`, `days_since_last_change`, `distinct_contributors` (sección 3). |
| `prior_commits_follow_heredado` | entero | Valor del método anterior (`git log --follow -M90%`), sólo para comparar. |
| `evidence_status` | texto | Estado **por campo**: `metrica=estado;…` con `observado`, `ausente`, `no_aplicable` o `no_verificable`. |
| `provenance_ref` | texto | Localizador estable de la evidencia de la fila (sección 4). |

**Registro a utilizar:** `E2_REGISTRO_IDENTIDAD.csv` (una fila por observación elegible:
`project_id, artifact_id, episode_id, decision_sha, path_at_decision, identity_status`). Coincide en
ambos sentidos y sin duplicados con las filas elegibles de `E2_DATASET_CONTRATO.csv` (se verifica antes
de publicar). El archivo anterior `E2_IDENTIDAD_ENFOQUE.csv` se retiró: anclaba el episodio en la ruta
actual y sus identificadores difieren en 33 filas (los 11 archivos con renombres × 3 cortes).

## 2. Reglas firmes de E2

| Tema | Regla |
|---|---|
| **Corte y universo** | Corte = SHA exacto del tag de release. Universo = archivos `.java` del **árbol de ese commit**, clasificados en producción (`src/main/java/`), prueba (`src/test/java/`) u otro. No se selecciona desde el último corte. |
| **Identidad** | Un **linaje** empieza en un **alta verdadera** (creación que no es renombre) y continúa por **renombres** detectados con similitud ≥ 90 % (`git -M90%`) en el commit completo. Un archivo que se mueve queda `trasladado` en su ruta anterior; la identidad no termina. |
| **Episodios** | Una **reintroducción** tras una baja abre un episodio nuevo y **no hereda** la historia anterior (continuidad lógica incierta → `indeterminado_reintroduccion`). Una **ruta reutilizada** por un archivo distinto tras un traslado también abre episodio nuevo. Una **copia** no hereda historia; sólo se registra como copia candidata. |
| **Eventos admitidos** | Commits que modifican la ruta vigente de **cada segmento del linaje**, acotados entre las dos transiciones del segmento, con el **historial completo** de Git (sin poda de ramas). |
| **Fusiones** | No cuentan como evento: su cambio ya está en los commits de la rama lateral. Se registran como excluidas, con motivo. Las líneas de los demás commits se miden contra su único padre. |
| **Doble conteo** | Un commit cuenta **una sola vez** por observación (conjunto por SHA), aunque toque dos segmentos (por ejemplo, el commit de un renombre). |
| **Renombres** | Las líneas de la transición se miden con los dos lados del renombre (`-M90%`); un renombre puro aporta 0/0. |
| **Regla temporal** | Un evento se admite si es el corte o un **ancestro** suyo **y** su instante de *committer* es ≤ al del corte, comparando ambos en UTC. Una rama lateral no fusionada no aporta eventos. Si un ancestro tiene un instante posterior al corte, la observación se **aísla** (`fecha_discordante`): se muestran ambos SHA e instantes, no se calcula recencia y no entra al registro. Se usa la fecha de committer; la de autor se conserva como dato. |
| **Fallo seguro** | Ante insumos inválidos, errores de Git o invariantes no satisfechas, no se publica nada; la salida válida anterior se conserva (promoción atómica). |

## 3. Las seis métricas

| Métrica | Definición (sobre los eventos admitidos del episodio en el corte) |
|---|---|
| `prior_commits` | Número de SHA distintos admitidos (incluye el alta). |
| `lines_added` / `lines_deleted` | Suma de líneas agregadas / eliminadas de esos eventos. |
| `churn` | `lines_added + lines_deleted` (se verifica fila por fila). |
| `days_since_last_change` | Días de calendario entre la fecha UTC del instante del corte y la del último evento admitido. Vacío y justificado si no hay evento admisible. |
| `distinct_contributors` | Nombres de autor distintos, tal como aparecen en el commit. Los alias no se fusionan: una persona con dos variantes de nombre cuenta dos veces, y dos nombres con el mismo correo también. El efecto está medido en `evidencia_e2/a4/colaboradores_alias.csv`. **La regla definitiva queda a criterio de la dirección.** |

## 4. Procedencia

- `E2_EVENTOS.csv` registra cada evento **incluido** en las métricas y cada candidato **excluido**, con:
  `project_id, artifact_id, episode_id, decision_sha, corte, path_at_decision, event_sha,
  committer_instant, author_instant, ruta_vigente, padre_usado, tipo_cambio, lines_added, lines_deleted,
  autor_id, decision, motivo`.
- `provenance_ref` de una fila elegible = `E2_EVENTOS.csv#<project_id>|<artifact_id>|<episode_id>|<decision_sha>`.
  Para una ruta ausente del árbol apunta al inventario del corte (`E2_UNIVERSO_<corte>.csv`) con su motivo.
- **Verificación sin Git:** `py scripts/sprint3_e2.py verificar out_commons-lang/run` reconstruye las seis
  métricas de cada fila elegible **sólo desde sus eventos incluidos** y cruza el dataset con el registro de
  identidad. La misma comprobación se ejecuta antes de publicar; si falla, no se publica.

## 5. Repetición e integridad

`RUN_MANIFEST.json` separa los **datos comparables** (`codigo` con SHA-256 del script, commit y si difiere
de él; `configuracion` y `seleccion` con sus huellas; `comando`; `reglas`; `cortes`; `salidas` con el
SHA-256 completo de cada tabla) de la sección **`ejecucion`** (fecha, versiones de Python y Git, rutas
locales), que no se compara entre ejecuciones. El manifiesto no incluye su propia huella. Todos los
archivos de texto se guardan con finales de línea LF (`.gitattributes`), para que las huellas coincidan en
Windows y en Linux.

## 6. Pendiente con E3 y E1 (a criterio de la dirección)

| Tema | Estado |
|---|---|
| Que el integrador de E3 una contra `E2_REGISTRO_IDENTIDAD.csv` con la clave que incluye `episode_id` | No confirmado por E3 |
| Medidas de E3 (M1/M2): k, universo, fusiones, commits masivos, denominadores, historias vacías | No confirmado por E3 |
| Métricas E1: mismo corte y procedencia verificable; distinguir ausente de cero observado | No confirmado |

Las 30 rutas del piloto son una **cohorte de desarrollo/regresión**. Ampliar la extracción a todo el
inventario o fijar la población requiere decisión de la dirección (ver `evidencia_e2/a3/regla_inclusion.md`).
