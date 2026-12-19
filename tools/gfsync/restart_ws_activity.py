import os,subprocess,sys,time,psutil
r=os.getcwd(); env=os.environ.copy(); env['SHJ_ALLOW_UPSTREAM']='1'
for k in list(env):
 if k.lower() in ('http_proxy','https_proxy','all_proxy','no_proxy'): env.pop(k,None)
prs=[q for q in psutil.process_iter(['pid','cmdline']) if q.info['cmdline'] and any(a.endswith('mock_ws.py') and not a.endswith('mock_ws_activity.py') for a in q.info['cmdline'])]
for pr in prs:
 print('old ws pid',pr.pid,'cmd',pr.cmdline()); pr.terminate();pr.wait(4)
time.sleep(.4)
log=open(r+'\\mockserver\\ws_stdout.log','ab'); err=open(r+'\\mockserver\\ws_err.log','ab')
p=subprocess.Popen([sys.executable,'-u',r+'\\mockserver\\mock_ws.py','--host','127.0.0.1','--port','8811'],cwd=r,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=err,close_fds=True,creationflags=subprocess.CREATE_NEW_PROCESS_GROUP|subprocess.DETACHED_PROCESS)
print('new ws pid',p.pid);time.sleep(1.5);print('alive',p.poll() is None)
