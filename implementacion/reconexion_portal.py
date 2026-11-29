"""Recuperación de accesos identificados desde el portal cautivo."""

import hashlib
import hmac
import json
import os
import re
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

from flask import jsonify, request


def init(backend):
    private = Path(backend.__file__).with_name('reconexion_privada.json')
    validate = backend.app.view_functions['validar_codigo']
    lock = threading.Lock()
    failures = []
    last_move = {}

    def reply(message, status):
        return jsonify(ok=False, error=message), status

    def save_private(config):
        fd, temporary = tempfile.mkstemp(prefix='.reconexion-', dir=private.parent)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as handle:
                json.dump(config, handle)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, private)
        finally:
            Path(temporary).unlink(missing_ok=True)

    def seen_in_hotspot(mac):
        def lookup(api):
            return any(row.get('mac-address', '').lower() == mac for row in api('/ip/hotspot/host/print'))

        return backend._mk(lookup) is True

    def activate_vip(config, account, mac):
        if account.get('mac') and account['mac'] != mac:
            return reply('Esta clave ya se usó en otro equipo.', 409)
        if mac in backend.panel.get('vip', {}):
            if account.get('mac') == mac:
                return jsonify(ok=True, plan='vip')
            return reply('Este equipo ya está registrado como VIP.', 409)
        account['mac'] = mac
        save_private(config)
        ok, _ = backend._vip_agregar(mac, account['nombre'])
        if not ok:
            return reply('No pudimos confirmar el alta VIP. Volvé a intentar desde este equipo.', 503)
        backend.mikrotik_agregar_usuario(mac, 'ilimitado')
        return jsonify(ok=True, plan='vip')

    def restore_plan(account, mac):
        origin_code = account['origen']
        visited = set()
        while origin_code in backend.vouchers and origin_code not in visited:
            visited.add(origin_code)
            origin = backend.vouchers[origin_code]
            following = origin.get('reemplazado_por')
            if not following:
                break
            origin_code = following
        else:
            return reply('No pudimos identificar tu acceso vigente.', 409)

        origin_mac = origin.get('mac', '')
        if (not origin.get('usado') or origin.get('anulado') or origin.get('anulado_por_reposicion')
                or backend.sesiones_activas.get(origin_mac, datetime.min) <= datetime.now()):
            return reply('El acceso asociado a esta clave ya venció.', 409)
        if mac == origin_mac:
            return jsonify(ok=True, plan=origin['plan'])
        if time.monotonic() - last_move.get(account['origen'], float('-inf')) < 3600:
            return reply('Ya se reconectó este acceso hace poco. Volvé a intentar más tarde.', 429)
        if mac in backend.panel.get('vip', {}) or backend.sesiones_activas.get(mac, datetime.min) > datetime.now():
            return reply('Este equipo ya tiene acceso.', 409)
        extras = backend.panel.get('extras', {})
        if any(device in extras or device in extras.values() for device in (mac, origin_mac)):
            return reply('Este acceso compartido necesita revisión.', 409)

        replacement, error = backend.generar_reposicion_interna(origin_code, notificar_operador=False)
        if error:
            return reply('No pudimos preparar la reconexión. Volvé a intentar en unos minutos.', 503)
        code = replacement['codigo']
        result = backend._canjear_reposicion(code, backend.vouchers[code], mac, notificar_canje=False)
        response = backend.app.make_response(result)
        if response.status_code == 200:
            last_move[account['origen']] = time.monotonic()
        return response

    def recover_or_validate():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict) or 'clave_reconexion' not in payload:
            return validate()
        key = payload.get('clave_reconexion')
        mac = payload.get('mac')
        if not isinstance(mac, str) or not backend._mac_ok(mac.lower()):
            return reply('No pudimos identificar este equipo.', 400)
        mac = mac.lower()
        if not isinstance(key, str) or not re.fullmatch('[a-z0-9]{6,32}', key):
            return reply('Ingresá la clave de reconexión.', 400)

        with lock:
            now = time.monotonic()
            failures[:] = [(ts, device) for ts, device in failures if now - ts < 900]
            if len(failures) >= 24 or sum(device == mac for _, device in failures) >= 4:
                return reply('Demasiados intentos. Volvé a intentar en unos minutos.', 429)
            try:
                config = json.loads(private.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                return reply('La reconexión no está disponible ahora.', 503)
            digest = hmac.new(bytes.fromhex(config['secreto']), key.encode(), hashlib.sha256).hexdigest()
            account = config['cuentas'].get(digest)
            if not account:
                failures.append((now, mac))
                return reply('La clave o el equipo no se pudo verificar.', 403)
            try:
                connected = seen_in_hotspot(mac)
            except Exception:
                backend.app.logger.exception('No se pudo consultar el hotspot para la reconexión')
                return reply('El equipo no pudo verificarse ahora. Volvé a intentar.', 503)
            if not connected:
                failures.append((now, mac))
                return reply('La clave o el equipo no se pudo verificar.', 403)
            if account['tipo'] == 'vip':
                return activate_vip(config, account, mac)
            return restore_plan(account, mac)

    backend.app.view_functions['validar_codigo'] = recover_or_validate
