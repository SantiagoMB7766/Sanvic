# Preparación sintética del productor experimental de cruce

RES-S-048-DEMO-PREP-20261211 · R3 · propuesta de interfaz interna,
sin activación física ni cambio de ADR 0033/0034. Ver DEC-M-048-OPS r2
y [respuesta de Santiago](https://github.com/SantiagoMB7766/Sanvic/issues/48#issuecomment-7616479449).
Se publica en draft para cotejo de Miguel; no es una autorización
de integración ni un productor de vídeo funcional.

El núcleo reutiliza OfflineCrossing y solo admite reloj synthetic/generated.
No abre archivos, no recibe imágenes, no infiere objetos, no establece
identidad física ni ejecuta HTTP. Los datos geométricos de entrada son
vectores generados de laboratorio, no referencias humanas convertidas
en predicciones. La integración física y el puente quedan pendientes
de acuerdo de parámetros, fuente, implementación y cotejo R3.

evaluate_synthetic_demo recibe una agenda sintética completa de 1–256
observaciones, origen cero, índices y tiempos ordenados, margen,
hueco máximo, ventana de cruce y motivo de cierre explícitos. Conserva
la traza de decisiones, incluidos candidatos que no son elegibles
para proyección. Solo expone DemoResult.event si la sesión ha terminado
limpia, se ha consumido exactamente la cantidad declarada y existe
exactamente un candidato sin interrupción ni abstención. La cobertura
se limita a intervalos entre muestras consecutivas de geometría
positivamente confiable, sin afirmar cobertura de captura o inferencia
ni inventar la duración de la cola. Esta puerta global más conservadora
es una propuesta para la primera demo, pendiente de conformidad de Miguel.

A: lado, contacto positivo, lado opuesto; B: permanencia a un lado;
C: falta de contacto, oclusión, hueco, empate, salto de índices,
reinicio, error o cierre no limpio. D corresponde al puente/API de
Miguel; no se ejecuta en este módulo. La salida event no es un fixture
v1, ni una alerta ni un evento físico certificado. No proyectar
ningún candidato de trace directamente: solo usar el campo event
si existe y una vez acordado el puente.

Pruebas locales: 129/129 focales (nuevas y regresiones existentes
offline_crossing y temporal), compileall. Dependencias de código
cotejadas contra main: temporal blob 748fbfcb454c5324f142d31f162c674695fe3bab,
offline_crossing c07cb4412d868d6faecf8da42213dc86e01a9d00; entorno
CPython 3.13.5 Linux, fuentes recuperadas del ZIP R3 anterior.
No suite completa, lock ni CI vigente todavía. No se mide precisión,
RSS, latencia o eficacia de vídeo. Sin cambios en runtime, contratos,
criterios ni dependencias. T02–T04, I01/I02 pendientes.
