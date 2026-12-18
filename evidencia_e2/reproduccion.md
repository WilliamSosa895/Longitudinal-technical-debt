# Informe de reproducción e integridad — E2 (Sprint 3A, A5)

**Rama:** `sprint3-e2` · **Piloto:** Apache Commons Lang (cortes T3 = 3.18.0, T4 = 3.19.0, T5 = 3.20.0)

| Qué | Commit (SHA completo) |
|---|---|
| Código ejecutado (extractor `scripts/sprint3_e2.py`) | `bf7e118e88bfdece47a6e8483641c8d27490839a` |
| Salida publicada (`out_commons-lang/run/`) y comparación de las dos ejecuciones | `4d069d9bd9f06742561dfc0e59e7b96a21ed9d23` |

El manifiesto publicado (`out_commons-lang/run/RUN_MANIFEST.json`) registra en la sección `codigo` el
commit `bf7e118…` con `modificado_respecto_al_commit: false`: la salida se generó con el código publicado,
sin cambios locales. El commit final de la entrega se indica en el correo de avance (un archivo no puede
contener el SHA del commit que lo contiene).

## 1. Cómo se repite

Desde la raíz de un **clon limpio** de la rama, con un clon completo de commons-lang
(en Windows, Git Bash; el script usa `py` si existe y si no `python3`):

```bash
bash scripts/reproducir_a5.sh "<ruta al clon completo de commons-lang>"
```

El script ejecuta el bloque del anexo (sección 6): dos ejecuciones en una carpeta temporal (`uno` y `dos`),
las compara (`comparar`), publica la ejecución `uno` en `out_commons-lang/run/` y la verifica (`verificar`).
Cualquier fallo termina con código distinto de 0. El comando equivalente, paso a paso:

```bash
LANG_REPO=repos/commons-lang
DESTINO=$(mktemp -d) || exit 1
for intento in uno dos
do
    py scripts/sprint3_e2.py run "$LANG_REPO" \
        cortes_commons-lang.json seleccion_enfoque.txt \
        "$DESTINO/$intento" || exit 1
done
py scripts/sprint3_e2.py comparar "$DESTINO/uno/run" "$DESTINO/dos/run"
```

## 2. Dos ejecuciones limpias (equipo de William, Windows)

- **Entorno:** Windows 11, Git Bash, Python 3.8.10, `git version 2.52.0.windows.1`; clon limpio
  `clon_a5` en `bf7e118…`.
- **Resultado:** `COMPARACION: IDENTICAS - observaciones=90; elegibles=89; motivos={'no_nacido': 1};
  eventos incluidos=7729, excluidos=872`.
- Los 7 archivos de datos coinciden byte a byte y, del manifiesto, coinciden todas las secciones de datos
  (`esquema_manifiesto`, `project_id`, `codigo`, `configuracion`, `seleccion`, `comando`, `reglas`,
  `cortes`, `salidas`). Sólo difiere la sección `ejecucion` (fecha, rutas locales, versiones), que por
  diseño no se compara.
- `VERIFICACION: OK - 89 filas elegibles reconstruidas desde E2_EVENTOS.csv (6 metricas) y claves
  dataset = registro de identidad, sin duplicados.`
- **Evidencia:** [`a5/comparacion_ejecuciones.csv`](a5/comparacion_ejecuciones.csv).

## 3. Otra persona, otro sistema operativo (Windows contra Linux)

La misma versión del código (`bf7e118…`, clon limpio, sin cambios) se ejecutó también en Linux
(Python 3.13.18, `git version 2.43.0`) y se comparó con la salida publicada desde Windows:

- **Resultado:** `COMPARACION: IDENTICAS` — los 7 archivos de datos y todas las secciones de datos del
  manifiesto coinciden.
- **Evidencia:** [`a5/comparacion_windows_linux.csv`](a5/comparacion_windows_linux.csv).

## 4. Huellas verificadas desde un clon limpio (antes de regenerar nada)

En un clon limpio nuevo (`clon_verificacion`, Windows real, commit `4d069d9…`), sin volver a generar datos:

```
$ py scripts/sprint3_e2.py huellas out_commons-lang/run
  E2_DATASET_CONTRATO.csv            Git True  clon True
  E2_DIFERENCIAS_vs_HEREDADO.csv     Git True  clon True
  E2_EVENTOS.csv                     Git True  clon True
  E2_REGISTRO_IDENTIDAD.csv          Git True  clon True
  E2_UNIVERSO_T3.csv                 Git True  clon True
  E2_UNIVERSO_T4.csv                 Git True  clon True
  E2_UNIVERSO_T5.csv                 Git True  clon True
HUELLAS: OK - todas las salidas coinciden en Git y en el clon; el manifiesto declara todas las tablas
```

`huellas` aplica la misma comprobación que el script del anexo (bytes guardados en Git `HEAD` y bytes
descargados contra la sección `salidas`) y además verifica que **el manifiesto declare todas las tablas
presentes y que no falte ninguna** (ninguna tabla antigua se entrega como actual). El script del anexo,
copiado sin cambios, también se ejecutó sobre `4d069d9…` en un clon con `core.autocrlf=true`: las 7
tablas `Git True clon True`, código de salida 0.

## 5. Los datos no cambiaron en A5

Las huellas SHA-256 de las 7 tablas publicadas en A5 son **idénticas** a las publicadas en A4
(`44f60d4…`). A5 añadió trazabilidad (manifiesto, comparación, verificación) sin alterar resultados.

| Tabla | SHA-256 |
|---|---|
| `E2_DATASET_CONTRATO.csv` | `cbd30c820df3e83866fac1ff01d401a7374eb3211f1b96573ace3b831c5a0832` |
| `E2_DIFERENCIAS_vs_HEREDADO.csv` | `0b3b6e22c47307753d488d353f40fe730a84ba0c3fd0cf0e68dba17876709f2d` |
| `E2_EVENTOS.csv` | `cea25b2446b30afe82304b293d50bc0052f73acec690505419eb1d79924ff08d` |
| `E2_REGISTRO_IDENTIDAD.csv` | `0167c5c5c1c6b11cf616607b5c6fe734b77a3a310c7b95fc96077f166a394bc2` |
| `E2_UNIVERSO_T3.csv` | `f0947a3cba04f4b49cd6ceef8ddeff6d974f19d551edefba91711602075432a1` |
| `E2_UNIVERSO_T4.csv` | `cb2a576b85ae3de7d43c675c99bb5e68101e4a823501b682585b8b26b40272cc` |
| `E2_UNIVERSO_T5.csv` | `47d4acf4d7336a47f60335c562bb4da32026d9399019590b81dc331074f52e4e` |

## 6. Problemas que la verificación descubrió y cómo se resolvieron

| # | Problema | Cómo se detectó | Corrección | Commit |
|---|---|---|---|---|
| 1 | El archivo `gitattributes` no tenía punto; Git lo ignoraba. En Windows (`core.autocrlf=true`) los CSV se descargaban con CRLF y **las 7 huellas fallaban** en la columna "clon" | Clon de la versión anterior con `core.autocrlf=true`: 7/7 `clon False` | Renombrado a `.gitattributes`, se conservan las reglas (`*.sh`, `*.py`) y se añaden `*.csv`, `*.json`, `*.txt`, `*.md` con `eol=lf`; los CSV se escriben con `lineterminator="\n"` y el manifiesto con `newline="\n"` | `89eaa38…` |
| 2 | En Windows, la ejecución sobre commons-lang **abortaba** (`UnicodeDecodeError`, byte `0x90`): Python leía la salida de Git con cp1252 y dos autores del proyecto tienen nombre en caracteres chinos (UTF-8). En Linux no ocurría | Primera ejecución del paso 2 en el equipo de William | La salida de Git se lee siempre como UTF-8 (`encoding="utf-8"`), independiente del sistema; prueba nueva con un autor fuera de cp1252 (`Đorđe …`), que con el código anterior reproduce el error | `bf7e118…` |
| 3 | Las pruebas negativas sólo comprobaban "que fallara": una excepción por otro motivo habría contado como correcta | Revisión contra el anexo y **pruebas de mutación** (romper el programa a propósito): 2 de 6 mutaciones no se detectaban | Cada prueba negativa verifica código de salida, mensaje y estado final de los archivos; se añadieron la falla simulada al activar, el bloqueo de publicación si la reconstrucción A4 falla y la historia con fusión. Las 6 mutaciones se detectan | `89eaa38…` |

Ninguno de estos problemas cambió los datos publicados; los tres afectaban a la posibilidad de que otra
persona verificara o repitiera el resultado.

## 7. Registro de pruebas

[`pruebas.csv`](pruebas.csv) contiene 71 filas con los campos del anexo (`caso`, `entrada_o_historia`,
`comando`, `resultado_esperado`, `resultado_observado`, `codigo_salida`, `estado`,
`ubicacion_evidencia`): las 56 pruebas de `--selftest` y las 15 consultas de las historias de A2. Estado:
71 `cumple`. Se regenera con:

```bash
py scripts/sprint3_e2.py --selftest --registro evidencia_e2/pruebas.csv
```

El registro sale idéntico en Windows y en Linux (los repositorios de prueba son deterministas y las
rutas temporales se sustituyen por `<fixture>` y `<tmp>`).
