# Internacional Trade V6 — Publicación en el mismo repositorio y servicio

## 1. Preparación y copia del proyecto (PowerShell)

Descarga el ZIP V6 en **Descargas** y ejecuta desde PowerShell:

```powershell
$repo = "$HOME\tradelab"
$zip = "$HOME\Downloads\International_Trade_V6_Sin_Documentos_Actividad.zip"
$tmp = Join-Path $env:TEMP "InternationalTradeV6"
Expand-Archive -LiteralPath $zip -DestinationPath $tmp -Force
$src = Join-Path $tmp "International-Trade"
Test-Path (Join-Path $src "prepare_production.py")
cd $repo
git status
```

Si hay cambios locales que quieras conservar, resuélvelos antes de continuar.
Con el árbol limpio, ejecuta `git pull --ff-only origin main` y copia la V6:

```powershell
robocopy $src $repo /E /XD .git .venv __pycache__ data /XF *.pyc *.db
$obsolete = @(git ls-files | Where-Object { -not (Test-Path -LiteralPath (Join-Path $src $_)) })
$obsolete
```

**Revisa cuidadosamente** la lista `$obsolete`: serán archivos de la V5
que ya no existen en V6. Si son todos los que quieres quitar:

```powershell
$obsolete | ForEach-Object { git rm -- $_ }
```

No borres `.git`, `.venv` ni datos locales. `robocopy` puede devolver 1–7 por
archivos copiados/diferentes sin significar fallo.

## 2. Pruebas y commit

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
Remove-Item Env:APP_ENV -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Si las pruebas terminan en **OK**:

```powershell
git add -A
git diff --cached --check
git diff --cached --stat
git diff --cached --name-only
git status
```

Antes del commit confirma que no hay `.env`, contraseñas, claves, archivos `.db`,
`data/` ni `.venv` agregados. Luego:

```powershell
git commit -m "refactor: retirar documentos e incidencias y simplificar actividad"
git push origin main
git status
```

Todo queda en **main** y el historial de commits anteriores permanece.

## 3. Render (mismo servicio existente)

1. En Render abre **el servicio actualmente asociado a tu URL pública**;
   verifica **Settings → Build → Source = Chiwi21/tradelab** y rama `main`.
2. Comprueba el comando de inicio:
   `python prepare_production.py && uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
3. Conserva las variables existentes **sin publicarlas**. Confirma `APP_ENV=production`
   y que `DATABASE_URL` siga apuntando a la base Neon correcta.
4. Si `Auto-Deploy` está apagado, usa **Manual Deploy → Deploy latest commit**.
   Si está activo, el push puede haber iniciado el despliegue automáticamente.
5. Comprueba **Deploys → Logs**, estado `Live`, y abre `/health`.
6. Confirma en la web que `/admin/actividad` funciona, `/documents` devuelve 404,
   los presupuestos y operaciones abren correctamente, y soporte sigue funcionando.

**Nota:** si el servicio está administrado por un Blueprint, verifica que no se
sincronice una configuración antigua de `render.yaml` antes de desplegar.

## 4. Neon: no hay SQL destructivo que ejecutar

No cambies la cadena de conexión ni crees otra base por esta modificación.
No se han añadido tablas nuevas en la V6. Las tablas viejas como `documents`,
`document_types` o `alerts` pueden seguir físicamente en Neon y **son datos
históricos inactivos**; `create_all()` no las elimina. Nunca las borres sin
respaldo y una migración revisada.

En **Neon → SQL Editor**, elige la base correcta y ejecuta consultas de solo lectura:

```sql
SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'public'
ORDER BY table_name;

SELECT COUNT(*) AS operaciones FROM operations;
SELECT COUNT(*) AS eventos_actividad FROM audit_logs;
SELECT COUNT(*) AS escenarios FROM cost_scenarios;
SELECT COUNT(*) AS solicitudes FROM support_tickets;
```

Si buscas una limpieza física futura, crea primero una rama de respaldo de Neon,
valida todas las dependencias y prepara una migración separada. **No uses
`DROP TABLE ... CASCADE`**.
