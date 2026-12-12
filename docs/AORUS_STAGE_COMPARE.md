# Análisis offline de informes del laboratorio Aorus

Complemento R2 de #254. No ejecuta el laboratorio, no usa cámara ni
modelo y no cambia su salida. Lee informes JSON locales de confianza:

    python -m tools.aorus_stage_compare informe.json

Compara dos ejecuciones si el operador confirma que proceden del mismo
equipo, revisión, dependencias y pesos. El informe de #254 por sí solo
no contiene todas esas pruebas de procedencia; la herramienta no las
atestigua. Para comparación de hilos, cambiar únicamente --threads:

    python -m tools.aorus_stage_compare uno.json dos.json --same-host-revision

Comprobar igualdad de fixture, número de frames, plataforma, Python,
OpenCV, modo neuronal, presentación, OpenCL, resolución CPU y método
de RSS. No comparar macOS y Windows como optimización. No exige repetir
el laboratorio ahora. Rechaza conteos, cierre o sumas incoherentes;
si hay residual negativo, conservar el original como diagnóstico sin
forzar conciliación. Las participaciones usan pared y CPU por separado,
incluido el residual de orquestación. La reducción porcentual positiva
indica menor valor; un cero de CPU no permite estimar reducción y un
RSS no disponible permanece nulo. RSS es pico de vida del proceso, no
payload ni suma de picos. No interpreta percentiles, calidad de detección,
energía, latencia física ni presupuesto integral. Una pareja es solo
una comparación descriptiva, no evidencia estadística de mejora.

20 pruebas focales sobre informes artificiales en Linux/Python 3.13.5,
pytest (0,28 s) y compileall correctos. Blobs exactos de código
097e97507d52cff7d2d1be7b3c6822f16f80c1f4 y tests
17130bf023438380c4f69376dde4fcab5bbb4fc5. Sin checkout global por DNS,
suite íntegra/lock/Ruff/auditoría locales pendientes de CI. No se
ejecutó #254 ni se repitió preflight, matemáticas o códec. Resultado
Aorus pendiente en la revisión inicial. No modifica criterios oficiales.


## Resultado nativo y ampliación 12/12/2026

[Informe aportado por Santiago en #48](https://github.com/SantiagoMB7766/Sanvic/issues/48#issuecomment-7641087442):
HEAD declarado `6969215`, Windows 11, Python 3.12.10, OpenCV 4.14,
un hilo solicitado y efectivo, OpenCL desactivado. 120/120 frames e
inferencias, cero propuestas neuronales y 120 polígonos de fixture,
57,296 s pared y 56,203 s CPU. Inferencia 98,47 % de pared y mediana
434,488 ms; pico residente 312.500.224 B. Ambas sumas concilian.

El resumen conserva los conteos de inferencias, omisiones, propuestas y
polígonos por separado, calcula throughput integral (2,094 frames/s
en este informe) y media de pared por llamada, y distingue CPU medida
cero en una etapa ejecutada de una etapa no llamada. En comparaciones,
`output_counts_match` indica igualdad de los dos conteos de salida,
no igualdad de detecciones ni equivalencia de calidad. La prueba de
regresión reproduce los agregados sin ejecutar un modelo ni una escena.

25/25 pruebas focales y compileall en Linux, sobre los dos módulos
reconstruidos con blobs iniciales exactos; código final
`2a207ed9acdd2c02d5d03b661557968b53152ad5`, tests
`f5764e1b9afd9461b55c4a24927315eac7164219`. DNS Git directo
fallido, no checkout integral, lock, CLI ni auditoría locales;
Ruff no instalado en este entorno. CI de la nueva revisión requerida.

Una sola ejecución no demuestra mejora, precisión ni presupuesto
del productor. No repetir el ensayo de un hilo por rutina, ni comparar
macOS y Windows como optimización. Si se autoriza comparar hilos,
usar el mismo host, fixture, versión y pesos verificados, repeticiones
en procesos nuevos y conservar resultados y omisiones. Sin cambio
de defaults, escenario, modelo o criterios oficiales.
