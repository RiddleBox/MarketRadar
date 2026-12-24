import unittest,copy
from snapshot_diff import init,poll,identity,material_hash,raw_hash,load_capture
def row(ndc='12345-001-01',availability='Limited availability',u='12/20/2026',kind='New',company='Supplier A',**extra):
    return {'generic_name':'Example generic','company_name':company,'package_ndc':ndc,'dosage_form':'Injection','availability':availability,'status':'Current','initial_posting_date':'12/18/2026','change_date':'','update_date':u,'update_type':kind,**extra}
def snap(rows,date='2026-12-24',lo='2026-12-17',hi='2026-12-23',suffix=''):
    return {'classification':'complete_snapshot_matching_rule_not_complete_event_history','observed_at_utc':date+'T12:00:00+00:00','snapshot_id':date+suffix,'export_date':date,'window_start':lo,'window_end':hi,'rows':rows}
def weekly(rows,date='2026-12-31',lo='2026-12-24',hi='2026-12-30'):
    return snap(rows,date,lo,hi)
class TestDiff(unittest.TestCase):
 def setUp(self):
    self.r=row()
    self.i=identity(self.r)[0]
    self.old,self.r0=init(snap([self.r]))
 def test_baseline_is_not_signal(self):
    self.assertEqual(self.r0['intake_candidate_count'],0)
    self.assertEqual(self.old['identities'][self.i]['identity_first_seen_utc'],'2026-12-24T12:00:00+00:00')
 def test_unchanged(self):
    n,r=poll(self.old,weekly([self.r]));self.assertEqual(r['intake_candidate_count'],0);self.assertFalse(r['events'])
    self.assertEqual(n['identities'][self.i]['identity_first_seen_utc'],self.old['identities'][self.i]['identity_first_seen_utc'])
 def test_reverified_non_material(self):
    q={**self.r,'update_type':'Reverified','update_date':'12/29/2026','contact_info':'changed'}
    n,r=poll(self.old,weekly([q]));self.assertEqual(r['event_counts'],{'metadata_or_reverified_only_no_signal':1});self.assertEqual(r['intake_candidate_count'],0)
    self.assertEqual(n['identities'][self.i]['raw_version_history'][raw_hash(q)]['first_seen_utc'],'2026-12-31T12:00:00+00:00')
 def test_cosmetic_not_change(self):
    q={**self.r,'availability':' LIMITED  availability '}
    self.assertEqual(material_hash(q),material_hash(self.r));self.assertEqual(poll(self.old,weekly([q]))[1]['intake_candidate_count'],0)
 def test_material_changed_despite_reverified_label(self):
    q={**self.r,'availability':'Unavailable','update_type':'Reverified','update_date':'12/29/2026'}
    n,r=poll(self.old,weekly([q]));self.assertEqual(r['intake_candidate_counts'],{'CURRENT_WINDOW':1});self.assertEqual(r['event_counts'],{'material_state_changed':1})
    self.assertEqual(n['identities'][self.i]['material_version_history'][material_hash(q)]['first_seen_utc'],'2026-12-31T12:00:00+00:00')
 def test_late_new(self):
    q=row(ndc='12345-002-01',u='12/20/2026')
    _,r=poll(self.old,weekly([self.r,q]));self.assertEqual(r['intake_candidate_counts'],{'LATE_DISCOVERY':1});self.assertEqual(r['candidates'][0]['first_observed_utc'],'2026-12-31T12:00:00+00:00')
 def test_future_pending_release_once(self):
    q=row(ndc='12345-002-01',u='12/31/2026')
    n,r=poll(self.old,weekly([self.r,q]));self.assertEqual(r['intake_candidate_count'],0)
    n2,r2=poll(n,weekly([self.r,q],'2027-01-07','2026-12-31','2027-01-06'));self.assertEqual(r2['intake_candidate_count'],1)
    self.assertEqual(r2['candidates'][0]['first_observed_utc'],'2026-12-31T12:00:00+00:00')
    n3,r3=poll(n2,weekly([self.r,q],'2027-01-14','2027-01-07','2027-01-13'));self.assertEqual(r3['intake_candidate_count'],0)
 def test_pending_superseded_no_double_signal(self):
    q=row(ndc='12345-002-01',u='12/31/2026')
    n,_=poll(self.old,weekly([self.r,q]))
    n2,r=poll(n,weekly([self.r,{**q,'availability':'Available','update_date':'01/04/2027'}],'2027-01-07','2026-12-31','2027-01-06'))
    self.assertEqual(r['intake_candidate_count'],1);self.assertEqual(r['event_counts']['pending_superseded'],1)
 def test_missing_unknown_and_return_not_recounted(self):
    n,r=poll(self.old,weekly([]));self.assertEqual(r['event_counts'],{'disappeared_unknown':1});self.assertEqual(r['intake_candidate_count'],0)
    self.assertFalse(n['identities'][self.i]['present']);self.assertEqual(n['identities'][self.i]['last_seen_utc'],'2026-12-24T12:00:00+00:00')
    n2,r2=poll(n,weekly([self.r],'2027-01-07','2026-12-31','2027-01-06'));self.assertEqual(r2['event_counts'],{'reappeared_unchanged':1});self.assertEqual(r2['intake_candidate_count'],0)
 def test_missing_not_repeated(self):
    n,r=poll(self.old,weekly([]))
    n2,r2=poll(n,weekly([],'2027-01-07','2026-12-31','2027-01-06'));self.assertFalse(r2['events'])
 def test_duplicate_material_safe(self):
    n,r=poll(self.old,weekly([self.r,self.r]));self.assertEqual(r['intake_candidate_count'],0)
 def test_conflicting_same_identity_quarantine(self):
    n,r=poll(self.old,weekly([self.r,{**self.r,'availability':'Available'}]));self.assertEqual(r['event_counts'],{'ambiguous_or_clarified_identity_quarantined':1});self.assertEqual(r['intake_candidate_count'],0)
 def test_incomplete_identity_quarantine(self):
    q=row(ndc='N/A')
    n,r=poll(self.old,weekly([self.r,q]));self.assertEqual(r['event_counts'],{'ambiguous_new_identity_quarantined':1});self.assertEqual(r['intake_candidate_count'],0)
 def test_out_of_order_rejected(self):
    with self.assertRaises(ValueError):poll(self.old,snap([self.r]))
 def test_export_lag_rejected(self):
    q=weekly([]);q['export_date']='2026-12-25'
    with self.assertRaises(ValueError):poll(self.old,q)
 def test_input_not_mutated(self):
    prior=copy.deepcopy(self.old);poll(self.old,weekly([]));self.assertEqual(prior,self.old)
 def test_reversion_new_transition_old_first_seen(self):
    q={**self.r,'availability':'Unavailable','update_date':'12/29/2026'}
    n,r=poll(self.old,weekly([q]))
    n2,r2=poll(n,weekly([{**self.r,'update_date':'01/02/2027'}],'2027-01-07','2026-12-31','2027-01-06'))
    self.assertEqual(r2['intake_candidate_count'],1)
    self.assertEqual(n2['identities'][self.i]['material_version_history'][material_hash(self.r)]['first_seen_utc'],'2026-12-24T12:00:00+00:00')
 def test_failed_capture_rejected(self):
    q=weekly([]);q['classification']='unavailable'
    with self.assertRaises(ValueError):poll(self.old,q)
 def test_all_unknown_dates_no_candidate(self):
    q=row(ndc='12345-002-01',initial_posting_date='',update_date='',change_date='')
    _,r=poll(self.old,weekly([self.r,q]));self.assertEqual(r['intake_candidate_count'],0);self.assertEqual(r['event_counts']['missing_source_dates_unknown'],1)
if __name__=='__main__': unittest.main()

