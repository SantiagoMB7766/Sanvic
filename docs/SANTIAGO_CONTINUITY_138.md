# Continuidad Santiago — 8 de diciembre, #138

**Archivo histórico.** Conserva los relevos originales de #138/#140 y sus
pruebas. No usar como instrucciones vigentes: consultar [SANTIAGO.md](SANTIAGO.md)
y las memorias vivas de coordinación. Los estados de PR de abajo corresponden
al corte indicado, no al remoto actual.

Base comprobada 6692bfd6bceabbc6dd00f851fdfc615afab438d2; #134 y #136 integradas. PR #137
(6f111e1b8eee22501ee76cf3d041f820490e7cad) verde en CI 48097499368 y
48097499454, sin merge. Reserva el cambio de SANTIAGO.md y el registro
JSON; no sobrescribirlos en esta rama paralela. La #133 de Miguel sigue
pendiente de D1–D6; no consta respuesta nueva en el buzón #135.
Miguel abrió #139 con protocolo READMEAI.md, sin modificarlo aquí.

Nueva petición de Santiago: contorno de webcam y convergencia temporal a
nanosegundos. La preferencia de unidad se ha trasladado a #48 (comentario
7522476822); origen, redondeo, empates, calidad y migración requieren
decisión conjunta. No se cambian clocks ni interfaces compartidas.
Se prepara un modo visual local opt-in descrito en PREVIEW.md y
EXPERIMENTO_024.md; no hay máscara neuronal ni nuevo modelo, datos o
contratos. La CLI original y los exports se mantienen; no se ha probado
el equipo Windows del usuario.

Plan santiago-mvp-v1: 25 criterios de 4 puntos. Integrado anterior 28%,
actual 28%, F01–F05 y C01–C02; 0 preparados, 72 pendientes. Ningún
criterio nuevo: el contorno sintético no valida modelos, eventos ni
hardware representativo. El corpus permanece bloqueado por el TAR
externo, referencias independientes y particiones reservadas (#50).
Próximos pasos: acuerdo D2 en #48, validación de #137 y #138, recuperar
expediente real, anotar y ampliar grupos; no iniciar #51/#52 prematuramente.

## Nueva revisión de #140

Main comprobado `6c73ff9266a7c64eb8e83bae67b9db7abc638bc9`: #133 integrada con acuerdo limitado
al fixture sintético; #141 de Miguel implementa el adaptador y #139 propone
renombre del protocolo. No se altera su trabajo. El reloj real sigue
pendiente de acuerdo en #48, no hay autorización para cambiarlo.

CI anterior de #140 (1229fc1) aprobada: 48099996508/48099996589.
Se corrige alternancia caja/contorno entre inferencias: caché de geometría
de hasta cuatro polígonos, nunca pixels, invalidación de PreviewCache y
distinción explícita de contorno histórico. 9 pruebas locales sobre el
módulo preview transcrito y cotejado por blob, dependencias Detection y
_finite_number aisladas; no checkout, lock ni webcam Windows. Ensayo de
dibujo retenido 025, CPU mediana 130,975→150,670 µs; +15,0% con rangos
solapados. No ahorro frente a cajas ni medición de memoria nativa.
#137 permanece verde y reserva el JSON; continuidad aquí sin nuevos puntos:
28%→28%, 7/25, 0 preparados, 72 pendientes. Nueva CI exacta requerida.
