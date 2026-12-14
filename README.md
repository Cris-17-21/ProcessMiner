# ProcessMiner

ProcessMiner is a process-mining MVP for event logs. The authoritative scope and AWS architecture are in [ProcessMiner_Contexto_Codex.md](ProcessMiner_Contexto_Codex.md); current work is tracked in [TASKS.md](TASKS.md).

## Local engine increment

Requires Python 3.10+. The analysis engine uses only the standard library.

```powershell
python datasets/generator.py
python -m pip install pytest
python -m pytest backend/tests
python backend/analyze_csv.py
```

The generator creates 1,000 synthetic procurement cases with fixed seed. The engine reports observed first-to-last event durations; without a configured terminal activity these are not guaranteed end-to-end cycle times. Repeated activities are a rework signal, not inherently an error. For timestamps without an offset, pass an IANA source zone, for example `python backend/analyze_csv.py input.csv --source-timezone America/Lima`. Install `tzdata` if your system does not provide the IANA database. The CLI emits one JSON document with the analysis and row validation errors.

The API contract draft is [docs/openapi.yaml](docs/openapi.yaml). AWS resources are not provisioned by this repository increment.

## Local workspace demo

Run `python -m backend.demo_workspace` from the project root to create a project,
register the demo CSV, save its mapping and read the analysis, graph, variants
and evidence. The workspace keeps its state in memory and exposes Python
operations. Upload uses local bytes and the simulated run completes synchronously.

Run the local HTTP adapter with `python -m backend.local_api`. It listens on
`127.0.0.1:8000` by default. Request a ticket through the API, then send the CSV
with `PUT` to the returned URL and use the returned dataset ID and version to
save the mapping. The ticket and all workspace data expire when the process
stops. This demo adapter uses local upload URLs and computes analyses synchronously.

## AWS infrastructure foundation

`infrastructure/template.yaml` defines an HTTP API, the API and worker Lambdas,
a private versioned S3 bucket, and a DynamoDB table. IAM grants reference the
specific table, function and S3 object prefixes. The foundation exposes a public
`GET /health` and IAM-signed routes for project creation, upload tickets, saved
mappings, analysis submission and result polling. The worker uses the recorded S3
object version and writes results and case evidence under the analysis ID.
The AWS adapter exposes insight and case detail routes that read this evidence. S3 and DynamoDB data are retained on stack
deletion.

With AWS SAM CLI installed, validate locally from the repository root:

    sam validate --lint --template-file infrastructure/template.yaml
    sam build --template-file infrastructure/template.yaml

To run the AWS adapter test locally, install `pytest` and `boto3`, then run
`python -m pytest backend/tests`. The test substitutes S3, DynamoDB and Lambda
calls and needs no AWS credentials. With `cfn-lint` installed,
`cfn-lint -t infrastructure/template.yaml` checks the SAM template locally.

## Frontend local

Inicia la API desde la raíz:

    python -m backend.local_api

En otra terminal, con Node.js 24:

    cd frontend
    npm ci
    npm start

Abre http://localhost:4200. Si el puerto está ocupado, usa
`npm start -- --port 4217`. El explorador ofrece los CSV sintéticos en el selector de demos.
Para cargar otro archivo, elige **Cargar CSV**, asigna las tres columnas y pulsa
**Analizar CSV**. El servidor de desarrollo redirige las peticiones de la UI a
la API local de loopback.

## Frontend con el stack AWS de la demo

Desde WSL, con la sesión AWS del perfil `default` activa y el frontend compilado,
ejecuta desde la raíz:

    python3 -m backend.aws_bridge

Abre http://127.0.0.1:4300. El puente sirve el frontend en loopback, verifica que
el plan siga Free activo al iniciar y al crear un proyecto, firma las solicitudes
con la sesión temporal de WSL y envía el CSV a S3 mediante la URL prefirmada.
La demo usa el stack existente `processminer-smoke` en `us-east-2`. Si caduca
la sesión, vuelve a ejecutar `aws login --profile default --region us-east-2`.
Para cerrar el puente, pulsa Ctrl+C en su terminal.

### Copiloto de la demo

El puente AWS activa el panel **Copiloto de procesos**. Nova Lite elige una
herramienta en una llamada a Bedrock. El puente consulta el análisis seleccionado
en AWS y compone la respuesta con los resultados calculados. Puedes abrir los
casos citados desde el panel. El puente verifica el plan antes de cada consulta,
limita la salida a 96 tokens y admite hasta 12 consultas por proceso local.
Para probar en otro puerto: `python3 -m backend.aws_bridge --port 4302`.


### Cuellos de botella en local

En el frontend local, elige **Compras** o **Soporte técnico** en el selector de
demos. Abre **Cuellos de botella**, alterna entre **Mediana** y **Tiempo
acumulado**, selecciona una transición y abre uno de sus casos. Los intervalos
miden tiempo transcurrido entre eventos consecutivos. Puedes regenerar soporte
con `python datasets/support_generator.py`.

Al abrir el frontend por primera vez, puedes elegir una demo o cargar un CSV.
El navegador conserva el ID y el nombre del último análisis completado y usa
consultas de lectura al recargar. Si reinicias la API local, sus análisis en
memoria se pierden y la página vuelve a ofrecer la carga o las demos.

### Demo de Ohio con ranking y copiloto

Abre el frontend compilado a través de `python3 -m backend.aws_bridge --port 4303`.
El worker guarda los intervalos y las contribuciones por caso para cada análisis
nuevo. El tablero y el copiloto los consultan mediante
`GET /analyses/{analysisId}/bottlenecks?sort=median|total`. Recargar recupera
el análisis anterior con consultas de lectura. Los análisis anteriores al
ranking pueden seguir abiertos, pero necesitan un análisis nuevo para generar
sus contribuciones por caso.

### Conformidad en local

Abre **Conformidad** después de cargar un análisis local. Agrega una o más
reglas de **Actividad obligatoria** u **Orden de actividades**, pulsa
**Evaluar reglas** y selecciona la regla cuyo resultado quieres revisar. Los
casos en los que no ocurre la actividad posterior no aplican a la regla de
orden. En caso de empate de timestamps, se conserva el orden de origen.
Puedes abrir un caso que incumple y, en una regla de orden, identificar el
primer evento que ocurrió sin su predecesor.

### Conformidad en la demo de Ohio

Con el frontend compilado, inicia `python3 -m backend.aws_bridge --port 4304`
en WSL. En **Conformidad**, agrega una regla y selecciona **Evaluar reglas**.
El stack guarda la evaluación en S3 con un identificador ligado al análisis
y a las reglas exactas. Dentro de la misma sesión del navegador, **Copiloto**
consulta esa evaluación y ofrece enlaces a los casos que incumplen.

### Simulación local

En el frontend conectado a la API local, elige la demo **Compras** y abre
**Simulación**. Escoge como origen la variante de 250 casos con Observación y
Corrección y como destino la variante habitual de 700 casos. Mueve 100 casos.
La duración media observada es 13.85 h y la simulada es 11.45 h. La comparación
conserva las duraciones medias de las variantes y sirve para evaluar el supuesto;
no estima mano de obra ni garantiza un ahorro real.

### AWS web access without the local bridge

The SAM stack exposes browser routes under `/web`, protected by Cognito access
tokens. Users see only analyses they create while signed in. Demo users are
created by an administrator. Usernames and passwords are provided separately
from the frontend artifacts. Use synthetic CSVs for the demo.

The browser build needs an `aws-web.json` file at its root. Its public fields
are `apiUrl`, `clientId` and `region`, taken from the stack outputs `ApiUrl`,
`WebClientId` and `WebRegion`. For a local website serving this build, use
`http://127.0.0.1:4310`. For Netlify, set the stack parameter `WebOrigin` to
the exact assigned HTTPS origin before connecting the browser to the API.
The publish directory is `frontend/dist/processminer/browser`.

The web copilot runs in a dedicated Lambda, verifies the Free account plan
before invoking Nova Lite and allows up to 12 questions per user per UTC day.
Simulation reads the stored variants and leaves the original analysis intact.

For a web build, run `npm run build:web` in `frontend` with
`PROCESSMINER_API_URL`, `PROCESSMINER_COGNITO_CLIENT_ID` and
`PROCESSMINER_AWS_REGION` set to the public stack outputs. The generated
`aws-web.json` contains identifiers only. Keep demo account passwords outside
the repo and deployment environment.
