# Reglas para desarrolladores y agentes de IA

1. Leer README, roadmap y issue asignada. Sincronizar main y comprobar cambios recientes antes de editar.
2. Trabajar en ramas feat/, fix/, perf/, docs/ o test/. Abrir PR; no aprobar ni fusionar cambios propios.
3. Reutilizar funciones existentes, separar responsabilidades, evitar abstracciones prematuras y duplicaciones. Tipar interfaces públicas, documentar contratos y explicar el porqué de decisiones no evidentes.
4. Ejecutar python -m pytest -q y python -m sanvic.cli --seconds 12. Añadir pruebas de errores y límites. No afirmar pruebas no ejecutadas.
5. Medir optimizaciones comparando la misma entrada y hardware. Registrar configuración, versiones, repeticiones e incertidumbre. No confundir memoria de payload con RSS ni tiempo de CPU con energía.
6. Actualizar README, CHANGELOG y documentación técnica. Registrar decisiones relevantes en docs/decisions/. Cada PR incluye cambios, pruebas, limitaciones y riesgos.
7. Procesamiento local por defecto, recursos acotados, sin descargas o conexiones implícitas. No subir secretos, grabaciones reales, datos personales ni pesos privados.
8. No implementar identificación biométrica, seguimiento generalizado de personas entre cámaras, riesgo individual por rasgos personales ni sanciones automáticas. Distinguir observación e hipótesis; admitir incertidumbre y revisión humana.
9. No introducir dependencias sin justificar mantenimiento, coste y licencia. No desactivar controles para hacer pasar pruebas.
10. Definición de terminado: código revisable, pruebas pertinentes, documentación al día, sin regresiones conocidas y sin información sensible. Declarar lo no validado.
