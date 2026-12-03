# International Trade V6 — Planificación de importaciones

Portal web académico basado en **FastAPI, SQLAlchemy, Jinja2 y Python 3.12**.
Ayuda a estimar presupuestos, costos de importación, comparar fletes e identificar
posibles controles regulatorios según la categoría del producto. Los resultados
son **orientativos**: no sustituyen cotizaciones ni verificaciones oficiales.

## Funcionalidades activas

- Registro público e inicio de sesión con roles; validación de cédula en el servidor.
- Dashboard del importador con sus operaciones y presupuesto estimado.
- Calculadora de costos e impuestos con valores proporcionados por el usuario.
- Creación y administración de operaciones y sus productos.
- Diagnóstico regulatorio **preliminar** por categoría y subpartida declarada.
- Comparador aéreo/marítimo LCL y FCL dentro de cada operación.
- Escenarios de costo y expediente centrado en presupuesto y planificación.
- Administrador: usuarios y roles (sin alta manual), catálogos, presupuestos,
  **actividad de usuarios** y solicitudes de soporte con respuestas.
- Centro de ayuda con conversación y cierre/reapertura.

## Módulos eliminados en V6

- **Documentos**: ya no hay rutas, formularios, API, checklist de aprobación,
  repositorios ni modelos ORM activos de documentos.
- **Incidencias documentales**: sin motor ni pantalla de alertas operativas.
- Permanecen fuera de alcance desde V5: facturación y seguimiento de embarques.
- La **actividad** se consulta en `/admin/actividad`; el antiguo `/alerts`
  redirige a ella por compatibilidad de enlaces.

La documentación educativa sobre factura comercial, permisos y aduanas **se mantiene**
en *Guías y entidades* y en las advertencias regulatorias; no es un gestor documental.

## Local (Windows)

Desde la carpeta del proyecto ejecuta `INICIAR_INTERNATIONAL_TRADE.bat`.
Usa SQLite en `data/app.db`, sin conectar a Neon. Los datos demo se cargan solo
si eliges la opción de demostración. Usuario local `admin` / `admin123`
**exclusivamente para localhost**. No utilices esas credenciales en producción.

## Pruebas

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Producción

- El servicio web existente debe apuntar al repositorio GitHub `Chiwi21/tradelab`, rama `main`.
- `Build Command`: `pip install -r requirements.txt`.
- `Start Command`: `python prepare_production.py && uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
- Variables privadas: `DATABASE_URL`, `APP_ENV=production`, `ADMIN_USERNAME`,
  `ADMIN_PASSWORD`, `SECRET_KEY`.
- `prepare_production.py` crea tablas faltantes, valida columnas existentes y no elimina datos.
- **No ejecute `DROP TABLE` ni `migrate_legacy.py`** en Neon sin respaldo y migración aprobada.
  Las tablas antiguas no activas permanecen almacenadas si ya existían en PostgreSQL.

Revisa [PASOS_GITHUB_RENDER_NEON_V6.md](PASOS_GITHUB_RENDER_NEON_V6.md) antes del despliegue.
