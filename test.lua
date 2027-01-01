local calls={}
jarvis={settings={ip='10.8.0.1',token='test',owner='Анна',model='Luna',depth='Подробно',build=true},
  norm=function(t)return t end,status=function()end,json={decode=function(t)return t end,encode=function(t)return t end},
  fetch=function(url,opts)
    assert(url=='http://10.8.0.1:18766/v1/request' and opts.headers.Authorization=='Bearer test')
    calls[#calls+1]=opts.body;return {ok=true,status=200,body={message='ok',id='test1'}}
  end}
local p=dofile('main.lua')
local closed=0
jarvis.dialog={close=function(options) assert(options==nil);closed=closed+1 end}
jarvis.normalize=function(t)
  return (t:gsub('Исследуй','исследуй'):gsub('Разработай','разработай'):gsub('[,.:!?]',' '):gsub('%s+',' '):gsub('^Джарвис ',''):gsub('%s+$',''))
end
local ctx={speaker={confident=true,name='Анна'}}
assert(p.command('музыка')==nil and p.command('исследуй солнце'):find('владельца') and #calls==0)
assert(p.command('исследуй через сол северные сияния в беседу',ctx)=='ok')
assert(calls[1].topic=='северные сияния' and calls[1].target=='group' and calls[1].model=='sol' and calls[1].depth==5 and not calls[1].build)
assert(p.command('разработай калькулятор в личку',ctx)=='ok')
assert(calls[2].topic=='калькулятор' and calls[2].target=='dm' and calls[2].build)
assert(p.command('статус исследования',ctx)=='ok' and calls[3].id=='test1')
assert(closed==2)
assert(p.panel_action({action='research'}).prompt.step=='topic')
assert(p.command('расскажи про слово исследуй',ctx)==nil)
assert(p.command('исследуйте море',ctx)==nil)
assert(p.command('Исследуй!',ctx):find('Повторите'))
assert(p.command('Разработай через сол в личку',ctx):find('Повторите'))
local req={source='assistant',phrase='исследуй',text='Джарвис, Исследуй: через сол причины приливов в группу.'}
assert(p.voice_command(req).status=='declined' and #calls==3)
req.speaker={confident=true,name='Другой'}
assert(p.voice_command(req).answer:find('владельца') and #calls==3)
req.speaker=ctx.speaker
assert(p.voice_command(req).answer=='ok' and #calls==4)
assert(calls[4].topic=='причины приливов' and calls[4].model=='sol' and calls[4].target=='group')
local long=string.rep('условие ',150)..'и обязательно сохрани результат'
req.phrase='разработай';req.text='Разработай, пожалуйста, '..long..' в личку'
assert(p.voice_command(req).answer=='ok' and calls[5].topic==long and calls[5].op=='develop')
req.text='исследуй ошибку';assert(p.voice_command(req).status=='declined')
assert(p.command('разработай '..string.rep('а',1800),ctx):find('3500'))
jarvis.settings.owner='';req.speaker=nil;req.text='разработай калькулятор'
assert(p.voice_command(req).answer=='ok' and calls[6].topic=='калькулятор')
assert(closed==5)
assert(p.panel_action({action='research',step='topic',value='тест'}).message=='ok' and closed==5)
local fetch=jarvis.fetch
jarvis.fetch=function() return {ok=false,status=400,body={message='Занято'}} end
assert(p.command('исследуй тест',ctx)=='Занято' and closed==5)
jarvis.fetch=fetch
local expire={}
local cancelled={}
jarvis.timers={after=function(ms,fn) assert(ms==180000);expire[#expire+1]=fn;return #expire end,
  cancel=function(id) cancelled[id]=true end}
assert(p.command('исследуй по частям сравни два варианта',ctx):find('Записал'))
assert(p.command('исследуй дальше чужая фраза',{speaker={name='Иван',confident=true}}):find('предыдущую'))
assert(p.command('какая погода',ctx)==nil)
assert(p.command('исследуй дальше и назови риски в личку',ctx):find('Записал'))
expire[1]();assert(#calls==7 and closed==5 and cancelled[1])
assert(p.command('исследуй отправляй',ctx)=='ok' and calls[8].topic=='сравни два варианта и назови риски' and closed==6)
assert(p.command('исследуй отправляй',ctx):find('Нет активной'))
p.command('разработай по частям тест',ctx);expire[#expire]()
assert(p.command('разработай отправляй',ctx):find('Нет активной'))
for _,bad in ipairs({'10.0.0.1@outside','127.0.0.1','192.168.1.999','172.32.0.1','10.0.0.1:443'}) do
  jarvis.settings.ip=bad;assert(p.panel_action({action='check'}).message:find('адрес'))
end
assert(#calls==8)
print('PASS: routing, voice restriction, target, model, status, server address')
