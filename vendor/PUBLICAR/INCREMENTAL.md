# Publicación incremental y traza

PUBLICAR — Víctor Estrada Díaz. Condiciones: https://estradad.es/licencia.php

El Markdown es la fuente. Cada salida correctamente generada queda asociada
a la huella de su fuente, sus opciones y su propio contenido. En la siguiente
ejecución, una salida vigente se conserva sin volver a convertirla ni escribirla.
Si falta un formato o su contenido cambió, se completa ese formato. Cambiar el
tamaño de página afecta al PDF, no obliga a rehacer DOCX u ODT.

El estado se guarda en `logs/publicar_estado/`. Un archivo existente sin estado
de origen verificable no se considera automáticamente vigente por su fecha.
La primera generación verificada establece ese estado; no debe importarse una
salida antigua como si procediera del Markdown actual. Un fallo no marca una
salida como terminada. Los certificados y evaluaciones de DEMUESTRA mantienen
sus propias comprobaciones; reutilizar un derivado no revalida una prueba.

Para los libros, el disparador es el Markdown principal. No se añade un segundo
control de cambios a cada capítulo o artículo. Una vez terminados el libro y sus artículos para el principal actual,
si sus bytes no cambian se omite toda la unidad: no se revisa cada salida ni
se reparan artículos por separado. Si el principal cambia, se regeneran todos
los formatos del libro y todos sus artículos, incluso los fragmentos iguales.
Una ejecución incompleta no cuenta como trabajo terminado. La información de capítulos y auxiliares debe incorporarse al principal
antes de publicar. El modo forzado sigue disponible explícitamente.

La consola presenta el estado y el enlace al Markdown:

- `✅`: trabajo generado o completado.
- `⏭️`: trabajo vigente, sin repetición.
- `❌`: error, con explicación y traza visibles.

El detalle de conversores, rutas derivadas, exploración y publicación queda en
`logs/publicacion.log`. En terminales compatibles el nombre es un enlace OSC 8;
en otras salidas se escribe un enlace Markdown con la ruta absoluta. Las
instrucciones interactivas de configuración se siguen mostrando cuando hacen
falta. No se sustituye el flujo de salida global de Python por otro objeto.
