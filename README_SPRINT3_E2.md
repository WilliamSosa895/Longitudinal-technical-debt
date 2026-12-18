# Sprint 3A — E2: reconstrucción histórica verificable

**Estudiante:** William Tehuatle Sosa · **Rama:** [`sprint3-e2`](https://github.com/WilliamSosa895/Longitudinal-technical-debt/tree/sprint3-e2)
· **Piloto:** Apache Commons Lang (30 rutas; cortes T3 = 3.18.0, T4 = 3.19.0, T5 = 3.20.0)

| Versión de esta entrega | Commit (SHA completo) |
|---|---|
| Punto de partida del Sprint 3A (contrato v1.0, sobre la revisión de código `98de3cc`) | `8e64f02d102a7e18c06746bdbd9c0e79789792bc` |
| Código del extractor (`scripts/sprint3_e2.py`) | `bf7e118e88bfdece47a6e8483641c8d27490839a` |
| Salida publicada (`out_commons-lang/run/`) | `4d069d9bd9f06742561dfc0e59e7b96a21ed9d23` |
| Commit final que contiene la entrega | se indica en el correo de avance (un archivo no puede contener el SHA de su propio commit) |

**Pregunta de esta etapa:** ¿cómo demostrar que cada métrica corresponde al archivo correcto, a su
historia y únicamente a la información disponible en cada corte temporal?

---

## 1. Qué se corrigió

| Bloque | Qué hace ahora el extractor | Commit |
|---|---|---|
| **A1 · Una ejecución inválida no publica datos** | Rechaza insumos vacíos, rutas duplicadas y tags/SHA que no corresponden; distingue un error de lectura de Git de una ruta ausente; escribe en *staging* y activa la salida de forma **atómica**: si algo falla, la última salida válida queda intacta. | `1f71204` |
| **A2 · Identidad a través de cambios de ruta** | Reconstruye el **linaje** de cada archivo (alta → renombres ≥ 90 %) y distingue **baja**, **traslado**, **reintroducción**, **ruta reutilizada** y **copia**; episodios sin límite (`#ep1`, `#ep2`, `#ep3`…); `project_id` desde la configuración; clave única o no se publica. | `94777e0` |
| **A3 · Cada corte sólo con lo disponible en ese momento** | `decision_time` con zona; universo del árbol del corte (producción/pruebas); un evento cuenta si es ancestro del corte y su instante es ≤ al del corte (UTC); una **fecha discordante** aísla la observación; recencia en una misma escala (UTC). | `79a9d18` |
| **A4 · De dónde sale cada métrica** | `E2_EVENTOS.csv` (eventos incluidos y excluidos, con motivo), `evidence_status` por campo y `provenance_ref`; antes de publicar reconstruye las seis métricas **sólo desde los eventos**; fusiones excluidas, sin doble conteo. | `44f60d4` |
| **A5 · Proceso completo y reproducible** | `.gitattributes` (LF), manifiesto con código, insumos, configuración y huellas (la ejecución va aparte); pruebas negativas que verifican código, mensaje y estado de archivos; comandos `comparar` y `huellas`; lectura UTF-8 de Git en cualquier sistema. | `89eaa38`, `bf7e118`, `4d069d9` |

Las reglas quedan definidas en [`LONGITUDINAL_DATA_CONTRACT.md`](LONGITUDINAL_DATA_CONTRACT.md) (v2.0).

## 2. Cómo reproducirlo desde un clon limpio

Requisitos: Git, Python 3 (≥ 3.7; en Windows `py` desde Git Bash) y un **clon completo** de commons-lang
(`git clone https://github.com/apache/commons-lang repos/commons-lang`; la carpeta `repos/` está
excluida del repositorio). Antes de interpretar conteos, confirma que el historial está completo:
`git -C repos/commons-lang rev-parse --is-shallow-repository` debe devolver `false` (así fue en las
ejecuciones de esta entrega: Windows 11, Git 2.52.0, Python 3.8.10; y Linux, Git 2.43, Python 3.13).
Desde la raíz del clon:

```bash
# 1) Autoprueba sobre repositorios controlados (no requiere commons-lang)          -> 56/56 PASS
py scripts/sprint3_e2.py --selftest --registro evidencia_e2/pruebas.csv

# 2) Verificar las huellas de lo descargado, ANTES de regenerar nada                -> HUELLAS: OK
py scripts/sprint3_e2.py huellas out_commons-lang/run

# 3) Reconstruir las seis métricas desde los eventos (no requiere Git)               -> VERIFICACION: OK
py scripts/sprint3_e2.py verificar out_commons-lang/run

# 4) Dos ejecuciones limpias + comparación + publicación (≈ 2 min)                  -> IDENTICAS
bash scripts/reproducir_a5.sh repos/commons-lang

# 5) Evidencia por bloque (opcional)
py scripts/sprint3_e2.py casos   evidencia_e2/a2 --lang-repo repos/commons-lang
py scripts/sprint3_e2.py cortes  repos/commons-lang cortes_commons-lang.json seleccion_enfoque.txt out_commons-lang/run evidencia_e2/a3
py scripts/sprint3_e2.py metricas repos/commons-lang cortes_commons-lang.json seleccion_enfoque.txt out_commons-lang/run . evidencia_e2
```

En Linux use `python3` en lugar de `py`. El detalle de la repetición está en
[`evidencia_e2/reproduccion.md`](evidencia_e2/reproduccion.md).

## 3. Qué se entrega y dónde

| Producto | Ubicación |
|---|---|
| Código, contrato e instrucciones | [`scripts/sprint3_e2.py`](scripts/sprint3_e2.py), [`LONGITUDINAL_DATA_CONTRACT.md`](LONGITUDINAL_DATA_CONTRACT.md), este README, [`EXPECTED_FIXTURE.md`](EXPECTED_FIXTURE.md), [`scripts/reproducir_a5.sh`](scripts/reproducir_a5.sh) |
| Pruebas y resultados | `--selftest` (56 pruebas) · [`evidencia_e2/pruebas.csv`](evidencia_e2/pruebas.csv) (71 filas con los campos del anexo) |
| Tablas del piloto | [`out_commons-lang/run/`](out_commons-lang/run/): `E2_DATASET_CONTRATO.csv`, `E2_REGISTRO_IDENTIDAD.csv`, `E2_DIFERENCIAS_vs_HEREDADO.csv`, `E2_UNIVERSO_T3/T4/T5.csv` |
| Evidencia de eventos y linaje | [`out_commons-lang/run/E2_EVENTOS.csv`](out_commons-lang/run/E2_EVENTOS.csv), [`evidencia_e2/linajes.csv`](evidencia_e2/linajes.csv) |
| Identidad (A2) | [`evidencia_e2/a2/casos_identidad.csv`](evidencia_e2/a2/casos_identidad.csv) y [`historias/`](evidencia_e2/a2/historias/) |
| Cortes (A3) | [`evidencia_e2/a3/`](evidencia_e2/a3/): verificación tag/SHA e inventarios, exclusiones, F020, [propuesta de regla de inclusión](evidencia_e2/a3/regla_inclusion.md) |
| Métricas (A4) | [`evidencia_e2/a4/`](evidencia_e2/a4/): comparación con el Sprint 2, F003, colaboradores, ejemplo de conjuntos del mismo tamaño |
| Repetición e integridad | [`out_commons-lang/run/RUN_MANIFEST.json`](out_commons-lang/run/RUN_MANIFEST.json), [`evidencia_e2/reproduccion.md`](evidencia_e2/reproduccion.md), [`evidencia_e2/a5/`](evidencia_e2/a5/) |
| Piloto de enero | sección 5 de este README |

**Registro de identidad a utilizar:** `E2_REGISTRO_IDENTIDAD.csv`. El anterior `E2_IDENTIDAD_ENFOQUE.csv`
se retiró de los resultados vigentes (su versión sigue en el historial de Git, p. ej. en `79a9d18`); sus
`episode_id` difieren en **33 filas** porque anclaba el episodio en la ruta actual y no en la raíz del
linaje (los 11 archivos con renombres × 3 cortes).

## 4. Resultados

- **Pruebas:** 56/56 `--selftest` y 15/15 consultas de A2 (71 `cumple`). Las pruebas se comprobaron con
  **mutaciones**: rompiendo a propósito seis reglas del extractor, cada una hace fallar al menos una prueba.
- **Reproducción:** dos ejecuciones limpias **idénticas** en Windows; la misma versión en Linux da datos
  **idénticos** a los de Windows; huellas verificadas desde un clon limpio en Windows (7/7 `Git True clon True`).
- **Durante la verificación se encontraron y corrigieron tres problemas** que impedían repetir o verificar
  el resultado en otro equipo (archivo `gitattributes` sin punto, lectura de Git en Windows con autores no
  ASCII, pruebas negativas laxas). No cambiaron los datos. Ver `reproduccion.md`, sección 6.

## 5. Piloto (sección 7 del anexo)

**Versión probada:** extractor `bf7e118`; cortes y SHA en `cortes_commons-lang.json` (huella en el
manifiesto); selección de 30 rutas en `seleccion_enfoque.txt`.

| Corte | Rutas consultadas | Elegibles | Excluidas | Identidad incierta |
|---|---|---|---|---|
| T3 · 3.18.0 | 30 | 29 | 1 — F020 `ByteSupplier.java` (`no_nacido`: su alta `e56ce0f` es de 2025-09-09) | 1 — F003 `ClassUtils.java` (reintroducción) |
| T4 · 3.19.0 | 30 | 30 | 0 | 1 — F003 |
| T5 · 3.20.0 | 30 | 30 | 0 | 1 — F003 |

En cada corte, 10 identidades se sostienen por renombre (migraciones `lang → lang3` y `src/java → src/main/java`)
y las demás son altas directas. La identidad incierta se cuenta una sola vez y se marca como tal; no se trata
como verificada.

**Qué cambió respecto al Sprint 2 y por qué.** De 420 comparaciones (corte × ruta × métrica) contra
`D3_FOLD_TRAIN_CORREGIDO.csv`, `D3_FOLD_TEST_CORREGIDO.csv` y `D3_EVOLUTION_DATASET_CORREGIDO_commons-lang.csv`,
**8 difieren**, todas de **F003 `ClassUtils.java`**, y las explican dos commits de la vida previa de la ruta:
`f7c60dc9f` (alta, 2002-08-14, +221) y `318994915` (baja, 2002-09-06, −221). Al separar el episodio vivo
(que empieza en la reintroducción `870097e4b`, 2002-10-24) salen de la cuenta: commits 197 → 195 (T3) y
208 → 206 (T4, T5); churn 9,772 → 9,330 y 9,901 → 9,459. Ambos valores se conservan
(`prior_commits_follow_heredado`). Ver [`evidencia_e2/a4/comparacion_metricas.csv`](evidencia_e2/a4/comparacion_metricas.csv)
y [`F003_ClassUtils.csv`](evidencia_e2/a4/F003_ClassUtils.csv).

**Diferencias por umbral de similitud (pregunta distinta).** En T5, `git log --follow` al 50 % y al 90 %
difiere en **11 rutas** (F004, F010, F011, F014–F020, F028), y los conteos coinciden con los del Sprint 2
en las 30. En las 11 el seguimiento al 50 % cambia de archivo en una **copia** con similitud de 50–88 %
(por ejemplo, F020 se creó como copia al 80 % de `FailableByteSupplier`). Una copia no transfiere identidad,
así que el umbral de 90 % no se eligió por el resultado. Ver [`evidencia_e2/linajes.csv`](evidencia_e2/linajes.csv).

**Qué se conservó:** las seis métricas de las 89 observaciones elegibles son idénticas a las de la versión
revisada el 10 de diciembre; la integración histórica E1+E2+E3 no se modificó; `label_changed` queda fuera
de las métricas de entrada.

**Limitaciones:** 30 rutas de desarrollo (no muestra confirmatoria); un solo proyecto; la continuidad
lógica de F003 sigue incierta; los colaboradores se cuentan por nombre (sección 6); la medición de E3 y E1
y su correspondencia con E2 están pendientes.

## 6. Ejemplo de trazabilidad (F003 en T5)

La fila de `ClassUtils.java` en T5 (`E2_DATASET_CONTRATO.csv`) tiene `episode_id =
src/java/org/apache/commons/lang/ClassUtils.java#ep2`, `prior_commits = 206`, `churn = 9459` y
`provenance_ref = E2_EVENTOS.csv#commons-lang|src/java/org/apache/commons/lang/ClassUtils.java|…#ep2|598dfc16…`.
En `E2_EVENTOS.csv` esa clave tiene **206 eventos incluidos**, cuya suma da 5,542 + 3,917 = 9,459, y los
eventos **excluidos** con su motivo (los dos de 2002 y las fusiones). `verificar` hace esta reconstrucción
para las 89 filas.

## 7. Decisiones que requieren a la dirección

1. **Población:** ¿se incluyen las pruebas (`src/test/java/`) o sólo producción? ¿Se amplía E2 al
   inventario de producción (254 / 259 / 259) o se mantienen las 30 rutas? (`evidencia_e2/a3/regla_inclusion.md`)
2. **Colaboradores:** hoy se cuentan por nombre de autor. En 17 de 30 archivos la cuenta cambiaría por correo,
   en ambos sentidos (una persona con varias variantes de nombre, o varias con el mismo correo). Ninguna de las
   dos reglas resuelve los alias por sí sola. (`evidencia_e2/a4/colaboradores_alias.csv`)
3. **E3/E1:** confirmar que la integración use `E2_REGISTRO_IDENTIDAD.csv` con la clave que incluye
   `episode_id` (contrato, sección 6). Se avanzó sin esperar la integración de E3, como indicó la dirección.
4. **Reproducción por el equipo:** queda pendiente invitar a Leonardo y Óscar a repetir un caso siguiendo
   sólo este README (sección 7.5 del anexo).

## 8. Archivos anteriores

Los archivos `D3_*`, `D4_*`, `E2_CORREGIDO_commons-lang.csv` y `scripts/validate_e2.py` pertenecen al
Sprint 2 y se conservan sin cambios como referencia. El procedimiento heredado es `scripts/validate_e2.py`
en su versión `37094cc88b2210a66007e7457956260e5d7136cd` (cierre correctivo del 7 de noviembre); el vigente es
`scripts/sprint3_e2.py`. Sus salidas no se mezclan: la vigente está sólo en `out_commons-lang/run/`. `scripts/build_fixture.sh` fue sustituido por los
repositorios de prueba construidos en Python dentro de `sprint3_e2.py`.
