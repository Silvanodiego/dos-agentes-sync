# Estado del proyecto

- Fecha 2026-12-09, Santa Rosa, Mendoza.
- Piloto Comidas implementado en FastAPI, SQLite y JavaScript. Incluye inventario inicial, presupuesto, compras, lista del sábado y tanda secuencial del domingo.
- Verificado con la API y en Edge móvil y escritorio. Se comprobaron el seed, la amortización, los tickets, la persistencia, el manifiesto, el service worker y la navegación sin conexión.
- Dockerfile y Compose validados estáticamente. La construcción de la imagen queda pendiente en un equipo con motor Docker.
- Puerto local 8000. Para iniciar en Windows: `.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`.
