# Comparación offline de dos anotaciones de anclas

RES-S-T02-ANCHOR-REVIEW-20261210 · Santiago · R2 de desarrollo, 10-12-2026.

El paquete de segunda anotación ciega de #219 requiere comparar las dos
referencias antes de adjudicar discrepancias. Esta utilidad usa
AnchorReference y ObservationRef existentes; no recibe predicciones,
fotogramas ni identidad física. La agenda de una sesión define todas
las oportunidades. No confundir ausencia de una fila con objeto ausente.
La alineación con el medio, el mismo punto físico, la independencia de
los revisores y la procedencia deben verificarse fuera de esta función.

Para dos rectángulos A y B, el mínimo de la distancia es la norma de las
separaciones no negativas de sus intervalos por eje. El máximo es la
norma de las distancias máximas entre extremos opuestos por eje. Son
cotas geométricas exactas (sujetas al redondeo de punto flotante), no
intervalos de confianza. Si la cota superior no excede la tolerancia
declarada, within; si la inferior es estrictamente mayor, outside;
en otro caso, indeterminate. La intersección por sí sola no certifica
acuerdo. La tolerancia debe fijarse antes de comparar; no se propone
un nuevo umbral operativo.

Los estados missing_a, missing_b y missing_both preservan los huecos;
unknown no acredita acuerdo; state_disagreement distingue estados
conocidos incompatibles; same_nonvisible no acredita localización.
Los estados de cada revisor se conservan; no se promedian rectángulos
ni se elige una referencia. La revisión manual debe resolver o
mantener como indeterminadas las discrepancias antes de congelar
referencias. El iterador requiere una sesión, índices estrictamente
crecientes y timestamps no decrecientes; rechaza referencias ajenas,
duplicadas, reordenadas o con timestamp discordante. Consumirlo por
completo antes de aceptar un informe. O(n+a+b) tiempo y O(1) memoria
auxiliar, excluyendo entradas y resultados acumulados por el llamante.

## Evidencia y límites

23 pruebas nuevas y 74 regresiones de anclas/geometría: 97/97
aprobadas localmente (5,11 s), Python 3.13.5 Linux x86_64.
compileall correcto. Código probado con fuentes del ZIP privado R3 #214,
cuyo árbol coincide con GitHub; los módulos de anclas/geometría y
temporal permanecen idénticos en main tras #220. No checkout del main
completo, lock, suite integral, Ruff o auditoría local; CI nueva exigida.
No se procesaron referencias humanas nuevas, medios ni predicciones.
No prueba eficacia real, no cambia runtime, contrato, defaults o
criterios. T02–T04 siguen pendientes. No se sustituye el segundo revisor.
