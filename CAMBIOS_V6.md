# Cambios V6 (sobre V5)

- Fuera del flujo: Gestión documental (rutas HTML/REST, modelos, servicios,
  repositorios, formularios, catálogos y documentos de demostración).
- Fuera del flujo: generación, resolución y presentación de incidencias.
- Nuevo panel `/admin/actividad`: consulta exclusiva de `audit_logs`.
- `/alerts` redirige al panel anterior para enlaces guardados; las antiguas
  acciones `/alerts/generate`, `/alerts/{id}/resolve` y `/api/alerts` no existen.
- Dashboard y expediente centrados en productos, presupuestos y escenarios;
  se conservó el diagnóstico regulatorio **orientativo**, sin confundirlo
  con validación oficial.
- Presupuestos declarados: no equivalen a ingresos del negocio.
- Ninguna tabla histórica se elimina automáticamente de Neon.
- Pruebas originales de los módulos eliminados sustituidas por pruebas de
  regresión que comprueban sus rutas deshabilitadas.
- La versión no fue subida a GitHub, Render ni Neon por este paquete.
