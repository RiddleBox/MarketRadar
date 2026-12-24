import unittest
from monthly_trend_replay import weights,path,summary
class Replay(unittest.TestCase):
 def test_future_price_cannot_change_current_or_prior_choice(self):
    rows=[(i,.01,0.) for i in range(25)]; a=weights(rows,2)
    b=rows.copy(); b[18]=(18,-.90,0)
    self.assertEqual(a[:20],weights(b,2)[:20])
    self.assertNotEqual(a[20],weights(b,2)[20])
 def test_lag1_is_not_same_bar(self):
    rows=[(i,.01,0) for i in range(25)]; a=weights(rows,1)
    rows[18]=(18,-.50,0); self.assertEqual(a[:19],weights(rows,1)[:19]);self.assertNotEqual(a[19],weights(rows,1)[19])
 def test_warmup_equality(self):
    self.assertEqual(weights([(x,0,0) for x in range(20)],2),[None]*11+[0.]*9)
 def test_costs_include_entry_exit(self):
    rs=[(200701,.20,.01),(200702,.10,.01)]
    a,t,_=path(rs,[1,1],(200701,200702),10)
    self.assertAlmostEqual((1+a[0])*(1+a[1]),1.2*1.1*.999**2); self.assertAlmostEqual(sum(t),2)
 def test_cash_equals_rf_with_no_turnover(self):
    ret,t,_=path([(200701,-.40,.01),(200702,-.10,.02)],[0.,0.],(200701,200702),50)
    self.assertAlmostEqual(ret[0],.01);self.assertAlmostEqual(ret[1],.02);self.assertEqual(sum(t),0)
 def test_initial_peak_counted(self):
    self.assertAlmostEqual(summary(([-.1,0],[0,0],[0,0]))["max_drawdown_pct"],-10.)
 def test_mixed_weight_drift_turnover(self):
    _,t,_=path([(200701,1.,0.),(200702,0.,0.)],[.5,.5],(200701,200702),0)
    self.assertAlmostEqual(sum(t),.5+abs(2/3-.5)+.5)
 def test_missing_or_bad_weights_not_allowed(self):
    with self.assertRaises(ValueError): path([(200701,0.,0.)],[None],(200701,200701),10)
if __name__=="__main__": unittest.main()
