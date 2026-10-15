import express from 'express';
import {rateLimit} from 'express-rate-limit';
import {DatabaseSync} from 'node:sqlite';
import {randomUUID,createPrivateKey,createPublicKey,sign,timingSafeEqual} from 'node:crypto';
import Stripe from 'stripe';
import {Mppx,stripe} from 'mppx/server';
import {McpServer} from '@modelcontextprotocol/sdk/server/mcp.js';
import {StreamableHTTPServerTransport} from '@modelcontextprotocol/sdk/server/streamableHttp.js';
import {z} from 'zod';
import Ajv from 'ajv';
import {checkInput,buildPack,sha} from './product.js';
function env(k:string){const v=process.env[k];if(!v||v.includes('REPLACE'))throw Error('Configure '+k);return v;}
const origin=env('PUBLIC_ORIGIN').replace(/\/$/,''),url=new URL(origin),sk=env('STRIPE_SECRET_KEY'),profile=env('STRIPE_PROFILE_ID'),secret=env('MPP_SECRET_KEY');
if(!['localhost','127.0.0.1'].includes(url.hostname)||url.protocol!=='http:')throw Error('Local sandbox only');
if(!sk.startsWith('sk_test_')||!profile.startsWith('profile_test_')||secret.length<32)throw Error('Sandbox configuration required');
const key=createPrivateKey(Buffer.from(env('SIGNING_PRIVATE_KEY_B64'),'base64')),kid=env('SIGNING_KID');
if(key.asymmetricKeyType!=='ed25519')throw Error('Ed25519 required');
const jwk={...createPublicKey(key).export({format:'jwk'}),kid,alg:'EdDSA',use:'sig'};
function jws(x:unknown){const h=Buffer.from(JSON.stringify({alg:'EdDSA',kid})).toString('base64url'),p=Buffer.from(JSON.stringify(x)).toString('base64url');return h+'.'+p+'.'+sign(null,Buffer.from(h+'.'+p),key).toString('base64url');}
const db=new DatabaseSync(process.env.DB_PATH||'seller.sqlite');
db.exec(`PRAGMA journal_mode=WAL;PRAGMA busy_timeout=5000;CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,buyer TEXT NOT NULL,request_key TEXT NOT NULL,input_hash TEXT NOT NULL,quote TEXT NOT NULL,expires INTEGER NOT NULL,state TEXT NOT NULL,artifact BLOB NOT NULL,receipt TEXT,payment_headers TEXT,UNIQUE(buyer,request_key));`);
db.prepare("UPDATE orders SET state='payment_uncertain' WHERE state='payment_pending'").run();
const methods=stripe.create({client:new Stripe(sk),networkId:profile,livemode:false});
const mpp=Mppx.create({methods:methods.defaultMethods(),secretKey:secret});
const catalog={environment:'sandbox',products:[{sku:'json-validation-pack',version:'1',amount_minor:100,currency:'USD',output:'application/zip',limits:'32 KiB; flat object; <=50 primitive fields',price_status:'unvalidated sandbox hypothesis'}]};
const card={schema:'urn:commerceos:seller-card:1',name:'CommerceOS Direct Seller',version:'0.1.2',environment:'sandbox',endpoints:{mcp:origin+'/mcp',catalog:origin+'/catalog.json',quotes:origin+'/v1/quotes',jwks:origin+'/.well-known/jwks.json'},protocols:{mcp:'streamable-http; SDK-negotiated',payment:'Stripe MPP sandbox'},skills:['json-validation-pack'],authentication:{discovery:'none',orders:'buyer token',payment:'MPP plus X-Order-Token'},negotiation:{policy:'fixed-price-v1',max_rounds:1,ttl_seconds:300},signatures:{card:origin+'/.well-known/agent.jws'},limitations:['Custom card, not A2A','Unverified local sandbox candidate']};
const app=express();app.disable('x-powered-by');app.use(rateLimit({windowMs:60000,limit:120}));
app.use((req,res,next)=>{if(req.headers.host!==url.host||(req.headers.origin&&req.headers.origin!==origin))return res.status(403).end();res.setHeader('X-Content-Type-Options','nosniff');next();});app.use(express.json({limit:'64kb'}));
app.get('/.well-known/agent.json',(_q,r)=>r.json(card));app.get('/.well-known/agent.jws',(_q,r)=>r.type('application/jose').send(jws(card)));app.get('/.well-known/jwks.json',(_q,r)=>r.json({keys:[jwk]}));app.get('/catalog.json',(_q,r)=>r.json(catalog));
app.get('/robots.txt',(_q,r)=>r.type('text/plain').send('User-agent: *\nAllow: /.well-known/\nAllow: /catalog.json\nDisallow: /v1/\nDisallow: /mcp\n'));
const tokenHash=(t:string)=>{if(t.length<32||t.length>256)throw Error('token');return sha(t);};
function order(id:string,t:string){const hash=tokenHash(t),row=db.prepare('SELECT * FROM orders WHERE id=?').get(id) as any;if(!row||!timingSafeEqual(Buffer.from(hash),Buffer.from(row.buyer)))throw Error('order');return row;}
function quote(raw:unknown,t:string,k:string,budget:number){
 const buyer=tokenHash(t);if(!/^[A-Za-z0-9_-]{16,128}$/.test(k)||!Number.isSafeInteger(budget)||budget<100)throw Error('budget_or_key');
 const input=checkInput(raw),hash=sha(JSON.stringify(input)),old=db.prepare('SELECT * FROM orders WHERE buyer=? AND request_key=?').get(buyer,k) as any;
 if(old){if(old.input_hash!==hash)throw Error('idempotency_conflict');return JSON.parse(old.quote);}
 if(!new Ajv({strict:true}).compile(input.schema)(input.sample))throw Error('invalid_sample');
 const artifact=buildPack(input.schema,input.sample),id=randomUUID(),expires=Date.now()+300000;
 const payload={order_id:id,buyer_hash:buyer,sku:'json-validation-pack',sku_version:'1',input_sha256:hash,artifact_sha256:sha(artifact),artifact_bytes:artifact.length,amount_minor:100,currency:'USD',merchant_profile:profile,environment:'sandbox',expires_at:new Date(expires).toISOString(),terms_version:'sandbox-evaluation-v1',payment_url:origin+'/v1/orders/'+id+'/pay',result_url:origin+'/v1/orders/'+id+'/artifact'};
 const result={quote:payload,jws:jws(payload)};db.prepare('INSERT INTO orders(id,buyer,request_key,input_hash,quote,expires,state,artifact) VALUES(?,?,?,?,?,?,?,?)').run(id,buyer,k,hash,JSON.stringify(result),expires,'quoted',artifact);return result;
}
const bearer=(q:express.Request)=>(q.get('Authorization')||'').replace(/^Bearer /,'');
app.post('/v1/quotes',(q,r)=>r.set('Cache-Control','no-store').json(quote(q.body.input,bearer(q),q.get('Idempotency-Key')||'',q.body.max_amount_minor??100)));
app.get('/v1/orders/:id',(q,r)=>{const row=order(q.params.id,bearer(q));r.set('Cache-Control','no-store').json({order_id:row.id,state:row.state,receipt:row.receipt?JSON.parse(row.receipt):null});});
app.get('/v1/orders/:id/artifact',(q,r)=>{const row=order(q.params.id,bearer(q));if(row.state!=='ready')return r.status(409).json({state:row.state});r.set({'Content-Type':'application/zip','Content-Disposition':'attachment; filename="validation-pack.zip"','Cache-Control':'no-store','X-Artifact-SHA256':sha(row.artifact)}).send(Buffer.from(row.artifact));});
app.post('/v1/orders/:id/pay',async(q,r,next)=>{let claimed=false;try{
 const row=order(q.params.id,q.get('X-Order-Token')||'');if(row.state==='ready')return r.json({receipt:JSON.parse(row.receipt),result_url:origin+'/v1/orders/'+row.id+'/artifact'});
 if(row.state!=='quoted')return r.status(409).json({state:row.state,action:'reconcile_do_not_repay'});if(row.expires<Date.now())return r.status(410).end();
 const credential=q.get('Authorization');if(credential){const c=db.prepare("UPDATE orders SET state='payment_pending' WHERE id=? AND state='quoted'").run(row.id);if(Number(c.changes)!==1)return r.status(409).end();claimed=true;}
 const headers=new Headers({'content-type':'application/json'});if(credential)headers.set('Authorization',credential);
 const paid=await mpp.charge({amount:'1.00'})(new Request(origin+'/v1/orders/'+row.id+'/pay',{method:'POST',headers,body:'{}'}));let response:Response;
 if(paid.status===402){if(claimed)db.prepare("UPDATE orders SET state='payment_uncertain' WHERE id=?").run(row.id);response=paid.challenge;}
 else{if(!claimed)throw Error('unclaimed_payment');const payload={type:'delivery_available',order_id:row.id,environment:'sandbox',quote_sha256:sha(row.quote),artifact_sha256:sha(row.artifact),artifact_bytes:row.artifact.length,issued_at:new Date().toISOString()};const receipt={payload,jws:jws(payload)};response=paid.withReceipt(Response.json({receipt,result_url:origin+'/v1/orders/'+row.id+'/artifact'}));const saved:Record<string,string>={};response.headers.forEach((v,k)=>{saved[k]=v;});db.prepare("UPDATE orders SET state='ready',receipt=?,payment_headers=? WHERE id=? AND state='payment_pending'").run(JSON.stringify(receipt),JSON.stringify(saved),row.id);}
 response.headers.forEach((v,k)=>r.setHeader(k,v));r.setHeader('Cache-Control','no-store');r.status(response.status).send(Buffer.from(await response.arrayBuffer()));
 }catch(e){if(claimed)db.prepare("UPDATE orders SET state='payment_uncertain' WHERE id=? AND state='payment_pending'").run(q.params.id);next(e);}});
app.post('/mcp',async(q,r,next)=>{const server=new McpServer({name:'commerceos-seller',version:'0.1.2'}),transport=new StreamableHTTPServerTransport({sessionIdGenerator:undefined});const result=(x:unknown)=>({content:[{type:'text' as const,text:JSON.stringify(x)}]});server.tool('catalog',{},async()=>result(catalog));server.tool('capabilities',{},async()=>result(card));server.tool('quote',{input:z.object({schema:z.record(z.unknown()),sample:z.unknown()}),order_token:z.string(),request_key:z.string(),max_amount_minor:z.number().int()},async a=>result(quote(a.input,a.order_token,a.request_key,a.max_amount_minor)));server.tool('order_status',{order_id:z.string(),order_token:z.string()},async a=>{const row=order(a.order_id,a.order_token);return result({state:row.state,receipt:row.receipt?JSON.parse(row.receipt):null});});r.on('close',()=>{void transport.close();void server.close();});try{await server.connect(transport);await transport.handleRequest(q,r,q.body);}catch(e){next(e);}});
app.get('/mcp',(_q,r)=>r.status(405).end());app.delete('/mcp',(_q,r)=>r.status(405).end());
app.use((_e:any,_q:express.Request,r:express.Response,_n:express.NextFunction)=>{if(!r.headersSent)r.status(400).json({error:'request_rejected',note:'Never repay uncertain orders'});});
app.listen(Number(process.env.PORT||4242),'127.0.0.1');
