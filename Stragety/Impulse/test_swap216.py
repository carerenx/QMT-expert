"""Empty restart checks for V216."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import pandas as pd
from balance_swap_core import available,verify,FIRST,PREVIOUS


class Restart(unittest.TestCase):
    def test_prior_position_or_claim(self):
        index = [PREVIOUS,FIRST]
        daily = pd.DataFrame(dict(targets=0,stranded=0,due=0.,missing=0,waiting=0,nav=30.,cash=30.),index=index)
        log = pd.DataFrame(dict(mode=["cash","dip"],left=[0,11],picks=["","names"]),index=index)
        self.assertEqual(available(daily,log),30.)
        for field in ("due","stranded","targets","waiting"):
            changed = daily.copy()
            changed.loc[PREVIOUS,field] = 1
            with self.assertRaises(AssertionError):
                available(changed,log)
        log.loc[PREVIOUS,"left"] = 1
        with self.assertRaises(AssertionError):
            available(daily,log)

    def test_exact_fill_match(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            frames = {}
            for k in ("daily","minutes","orders","fills"):
                frame = pd.DataFrame(dict(day=[FIRST]))
                if k in ("orders","fills"):
                    frame = pd.DataFrame(dict(date=[pd.Timestamp(FIRST)],code=["000001"],qty=[100]))
                frames[k] = frame
                frame.to_csv(path/(k+".csv"),index=False)
            verify(frames,path)
            frames["fills"].loc[0,"qty"] = 200
            with self.assertRaises(AssertionError):
                verify(frames,path)


if __name__=="__main__":
    unittest.main()
