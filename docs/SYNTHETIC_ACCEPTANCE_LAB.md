# Arnés de aceptación sintético de #48

Implementa las trazas deterministas del
[perfil r1](https://github.com/SantiagoMB7766/Sanvic/issues/48#issuecomment-7547529219)
[acordado por ambas líneas](https://github.com/SantiagoMB7766/Sanvic/issues/48#issuecomment-7547806806).
El reloj del arnés solo avanza cuando una prueba inyecta un paso. Los
callbacks de fin y de recolección también son explícitos. El arnés no
crea trabajadores, no lee archivos de vídeo y no usa red, pesos, cámaras,
GUI ni datos externos. No replica la comparación de políticas de
[Exp.044](EXPERIMENTO_044.md) ni integra el doble con la CLI.

Desde la raíz, con el entorno fijado del proyecto:

```bash
python -m pytest -q tests/test_synthetic_acceptance_experiment.py
```

| Traza | Criterio comprobado |
| --- | --- |
| T | Cobertura de captura 235 ms e inferencia explícita 80 ms, un empate, retroceso rechazado, hueco 100 ms + 1 ns y cola censurada al reset. Una única observación nueva tiene cobertura cero. Reusa `SessionTimeline`. |
| S | Cinco ofertas: dos completadas (una vacía), una fallida, una reemplazada y una abstención. Solo se inician `S0`, `S2`, `S4`. Una prueba separada verifica que un resultado vacío limpia el visible. El hash de `S4` sigue correspondiendo a la captura tras mutar el origen y no se conserva BGR en las publicaciones. |
| R | A queda invalidada y se cancela su espera antes de que B se admita. El callback tardío se descarta; solo se publica `B0`. Si la recolección llega tarde al reset, no se abre B. |
| C | Se cancela el pendiente y se rechazan nuevas ofertas; confirmación en el límite lógico de 600 ms libera el activo sin publicar. Una confirmación ausente o tardía no habilita reemplazo ni convierte el fallo en éxito. El doble conserva el préstamo activo hasta la confirmación. |
| Presupuestos | Seis `bytearray` BGR reales de 230.400 B, incluido el origen; 1.382.400 B de payload reservado, como máximo dos copias propias en S/R/C. El pool rechaza una séptima reserva. Se conservan las 2.000 filas por sesión y se rechaza la oferta 4.097 de la ejecución: una fila, como máximo un inicio y una publicación por oferta admitida al registro. `trace_budget` declara exceso global o recorte de callbacks tardíos y pasos de cierre (512 de cada uno, con contadores exactos); un export mayor de 512 KiB se rechaza sin devolver JSON parcial. El adverso de 1.000 intervalos por componente comprueba el informe exacto, incluida la cola censurada, y ≤1 MiB de pico Python desde la construcción de `SessionTimeline` hasta su cierre. |

El registro `visible` conserva el instante de la primera invalidación y
la oferta que lo sustituyó, si la hubo; errores y ofertas posteriores
no extienden su vigencia. Un resultado nuevo inicia su propio registro,
uno vacío lo limpia y un reset confirmado retira el de la sesión anterior.

Los bytes BGR son capacidad de las asignaciones del pool, no RSS. No se repiten aquí la
decodificación VFR ni la puerta B, pues no cambian sus componentes.

## Evidencia pendiente para la siguiente fase

Santiago debe reproducir el candidato exacto en su entorno y contrastar los
oráculos. Tras esa revisión, acordar cómo conectar este conjunto de pruebas
a un candidato de laboratorio aislado y a su referencia síncrona. Aún faltan
los resultados medidos de contención y presentación, CPU/RSS por proceso,
recolección del sistema operativo y paridad de la ruta candidata. Un tick de
600 ms inyectado aquí no mide cancelación nativa ni ausencia de huérfanos en
un proceso real. Antes de plantear un productor, siguen pendientes los
parámetros operativos por fuente, historial largo y la compatibilidad de la
futura frontera (incluidos diagnóstico y retención).
