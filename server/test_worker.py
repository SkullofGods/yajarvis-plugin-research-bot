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


class Bot:
    def __init__(self):self.messages=[]
    def send(self,*args):self.messages.append(args);return {'message_id':1}
    deliver=send


def mock_api(url,data,label,*args,**kw):
    if label=='RouterCheap Web':
        return {'results':[{'title':'One','url':'https://example.org/one','content':{'text':'Source A'}},
                           {'title':'Two','url':'https://example.org/two','snippet':'Source B'}]}
    if label=='Tavily':return {'results':[{'url':'https://example.org/t','raw_content':'Source T'}]}
    system=data['messages'][0]['content']
    if 'поисковых' in system:answer='query 1\nquery 2'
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
        self.assertIn('https://example.org/t',self.bot.messages[-1][1])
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
        self.assertEqual(self.bot.messages,[(123,'Test\nhttps://telegra.ph/Test')])
        self.assertEqual(article.call_args.args[1].count('https://example.org/one'),1)
        self.assertEqual(''.join(w.chunks('А'*8100)),'А'*8100)
        with self.assertRaises(w.Failure):w.compiled_zip({'../bad':'YWJj'})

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
