local calls={}
jarvis={settings={ip='10.8.0.1',token='test',owner='Анна',model='Luna',depth='Подробно',build=true},
  norm=function(t)return t end,status=function()end,json={decode=function(t)return t end,encode=function(t)return t end},
  fetch=function(url,opts)
    assert(url=='http://10.8.0.1:18766/v1/request' and opts.headers.Authorization=='Bearer test')
    calls[#calls+1]=opts.body;return {ok=true,status=200,body={message='ok',id='test1'}}
  end}
local p=dofile('main.lua')
local ctx={speaker={confident=true,name='Анна'}}
assert(p.command('музыка')==nil and p.command('исследуй солнце'):find('владельца') and #calls==0)
assert(p.command('исследуй через сол северные сияния в беседу',ctx)=='ok')
assert(calls[1].topic=='северные сияния' and calls[1].target=='group' and calls[1].model=='sol' and calls[1].depth==5 and not calls[1].build)
assert(p.command('разработай калькулятор в личку',ctx)=='ok')
assert(calls[2].topic=='калькулятор' and calls[2].target=='dm' and calls[2].build)
assert(p.command('статус исследования',ctx)=='ok' and calls[3].id=='test1')
assert(p.panel_action({action='research'}).prompt.step=='topic')
for _,bad in ipairs({'10.0.0.1@outside','127.0.0.1','192.168.1.999','172.32.0.1','10.0.0.1:443'}) do
  jarvis.settings.ip=bad;assert(p.panel_action({action='check'}).message:find('адрес'))
end
assert(#calls==3)
print('PASS: routing, voice restriction, target, model, status, server address')
