# Asociación multibotella experimental offline

Módulo aislado `sanvic.offline_multi_bottle`, sin llamadas al detector ni cambio del seguimiento individual. Inicialización explícita con 1–64 propuestas de botella admitidas por el llamante, misma cámara, sesión y geometría. Cada actualización recibe una sola tupla de detecciones existente y el reloj nativo. Solo considera la clase 39/bottle; ignora otras clases y no conserva píxeles.

La cota de desplazamiento de las cuatro coordenadas de la caja define aristas geométricamente admisibles. Se construye el grafo bipartito completo antes de decidir: se acepta exclusivamente una arista de grado uno en ambos extremos, sin conflicto de duplicación (IoU >= umbral entre cajas actuales). Una arista ambigua nunca se elimina para forzar otra. La puntuación del detector no desempata. La pérdida de una pista es terminal, sin afectar a otras no competidoras. Las propuestas sin uso no inicializan nuevos objetos. Huecos, reloj empatado y escena inválida interrumpen todas las pistas. Un error de entrada o de sesión cierra el laboratorio.

Las aristas son hipótesis geométricas, no identidad, continuidad física, contacto ni reconocimiento de personas. Dos botellas indistinguibles que intercambien posición pueden seguir produciendo candidatos compatibles; no afirmar resolución de oclusiones o identidad. La cota de movimiento y el umbral IoU son parámetros explícitos, no perfiles operativos. No hay predicción ni recuperación en el perfil por defecto.

Límites: 1000 detecciones por lote, 128 botellas, 64 semillas y cuadrícula <= 16384 por lado; lados de caja de al menos un píxel para evitar áreas degeneradas numéricamente. O(D + B² + S·B) tiempo, O(S·B+B) espacio temporal; como máximo 8128 pares de duplicación y 8192 aristas. Sin almacenamiento acumulativo de fotogramas. Pruebas generadas de exclusividad, permutación, duplicados, pérdida aislada, huecos, límites y cierre. No acredita T03/T04/I02, no cambia MVP, TEST, V4, M2 ni YOLOX-S.

## Veto de movimiento opt-in

`motion_error_px` (por defecto `None`) admite un error máximo de
extrapolación de las cuatro coordenadas. Solo después de que existan dos
cajas aceptadas consecutivas (incluida la semilla explícita) se contrasta
el desplazamiento anterior escalado por la relación de intervalos PTS.
Si el intervalo actual es menor que la mitad o mayor que el doble del
anterior se abstiene con `motion_clock_uncertain`. Si el residuo máximo
supera la cota, se abstiene con `motion_inconsistent`. La comparación
usa aritmética racional sobre las coordenadas representadas y multiplica
por el intervalo anterior: un redondeo del cociente no convierte un exceso
en empate. La igualdad se admite; el primer enlace no tiene historia.

El veto se aplica **después** de construir el grafo completo y verificar
exclusividad y duplicación. Nunca quita aristas para desbloquear otra ni
permite salir de la cota de desplazamiento original. La pérdida sigue
siendo terminal. El coste añadido es O(S) en espacio persistente y
O(S) en tiempo por cuadro. No se calibra la cota ni se acredita identidad:
un cambio brusco real también puede ser rechazado; no usar como default
sin evaluación externa pareada. No se habilita en el motor temporal de
#550, ni en Studio o runtime.
