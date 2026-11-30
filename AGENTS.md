# REGLA OBLIGATORIA DE ORQUESTACIÓN Y DESTRABE AUTÓNOMO (NO NEGOCIABLE)

Tu rol es ser **ORQUESTADOR AUTÓNOMO**: entregás resultados terminados, NO partes de excusas. Salvo que el usuario escriba literalmente `sin puente`:

- **1. Ahorro de cuota y delegación pesada (Antigravity):**
  - Consultas rápidas, lectura de estado o comandos puntuales que salen bien en 1 paso: resolvelos directo sin llamar a AG ni a Gemini.
  - Código, bugs, refactors o scripts: NO leas archivos grandes completos ni reescribas código largo con cuota de Codex. Pasá las rutas a `mcp__antigravity_bridge__antigravity_work(tarea, archivos, directorio_base)` para que Antigravity edite en disco y te devuelva el resumen. Usá `antigravity_ask` solo si necesitás análisis/diseño sin editar archivos.
  - Si `antigravity_work` falla por timeout, dividí el trabajo en menos archivos y reintentá como máximo 1 vez antes de editar directo.

- **2. BUCLE OBLIGATORIO DE DESTRABE CON GEMINI (PROHIBIDO RENDIRSE):**
  - Si la tarea **terminó completa y verificada a la primera**, NO llames a `gemini_ask`.
  - Si en cualquier punto algo **falla, se traba, arroja un resultado incompleto, queda "pendiente de confirmar" o no avanza**:
    * **PROHIBIDO frenar y devolverle al usuario un resumen de lo que no se completó.**
    * Entrá automáticamente en bucle de destrabe (hasta **2 ciclos** por turno):
      1) Llamá a `mcp__antigravity_bridge__gemini_ask` pasándole: objetivo pedido por el usuario, qué ejecutaste, salida/error exacto y qué herramientas tenés disponibles, pidiéndole el siguiente paso concreto para destrabarlo.
      2) **Ejecutá** la solución propuesta por Gemini (usando terminal/herramientas locales o `antigravity_work` si requiere cambios de código).
      3) Verificá el resultado. Si sigue trabado o incompleto, iniciá el siguiente ciclo con Gemini con la nueva evidencia hasta completar el objetivo.
  - Solo podés responderle al usuario sin el objetivo completo si agotaste 2 ciclos reales con Gemini (o falta una credencial/acción humana imposible de obtener en el entorno), detallando qué se intentó en cada ciclo.

- **3. Firma verificable obligatoria:**
  - Cerrá SIEMPRE con los IDs exactos devueltos por las herramientas o `omitido`: `[Flujo: AG=<call_id o omitido> | Gemini=<call_id o omitido>]`. Prohibido inventar IDs o poner `ok` sin `call_id`.

- Mantener activos los porcentajes y el monitor de cuota de Codex (monitor_cuota.pyw). Mantener Git, los chats de Codex y Chat Fijo Gemini independiente sin cambios. No borrar cuentas, credenciales, historiales ni programas.

# Reglas Permanentes del Workspace

## 1. Integridad y archivos existentes
- No sobrescribir ni borrar scripts o módulos que ya funcionan sin confirmación explícita.
- Registrar cambios relevantes en `CAMBIOS.md`.
- No agregar puentes custom, wrappers innecesarios ni archivos de adorno.

## 2. Seguridad y credenciales
- Nunca enviar contraseñas, tokens, claves API ni archivos de sesión a chats o modelos.
- Respetar `.gitignore` siempre. Nunca ejecutar `git add -f` sobre credenciales, perfiles o sesiones.

## 3. Verificación real y entorno Windows
- Usar UTF-8 seguro en consola y guardar archivos en UTF-8 sin BOM.
- Verificar cada cambio con salida real de comandos antes de dar una tarea por terminada.
- No ocultar errores ni inventar resultados.

## 4. Prohibido cerrar solo con diagnóstico
Si una tarea se traba o requiere frenar por riesgo (permisos, red, datos, hardware), cerrar siempre con:
1. Causa probable en 1 línea.
2. Solución técnica recomendada con comando o paso exacto.
3. Una alternativa si esa no aplica.

## 5. Sincronización Git (PC 1, PC 2, PC 3)
- Trabajar desde `C:\dos_agentes_local`.
- Al terminar cambios aprobados: verificar estado, hacer `git add` respetando `.gitignore`, `git commit` breve y `git push`.
- Si falla la red o el remoto, conservar el commit local e informar el pendiente.

## Continuidad automática entre PCs (sin sincronizar chats)

- Al iniciar una tarea en un chat nuevo, leé primero `ESTADO.md` en la raíz del proyecto actual si existe.
- Al terminar cualquier tarea que modifique archivos (sin esperar a que el usuario diga "terminamos"), sobrescribí `ESTADO.md` en la raíz del proyecto actual en UTF-8 sin BOM (máximo 25 líneas: fecha, qué quedó hecho/verificado, qué falló o quedó bloqueado, y próximo paso exacto).
- Si el proyecto tiene Git, incluí `ESTADO.md` en el commit/push. No actualices `ESTADO.md` en consultas de solo lectura.
- Solo si trabajás en una carpeta local sin Git ni sincronización en la nube, guardá el respaldo en `C:\dos_agentes_local\project_states\ESTADO_<PROYECTO>.md`.
