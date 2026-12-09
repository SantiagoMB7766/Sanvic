# Referencia piloto de tipado Python

Con el intérprete de proyecto instalado desde `requirements-dev.lock`, ejecutar **mypy 2.4.1** desde un entorno de herramientas separado:

```bash
"$MYPY_PYTHON" -m mypy --python-executable "$SANVIC_PYTHON" --ignore-missing-imports sanvic
```

La opción solo indica cómo tratar bibliotecas externas sin metadatos de tipos. La referencia usa el mismo intérprete de proyecto antes y después; no hay exclusiones de módulos Sanvic, nuevos silenciamientos ni requisito de CI. Este resultado no implica que todas las funciones sin anotación estén comprobadas en modo estricto.

La revisión inicial corrigió contratos de tipos de cabeceras, catálogos de estados HTTP y OpenAPI sin cambiar su representación, un identificador SQLite opcional antes de confirmar la transacción, streams y valores numéricos de captura, tuberías de subprocesos, observaciones SQLite y contadores del ensayo prolongado. Sobre `18f1cc2` pasó de 117 a 89 observaciones. OpenAPI se sigue verificando con el frontend.

## Inventario de estabilización — 9 de diciembre de 2026

Sobre `12f0642` y el candidato, Mypy 2.4.1 con Python 3.12.15 en macOS ARM64:
**98 → 98**, mismos diagnósticos en 23 archivos de los 69 analizados.
Diez son compartidos y 88 de la línea de Santiago; backend, captura,
adaptador, temporal y operación local tienen cero con el comando global.
Son **diagnósticos estáticos**: los riesgos de ejecución de abajo son
candidatos a confirmar con regresión, no defectos reproducidos por el recuento.

| Archivo(s) en `sanvic/` | Componente | Diagnósticos | Causa y riesgo |
| --- | --- | ---: | --- |
| `cli.py` | CLI compartida | 6 | Tipado de episodios (1); estrechamiento de stream, id de sesión y detector opcionales (5). Prioridad alta: revisar las precondiciones de export y su cierre con Santiago. |
| `engine.py`, `synthetic.py` | Motor/fuentes compartidos | 2 + 2 | Estado inicial de array (1); firma escalar de OpenCV (1, discrepancia de stub); construcción de matriz NumPy y error derivado de `warpAffine` (2). Riesgo medio si se cambia la representación para satisfacer al analizador. |
| `detection.py`, `nanodet.py`, `preview.py`, `cadence.py` | Detección/cadencia/vista previa | 2 + 4 + 3 + 1 | Colección y tuplas de cajas; firmas/dtype y salida DNN; resultados opcionales y tuplas inferidas como vacías; estrechamiento numérico. Prioridad media; comprobar optional/salida DNN separadamente de los stubs. |
| `corpus_audit.py`, `corpus_group_support.py` | Auditoría de corpus | 13 + 2 | Diccionarios heterogéneos sin tipos internos y contadores `object`. Prioridad alta para preservar la distinción captura/omisión/anotación. |
| `corpus_media.py`, `prepare_image_corpus.py`, `cvat_import.py` | Ingesta offline | 1 + 6 + 2 | Interfaz de stream `readinto` (1); colecciones sin tipos y resultado opcional de decodificación (6); ramas de nodos XML opcionales (2). Prioridad alta: comprobar precondiciones antes de los parsers y codecs. |
| `object_dataset.py`, `session_reports.py`, `evaluate_objects.py` | JSONL/validación/reporte | 2 + 3 + 1 | Estrechamiento numérico y protocolo del temporal (2); opcional del informe (3); umbral opcional (1). Prioridad alta en validación y cierre; `TextIO` sobreespecifica el temporal. |
| `evaluation.py`, `object_evaluation.py`, `presence.py` | Evaluación | 2 + 3 + 3 | Cola sin anotación y valor opcional; variable reutilizada en dos representaciones; estrechamiento numérico y valor opcional iterable. Riesgo medio; casos opcionales primero. |
| `cadence_experiment.py`, `model_comparison.py`, `presence_experiment.py`, `validation_experiment.py`, `validation_scenarios.py` | Experimentos | 2 + 3 + 12 + 18 + 5 | Colecciones, variables reutilizadas, streams de escritura sobreespecificados, detector opcional, matrices y stubs OpenCV. Riesgo de reproducibilidad offline; revisar primero el camino de salida y luego separadamente las firmas nativas. |

La comprobación adicional de `tools/` (`--explicit-package-bases --follow-imports=silent tools`
en lugar de `sanvic`, para medir solo los scripts del paquete de espacio de
nombres) da **0 → 0** en ocho scripts. No se modifican.
Para detectar deuda propia que queda fuera de la comprobación global
se ejecutó por separado:

```bash
"$MYPY_PYTHON" -m mypy --python-executable "$SANVIC_PYTHON" --ignore-missing-imports \
  --disallow-untyped-defs sanvic/local_ops/config.py
```

Resultado focal **5 → 0**: firmas del lector/escritor y del bloqueo, inicialización
de `Config` y opción `create`. El lector expone `object` hasta que el consumidor
estrecha su estructura. Los dos defectos reproducidos de estado local se
describen en [la revisión de seguridad](INFRASTRUCTURE_READINESS.md#revisión-dirigida-de-seguridad-del-laboratorio)
y son independientes de los 98 diagnósticos heredados. No se agregan `Any`,
silenciamientos, exclusiones ni un nuevo requisito a CI.


## Lote de evaluación de objetos — Santiago, 9 de diciembre

Base `451ab33145501182396c073a1b1df838399f918f`; candidato de código `c3c1c2d805001c91f928e7ccff9a81a11154cd71`.
[Laboratorio independiente](https://github.com/SantiagoMB7766/Sanvic/actions/runs/48286267707),
job 148241671130, receta exclusiva de runner `cc69f6b` (no integrar).
Linux x86_64, CPython 3.12.16; lock de proyecto instalado con hashes y
solo wheels, pip check correcto; Mypy 2.4.1 en venv separado (dependencias
de la herramienta registradas mediante pip freeze, no lock de runtime).
Mismo comando global con --no-incremental, --no-error-summary y --no-color-output.

- `object_evaluation.py`: 5 → 0, paquete 100 → 95, demás diagnósticos
  idénticos como multiconjunto. Dos operadores de estrechamiento y tres
  diagnósticos por reutilizar `item` para tipos diferentes. Usar identidad
  explícita de tipo nativo y una variable distinta para predicciones. No
  cambiar operaciones, filtros, orden, matching, esquema ni defaults.
- 101 pruebas focales en base y 103 en candidato, Ruff en ambos correcto.
  Las dos nuevas regresiones conservan rechazo de subclases sin invocar
  comparadores. Un tercer caso añadido después de este ensayo reproduce
  en CPython 3.13.5 la pertenencia por igualdad de una metaclase que simula
  ser int; identidad la rechaza. Su prueba integrada requiere CI del head
  final. No es una afirmación de mejora de precisión neuronal o de CPU.
- Cotejo independiente de Miguel #172 `959561a`: CLI 6 → 0, paquete
  100 → 94, restantes diagnósticos idénticos; 71 focales antes/después.
  Son comparaciones separadas frente a la misma base, no un acumulado.
- Cotejo de #171 `6478e2f`: 10 focales y Ruff; 2.000 observaciones y
  467.876 B pico Python del adverso temporal. Pruebas adicionales muestran
  2.001 filas retenidas tras reset, 2.100 callbacks tardíos retenidos sin
  publicación y visible anterior tras error. Alcance lógico; no demuestra
  memoria global acotada o cancelación nativa. Comentarios de revisión en
  [#171](https://github.com/SantiagoMB7766/Sanvic/pull/171#issuecomment-7548773741)
  y [#172](https://github.com/SantiagoMB7766/Sanvic/pull/172#issuecomment-7548774752).

Referencia metodológica: [estrechamiento de tipos de Mypy](https://mypy.readthedocs.io/en/stable/type_narrowing.html)
y [tipos nativos Python](https://docs.python.org/3.12/library/stdtypes.html).
No incorporar código externo ni dependencias de ejecución. Sin requisito
nuevo de CI; sin criterios de MVP adicionales.


## Lote de validación offline — Santiago, 9 de diciembre

Base `e190fdd1b3928734349451da92b5e61d5c0c5f2a`; candidato de código `155def9b88c96e7b68262525eaaa7b57853ce0ee`.
[Laboratorio 48289692789](https://github.com/SantiagoMB7766/Sanvic/actions/runs/48289692789), job 148253578022, receta `98331f0` en rama de runner (no integrar).
Linux x86_64, CPython 3.12.16, lock del proyecto con hashes y solo wheels,
pip check correcto; Mypy 2.4.1 en venv separado, dependencias de la herramienta
registradas en pip freeze. Misma receta global que lote anterior.

| Módulo | Antes | Después |
| --- | ---: | ---: |
| object_dataset | 2 | 1 |
| session_reports | 3 | 0 |
| evaluate_objects | 1 | 0 |
| corpus_audit | 13 | 0 |
| corpus_group_support | 2 | 0 |
| Paquete completo | 95 | 75 |

Todos los diagnósticos fuera del lote permanecen idénticos como multiconjunto.
El aviso restante de object_dataset corresponde al wrapper temporal frente
a TextIO: queda fuera del lote por su frontera compartida, no se silencia.
TypedDict describe contadores heterogéneos sin alterar sus diccionarios de
ejecución. Se estrechan precondiciones de footer y score_floor, sin modificar
publicación ni esquema. En _number se exige identidad exacta de tipos int/float:
la base admitía un objeto con metaclase que simula igualdad con int y
__float__ personalizado, produciendo un encabezado de 92 B; el candidato
lo rechaza antes de escribir (0 B). No es una vulnerabilidad remota
demostrada; es coherencia de la API Python.

Focales (object_dataset, session_reports, corpus_audit, corpus_group_support,
corpus_preflight): 195 antes y 210 después, todas aprobadas; Ruff correcto.
En 200 fixtures deterministas (semilla 7786), se compararon auditoría,
soporte de grupos, evaluaciones e informes de dos predictores y comparación
de informes. Digest agregado idéntico
`d52b4eb8216850d8d145d7b2979b50e882c2ebff84c0f4431290ba3065ecfbc6`:
JSON canónico ordenado para resúmenes y bytes originales (hex) para informes
de sesión, con prefijos de longitud. Los fixtures tienen huecos, vacíos,
duplicados de clase y omisiones de predicción; las etiquetas de partición
de laboratorio no acreditan separación real. No prueba representativa
ni benchmark de rendimiento. Las duraciones de Pytest no son comparación
controlada de CPU. No dependencia de ejecución nueva.

Referencias: [TypedDict (especificación)](https://typing.python.org/en/latest/spec/typeddict.html),
[JSON en Python 3.12](https://docs.python.org/3.12/library/json.html),
[RFC 8259](https://datatracker.ietf.org/doc/rfc8259/).
Se conserva el rechazo de claves duplicadas y números no finitos; sin
incorporar código externo. CI exacta del candidato final pendiente al redactar.
