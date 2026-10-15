import {createHash} from 'node:crypto';
import {zipSync,strToU8} from 'fflate';
export const sha=(x:string|Uint8Array)=>createHash('sha256').update(x).digest('hex');
export function checkInput(raw:unknown):{schema:Record<string,unknown>,sample:unknown}{
 const x=raw as any;
 if(!x||typeof x!=='object'||Object.keys(x).some(k=>!['schema','sample'].includes(k))||!Object.hasOwn(x,'sample')||Buffer.byteLength(JSON.stringify(x))>32768)throw Error('input');
 const s=x.schema;
 if(!s||s.type!=='object'||s.additionalProperties!==false||!s.properties||typeof s.properties!=='object'||Array.isArray(s.properties)||Object.keys(s).some(k=>!['type','properties','required','additionalProperties'].includes(k)))throw Error('schema');
 const fields=Object.entries(s.properties);if(fields.length>50)throw Error('fields');
 for(const [k,v] of fields){const a=v as any;if(k.length>128||['__proto__','constructor','prototype'].includes(k)||!a||Object.keys(a).length!==1||!['string','number','integer','boolean','null'].includes(a.type))throw Error('primitive fields only');}
 if(s.required&&(!Array.isArray(s.required)||s.required.some((k:any)=>typeof k!=='string'||!Object.hasOwn(s.properties,k))))throw Error('required');
 return x;
}
export function buildPack(schema:Record<string,unknown>,sample:unknown){
 const values:Record<string,string>={
 'schema.json':JSON.stringify(schema,null,2),'sample.json':JSON.stringify(sample,null,2),
 'validate.mjs':`import fs from 'node:fs';
import Ajv from 'ajv';
const v=new Ajv({strict:true}).compile(JSON.parse(fs.readFileSync('schema.json','utf8')));
const valid=v(JSON.parse(fs.readFileSync('sample.json','utf8')));
console.log(JSON.stringify({valid,errors:v.errors}));process.exitCode=valid?0:1;
`,
 'package.json':JSON.stringify({private:true,type:'module',scripts:{test:'node validate.mjs'},dependencies:{ajv:'^8.17.1'}}),
 'README.md':'# Validation pack\nRun npm install then npm test. Node >=20; network required to install dependencies.\n'};
 values['manifest.json']=JSON.stringify(Object.fromEntries(Object.entries(values).map(([k,v])=>[k,sha(v)])),null,2);
 return Buffer.from(zipSync(Object.fromEntries(Object.entries(values).map(([k,v])=>[k,[strToU8(v),{mtime:new Date('2020-01-01T00:00:00Z')}]])) as any));
}
