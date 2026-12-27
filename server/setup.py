"""Run interactively on Linux. Never pass tokens as command-line parameters."""
import getpass
import ipaddress
import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from worker import Failure, MODELS, Telegram

CONFIG=Path('/etc/yajarvis-research.json')


def ask(label,default=''):
    return input(label+(' ['+str(default)+']' if default else '')+': ').strip() or str(default)


def secret(label,old=''):
    return getpass.getpass(label+(' (Enter — оставить)' if old else '')+': ').strip() or old


def network():
    vault=Path('/opt/yajarvis-voices')
    if (vault/'server.pub').exists() and (vault/'peer').exists():
        peer=(vault/'peer').read_text().strip()
        expected=(vault/'server.pub').read_text().strip()
        def out(*args):return subprocess.check_output(args,text=True,stderr=subprocess.DEVNULL).strip()
        containers=['']
        try:containers.extend(n for n in out('docker','ps','--format','{{.Names}}').splitlines() if 'wireguard' in n or 'awg' in n)
        except (OSError,subprocess.CalledProcessError):pass
        for name in containers:
            try:
                prefix=['docker','exec',name] if name else []
                fields=out(*prefix,'ip','-4','route','get',peer).split()
                dev=fields[fields.index('dev')+1];host=fields[fields.index('src')+1]
                if out(*prefix,'wg','show',dev,'public-key')==expected:
                    print('Найден WireGuard из хранилища голосов.')
                    return dict(container=name,device=dev,peer=peer,bind=host)
            except (OSError,ValueError,IndexError,subprocess.CalledProcessError):continue
    return dict(container=ask('Имя Docker-контейнера VPN (пусто — интерфейс хоста)'),device=ask('Интерфейс','wg0'),
                bind=ask('Внутренний IPv4 сервера'),peer=ask('IPv4 колонки в VPN'))


def configure():
    old=json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
    cfg=network()
    for key in ('bind','peer'):
        addr=ipaddress.IPv4Address(cfg[key])
        if not any(addr in ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')):
            raise Failure('Нужен внутренний IPv4')
    if cfg['peer']==cfg['bind']:raise Failure('Адреса должны различаться')
    if any(not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]*',v) for v in [cfg['device'],cfg['container'] or 'host']):
        raise Failure('Недопустимое имя интерфейса или контейнера')
    cfg['token']=old.get('token') or secrets.token_hex(32)
    cfg['telegram']=secret('Токен отдельного бота от @BotFather',old.get('telegram'))
    bot=Telegram(cfg['telegram'] or '')
    print('Подключён @'+bot.call('getMe',{})['username'])
    if bot.call('getWebhookInfo',{}).get('url'):raise Failure('У бота активен webhook. Создайте отдельного бота.')
    print('Отправьте /start боту лично, при желании также в группе. Затем нажмите Enter.')
    input()
    for update in bot.call('getUpdates',{'timeout':0,'allowed_updates':['message']})[-12:]:
        m=update.get('message',{});chat=m.get('chat',{})
        if m.get('text','').startswith('/start'):
            print('Тип:',chat.get('type'),'ID чата:',chat.get('id'),'ID отправителя:',m.get('from',{}).get('id'))
    cfg['owner']=int(ask('Ваш личный числовой Telegram ID',old.get('owner','')))
    cfg['group']=int(ask('ID группы (0 — отключить)',old.get('group') or '0'))
    if cfg['owner']<=0 or cfg['group']>0:raise Failure('Проверьте ID')
    cfg['telegram']=cfg['telegram'].strip()
    cfg['model_key']=secret('Ключ RouterCheap для модели',old.get('model_key'))
    if not cfg['model_key']:raise Failure('Нужен ключ модели')
    cfg['default']=ask('Основная модель: luna, sol или astra',old.get('default','luna')).lower()
    if cfg['default'] not in MODELS:raise Failure('Нет такой модели')
    cfg['models']={};cfg['keys']={}
    for alias,model in MODELS.items():
        if alias!=cfg['default'] and ask('Разрешить '+alias+'? y/n','y' if alias in old.get('models',{}) else 'n')!='y':continue
        cfg['models'][alias]=ask('ID '+alias,old.get('models',{}).get(alias,model))
        if alias!=cfg['default']:
            cfg['keys'][alias]=secret('Отдельный ключ '+alias+' (пусто — основной)',old.get('keys',{}).get(alias,''))
    provider=ask('Поиск: tavily или router','tavily' if old.get('tavily') else 'router')
    if provider=='tavily':
        cfg['tavily']=secret('Tavily API key',old.get('tavily'))
        if not cfg['tavily']:raise Failure('Нужен ключ Tavily')
    elif provider=='router':
        cfg['web_key']=secret('RouterCheap Web без ограничения моделей (пусто — основной)',old.get('web_key')) or cfg['model_key']
    else:raise Failure('Проверьте название поискового сервиса')
    cfg['build']=ask('Разрешить сборку Python .pyz? y/n','y' if old.get('build') else 'n')=='y'
    cfg['poll']=True;cfg['hourly_limit']=10
    for name in ('open_fallback','opencode'):
        cfg[name]=old.get(name,False)
    os.umask(0o077)
    tmp=CONFIG.with_suffix('.new')
    with tmp.open('x') as f:json.dump(cfg,f)
    tmp.replace(CONFIG)
    print('В настройках плагина на колонке укажите IPv4:',cfg['bind'])
    print('Токен очереди (только для колонки):',cfg['token'])


if __name__=='__main__':
    try:configure()
    except (Failure,ValueError,EOFError,KeyboardInterrupt) as exc:
        sys.exit(str(exc) if isinstance(exc,Failure) else 'Настройка не завершена. Проверьте ввод.')
