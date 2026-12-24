import unittest
import numpy as np
import intraday_reversal as m

def fixture(start=-m.EXIT,stop=4*m.STEP):
    b=m.Bars.empty(start,stop);b.op[:]=100;b.close[:]=100;b.vol[:]=1;b.valid[:]=True
    return b

class ReplayTests(unittest.TestCase):
    def test_signal_exact_close_boundaries_and_future_invariance(self):
        b=fixture();b.close[b.idx(-m.EXIT)]=100;b.close[b.idx(-60)]=90
        s=m.slots(b,0,3*m.STEP)
        self.assertAlmostEqual(s[0][1],-.1)
        b.close[b.idx(0):]=1e6;b.op[b.idx(60)]=1
        self.assertAlmostEqual(m.slots(b,0,3*m.STEP)[0][1],s[0][1])
    def test_missing_signal_window_not_forward_filled(self):
        b=fixture();b.valid[b.idx(-120)]=False
        self.assertIsNone(m.slots(b,0,3*m.STEP)[0][1])
    def test_zero_volume_signal_endpoint_blocks(self):
        b=fixture();b.vol[b.idx(-60)]=0
        self.assertIsNone(m.slots(b,0,3*m.STEP)[0][1])
    def test_latency_and_roundtrip_cost(self):
        b=fixture();b.op[b.idx(0)]=50;b.op[b.idx(60)]=100;b.op[b.idx(m.EXIT)]=110
        rows,a=m.execute(b,[(0,-.1)],b.stop,lambda t,s:True)
        self.assertEqual(rows[0]['entry'],60);self.assertEqual(rows[0]['exit'],7260)
        self.assertAlmostEqual(rows[0]['gross_return'],.1)
        self.assertAlmostEqual(m.trade_net(.1,35),1.1*.9965**2-1)
    def test_no_trade_on_zero_entry(self):
        b=fixture();b.vol[b.idx(60)]=0
        rows,a=m.execute(b,[(0,-.1)],b.stop,lambda t,s:True)
        self.assertEqual(rows,[]);self.assertEqual(a['entry_unavailable'],1)
    def test_delayed_exit_overlap_not_double_allocated(self):
        b=fixture();b.vol[b.idx(m.EXIT)]=0
        rows,a=m.execute(b,[(0,-.1),(m.STEP,-.1)],b.stop,lambda t,s:True)
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['exit'],m.EXIT+60)
        self.assertEqual(a['prior_delayed_exit_overlap'],1);self.assertEqual(a['delayed_exits'],1)
    def test_unresolved_exit_reported(self):
        b=fixture();b.vol[b.idx(m.EXIT):]=0
        rows,a=m.execute(b,[(0,-.1)],b.stop,lambda t,s:True)
        self.assertEqual(a['unresolved_exits'],1);self.assertEqual(rows,[])
    def test_horizon_no_end_crossing(self):
        b=fixture(); choices=m.slots(b,0,2*m.STEP)
        self.assertEqual(len(choices),1);self.assertLess(choices[-1][0]+m.EXIT,2*m.STEP)
    def test_marked_dd_can_exceed_flat_exit_drawdown(self):
        b=fixture();b.close[b.idx(600)]=60
        rows,a=m.execute(b,[(0,-.1)],b.stop,lambda t,s:True)
        r=m.summarize(b,rows,0,b.stop,0)
        self.assertAlmostEqual(r['exit_equity_drawdown'],0)
        self.assertAlmostEqual(r['marked_drawdown'],-.4)
    def test_random_slot_hash_reproducible(self):
        a=[m.coin(i*m.STEP,.1) for i in range(90)]
        self.assertEqual(a,[m.coin(i*m.STEP,.1) for i in range(90)])
        self.assertFalse(m.coin(0,0));self.assertTrue(m.coin(0,1))
    def test_week_bootstrap_zero_paired_difference(self):
        rows=[{'entry':60,'gross_return':.1},{'entry':7*86400+60,'gross_return':-.05}]
        v=m.weekly_interval(rows,rows,0,14*86400,draws=100)
        self.assertEqual(v['paired_reversal_minus_random_net_mean_bps_interval'],[0.0,0.0])

if __name__=='__main__':unittest.main()
