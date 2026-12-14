/** Browser authentication for the hosted frontend. AWS signing stays in AWS. */
interface WebConfig {apiUrl: string; clientId: string; region: string}
let config: WebConfig | null = null;
const SESSION_KEY = 'processminer:web-session';

export async function loadWebConfig() {
  const response = await fetch('/aws-web.json');
  if (!response.ok || !response.headers.get('content-type')?.includes('application/json')) return;
  const value: WebConfig = await response.json();
  if (!/^[a-z]{2}-[a-z]+-\d$/.test(value.region)
      || !/^[a-z0-9]+$/.test(value.clientId)
      || !/^https:\/\/[a-z0-9]+\.execute-api\.[a-z0-9-]+\.amazonaws\.com$/.test(value.apiUrl)
      || !value.apiUrl.endsWith('.execute-api.' + value.region + '.amazonaws.com')) {
    throw new Error('Configuración web de AWS inválida.');
  }
  config = value;
}

export function webConfig() { return config; }

export function signOutWeb() {
  try { sessionStorage.removeItem(SESSION_KEY); } catch { /* Optional browser storage. */ }
}

export function webToken(): string | null {
  try {
    const data = JSON.parse(sessionStorage.getItem(SESSION_KEY) ?? 'null');
    if (typeof data?.token === 'string' && data.expires > Date.now()) return data.token;
  } catch { /* Session expired or unavailable. */ }
  return null;
}

export async function signInWeb(username: string, password: string) {
  if (!config) throw new Error('El acceso web no está configurado.');
  const response = await fetch('https://cognito-idp.' + config.region + '.amazonaws.com/', {
    method: 'POST',
    headers: {'Content-Type': 'application/x-amz-json-1.1',
              'X-Amz-Target': 'AWSCognitoIdentityProviderService.InitiateAuth'},
    body: JSON.stringify({
      AuthFlow: 'USER_PASSWORD_AUTH', ClientId: config.clientId,
      AuthParameters: {USERNAME: username, PASSWORD: password},
    }),
  });
  const result = await response.json();
  const token = result.AuthenticationResult?.AccessToken;
  const seconds = result.AuthenticationResult?.ExpiresIn;
  if (!response.ok || typeof token !== 'string' || typeof seconds !== 'number') {
    throw new Error('No pudimos iniciar sesión. Usa el usuario y la contraseña de la demo.');
  }
  sessionStorage.setItem(SESSION_KEY, JSON.stringify({token, expires: Date.now() + seconds * 1000}));
}
