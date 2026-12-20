# 离线故障检查：python Stragety/Impulse/test_journal95.py。仅需NumPy，无交易或网络。见V95.md。
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date,timedelta
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from Impulse_v95_journal import VERSION,initialize,advance


class JournalTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/"观察 95.sqlite"
        self.codes = ["510300","600001","600002","600003","600004","600005"]
        days = [date(2024,3,1)+timedelta(days=i) for i in range(38)]
        self.days = [d.isoformat() for d in days if d.weekday()<5]
        self.seed = dict(mode="cash",targets=[],remaining=0,codes=self.codes,date=self.days[19],version=VERSION)
        initialize(self.path,self.days,self.codes,self.seed)

    def packet(self,i):
        stamp = self.days[i]+"T10:00:00+08:00"
        quote = dict(codes=self.codes,bar_times=[stamp]*6,time=stamp,complete=True,close=[9.5]+[10.]*5,
                     reference=[10.]*6,volume=[500]*6)
        prior = dict(dates=self.days[i-20:i],codes=self.codes,close=[[10.]*6 for _ in range(20)],
                     reference=[[10.]*6 for _ in range(20)],turnover=[[1e9]*6 for _ in range(20)])
        return dict(codes=self.codes,sessions=self.days[i-20:i+1],quote=quote,prior=prior)

    def sql(self,statement):
        with closing(sqlite3.connect(self.path)) as db,db:
            return db.execute(statement).fetchall()

    def test_simultaneous_processes(self):
        packet = self.path.with_suffix(".json")
        packet.write_text(json.dumps(self.packet(20)),encoding="utf8")
        def invoke(_):
            args = [sys.executable,Path(__file__).with_name("Impulse_v95_journal.py"),"step",self.path,packet]
            return json.loads(subprocess.check_output(args))["created"]
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(invoke,range(2))),[False,True])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM journal"),[(1,)])

    def test_duplicate_conflict(self):
        a = advance(self.path,self.packet(20))
        b = advance(self.path,self.packet(20))
        self.assertTrue(a["created"])
        self.assertFalse(b["created"])
        self.assertEqual(a["observation"],b["observation"])
        changed = self.packet(20)
        changed["quote"]["volume"][0] += 1
        with self.assertRaisesRegex(ValueError,"same-day"):
            advance(self.path,changed)
        self.assertEqual(advance(self.path,self.packet(21))["observation"]["state"]["remaining"],10)

    def test_rollback_after_insert(self):
        self.sql("CREATE TRIGGER fault BEFORE UPDATE ON config BEGIN SELECT RAISE(ABORT,'fault'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            advance(self.path,self.packet(20))
        self.assertEqual(self.sql("SELECT COUNT(*) FROM journal"),[(0,)])
        self.sql("DROP TRIGGER fault")
        self.assertTrue(advance(self.path,self.packet(20))["created"])

    def test_interrupted_transaction(self):
        advance(self.path,self.packet(20))
        code = """import sqlite3,sys,os
db=sqlite3.connect(sys.argv[1])
db.execute("BEGIN IMMEDIATE")
db.execute("DELETE FROM journal")
db.execute("UPDATE config SET latest='broken'")
os._exit(17)
"""
        self.assertEqual(subprocess.run([sys.executable,"-c",code,self.path]).returncode,17)
        self.assertFalse(advance(self.path,self.packet(20))["created"])
        self.assertTrue(advance(self.path,self.packet(21))["created"])

    def test_gap_stale_or_missing_state(self):
        with self.assertRaises(ValueError):
            advance(self.path,self.packet(21))
        advance(self.path,self.packet(20))
        advance(self.path,self.packet(21))
        with self.assertRaises(ValueError):
            advance(self.path,self.packet(20))
        packet = self.packet(22)
        packet["state"] = self.seed
        with self.assertRaises(ValueError):
            advance(self.path,packet)

    def test_restatement(self):
        advance(self.path,self.packet(20))
        changed = self.packet(21)
        changed["prior"]["close"][0][2] += .01
        with self.assertRaisesRegex(ValueError,"history revised"):
            advance(self.path,changed)
        self.assertTrue(advance(self.path,self.packet(21))["created"])

    def test_reference_revision(self):
        advance(self.path,self.packet(20))
        changed = self.packet(21)
        changed["prior"]["reference"][-1][1] = 9.9
        with self.assertRaisesRegex(ValueError,"reference revised"):
            advance(self.path,changed)

    def test_missing_old_day(self):
        advance(self.path,self.packet(20))
        advance(self.path,self.packet(21))
        self.sql("DELETE FROM journal WHERE day=(SELECT min(day) FROM journal)")
        with self.assertRaisesRegex(ValueError,"journal gap"):
            advance(self.path,self.packet(22))

    def test_unknown_database(self):
        missing = self.path.with_name("absent.db")
        with self.assertRaises(sqlite3.OperationalError):
            advance(missing,self.packet(20))
        self.assertFalse(missing.exists())
        with self.assertRaises(FileExistsError):
            initialize(self.path,self.days,self.codes,self.seed)

    def test_damaged_result(self):
        advance(self.path,self.packet(20))
        self.sql("UPDATE journal SET result='{}'")
        with self.assertRaisesRegex(ValueError,"checkpoint damaged"):
            advance(self.path,self.packet(21))

    def test_config_damage(self):
        self.sql("UPDATE config SET data='{}'")
        with self.assertRaisesRegex(ValueError,"configuration damaged"):
            advance(self.path,self.packet(20))

    def test_lost_checkpoint(self):
        advance(self.path,self.packet(20))
        self.sql("DELETE FROM journal")
        with self.assertRaisesRegex(ValueError,"missing checkpoint"):
            advance(self.path,self.packet(21))


if __name__=="__main__":
    unittest.main()
