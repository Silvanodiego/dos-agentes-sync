# Estado del proyecto

- Fecha 2026-12-09, Santa Rosa, Mendoza.
- Piloto Comidas en FastAPI, SQLite y JavaScript. Incluye inventario, presupuesto, compras, lista del sábado y tanda secuencial del domingo.
- Producción en https://piloto-comidas.sdetecno.duckdns.org/ con HTTPS de Let's Encrypt y autenticación de Nginx. Certbot renueva con webroot.
- VPS en /opt/piloto-comidas. Docker Compose publica solo 127.0.0.1:8789 y conserva SQLite en el volumen piloto-comidas_piloto-data.
- Base local migrada mediante SQLite backup. Se comprobó su integridad y la igualdad del contenido tras arrancar el contenedor.
- Se verificaron la redirección HTTPS, la autenticación y la continuidad de los sitios y contenedores existentes.
- Acceso HTTPS verificado con la contraseña actual. La anterior devuelve HTTP 401.
- Edge verificó el service worker y la instalación PWA con autenticación en producción.
- Rediseño móvil publicado. Se verificaron los recorridos a 360 px, el acceso HTTPS y la PWA en producción a 390 px, y la continuidad del volumen SQLite y los otros contenedores.
- Interfaz índigo y caché v3 publicadas. Una pestaña de la versión anterior se actualizó al recargar por HTTPS. Se conservó el volumen SQLite y se verificaron los IDs de los otros contenedores.
- Para revisar el servicio, ejecutar en el VPS: cd /opt/piloto-comidas && docker compose -p piloto-comidas ps.
- Para usar la base compartida desde cualquier dispositivo, abrir la URL de producción.
