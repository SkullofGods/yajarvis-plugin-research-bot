local last
local draft
local function clearDraft()
  if draft and draft.timer then jarvis.timers.cancel(draft.timer) end
  draft=nil
end
local function trim(s) return type(s)=='string' and s:match('^%s*(.-)%s*$') or '' end
local function address(ip)
  local a,b,c,d=ip:match('^(%d+)%.(%d+)%.(%d+)%.(%d+)$')
  if not a then return end
  for _,n in ipairs({a,b,c,d}) do
    if #n>3 or tostring(tonumber(n))~=n or tonumber(n)>255 then return end
  end
  if a=='10' or a=='192' and b=='168' or a=='172' and tonumber(b)>=16 and tonumber(b)<=31 then
    return 'http://'..ip..':18766/v1/request'
  end
end
local function submit(op,topic,target,model,voice)
  local s=jarvis.settings
  local url=address(trim(s.ip))
  if not url or trim(s.token)=='' then return 'Настройте адрес и токен исследователя.' end
  if topic and (#topic>3500 or trim(topic)=='') then return 'Уточните задание, до 3500 байт.' end
  if op=='develop' and topic then
    topic=topic:gsub('си плюс плюс','C++'):gsub('си плюсах','C++'):gsub('си шарп','C#')
  end
  local data={op=op,topic=topic,target=target or (s.target=='В группу' and 'group' or 'dm'),
    model=model or ({Luna='luna',Sol='sol',Astra='astra'})[s.model] or 'default',
    depth=({['Кратко']=1,['Обычно']=3})[s.depth] or 5,build=op=='develop' and s.build==true,
    article=op=='research' and s.article==true,id=op=='status' and last or nil}
  local ok,r=pcall(jarvis.fetch,url,{method='POST',timeout_ms=3500,headers={Authorization='Bearer '..trim(s.token),
    ['Content-Type']='application/json'},body=jarvis.json.encode(data)})
  if not ok then return 'Сервер не ответил. Проверьте статус перед повтором.' end
  if r.status==403 then return 'Проверьте токен очереди и адрес колонки в VPN.' end
  local valid,obj=pcall(jarvis.json.decode,r.body)
  if not valid or type(obj)~='table' or type(obj.message)~='string' then return 'Неверный ответ сервера.' end
  if r.ok and obj.id and topic then
    last=obj.id
    -- The worker owns this job now. Finish the spoken acknowledgement, then
    -- stop listening. Panel actions must never close an unrelated dialogue.
    if voice and jarvis.dialog and jarvis.dialog.close then pcall(jarvis.dialog.close) end
  end
  jarvis.status(obj.message)
  return obj.message
end
local function command(text,ctx)
  if type(text)~='string' then return nil end
  text=trim(jarvis.normalize(text)):gsub('^пожалуйста%s+','')
  local op,topic
  for _,v in ipairs({{'исследуй','research'},{'разработай','develop'}}) do
    if text==v[1] or text:sub(1,#v[1]+1)==v[1]..' ' then op=v[2];topic=trim(text:sub(#v[1]+1)) end
  end
  if text=='статус исследования' or text=='статус разработки' then op='status' end
  if not op then return nil end
  local owner=trim(jarvis.settings.owner)
  local sp=ctx and ctx.speaker
  if owner~='' and (type(sp)~='table' or sp.confident~=true or (owner~=sp.id and jarvis.norm(owner)~=jarvis.norm(sp.name or ''))) then
    return 'Не удалось подтвердить голос владельца.'
  end
  if op=='status' then return submit(op) end
  topic=topic:gsub('^пожалуйста%s+','')
  -- Explicit multi-part dictation for stock cores with a short VAD window.
  -- Never capture an arbitrary next utterance or combine two speakers.
  local function prefix(word) return topic==word or topic:sub(1,#word+1)==word..' ' end
  if prefix('по частям') or (draft and (prefix('дальше') or topic=='отправляй' or topic=='отмена')) then
    local who=type(sp)=='table' and sp.confident==true and (trim(sp.id)~='' and sp.id or trim(sp.name))
    if not who or who=='' then return 'Для диктовки по частям нужно узнавание голоса.' end
    local first=prefix('по частям')
    if draft and (draft.who~=who or draft.op~=op) then return 'Завершите предыдущую диктовку.' end
    if topic=='отмена' then clearDraft();return 'Черновик удалён.' end
    if topic=='отправляй' then
      if draft.text=='' then return 'Сначала продиктуйте тему.' end
      topic=draft.text;clearDraft()
    else
      local part=trim(topic:sub(#(first and 'по частям' or 'дальше')+1))
      local text=trim((first and '' or draft.text)..' '..part)
      if #text>3500 then return 'Лимит диктовки. Последняя часть не добавлена.' end
      clearDraft()
      draft={who=who,op=op,text=text}
      local ticket={};draft.ticket=ticket
      draft.timer=jarvis.timers.after(180000,function() if draft and draft.ticket==ticket then draft=nil end end)
      local verb=op=='research' and 'исследуй' or 'разработай'
      return first and ('Записал. Скажите «'..verb..' дальше» или «'..verb..' отправляй».') or 'Записал.'
    end
  elseif topic=='отправляй' or topic=='отмена' or prefix('дальше') then
    return 'Нет активной диктовки. Начните со слов «по частям».'
  end
  local target,model
  for _,v in ipairs({{'в группу','group'},{'в беседу','group'},{'в личку','dm'}}) do
    if topic==v[1] then topic='';break end
    if topic:sub(-#v[1]-1)==' '..v[1] then target=v[2];topic=trim(topic:sub(1,-#v[1]-2));break end
  end
  for _,v in ipairs({{'луна','luna'},{'сол','sol'},{'астра','astra'}}) do
    local prefix='через '..v[1]..' '
    if topic==trim(prefix) then topic='';break end
    if topic:sub(1,#prefix)==prefix then model=v[2];topic=trim(topic:sub(#prefix+1));break end
  end
  if topic=='' or topic=='пожалуйста' then
    return op=='research' and 'Повторите «исследуй» вместе с темой.' or 'Повторите «разработай» вместе с заданием.'
  end
  return submit(op,topic,target,model,true)
end
local function voice_command(req)
  -- Старые ядра передают голос владельца только в обычный command(text, ctx).
  if type(req)~='table' or req.source~='assistant' or type(req.text)~='string'
      or (req.phrase~='исследуй' and req.phrase~='разработай')
      or (trim(jarvis.settings.owner)~='' and type(req.speaker)~='table') then
    return {status='declined'}
  end
  local text=jarvis.normalize(req.text)
  if text:match('^%S+')~=req.phrase then return {status='declined'} end
  if type(req.speaker)~='table' and (draft or text:find(' по частям',1,true)) then return {status='declined'} end
  return {status='handled',answer=command(text,req)}
end
return {command=command,voice_command=voice_command,configure=function() last=nil;clearDraft() end,panel_action=function(r)
  if r.action=='research' or r.action=='develop' then
    if r.step~='topic' then return {prompt={step='topic',type='text',label='Введите задание'}} end
    return {message=submit(r.action,trim(r.value))}
  end
  return {message=submit(r.action)}
end}
