# Piloto Comidas

PWA personal para planificar comidas, mantener el inventario y organizar las compras y la tanda del domingo en Santa Rosa, Mendoza. Usa FastAPI, SQLAlchemy, SQLite y JavaScript sin compilación.

## Windows con Python 3.11 o superior

Desde la carpeta del proyecto, en PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Abrí <http://127.0.0.1:8000/>. Dejá la terminal abierta mientras uses la app.

## Docker en Linux o Windows

```sh
docker compose up --build -d
docker compose ps
```

La app queda en <http://127.0.0.1:8000/>. Compose guarda SQLite en el volumen `piloto-data`. Si el puerto está ocupado, configurá `PILOTO_PORT` antes de levantarla.

Para usarla desde el celular, configurá Nginx con un dominio HTTPS y `proxy_pass http://127.0.0.1:8000;`. Restringí el acceso en Nginx o con una VPN antes de exponer el dominio. La app está pensada para una sola persona y comparte inventario y gastos entre sus dispositivos. En el celular, abrí el dominio y elegí **Instalar aplicación** o **Agregar a pantalla de inicio** desde el menú del navegador. La interfaz y el modo Domingo funcionan sin conexión después de una primera carga completa. Consultar y modificar los datos de SQLite requiere conexión con el servidor.

## Datos y reglas

- La base local se crea en `data/piloto.sqlite3`. Usá la variable `PILOTO_DB` para elegir otra ruta.
- El primer arranque carga el inventario y registra $36.975 de comida y $5.800 de mascotas con la fecha local de Mendoza. El seed se puede ejecutar manualmente con `python -m app.seed` y aplicarlo otra vez conserva el estado.
- Caja de comida y Mascotas y Otros se contabilizan por separado. La semana de caja va de sábado a viernes. Los adelantos se pagan en la fecha del ticket y se imputan en partes iguales durante los días que cubren. Podés indicar esos días al comprar.
- La lista toma el sábado actual o el siguiente y proyecta los consumos pendientes hasta ese día. Los productos sin precio se muestran por separado del estimado. Marcá los comprados y pasalos al ticket para ingresar los importes reales y actualizar stock.
- El menú usa porciones de 150 g para milanesas y cuenta hamburguesas por unidad. El Modo Gimnasio viene apagado. Al activarlo, el menú suma un huevo los martes, jueves y sábados.
- El avance y los temporizadores del domingo se guardan en el navegador. Confirmá que el equipo anterior está apagado para avanzar al próximo bloque.

## API

La documentación interactiva está en [`/docs`](http://127.0.0.1:8000/docs) y el esquema en [`/openapi.json`](http://127.0.0.1:8000/openapi.json).

| Método | Ruta | Uso |
| --- | --- | --- |
| GET | `/api/health` | Estado de servicio y SQLite |
| GET | `/api/dashboard` | Menú, consumos y presupuesto |
| PUT | `/api/gym` | Activar o desactivar el Modo Gimnasio |
| POST | `/api/consume` | Registrar comida o consumo rápido |
| GET | `/api/inventory` | Consultar inventario |
| PATCH | `/api/inventory/{id}` | Ajustar cantidad, ubicación o prioridad |
| GET | `/api/inventory/{id}/prices` | Consultar precios históricos |
| POST | `/api/purchases` | Guardar ticket de uno o varios ítems |
| GET | `/api/shopping` | Calcular la lista del sábado |
| PATCH | `/api/shopping/{id}` | Marcar o desmarcar un faltante |
