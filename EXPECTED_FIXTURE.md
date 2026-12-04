# Resultados esperados del repositorio de prueba (fixture controlado)

El repositorio se construye con `scripts/build_fixture.sh` (determinista). Su historia y los
resultados esperados se definen **a mano** aquí, antes de correr el extractor (así la prueba es
una verificación real, no una descripción de la salida).

## Historia controlada

| Commit | Fecha | Acción | Corte |
|---|---|---|---|
| c1 | 2020-01-01 | alta de `Alpha.java` y `Beta.java` | **T1** |
| c2 | 2020-02-01 | renombre `Alpha.java → Gamma.java` (R100); modifica `Beta.java` | |
| c3 | 2020-03-01 | alta de `Delta.java`; **baja** de `Beta.java` | **T2** |
| c4 | 2020-04-01 | modifica `Gamma.java`; **reintroduce** `Beta.java` (otro contenido) | **T3** |

## Resultados esperados

| Caso | Esperado | Dimensión |
|---|---|---|
| Universo T1 | `{Alpha.java, Beta.java}` | elegibilidad as-of (A3) |
| Universo T2 | `{Gamma.java, Delta.java}` | elegibilidad as-of (A3) |
| `Delta.java` en T1 | **no elegible — no_nacido** (no cero actividad) | A3 negativa |
| `Beta.java` en T2 | **no elegible — eliminado** | A3 negativa |
| `Gamma.java` en T2 | identidad **sustentada_renombre** (desde Alpha); `prior_commits = 2` | identidad (A2) |
| `Gamma.java` en T3 | `prior_commits = 3` | identidad (A2) |
| `Beta.java` en T3 | **reintroducción**; `identity_status = indeterminado_reintroduccion`; **`prior_commits = 1`** (no hereda la Beta eliminada); episodio `Beta.java#ep2` | A2 (caso clave) |
| Repositorio inexistente | aborta, código ≠ 0 | A1 fail-closed |
| Tag/SHA inexistente | aborta, código ≠ 0 | A1 fail-closed |
| Discrepancia tag/SHA | aborta, código ≠ 0 | A1 fail-closed |

## Cómo comprobarlo

```
py scripts/sprint3_e2.py --selftest
```

Debe imprimir **13/13 PASS** (positivas y negativas). El *runner* construye el fixture, compara
cada caso contra lo esperado de esta tabla y verifica que las entradas inválidas aborten.
