# anime-fireload — idea y decisiones

## Objetivo
Compartir el anime que crix0 tiene en su Google Drive (unos 878 GB, 2132 archivos, MKV de 500 MB a 2 GB)
sin compartir desde su Drive personal y sin tener el PC encendido.

## Decisiones cerradas
- Destino: Fireload. Gratis, almacenamiento ilimitado, 2 GiB por archivo, conserva los archivos 55 días
  desde la última descarga (se renueva solo si alguien lo baja).
- El límite de descargas de Google Drive da igual (decisión de crix0).
- Sin PC encendido: la automatización corre en GitHub Actions.
- Repositorio privado (33 h/mes gratis) porque la subida es poco a poco, no de golpe.
  Si se queda corto, pasar el repo a público (minutos sin tope).
- La tarea diaria: compara Drive con Fireload, sube un tope por pasada (ritmo configurable) y apunta
  en un registro dentro del repo lo subido (el commit mantiene viva la tarea, que GitHub apaga tras
  60 días sin actividad del repositorio).
- Token de Drive de solo lectura en secretos de GitHub; claves de API de Fireload también en secretos.

### Renovación (decidido el 2026-12-15): Telegram como almacén intermedio
- crix0 quiere renovar sin pagar y sin usar Drive: "descargue y lo vuelva a subir".
- Descartado Fireload Pro (10 $/mes), la copia interna de Fireload (`/file/copy` no funciona) y la
  descarga gratis automatizada (espera de 16 s + reCAPTCHA invisible; no se intenta saltar).
- Almacén intermedio elegido: **Telegram** (gratis, cuenta propia C0LLA6, API oficial con Telethon,
  sin captchas). Los animes se guardan en Telegram; el programa baja de Telegram, sube el archivo
  como nuevo a Fireload (mismo nombre, misma carpeta), borra el viejo y actualiza el registro.
- Telegram: preferible un **grupo privado con temas (foros), un tema por anime**, o Mensajes guardados
  si se prefiere lo más simple. El programa **descubre los temas y archivos solo** (no hay que pasar
  ids a mano); solo se configura el id/enlace del grupo una vez.
- Enlaces: se comparte el enlace de la carpeta de Fireload. Al sustituir un capítulo con el mismo
  nombre en la misma carpeta, el enlace de la carpeta no cambia; el enlace directo de cada archivo sí.
- Cómo se sabe qué está caducado: la API de Fireload **no da fecha de caducidad ni nº de descargas**
  (solo nombre, tamaño, hash, shortUrl, fileId y fecha de subida). Por eso:
  1. Si un capítulo del registro ya no aparece en el listado de la carpeta → caducado o borrado → se
     vuelve a subir desde Telegram y se apunta el nuevo fileId.
  2. Aunque siga apareciendo, si se subió hace más de ~50 días se sustituye igualmente (porque una
     descarga reinicia el contador de 55 días y eso no se ve por la API).
- Registro (archivo dentro del repo), por capítulo: nombre de archivo, carpeta de Fireload, fileId,
  shortUrl, fecha de subida y localización en Telegram (grupo, tema, nº de mensaje). El nombre del
  archivo es la clave natural; no hace falta inventar ids.

## Datos de la cuenta (comprobados con la API)
- Cuenta Fireload: colla06 (account_id 15403), plan gratuito. El 2026-12-15 crix0 borró las 20
  carpetas antiguas; la cuenta está vacía.
- Límite por archivo: 2 GiB (2147483648 bytes). Descargas remotas: 50 por llamada.
- Días de conservación sin descargas: 55 (no 60).
- Claves API: el par hay que guardarlo con el botón "Store Keys" de Ajustes → API; si no, la API
  responde "Could not authenticate user". Van en `.env` local (ignorado por git) y en secretos de GitHub.
- Telegram: cuenta C0LLA6; login con QR + contraseña de dos pasos (la contraseña no se guarda en
  ningún sitio). Sesión de Telethon en `scratch/tg_session.session` local (sensible, fuera de git;
  para Actions irá en secretos).

## API de Fireload (comprobado en vivo)
- Subida: POST multipart a /file/upload (access_token, account_id, upload_file, folder_id). Sin troceado.
  Un MKV de 291 MB subió en 21 s y el sha256 coincide. Límite 2 GiB por archivo.
- /file/download exige Premium ("Please upgrade your account to Premium"): en gratis hay que usar
  la URL pública de la carpeta/archivo (botón de descarga de la web, con anuncios).
- Las carpetas nacen privadas: el enlace da "File is not publicly available". Poniendo la carpeta
  is_public=1 (Unlisted) la API responde HTTP 500 en /folder/edit pero el cambio sí se aplica.
- `/file/copy` (copia interna) no funciona: responde que no encuentra el archivo.
- /file/delete manda el archivo a la papelera (status "trash").
- Original en Drive accesible por rclone (remoto "Anime:"): 2132 archivos, 878 GB (735 MKV, 1382 MP4).

## Prueba de Telegram (2026-12-15)
- Telethon 1.46.0. Prueba ida y vuelta con un episodio MP4 de 142 MB a Mensajes guardados:
  subida 414 s (~0,35 MB/s) y bajada 314 s (~0,43 MB/s) desde casa; sha256 idéntico; mensaje borrado.
- La conexión de casa rinde ~3,4 Mbps en ambos sentidos: mover 878 GB desde el PC sería inviable
  (semanas). La velocidad real de producción se mide en GitHub Actions (descarga Telegram → subida
  Fireload), donde el cuello de botella debería ser Telegram y no la conexión de casa.
- Límites conocidos de Telegram: 2 GB por archivo (pendiente de comprobar en la práctica).

## Pendiente
- Crear repositorio privado en GitHub y subir este commit.
- Medir en GitHub Actions la velocidad Telegram → Fireload y probar el circuito completo en el
  servidor (sesión de Telegram en secretos).
- Probar respaldo con un MKV real y comprobar enlace de descarga gratis.
- Escribir el programa (registro + comparador + subida/bajada/borrado) y el flujo de Actions.
