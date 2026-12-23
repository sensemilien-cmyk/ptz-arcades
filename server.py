#!/usr/bin/env python3
import hashlib,hmac,json,math,os,re,sqlite3,time,unicodedata
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse,parse_qsl
ROOT=Path(__file__).resolve().parent
DB=Path(os.environ.get('PTZ_DB',str(ROOT/'records.sqlite3')))
TOKEN=os.environ.get('TELEGRAM_BOT_TOKEN','')
def conn():
    c=sqlite3.connect(DB,timeout=10);c.row_factory=sqlite3.Row;return c
def init():
    DB.parent.mkdir(parents=True,exist_ok=True)
    with conn() as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.execute('CREATE TABLE IF NOT EXISTS glc (id TEXT PRIMARY KEY,nick TEXT NOT NULL,best_throw REAL NOT NULL,best_sum REAL NOT NULL,best_chain INTEGER NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS vik (id TEXT PRIMARY KEY,nick TEXT NOT NULL,distance INTEGER NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS helen (id TEXT PRIMARY KEY,nick TEXT NOT NULL,distance REAL NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS alba (id TEXT PRIMARY KEY,nick TEXT NOT NULL,distance REAL NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS royal (id TEXT PRIMARY KEY,nick TEXT NOT NULL,distance REAL NOT NULL)')
def telegram_user(data):
    if not TOKEN:return None
    pairs=dict(parse_qsl(data,keep_blank_values=True));given=pairs.pop('hash','')
    if not given:return None
    check='\n'.join(f'{k}={v}' for k,v in sorted(pairs.items()))
    key=hmac.new(b'WebAppData',TOKEN.encode(),hashlib.sha256).digest()
    if not hmac.compare_digest(hmac.new(key,check.encode(),hashlib.sha256).hexdigest(),given):return None
    try:
        if not -300<=time.time()-int(pairs['auth_date'])<=7*86400:return None
        return str(int(json.loads(pairs['user'])['id']))
    except (ValueError,TypeError,KeyError):return None
def clean(v):return ' '.join(unicodedata.normalize('NFKC',v).split())
def number(v,limit,integer=False):
    if type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=limit or (integer and int(v)!=v):raise ValueError('score')
    return int(v) if integer else round(v,1)
class Handler(BaseHTTPRequestHandler):
    def timeweb_proxy(self,path,method):
        headers={'Accept':'application/json'}
        init_data=self.headers.get('X-Telegram-Init-Data')
        if init_data:headers['X-Telegram-Init-Data']=init_data
        body=None
        if method=='POST':
            try:size=int(self.headers.get('Content-Length','0'))
            except ValueError:return self.json(400,{'error':'length'})
            if not 0<size<=8192:return self.json(400,{'error':'length'})
            body=self.rfile.read(size);headers['Content-Type']='application/json'
        req=Request('https://ct648526.tw1.ru'+path,data=body,headers=headers,method=method)
        try:
            try:res=urlopen(req,timeout=9)
            except HTTPError as e:res=e
            with res:
                raw=res.read(16*1024*1024);status=res.status
            self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8')
            self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store')
            self.end_headers();self.wfile.write(raw)
        except (URLError,TimeoutError,OSError):
            self.json(503,{'error':'Record storage temporarily unavailable'})
    def json(self,status,data):
        raw=json.dumps(data,ensure_ascii=False,separators=(',',':')).encode();self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(raw)
    def auth(self):return telegram_user(self.headers.get('X-Telegram-Init-Data',''))
    def do_GET(self):
        path=urlparse(self.path).path
        if re.fullmatch(r'/api/(glc|alba|helen|vik|royal)/records',path):
            return self.timeweb_proxy(path,'GET')
        if path in ('/','/index.html','/vik/index.html'):
            raw=(ROOT/('vik/index.html' if path=='/vik/index.html' else 'index.html')).read_bytes();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-cache');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(raw);return
        if path=='/marcy_intro.gif':
            asset=ROOT/'marcy_intro.gif'
            if not asset.is_file():return self.json(404,{'error':'GIF not installed'})
            raw=asset.read_bytes();self.send_response(200);self.send_header('Content-Type','image/gif');self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-cache');self.end_headers();self.wfile.write(raw);return
        if path=='/api/alba/records':
            if TOKEN and not self.auth():return self.json(401,{'error':'Telegram authentication required'})
            with conn() as c:rows=c.execute('SELECT id,nick,distance FROM alba ORDER BY distance DESC,nick LIMIT 1000').fetchall()
            return self.json(200,{'records':[dict(r) for r in rows]})
        if path=='/api/helen/records':
            if TOKEN and not self.auth():return self.json(401,{'error':'Telegram authentication required'})
            with conn() as c:rows=c.execute('SELECT id,nick,distance FROM helen ORDER BY distance DESC,nick LIMIT 1000').fetchall()
            return self.json(200,{'records':[dict(r) for r in rows]})
        if path=='/api/vik/records':
            if TOKEN and not self.auth():return self.json(401,{'error':'Telegram authentication required'})
            with conn() as c:rows=c.execute('SELECT id,nick,distance FROM vik ORDER BY distance DESC,nick LIMIT 1000').fetchall()
            return self.json(200,{'records':[dict(r) for r in rows]})
        if path=='/api/glc/records':
            if TOKEN and not self.auth():return self.json(401,{'error':'Telegram authentication required'})
            with conn() as c:rows=c.execute('SELECT id,nick,best_throw AS "throw",best_sum AS sum,best_chain AS chain FROM glc ORDER BY best_sum DESC,best_throw DESC,best_chain DESC').fetchall()
            return self.json(200,{'records':[dict(r) for r in rows]})
        if path=='/api/royal/records':
            if TOKEN and not self.auth():return self.json(401,{'error':'Telegram authentication required'})
            with conn() as c:rows=c.execute('SELECT id,nick,distance FROM royal ORDER BY distance DESC,nick LIMIT 1000').fetchall()
            return self.json(200,{'records':[dict(r) for r in rows]})
        self.json(404,{'error':'not found'})
    def do_POST(self):
        path=urlparse(self.path).path
        if re.fullmatch(r'/api/(glc|alba|helen|vik|royal)/score',path):
            return self.timeweb_proxy(path,'POST')
        if path=='/api/alba/score':return self.alba_score()
        if path=='/api/vik/score':return self.vik_score()
        if path=='/api/helen/score':return self.helen_score()
        if path=='/api/royal/score':return self.royal_score()
        if path!='/api/glc/score':return self.json(404,{'error':'not found'})
        tg=self.auth()
        if TOKEN and not tg:return self.json(401,{'error':'Telegram authentication required'})
        try:
            size=int(self.headers.get('Content-Length',0));
            if not 0<size<=8192:raise ValueError('length')
            p=json.loads(self.rfile.read(size));nick=clean(p['nick']);pid=p['id']
            if not 2<=len(nick)<=24 or any(unicodedata.category(ch)=='Cc' for ch in nick) or not isinstance(pid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{8,80}',pid):raise ValueError('profile')
            if tg:pid=hashlib.sha256(('tg:'+tg+':'+nick.casefold()).encode()).hexdigest()
            a=number(p['throw'],10000);b=number(p['sum'],50000);d=number(p['chain'],2000,True)
            if b>5*a+0.1:raise ValueError('inconsistent score')
        except (ValueError,KeyError,TypeError,OverflowError,AttributeError):return self.json(400,{'error':'invalid score'})
        with conn() as c:
            c.execute('INSERT INTO glc VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET nick=excluded.nick,best_throw=max(glc.best_throw,excluded.best_throw),best_sum=max(glc.best_sum,excluded.best_sum),best_chain=max(glc.best_chain,excluded.best_chain)',(pid,nick,a,b,d))
            row=c.execute('SELECT best_throw AS "throw",best_sum AS sum,best_chain AS chain FROM glc WHERE id=?',(pid,)).fetchone()
        self.json(200,{'ok':True,'id':pid,'record':dict(row)})
    def alba_score(self):
        tg=self.auth()
        if TOKEN and not tg:return self.json(401,{'error':'Telegram authentication required'})
        try:
            size=int(self.headers.get('Content-Length',0))
            if not 0<size<=8192:raise ValueError('length')
            p=json.loads(self.rfile.read(size));nick=clean(p['nick']);pid=p['id'];v=p['distance']
            if not 2<=len(nick)<=24 or any(unicodedata.category(ch)=='Cc' for ch in nick) or not isinstance(pid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{8,80}',pid):raise ValueError('profile')
            if type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=100000:raise ValueError('distance')
            v=round(v,2)
            if tg:pid=hashlib.sha256(('tg:'+tg+':'+nick.casefold()).encode()).hexdigest()
        except (ValueError,KeyError,TypeError,OverflowError,AttributeError):return self.json(400,{'error':'invalid score'})
        with conn() as c:
            c.execute('INSERT INTO alba VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET nick=excluded.nick,distance=max(alba.distance,excluded.distance)',(pid,nick,v))
            row=c.execute('SELECT distance FROM alba WHERE id=?',(pid,)).fetchone()
        self.json(200,{'ok':True,'id':pid,'record':dict(row)})
    def helen_score(self):
        tg=self.auth()
        if TOKEN and not tg:return self.json(401,{'error':'Telegram authentication required'})
        try:
            size=int(self.headers.get('Content-Length',0))
            if not 0<size<=8192:raise ValueError('length')
            p=json.loads(self.rfile.read(size));nick=clean(p['nick']);pid=p['id'];v=p['distance']
            if not 2<=len(nick)<=24 or any(unicodedata.category(ch)=='Cc' for ch in nick) or not isinstance(pid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{8,80}',pid):raise ValueError('profile')
            if type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=100000:raise ValueError('distance')
            v=round(v,2)
            if tg:pid=hashlib.sha256(('tg:'+tg+':'+nick.casefold()).encode()).hexdigest()
        except (ValueError,KeyError,TypeError,OverflowError,AttributeError):return self.json(400,{'error':'invalid score'})
        with conn() as c:
            c.execute('INSERT INTO helen VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET nick=excluded.nick,distance=max(helen.distance,excluded.distance)',(pid,nick,v))
            row=c.execute('SELECT distance FROM helen WHERE id=?',(pid,)).fetchone()
        self.json(200,{'ok':True,'id':pid,'record':dict(row)})

    def royal_score(self):
        tg=self.auth()
        if TOKEN and not tg:return self.json(401,{'error':'Telegram authentication required'})
        try:
            size=int(self.headers.get('Content-Length',0))
            if not 0<size<=8192:raise ValueError('length')
            p=json.loads(self.rfile.read(size));nick=clean(p['nick']);pid=p['id'];v=p['distance']
            if not 2<=len(nick)<=24 or any(unicodedata.category(ch)=='Cc' for ch in nick) or not isinstance(pid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{8,80}',pid):raise ValueError('profile')
            if type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=500000:raise ValueError('distance')
            v=round(v,1)
            if tg:pid=hashlib.sha256(('tg:'+tg+':'+nick.casefold()).encode()).hexdigest()
        except (ValueError,KeyError,TypeError,OverflowError,AttributeError):return self.json(400,{'error':'invalid score'})
        with conn() as c:
            c.execute('INSERT INTO royal VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET nick=excluded.nick,distance=max(royal.distance,excluded.distance)',(pid,nick,v))
            row=c.execute('SELECT distance FROM royal WHERE id=?',(pid,)).fetchone()
        self.json(200,{'ok':True,'id':pid,'record':dict(row)})

    def vik_score(self):
        tg=self.auth()
        if TOKEN and not tg:return self.json(401,{'error':'Telegram authentication required'})
        try:
            size=int(self.headers.get('Content-Length',0))
            if not 0<size<=8192:raise ValueError('length')
            p=json.loads(self.rfile.read(size));nick=clean(p['nick']);pid=p['id'];v=p['distance']
            if not 2<=len(nick)<=24 or any(unicodedata.category(ch)=='Cc' for ch in nick) or not isinstance(pid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{8,80}',pid):raise ValueError('profile')
            if type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=100000:raise ValueError('distance')
            v=number(v,100000,True)
            if tg:pid=hashlib.sha256(('tg:'+tg+':'+nick.casefold()).encode()).hexdigest()
        except (ValueError,KeyError,TypeError,OverflowError,AttributeError):return self.json(400,{'error':'invalid score'})
        with conn() as c:
            c.execute('INSERT INTO vik VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET nick=excluded.nick,distance=max(vik.distance,excluded.distance)',(pid,nick,v))
            row=c.execute('SELECT distance FROM vik WHERE id=?',(pid,)).fetchone()
        self.json(200,{'ok':True,'id':pid,'record':dict(row)})
if __name__=='__main__':
    init();host=os.environ.get('HOST','0.0.0.0');port=int(os.environ.get('PORT','8080'));print(f'Аркады ПТЗ: http://{host}:{port}',flush=True);ThreadingHTTPServer((host,port),Handler).serve_forever()
