# Notas de lectura (relacionadas con decisiones y pruebas concretas)

> No son resúmenes generales: cada nota liga la lectura con una decisión o prueba de este sprint.

## Flint, Chauhan & Dyer (2022) — *Pitfalls and guidelines for using time-based Git data*

- **Fecha de autor ≠ fecha de committer y zonas horarias.** → Decisión: el corte se ancla al **SHA** del
  tag de release y la disponibilidad temporal se juzga por la **fecha de committer**, no por la de autor
  ni por una fecha suelta. Se refleja en la regla “Ramas, ancestría y fechas” del contrato.
- **Historia reescrita / commits fuera de orden.** → Prueba A5: “ampliar el historial con commits
  posteriores al corte **no** cambia el universo ni las identidades del corte congelado”; y la verificación
  de **correspondencia tag/SHA** (prueba negativa que aborta si no coinciden).
- **Fechas discordantes y ramas no ancestrales.** → Prueba de la batería: “no resolver por fecha sola”;
  el universo se toma del **árbol** del SHA, que es inequívoco.

## Fujimoto, Higo & Kusumoto (2021) — *Towards accurate file tracking based on AST differences*

- **El seguimiento de archivos por similitud (y `git --follow`) tiene límites**: puede perder renombres o
  sobre-atribuir historia. → Decisión A2: no confiar en `--follow`; usar un **caminador por saltos** y, cuando
  la evidencia no basta, **conservar estado indeterminado** (p. ej. `ClassUtils` queda
  `indeterminado_reintroduccion`, no “identidad única” por compartir nombre).
- **Diseño de evaluación con una referencia de seguimiento.** → Aplica al instrumento de tesina (A6):
  una tabla de casos con decisión heredada (A), decisión con controles (B) y **referencia independiente**,
  guardadas por separado hasta comparar; la continuidad de identidad puede requerir **adjudicación humana**.
- **No se implementa AST** (no se pide): se adopta su *reflexión* sobre límites y evaluación, no su método.
