# ProcessMiner — tareas de implementación

Estados: `DONE`, `IN_PROGRESS`, `TODO`, `BLOCKED`. Responsable inicial: Codex.

| ID | Estado | Dependencias | Criterio de aceptación |
|---|---|---|---|
| T01 Contratos compartidos y estructura | DONE | — | OpenAPI preliminar documenta análisis, mapa, variantes, errores y unidades; dominio evita mezclar versiones. |
| T02 Datos sintéticos compras | DONE | T01 | Generador con semilla fija produce 1,000 casos (4,700 eventos según longitud de traza), distribuciones 700/250/50 y medias 8/32/5 h; incluye fechas/atributos. 50 casos sin Validación (5%). |
| T03 Motor puro: normalización, trazas, DFG, variantes y KPIs | DONE | T01 | Implementación estándar Python, orden estable, validación explícita; calcula fixture/generado y marca duración observada. |
| T04 Integrar CLI local, pruebas y documentación | DONE | T02,T03 | Un comando analiza CSV generado y emite JSON válido; suite Pytest pasa. |
| T05 Contrato API y capa de aplicación | TODO | T01,T03 | Mapping/validación y run enlazan configHash/datasetVersion/engineVersion; schemas de petición/respuesta. |
| T06 Infra AWS SAM | IN_PROGRESS | T05 | Plantilla con API Gateway, Lambdas API/worker, S3 privado, DynamoDB e IAM mínimo; sin despliegue. |
| T07 Flujo de carga/procesamiento AWS | IN_PROGRESS | T06 | URL prefirmada, verificación objeto y mapping, worker async idempotente, resultados versionados y polling. |
| T08 Frontend Angular + PrimeNG | IN_PROGRESS | T01,T07 | Workspace/Data Hub/Explorer funcional, grafo y hallazgos derivados de API, estados vacíos/error/carga. |
| T09 Copilot Bedrock | IN_PROGRESS | T07 | Converse/tool use real configurable; herramientas limitadas y respuestas con citas verificables; sin credenciales del navegador. |
| T10 Conformidad y simulación P1 | DONE | T03 | Reglas explícitas con casos evidencia y simulación determinista con supuestos. |
| T11 Integración, despliegue y entrega | TODO | T07,T08,T09 | Prueba aceptación CSV válido/inválido, AWS real y demo; README y video <=5 min; no afirmar mediciones no observadas. |

## Hitos y bloqueos
- H1 motor local + dataset sintético + OpenAPI preliminar: T01–T04.
- H2 ejecución AWS: T05–T07. Requiere configuración/permiso de cuenta y Bedrock; no desplegar recursos facturables sin autorización.
- H3 vertical demo: T08–T09.
- H4 P1, endurecimiento y entrega: T10–T11.

## Registro de decisiones
- D1: Motor propio Python sin PM4Py según contexto maestro.
- D2: Duraciones objetivo por variante se definen como medias de duración observada; se validan los agregados sobre eventos, no se hardcodean en el análisis.
- D3: El dataset especificado son 1,000 casos, no 1,000 eventos; el generador produce 4,700 eventos porque las trazas tienen longitudes distintas.

## Avance verificado
- Generador y motor ejecutados localmente: 1,000 casos, 4,700 eventos, 250 casos con actividad repetida, 50 casos sin Validación; medias por variante 8/32/5 h. Media global observada calculada: 13.85 h (desviación de coma flotante ~2e-12 h).
- Pytest no está instalado en el intérprete disponible; suite creada, ejecución pendiente de instalar dependencia.


- AWS: prueba local de API y worker con servicios simulados y lint de la plantilla mediante cfn-lint. Pendientes SAM CLI y ejecución en una cuenta AWS.


- Frontend: primer incremento local con carga, mapeo, grafo, variantes, hallazgos y detalle de casos. Flujo comprobado en Chrome con la API local y el CSV sintético. Integración con AWS y publicación pendientes.


- Cuellos de botella local: rankings por mediana y tiempo acumulado, con contribuciones por caso. Compras y soporte verificados en Pytest y Chrome. Navegación lateral con vistas independientes y navegación del navegador.

- Carga frontend local (Chrome): mediana de tres recargas hasta datos visibles de 349 ms a 145 ms. La recarga pasó de 10 solicitudes API (5 escrituras) a 5 lecturas y ninguna escritura. La primera visita sin análisis ya no envía el CSV ni inicia un análisis.

- Ohio: ranking y evidencia de transición guardados por el worker, acceso IAM, recarga de solo lectura y copiloto verificados en Chrome con soporte sintético. Una consulta Nova Lite, 674 tokens, y caso SUP-0001 abierto desde la respuesta.

- Conformidad local: reglas configurables y casos verificables en compras (950 cumplen, 50 incumplen), soporte (80 cumplen) y soporte alterado (79 cumplen, 1 incumple). Pruebas de motor y navegador sin AWS.


- Simulación P1 local: transferir 100 compras de retrabajo al flujo habitual conserva 1.000 casos y cambia la media de 13,85 h a 11,45 h. La simulación no modifica el análisis original.

- Acceso web en Ohio: Cognito Lite y JWT, rutas por propietario, CORS con origen exacto, simulación en la API y Lambda de copiloto con Nova Lite. Chrome verificó 401 sin sesión, CSV real en S3, 11,45 h en simulación y 50 incumplimientos con enlace a PUR-0951. Netlify y push siguen pendientes.
