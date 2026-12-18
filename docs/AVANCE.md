# Avance y lo que falta (diciembre 2026)

## Alcance actual: solo Telegram -> Fireload (Drive queda aparte)
El programa NO usa Drive. La fuente es el archivo que ya esta en Telegram (tu cuenta).
Flujo:
- `sync` (publicar): lista los archivos de Telegram, y por cada uno que aun no esta en Fireload:
  crea (si hace falta) la carpeta unlisted del anime en Fireload, lo baja de Telegram, lo sube a
  Fireload, comprueba tamano y estado activo, y lo apunta en `data/registry.json`.
  Tope por pasada: `MAX_UPLOADS_PER_RUN` (por defecto 2).
- `renew` (sustituir): cada dia recorre los archivos ya publicados. Sustituye un archivo cuando:
  tiene 50 dias desde la subida (`RENEW_AFTER_DAYS`), o Fireload dice que ya no esta activo
  (`file_status != active` o desaparece), o el enlace publico responde 404/410 u otro error.
  Para sustituirlo lo vuelve a bajar del mensaje de Telegram (mismo archivo), lo sube como nuevo
  a la misma carpeta, comprueba tamano/estado, actualiza el registro y borra el viejo.
  Tope: `MAX_RENEW_PER_RUN` (2); revisiones por pasada: `MAX_CHECKS_PER_RUN` (300).
  Si el mensaje ya no existe en Telegram, no se puede sustituir: queda el aviso FALLO en el registro.
- Si algo falla a medias no se repite lo ya hecho (el registro guarda el paso y la clave del mensaje).

### Trabajo conjunto con el bot de AySDO (aysdo-telegram)
El canal -1004381765218 es el mismo que usa el bot de AySDO como canal de almacenamiento.
Cuando en el bot se **reemplaza** un archivo (p. ej. WEBRip -> BD), el bot borra el mensaje viejo
del canal y sube otro con otro id de mensaje (Telegram no deja cambiar el video de un mensaje).
Por eso `sync` y `renew` empiezan emparejando el registro con el canal por anime + capitulo
(sacado del pie "Titulo · Cap N" o del nombre del archivo):
- Si un apunte publicado cuyo mensaje ya no existe tiene su mensaje nuevo en el canal, el apunte
  pasa al mensaje nuevo (misma carpeta y mismo enlace de carpeta). `renew` baja el archivo nuevo,
  lo sube a Fireload con el nombre nuevo, borra el viejo y conserva la ficha. No se duplica.
- Si un archivo se quita del canal (borrado desde el bot/panel) y no aparece sustituto, se espera
  **7 dias** antes de borrarlo de Fireload y se quita del registro; por pasada se borran como mucho
  20. Si hay duda (dos mensajes nuevos del mismo capitulo), no se toca nada.
- Solo se acepta **MKV de FHD**: el bot marca el pie con `#categoria` (`#mkv`, `#hdl`, `#fhd_mp4`...).
  Si en el canal lo cambian por MP4 o por otra categoria, Fireload no lo sube y no toca el bueno.
  Los mensajes viejos sin marca se siguen aceptando si son `.mkv`.
- Tambien se comprueba el tope de tamano y que lo bajado pese lo mismo que en Telegram, tambien
  en los reemplazos: una descarga cortada no borra el archivo bueno.
- Si el bot renombra una serie y actualiza los pies del canal, el apunte pasa al titulo nuevo y
  la carpeta de Fireload se reutiliza, para no partir la serie en dos.
- Si Telegram no devuelve archivos, no se toca el registro.

## Organizacion: canal AYSDO Almacen (solo lectura, decidido)
El programa NO escribe nada en Telegram: solo lee los .mkv y .mp4 del canal privado
"AYSDO Almacen" (id -1004381765218, canal de difusion, sin temas). Cada archivo se agrupa por
anime sacado del pie de foto (formato "Titulo · Cap N" o primera linea "Titulo") o, si no hay pie,
del nombre del archivo (formato "[AySDO]01-Titulo[BD 1080].mkv"). Si no se puede, va a "Sin clasificar".
No se reenvia, ni se mueve, ni se crea ningun tema: lo que este o se publique ahi es la fuente.
- Recomendado: `TELEGRAM_TARGET` = id de un grupo privado con temas, un tema por anime
  (el titulo del tema se usa como nombre de carpeta en Fireload). El programa lee los archivos de cada tema.
- Por defecto (`TELEGRAM_TARGET` vacio o `me`): Mensajes guardados. Para saber el anime, el archivo
  debe llevar pie de foto `Anime:: Nombre`; si no, va a la carpeta "Sin clasificar".

## Rarezas del API de Fireload comprobadas en vivo
- `folder/create` y `folder/edit` devuelven HTTP 500 con cuerpo vacio aunque la accion se aplica.
- No se pueden crear subcarpetas; las carpetas van planas.
- `folder/listing` de la raiz trae como mucho 50 carpetas (incluidas las de papelera). Al crear una
  carpeta se usa nombre temporal `000-...`, se busca su id y se renombra. El id queda en el registro.
- La URL de un archivo vivo responde 200; tras borrarlo `file/info` da `file_status=trash` y la URL 404.
- La URL de la carpeta es `https://api.fireload.com/folder/<hash>/<nombre>` (responde 200).
- El enlace de un archivo es `https://www.fireload.com/<short_url>/<nombre archivo>`.

## Lo que tiene que hacer crix0 (una vez)
1. Crear el repositorio privado en GitHub y subir esta carpeta.
2. En el repo: Settings > Secrets and variables > Actions:
   - secretos `FIRELOAD_KEY1`, `FIRELOAD_KEY2` (las del `.env`)
   - secretos `TELEGRAM_API_ID`, `TELEGRAM_API_HASH` (los de tu aplicacion de Telegram)
   - secreto `TELEGRAM_SESSION` = contenido del archivo `.tg_string_session` de esta carpeta
   - opcional: variable `TELEGRAM_TARGET` = id del grupo con temas
3. Probar con Run workflow: primero `simulado`; luego real con maximo 1.
4. Para probar la sustitucion: en Fireload borra un archivo ya publicado (o espera 50 dias); en la
   siguiente pasada debe aparecer como `SUSTITUIDO` con enlace nuevo y el viejo borrado.

## Pruebas pendientes
- Prueba real Telegram -> Fireload (medir tiempo y velocidad en Actions).
- Verificar que el enlace de carpeta se puede ver sin iniciar sesion.
- Prueba real de sustitucion por enlace borrado (forzando el error en Fireload).
- Confirmar la organizacion: grupo con temas o Mensajes guardados con pie "Anime:: Nombre".
- Decidir ritmo diario (ahora 2 subidas y 2 sustituciones por pasada).

## Pase encadenado (18 dic 2026)
Para vaciar la cola sin esperar dias, el workflow admite al lanzarlo a mano la casilla
`encadenar`: al acabar un pase, si aun quedan archivos pendientes en Telegram, lanza solo
otro pase `sync` con hasta 22 subidas (lo que cabe en las 5 horas y media del trabajo).
Cuando ya no queda nada, no lanza mas. Se uso con el repositorio en publico (minutos
gratis de GitHub) para subir los 145 capitulos de Eyeshield 21 y luego se paso a privado.
