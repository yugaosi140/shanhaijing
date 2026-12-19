"""2026 activity business regressions. Uses disposable player saves only."""
from __future__ import annotations
import copy, os, sys, time, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import config_loader, player_state, proto_schema, mock_ws
from handlers import world_init_handlers as wh, mail_welfare_handlers as mh


class _Sess:
    def __init__(self, uid): self.uid = uid


class NewMonthCard2026Tests(unittest.TestCase):
    """Actual recharge response + 11102 / 11103 roundtrips, using the same handlers the WS server serves."""
    UID = 'zz_activity_new_month_cases'
    def setUp(self):
        self.cleanup()
        self.meta = player_state.load_player(self.UID)
        player_state.save_player(self.UID, self.meta)
    def tearDown(self):
        self.cleanup()
    def cleanup(self):
        for suffix in ('', '.bak'):
            path = Path(player_state._save_path(self.UID) + suffix)
            if path.exists(): path.unlink()
    def _call(self, req_id, obj):
        body = proto_schema.encode_by_id(req_id, obj)
        return [proto_schema.decode_by_id(out_id, out) for _, out_id, out in mock_ws.HANDLERS[req_id](_Sess(self.UID), body)]
    def _state(self):
        return player_state.load_player(self.UID)
    def _pay(self, cid):
        return self._call(11002, {'id': cid})
    def _info(self, aid):
        return self._call(11102, {'id': aid, 'main_id': 990000, 'params': '1'})
    def _claim(self, aid):
        return self._call(11103, {'id': aid, 'main_id': 990000, 'infos':[{'key':'get','value':'1'}]})
    def _held(self, st, cid):
        c = cid if isinstance(cid, str) else str(cid)
        return int((st.get('currencies') or {}).get(c, 0) or 0) + sum(int(it.get('count',0) or 0) for it in (st.get('bag') or []) if str(it.get('cid'))==c and not it.get('cuid'))
    def _flag(self, rolekv, name):
        for k, v in rolekv:
            if k == name: return int(v)
        self.fail(f'missing {name} role flag')
    def test_01_no_purchase_no_claim_and_independent_cards(self):
        for aid in (9900210, 9900211):
            pkt = self._info(aid)[0]
            self.assertEqual(pkt['id'], aid)
            self.assertEqual({kv['key']:kv['value'] for kv in pkt['infos']}, {'buy':'0','state':'0','day':'30','gift':'0'})
            self.assertEqual(self._claim(aid)[0]['success'], 0)
        # The legacy cards' total can be high without activating either new card.
        before = copy.deepcopy(self._state())
        s = copy.deepcopy(before); s['welfare']['total_recharge_rmb'] = 5000
        self.assertEqual(wh._new_month_card_timestamps(s, 9900210, {})[0], 0)
        self.assertEqual(wh._new_month_card_timestamps(s, 9900211, {})[0], 0)
        # Weekly optional gift product never activates the main card.
        gift_pkt = self._pay(990021002)
        self.assertEqual(gift_pkt[0]['success'], 1)
        info = self._info(9900210)[0]
        self.assertEqual({kv['key']:kv['value'] for kv in info['infos']}, {'buy':'0','state':'0','day':'30','gift':'1'})
        self.assertEqual(self._claim(9900210)[0]['success'], 0)
        self.assertEqual(self._pay(990021002)[0]['success'], 0)
    def test_02_charge_activates_only_its_card_with_once_only_welcome(self):
        result = self._pay(990021001)
        self.assertEqual(result[0]['success'], 1)
        st = self._state()
        self.assertGreater(st['welfare']['new_month_cards']['9900210']['expires_ts'], time.time()+29*86400)
        self.assertNotIn('9900211', st['welfare']['new_month_cards'])
        # Welcome currency included in purchase, not reissued.
        # 9900210 has no extra first_award; rechargeConfig props are paid
        # contents, not an extra activation gift.
        self.assertEqual(st['welfare']['new_month_cards']['9900210']['first_award_claimed'], False)
        exp = self._held(st, 203000002)
        self.assertEqual(self._pay(990021001)[0]['success'], 0)
        self.assertEqual(self._held(self._state(), 203000002), exp)
        self.assertEqual(self._claim(9900211)[0]['success'], 0)
        info = self._info(9900210)[0]
        self.assertEqual({kv['key']:kv['value'] for kv in info['infos']}, {'buy':'1','state':'1','day':'30','gift':'0'})
        # Look at the real synchronous purchase pushes for the two new cards only.
        self.assertEqual(result[0]['success'], 1)
        pushed = [p for p in result if p.get('id') in (9900210, 9900211) and 'left_time' in p]
        self.assertTrue(any(p['id']==9900210 for p in pushed))
        flags = player_state.get_role_kv(self._state())
        self.assertEqual(self._flag(flags,'new_month'), 1)
        self.assertEqual(self._flag(flags,'new_super_month'), 0)

    def test_03_daily_reward_once_per_day_and_actual_config(self):
        self.assertEqual(self._pay(990021101)[0]['success'], 1)
        before = self._state()
        crystal = int(before.get('currencies', {}).get('200000003', 0))
        gems = self._held(before, 201000006)
        got = self._claim(9900211)
        self.assertEqual(got[0]['success'], 1)
        self.assertEqual(got[0]['id'], 9900211)
        after = self._state()
        self.assertEqual(int(after.get('currencies', {}).get('200000003', 0)), crystal+200)
        self.assertEqual(self._held(after, 201000006), gems+1)
        self.assertEqual(after['welfare']['new_month_cards']['9900211']['claimed_days'], 1)
        # The rendered response updates the 2026 UI without a manual reload.
        reply_infos = {kv['key']:kv['value'] for kv in got[0]['infos']}
        self.assertEqual(reply_infos['state'], '2')
        self.assertEqual(self._claim(9900211)[0]['success'], 0)
        self.assertEqual(self._state().get('currencies', {}).get('200000003', 0), crystal+200)
        # The other card is still unowned and its daily reward is still gated.
        self.assertEqual(self._claim(9900210)[0]['success'], 0)
        self.assertEqual(self._pay(990021101)[0]['success'], 0)
        # Payment callback during a later charge must not clear today's redeemed flag.
        self.assertEqual(self._pay(990021001)[0]['success'], 1)
        self.assertEqual(self._claim(9900211)[0]['success'], 0)
        self.assertEqual({kv['key']:kv['value'] for kv in self._info(9900211)[0]['infos']}['state'], '2')
        # Include the later purchase of the other independent card before the
        # next-day balance comparison.
        self._pay(990021002)  # gift must not invalidate the saved active card
        crystal = int(self._state().get('currencies', {}).get('200000003', 0))
        # On a later date same persisted entitlement becomes claimable again; no
        # currency is altered by this read.
        st = self._state(); st['welfare']['new_month_cards']['9900211']['last_claim_date'] = '2000-01-01'
        player_state.save_player(self.UID, st)
        self.assertEqual({kv['key']:kv['value'] for kv in self._info(9900211)[0]['infos']}['state'], '1')
        self.assertEqual(self._claim(9900211)[0]['success'], 1)
        self.assertEqual(self._state().get('currencies', {}).get('200000003', 0), crystal+200)
        # Expired saved entitlement is blocked and not claimable via old paid key.
        st = self._state(); st['welfare']['new_month_cards']['9900211']['expires_ts'] = int(time.time()) - 5
        st['welfare']['new_month_cards']['9900211']['last_claim_date']='2000-01-01'
        player_state.save_player(self.UID, st)
        pkt = self._info(9900211)[0]
        self.assertEqual({kv['key']:kv['value'] for kv in pkt['infos']}['buy'], '0')
        self.assertEqual(pkt['left_time'], 0)
        self.assertEqual(self._claim(9900211)[0]['success'], 0)
        self.assertEqual(self._flag(player_state.get_role_kv(self._state()),'new_super_month'), 0)


class LimitedHatch2026Tests(unittest.TestCase):
    """2026 hatchery is an independent weighted pool with its own pity state."""
    AI = 9010101
    UID = 'zz_activity_hatch_2026_cases'
    def setUp(self): self.cleanup(); self.meta=player_state.load_player(self.UID); player_state.save_player(self.UID, self.meta)
    def tearDown(self): self.cleanup()
    def cleanup(self):
        for sfx in ('', '.bak'):
            pp=Path(player_state._save_path(self.UID)+sfx)
            if pp.exists(): pp.unlink()
    def _claim(self, aid): return self._call(11103, {'id':aid,'main_id':9910001,'infos':[{'key':'get','value':'1'}]})
    def _info(self, aid): return self._call(11102, {'id':aid,'main_id':990000,'params':'1'})[0]
    def _start_hatch(self, materials=2, diamonds=2000, free=43200):
        st=self._state(); st['currencies']['200000003']=diamonds
        player_state._add_award_to_state(st, 203001001, materials)
        if materials: self.assertGreaterEqual(self._held(st, 203001001), materials)
        st.setdefault('tasks',{}).setdefault('theme_recruit',{})[str(self.AI)]={
            'award_pro':0,'award_step':0,'up_num':150,'free_time':43200 if free else 0,'show_hero':0,'pity4':0,'pity5':0,
        }
        player_state.save_player(self.UID,st); return st
    def _draw(self): return self._claim(self.AI)[0] if False else self._call(11103, {'id':self.AI,'main_id':9910001,'infos':[{'key':'recruit','value':'1'}]})[0]
    def _cids(self): return [int(p['cid']) for p in self._state().get('partners', [])]
    def _call(self, req_id, obj):
        body=proto_schema.encode_by_id(req_id, obj)
        return [proto_schema.decode_by_id(out_id, out) for _,out_id,out in mock_ws.HANDLERS[req_id](_Sess(self.UID), body)]
    def _state(self): return player_state.load_player(self.UID)
    def _held(self, st, cid):
        c=str(cid); return int((st.get('currencies') or {}).get(c,0) or 0)+sum(int(i.get('count',0) or 0) for i in (st.get('bag') or []) if str(i.get('cid'))==c and not i.get('cuid'))
    def _info(self, aid=None): return self._call(11102, {'id':aid or self.AI,'main_id':9910001,'params':'1'})[0]
    def test_04_2026_weighted_pool_and_once_only_cost(self):
        row=config_loader.get_table('activityConfig')[str(self.AI)]
        all_cids={int(x) for x in row['usual_award']+row['guaranteed_4_award']+row['guaranteed_5_award']+row['mustbe_award']}
        self._start_hatch(materials=1,diamonds=2000,free=43200)
        # A paid draw does not replace the explicit free-draw offer. First use
        # normal paid cost, then use the saved free offer without another deduction.
        before=self._state(); paid=self._draw(); self.assertEqual(paid['success'],1)
        paid_infos={v['key']:v['value'] for v in paid['infos']}
        paid_up=int(paid_infos['upNum'])
        after=self._state(); self.assertEqual(self._held(after,203001001),0); self.assertEqual(after['currencies']['200000003'],2000)
        self.assertEqual(self._held(before,203001001),1)
        self.assertNotIn('free_time_end',after['tasks']['theme_recruit'][str(self.AI)])
        self.assertEqual(after['tasks']['theme_recruit'][str(self.AI)]['free_time'],43200)
        st=after; st['currencies']['203001001']=0; st['currencies']['200000003']=2000
        # Transition cooldown -> ready (free_time=0) so the free offer triggers cleanly without diamond cost
        st['tasks']['theme_recruit'][str(self.AI)]['free_time']=0
        player_state.save_player(self.UID,st)
        got=self._draw(); self.assertEqual(got['success'],1)
        infos={v['key']:v['value'] for v in got['infos']}
        draws=infos['result'].split('#'); self.assertEqual(len(draws),1)
        self.assertIn(int(draws[0]),all_cids)
        after2=self._state()
        self.assertEqual(len(self._cids()),len(before.get('partners', []))+2)
        self.assertEqual(self._held(after2, 203001001),0)
        self.assertEqual(after2['currencies']['200000003'],2000)
        after=after2
        up_set={int(x) for x in row['mustbe_award']}
        expected_up=150 if int(draws[0]) in up_set else max(1, paid_up - 1)
        self.assertEqual(infos['upNum'],str(expected_up))
        # Paid draw chooses configured diamonds when material balance failed,
        # not feeding a new result before checking funds.
        row=config_loader.get_table('activityConfig')[str(self.AI)]
        self.assertEqual(int(after['currencies']['200000003']),2000)
        got2=self._draw(); self.assertEqual(got2['success'],1); after2=self._state()
        self.assertEqual(after2['currencies']['200000003'],2000-int(row['diamond_cost_1'][1]))
        self.assertEqual(self._held(after2, 203001001),0)
    def test_05_no_funds_no_results_or_state_change_and_no_permafree(self):
        self._start_hatch(materials=0,diamonds=0,free=43200)
        before=self._state(); got=self._draw(); after=self._state()
        self.assertEqual(got['success'],0)
        self.assertFalse(any(kv['key']=='result' for kv in got.get('infos', [])))
        self.assertEqual(len(after.get('partners',[])), len(before.get('partners',[])))
        self.assertEqual(self._held(after, 203001001), 0)
        self.assertEqual(self._held(before, 203001001), 0)
        self.assertEqual(after.get('currencies',{}), before.get('currencies',{}))
        self.assertEqual(after.get('bag',[]), before.get('bag',[]))
        self.assertEqual(after['tasks']['theme_recruit'][str(self.AI)]['award_pro'],0)
        self.assertEqual(after['tasks']['theme_recruit'][str(self.AI)]['free_time'], 43200)
        self.assertEqual(after['tasks']['theme_recruit'][str(self.AI)]['up_num'],150)
    def test_06_up_guarantee_150_and_actual_config_limit(self):
        row=config_loader.get_table('activityConfig')[str(self.AI)]; up={int(x) for x in row['mustbe_award']}
        self._start_hatch(materials=0,diamonds=0,free=0)
        st=self._state(); st['tasks']['theme_recruit'][str(self.AI)]['up_num']=1
        player_state.save_player(self.UID, st)
        before=self._state(); got=self._draw(); after=self._state()
        self.assertEqual(got['success'],1)
        result={v['key']:v['value'] for v in got['infos']}['result']; self.assertIn(int(result), up)
        self.assertEqual({v['key']:v['value'] for v in got['infos']}['upNum'],str(row['mustbe_number']))
        self.assertEqual(after['currencies']['200000003'],0)
    def test_07_ten_draw_all_real_cids_charged_once(self):
        self._start_hatch(materials=10,diamonds=0,free=0)
        before=self._state(); got=self._call(11103, {'id':self.AI,'main_id':9910001,'infos':[{'key':'recruit','value':'10'}]})[0]
        self.assertEqual(got['success'],1)
        infos={v['key']:v['value'] for v in got['infos']}
        draws=[int(x) for x in infos['result'].split('#')]
        self.assertEqual(len(draws),10)
        cfg=config_loader.get_table('partnerConfig'); self.assertTrue(all(str(x) in cfg for x in draws))
        self.assertEqual(len(self._cids()),len(before.get('partners', []))+10)
        self.assertEqual(self._held(self._state(), 203001001),0)
        up_hits=[idx for idx, cid in enumerate(draws) if cid == 12050405]
        expected_10_up = 150 - (9 - up_hits[-1]) if up_hits else 140
        self.assertEqual(infos['upNum'], str(expected_10_up))
    def test_08_milestone_requires_real_draw_count_not_free_claim(self):
        self._start_hatch(materials=0,diamonds=0,free=0)
        self.assertEqual(self._call(11103,{'id':self.AI,'main_id':9910001,'infos':[{'key':'get','value':'30'}]})[0]['success'],0)
        # Simulate just under full config threshold; no award should be produced.
        st=self._state();st['tasks']['theme_recruit'][str(self.AI)]['award_pro']=29;player_state.save_player(self.UID,st)
        self.assertEqual(self._call(11103,{'id':self.AI,'main_id':9910001,'infos':[{'key':'get','value':'30'}]})[0]['success'],0)
        st['tasks']['theme_recruit'][str(self.AI)]['award_pro']=30;player_state.save_player(self.UID,st)
        got=self._call(11103,{'id':self.AI,'main_id':9910001,'infos':[{'key':'get','value':'30'}]})[0]
        self.assertEqual(got['success'],1)
        self.assertEqual(self._call(11103,{'id':self.AI,'main_id':9910001,'infos':[{'key':'get','value':'30'}]})[0]['success'],0)

class LimitedHatchRegressionFollowup(LimitedHatch2026Tests):
    def test_09_free_cooldown_uses_real_time_and_expires(self):
        self._start_hatch(materials=0,diamonds=0,free=0)
        st=self._state();st['tasks']['theme_recruit'][str(self.AI)]['up_num']=1;player_state.save_player(self.UID,st)
        self.assertEqual(next(v for v in self._info()['infos'] if v['key']=='freeTime')['value'],'0')
        got=self._draw(); self.assertEqual(got['success'],1)
        row=next(v for v in self._info()['infos'] if v['key']=='freeTime'); self.assertTrue(0 < int(row['value']) <= 43200)
        st=self._state(); self.assertIn('free_time_end',st['tasks']['theme_recruit'][str(self.AI)])
        st['tasks']['theme_recruit'][str(self.AI)]['free_time_end']=int(time.time())-1; st['tasks']['theme_recruit'][str(self.AI)]['free_time']=0; player_state.save_player(self.UID,st)
        self.assertEqual(next(v for v in self._info()['infos'] if v['key']=='freeTime')['value'],'0')
        got2=self._draw();self.assertEqual(got2['success'],1)
            
if __name__ == '__main__':
    unittest.main(verbosity=2)
