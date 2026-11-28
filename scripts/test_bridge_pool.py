"""No inference: independent mocked upstream requests and lease deadlines."""
import io
import json
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import bridge_server as b

class PoolTests(unittest.TestCase):
    def test_two_parallel_requests_pin_distinct_accounts(self):
        barrier = threading.Barrier(2)
        seen = []
        def upstream(req, timeout):
            seen.append(req.get_header("X-antigravity-account-id"))
            barrier.wait(timeout=2)
            return io.BytesIO(json.dumps({"choices":[{"message":{"content":"OK"}}]}).encode())
        with patch.object(b, "POOL", b.AccountPool()), patch.object(b, "active_accounts", return_value=[("1","mock1"),("2","mock2"),("3","mock3"),("4","mock4")]), patch.object(b, "rotation_log"), patch.object(b.urllib.request, "urlopen", side_effect=upstream):
            with ThreadPoolExecutor(2) as executor:
                results = list(executor.map(lambda _: b.ask_accounts({},"mock"), range(2)))
        self.assertEqual(set(seen), {"1","2"})
        self.assertEqual({r[1]["account_number"] for r in results}, {1,2})

    def test_failed_lease_cools_for_120_seconds_and_releases(self):
        pool=b.AccountPool()
        accounts=[("1","a"),("2","b")]
        with patch.object(b.time,"monotonic",return_value=10):
            self.assertEqual(pool.acquire(accounts,20)[0],0)
            pool.release("1",failed=True)
            self.assertEqual(pool.states["1"],{"ocupada":False,"cooldown_hasta":130})
            self.assertEqual(pool.acquire(accounts,20)[0],1)
            pool.release("2")

    def test_waits_until_busy_account_is_released(self):
        pool=b.AccountPool(); accounts=[("1","a")]
        pool.acquire(accounts,time.monotonic()+1)
        with ThreadPoolExecutor(1) as executor:
            future=executor.submit(pool.acquire,accounts,time.monotonic()+1)
            time.sleep(.05)
            self.assertFalse(future.done())
            pool.release("1")
            self.assertIsNotNone(future.result(timeout=1))
        pool.release("1")

    def test_all_cooling_uses_earliest_expiry_with_deadline(self):
        pool=b.AccountPool(); accounts=[("1","a"),("2","b")]
        now=time.monotonic()
        pool.states={"1":{"ocupada":False,"cooldown_hasta":now+.2},"2":{"ocupada":False,"cooldown_hasta":now+.03}}
        self.assertEqual(pool.acquire(accounts,now+.5)[0],1)
        pool.release("2")
        pool.states["2"]["cooldown_hasta"]=now+10
        self.assertIsNone(pool.acquire(accounts,time.monotonic()+.01))

    def test_unexpected_error_always_releases(self):
        pool=b.AccountPool()
        with patch.object(b,"POOL",pool), patch.object(b,"active_accounts",return_value=[("1","a")]), patch.object(b.urllib.request,"urlopen",side_effect=RuntimeError("mock")):
            with self.assertRaises(RuntimeError): b.ask_accounts({},"mock")
        self.assertFalse(pool.states["1"]["ocupada"])

if __name__ == "__main__": unittest.main()
