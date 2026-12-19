import asyncio
from playwright.async_api import async_playwright
CHROME=r'C:\Program Files\Google\Chrome\Application\chrome.exe'
async def main():
 async with async_playwright() as pw:
  b=await pw.chromium.launch(executable_path=CHROME,headless=True,args=['--enable-webgl','--ignore-gpu-blocklist','--no-sandbox'])
  p=await b.new_page(viewport={'width':720,'height':1280}); logs=[]; p.on('console',lambda m:logs.append(m.text[:600])); errs=[]; p.on('pageerror',lambda e:errs.append(str(e)[:200])); bad=[]; p.on('response',lambda r:bad.append((r.status,r.url[:120])) if r.status>=400 else None)
  await p.goto('http://127.0.0.1:8810/index_nav.html?yyplat=junhai&appFlag=1&uid=shjtest',wait_until='domcontentloaded',timeout=30000)
  for i in range(180):
   done=await p.evaluate('(function(){return !!(window.Config&&Config.configMap&&Config.configMap.__shj2026Compat)})()')
   if done: break
   await p.wait_for_timeout(100)
  info=[]
  for cid,name in [(12102001,'克苏恩'),(12050304,'白无常'),(12101201,'灵龙'),(12101801,'忒弥斯'),(12101601,'仙鹤'),(12101401,'魔狮'),(12060105,'伏羲'),(12060305,'盘古'),(12044605,'黄帝'),(12060905,'破坏之神')]:
   await p.evaluate('(function(){ModuleManager.instance.close(ModuleConst.TUJIAN_PARTNER_INFO_PAGE);ModuleManager.instance.open(ModuleConst.TUJIAN_PARTNER_INFO_PAGE,{cid:%d});})()'%cid); await p.wait_for_timeout(1450)
   r=await p.evaluate('''(function(){var t=ModuleManager.instance.getOpenView(ModuleConst.TUJIAN_PARTNER_INFO_PAGE);if(!t)return null;try{return {n:t.partnerVO.name,sl:t.partnerVO.skillList.map(x=>x.id),skin:t.partnerVO.skin,keys:Object.keys(t.partnerVO).length}}catch(e){return {e:String(e)}}})()'''); info.append((cid,name,r)); print(name,str(r)[:200],flush=True)
   await p.screenshot(path='tools/gfsync/verify_global_%s.png'%name)
  # return main city
  await p.evaluate('ModuleManager.instance.close(ModuleConst.TUJIAN_PARTNER_INFO_PAGE)'); await p.wait_for_timeout(1000); await p.screenshot(path='tools/gfsync/verify_global_city.png')
  print('errors:',errs[:8]); print('console warnings', [x for x in logs if '2026 compat' in x][:10]); print('bad',bad[:5]);
  import json
  from pathlib import Path
  Path('tools/gfsync/verify_global_2026.json').write_text(json.dumps({'items':info,'errors':errs,'bad':bad,'warnings':[x for x in logs if '2026 compat' in x]},ensure_ascii=False,indent=2),'utf-8')
  await b.close()
asyncio.run(main())
