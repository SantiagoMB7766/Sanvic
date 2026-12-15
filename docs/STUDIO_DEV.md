# Ensayo de replay histórico DEV · PROP-M-STUDIO-DEV r1

[Diseño](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7749304481)
y [alcance acordado](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7750026212).
Solo laboratorio R3, con el entorno de desarrollo y backend de `SECURITY.md`:

```sh
python -m pytest -q tests/test_studio_dev.py
```

El ensayo reutiliza `deliver`, el autenticador, los eventos y el repositorio
SQLite. El productor recibe puntuaciones fabricadas. Los «cuadros» son bytes
de prueba deterministas, no vídeo. Cada petición de evidencia solicita un
solo PTS absoluto, incluido el de cierre si está en la agenda. No hay
inferencias, evaluación, conexiones HTTP ni cambios en el lanzador.

- Un único cierre con inicio, confirmación, última observación y fin en la
  agenda estrictamente creciente. Los intervalos de cobertura son semiabiertos
  y deben cubrir el cierre sin huecos. El sello de `Replay` vincula el evento
  completo, incluido modelo y perfil, el mapa, el ledger, los PTS y las
  huellas de evidencia. No sustituye a los sellos originales ni los autentica.
- La autoridad de prueba resuelve principal, clip y contexto en cada acceso.
  Se requieren permisos explícitos de vídeo y exposición a predicción; para
  escribir se exige también persistencia. El alta requiere además la credencial
  de ingesta. Antes de entregar bytes o llamar al repositorio se comprueban
  de nuevo credenciales, alcance y vencimiento. Se rechazan cruces de alerta,
  discrepancias de bytes y cambios de permiso durante la lectura.
- Prueba A/B: reentregar A después del reinicio conserva la misma alerta y
  una sola revisión. Al retirar A se deniega el acceso, se conserva su
  historial bajo la política existente y B sigue disponible. El sumidero de
  prueba solo recibe ID de alerta y resultado del acceso, sin contenido.

## Condiciones pendientes

El laboratorio no implementa custodia, visor, transporte ni una barrera
atómica entre autoridad externa y transacción SQLite. Antes de conectar una
fuente se debe cotejar esa frontera (incluida una retirada concurrente),
resolver cada rango en servidor, cortar la transmisión y comprobar acceso
local, ausencia de caché y auditoría. No usar la API ordinaria como atajo
para autorizar una revisión histórica.

Para el primer replay se necesitan un registro vigente del par exacto con
revisor y los tres alcances, procedencia autenticada de artefactos, cierre
inequívoco, mapa y cobertura, y cotejo independiente de la implementación.
Conservar el indicador de replay histórico, perfil y sellos originales.
La autorización de Comparison de [#330](https://github.com/SantiagoMB7766/Sanvic/pull/330)
es independiente. No abrir TEST ni ampliar la lista de fixtures generadas.
