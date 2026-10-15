import {generateKeyPairSync,randomBytes} from 'node:crypto';
const {privateKey}=generateKeyPairSync('ed25519');
console.log('SIGNING_PRIVATE_KEY_B64='+Buffer.from(privateKey.export({type:'pkcs8',format:'pem'}) as string).toString('base64'));
console.log('MPP_SECRET_KEY='+randomBytes(32).toString('hex'));
