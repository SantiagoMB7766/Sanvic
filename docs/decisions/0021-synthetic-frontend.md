# 0021 · Consola de revisión sintética local

**Alcance aprobado:** [#55](https://github.com/SantiagoMB7766/Sanvic/issues/55#issuecomment-7490655199). La consola consume la [API de #54](../BACKEND.md) mediante un proxy de Vite ligado a loopback. Los tipos se regeneran desde FastAPI y CI rechaza divergencias. Los roles del backend siguen siendo la autoridad; la elección de área guía la navegación y el token solo existe en memoria.

El servidor conserva el control de concurrencia. Tras errores ambiguos se consulta el estado y nunca se repite automáticamente una decisión. El refresco de listas se acota a la primera página visible, fuera del detalle. El [manual de la consola](../FRONTEND.md) explica cómo reproducir la demostración, sus comprobaciones y el alcance de las pantallas.
