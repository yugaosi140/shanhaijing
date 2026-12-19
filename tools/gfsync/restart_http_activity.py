import os,subprocess,sys,time
r=os.getcwd(); env=os.environ.copy(); env['SHJ_ALLOW_UPSTREAM']='1'
for k in list(env):
 if k.lower() in ('http_proxy','https_proxy','all_proxy','no_proxy'): env.pop(k,None)
# Verify the exact process before replacing; preserve WS on 8811.
import psutil
for pr in psutil.process_iter(['pid','cmdline']):
 if pr.info['cmdline'] and any('mock_center.py' in s for s in pr.info['cmdline']) and '--port' in pr.info['cmdline'] and pr.info['cmdline'][pr.info['cmdline'].index('--port')+1]=='8810':
  print('replacing old parent',pr.pid); pr.terminate()
  try: pr.wait(4)
  except: pr.kill()
time.sleep(.5)
fo=open(os.path.join(r,'mockserver','center_out.log'),'ab'); fe=open(os.path.join(r,'mockserver','center_err.log'),'ab')
p=subprocess.Popen([sys.executable,'-u',os.path.join(r,'mockserver','mock_center.py'),'--host','127.0.0.1','--port','8810','--ws-port','8811','--allow-upstream'],cwd=r,env=env,stdin=subprocess.DEVNULL,stdout=fo,stderr=fe,close_fds=True,creationflags=subprocess.CREATE_NEW_PROCESS_GROUP|subprocess.DETACHED_PROCESS)
print('new http pid',p.pid); time.sleep(1.2); print('alive',p.poll() is None)
