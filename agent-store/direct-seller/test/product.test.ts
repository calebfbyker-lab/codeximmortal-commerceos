import {test} from 'node:test';import assert from 'node:assert/strict';import {unzipSync,strFromU8} from 'fflate';import {checkInput,buildPack,sha} from '../src/product.js';
const x={schema:{type:'object',properties:{name:{type:'string'}},required:['name'],additionalProperties:false},sample:{name:'CommerceOS'}};
test('valid bounded schema',()=>assert.deepEqual(checkInput(x),x));
test('unsupported refs denied',()=>assert.throws(()=>checkInput({...x,schema:{...x.schema,$ref:'#'}})));
test('ZIP hashes',()=>{const z=unzipSync(buildPack(x.schema,x.sample));for(const [name,hash] of Object.entries(JSON.parse(strFromU8(z['manifest.json']))))assert.equal(sha(z[name]),hash);});
