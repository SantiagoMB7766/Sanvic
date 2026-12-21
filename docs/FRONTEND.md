# Consola local de Sanvic

La consola permite consultar y revisar alertas sintéticas del [servicio local](BACKEND.md).
El perfil elegido determina las vistas disponibles. El servidor comprueba el permiso de cada operación.

## Revisar una alerta

1. En **Panel de control**, comprueba el estado del servicio y la actividad de la primera página. Los contadores y la barra de revisión corresponden a un máximo de 25 alertas. La lista muestra hasta cinco de ellas.
2. Pulsa **Ver pendientes** para filtrar la cola en el servidor o **Ir a la cola** para consultar todos los estados. En **Alertas sintéticas** puedes cambiar el filtro en cualquier momento.
3. Abre **Ver detalle** y comprueba la fuente, el intervalo relativo en nanosegundos y la incertidumbre declarada.
4. Si tienes permiso de revisión, selecciona una decisión y un motivo. Pulsa **Preparar decisión**, comprueba el resumen y confirma con **Enviar decisión**.
5. **Volver a la cola** conserva el filtro y vuelve a consultar la primera página. Una alerta resuelta deja de aparecer entre las pendientes. El perfil de auditoría permite consultar quién registró cada decisión.

En pantallas estrechas cada fila muestra los campos en vertical para que el detalle quede accesible sin desplazamiento lateral. El filtro se conserva en memoria durante la sesión. Al cerrar sesión se restablece.

[Captura real del panel](screenshots/sanvic-frontend/dashboard.png) · [Captura real de la revisión móvil](screenshots/sanvic-frontend/revision-movil.png). Ambas se obtuvieron con Chromium y un backend temporal con eventos sintéticos.

## Demostración en un Mac

Para una instalación aislada con arranque, parada y diagnóstico unificados en macOS o Linux, usa el [gestor de operación local](LOCAL_OPS.md). El procedimiento manual de abajo también está disponible.

Usa Python 3.12 y Node.js LTS **26.14.0** (p. ej. `cd frontend && nvm install && nvm use` si ya tienes nvm). Desde la raíz del repositorio:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes --only-binary=:all: -r requirements-dev.lock
.venv/bin/python -m pip install --no-build-isolation --no-deps -e '.[test,quality,backend]'
npm --prefix frontend ci
```

En la **terminal 1**, provisiona los tokens una vez en una carpeta privada que no se versiona:

```bash
umask 077
mkdir -p data/frontend-demo
.venv/bin/python -m sanvic.backend provision --credentials data/frontend-demo/credentials.json \
  --identity simulador:ingest --identity consulta:reader \
  --identity revisor:reviewer --identity auditor:admin
.venv/bin/python -m sanvic.backend serve --db data/frontend-demo/demo.db \
  --credentials data/frontend-demo/credentials.json
```

El primer comando de provisión imprime los tokens una sola vez. Úsalos directamente; el fichero contiene verificadores y `provision` no lo sobrescribe. Si caducaron, usa otro fichero privado de credenciales y arranca con ese fichero; puedes conservar `demo.db`.

En la **terminal 2**, arranca Vite desde la raíz:

```bash
npm --prefix frontend run dev
```

Abre **http://127.0.0.1:5173**. En una terminal libre, genera observaciones de prueba copiando el token `simulador` cuando se solicite sin eco:

```bash
.venv/bin/python frontend/scripts/seed.py --count 8
```

1. En **Revisión**, pega el token `revisor`. Abre la cola y un detalle, elige decisión y motivo, pulsa **Preparar decisión** y confirma con **Enviar decisión**.
2. Sal de la sesión y entra en **Auditoría** con el token `auditor`. Verifica el actor y el motivo. El token `consulta` habilita el área **Solo consulta**.
3. Pulsa **Ctrl-C** en la terminal del backend y vuelve a ejecutar `serve` con la misma base y fichero de credenciales. Refresca la cola o la auditoría: la decisión sigue ahí mientras no caduque la retención del backend.
4. Para detener la demostración, pulsa **Ctrl-C** en ambas terminales. Vite y Uvicorn se ejecutan como procesos explícitos, sin lanzadores persistentes.

## Arquitectura y comprobaciones

React y TypeScript separan sesión, transporte, panel, cola, detalle/revisión, auditoría y configuración visual. Vite sirve un origen loopback y reenvía `/api/v1` a Uvicorn loopback sin habilitar CORS. Tailwind y CSS definen una interfaz oscura, adaptable y navegable con teclado; Lucide aporta iconos acompañados de etiquetas. Las dependencias directas y transitivas están fijadas en `frontend/package-lock.json`. React, Vite, Tailwind y Vitest usan MIT; TypeScript y Playwright, Apache-2.0; Lucide, ISC.

El navegador usa los tipos generados desde el OpenAPI real. El token vive en memoria hasta cerrar sesión, recargar o recibir un `401`. Solo la densidad visual se persiste. El área elegida explica el flujo; los permisos se verifican en el backend. La cola actualiza su primera página cada diez segundos solo con la pestaña visible; no se consulta la lista mientras se revisa. El detalle exige el ID solicitado y una confirmación de revisión debe corresponder al ID, revisión siguiente, decisión y motivo enviados. Frente a un conflicto o una respuesta incierta, se recupera el detalle antes de permitir otro envío. Los cursores y los tiempos exactos siguen como cadenas. Una alerta borrada devuelve a la cola.

```bash
cd frontend
npm run contract -- --check  # usa ../.venv, también admite SANVIC_PYTHON absoluto
npm run lint
npm run test
npm run build
npx playwright install chromium
npm run test:e2e
```

Vitest cubre el transporte, la sesión y las reglas de refresco. Playwright levanta el frontend y usa un backend real por prueba, con SQLite y credenciales temporales; comprueba además teclado, ancho móvil, conflictos, borrado y persistencia. Los informes y las capturas no incluyen tokens. Para regenerar los tipos tras un cambio aprobado de contrato, ejecuta `npm run contract` y revisa el diff. Para regenerar las capturas, ejecuta Playwright con `SANVIC_SCREENSHOTS` apuntando a la ruta absoluta de `docs/screenshots/sanvic-frontend`.

El prototipo ofrece una consola local para observaciones sintéticas. La configuración operativa sigue en la CLI. No se conecta a eventos reales ni sustituye un diseño de sesiones, TLS o autorización para despliegue.
