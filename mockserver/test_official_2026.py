"""2026 official-config compatibility tests (not tied to 2020 expected constants)."""
from __future__ import annotations
import json, os, re, subprocess, sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent
WORKSPACE=ROOT.parent
sys.path.insert(0, str(ROOT))
import config_loader, mock_center
class Official2026CompatibilityTests(unittest.TestCase):
    def test_01_served_config_is_full_2026(self):
        from urllib.request import urlopen
        with urlopen('http://127.0.0.1:8810/api/Plat/getIpPort', timeout=10) as r: g=json.load(r)['data']
        self.assertEqual(g['client_version_code'], '27.0.0.265060_11161552')
        self.assertEqual(g['config_version_code'], '27.0.0.261853_12071837')
        self.assertEqual(g['resource_version_code'], '20.2.0_240283_202503031800')
        t=config_loader.get_table('partnerConfig')
        self.assertGreaterEqual(len(t),2201)
        self.assertTrue(any(v.get('camp')==6 for v in t.values()))
    def test_02_legacy_fallback_skipped_for_2026_only(self):
        src=mock_center.INJECT_TEMPLATE
        self.assertIn("if(Config.initSuccess && Object.keys(Config.configMap).length >= 490",src)
        self.assertIn('else ensureFallbackConfigs();',src)
        self.assertIn('window.__shj2026InstallConfig',src)
        self.assertIn('window.__shj2026InstallPartnerVO',src)
        self.assertEqual(mock_center.OFFICIAL_2026_CLIENT_VER,'27.0.0.265060_11161552')
    def test_03_native_skill_and_skin_gaps_documented_not_fabricated(self):
        t=config_loader.get_table('partnerConfig'); s=config_loader.get_table('partnerSkinConfig'); skills=config_loader.get_table('skillConfig'); passive=config_loader.get_table('passiveSkillConfig')
        self.assertEqual(len(skills),3549)
        self.assertEqual(len(passive),5964)
        # Only assets supplied by the official tables are projected; no stat/skill values are created
        compat=(ROOT/'official_2026_compat.js').read_text('utf-8')
        self.assertIn('fateTransformConfig',compat)
        self.assertIn("skin_id:String(fate.bust||fate.res_id||owner.res_id)+'y'",compat)
        self.assertIn('skillList',compat)
        self.assertNotIn("spd_up",compat)
        self.assertIn('12102001',t)
        # Raw partnerSkinConfig lacks the five new fateTransform skin ids; the projection is frontend only.
        self.assertEqual(len(s),451)
        self.assertTrue(all(str(v.get('skin_id')) != '12102001y' for v in s.values() if isinstance(v,dict)))
        self.assertIn('/action2/12102001/12102001_full_stand_mc.json', json.loads((WORKSPACE/'tools'/'gfsync'/'official_2026'/'resmap.json').read_bytes()))
    def test_04_main_static_assets_immutable_alias(self):
        from urllib.request import Request,urlopen
        for path, ver in [('/js/main.min_35a9ab42.js','27.0.0.265060_11161552'),('/js_version/27.0.0.265060_11161552/main.min.js','27.0.0.265060_11161552')]:
            with urlopen(Request('http://127.0.0.1:8810'+path,headers={'Accept-Encoding':'gzip'}),timeout=10) as r:
                self.assertEqual(r.status,200); self.assertEqual(r.headers.get('Content-Encoding'),'gzip'); self.assertIn('max-age=31536000',r.headers.get('Cache-Control','')); self.assertTrue(r.headers.get('ETag'))
    def test_05_compat_script_parses_in_node(self):
        p=ROOT/'official_2026_compat.js'; r=subprocess.run(['node','--check',str(p)],capture_output=True,text=True); self.assertEqual(r.returncode,0,r.stderr)
if __name__=='__main__': unittest.main(verbosity=2)
