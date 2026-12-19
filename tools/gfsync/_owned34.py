import sys,os,copy
sys.path.insert(0,'mockserver');import player_state as p,proto_schema as proto,mock_ws
u='__selfcheck34_owned__';path=p._save_path(u)
for ext in ('','.bak'):
 if os.path.exists(path+ext):os.remove(path+ext)
st=copy.deepcopy(p.load_player('shj_selfcheck'));st['uid']=u;st['artifact_state']={'owned':['12900101'],'levels':{'12900101':1},'active_id':'12900101'};p.save_player(u,st);s=type('S',(),{'uid':u})()
def call(m,q={}):return {mm:proto.decode_by_id(mm,b) for _,mm,b in mock_ws.HANDLERS[m](s,proto.encode_by_id(m,q))}
print('own start',p.load_player(u)['teams']['1']['combat'],p.load_player(u)['shenqi'].get('active_id'))
call(17204,{'form':1,'form_list':{'form_list':[{'key':1,'value':12900101}],'form_id':1}});print('own after17204',p.load_player(u)['teams']['1']['combat'],p.load_player(u)['shenqi'].get('team'),p.load_player(u)['shenqi'].get('active_id'))
call(17210,{'team':1,'form_id':1});print('own after17210',p.load_player(u)['teams']['1']['combat'],p.load_player(u)['shenqi'].get('active_id'))
for ext in ('','.bak'):
 if os.path.exists(path+ext):os.remove(path+ext)
