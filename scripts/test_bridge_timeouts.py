"""Timeouts y cooldown sin red, credenciales ni logs reales."""
import io
import json
import unittest
import urllib.error
from unittest.mock import patch
import bridge_server as bridge

class TimeoutTests(unittest.TestCase):
    def test_safe_limits_and_invalid_values(self):
        for value, expected in [(None,45),(False,45),("bad",45),(float("nan"),45),(float("inf"),45),(-1,15),(999,120),(90,90)]:
            with self.subTest(value=value):
                self.assertEqual(bridge.bounded_timeout(value,45,15,120),expected)
        self.assertEqual(bridge.bounded_timeout(0,120,30,240),30)
        self.assertEqual(bridge.bounded_timeout(999,120,30,240),240)

    def test_dynamic_attempt_and_total_deadline(self):
        for attempt,total in [(None,None),(90,220),(-1,0),(999,999)]:
            pool=bridge.AccountPool()
            response=io.BytesIO(json.dumps({"choices":[{"message":{"content":"OK"}}]}).encode())
            with self.subTest(attempt=attempt,total=total), patch.object(bridge,"POOL",pool), patch.object(bridge,"active_accounts",return_value=[("1","mock")]), patch.object(bridge,"rotation_log"), patch.object(bridge.time,"monotonic",return_value=100), patch.object(pool,"acquire",wraps=pool.acquire) as lease, patch.object(bridge.urllib.request,"urlopen",return_value=response) as call:
                code,_=bridge.ask_accounts({},"mock",attempt_timeout_sec=attempt,total_timeout_sec=total)
                self.assertEqual(code,200)
                expected_total=bridge.bounded_timeout(total,120,30,240)
                self.assertEqual(lease.call_args.args[1],100+expected_total)
                self.assertEqual(call.call_args.kwargs["timeout"],min(expected_total,bridge.bounded_timeout(attempt,45,15,120)))

    def test_cooldown_by_failure_and_release(self):
        for error,seconds,reason in [(TimeoutError(),30,"timeout"),(urllib.error.HTTPError("http://mock",503,"mock",{},None),30,"http_503"),(urllib.error.HTTPError("http://mock",429,"mock",{},None),120,"http_429")]:
            pool=bridge.AccountPool()
            response=io.BytesIO(b'{"choices":[{"message":{"content":"OK"}}]}')
            with self.subTest(reason=reason), patch.object(bridge,"POOL",pool), patch.object(bridge,"active_accounts",return_value=[("1","mock1"),("2","mock2")]), patch.object(bridge,"rotation_log") as log, patch.object(bridge.time,"monotonic",return_value=100), patch.object(bridge.urllib.request,"urlopen",side_effect=[error,response]):
                code,result=bridge.ask_accounts({},"mock",attempt_timeout_sec=90,total_timeout_sec=220)
                self.assertEqual((code,result["account_number"]),(200,2))
                self.assertEqual(pool.states["1"]["cooldown_hasta"],100+seconds)
                self.assertTrue(all(not state["ocupada"] for state in pool.states.values()))
                log.assert_any_call(1,reason,2,initial=1,attempt_timeout=90)

    def test_handler_forwards_optional_timeouts(self):
        handler=object.__new__(bridge.H)
        payload=json.dumps({"prompt":"mock","attempt_timeout_sec":90,"total_timeout_sec":220}).encode()
        handler.headers={"Authorization":"Bearer mock","Content-Length":str(len(payload))}
        handler.rfile=io.BytesIO(payload)
        handler.path="/ask"
        with patch.object(bridge,"get_token",return_value="mock"), patch.object(bridge.pathlib.Path,"read_text",return_value='{"proxy":{}}'), patch.object(bridge,"ask_accounts",return_value=(200,{"status":"ok"})) as ask, patch.object(handler,"send"):
            handler.do_POST()
        ask.assert_called_once_with({},"mock",None,90,220)

if __name__ == "__main__": unittest.main()
