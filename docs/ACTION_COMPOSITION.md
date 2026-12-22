# Prueba de composición de acciones observables

Extensión de la [demo r1](ACTION_DEMO.md) y sus pruebas de persistencia.
La prueba `tests/test_action_composition.py` conecta el productor,
la entrega existente, la API ASGI y SQLite, y reconstruye las predicciones
desde las alertas persistidas para evaluarlas con los diagnósticos
[emparejado](OFFLINE_ACTION_COMPARISON.md) y [de soporte](OFFLINE_ACTION_SUPPORT.md).

Fixture inventado, dos clases, perfil sintético existente, PTS a partir de
2^53+1 ns y pasos de 100 ms. Se declaran las referencias y la cobertura
independientemente de las alertas. Dos acciones cerradas por fondo se
entregan; una tercera, confirmada pero interrumpida por corte, no se envía.
El corte de evaluación se declara en el extremo exclusivo de esa tercera
referencia, sin partirla. El postulado de cobertura es propio del fixture.

Criterios del ensayo (no son nuevas condiciones de aceptación del MVP):

| Comprobación | Esperado |
| --- | --- |
| Primera ingesta, dos eventos | HTTP 201 ambos |
| Reapertura de la misma base y reenvío | HTTP 200 ambos, IDs y revisiones 1 conservados |
| Auditoría | Dos decisiones de revisión, sin duplicados |
| Evaluación de eventos | TP=2, FP=0, FN=1, unknown=0 |
| Transiciones con máximo 100 ms | TP=1, FN=1 |
| Cobertura revisada / observada | 900 / 700 ms |
| Exposición negativa revisada / observada | 300 / 200 ms |
| Soporte de referencias | Dos completas acertadas, una parcial omitida |
| Comparación contra emisiones vacías | Dos aciertos solo candidato, una omisión común |

Ejecutar desde el entorno de pruebas con backend instalado:

```sh
python -m pytest -q tests/test_action_composition.py
```

No se abre cámara, pesos, medios o referencias reales; no se añade una API,
se modifica persistencia, se arranca un servidor externo ni se cambia el
contrato. El cliente ASGI prueba la composición y reapertura de la aplicación,
no una pérdida de conexión real ni la interfaz de navegador. La prueba
no mide inferencia ni valida calidad semántica. Es preparación de I02, no
su acreditación. TEST, V4 y M2 permanecen bajo las restricciones existentes.
