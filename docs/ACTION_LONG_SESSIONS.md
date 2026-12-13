# Sesiones largas, transporte privado y exposición original

Estado 13/12/2026, #280. Candidatura R3 de transporte y auditoría offline;
sin integración, nueva autorización de datos ni cambio de #288/#290.
Las tres sesiones existentes están autorizadas para uso interno. La descarga
directa supera el límite del conector de 256 MiB; el navegador alternativo
carece de sesión autenticada. No se requieren nuevas grabaciones.

## Transporte reversible, sin recodificación

`tools.private_transfer` usa exclusivamente la biblioteca estándar de Python.
No contacta con Drive ni cambia permisos. El emisor necesita acceso local
autorizado a los originales. Divide sus bytes en partes de hasta 128 MiB,
con un manifiesto privado de orden, tamaños y SHA-256 por parte y original.
No son clips reproducibles ni selecciones temporales. Copiar exactamente
esas partes y el manifiesto por el canal privado ya autorizado permite
descargarlas individualmente bajo el límite del conector. No unirlas en
un ZIP mayor de 256 MiB para transferirlas.

Desde el checkout de esta candidatura, en PowerShell, con rutas privadas
locales nuevas fuera de Git y un solo escritor:

```powershell
$SOURCE = 'C:\ruta-privada\original.mov'
$PACKAGE = 'C:\ruta-privada\envio1'
py -3.12 -m tools.private_transfer split "$SOURCE" "$PACKAGE"
$EXPECTED = (Get-FileHash -Algorithm SHA256 -LiteralPath "$SOURCE").Hash.ToLowerInvariant()
```

Emisor: cotejar `$EXPECTED` con la huella de la fuente autenticada y
conservarla en el registro privado independiente antes de enviar el paquete.
El SHA-256 de los tres originales se ha recuperado de metadatos de Drive;
no se publica aquí. Transferir el paquete manteniendo los nombres exactos.
Usar una carpeta distinta por original; no mezclar partes. El manifiesto
no contiene el nombre del archivo original, pero sí huellas privadas.

Receptor: recuperar la huella esperada por ese canal independiente, **no**
copiarla del propio manifiesto recibido. Después:

```powershell
py -3.12 -m tools.private_transfer join 'C:\ruta-privada\recibido1' 'C:\ruta-privada\original-recuperado.mov' --expected-sha256 "$EXPECTED"
```

POSIX usa `python3.12` con los mismos argumentos. El original y las partes
se conservan. Se lee con búfer de 1 MiB, se validan inventario, orden, cotas,
tamaños, cada digest y el digest completo antes de publicar la recomposición.
Se rechazan archivos extra o faltantes, enlaces directos, destino ocupado,
fuentes vacías y manifiestos de más de 2 MiB. Máximo 4.096 partes. La
publicación del archivo usa un enlace duro exclusivo: el sistema de archivos
debe soportarlo. Ante fallo manejado se limpia el temporal; tras caída del
proceso puede quedar `.incomplete-transfer-*`, nunca una recomposición verificada.

Las carpetas padre deben ser locales, privadas y de confianza; el programa
no proporciona un sandbox, cifrado, autenticación ni bloqueo entre procesos.
En POSIX el temporal es 0700 y la recomposición 0600; en Windows revisar
los permisos heredados. No ejecutar dos escritores sobre el mismo destino
de fragmentación. Espacio adicional: aproximadamente un original por paquete
y otro durante recomposición. No borrar originales ni duplicar paquetes
ya comprobados. No hay ahorro de almacenamiento acreditado por fragmentar.

Prueba efectuada: archivo **generado** de más de 256 MiB, tres partes bajo
128 MiB, recomposición exacta con huella calculada independientemente al
crear la fuente. También corrupción, truncado, extras/faltantes, inventario,
interrupción y destino ocupado. Esto prueba el transporte local; todavía
no se han transferido los bytes de las tres sesiones reales por esta vía.

## Auditor independiente de segmentos

`sanvic.offline_action_segments.audit_action_segments` recibe objetos Python;
no modifica ni reemplaza los formatos de #288/#290. `OriginalTimeline`
contiene el digest del original, sesión, grupo, partición, **todos** sus PTS
exactos, duración y exposición revisada independientemente. `SegmentMap`
aporta clip, digest de derivado, identidad de origen, primer índice y los
PTS originales/locales. La exposición TEST queda solo con el evaluador;
no exportar este objeto al productor.

Comprueba segmentos contiguos respecto a la agenda completa, igualdad
exacta de PTS y deltas relativos, índices sin solapamiento, clips/derivados
únicos y pertenencia constante a sesión, grupo y partición. Rechaza grupos
o sesiones compartidos entre particiones y un derivado que suplante otro
original. No descubre parentescos no declarados, ni autentica consentimiento,
decodificación, identidad física o continuidad. El llamador contrasta esas
propiedades con el expediente y los bytes reales antes de usarlo.

Conserva por original, incluso si no se selecciona ningún segmento:

| Campo | Qué cuenta |
|---|---|
| `reviewed_ns` | Toda exposición revisada del original, fijada sin predicciones. |
| `within_segment_ns` | Intersección revisada entre primer y último PTS de cada segmento. No equivale a cobertura observada por el modelo. |
| `boundary_ns` | Intersección revisada de las celdas entre segmentos de índices adyacentes. Requiere resolver continuidad y estado causal por separado. |
| `unrepresented_ns` | Resto revisado: huecos de selección, prefijo o cola sin cuadro de cierre. |
| `standalone_unobserved_ns` | `boundary_ns + unrepresented_ns`; tiempo que queda fuera de las ventanas internas al tratar segmentos por separado. |

Invariante exacta: `reviewed_ns = within_segment_ns + boundary_ns + unrepresented_ns`.
EOF y duración no aportan un cuadro de cierre. El auditor no recorta acciones
de referencia a las selecciones ni convierte divisiones de archivo en cortes
físicos. Evaluar las referencias completas del original conserva FN y
denominadores; una acción que cruza una costura no debe desaparecer.

25 pruebas focales, 6.464 combinaciones contra oráculo discreto de conjuntos,
tiempos irregulares y mayores de 2^53. Linux x86_64/Python 3.12.16: agenda
generada de 100.000 cuadros, 391 segmentos de hasta 256 cuadros, 7 repeticiones
del auditor después de preparar las entradas: mediana pared 7,675 ms
(6,969–11,059), CPU 7,677 ms, RSS máximo **del proceso completo** 23.371.776 B.
Conserva 3.333,3 s revisados, incluidos 13 s de costuras; cero tiempo sin
representar en ese ejemplo. Sin inferencia, imágenes ni medida de energía.
O(F + S log S + R) en tiempo y O(S) auxiliar, sin máscaras por fotograma.
No se ha medido una mejora frente a un sistema previo equivalente.

## Revisión compartida necesaria

DEC-S-LONG-SESSION r1 se propuso a Miguel en
[#280](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7679879149).
Santiago aporta auditor y transporte; Miguel conserva importador, anotador
y entrenamiento. Sin aceptación bilateral e implementación cotejada no se
activa la admisión nueva. #290 6794f0c aún limita 256 cuadros por clip,
inicio de derivación ≤4.096 y una selección por original. Para superarlo:

1. Fijar agenda completa y plan de selección antes de predicciones TEST.
   No remuestrear, interpolar PTS ni seleccionar por acciones predichas.
2. Admitir parentesco repetido solo dentro de la misma sesión/grupo/partición,
   con ventanas no solapadas y mapas 1:1 autenticados al original.
3. Conservar exposición y referencias completas, incluidas costuras, desconocidos,
   calentamiento, omisiones y acciones que crucen segmentos. Mantener el estado
   causal por original solo donde el lector y el expediente respalden la
   continuidad; de otro modo, abstenerse y declarar la pérdida, sin borrar tiempo.
4. Santiago sella referencias TEST de manera independiente antes de abrir scores;
   Miguel ajusta solo TRAIN/DEV y sella cabeza/perfil/predicciones antes del cruce.

## Comparación y material histórico

Con las mismas entradas y referencias, usar el evaluador existente para
precisión, recall, F1, FN/omisiones, FP y desconocidos, cobertura, retardos,
FP por hora negativa revisada y exposición fija. Medir pared, CPU y RSS
del ensayo neuronal por separado del replay, con host, configuración y
repeticiones. Comparar geometría/alternativas ligeras solo si aportan el
mismo observable con referencia compatible. Una trayectoria 2D o un error
de ancla no es una predicción de levantar/depositar.

En esta sesión se inspeccionaron dos expedientes históricos de desarrollo
ya recuperables. Describen anclas, trazas y estado temporal de un grupo
exploratorio; no aportan referencias exhaustivas ciegas de las nuevas acciones
ni cotas físicas externas. Reutilizables para diagnóstico y regresión con su
autorización documentada. No reclasificarlos como test independiente ni
entrenar con un test anterior reservado. El inventario visible de la carpeta
de originales devuelve seis vídeos históricos y una demo además de las tres
sesiones nuevas; no acredita localizar los doce históricos completos. Falta
reconciliar el inventario por procedencia sin generar copias innecesarias.

Resultados reales de calidad neuronal todavía no disponibles: no se ha
entrenado nuestra copia, abierto TEST, generado predicciones ni ejecutado
nueva escena. Progreso oficial intacto: 8/25, 32 %, no preparación comercial.
