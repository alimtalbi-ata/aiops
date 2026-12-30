import asyncio, json, os, socket, time, uuid, hashlib, logging
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response, FileResponse, JSONResponse
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
import psycopg
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
import redis.asyncio as redis
from domain import PRODUCTS, normalize_items
import media_store
from botocore.exceptions import ClientError
import re

logging.basicConfig(level=logging.INFO,format='%(message)s')
log=logging.getLogger('shop')
INSTANCE=socket.gethostname()
START=time.monotonic()
DSN=os.environ['DATABASE_URL']
REDIS_URL=os.environ.get('REDIS_URL','redis://redis:6379/0')
pool=AsyncConnectionPool(DSN, min_size=1,max_size=8,timeout=2,open=False,kwargs={'row_factory':dict_row,'connect_timeout':2})
cache=redis.from_url(REDIS_URL,socket_connect_timeout=.4,socket_timeout=.4,decode_responses=True)
state={'mode':'normal','delay_ms':0,'until':0.0}
REQ=Counter('shop_http_requests','HTTP requests',['route','method','status'])
LAT=Histogram('shop_http_duration_seconds','HTTP latency',['route'],buckets=(.01,.025,.05,.1,.2,.3,.5,.75,1,1.5,2,3,5,10))
ACTIVE=Gauge('shop_inflight_requests','Active business requests')
DEP=Gauge('shop_dependency_up','Dependency health',['dependency'])
DLAT=Gauge('shop_dependency_probe_seconds','Dependency probe duration',['dependency'])
CACHE=Counter('shop_cache_operations','Cache reads',['result'])
ORD=Counter('shop_orders','Orders committed')
REV=Counter('shop_revenue_cents','Synthetic committed sales in cents')
MEDIA=Counter('shop_media_requests','S3 media fetch results',['kind','result'])
MEDIA_BYTES=Counter('shop_media_bytes','Bytes fetched from object storage',['kind'])
MEDIA_LAT=Histogram('shop_media_s3_seconds','Object read duration',['kind'],buckets=(.01,.05,.1,.25,.5,1,2,4,8))
ERR=Counter('shop_errors','Application errors',['kind'])
FAULT=Gauge('shop_fault_active','Active fault',['mode'])
for m in ('slow','error','hang'): FAULT.labels(m).set(0)
for d in ('postgres','redis','s3'): DEP.labels(d).set(0)
for k in ('image','text','video'):
    for result in ('ok','missing','error'): MEDIA.labels(k,result).inc(0)
    MEDIA_BYTES.labels(k).inc(0)
for c in ('hit','miss','error'): CACHE.labels(c).inc(0)
for k in ('injected','postgres','unexpected','conflict','s3','s3_missing'): ERR.labels(k).inc(0)

def event(kind,**extra):
    log.info(json.dumps({'event':kind,'service':'shop-api','instance':INSTANCE,'ts':time.time(),**extra},ensure_ascii=False))

def mode():
    if state['mode']!='normal' and time.monotonic()>=state['until']:
        set_fault('normal',0,0)
    return state['mode']

def set_fault(m,delay,ttl):
    state.update(mode=m,delay_ms=delay,until=time.monotonic()+ttl)
    for key in ('slow','error','hang'): FAULT.labels(key).set(int(m==key))
    event('fault_changed',mode=m,delay_ms=delay,ttl_seconds=ttl)

async def init_db():
    async with pool.connection() as conn:
        async with conn.transaction():
            await conn.execute('SELECT pg_advisory_xact_lock(881041)')
            await conn.execute('CREATE TABLE IF NOT EXISTS products (id int PRIMARY KEY, name text NOT NULL, category text NOT NULL, price_cents int NOT NULL CHECK(price_cents>0), icon text NOT NULL)')
            await conn.execute('CREATE TABLE IF NOT EXISTS orders (id uuid PRIMARY KEY, idem_key text UNIQUE NOT NULL, request_hash text NOT NULL, total_cents int NOT NULL, items jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now())')
            for p in PRODUCTS:
                await conn.execute('INSERT INTO products VALUES (%s,%s,%s,%s,%s) ON CONFLICT(id) DO NOTHING',p)

async def monitor():
    while True:
        for name in ('postgres','redis'):
            t=time.monotonic()
            try:
                async with asyncio.timeout(2):
                    if name=='postgres':
                        async with pool.connection() as c: await c.execute('SELECT 1')
                    else: await cache.ping()
                DEP.labels(name).set(1)
            except Exception: DEP.labels(name).set(0)
            DLAT.labels(name).set(time.monotonic()-t)
        mode()
        await asyncio.sleep(4)

async def monitor_s3():
    while True:
        t=time.monotonic()
        try:
            await asyncio.wait_for(asyncio.to_thread(media_store.check),timeout=4)
            DEP.labels('s3').set(1)
        except Exception:
            DEP.labels('s3').set(0)
        DLAT.labels('s3').set(time.monotonic()-t)
        await asyncio.sleep(4)

@asynccontextmanager
async def lifespan(app):
    await pool.open()
    for i in range(30):
        try: await init_db(); break
        except Exception:
            if i==29: raise
            await asyncio.sleep(2)
    task=asyncio.create_task(monitor())
    s3task=asyncio.create_task(monitor_s3())
    event('instance_started')
    try: yield
    finally:
        task.cancel(); s3task.cancel()
        await asyncio.gather(task,s3task,return_exceptions=True)
        await cache.aclose(); await pool.close()

app=FastAPI(title='NovaShop LAB',lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
ROUTES={'/api/catalog','/api/orders','/api/status'}
@app.middleware('http')
async def observe(request:Request,call_next):
    path=request.url.path
    if path not in ROUTES: return await call_next(request)
    t=time.monotonic(); status=500; ACTIVE.inc()
    try:
        m=mode()
        if path!='/api/status' and m in ('slow','hang'):
            await asyncio.sleep(state['delay_ms']/1000)
        if path!='/api/status' and m=='error':
            ERR.labels('injected').inc(); status=503
            return JSONResponse({'detail':'Panne applicative injectée'},status_code=status,headers={'X-Instance':INSTANCE})
        response=await call_next(request); status=response.status_code
        response.headers['X-Instance']=INSTANCE
        return response
    except Exception:
        ERR.labels('unexpected').inc(); log.exception('request_failed')
        return JSONResponse({'detail':'Erreur interne'},status_code=500,headers={'X-Instance':INSTANCE})
    finally:
        REQ.labels(path,request.method,str(status)).inc(); LAT.labels(path).observe(time.monotonic()-t); ACTIVE.dec()

@app.get('/')
async def index(): return FileResponse(Path(__file__).parent/'static/index.html')

@app.get('/healthz')
async def health():
    if mode() in ('slow','error','hang'): raise HTTPException(503,'Instance dégradée')
    return {'ok':True,'instance':INSTANCE}

@app.get('/readyz')
async def ready():
    if mode()!='normal' or DEP.labels('postgres')._value.get()!=1: raise HTTPException(503,'Non prêt')
    return {'ready':True}

@app.get('/metrics')
async def metrics(): return Response(generate_latest(),media_type=CONTENT_TYPE_LATEST)

@app.get('/api/status')
async def status():
    return {'instance':INSTANCE,'mode':mode(),'uptime_seconds':round(time.monotonic()-START),'dependencies':{d:bool(DEP.labels(d)._value.get()) for d in ('postgres','redis','s3')}}

@app.get('/api/media/{key:path}')
async def media(key:str,request:Request):
    try: content_type=media_store.kind(key)
    except ValueError: raise HTTPException(404,'Média inconnu')
    kind='image' if content_type.startswith('image/') else 'video' if content_type.startswith('video/') else 'text'
    t=time.monotonic()
    try:
        data,content_type=await asyncio.wait_for(asyncio.to_thread(media_store.read,key),timeout=4)
        MEDIA.labels(kind,'ok').inc(); MEDIA_BYTES.labels(kind).inc(len(data))
    except ClientError as error:
        if media_store.missing(error):
            MEDIA.labels(kind,'missing').inc(); ERR.labels('s3_missing').inc()
            event('media_missing',key=key)
            raise HTTPException(404,'Média absent')
        MEDIA.labels(kind,'error').inc(); ERR.labels('s3').inc()
        event('media_unavailable',key=key)
        raise HTTPException(503,'Stockage média indisponible')
    except Exception:
        MEDIA.labels(kind,'error').inc(); ERR.labels('s3').inc()
        event('media_unavailable',key=key)
        raise HTTPException(503,'Stockage média indisponible')
    finally:
        MEDIA_LAT.labels(kind).observe(time.monotonic()-t)
    headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Content-Security-Policy':"default-src 'none'; sandbox",'Accept-Ranges':'bytes'}
    total=len(data)
    range_header=request.headers.get('range')
    if range_header:
        m=re.fullmatch(r'bytes=(\d{0,10})-(\d{0,10})',range_header)
        if not m or not any(m.groups()): return Response(status_code=416,headers={'Content-Range':f'bytes */{total}'})
        a,b=m.groups()
        if not a:
            start=max(0,total-int(b)); end=total-1
        else:
            start=int(a); end=min(total-1,int(b)) if b else total-1
        if start>end or start>=total: return Response(status_code=416,headers={'Content-Range':f'bytes */{total}'})
        headers['Content-Range']=f'bytes {start}-{end}/{total}'
        return Response(data[start:end+1],status_code=206,media_type=content_type,headers=headers)
    return Response(data,media_type=content_type,headers=headers)

@app.post('/internal/fault')
async def fault(request:Request):
    if not request.client or request.client.host not in ('127.0.0.1','::1'): raise HTTPException(403)
    if os.getenv('LAB_FAULTS','0')!='1': raise HTTPException(403)
    data=await request.json(); m=data.get('mode'); delay=data.get('delay_ms',1500); ttl=data.get('ttl_seconds',90)
    if m not in ('normal','slow','error','hang') or type(delay) is not int or not 0<=delay<=15000 or type(ttl) is not int or not 1<=ttl<=300: raise HTTPException(400,'Paramètres invalides')
    set_fault(m,delay,ttl); return {'instance':INSTANCE,**state}

@app.get('/api/catalog')
async def catalog():
    try:
        value=await cache.get('catalog:v1')
        if value is not None:
            rows=json.loads(value); CACHE.labels('hit').inc(); return rows
        CACHE.labels('miss').inc()
    except Exception: CACHE.labels('error').inc()
    try:
        async with pool.connection() as conn:
            rows=await (await conn.execute('SELECT id,name,category,price_cents,icon FROM products ORDER BY id')).fetchall()
    except Exception:
        ERR.labels('postgres').inc(); raise HTTPException(503,'Catalogue indisponible')
    try: await cache.set('catalog:v1',json.dumps(rows),ex=45)
    except Exception: pass
    return rows

@app.post('/api/orders',status_code=201)
async def order(request:Request):
    key=request.headers.get('Idempotency-Key','')
    if not 8<=len(key)<=128: raise HTTPException(400,'Idempotency-Key requis')
    try: items=normalize_items((await request.json())['items'])
    except (ValueError,TypeError,KeyError): raise HTTPException(400,'Panier invalide')
    fingerprint=hashlib.sha256(json.dumps(items).encode()).hexdigest()
    try:
        async with pool.connection() as conn:
            async with conn.transaction():
                await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(key,))
                existing=await (await conn.execute('SELECT id,total_cents,request_hash FROM orders WHERE idem_key=%s',(key,))).fetchone()
                if existing:
                    if existing['request_hash']!=fingerprint:
                        ERR.labels('conflict').inc(); raise HTTPException(409,'Clé déjà utilisée pour un autre panier')
                    return JSONResponse({'id':str(existing['id']),'total_cents':existing['total_cents'],'replayed':True},status_code=200)
                rows=await (await conn.execute('SELECT id,price_cents FROM products WHERE id=ANY(%s)',([x[0] for x in items],))).fetchall()
                prices={r['id']:r['price_cents'] for r in rows}
                if any(pid not in prices for pid,qty in items): raise HTTPException(400,'Produit inconnu')
                total=sum(prices[pid]*qty for pid,qty in items); oid=str(uuid.uuid4())
                await conn.execute('INSERT INTO orders(id,idem_key,request_hash,total_cents,items) VALUES (%s,%s,%s,%s,%s::jsonb)',(oid,key,fingerprint,total,json.dumps(items)))
        ORD.inc(); REV.inc(total); event('order_committed',order_id=oid,total_cents=total)
        return {'id':oid,'total_cents':total,'replayed':False}
    except HTTPException: raise
    except Exception:
        ERR.labels('postgres').inc(); raise HTTPException(503,'Commande temporairement indisponible; réessayez avec la même clé')
