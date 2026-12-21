# 离线测试 python Stragety/Impulse/test_close104.py。仅使用原V94和V98快照，见 V104.md。
from datetime import datetime
import unittest
from unittest.mock import patch
import Impulse_v104_close as close


class CheckClose(unittest.TestCase):
    def test_times(self):
        for t,ok in [("2026-12-21T15:59:59+08:00",False),("2026-12-21T16:00:00+08:00",True),
                     ("2026-12-22T09:14:59+08:00",True),("2026-12-22T09:15:00+08:00",False),
                     ("2026-12-21T16:00:00+00:00",False)]:
            self.assertEqual(close.window(datetime.fromisoformat(t)),ok)

    def test_dividend(self):
        old,ref,px,amount = close.closed(close.RAW,"600519","2026-12-17","2026-12-18",close.SNAP)
        self.assertAlmostEqual(old-ref,25.60)
        self.assertGreater(amount,0)
        self.assertGreater(px,0)

    def test_corrupt(self):
        original = close.read
        for issue in ("duplicate","missing","price","ref","volume","amount","revision","unknown"):
            def change(folder,c,k):
                rows = original(folder,c,k)
                if folder==close.RAW:
                    if k=="daily":
                        if issue=="duplicate":
                            rows.append(rows[-1])
                        if issue=="missing":
                            rows.pop()
                        if issue=="unknown":
                            rows[-1][6]["unknown"] = 1
                    if k=="cross":
                        if issue=="price":
                            rows[-1]["close"] = "1"
                        if issue=="volume":
                            rows[-1]["volume"] = "10"
                    if k=="minute":
                        if issue=="ref":
                            rows[0]["prec"] = "1"
                        if issue=="revision":
                            rows[0]["data"][30] = "1000 1 1 1"
                        if issue=="amount":
                            rows[0]["data"] = ["1500 1 1 1" if v.startswith("1500 ") else v for v in rows[0]["data"]]
                return rows
            with self.subTest(issue=issue), patch.object(close,"read",side_effect=change):
                with self.assertRaises(ValueError):
                    close.closed(close.RAW,"600519","2026-12-17","2026-12-18",close.SNAP)

    def test_window_advance(self):
        prior = close.refresh(close.RAW,"2026-12-18",close.SNAP)
        self.assertEqual(len(prior["dates"]),20)
        self.assertEqual(prior["dates"][-1],"2026-12-18")
        self.assertTrue(close.np.array_equal(prior["turnover"][-1],prior["upper"][-1]))
        for i,c in enumerate(close.CODES):
            history = close.load(c,"daily")[-21:]
            ref,px,_ = close.bound(c,[x[0] for x in history])
            close.np.testing.assert_array_equal(close.np.asarray(prior["reference"])[:,i],ref)
            close.np.testing.assert_array_equal(close.np.asarray(prior["close"])[:,i],px)

    def test_skipped(self):
        with self.assertRaises(ValueError):
            close.refresh(close.RAW,"2026-12-22",close.SNAP)


if __name__=="__main__":
    unittest.main()
