# Gobierno y arquitectura

## Separación de responsabilidades
| Actor | Salida | Permiso esperado |
| --- | --- | --- |
| Facundo | Requisitos, presupuesto, autorizaciones | Humano; control de credenciales y releases |
| Coordinador | Plan, dependencias, informe | Lectura y consolidación local, sin publicar |
| Analista | Requisitos y criterios | Lectura, propuestas documentales |
| Arquitecto | ADR, diseño, riesgos | Lectura, propuestas documentales |
| Desarrollador | Diff y pruebas | Escritura solo en worktree/archivos asignados |
| QA | Hallazgos y pruebas | Lectura de código y tests; no aprobar producción |

La matriz describe responsabilidades y no ACL independientes de Codex. Los roles heredan permisos de la sesión. No exponer credenciales ni conectores de escritura al equipo. Las funciones sensibles se mantienen fuera de los procesos y las herramientas de agentes. Si se necesita una separación fuerte, ejecutar procesos/usuarios o contenedores distintos, con filesystem y credenciales filtrados.

## Secuencia y puertas humanas
1. Coordinador: alcance propuesto, dependencias y presupuesto de uso. Aprobación del plan.
2. Analista: requisitos funcionales/no funcionales con criterios. Aprobación del producto.
3. Arquitecto: ADR, contratos, datos, riesgos y plan. Aprobación técnica.
4. Desarrollador: implementación en rama delimitada y pruebas. Aprobación para revisar el diff y versión exacta.
5. QA: pruebas independientes, vulnerabilidades, riesgos. Bloquear si hay hallazgos críticos/altos sin resolver, pruebas fallidas o evidencia ausente. Corregir en nueva tarea y repetir revisión.
6. Coordinador: informe de preparación, release y rollback. Esto no es permiso para desplegar.
7. Extraflujo, humano: autorización explícita de merge, staging y producción, identificando SHA, destino, costo, respaldo, rollback y ventana.

v1.1 requiere autenticación del operador con frase secreta registrada al inicializar y fija la modalidad demo/live. La autorización se vincula a la huella del estado/política e identidad local y se consume mediante una transacción SQLite antes de ejecutar. Una reserva activa bloquea otros procesos; ante una interrupción abrupta, no se libera automáticamente. QA live debe devolver JSON con verdict, findings y evidence; si falta evidencia, la salida es inválida o existe un hallazgo alto/crítico, el flujo permanece en review y consume la autorización. Demo solo simula QA. Nunca se aprueba producción automáticamente.

La identidad registrada prueba conocimiento de la frase, no la identidad real de Facundo. El operador y el filesystem siguen siendo de confianza: ningún agente no confiable debe acceder a la base o al proceso. La huella no es firma digital; no hay autenticación multiusuario, servicio separado ni auditoría inmutable. El modo live requiere además autorización de costo y modelo. El operador revisa la etapa anterior antes de autorizar la siguiente.

## GitHub, previo consentimiento
- Repositorio FM Studio público por decisión del propietario; nunca incluir datos de clientes, credenciales o bases locales. Ramas fm/<issue>-<rol>; PR contra main desde rama aislada. Para proyectos de clientes, usar repositorios privados.
- Activar reglas de protección disponibles según el plan: exigir PR, checks, revisiones humanas, invalidar revisiones al introducir nuevos commits, prohibir force push y borrado y restringir bypass. Una cuenta individual que sea autora de la PR necesita otro revisor para una aprobación independiente; si no dispone de él, registrar revisión humana manual sin afirmar independencia.
- GitHub Actions: activar únicamente previa autorización; permisos contents: read, no secrets de producción, no pull_request_target, no deploy, tiempo acotado. La plantilla usa checkout@v4 como referencia; fijarlo a SHA auditado antes de activar. Configurar checks adicionales según stack (lint, unit, integration, E2E, análisis dependencias, secretos y migraciones).
- No habilitar runner privilegiado, PAT global ni tokens con escritura para agentes; usar credenciales mínimas y separadas en una integración futura. GitHub no se invoca desde el CLI Python.
- Los entornos staging/production y sus revisores dependen del plan de GitHub. Si no se dispone de protección requerida, mantener despliegue fuera de Actions, bajo control humano.
- No crear recursos ni generar gastos de API, CI, hosting o dominios sin aprobación específica. El plan/API y GitHub son facturaciones distintas; los agentes de Codex consumen allowance de ChatGPT/Codex.
- Sin pruebas de seguridad suficientes o sin restauración de respaldo ensayada, no publicar.
- Ejemplo piloto: Restaurante binacional: separación de roles, suplantación de ID de mesa/pedido, multimoneda y redondeos, idempotencia de cobro, concurrencia y transacciones, backup/restore; datos de prueba ficticios.

## Propuesta v2
Orquestador autenticado + almacén transaccional de tareas/confirmaciones + colas + ejecutores aislados por worktree + GitHub App de privilegio mínimo + auditoría por SHA + control de presupuesto y límites previos a la ejecución. Mantener el despliegue con credenciales independientes del equipo. No añadir acceso a shell remoto al SDK hasta contar con estos controles.

## Fuentes oficiales consultadas
- https://learn.chatgpt.com/docs/agent-configuration/subagents.md
- https://learn.chatgpt.com/docs/config-file/config-reference
- https://openai.github.io/openai-agents-python/running_agents/
- https://openai.github.io/openai-agents-python/guardrails/
- https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments
