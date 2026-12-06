# 0008 — Ensayo de cadencia con referencias desde el dibujo

Fecha: 2026-12-06. Estado: implementado.

El comparador de informes necesita un ensayo que conserve los frames omitidos y permita observar el coste de inferir más a menudo. Se añaden cuatro variantes deterministas de una misma señal STOP dibujada: fondo vacío, aparición breve, desplazamiento horizontal y señal estática. Se conservan 50 frames por variante a 25 FPS, con anotaciones de todos ellos.

La referencia se deriva de los vértices del octágono y la anchura del contorno, trasladados igual que el dibujo. No procede de cajas, scores ni salidas del detector. El poste queda fuera de la caja de la cara de la señal. Pruebas independientes comparan sus límites con los píxeles rojos/blancos renderizados. La aparición breve ocupa cinco frames, de 0.72 s inclusive a 0.92 s exclusive.

El módulo `cadence_experiment` reutiliza la CLI, exportadores, lectores, evaluador y comparador. Compara los presupuestos neuronales 1 y 5 FPS con idéntico motor/adaptación JPEG y umbrales, tres repeticiones por defecto y orden alternado. Cada escena usa un proceso nuevo y un modelo local aprobado explícito; no se descargan pesos ni se cambian valores por defecto. Los exports se concatenan después de validar sus cierres, suelo de score, sesión e índices. Las anotaciones sin inferencia siguen contando como omisiones/FN cuando contienen objetos.

Los tiempos del motor excluyen carga del modelo/arranque y conservan la escritura del export; el tiempo de proceso medido por el padre incluye esos costes. Se guardan versiones, parámetros, hashes del código/modelo/entradas, resultados por repetición y medianas/rangos descriptivos de coste. Se comprueba que las versiones/configuración y el código no cambien durante el ensayo. No se asume exclusión de otras cargas del sistema.

Cada ejecución exige un directorio nuevo. Los archivos completos se publican de forma exclusiva con la infraestructura existente; los diagnósticos de un ensayo fallido permanecen en ese directorio, pero nunca se publica `experiment.json` como si se hubiera completado. No se garantiza limpieza tras interrupción abrupta ni una transacción de todos los archivos.

Las variantes están correlacionadas y comparten un dibujo. Repetirlas no crea sesiones independientes ni mide precisión en cámaras/comercios. No se estiman intervalos/p-valores, no se presenta el score como probabilidad y no se cambia automáticamente la política de inferencia. CPU y pared no miden energía; no se mide RSS de la red. Los resultados y condiciones observados se registran en EXPERIMENTO_003.md.

El siguiente trabajo se decidirá a partir de las omisiones observadas, conservando el ensayo como regresión reproducible y ampliando la diversidad de escenas antes de cambiar la cadencia o adoptar modelos menores.
