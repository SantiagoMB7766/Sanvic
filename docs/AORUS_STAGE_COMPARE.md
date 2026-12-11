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
Aorus aún pendiente del fundador. No modifica criterios oficiales.
