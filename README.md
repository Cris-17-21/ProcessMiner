# ProcessMiner

**Minería de procesos para convertir registros de eventos en evidencia operativa.** ProcessMiner ayuda a descubrir cómo se ejecutan realmente los procesos, dónde se acumulan las esperas, qué casos se desvían de las reglas y qué cambiaría bajo un escenario de mejora.

- **Demo pública en Netlify:** [https://process-minerr.netlify.app](https://process-minerr.netlify.app/)
- **Repositorio:** [Cris-17-21/ProcessMiner](https://github.com/Cris-17-21/ProcessMiner)
- **Región AWS de la demo:** `us-east-2` (Ohio)
- **Video de presentación:** agregar aquí el enlace al video final (máximo 5 minutos).

## El problema que resolvemos

Los ERP, CRM y sistemas de tickets guardan eventos, pero los reportes habituales muestran principalmente promedios e indicadores agregados. Esos indicadores no explican por qué un caso demora, qué secuencia ocurrió ni dónde se repite el trabajo.

ProcessMiner analiza un CSV de eventos y presenta el proceso observado con métricas y casos concretos. El motor determinista calcula los resultados; el copiloto de IA interpreta esos resultados y enlaza sus respuestas con evidencia. Las personas deciden qué acciones tomar.

## Qué puedes explorar

- Cargar un archivo CSV o elegir uno de los conjuntos de datos de demostración preparados.
- Validar y mapear columnas de caso, actividad y fecha/hora.
- Ver el mapa de transiciones observadas (DFG), las variantes y los indicadores.
- Encontrar cuellos de botella por mediana o por tiempo acumulado y abrir casos que contribuyen a cada transición.
- Definir reglas de conformidad para actividades obligatorias y orden entre actividades; revisar y abrir los casos que incumplen.
- Comparar escenarios de simulación con supuestos visibles, sin alterar el análisis original.
- Consultar al copiloto sobre el análisis activo y navegar desde sus respuestas hasta las evidencias disponibles.

## Probar la demo en línea

1. Abre [ProcessMiner](https://process-minerr.netlify.app/).
2. Inicia sesión con el usuario de prueba **`processminer-test`**. La contraseña se entrega por separado al equipo evaluador o a quienes deban probar la cuenta; no está incluida en este repositorio público.
3. En el selector superior, elige **Compras** o **Soporte técnico**. La web carga el CSV sintético preparado y lo envía al flujo de análisis en AWS; no necesitas descargarlo ni mapearlo manualmente.
4. Espera a que aparezca **Análisis completado** y revisa **Resumen**, **Mapa de proceso**, **Variantes**, **Cuellos de botella**, **Conformidad**, **Simulación**, **Hallazgos** y **Copiloto** desde la navegación lateral.
5. Para probar un archivo propio, pulsa **Cargar CSV** y selecciona un archivo CSV en UTF-8 de hasta 10 MiB. Asigna `case_id`, `activity` y `timestamp`; las fechas de los archivos incluidos ya están en formato ISO-8601 UTC.

### Archivos de datos incluidos

| Archivo | Contenido sintético | Qué permite observar |
|---|---|---|
| [`datasets/demo_purchases.csv`](datasets/demo_purchases.csv) | 1.000 casos y 4.700 eventos: 700 flujos estándar, 250 con retrabajo y 50 que omiten Validación. | Variantes, repetición, transiciones, incumplimiento de una regla de Validación y simulación. La media observada del conjunto generado es 13,85 h. |
| [`datasets/demo_support.csv`](datasets/demo_support.csv) | 80 casos de soporte, con rutas de resolución directa y escalamiento. | Comparar cuellos de botella por mediana y tiempo total, abrir casos y probar reglas configurables. |

Los dos archivos son ficticios y reproducibles. Puedes volver a generarlos desde la raíz del repositorio:

```bash
python3 datasets/generator.py
python3 datasets/support_generator.py
```

La aplicación incluye estos mismos CSV en el selector de demostraciones. Los registros no representan clientes ni operaciones reales.

## Servicios de AWS utilizados

| Servicio | Función dentro de ProcessMiner |
|---|---|
| **Amazon Cognito User Pools** | Autentica el acceso web y emite tokens. La API identifica al propietario de los análisis a partir del token. |
| **Amazon API Gateway HTTP API** | Expone la API HTTPS, protege las rutas web con JWT de Cognito y aplica CORS al origen del sitio. |
| **AWS Lambda — función de API** | Gestiona proyectos y conjuntos de datos, genera direcciones de carga prefirmadas, inicia análisis y entrega resultados y evidencias. |
| **AWS Lambda — función de procesamiento** | Lee la versión del CSV guardada en S3, ejecuta el motor Python y persiste el resultado del análisis. |
| **AWS Lambda — función del copiloto** | Consulta herramientas de lectura acotadas sobre el análisis del usuario y coordina la respuesta del copiloto. |
| **Amazon S3** | Almacena de forma privada los CSV, resultados y evidencias. El navegador carga archivos con una URL prefirmada. |
| **Amazon DynamoDB** | Guarda metadatos de proyectos, archivos de datos, configuraciones y ejecuciones, incluidos su estado y propietario. |
| **Amazon Bedrock — Nova Lite** | Genera respuestas del copiloto a partir de cifras y evidencias obtenidas por herramientas del servidor. El modelo no calcula los indicadores ni recibe acceso libre al depósito de archivos. |
| **Amazon CloudWatch Logs** | Recibe los registros de las funciones Lambda para observar ejecuciones y errores. |
| **AWS IAM** | Limita las acciones de cada función a los recursos y operaciones que necesita. |

**Netlify** aloja la interfaz web; no es un servicio AWS. **GitHub** aloja el código fuente. La infraestructura AWS está definida como código en [`infrastructure/template.yaml`](infrastructure/template.yaml) mediante AWS SAM.

### Flujo de datos

```mermaid
flowchart LR
    U[Persona evaluadora] --> N[Interfaz Angular en Netlify]
    N --> C[Amazon Cognito]
    N -->|JWT: API HTTPS| A[API Gateway HTTP API]
    A --> L[AWS Lambda: función de API]
    L --> D[(DynamoDB: metadatos y estado)]
    L -->|URL prefirmada| N
    N -->|CSV sintético| S[(Amazon S3 privado)]
    L -->|invocación asíncrona| W[AWS Lambda: función de procesamiento]
    W --> S
    W --> D
    N -->|consulta autenticada| A
    N -->|pregunta autenticada| P[AWS Lambda: función del copiloto]
    P -->|herramientas de solo lectura| S
    P --> B[Amazon Bedrock: Nova Lite]
    L --> CW[CloudWatch Logs]
    W --> CW
    P --> CW
```

El motor de minería se ejecuta en Python y no depende de AWS: valida eventos, conserva el orden de origen para resolver empates, reconstruye trazas, calcula el grafo de relaciones directamente sucesivas, agrupa variantes y obtiene métricas desde los registros. AWS se encarga de la autenticación, el almacenamiento, la ejecución y la exposición del sistema.

## Ejecutar localmente

Requisitos: Python 3.10 o superior, Node.js 24 y npm. El modo local usa el adaptador en memoria y no necesita credenciales ni recursos de AWS.

En la raíz del repositorio, inicia la API local:

```bash
python3 -m backend.local_api
```

En otra terminal:

```bash
cd frontend
npm ci
npm start
```

Abre [http://localhost:4200](http://localhost:4200), elige **Compras** o **Soporte técnico**, o carga uno de los archivos en `datasets/`. Para ejecutar las pruebas automatizadas del servidor, instala Pytest y ejecuta:

```bash
python3 -m pip install pytest
python3 -m pytest backend/tests
```

## Tecnologías

- **Interfaz web:** Angular 20, TypeScript, PrimeNG, Cytoscape.js y Papa Parse.
- **Servidor y motor:** Python; motor analítico propio con librería estándar y Boto3 para la integración con AWS.
- **Infraestructura:** AWS SAM / CloudFormation.
- **Pruebas del servidor:** Pytest.

## Alcance y precisión

- El grafo de relaciones directamente sucesivas (DFG) muestra transiciones observadas; no es un modelo BPMN ni demuestra causalidad.
- La duración se mide entre eventos registrados. No equivale a horas de trabajo activo; sin una actividad final explícita también puede ser solo la duración observada hasta el último evento.
- Las desviaciones se consideran incumplimientos solo frente a reglas explícitas. Una actividad repetida es una señal de retrabajo, no necesariamente un error.
- La simulación recalcula promedios bajo el supuesto indicado; no garantiza ahorros ni predice causalidad.
- El MVP trabaja con registros CSV. No incluye conectores directos a ERP/CRM ni análisis en tiempo real.
- Usa únicamente los conjuntos de datos sintéticos incluidos para la presentación pública.
- Los costos y créditos de AWS dependen de la cuenta y el uso. El plan gratuito no es una garantía universal de costo cero; desplegar o ejecutar el sistema en otra cuenta puede generar cargos.

## Seguridad para la evaluación

- La contraseña del usuario de prueba **no se publica** en GitHub, en el frontend ni en el archivo de configuración de Netlify. Entrégala a los evaluadores por un canal separado y controlado.
- `aws-web.json` solo contiene la dirección de la API, el identificador de cliente de Cognito y la región; no debe contener claves ni contraseñas.
- No cargues datos personales, confidenciales o de clientes a la demo.
- La autenticación web usa tokens de Cognito; los secretos de AWS no se envían al navegador.

## Documentación del proyecto

- [Contexto de producto, arquitectura y evaluación](ProcessMiner_Contexto_Codex.md)
- [Contrato OpenAPI](docs/openapi.yaml)
- [Plantilla AWS SAM](infrastructure/template.yaml)
- [Tareas e hitos](TASKS.md)
