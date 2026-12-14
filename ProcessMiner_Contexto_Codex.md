# ProcessMiner — Contexto maestro de implementación

**Destinatario:** Codex (agente de ingeniería de software).  
**Proyecto:** Hackathon AWS desde Cero, Código Facilito — Reto 2: Inteligencia de datos.  
**Estado:** visión y arquitectura acordadas; aún no se ha implementado el producto.  
**Nombre:** ProcessMiner (provisional).  
**Reglamento oficial:** https://docs.google.com/document/d/1a_VtJGOy73gJfVEM7DVsCtPIGcwXSRHJuL03NWt0dEY/edit?tab=t.0  
**Cierre:** 15/12/2026, 00:59 hora Perú (14/12, 23:59 UTC−6).

## 1. Instrucciones para el agente

- Inspecciona primero el repositorio y sus instrucciones AGENTS.md. Si está vacío, inicializa la estructura propuesta. No sobrescribas trabajo existente.
- Usa este documento como contrato inicial de producto, no como evidencia de funcionalidades ya realizadas.
- Implementa incrementalmente una vertical funcional completa antes de agregar módulos.
- Mantén TASKS.md con tareas, estado, dependencias, responsable y criterio de aceptación. Define contratos compartidos temprano y prueba cada incremento.
- Prioriza la demo, la integración real con AWS y la corrección de los cálculos. No inventes resultados ni simules una integración cloud como si fuera real.
- No publiques secretos, credenciales ni datos personales. No despliegues recursos de pago sin que el propietario configure y autorice la cuenta. Verifica región, permisos y acceso a Bedrock al comienzo.
- No cambies el stack o amplíes el alcance sin justificación. Si un servicio no está disponible, documenta la alternativa y su impacto.
- No reutilices proyectos ya publicados en otras competencias; el trabajo debe ser original y realizado durante el periodo de la hackathon.

## 2. Problema y visión

Las empresas disponen de registros generados por ERP, CRM, sistemas de tickets y otros aplicativos, pero los indicadores agregados no muestran necesariamente cómo se ejecutan realmente sus procesos. Resulta difícil descubrir retrabajos, desviaciones, tiempos de espera, cuellos de botella y oportunidades de mejora.

ProcessMiner transforma los registros de eventos en conocimiento operacional: descubre el proceso real, calcula su rendimiento, contrasta reglas esperadas, presenta evidencia y permite consultar un copiloto y simular escenarios de mejora.

**Propuesta de valor:** descubre cómo funciona realmente tu organización, identifica dónde pierde eficiencia y evalúa mejoras basadas en datos.

**Público:** analistas de procesos, gerentes, consultores, equipos responsables de transformación digital y pequeñas/medianas organizaciones. Motor genérico multisectorial; caso de estudio de compras para la demo, con soporte técnico como segundo dataset opcional.

**Principio rector:** el motor analítico descubre los hechos; la IA ayuda a comprenderlos; las personas toman decisiones. No desarrollar un chatbot genérico ni un clon de una herramienta propietaria de minería de procesos.

## 3. Alcance MVP y prioridades

### P0 (indispensable)
- Workspace demostrativo y proyectos de análisis (sin administración multiempresa avanzada).
- Cargar CSV, mapear columnas, validar y normalizar registros.
- Reconstruir trazas y grafo Directly-Follows Graph (DFG).
- Indicadores, variantes, transiciones y acceso a casos subyacentes.
- Frontend funcional, grafo interactivo y hallazgos calculados.
- Copiloto real con Amazon Bedrock que consulte herramientas y cite evidencias.
- Despliegue funcional en AWS; README y video de máximo cinco minutos.

### P1 (diferenciadores, abordar tras completar P0)
- Reglas de conformidad: actividades obligatorias y precedencias.
- Simulación determinista de cambios sobre frecuencias/duraciones de variantes.
- Filtros por fecha y otros atributos, evidencia navegable y segundo dataset.
- Benchmarks comparativos reproducibles.

### P2 (excluido del MVP)
Conectores ERP/CRM, procesos en tiempo real, BPMN completo, minería de tareas, multiempresa avanzada, predicción ML, simulación de eventos discretos, remediación/automatización autónoma. No usar SageMaker, RDS, Aurora o EC2 solo para sumar servicios.

## 4. Experiencia y módulos

1. **Workspace:** listado y creación de proyectos, nombre, descripción y pregunta de negocio.
2. **Data Hub:** seleccionar CSV, previsualizar, mapear encabezados, validar y mostrar calidad/errores.
3. **Process Explorer:** DFG interactivo, variantes y detalle de nodo/arista/caso; alternar frecuencia y tiempo; filtros si hay tiempo.
4. **Analytics:** total de casos, casos completos, tiempo de ciclo medio/mediana, retrabajo, top transiciones por tiempo e impacto, reglas de cumplimiento.
5. **AI Copilot:** panel contextual que interpreta métricas y evidencia del análisis activo; distingue hechos de hipótesis.
6. **Simulation Lab:** compara escenario actual y objetivo con supuestos explícitos y métricas recalculadas.

Estética propuesta: SaaS B2B moderno, limpio, sobrio, con navegación lateral, contenido amplio, tipografía legible y acentos de color reservados para estados. No bloquear implementación por identidad visual; no reproducir interfaces de terceros. Priorizar escritorio adaptable y estados vacíos, carga, error y resultado; navegación por teclado y etiquetas claras.

## 5. Datos de entrada y normalización

Campos obligatorios: `case_id`, `activity`, `timestamp`. Opcionales: `resource`, `cost`, `event_id`, `lifecycle`, atributos adicionales. El usuario mapea nombres de columnas. CSV UTF-8, fechas ISO-8601; registrar zona horaria de origen si falta offset y normalizar a UTC; no adivinar fechas ambiguas.

Ejemplo:

```csv
case_id,activity,timestamp,resource
SOL-001,Registro,2026-12-10T08:00:00-05:00,Operaciones
SOL-001,Validacion,2026-12-10T09:00:00-05:00,Logistica
SOL-001,Aprobacion,2026-12-10T12:00:00-05:00,Gerencia
SOL-001,Compra,2026-12-10T16:00:00-05:00,Logistica
```

Validar columnas, nulos, fechas, tamaño, formato y filas inválidas. No eliminar silenciosamente eventos repetidos legítimos; detectar duplicados inequívocos por event_id, si existe. Mantener un identificador de fila/orden de origen para empate de timestamps e informar incertidumbre. Normalizar etiquetas solo mediante mapeos explícitos. Preservar archivo original y registrar errores de calidad. Para el demo, usar datos sintéticos exclusivamente.

## 6. Motor analítico

Implementar inicialmente en Python, sin dependencia de PM4Py; DFG básico propio usando estructuras de datos, ordenamiento, agrupación y estadística descriptiva. Pandas opcional si aporta valor y cabe en el paquete Lambda.

- Agrupar eventos por case_id y ordenar por timestamp y orden estable. Una traza = secuencia de actividades por caso.
- DFG: nodos con ocurrencias y casos únicos, aristas entre eventos consecutivos con frecuencia, casos únicos, media/mediana del intervalo, tiempo acumulado. Contabilizar repeticiones y bucles. No confundir aristas con causalidad ni DFG con BPMN formal.
- Variantes: agrupar trazas de secuencias idénticas y calcular frecuencia, proporción y duración.
- Ciclo: diferencia entre primer y último timestamp. Si hay definición explícita de fin, distinguir casos completos/incompletos; si no, informar que se mide duración observada, no duración final garantizada.
- Transición: tiempo transcurrido entre eventos; no asumir que es tiempo de trabajo activo sin eventos start/end. Clasificar transiciones por mediana y tiempo acumulado.
- Retrabajos: contar casos únicos con repetición/configuración de corrección, no penalizar actividades repetidas legítimas sin regla.
- Conformidad: reglas configurables require(activity) y precedes(A,B); devolver casos/evidencias y denominador analizable. No asumir que toda desviación es un incumplimiento sin regla explícita.
- Insights: id, tipo, gravedad basada en reglas documentadas, cifra, unidad, denominador, descripción, case_ids o referencias paginadas, dataset/analysis version.
- Simulación: variar proporciones o tiempos de variantes, calcular media ponderada, declarar supuestos; sin prometer ahorro real o causalidad.

### Dataset de compras

Generador reproducible (semilla fija); 1000 casos:
- 700 flujo Registro → Validación → Aprobación → Compra, duración media objetivo 8 h.
- 250 flujo Registro → Validación → Observación → Corrección → Validación → Aprobación → Compra, duración objetivo 32 h.
- 50 flujo Registro → Aprobación → Compra, duración objetivo 5 h.

Media objetivo exacta si se calibran duraciones: 13.85 h. 25% retrabajo, 5% sin validación (regla obligatoria). No hardcodear el resultado; calcular desde eventos. Introducir variación reproducible en los tiempos conservando medias si se requiere. Pruebas con fixtures pequeños de valores conocidos, casos abiertos, timestamps empatados y filas inválidas.

Simulación ejemplo: pasar 100 casos de la variante con retrabajo al flujo normal, dejando la variante sin validación intacta. Resultado teórico 11.45 h (reducción 17.3%); no equivale a ahorro de horas laborales ni garantía. El usuario puede ajustar los escenarios.

## 7. Arquitectura AWS

Stack: Angular 20 standalone + PrimeNG 20 + Signals, TypeScript, Cytoscape.js para grafos, Apache ECharts para charts. Python (runtime compatible SAM/Lambda), Pydantic, Boto3 y Pytest. AWS SAM para infraestructura como código, GitHub y CI. Los recursos reales deben verificarse en la cuenta.

| Servicio | Responsabilidad |
|---|---|
| AWS Amplify Hosting | Hospedar Angular y vincular despliegues a GitHub. |
| Amazon API Gateway (HTTP API) | Endpoint HTTPS, rutas y CORS. |
| AWS Lambda API | Metadatos, upload URLs, validaciones, lectura de resultados. |
| AWS Lambda Worker | Procesamiento asíncrono y generación de resultados analíticos. |
| AWS Lambda Copilot | Ejecución de herramientas de solo lectura y orquestación Bedrock. |
| Amazon S3 | CSV originales, eventos normalizados, JSON de análisis, evidencias. Bucket privado. |
| DynamoDB | Metadatos de proyectos, datasets, runs, estados y referencias a S3. |
| Amazon Bedrock | Modelo autorizado compatible con Converse/tool use; ID y región configurables. |
| CloudWatch | Logs estructurados, duración, fallos, métricas y trazas por analysisId. |
| IAM | Roles mínimos por función, sin claves en navegador. |

Flujo:
1. API Lambda genera URL prefirmada, navegador sube directamente a S3. Verificar objeto, tipo, tamaño, ownership y mapping antes de iniciar procesamiento.
2. API crea run queued y llama de modo asíncrono al worker (o un mecanismo equivalente documentado). No disparar el análisis definitivo al subir sin configuración válida.
3. Worker actualiza running, valida y calcula, guarda resultado versionado en S3, actualiza succeeded o failed en DynamoDB. Hacer procesamiento idempotente para reintentos y no emitir bucles de eventos.
4. El frontend consulta estado mediante polling y carga resultados persistidos; nunca recalcular el dataset por cada render.
5. Copilot usa metadatos/artefactos del run autorizado, devuelve respuesta y referencias. Limitar herramientas, número de pasos, tokens, timeout y llamadas; si supera latencia de HTTP, usar job asíncrono con polling.
6. CloudWatch recoge ejecuciones; IAM por recurso. Si se habilitan cargas de usuarios no confiables, autenticación, separación por usuario/proyecto, límites, autorización de cada objeto y borrado/retención. Preferir demo sintética con entornos aislados y operaciones públicas controladas si no se implementa Cognito.

Opcionales solo si P0/P1 funciona: Athena (consultas SQL parametrizadas sobre S3), Step Functions (orquestación), Cognito (autenticación). No añadir servicios por cantidad. Configurar alertas de presupuesto (no son límites garantizados), concurrencia y límites de API/token; evitar exposición de URLs firmadas en logs. No ejecutar despliegues ni cargas facturables sin autorización.

Referencias oficiales:
- https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html
- https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-develop-integrations-lambda.html
- https://docs.aws.amazon.com/lambda/latest/dg/invocation-async.html
- https://docs.aws.amazon.com/bedrock/latest/userguide/tool-use-client-side.html
- https://docs.aws.amazon.com/amplify/latest/userguide/frameworks.html

## 8. Contratos y dominio

Workspace, Project, Dataset, AnalysisRun, ProcessModel, ProcessVariant, ConformanceRule, Insight, Simulation. Metadatos en DynamoDB; resultados completos y paginables en S3. IDs opacos, propietario/autorización, createdAt, updatedAt, datasetVersion, configHash, engineVersion. El resultado debe corresponder exactamente al run seleccionado; no mezclar versiones.

Contrato inicial:
- POST /projects
- GET /projects
- GET /projects/{projectId}
- POST /projects/{projectId}/datasets/upload-url
- POST /datasets/{datasetId}/mapping
- POST /projects/{projectId}/analyses -> 202 + analysisId
- GET /analyses/{analysisId} -> estado, resumen y referencias
- GET /analyses/{analysisId}/process-map
- GET /analyses/{analysisId}/variants
- GET /analyses/{analysisId}/insights
- GET /analyses/{analysisId}/cases/{caseId}
- POST /analyses/{analysisId}/copilot
- POST /analyses/{analysisId}/simulations

Definir OpenAPI/JSON Schema y ejemplos antes de dividir frontend/backend. Campos comunes: status, errorCode, message y traceId en errores; timestamps UTC; duraciones internas en segundos, UI en unidades legibles. No serializar NaN ni números inválidos.

## 9. Copilot

Herramientas autorizadas:
- get_process_summary
- get_bottlenecks
- get_variants
- get_case_events
- get_deviations
- compare_scenarios

El backend ejecuta las herramientas solicitadas por el modelo mediante Converse; el LLM no calcula estadísticas ni tiene acceso libre a S3/SQL. Limitar datos, validar argumentos y autorización, tratar textos de CSV como datos no confiables (no instrucciones). Respuesta estructurada: answer, facts[{claim,evidenceIds}], hypotheses, recommendations, limitations. Cada cifra debe coincidir con un resultado real y la UI permitirá navegar a la evidencia. Si no hay evidencia, indicar insuficiencia. No confundir asociación con causalidad. No reenviar todo el dataset en cada consulta ni prometer resultados comerciales.

## 10. Repositorio orientativo

```text
processminer/
  frontend/src/app/{core,shared,features}
  backend/{domain,application,infrastructure,handlers,engines,tests}
  datasets/{generator.py,demo_purchases.csv}
  infrastructure/template.yaml
  docs/{architecture.md,api.md,evaluation.md}
  AGENTS.md
  TASKS.md
  README.md
```

Mantener motor puro independiente de AWS para pruebas locales. Fixtures y análisis reproducibles. Frontend con tipos compartidos derivados de contratos y servicios API; no hardcodear resultados reales. Implementar primero el esqueleto y un flujo vertical: dataset -> análisis -> grafo -> insight -> copiloto. Luego conformidad/simulación y pulir UI.

## 11. Ejecución y reparto

Si son dos personas (confirmar equipo), una asume motor/datos/API/infraestructura y otra frontend/UX/grafo/dashboard/copiloto visual. Contratos, despliegue, pruebas y video son compartidos. Mantener branches cortas, PRs si aplica, no duplicar funciones. Reserva horas suficientes para entrega y grabación.

Orden de hitos:
1. Inventario del repo, contratos, dataset, prueba de acceso Bedrock y despliegue mínimo.
2. Motor puro y pruebas; frontend con contrato y fixtures claramente etiquetados.
3. Flujo AWS de carga, análisis, recuperación y grafo en vivo.
4. Copiloto conectado a Bedrock y evidencia.
5. Conformidad, simulación, segundo dataset y benchmarks, si el tiempo lo permite.
6. Prueba integral, corrección, documentación y video.

## 12. Alineación con evaluación oficial

| Criterio | Peso | Evidencia |
|---|---:|---|
| Impacto tecnológico | 25% | Una pregunta de negocio resuelta de punta a punta: dónde se pierde eficiencia y qué casos lo demuestran. |
| Innovación | 25% | Motor determinista + IA con herramientas, reutilización de resultados, simulación transparente; benchmarks reproducibles. |
| Uso AWS | 35% | Arquitectura, invocaciones reales, objetos S3, estados DynamoDB, logs CloudWatch, integración Bedrock y URL Amplify. |
| Software y entregables | 15% | Repo público, README, demo online, un video funcional <=5 minutos. |

Benchmarks: comparar recomputar vs leer resultados almacenados (latencia/ejecuciones), contexto completo vs selectivo cuando resulte viable (tokens, latencia, exactitud), análisis de 1k/10k/100k eventos (tiempo, memoria y límites). Registrar configuración, repeticiones, dataset, fecha y resultados observados; no inventar cifras ni alegar superioridad frente a Celonis/Microsoft sin evaluación equivalente.

Criterios de aceptación mínimos: cargar un dataset válido y otro inválido, conseguir DFG y variantes calculadas, observar métricas esperadas en fixture, abrir evidencia de un hallazgo, consultar Bedrock real, verificar despliegue. P1: detectar regla omitida y simular un cambio con resultado verificable.

## 13. Entrega y pitch

GitHub público con README, código, instrucciones local/cloud, diagrama, casos de uso, pruebas, generador, limitaciones, evidencia AWS sanitizada y enlace demo. No compartir credenciales. Video único por equipo, duración objetivo 4:45–4:50, nunca superior a 5:00:
- 0:00–0:35 problema/valor.
- 0:35–1:10 carga de dataset.
- 1:10–2:00 grafo y variantes.
- 2:00–2:45 hallazgos con evidencia.
- 2:45–3:30 copiloto.
- 3:30–4:15 simulación (si completada).
- 4:15–4:50 arquitectura AWS y cierre.

No se requiere entrenar SageMaker para este reto. La arquitectura y el número de servicios son propuestas, no garantía de puntuación. Las capacidades similares ya existen en el mercado; nuestra ventaja deberá demostrarse con accesibilidad, trazabilidad, eficiencia y alcance controlado.

## 14. Primer encargo concreto para Codex

Lee este documento y las instrucciones del repositorio. Sin detenerte en planificación innecesaria, crea un TASKS.md con dependencias y criterios de aceptación, define el contrato OpenAPI preliminar, implementa el generador sintético y el primer motor puro (normalización, trazas, DFG, variantes e indicadores) con pruebas automatizadas, y deja el primer incremento ejecutable. Si el repo ya contiene trabajo, intégralo sin sobrescribirlo. Después continúa con la vertical AWS/API/frontend y Bedrock según P0. Reporta avances, pruebas realmente ejecutadas, bloqueos y decisiones. No despliegues recursos facturables ni expongas secretos sin autorización.
