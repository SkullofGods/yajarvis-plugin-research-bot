import io
import json
import os
import tempfile
import threading
import unittest
import zipfile
from http.client import HTTPConnection
from http.server import HTTPServer
from unittest.mock import patch
import worker as w
import report as rp

SOURCE=('Вода при нормальном атмосферном давлении кипит примерно при ста градусах Цельсия. '
        'С уменьшением внешнего давления температура кипения воды снижается, поэтому в горах она закипает раньше.')
REPORT='# Почему вода в горах закипает раньше\n\n'+ '\n\n'.join(
    '## Раздел '+str(i)+'\n**Давление** влияет на температуру кипения. Пример '+str(i)+'. '+SOURCE*3 for i in range(4))


class Bot:
    def __init__(self):self.messages=[]
    def send(self,*args):self.messages.append(args);return {'message_id':1}
    deliver=send


def mock_api(url,data,label,*args,**kw):
    if label=='RouterCheap Web':
        return {'results':[{'title':'One','url':'https://example.org/one','content':{'text':SOURCE}},
                           {'title':'Two','url':'https://example.org/two','snippet':'Source B'}]}
    if label=='Tavily':return {'results':[{'url':'https://example.org/t','raw_content':SOURCE}]}
    system=data['messages'][0]['content']
    if 'поисковых' in system:answer='query 1\nquery 2'
    elif 'Отбери доказательства' in system:
        answer=json.dumps({'facts':[{'id':1,'quote':SOURCE[:75],'finding':'Давление влияет на кипение.'}],'gap':'проверка'})
    elif 'законченную' in system:answer=REPORT+'\n\n## Источники\n[1] https://example.org/large?foo='+'z'*2000
    elif 'проект' in system:answer=json.dumps({'files':{'README.md':'Test','__main__.py':"open('EXECUTED','w').close()"}})
    else:answer='Result [1]'
    return {'choices':[{'message':{'content':answer}}]}


class Tests(unittest.TestCase):
    def setUp(self):
        self.bot=Bot()
        self.cfg=dict(owner=123,group=-45,model_key='test-model',web_key='test-web',default='luna',
                      models={'luna':'gpt-6-luna'},build=True,token='a'*64,peer='127.0.0.1')
        self.jobs=w.Jobs(self.cfg,self.bot)

    def test_delivery(self):
        with patch.object(w,'post',mock_api),tempfile.TemporaryDirectory() as folder:
            cwd=os.getcwd();os.chdir(folder)
            try:
                key=self.jobs.submit({'op':'develop','topic':'secret-task','build':True,'target':'group'})['id']
                self.jobs.process(self.jobs.tasks.get())
                self.assertEqual(os.listdir(),[])
            finally:os.chdir(cwd)
        self.assertEqual(self.jobs.history[key],'доставлено')
        self.assertNotIn('secret-task',str(self.jobs.history))
        self.assertTrue(all(x[0]==-45 for x in self.bot.messages))
        files=dict(row[2] for row in self.bot.messages if len(row)==3)
        self.assertEqual(set(files),{'sources.zip','build.zip'})
        self.assertEqual(len(self.bot.messages),2)
        self.assertEqual(self.bot.messages[1][1],'')
        with zipfile.ZipFile(io.BytesIO(files['build.zip'])) as bundle:
            with zipfile.ZipFile(io.BytesIO(bundle.read('app.pyz'))) as z:self.assertIn('__main__.py',z.namelist())

    def test_telegram(self):
        def msg(user,chat,text):w.incoming(self.jobs,{'chat':{'id':chat},'from':{'id':user},'text':text})
        msg(99,-45,'/build task');msg(123,-99,'/develop task');self.assertTrue(self.jobs.tasks.empty())
        msg(123,123,'/research luna sample');job=self.jobs.tasks.get();self.assertEqual(job['topic'],'sample')
        self.cfg['tavily']='test'
        with patch.object(w,'post',mock_api):self.jobs.process(job)
        self.assertEqual(len(self.bot.messages),1)
        self.assertIn('<b>Почему вода',self.bot.messages[-1][1])
        self.assertNotIn('https://',self.bot.messages[-1][1])
        self.assertIn('<b>Давление</b>',self.bot.messages[-1][1])
        self.assertEqual(self.bot.messages[-1][0],123)

    def test_guards(self):
        for name in ['../escape','/etc/passwd','C:/bad','test.exe','x/../y','a\\b','NUL.txt']:
            with self.assertRaises(w.Failure):w.project_files({'files':{name:'bad'}})
        with self.assertRaises(w.Failure):w.build_python({'__main__.py':'not valid python!'})
        self.cfg.update(build=False,group=0)
        for opts in [{'build':True},{'target':'group'},{'model':'astra'}]:
            with self.assertRaises(w.Failure):self.jobs.submit(dict(op='develop',topic='hello',**opts))

    def test_no_fake_research(self):
        self.jobs.submit({'op':'research','topic':'test','depth':1})
        with patch.object(w,'post',return_value={'results':[]}):self.jobs.process(self.jobs.tasks.get())
        self.assertIn('не дал источников',self.bot.messages[-1][1])

    def test_sol_job(self):
        self.cfg.update(models={'sol':'gpt-6.2-sol'},default='sol',opencode=True,open_fallback=True)
        self.jobs.submit({'op':'develop','topic':'test','depth':1,'build':True})
        with patch.object(w,'post',mock_api),patch.object(w,'sources_for',side_effect=w.Failure('Web HTTP 403')),\
             patch.object(w,'open_sources',return_value=[dict(title='Test',date='',text='A',url='https://example.org')]),\
             patch.object(w,'code_project',return_value=({'main.c':'int main(){}'},b'archive',False)) as code:
            self.jobs.process(self.jobs.tasks.get())
        self.assertEqual(code.call_count,1)
        self.assertEqual(self.bot.messages[-1][2],('build.zip',b'archive'))

    def test_article(self):
        w.incoming(self.jobs,{'chat':{'id':123},'from':{'id':123},'text':'/article Test'})
        self.assertFalse(self.bot.messages)
        with patch.object(w,'post',mock_api),patch.object(w,'article',return_value='https://telegra.ph/Test') as article:
            self.jobs.process(self.jobs.tasks.get())
        self.assertIn('https://telegra.ph/Test',self.bot.messages[-1][1])
        self.assertIn('<b>Давление</b>',self.bot.messages[-1][1])
        self.assertNotIn('https://example.org/one',article.call_args.args[1])
        with self.assertRaises(w.Failure):w.compiled_zip({'../bad':'YWJj'})

    def test_html_delivery(self):
        tg=w.Telegram('123:fake')
        parts=list(rp.messages('# Обзор <A&B>\n\n## Факты\n- **Тест**\n\n'+'🌍'*5200+'Хвост'))
        self.assertGreater(len(parts),2)
        with patch.object(tg,'call',return_value={'message_id':1}) as call:
            for part in parts:
                tg.deliver(123,part)
                body=call.call_args.args[1]
                self.assertEqual(body['parse_mode'],'HTML')
                self.assertTrue(body['link_preview_options']['is_disabled'])
                self.assertLessEqual(rp.units(body['text']),4096)
                self.assertEqual(part.count('<b>'),part.count('</b>'))
                self.assertEqual(body['text'],part)
        self.assertIn('&lt;A&amp;B&gt;',parts[0]);self.assertIn('• <b>Тест</b>',parts[0])
        self.assertEqual(''.join(parts).count('🌍'),5200);self.assertTrue(parts[-1].endswith('Хвост'))

    def test_filter_and_check(self):
        rows=[dict(id=1,title='Вода',text=SOURCE)]
        good=dict(id=1,quote=SOURCE[:60],finding='Низкое давление снижает температуру кипения.')
        bad=dict(good,quote='В статье нет ничего похожего на этот придуманный текст.')
        facts,_=rp.evidence(lambda *a:json.dumps({'facts':[bad,dict(good,id=90),good,good]}),'вода',rows)
        self.assertEqual(len(facts),1)
        self.assertIsNone(rp.document({'url':'https://example.org','text':'Подробнее по ссылке'}))
        self.assertEqual(rp.clean('[Данные](https://example.org/a?x=1) [12] и www.example.com/one'), 'Данные и')
        self.assertNotIn('http',rp.clean('Статья\n## Источники\nhttps://example.org\n## Вывод\nОк'))

    def test_no_source_dump(self):
        def irrelevant(url,data,label,*args,**kw):
            if label=='RouterCheap':return {'choices':[{'message':{'content':'{"facts":[]}'}}]}
            return mock_api(url,data,label,*args,**kw)
        self.jobs.submit({'op':'research','topic':'другая тема','depth':1})
        with patch.object(w,'post',irrelevant):self.jobs.process(self.jobs.tasks.get())
        self.assertIn('не подтвердили',self.bot.messages[-1][1]);self.assertNotIn('http',self.bot.messages[-1][1])

    def test_draft_retry(self):
        drafts=[];queries=[]
        def ask(prompt,context,limit):
            if 'законченную' in prompt:
                drafts.append(prompt)
                return 'https://example.org/' if len(drafts)==1 else REPORT
            if 'один точный' in prompt:return 'проверка высоты'
            return mock_api('',{'messages':[{'content':prompt}]},'RouterCheap')['choices'][0]['message']['content']
        def find(q):
            queries.append(q);return [dict(title='Вода',text=SOURCE,url='https://example.org/')]
        body=rp.research('кипение',5,ask,find,lambda s:None)
        self.assertEqual(queries[-1],'проверка высоты');self.assertEqual(len(queries),5)
        self.assertEqual(len(drafts),2);self.assertIn('Почему вода',body)

    def test_sol_report(self):
        self.cfg.update(models={'sol':'gpt-6.2-sol'},default='sol',opencode=True)
        self.jobs.submit({'op':'research','topic':'вода'})
        with patch.object(w,'post',mock_api),patch.object(w,'code_report',return_value=REPORT) as write:
            self.jobs.process(self.jobs.tasks.get())
        self.assertEqual(write.call_count,1)
        self.assertIn('максимально точно',write.call_args.args[0]);self.assertEqual(len(write.call_args.args[1]['факты']),1)
        self.assertNotIn('https://',self.bot.messages[0][1]);self.assertIn('<b>Давление</b>',self.bot.messages[0][1])

    def test_telegram_source_only(self):
        w.incoming(self.jobs,{'chat':{'id':123},'from':{'id':123},'text':'/source Rust'})
        with patch.object(w,'post',mock_api):self.jobs.process(self.jobs.tasks.get())
        self.assertEqual(len(self.bot.messages),1)
        self.assertEqual(self.bot.messages[0][2][0],'sources.zip')

    def test_http(self):
        with HTTPServer(('127.0.0.1',0),w.Handler) as srv:
            srv.jobs=self.jobs
            for token,expected in [('bad',403),(self.cfg['token'],200)]:
                thread=threading.Thread(target=srv.handle_request);thread.start()
                conn=HTTPConnection(*srv.server_address,timeout=4)
                conn.request('POST','/v1/request',json.dumps({'op':'test'}),{'Authorization':'Bearer '+token})
                res=conn.getresponse();res.read();conn.close();thread.join();self.assertEqual(res.status,expected)
        self.assertEqual(self.jobs.tasks.qsize(),1)

    def test_retry(self):
        tg=w.Telegram('123:fake')
        with patch.object(tg,'send',side_effect=w.Failure('fail')) as fail,patch.object(w.time,'sleep'):
            with self.assertRaises(w.Failure):tg.deliver(1,'summary',('app.pyz',b'data'))
            self.assertEqual(fail.call_count,3)

if __name__=='__main__':unittest.main()
