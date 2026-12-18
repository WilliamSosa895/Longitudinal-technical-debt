# Resultados esperados de los repositorios de prueba (historias controladas)

Los repositorios de prueba se construyen **en Python, dentro de `scripts/sprint3_e2.py`**
(`build_fixture_py`, `build_a2_histories`, `build_a3_histories` y los casos de A5). Son deterministas
(mismo autor, fechas fijas, contenido ASCII): producen los **mismos SHA en cualquier equipo**. No dependen
de bash ni de los finales de línea. (`scripts/build_fixture.sh` es la versión anterior y ya no se usa.)

Los resultados esperados se definen **a mano, antes de ejecutar el extractor**, y la autoprueba compara
automáticamente lo esperado con lo observado. Así la prueba es una verificación real y no una descripción
de la salida.

```bash
py scripts/sprint3_e2.py --selftest                                   # -> AUTOPRUEBA: 56/56 PASS
py scripts/sprint3_e2.py --selftest --registro evidencia_e2/pruebas.csv   # registro detallado
py scripts/sprint3_e2.py casos evidencia_e2/a2 --lang-repo repos/commons-lang  # evidencia A2
```

## 1. Fixture principal

| Commit | Fecha | Acción | Corte |
|---|---|---|---|
| c1 | 2020-01-01 | alta de `Alpha.java` y `Beta.java` | `cut-T1` |
| c2 | 2020-02-01 | renombre `Alpha.java → Gamma.java` (R100); modifica `Beta.java` | |
| c3 | 2020-03-01 | alta de `Delta.java`; **baja** de `Beta.java` | `cut-T2` |
| c4 | 2020-04-01 | modifica `Gamma.java`; **reintroduce** `Beta.java` (otro contenido) | `cut-T3` |

| Caso | Esperado |
|---|---|
| Universo T1 / T2 | `{Alpha, Beta}` / `{Delta, Gamma}`; el de T1 no cambia por commits posteriores |
| `Delta.java` en T1 | no elegible — `no_nacido` (no "cero actividad") |
| `Beta.java` en T2 | no elegible — `eliminado` |
| `Gamma.java` en T2 / T3 | `sustentada_renombre` desde Alpha; `artifact_id = Alpha.java`; `prior_commits` 2 / 3 |
| `Beta.java` en T3 | `indeterminado_reintroduccion`; episodio `Beta.java#ep2`; `prior_commits = 1` (no hereda la Beta eliminada) |
| `Beta@T1` y `Delta@T2` | ambos con 1 commit, **sin ningún SHA en común** (comparar conteos no basta) |
| SHA exacto con HEAD separado | mismo cálculo que con el tag |

## 2. Fallos que deben bloquear la publicación (A1)

Cada caso se acepta sólo si coinciden **el código de salida, el mensaje que explica la causa y el estado
final de los archivos**.

| Entrada | Código | Mensaje (fragmento) | Estado de los archivos |
|---|---|---|---|
| Repositorio inexistente | 2 | `la ruta del repositorio no existe` | consulta: no escribe nada |
| Tag/SHA inexistente | 2 | `(tag/SHA no existe)` | consulta: no escribe nada |
| Tag válido con SHA de otro corte | 2 | `discrepancia tag/SHA` | consulta: no escribe nada |
| Configuración sin `project_id` | 2 | `se requiere` | no se publica `run/` |
| Plan de cortes vacío | 2 | `plan de cortes` | no se publica `run/` |
| Selección vacía | 2 | `no hay rutas que analizar` | no se publica `run/` |
| Ruta duplicada en la selección | 2 | `rutas duplicadas` | no se publica `run/`; con salida previa, queda idéntica |
| Error de lectura de Git (rc 128) | 2 | `error de lectura de Git` | no se clasifica como `no_nacido` |
| Falla simulada **al activar** la salida nueva | 3 | `fallo al activar la nueva salida` | la salida válida previa queda idéntica (mismas huellas); sin `run.new`/`run.bak` |
| Métricas que no se reconstruyen desde los eventos | 3 | `A4 fallida (no se publica)` | la salida válida previa queda idéntica |
| Dos rutas con la misma clave | 3 | `conflicto de claves` | no se publica |
| `verificar` sobre un evento alterado (+1 línea) | 1 | `lines_added: dataset=` | `verificar` no modifica archivos |
| `verificar` con una fila borrada del registro | 1 | `en dataset y no en registro` | `verificar` no modifica archivos |

## 3. Historias de identidad (A2) — `evidencia_e2/a2/casos_identidad.csv`

| Historia | Consulta | Esperado |
|---|---|---|
| **Tres vidas**: alta → baja → alta distinta → baja → tercera alta | cada vida | episodios `A.java#ep1`, `#ep2`, `#ep3`, cada uno con 1 commit (su alta); tras cada baja, `eliminado` |
| **Renombres encadenados**: A → B → C → vuelve a A | en C / al volver a A | misma identidad y episodio `A.java#ep1`; 3 eventos en C y 4 al volver a A (incluida la creación); C queda `trasladado` |
| **Ruta anterior**: A → B | A y B en ese corte | A: no elegible, `trasladado a B.java` (la identidad no termina); B: continuidad, 2 commits |
| **Copia**: se crea A y se copia en B (A se conserva) | A y B | dos claves distintas; B con 1 commit propio y nota `copia candidata de A.java` (no hereda historia) |
| **Reutilización de rutas**: A → mueve A a B → crea otro A → mueve el segundo A a D → devuelve B a A | A y D al final | **dos claves distintas**: A = `A.java#ep1` con los 3 commits del primer archivo; D = `A.java#ep2` con los 2 del segundo |
| **Estabilidad** | orden invertido y clon en otra carpeta | mismas claves |

## 4. Historias temporales (A3) y de eventos (A4)

| Historia | Esperado |
|---|---|
| **Fecha discordante**: A con autor día 1 y committer día 5; un descendiente que sólo toca B es el corte (día 3) | A aislada: `no_elegible`, motivo `fecha_discordante`, muestra ambos SHA e instantes, **sin recencia** (ni −2 ni 0), fuera del registro; B sigue elegible |
| **Rama lateral no fusionada** con un cambio anterior al corte | el cambio lateral **no** aporta eventos; A con 1 commit y recencia 2 |
| **Rama lateral fusionada** (`merge --no-ff`) | el cambio lateral cuenta **una vez**; la fusión se excluye con motivo; A con 2 commits |
| **Recencia en UTC**: evento a las 20:00 −06:00 del día 1 (= 02:00 UTC del día 2), corte a las 03:00 UTC del día 2 | 0 días (con fechas locales saldría 1) |
| **Re-ejecución as-of**: se guarda un corte con A; después se elimina A y se crea B | el corte anterior da exactamente los mismos datos |
| Instante UTC escrito como `Z` (Git reciente) o `+00:00` (Git anterior) | mismo instante y mismo texto |

## 5. Expectativa manual y portabilidad (A5)

| Caso | Esperado |
|---|---|
| Un autor crea `A.java` con una línea el día 1 y la sustituye el día 2; corte en el 2.º commit | `prior_commits` 2, `lines_added` 2, `lines_deleted` 1, `churn` 3, recencia 0, 1 colaborador |
| Autor con letras fuera de cp1252 (`Đorđe 徐梦旗`) | se lee igual en Windows y Linux; 1 colaborador |
