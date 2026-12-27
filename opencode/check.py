"""Print only service availability, model IDs and coarse provider diagnostics."""
import json, pathlib, http.client
path=pathlib.Path('/etc/yajarvis-research.json')
if not path.is_file():
    print('No saved Research Bot configuration');raise SystemExit
cfg=json.loads(path.read_text())
print('Configuration:',{k:bool(cfg.get(k)) for k in ('telegram','owner','group','model_key','web_key','tavily','poll','build','token')})
print('Default:',cfg.get('default'),'Models:',cfg.get('models'))
key=cfg.get('keys',{}).get('sol') or cfg.get('model_key')
if key:
    try:
        conn=http.client.HTTPSConnection('router.cheap',timeout=12)
        conn.request('GET','/v1/models',headers={'Authorization':'Bearer '+key})
        r=conn.getresponse();print('RouterCheap catalog',r.status)
        if r.status==200:
            print('Sol 6.2 in catalog:',any(x['id']=='gpt-6.2-sol' for x in json.load(r)['data']))
    except Exception as exc:print('RouterCheap:',type(exc).__name__)
if cfg.get('telegram'):
    try:
        conn=http.client.HTTPSConnection('api.telegram.org',timeout=10)
        conn.request('GET','/bot'+cfg['telegram']+'/getMe')
        r=conn.getresponse();print('Telegram getMe',r.status)
    except Exception as exc: print('Telegram:',type(exc).__name__)
