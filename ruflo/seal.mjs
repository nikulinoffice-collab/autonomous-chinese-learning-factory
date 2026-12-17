// The key and database travel only through private pipes. No third-party modules.
import {createCipheriv, createDecipheriv, randomBytes} from 'node:crypto';
import {readFileSync} from 'node:fs';
const input = readFileSync(0);
const key = input.subarray(0,32);
const data = input.subarray(32);
const aad = Buffer.from('acl-factory/state-v1');
if (process.argv[2] === 'seal') {
  const nonce = randomBytes(12);
  const c = createCipheriv('aes-256-gcm', key, nonce);
  c.setAAD(aad);
  process.stdout.write(Buffer.concat([nonce,c.update(data),c.final(),c.getAuthTag()]));
} else {
  const d = createDecipheriv('aes-256-gcm', key, data.subarray(0,12));
  d.setAAD(aad);
  d.setAuthTag(data.subarray(-16));
  process.stdout.write(Buffer.concat([d.update(data.subarray(12,-16)),d.final()]));
}
