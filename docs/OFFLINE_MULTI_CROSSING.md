# Cruces multibotella offline

Laboratorio que compone `OfflineMultiBottle` (#548) con una instancia de
`OfflineCrossing` por semilla explícita. Se consume un único lote por cuadro;
no se duplica detección, no se cargan medios y no se cambia el motor temporal
ni el tracker existente.

La geometría debe venir de una fuente externa autorizada e independiente de
la asociación: `GeometrySupport` vincula cuadro (sesión, índice, PTS), semilla,
índice de detección y caja exacta, cotas normalizadas y continuidad explícita.
El módulo comprueba el vínculo, **no certifica** la verdad de la geometría,
la identidad, la visibilidad o la cámara. Una caja neuronal no es evidencia
física. No hay evento sin geometría externa y coincidencia con el enlace.

Cada cuadro devuelve `MultiCrossingFrame`: asociación original y una decisión
por semilla, incluso perdida. Geometría ausente, contradictoria o discontinua
reinicia solo su ancla temporal. Pérdida de asociación es terminal para esa
semilla; no se reidentifica ni se une a otra. Un corte de escena/reloj se
propaga por el tracker. Un salto de lado sin observación intermedia de
contacto con el límite no emite candidato. Se conserva el intervalo observado
y los tres índices, no se interpola. El cierre nunca completa un evento.

El primer cuadro posterior a la inicialización puede anclar; la semilla
inicial no se transforma en observación geométrica. Entrada mal formada
(incluida propuesta externa duplicada o mal vinculada) cierra la composición
entera sin devolver una salida parcial. Las discrepancias legítimas entre
el enlace y una propuesta externa válida provocan abstención, no excepciones.
Hasta 64 máquinas temporales de espacio constante, más la asociación acotada.
No se conservan cuadros ni se integra con runtime, alertas, Studio o V4.
No hay prueba de calidad real ni cierre T03/T04/I02 con datos sintéticos.

```sh
python -m pytest -q tests/test_offline_multi_crossing.py
```
