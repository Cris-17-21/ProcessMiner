# ProcessMiner — instrucciones del repositorio

## Fuente de verdad
- `ProcessMiner_Contexto_Codex.md` es el contrato de producto, alcance, arquitectura AWS, dominio, y criterios de evaluación. Leerlo antes de cambiar alcance o decisiones arquitectónicas.
- `TASKS.md` mantiene hitos, dependencias, estado y criterios de aceptación.

## Principios de implementación
- Priorizar MVP P0: cargar/mapear/validar CSV, motor puro determinista, DFG/variantes/métricas con evidencia, flujo AWS verificable, frontend funcional y copiloto real Bedrock.
- Mantener el motor analítico independiente de AWS. No simular integraciones cloud como reales; configuración ausente debe producir estado/bloqueo explícito.
- Datos de demo exclusivamente sintéticos, generador reproducible, nunca incluir secretos o datos personales.
- Preservar originales, orden de origen, duplicados legítimos y señalar incertidumbre. UTC internamente; no adivinar fechas ambiguas.
- Duraciones en segundos en contratos; fechas ISO-8601 UTC; serialización JSON sin NaN/Infinity.
- Evitar servicios fuera de arquitectura o alcance. No desplegar recursos facturables ni cargar recursos cloud sin autorización explícita.
- Implementar incrementos verticales pequeños y mantener el contrato API sincronizado con OpenAPI.
- Toda cifra debe derivar de datos procesados y enlazarse a su denominador/evidencia cuando aplique.

## Desarrollo local
- Motor Python estándar (sin PM4Py); Pytest para pruebas.
- Ejecutar pruebas desde `backend`: `python -m pytest`.
- Generar dataset desde raíz: `python datasets/generator.py`.
- No agregar dependencias sin necesidad demostrada y revisar compatibilidad con Lambda.
