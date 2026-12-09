# Auditoría directa de una copia de corpus de imágenes

Herramienta offline para recuperar la continuidad de #50 sin descomprimir
el paquete ni ejecutar sus scripts. Mantener el ZIP y su digest esperado
en almacenamiento privado persistente; no guardar datos, informes ni
huellas de colecciones privadas en el repositorio público.

```bash
python -m sanvic.audit_image_bundle --archive private/bundle.zip \
  --expected-sha256 DIGEST_ESPERADO --report private/bundle-audit.json
```

El digest esperado debe proceder de una copia o registro confiable
independiente. Calcularlo por primera vez sobre el mismo archivo solo
establece un punto de partida, no autentica su procedencia. No hay acceso
a red ni extracción. Se espera un archivo local estable durante la lectura.

Se verifica el ZIP completo contra el digest, límites de entradas y
tamaños declarados, manifiesto/índice de origen y preparado, bytes de
medios contra sus huellas, correspondencia de sesiones/grupos/particiones,
procedencia enlazada con inventarios de origen y ambos digests por imagen,
dimensiones declaradas y los dos flujos de referencia. Se distingue
preliminar de ausencia: el archivo de referencias sin revisar debe estar
vacío. La salida requiere nombre nuevo. Los demás miembros del ZIP no
se ejecutan ni interpretan ni se descomprimen para comprobar su contenido.

La herramienta aplica límites de 512 MiB de ZIP, 4096 miembros, 32 MiB
por miembro y 768 MiB declarados al expandir, hasta 1000 imágenes por
inventario. Usa un búfer de hash reutilizable de 1 MiB; no es un límite
de RSS del parser ZIP o del proceso. Coste lineal en bytes del ZIP y
medios descomprimidos, más inventarios y anotaciones recorridos; no
retiene los medios en memoria. No es un extractor seguro para archivos
hostiles ni un sandbox. No verifica píxeles/dimensiones decodificados,
derechos, revisión humana, independencia, representatividad o criterios
de #50; no ejecuta inferencia ni modifica el corpus.

Pruebas focales: 11 casos sintéticos (bytes, vínculos de procedencia,
tipos inválidos, duplicados, ausencia frente a negativo preliminar y
publicación exclusiva). El corpus 002 v4 se verificó localmente con el
módulo y lectores reconstruidos: 53 miembros, seis originales y seis
preparados, seis referencias preliminares y cero revisadas, enlaces
válidos. No se publica el ZIP, sus huellas o los informes. La ejecución
local no equivale al checkout y lock completos; CI separada. No
contabilizar un criterio nuevo del MVP por esta auditoría.
