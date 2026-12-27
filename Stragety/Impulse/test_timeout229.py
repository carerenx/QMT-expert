"""Deadline edges for paired paper journals. There is no external order destination."""
from pathlib import Path
import subprocess
import sys
import unittest
from minute_checkpoint import advance,begin
from order_guard import start,active
from order_journal import apply
from receipt_deadline_core import OVERDUE,overdue_keys
from rejection_guard_core import REJECTION
from rejection_review_core import review
import test_paired177 as f

DAY = f.DAYS[1]


class Pending(unittest.TestCase):
    def setUp(self):
        self.case = f.PairedJournal()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.case.roll(1)
        self.db = self.case.db
        self.step(40)
        self.sent = self.step(41)["requests"]
        self.first = self.sent[0][0]
        self.others = [(key,"canceled",0) for key,*_ in self.sent[1:]]

    def step(self,t,*items):
        return apply(self.db,DAY,"minute",**f.tick(1,t,items))

    def prepare(self,*reports):
        self.step(42,*self.others,*reports)
        for t in range(43,53):
            before = self.step(t)
            self.assertFalse(before["requests"])
            self.assertEqual(before["unsettled"],[self.first])
            self.assertFalse(overdue_keys(before["state"]))
        self.assertFalse(self.step(52)["requests"])

    def test_last_detail_exactly_on_time(self):
        self.prepare((self.first,"canceled",100))
        result = self.step(53,(self.first,"trade",100,"detail",10.,6.))
        self.assertFalse(result["state"]["halt"])
        self.assertEqual(result["state"]["cash"],48994.)
        self.assertTrue(result["requests"])

    def test_last_terminal_exactly_on_time(self):
        self.prepare((self.first,"cancel_failed"))
        final = self.step(53,(self.first,"canceled",0))
        self.assertFalse(final["state"]["halt"])
        self.assertTrue(final["requests"])

    def test_missing_detail_reopen_and_check(self):
        self.prepare((self.first,"canceled",100))
        with self.assertRaisesRegex(ValueError,OVERDUE):
            self.step(53)
        locked = self.case.inspect(1)
        self.assertEqual(locked["minute"],53)
        self.assertEqual(len(locked["orders"]),5)
        previous = self.db.read_bytes()
        entry = review(self.db,DAY)
        self.assertEqual(entry["overdue_at_stop"],[self.first])
        self.assertFalse(entry["rejected_at_stop"])
        self.assertEqual(entry["receipts"][0]["unposted_min"],100)
        self.assertEqual(entry["status"],"pending")
        detail = dict(day=DAY,args=[self.first,"trade",100,"detail",10.,6.])
        actual = dict(cash=48994.,positions={self.sent[0][1]:100},sellable={},open_keys=[])
        extra = dict(day=DAY,incident=entry["incident"],reports=[detail,detail],snapshot=actual)
        after = review(self.db,DAY,extra)
        self.assertEqual(after["status"],"matched")
        self.assertFalse(after["orders_allowed"])
        self.assertTrue(after["locked"])
        with self.assertRaisesRegex(ValueError,OVERDUE):
            self.step(53)
        command = "from order_journal import apply;import sys;apply(sys.argv[1],sys.argv[2],'minute',minute=54)"
        proc = subprocess.run([sys.executable,"-c",command,str(self.db),DAY],cwd=Path(__file__).parent,
                              timeout=60,capture_output=True,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        self.assertNotEqual(proc.returncode,0)
        self.assertIn(OVERDUE.encode(),proc.stderr)
        self.assertEqual(previous,self.db.read_bytes())

    def test_complete_quantity_without_terminal(self):
        qty = self.sent[0][3]
        self.prepare((self.first,"trade",qty,"fill",10.,12.))
        with self.assertRaisesRegex(ValueError,OVERDUE):
            self.step(53)
        check = review(self.db,DAY)
        self.assertTrue(check["receipts"][0]["needs_terminal"])
        self.assertEqual(check["receipts"][0]["unposted_max"],0)
        self.assertEqual(check["status"],"pending")

    def test_reject_on_deadline(self):
        self.prepare()
        with self.assertRaisesRegex(ValueError,REJECTION):
            self.step(53,(self.first,"rejected",0))
        msg = review(self.db,DAY)
        self.assertFalse(msg["overdue_at_stop"])
        self.assertEqual(msg["rejected_at_stop"],[self.first])


class Exits(unittest.TestCase):
    def run_sequence(self,second):
        names = f.NAMES[:2]
        opening = dict.fromkeys(names,100)
        state = start(DAY,5000.,opening,[],True)
        state.update(paired=True,morning_reference=[4.]+[10.]*6,sealed=False,mode="cash",
                     remaining=0,budget_policy="limited")
        begin(state)
        requests = []
        for t in range(40,53):
            args = f.tick(1,t)
            args["quotes"] = {c:args["quotes"][c] for c in names}
            if t<second:
                args["quotes"][names[1]]["volume"] = 0
            state,more = advance(state,f.CODES,str(t),**args)
            requests.extend(more)
        return state,requests

    def test_block_new_code_on_deadline(self):
        state,requests = self.run_sequence(52)
        self.assertEqual(len(requests),1)
        self.assertEqual(state["halt"],OVERDUE)
        self.assertEqual(overdue_keys(state),["40/"+f.NAMES[0]])

    def test_track_other_pending_without_calling_it_overdue(self):
        state,requests = self.run_sequence(51)
        self.assertEqual(len(requests),2)
        self.assertEqual(len(active(state)),2)
        self.assertEqual(overdue_keys(state),["40/"+f.NAMES[0]])
        with self.assertRaisesRegex(ValueError,"previous paired timeout"):
            advance(dict(state,halt=None),f.CODES,"new",**f.tick(1,53))


if __name__=="__main__":
    unittest.main()
