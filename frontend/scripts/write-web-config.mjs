import { writeFile } from 'node:fs/promises';

const {
  PROCESSMINER_API_URL: apiUrl,
  PROCESSMINER_COGNITO_CLIENT_ID: clientId,
  PROCESSMINER_AWS_REGION: region,
} = process.env;
if (!apiUrl || !clientId || !region) {
  throw new Error('Set PROCESSMINER_API_URL, PROCESSMINER_COGNITO_CLIENT_ID and PROCESSMINER_AWS_REGION.');
}
const endpoint = new URL(apiUrl);
if (endpoint.protocol !== 'https:' || endpoint.origin !== apiUrl
    || !endpoint.hostname.endsWith('.execute-api.' + region + '.amazonaws.com')
    || !/^[a-z0-9]+$/.test(clientId)) {
  throw new Error('Invalid AWS web configuration.');
}
await writeFile(new URL('../dist/processminer/browser/aws-web.json', import.meta.url),
  JSON.stringify({apiUrl, clientId, region}) + '\n');
