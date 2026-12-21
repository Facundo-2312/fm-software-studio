# FM Software Studio v1.1
Plantilla de ingeniería multiagente, preparada para Facundo Mederos. Cinco roles, dos modalidades complementarias, permisos mínimos y ninguna publicación ni llamada API por defecto.

## Empezar sin costo adicional de API
Requisitos: Python 3.11+ y Git/Codex cuando se utilice la modalidad Codex. No se necesita instalar nada para la simulación.
Desde la carpeta descomprimida:
```bash
python -m unittest discover -s tests -v
python -m studio.cli init --brief examples/restaurante.md --person Facundo --mode demo
python -m studio.cli status
python -m studio.cli approve --mode demo
python -m studio.cli run
python -m studio.cli status
```
Repetir approve/run para cada etapa (seis en total). El estado SQLite se guarda en .fm-runs/project.sqlite3. Define una frase secreta local de al menos 12 caracteres al iniciar; se solicitará por terminal (sin mostrar caracteres) con cada aprobación. No uses una contraseña de otra cuenta. NO compartas la base de datos ni la frase. Demo genera marcadores simulados, no código ni respuestas de IA. El estado queda local y excluido de Git.

## Modalidad A: Codex (recomendada para comenzar)
1. Abre una carpeta de proyecto local en Codex CLI, app o IDE compatible. Copia AGENTS.md, .codex/ y studio/roles/ revisando si ya existen archivos, sin sobrescribir reglas existentes.
2. Revisa el proyecto y sus permisos antes de confiar en su configuración. El sandbox propuesto permite escribir localmente, sin red, y bloquea escalamiento. Las configuraciones específicas de roles no alteran el sandbox del padre. Si el cliente o administrador impone otra política, verifica los permisos efectivos.
3. Utiliza el siguiente prompt:
   > Actúa como coordinador de FM Software Studio. Lee AGENTS.md y las instrucciones de roles. Analiza el brief y proponeme alcance, presupuesto de uso y criterios. Espera mi aprobación antes de delegar, editar código o activar una etapa nueva. Cuando autorice, usa analista, arquitecto, desarrollador y QA según sus dependencias. No despliegues, no accedas a secretos, no hagas push ni generes gastos adicionales.
4. Autoriza cada etapa explícitamente. Para tareas independientes usa agentes en paralelo solo cuando autorices el consumo. Para trabajos con escrituras, usa worktrees/ramas diferentes, no archivos compartidos.
5. En CLI compatible, /subagents permite inspeccionar hilos. Los modelos se heredan del padre: no se fija un modelo no disponible en tu cuenta. El plan de ChatGPT/Codex tiene límites propios; delegar puede consumir más allowance.
6. Si el cliente no descubre .codex/agents, consulta su documentación y versión; utiliza los roles como prompts manuales. Esta plantilla no instala configuraciones personales ni crea agentes persistentes en tu cuenta.

## Modalidad B: Agents SDK (opcional; API facturable)
**No ejecutar estos pasos antes de autorizar instalación y gastos.** El SDK actúa como orquestador de propuestas, no como un agente autónomo con acceso a GitHub. No instala ni invoca Codex. El humano transfiere la especificación y planes aprobados a Codex para las modificaciones reales. La revisión live recibe solo las evidencias que el usuario haya incluido en el brief o historial: no lee el repositorio por sí sola.

Con autorización:
- Crear entorno virtual, escoger una versión compatible de openai-agents, instalarla y congelar las versiones verificadas. requirements-sdk.txt es referencia no bloqueada, no un lockfile.
- Configurar OPENAI_API_KEY mediante un gestor de secretos local en un proyecto API dedicado; nunca guardarlo en Git ni en el brief. Revisar precios del modelo y fijar alertas/límites de uso en la cuenta antes de empezar.
- Crear estado nuevo para live (no reutilizar el historial simulado).
```bash
python -m studio.cli --state .fm-runs/live.sqlite3 init --brief examples/restaurante.md --person Facundo --mode live
python -m studio.cli --state .fm-runs/live.sqlite3 approve --mode live --model MODELO_APROBADO
python -m studio.cli --state .fm-runs/live.sqlite3 run --mode live --model MODELO_APROBADO --authorize-api-cost
```
Cada etapa requiere aprobación autenticada nueva, vinculada a la huella del brief, historial, política, etapa y rol, y al modelo indicado. La bandera autoriza una invocación del SDK, no un precio máximo garantizado. El máximo de turnos es uno, el de salida 1800 tokens (según aplicación del proveedor), y el de entrada 24000 caracteres. Esto no garantiza un techo monetario ni elimina reintentos internos del cliente/SDK. No usar con datos sensibles; tracing del SDK se desactiva. No se habilitan tools, handoffs ni MCP en esta modalidad.

## GitHub
Repositorio público configurado: https://github.com/Facundo-2312/fm-software-studio (rama main). Para comenzar en tu equipo, clona el repositorio con `git clone https://github.com/Facundo-2312/fm-software-studio.git`, entra en `fm-software-studio` y abre la carpeta en Codex. Usar la plantilla de issues/PR incluida. La protección de main aún no está activada; mantener la revisión manual y no integrar cambios sin aprobación. No hay agentes en ejecución ni API activa. No habilitar Actions sin aprobar consumo; ci.yml.disabled es deliberadamente inactivo. Ver docs/CONTROL.md. No hay workflow de despliegue.

## Extender el equipo
Añadir archivos studio/roles/<rol>.md y .codex/agents/<rol>.toml; incorporar el rol y, si corresponde, su etapa a studio/policy.json. Actualizar el test de catálogo para reflejar el nuevo conjunto acordado. Cualquier modificación de política o instrucciones invalida aprobaciones anteriores. Para una segunda versión: roles de UX/UI, backend, frontend, DBA, seguridad y DevOps independientes.

## Alcance y límites
Es una plantilla local para coordinación, no una plataforma productiva ni un servicio de agentes desplegado. v1.1 corrige cuatro brechas:

- SQLite reserva y consume una aprobación de forma transaccional. Otros procesos quedan bloqueados mientras haya una reserva activa. Si el proceso se interrumpe abruptamente, el estado queda bloqueado: no editarlo manualmente ni reintentar; revisar el intento y crear un proyecto nuevo si corresponde.
- La identidad corresponde al operador local registrado con una frase secreta (scrypt con sal aleatoria), no a un nombre libre en cada aprobación. El modo se fija al iniciar.
- Un informe QA live estructurado inválido, bloqueado, sin evidencia o con hallazgos altos/críticos impide avanzar. Para repetir la revisión se requiere nueva aprobación humana y evidencia suficiente; no hay bypass. El informe demo es explícitamente simulado y no certifica calidad.
- Las etapas y aprobaciones viven en un almacén local; el control no autentica identidades civiles, no es multiusuario ni protege contra quien controla el mismo filesystem/proceso. En un servidor se requieren identidad externa, roles/ACL, almacenamiento y auditoría separados y control de costos. En POSIX se exige archivo privado; usar una carpeta con permisos equivalentes en Windows.

**Compatibilidad:** los estados JSON de v1.0 no se migran automáticamente (se perdería la frontera de autenticación). Conservarlos sin cambios como evidencia y crear una base SQLite nueva. Las aprobaciones de v1.0 no son válidas para v1.1. La CLI nativa de Codex y el SDK real aún no se han validado en este entorno. No hay despliegue automático ni workflows activos.
