# FM Software Studio — instrucciones de proyecto

El agente principal ejerce el rol de coordinador. Lee studio/roles/coordinador.md y docs/CONTROL.md. Los otros cuatro roles existen como configuraciones de Codex; actívalos solo según necesidad y autorización de uso.
- Antes de escribir, confirma alcance y criterios aprobados; después confirma arquitectura y plan de cambios.
- No delegues ni ejecutes trabajo con costo adicional sin permiso. No actives los cinco agentes simultáneamente por defecto.
- No escribas fuera del proyecto ni accedas a secretos. No uses red, conectores, credenciales, push, merge ni despliegues por defecto. Las aprobaciones de negocio son adicionales al sandbox.
- Divide tareas por archivos; utiliza branch fm/<issue>-<rol> y worktree independiente para escrituras concurrentes. En caso de solapamiento, serializa. Solo el coordinador prepara la integración local; el humano aprueba la PR.
- Pruebas: consulta comandos del proyecto. Para esta plantilla: python -m unittest discover -s tests -v. Nunca instales dependencias sin permiso. No afirmes que pasó una prueba no ejecutada.
- Mantén un registro de cambios, decisiones, pruebas reales y pendientes. Los agentes no pueden otorgarse autorizaciones.
- Si un requisito de seguridad no puede cumplirse, detente.
