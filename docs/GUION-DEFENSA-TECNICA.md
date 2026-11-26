# Guión de defensa técnica — International Trade (TradeLab)

> Documento de estudio para la presentación del miércoles.
> Cada afirmación técnica tiene **archivo:línea** para abrirlo en vivo.
> Regla de oro: **no afirmar nada que no se pueda mostrar en pantalla o en el código.**

---

## 0. Cómo estudiar esto (3 pasadas)

| Pasada | Qué hacer | Tiempo |
|---|---|---|
| 1. Entender | Leer secciones 1 a 5 sin memorizar. | 45 min |
| 2. Ensayar | Decir el guión en voz alta con cronómetro, sin mirar. | 40 min |
| 3. Ensayar con demo | Hacer clics reales en el sistema mientras hablas. | 30 min |

Si solo tienes una hora: estudia la **sección 1 (veredicto)**, la **sección 4 (demo)** y la **sección 6 (preguntas)**. Con eso sobrevives cualquier defensa.

---

## 1. Veredicto: ¿está cubierto todo?

Respuesta corta y honesta: **el núcleo sí; lo que falta está identificado y justificado.**
Esa frase es mejor que decir "todo está completo", porque el profesor puede comprobarlo.

| Tema que pidió | Estado | Dónde se demuestra | Cómo lo digo |
|---|---|---|---|
| Arquitectura / core | **Cubierto** | `app/main.py`, `app/dependencies.py`, capas | "Una petición pasa por 4 saltos: router → servicio → repositorio → ORM" |
| SOLID (5/5) | **Cubierto con pruebas** | `tests/test_solid.py` | "Cada principio tiene una prueba que lo verifica" |
| Framework (FastAPI) | **Cubierto** | `app/main.py`, `Depends`, Pydantic | "DI, validación, middleware, manejo de errores, OpenAPI" |
| ORM (SQLAlchemy 2) | **Cubierto** | `app/models/`, `app/repositories/` | "Mapeo declarativo, carga anticipada, transacciones" |
| Patrones de diseño | **Cubierto (6 reales)** | Repositorio, servicio, estrategia, fábrica, adaptador, DI | "No inventé patrones: cada uno resuelve un problema concreto" |
| Transacciones | **Cubierto con pruebas** | `commit=False` + `tests/test_transactions.py` | "Un solo commit; si algo falla, rollback total" |
| Diseño de base de datos | **Cubierto** | 26 tablas, FK, índices, `NUMERIC` | "Normalizada, con políticas de borrado e índices en claves foráneas" |
| **Caché** | **No implementado (decisión)** | No hay código de caché | "No lo puse porque los datos son por usuario y volátiles; así lo haría" |
| Migraciones | **Parcial** | `create_all` + `prepare_production.py` | "Para producción real el siguiente paso es Alembic" |
| Seguridad | **Parcial** | bcrypt, sesión firmada, autorización | "Falta CSRF y rate limiting; lo tengo identificado" |
| Async / colas | **No** | Handlers `def` (threadpool) | "Síncrono es suficiente para este volumen; así migraría" |
| Integraciones reales, IA, pagos | **No** | — | "No lo afirmo: no existe" |

**Frase para decir al inicio:**
> "El núcleo transaccional y el diseño están completos y probados con 81 pruebas. Lo que no está implementado —caché, migraciones automáticas, integraciones externas— lo presento como siguiente etapa, no como si ya existiera."

---

## 2. El sistema en 60 segundos

**Números reales (para decir de memoria):**

- **13 routers**, **9 servicios de dominio** (+ 3 módulos de apoyo: alertas automáticas, conversión de flete y expediente), **9 repositorios**, **7 grupos de esquemas**, **26 tablas**, **81 pruebas**.
- Stack: **FastAPI 0.142 + Starlette + Jinja2 + SQLAlchemy 2.1 + Pydantic v2 + bcrypt + psycopg 3**.
- Producción: **PostgreSQL (Neon) + Render**; local: **SQLite**.
- Renderizado en servidor (HTML) y además **API JSON** en `/api/...`.

**Diagrama para dibujar en la pizarra:**

```
Navegador
   │  HTTP (form o JSON)
   ▼
Router            app/routers/*.py        ← valida forma, elige respuesta
   │  Depends
   ▼
Servicio          app/services/*.py       ← reglas de negocio + transacción
   │  Protocol (interfaz)
   ▼
Repositorio       app/repositories/*.py   ← consultas SQLAlchemy
   │  ORM
   ▼
PostgreSQL / SQLite
```

**Frase:**
> "El router no sabe SQL. El servicio no sabe HTTP. El repositorio no sabe reglas de negocio. Cada capa cambia por un motivo distinto."

---

## 3. Guión minuto a minuto (40 minutos)

### Bloque 0 — Apertura (1 min)

**Di:**
> "Es un portal de comercio exterior. El problema no era calcular un flete: era que una operación de importación vive repartida entre documentos, costos, embarque, facturación y alertas. Mi objetivo fue conectar esos módulos en un solo expediente, con reglas de negocio y transacciones reales."

**Muestra:** nada todavía. Solo la frase.

---

### Bloque 1 — Arquitectura y flujo de una petición (4 min)

**Muestra en el editor:**

1. `app/main.py:27-44` — creación de la app, middleware de sesión, montaje de estáticos.
2. `app/main.py:47-70` — manejador de errores: la misma excepción se vuelve HTML o JSON según el cliente.
3. `app/main.py:85-97` — los 13 routers registrados.
4. `app/dependencies.py:65-87` — el "cableado": repositorio → lector/escritor → servicio.

**Di:**
> "FastAPI resuelve el grafo de dependencias por petición. `get_db` abre una sesión y la cierra en `finally`; todos los `Depends` de esa petición comparten la misma sesión, que es lo que permite una transacción coherente."

**Muestra:** `app/database.py:38-43` (generador `get_db`) y `app/database.py:21-31` (engine, `pool_pre_ping`, sesión sin autocommit).

**Frase de cierre:**
> "Esta separación es lo que permite probar el negocio sin base de datos: en `tests/test_solid.py` reemplazo los repositorios por objetos en memoria."

---

### Bloque 2 — SOLID, principio por principio (8 min)

> No expliques los cinco de corrido. Di el nombre, muestra **una** línea y **una** prueba. El profesor quiere evidencia, no definiciones.

#### S — Responsabilidad única

**Muestra el mismo caso en 4 archivos:**

| Capa | Archivo:línea | Qué hace |
|---|---|---|
| Router | `app/routers/operations.py:245-277` | Recibe el formulario, llama al servicio, redirige |
| Servicio | `app/services/operation_service.py:86-105` | Valida, orquesta, audita, decide el commit |
| Repositorio | `app/repositories/operation_repository.py:103-152` | Inserta, genera el código `OP-2026-0001`, hace flush |
| Esquema | `app/schemas/operation.py:26-37` | Valida la forma de los datos |

**Di:**
> "El router tiene 30 líneas y no contiene una sola consulta. El servicio no importa SQLAlchemy. El repositorio no valida reglas de negocio."

**Prueba:** `tests/test_solid.py:208-215` (`test_srp_service_delegates_persistence_and_audit`).

#### O — Abierto/cerrado

**Muestra:** `app/core/costing.py:20-58`.

**Di:**
> "Hay tres formas de calcular una línea de costo: fija, porcentaje y por unidad. Cada una es una clase. Para agregar una cuarta no toco las existentes: creo una subclase y la registro en la fábrica."

**Prueba:** `tests/test_solid.py:154-170`. Registra `DOUBLE_RATE_TEST` en caliente y verifica que la fábrica la devuelve, sin modificar `CostService`.

#### L — Sustitución de Liskov

**Muestra:** `app/core/costing.py:20-25` (contrato) y `app/services/cost_service.py:16-24` (uso polimórfico).

**Di:**
> "Las tres estrategias reciben los mismos parámetros por nombre y devuelven un `Decimal` con dos decimales. Cualquiera puede reemplazar a otra sin que el servicio cambie."

**Prueba:** `tests/test_solid.py:143-152`.

#### I — Segregación de interfaces

**Muestra:** `app/repositories/protocols.py:94-140`.

**Di:**
> "Separé lectura y escritura: `OperationReader` y `OperationWriter`. Un colaborador que solo consulta recibe el lector, no un repositorio con 15 métodos. Además hay un protocolo pequeño por dominio: documentos, facturación, logística, alertas, auditoría, dashboard."

**Prueba:** `tests/test_solid.py:174-179` — comprueba que los conjuntos de métodos **no se solapan**.

#### D — Inversión de dependencias

**Muestra:** `app/services/operation_service.py:13-21` y `app/dependencies.py:65-87`.

**Di:**
> "El servicio declara que necesita `OperationReader` y `OperationWriter`, que son `Protocol`. En producción le inyecto SQLAlchemy; en pruebas, objetos falsos. El servicio no sabe que existe una base de datos."

**Prueba:** `tests/test_solid.py:217-220` — verifica que el servicio **no tiene** atributo `db`.

**Frase de cierre del bloque:**
> "Los cinco principios no son teoría: cada uno tiene una prueba que falla si alguien rompe el diseño."

---

### Bloque 3 — Manejo del framework (5 min)

**Muestra en orden:**

1. **Inyección de dependencias** — `app/dependencies.py:82-87` y su reemplazo en pruebas: `tests/test_transactions.py` (override de `get_db`) o `tests/test_solid.py:241-244` (override del servicio).
2. **Validación en el borde** — `app/schemas/operation.py:9-13`: `quantity > 0`, `unit_price >= 0`, `type` con patrón `IMPORT|EXPORT`.
3. **Actualización parcial** — `app/repositories/operation_repository.py:164-177`: `model_fields_set` distingue "no lo enviaron" de "lo enviaron vacío". Eso es semántica PATCH.
4. **Formularios** — `Form(..., alias="status")` en `app/routers/operations.py:474`: el campo del HTML se llama `status`, pero el parámetro Python se llama `new_status`.
5. **Errores** — `app/main.py:47-70`: 401 redirige a login, 403/404 renderizan plantilla, `/api` devuelve JSON.
6. **Sesión** — `app/main.py:36-42` + `app/config.py:13`: cookie firmada, `SameSite=Lax`, `https_only` en producción, 8 horas.
7. **Salud y documentación** — `/health` (`app/main.py:80-82`) y `/docs` (OpenAPI automático).

**Di:**
> "El framework no reemplaza el diseño: lo hace explícito. La validación está en tres niveles: Pydantic en el borde, reglas en el servicio y restricciones en la base."

---

### Bloque 4 — ORM y base de datos (8 min)

#### 4.1 Modelo declarativo (2 min)

**Muestra:** `app/models/operation.py:12-77`.

**Di:**
> "SQLAlchemy 2 con mapeo declarativo: `Mapped[...]` y `mapped_column`. Las relaciones usan `back_populates` en ambos lados. Los hijos tienen `cascade='all, delete-orphan'`: si borro una operación, sus ítems, documentos, facturas y alertas se van con ella. El usuario y el producto usan `RESTRICT`: no se puede borrar un usuario que tiene operaciones."

**Muestra:** `app/models/operation.py:17-37` — claves foráneas con política (`RESTRICT`, `SET NULL`) e índices.

#### 4.2 El problema N+1 (2 min)

**Muestra:** `app/repositories/operation_repository.py:36-65`.

**Di:**
> "Sin carga anticipada, listar 50 operaciones dispararía una consulta por cada puerto, moneda y empresa: 1 + 50×6. Con `joinedload` para relaciones muchos-a-uno y `selectinload` para colecciones, el número de consultas queda acotado. Uso `selectinload` en colecciones para evitar el producto cartesiano que produce un `join` con varias listas."

**Frase:** "Esto es la diferencia entre una pantalla que responde en 30 ms y una que responde en 3 segundos."

#### 4.3 Identidad y código legible (1 min)

**Muestra:** `app/repositories/operation_repository.py:122-124`.

**Di:**
> "El código `OP-2026-0001` necesita el `id`, que la base genera. Hago `flush()` —no `commit()`— para obtener la clave primaria **dentro de la misma transacción**. Si algo falla después, el rollback borra todo, incluido el código."

#### 4.4 Dinero exacto (1 min)

**Muestra:** `app/core/costing.py:13-17` y `app/models/operation.py:109-111`.

**Di:**
> "El dinero nunca es `float`. Uso `NUMERIC(14,2)` en la base y `Decimal` en Python, con `quantize(ROUND_HALF_UP)`. Un céntimo perdido en una factura es un bug contable."

#### 4.5 Transacciones: la respuesta a la observación del profesor (2 min)

**Muestra:** `app/services/operation_service.py:86-105` y `app/services/billing_service.py:57-84`.

**Di:**
> "El patrón es: el repositorio acepta `commit: bool = True`; el servicio lo llama con `commit=False`; la auditoría también se escribe con `commit=False`; al final hay **un solo commit**. Si cualquiera falla, `rollback()` revierte el bloque completo. En un pago se escriben tres cosas —pago, estado de la factura y auditoría— y las tres son atómicas."

**Prueba:** `tests/test_transactions.py:100` (`_count_commits`) y los 9 casos: verifican **un commit** en el camino feliz y **cero filas nuevas** cuando la auditoría falla.

**Frase:**
> "Antes cada repositorio hacía commit por su cuenta: un fallo a mitad dejaba un pago sin factura actualizada. Ahora la transacción la controla el caso de uso."

---

### Bloque 5 — Patrones de diseño (5 min)

> Di el patrón, el problema que resuelve y el archivo. Nada más.

| Patrón | Problema que resuelve | Evidencia |
|---|---|---|
| **Repository** | Aislar el dominio del ORM | `app/repositories/*.py` |
| **Service layer** | Concentrar reglas y transacción | `app/services/operation_service.py` |
| **Strategy** | Distintas fórmulas de costo sin `if/elif` | `app/core/costing.py:28-40` |
| **Factory / Registry** | Elegir estrategia por código de BD | `app/core/costing.py:43-58` |
| **Adapter** | Traducir un módulo a otro sin acoplarlos | `app/services/freight_conversion.py`, `app/services/operation_dossier.py` |
| **Facade** | Una sola entrada para la vista del expediente | `build_dossier`, `app/services/operation_dossier.py:469-484` |
| **Dependency Injection** | Cambiar implementación sin tocar el consumidor | `app/dependencies.py` |
| **DTO** | Validar entrada/salida y evitar mass assignment | `app/schemas/` |
| **Unit of Work (ligero)** | Un commit por caso de uso | `commit=False` + `commit()`/`rollback()` |

**Di:**
> "No implementé un Unit of Work completo con gestor de transacciones explícito. Implementé lo que el problema pedía: una sesión por petición y un commit controlado por el servicio. Lo digo así porque es lo que hay."

**Frase honesta que suma puntos:**
> "El patrón Observer no está: cuando cambia una operación, llamo explícitamente a `refresh_operation_alerts`. Es un hook, no un bus de eventos. Preferí lo simple y verificable."

---

### Bloque 6 — Demo funcional (6 min)

Ver **sección 4** para el paso a paso con URLs y clics.

---

### Bloque 7 — Diseño de sistema: caché, escala y límites (4 min)

**Di (sin mostrar código, aquí se evalúa criterio):**

> "**Caché:** no hay caché de aplicación. Los datos son por usuario y cambian con cada acción; cachear el expediente sería cachear un dato volátil y arriesgar mostrar información vieja. Lo que sí haría, en este orden: (1) estáticos con `Cache-Control` largo y nombre con hash; (2) catálogos —puertos, monedas, incotermos— en caché TTL en proceso, invalidada al guardar; (3) Redis cuando haya más de una instancia; (4) nunca cachear el expediente ni la facturación."

> "**Escalado:** la app es sin estado: la sesión vive en una cookie firmada, no en memoria del servidor. Puedo levantar varias instancias detrás de Render sin sesiones pegajosas. El límite es la base: un solo PostgreSQL; el siguiente paso es réplica de lectura para reportes."

> "**Async:** los handlers son `def`, así que FastAPI los ejecuta en un pool de hilos; el driver de PostgreSQL es síncrono. Para este volumen es suficiente. Si el cuello fuera E/S, migraría a SQLAlchemy async con `asyncpg`."

> "**Cuellos de botella reales hoy:** (1) el expediente carga muchas colecciones; (2) las alertas recorren todas las operaciones; (3) los listados no paginan. Los tres tienen solución clara: paginación, generación de alertas por operación —que ya está— y un job nocturno para el barrido global."

**Frase:**
> "Prefiero decir 'no hay caché y aquí está el plan' a decir 'hay caché' y que me pidan el archivo."

---

### Bloque 8 — Cierre (2 min)

**Di:**
> "El sistema cumple el objetivo: una operación de comercio exterior se sigue de principio a fin en un expediente, con permisos por dueño, alertas derivadas y transacciones atómicas. La innovación no es tecnológica —no hay IA ni blockchain—; es de integración: convertir 8 módulos aislados en un flujo con una próxima acción concreta."

> "Lo que sigue: Alembic para migraciones, CSRF y rate limiting, caché de catálogos, paginación y un job de alertas. Todo está identificado, nada está escondido."

---

## 4. Demo paso a paso (qué aplastar y qué decir)

### Antes de la demo (hazlo el martes)

En producción **solo existe el admin**: `prepare_production.py` no crea usuarios ni operaciones demo. Si no preparas datos, la demo se ve vacía.

1. Entra como admin a `https://tradelab-tb9r.onrender.com`.
2. `Admin → Usuarios → Nuevo usuario`: crea **2 importadores** (uno será "dueño" y otro "intruso").
3. Con cada uno, crea **1 operación** con 2 ítems.
4. En la operación del dueño: agrega 1 documento, 1 embarque y cambia el estado una vez.
5. Deja una operación **sin documentos** para que las alertas se vean.

> Si algo falla el miércoles, tienes el **plan B** en la sección 8.

### Recorrido (6 minutos)

| # | Dónde aplastar | URL / botón | Qué decir | Qué demuestra |
|---|---|---|---|---|
| 1 | Login admin | `/login` | "Autenticación con bcrypt y sesión firmada" | `security.py:10-40` |
| 2 | Dashboard | `/dashboard` | "KPIs con agregaciones SQL: `COUNT`, `SUM`, `GROUP BY`" | `dashboard_repository.py:29-70` |
| 3 | Operaciones | menú **Operaciones** | "Filtros por texto, estado y tipo; el no-admin solo ve las suyas" | `operation_repository.py:67-89` |
| 4 | Abrir operación | clic en el código `OP-...` | "Aquí están los 5 módulos conectados" | `operations.py:282-313` |
| 5 | **Ver expediente** | botón superior | "Cuatro indicadores, hitos, línea de tiempo y **próxima acción**" | `operations.py:316-336`, `operation_dossier.py` |
| 6 | Ítems | sección **Productos** (`#items`) | "Agregar ítem: valida producto, cantidad y precio" | `operations.py:421` |
| 7 | Documentos | `#documentos` → **Nuevo documento** | "Documento obligatorio o no; si vence, genera alerta" | `documents.py:117` |
| 8 | Embarque | `#embarque` | "Uno por operación; el repositorio rechaza el duplicado" | `logistics.py:110` |
| 9 | Costos | `#costos` → **Comparar transporte →** | "El comparador estima el desembolso" | `planning.py:100` |
| 10 | Convertir | en el comparador, **Convertir en escenario de costo** | "Traduce el flete a conceptos de costo, sin recalcular" | `planning.py:133-175` |
| 11 | Volver | redirige a `#costos` | "El escenario aparece listo para comparar" | `freight_conversion.py` |
| 12 | Estado | cambiar estado en la operación | "Solo permite transiciones válidas" | `operation_service.py:200-238` |
| 13 | Alertas | menú **Alertas** | "Se recalcularon solas al guardar; las obsoletas se cerraron" | `alert_hooks.py:30`, `alert_repository.py:61` |
| 14 | Calculadora | menú **Herramientas → Calculadora** | "Llena datos y **Convertir en operación**" | `portal.py:24-42` |
| 15 | Permisos | logout → login como el **otro** importador | "Abre la operación del dueño: 403" | `access.py:10-28` |
| 16 | Facturación | como importador, `/invoices` | "403: facturación es solo admin" | `billing.py:81` |
| 17 | Soporte | como admin, `Admin → Solicitudes` | "Cerrar y reabrir una solicitud" | `portal.py:75-110` |
| 18 | API | `/docs` y `/api/operations` | "El mismo core, dos interfaces" | `operations.py:494-509` |

**Cierre de demo:**
> "Todo lo que vieron usa las mismas reglas: la pantalla y la API llaman al mismo servicio."

### Si el profesor dice "muéstrame el código de lo que acabas de hacer"

Abre el **corte vertical** de la sección 5. No saltes de archivo en archivo sin orden.

---

## 5. Corte vertical: crear una operación (para mostrar en 2 minutos)

**Orden exacto de apertura:**

1. `app/routers/operations.py:245-277` — el router recibe el formulario.
2. `app/routers/operations.py:257-263` — si no es admin, **ignora** `user_id`, `company_id`, `type` y `status` del navegador y los fuerza.
3. `app/schemas/operation.py:26-37` — Pydantic valida el contrato.
4. `app/services/operation_service.py:48-84` — reglas: tipo, estado, puertos, moneda, ítems.
5. `app/services/operation_service.py:86-105` — orquesta y controla la transacción.
6. `app/repositories/operation_repository.py:103-152` — inserta, hace `flush`, genera el código.
7. `app/services/alert_service.py:68-90` — tras el commit, recalcula alertas de esa operación.
8. `app/templates/operations/detail.html` — la plantilla solo pinta datos.

**Frase:**
> "Ocho pasos, ocho responsabilidades. Si mañana cambio de PostgreSQL a otra base, toco el paso 6 y nada más."

---

## 6. Banco de preguntas del profesor (con respuestas cortas)

> Respuesta ideal: 3 a 6 líneas. Si no sabes, di "no está implementado; así lo haría". Eso suma, no resta.

### SOLID

**1. ¿Por qué `Protocol` y no clases abstractas?**
> Porque `Protocol` es tipado estructural: no obliga a heredar. El repositorio de SQLAlchemy no hereda de nada y sigue cumpliendo el contrato. Además, en pruebas puedo usar objetos simples sin importar SQLAlchemy.

**2. ¿No es sobre-ingeniería para un proyecto de clase?**
> Cada capa tiene una prueba que la justifica. El costo es un archivo por dominio; el beneficio es que `tests/test_solid.py` prueba el negocio sin base de datos y `tests/test_transactions.py` prueba la atomicidad. Sin esa separación, ambos serían imposibles.

**3. Si el servicio valida y audita, ¿no viola SRP?**
> Valida reglas de negocio, que es su responsabilidad. La auditoría no la implementa: la delega en `AuditService`, que se inyecta. El servicio orquesta; no persiste ni escribe logs.

**4. ¿Cómo agregarías un cuarto tipo de cálculo de costo?**
> Subclase de `CostCalculator` y `CostCalculatorFactory.register(...)`. Cero cambios en las clases existentes. La prueba `test_ocp_register_new_strategy...` lo demuestra.

**5. ¿Cómo agregarías un módulo nuevo, por ejemplo "seguros"?**
> Router + esquema Pydantic + protocolo de repositorio + implementación SQLAlchemy + servicio + plantilla, y lo cableo en `app/dependencies.py`. No toco los módulos existentes.

### FastAPI

**6. ¿Qué te da FastAPI que no te dé Flask?**
> Inyección de dependencias con `Depends`, validación con Pydantic, OpenAPI automático y ASGI. La DI es lo que me permite invertir dependencias sin un contenedor externo.

**7. ¿Cómo funciona `Depends`?**
> Resuelve el grafo por petición, de abajo hacia arriba, y memoiza el resultado: `get_db` se ejecuta una vez y todos comparten la misma sesión. En pruebas se reemplaza con `dependency_overrides`.

**8. ¿Por qué HTML en servidor y no React?**
> El alcance era el dominio y la consistencia transaccional, no una SPA. Jinja2 reduce piezas, mejora el primer render y el SEO. La API JSON ya existe, así que una SPA podría consumirla sin reescribir el core.

**9. ¿Cómo manejas los errores?**
> Un `exception_handler` global: 401 redirige a login, 403 y 404 renderizan plantilla para el navegador, y `/api` recibe JSON. El mismo error, representado según el cliente.

**10. ¿Dónde guardas la sesión?**
> En una cookie firmada con `itsdangerous`, no en memoria del servidor. Ventaja: escala horizontal sin sesiones pegajosas. Límite: no puedo revocar una sesión individual desde el servidor.

**11. ¿Validación en el cliente o en el servidor?**
> En los tres niveles: HTML para usabilidad, Pydantic en el borde y reglas en el servicio. La base añade restricciones. El cliente nunca es la última palabra.

**12. ¿Por qué handlers síncronos?**
> FastAPI los ejecuta en un threadpool y el driver de PostgreSQL es síncrono. Para este volumen es más simple y suficientemente rápido. Migrar a `async` solo tendría sentido si la E/S fuera el cuello.

### ORM / SQLAlchemy

**13. ¿Qué es la sesión de SQLAlchemy?**
> Un Unit of Work: mantiene el identity map, acumula cambios y los confirma en bloque. Una sesión por petición, cerrada en `finally`.

**14. ¿Qué es el problema N+1 y cómo lo evitas?**
> Una consulta para la lista y una por cada relación. Lo evito con `joinedload` en muchos-a-uno y `selectinload` en colecciones (`operation_repository.py:36-65`). En colecciones uso `selectinload` para no multiplicar filas.

**15. ¿Diferencia entre `joinedload` y `selectinload`?**
> `joinedload` hace `JOIN` en la misma consulta; ideal para muchos-a-uno. `selectinload` hace una segunda consulta con `IN`; ideal para colecciones, porque evita el producto cartesiano.

**16. ¿Por qué `flush()` y no `commit()` al generar el código?**
> Necesito el `id` para `OP-2026-0001`. `flush` envía el `INSERT` y obtiene la PK sin cerrar la transacción. Si algo falla, el rollback lo revierte todo.

**17. ¿Cómo evitas inyección SQL?**
> No concateno cadenas: uso `select()`, `where()` y parámetros vinculados de SQLAlchemy. La única sentencia cruda es `PRAGMA foreign_keys=ON`, que es fija.

**18. ¿Por qué `Decimal` y no `float`?**
> `float` tiene error binario. `NUMERIC(14,2)` + `Decimal` + `ROUND_HALF_UP` da exactitud contable.

**19. ¿Qué pasa si borro una operación?**
> `cascade='all, delete-orphan'` borra ítems, documentos, escenarios, facturas, alertas e historial. El usuario y el producto están en `RESTRICT`: no se pueden borrar si tienen operaciones.

**20. ¿Usas lazy loading?**
> Es el modo por defecto, pero en listados y detalle cargo explícitamente para evitar N+1. El lazy queda para accesos puntuales.

### Transacciones y concurrencia

**21. ¿Cómo garantizas atomicidad?**
> Repositorios con `commit=False`, auditoría con `commit=False`, un commit al final y `rollback` ante cualquier excepción. Lo verifican 9 pruebas que cuentan commits y comprueban que no quedan filas.

**22. ¿Qué pasa si dos pagos llegan a la vez?**
> Hoy ambos leen el mismo saldo y podrían pasarse. La solución correcta es `SELECT ... FOR UPDATE` sobre la factura, o una restricción/versión. Está identificado; no lo presento como resuelto.

**23. ¿Qué nivel de aislamiento usas?**
> El de PostgreSQL por defecto: `READ COMMITTED`. Para este flujo es suficiente; los casos de carrera necesitan bloqueo explícito.

**24. ¿Por qué las alertas se generan después del commit?**
> Son datos derivados. Si fallara la generación, la acción del usuario ya está guardada y no debe perderse. El hook registra el fallo y no revierte la operación.

### Base de datos

**25. ¿Cuántas tablas y cómo están normalizadas?**
> 26 tablas. Catálogos separados —países, puertos, monedas, incotermos, tipos de documento, conceptos de costo— y tablas de hechos —operaciones, ítems, documentos, escenarios, facturas, pagos—. Sin cadenas repetidas.

**26. ¿Qué índices tienes?**
> Claves foráneas indexadas, `unique` en `code`, `username`, `cédula` y `ruc`. Para consultas frecuentes propondría un índice compuesto `(user_id, status)`.

**27. ¿Por qué no hay migraciones?**
> `create_all` crea lo que falta, pero no altera columnas. `prepare_production.py:30-55` detecta incompatibilidades y **aborta** en vez de tocar datos. Para un producto real, el siguiente paso es Alembic.

**28. ¿Cómo respaldas la base?**
> Neon ofrece point-in-time recovery. La app no hace backups propios; es responsabilidad de la plataforma.

**29. ¿Qué pasa con el rendimiento al crecer?**
> Hoy los listados no paginan y el expediente carga muchas colecciones. Con 10 000 operaciones/año sigue siendo manejable; el primer paso es paginar y luego índices compuestos.

### Caché

**30. ¿Dónde está el caché?**
> No hay caché de aplicación. Es una decisión: los datos son por usuario y volátiles; cachear el expediente arriesga mostrar información vieja. Sí hay caché HTTP para estáticos.

**31. ¿Qué cachearías primero?**
> Catálogos de lectura casi pura: puertos, monedas, incotermos, tipos de documento. TTL corto e invalidación al guardar el catálogo. Después, estáticos con hash en el nombre.

**32. ¿Cómo invalidarías?**
> Por escritura: el servicio de catálogo borra la clave al guardar. Para lo demás, TTL. Nunca caché sin estrategia de invalidación.

**33. ¿Usarías Redis?**
> Cuando haya más de una instancia o necesite sesiones revocables y rate limiting. Hoy con una instancia y cookie firmada no hace falta.

**34. ¿Por qué no `lru_cache` en los servicios?**
> Porque cachearía datos por usuario sin invalidación. `lru_cache` solo sirve para funciones puras; la fábrica de cálculos ya es un diccionario, que es O(1).

### Diseño de sistema

**35. ¿Monolito o microservicios?**
> Monolito modular. Con un equipo pequeño, microservicios añaden latencia, despliegues y consistencia distribuida. Los límites ya existen —router, servicio, repositorio por dominio—, así que extraer un módulo sería posible.

**36. ¿Cómo escala horizontalmente?**
> La app no guarda estado: sesión en cookie, datos en PostgreSQL. Varias instancias pueden atender sin sesiones pegajosas. El límite es la base de datos.

**37. ¿Qué pasa si Render se cae?**
> `/health` permite detectarlo; el despliegue es reproducible desde Git. No hay alta disponibilidad real en plan free: es una limitación de la plataforma, no del diseño.

**38. ¿Cómo harías operaciones idempotentes?**
> Hoy uso POST-Redirect-GET (303), que evita reenviar al refrescar. Para el doble clic, una clave de idempotencia o un `unique` en la base. El embarque ya está limitado a uno por operación.

**39. ¿Qué observabilidad tienes?**
> `/health` y auditoría de acciones. Faltan logs estructurados, métricas y trazas; lo siguiente sería un request-id y Sentry.

**40. ¿Soporta múltiples empresas como inquilinos?**
> Es un despliegue por cliente con propiedad por fila (`user_id`). Multitenencia real requeriría `tenant_id` en todas las tablas y filtros obligatorios.

### Seguridad

**41. ¿Cómo guardas contraseñas?**
> `bcrypt` con sal por usuario. Nunca texto plano ni hash reversible.

**42. ¿Tienes CSRF?**
> No hay token. `SameSite=Lax` bloquea el envío de cookie en POST cross-site, lo que mitiga el ataque clásico, pero el token es la defensa correcta y es lo siguiente.

**43. ¿Y XSS?**
> Jinja2 escapa por defecto y no uso `|safe` con datos de usuario. No hay HTML construido por concatenación.

**44. ¿Cómo autorizas?**
> Rol con `require_admin` y propiedad con `ensure_operation_access`. Los registros hijos —documentos, embarques— heredan el permiso de la operación. Todo se valida en el servidor, no en la interfaz.

**45. ¿Rate limiting?**
> No. Lo agregaría en el login y en la API con un middleware y Redis o memoria.

### Testing

**46. ¿Qué pruebas tienes?**
> 81 pruebas: flujos completos, SOLID sin base de datos, transacciones con conteo de commits, permisos del dueño, expediente, calculadora, hooks de integración y seguridad del despliegue.

**47. ¿Por qué `unittest` y no `pytest`?**
> Para no añadir dependencias. `unittest` viene en la biblioteca estándar y `TestClient` cubre la integración.

**48. ¿Cómo pruebas sin tocar la base real?**
> SQLite temporal con `PRAGMA foreign_keys=ON` y `dependency_overrides[get_db]`. Nunca se abre `data/app.db` en pruebas.

**49. ¿Qué no está probado?**
> Concurrencia real, correos, archivos y las integraciones externas, porque no existen. Tampoco hay pruebas de carga.

### Preguntas "trampa"

**50. ¿Usaste IA?**
> No. Las reglas son deterministas: fechas, saldos y estados. Un modelo generativo sería impredecible para decisiones contables.

**51. ¿Blockchain?**
> No. No resuelve ningún problema de este alcance; añadiría complejidad sin beneficio.

**52. ¿Se conecta al SENAE / SRI?**
> No. Los documentos y estados son registro interno. Una integración real requiere convenio, credenciales y manejo de fallos que no forman parte del alcance.

**53. ¿Sube archivos?**
> No. Se registra metadato y `file_url`; no hay almacenamiento de archivos.

**54. ¿Envía correos?**
> No. Las alertas se ven en el sistema.

**55. ¿Esto es producción?**
> Es un despliegue real en Render con PostgreSQL, pero de alcance académico. No tiene CSRF, rate limiting ni migraciones automáticas; lo digo antes de que me lo pregunten.

---

## 7. Qué NO decir (te pueden pillar)

- ❌ "Tiene caché" → no hay.
- ❌ "Es microservicios" → es un monolito modular.
- ❌ "Se integra con SENAE/SRI/ARCAE" → no.
- ❌ "Usa IA" → no.
- ❌ "Tiene migraciones" → `create_all` + guardia, no Alembic.
- ❌ "Es 100 % seguro" → tiene bcrypt y autorización, pero le faltan CSRF y rate limiting.
- ❌ "Soporta millones de usuarios" → no hay pruebas de carga ni paginación.
- ❌ "Todo está probado" → 81 pruebas cubren el núcleo; concurrencia y carga no.

**Cómo decirlo bien:**
> "Eso no está implementado. Si tuviera que hacerlo, lo haría así: ..."

---

## 8. Plan B (si falla internet o Render)

1. **Local, misma demo:** en la carpeta del proyecto,
   ```powershell
   .venv\Scripts\python.exe seed.py
   .venv\Scripts\python.exe -m uvicorn app.main:app --reload
   ```
   Abre `http://127.0.0.1:8000`.
2. **Credenciales locales:** `admin / admin123`; importadores `carlos.import`, `alfredo1`, `pepito`; exportadores `maria.export`, `agro.export`; contraseña `demo123`.
3. **Si no hay proyector para el editor:** ten abiertas las pestañas de VS Code en las líneas citadas y una captura de `/docs`.
4. **Si te preguntan por la base:** muestra `data/app.db` con SQLite, o el panel de Neon. No improvises una consulta en vivo.

---

## 9. Checklist

### Martes (día antes)

- [ ] Crear en producción los 2 usuarios importadores y sus operaciones.
- [ ] Dejar una operación con documentos pendientes (para que haya alertas).
- [ ] Probar el recorrido completo de la sección 4, cronometrado.
- [ ] Ejecutar las 81 pruebas: `.venv\Scripts\python.exe -m unittest discover -s tests`
- [ ] Abrir en VS Code: `operations.py`, `operation_service.py`, `operation_repository.py`, `protocols.py`, `dependencies.py`, `costing.py`, `test_solid.py`, `test_transactions.py`.
- [ ] Tener a mano `https://tradelab-tb9r.onrender.com`, usuario y contraseña.

### Miércoles (antes de entrar)

- [ ] `/health` responde `ok`.
- [ ] Login funciona (si Render estaba dormido, el primer acceso tarda ~30 s: avísalo).
- [ ] Pestañas: sistema, `/docs`, editor, este guión.
- [ ] Cronómetro mental: 1 min apertura, 4 arquitectura, 8 SOLID, 5 framework, 8 ORM, 5 patrones, 6 demo, 4 sistema, 2 cierre.

---

## 10. Anexo: datos exactos

| Dato | Valor |
|---|---|
| Routers | 13 (`app/routers/`) |
| Servicios | 9 (`app/services/`) |
| Repositorios | 9 (`app/repositories/`) |
| Tablas | 26 (`app/models/`) |
| Pruebas | 81 |
| Stack | FastAPI 0.142.2, SQLAlchemy 2.1.3, Pydantic v2, Jinja2 3.1.6, bcrypt 5.0.0, psycopg 3.3.6 |
| Producción | `https://tradelab-tb9r.onrender.com` |
| Salud | `GET /health` |
| API docs | `GET /docs` |
| Repo | `https://github.com/Chiwi21/tradelab` |

### Rutas clave para la demo

```
GET  /login
GET  /dashboard
GET  /operations
GET  /operations/{id}
GET  /operations/{id}/expediente
GET  /operations/{id}/comparar
POST /operations/{id}/comparar/{scenario_id}/convert
GET  /documents/new
GET  /shipments/new
GET  /invoices
GET  /alerts
GET  /herramientas/calculadora
GET  /admin/soporte
GET  /api/operations
GET  /docs
```

### Archivos que debes saber abrir de memoria

```
app/main.py
app/database.py
app/dependencies.py
app/repositories/protocols.py
app/services/operation_service.py
app/repositories/operation_repository.py
app/core/costing.py
app/security.py
app/access.py
app/services/operation_dossier.py
app/services/alert_hooks.py
tests/test_solid.py
tests/test_transactions.py
```
