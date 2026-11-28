# Estado del proyecto
Fecha: 2026-11-28 (America/Buenos_Aires).
Implementado pool de cuatro cuentas con préstamos, round-robin, cooldown de 120 s y tiempo total acotado.
Verificado upstream: selección de cuenta por pedido y tokens por cuenta; permite paralelismo real sin selector global compartido.
Implementada antigravity_work: lectura acotada, rutas/JSON validados, rechazo de edición concurrente, respaldo y escritura atómica.
Gemini: cola entre procesos con lock exclusivo, recuperación de lock principal huérfano y espera de generación anterior antes de limpiar borrador.
Auditoría MCP con proyecto, cuenta, call_id, estado, duración y error resumido; respuestas compactas.
Respaldos previos: config_backups/*_bak_20261128.*.
AGENTS.md local, compartido y global contienen el mismo bloque nuevo y conservan las reglas restantes.
Verificado: pruebas unitarias con mocks y serialización de dos procesos Node; sintaxis Python/Node.
Servicio 8765 reiniciado y responde HTTP con versión 4 y pool parallel_per_request.
No se invocaron modelos: solicitud sin puente. piloto_gemini.py intacto; scripts/sdetecno/ fuera del commit.
Próximo paso: al recargar el servidor MCP, comprobar que el cliente descubre antigravity_work.
Pendiente previo WiFi: probar portal publicado en iPhone/Android sin sesión; conservar respaldo original.
Pendientes previos: reconexión autónoma, ficha VIP, padrón y enlace ether3 a 10 Mbps; no reenviar cortesía del cuidador.
Credenciales, sesiones y datos de clientes permanecen fuera de Git.
