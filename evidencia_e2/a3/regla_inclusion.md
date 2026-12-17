# A3 · Propuesta de regla de inclusión (pendiente de confirmación de la dirección)

> Es una **propuesta**. No amplía la extracción ni fija la población: según el anexo del Sprint 3A,
> la dirección decide antes de ampliar o fijar definitivamente la población.

## Cómo se construye cada corte (lo que ya hace el extractor)

1. **Corte = commit exacto del tag de release.** El tag se resuelve a su commit y se compara con el SHA
   completo de `cortes_commons-lang.json`; si no coinciden, la ejecución se detiene.
2. **`decision_time`** = instante completo del *committer* del commit del corte, con zona horaria.
3. **Universo del corte** = archivos `.java` del **árbol de ese commit** (`git ls-tree -r`), no una
   selección hecha desde el último corte.
4. **Clasificación por ruta:** `src/main/java/` = producción, `src/test/java/` = prueba, cualquier otra = otro.
   En los tres cortes del piloto no hay rutas "otro" (ver `cortes_verificacion.csv`).

## Cuándo se admite un evento de la historia

Un commit cuenta para una observación sólo si cumple **las dos** condiciones:
- es el propio corte o un **ancestro** suyo (equivale a `git merge-base --is-ancestor X corte` = 0);
  por eso una rama lateral no fusionada no aporta eventos aunque su fecha sea anterior;
- su **instante de committer** es menor o igual al del corte, comparando ambos en UTC.

Si un ancestro tiene un instante de committer **posterior** al corte (fecha discordante), la observación
se **aísla**: queda `no_elegible` con motivo `fecha_discordante`, se muestran ambos SHA e instantes, no se
calcula recencia (ni negativa ni cero) y no entra al registro de identidad. Se usa la fecha de committer
(cuándo el cambio entró a la rama) y no la de autor; la de autor se conserva en los eventos como dato.

## Regla de inclusión propuesta

Una ruta es **elegible** en un corte si:
1. es `.java` y está en el **árbol del corte**;
2. es de **producción** (`src/main/java/`), como las 30 rutas del piloto;
3. su identidad tiene un **alta visible** (linaje reconstruido) y una clave única
   `project_id + artifact_id + episode_id + decision_sha`;
4. todos sus eventos admitidos cumplen la regla temporal anterior.

**Exclusiones con motivo:** `no_nacido` (fuera del árbol y sin eventos hasta el corte), `eliminado` (baja),
`trasladado` (la ruta se movió; la identidad continúa en la ruta nueva), `fecha_discordante` e
`incertidumbre`. Las exclusiones quedan en el dataset y en `exclusiones.csv`.

## Puntos que requieren decisión de la dirección

- **¿Se incluyen las pruebas** (`src/test/java/`) en la población del experimento o sólo se inventarían?
  Hoy se inventarían por separado (259, 267 y 268) y el piloto usa sólo producción.
- **¿Se calcula E2 para todo el inventario de producción** (254, 259 y 259) o se mantienen las 30 rutas
  como cohorte de desarrollo? Por indicación del anexo, en esta entrega no se calculan las seis métricas
  para todo el inventario.
