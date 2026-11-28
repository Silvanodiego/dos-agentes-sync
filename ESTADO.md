# Estado del proyecto
Fecha: 2026-11-28 (America/Buenos_Aires).
Hecho: respaldos v2 de bridge_server.py, antigravity_mcp.mjs y AGENTS.md; config.toml respaldado fuera del repo.
Bridge: intento 45 s por defecto (15..120); total 120 s (30..240); cooldown 429=120 s, timeout/5xx=30 s.
MCP: ask 45/120 s (HTTP 135 s); work 90/220 s (HTTP 240 s).
Reglas: dos ciclos Gemini por turno y un reintento reducido de work antes de editar directo.
Tres AGENTS.md idénticos por SHA256, UTF-8 sin BOM.
Codex: model_auto_compact_token_limit=60000 nativo; validación CLI estricta exit 0, sin stderr.
Verificado: 170 tests Python, 25 tests Node y cuatro suites PowerShell; sintaxis válida; bridge reiniciado y 8765 HTTP 200.
Protegidos: piloto_gemini.py, chat_fijo_gemini.py, sesiones JSONL y scripts/sdetecno/ intactos.
No se versiona config.toml ni credenciales.
Próximo paso: usar MCP actualizado en nuevos procesos/sesiones que recarguen antigravity_mcp.mjs.
Pendiente previo WiFi: probar portal publicado en iPhone/Android sin sesión y conservar respaldo original.
Pendientes previos: reconexión autónoma, ficha VIP, padrón y enlace ether3 a 10 Mbps; no reenviar cortesía del cuidador.
