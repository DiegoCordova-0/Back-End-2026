# Back-End-2026

Proyecto Django de agenda con API REST, JWT y un cliente web. El módulo entregable
de esta evaluación es únicamente `Agenda`; los módulos `inventario` y `bienvenida`
no forman parte de la solución.

## Características avanzadas

### 1. Clasificación con IA de cada contacto

El flujo parte del cliente autenticado, selecciona un contacto real y llama a
`POST /api/contactos/<id>/analizar/`. La API protege la clave Groq en el backend:

- Usa Groq Cloud cuando `GROQ_API_KEY` está configurada.
- Si no existe clave, responde HTTP 503; no genera un análisis de fallback.
- Valida categoría y campos antes de guardar.
- Guarda categoría, resumen y recomendación en `ContactoAnalisis`, vinculados al contacto.
- Aplica un límite de 10 análisis por usuario/contacto cada hora.
- Envía un `User-Agent` identificable y devuelve `502` ante error del proveedor o respuesta inválida.

### 2. Gráfico dinámico de la agenda

El cliente obtiene datos reales mediante
`GET /api/contactos/estadisticas/?filtro=todos|con_correo|sin_correo`.
Chart.js muestra categorías completas, digitales, presenciales y básicas. Incluye
tooltips, filtros, estado de carga y manejo de errores. Esta gráfica ayuda a decidir
qué datos completar y qué contactos priorizar.

### Actualización de actividad

La API registra creación, edición, eliminación y análisis en eventos asociados
al usuario autenticado. `GET /api/contactos/eventos/?since=<id>` devuelve solo
los eventos del usuario. Django Channels expone `/ws/agenda/` para pruebas
locales con JWT; en Vercel el frontend usa el feed REST, ya que las funciones
serverless no mantienen conexiones WebSocket.

## Arquitectura

```text
Navegador cliente
  -> POST /api/token/ -> JWT SimpleJWT
  -> API DRF /api/contactos/
  -> POST /api/contactos/{id}/analizar/
       -> Groq Cloud (clave secreta backend)
       -> ContactoAnalisis (PostgreSQL)
       -> AgendaEvent (PostgreSQL)
  -> GET /api/contactos/estadisticas/
       -> agregaciones Django -> Chart.js
  -> GET /api/contactos/eventos/ o WS local -> cliente actualiza la lista
```

Los límites son responsabilidad del backend y las claves nunca se envían al cliente.
Las rutas JWT, CRUD y estadísticas requieren autenticación. CORS permite solo los
orígenes definidos en `CORS_ALLOWED_ORIGINS`. Los eventos también filtran por
usuario tanto en REST como en WebSocket.

## Desarrollo local

1. Crea el entorno:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   Copy-Item .env.example .env
   ```

2. Completa `.env` con PostgreSQL, `SECRET_KEY` y opcionalmente Groq. Genera la clave:

   ```powershell
   .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(64))"
   ```

3. Migra y ejecuta:

   ```powershell
   .\.venv\Scripts\python.exe manage.py migrate
   .\.venv\Scripts\python.exe manage.py runserver
   ```

4. Abre `http://127.0.0.1:8000/cliente-api/`.

## Variables

Las variables reales deben quedar en `.env`, fuera de Git. `.env.example` contiene solo
valores de demostración o nombres:

- `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`
- `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`
- `host`, `port`, `database`, `user`, `password`
- `GROQ_API_KEY`
- `GROQ_MODEL`
- `GROQ_API_URL`

No subir el archivo `.env`, claves Groq ni credenciales de PostgreSQL.
En Vercel se recomienda configurar `GROQ_MODEL=openai/gpt-oss-20b`; si no se
define, el código usa `llama-3.1-8b-instant`. Tras cambiar variables de entorno,
crea un nuevo despliegue. Mantén `GROQ_API_KEY` solo en el backend.

## Endpoints principales

- `POST /api/token/`: obtener access/refresh JWT.
- `POST /api/token/refresh/`: renovar JWT.
- `GET|POST /api/contactos/`: listar o crear.
- `GET|PUT|PATCH|DELETE /api/contactos/<id>/`: CRUD del contacto.
- `POST /api/contactos/<id>/analizar/`: IA y resultado almacenado.
- `GET /api/contactos/estadisticas/?filtro=todos`: estadísticas dinámicas.
- `GET /api/contactos/eventos/?since=<id>`: feed autenticado por usuario.
- `WS /ws/agenda/`: eventos en tiempo real para desarrollo local con JWT.
- `GET /cliente-api/`: flujo end-to-end.

## Pruebas con curl

Caso de error esperado si falta `GROQ_API_KEY` (HTTP 503):

```powershell
curl.exe -X POST "http://127.0.0.1:8000/api/token/" -H "Content-Type: application/json" -d '{\"username\":\"USUARIO\",\"password\":\"CLAVE\"}'
curl.exe -X POST "http://127.0.0.1:8000/api/contactos/1/analizar/" -H "Authorization: Bearer ACCESS_TOKEN"
```

Caso exitoso del gráfico:

```powershell
curl.exe "http://127.0.0.1:8000/api/contactos/estadisticas/?filtro=todos" -H "Authorization: Bearer ACCESS_TOKEN"
```

Caso de error esperado:

```powershell
curl.exe -X POST "http://127.0.0.1:8000/api/contactos/999999/analizar/" -H "Authorization: Bearer ACCESS_TOKEN"
```

Ejecutar pruebas automáticas:

```powershell
.\.venv\Scripts\python.exe manage.py test Agenda
```

La suite contiene 11 pruebas, incluidas las del feed y la autenticación
WebSocket local.

## API pública

- Base: `https://back-end-2026.vercel.app/api/`
- Contactos: `https://back-end-2026.vercel.app/api/contactos/`
- Cliente: `https://back-end-2026.vercel.app/cliente-api/`

En Vercel, el feed REST es el modo de actividad desplegado. Configura
`GROQ_API_KEY` y un `GROQ_MODEL` disponible en tu cuenta; el modelo recomendado
para este despliegue es `openai/gpt-oss-20b`. Los dominios de preview únicos
pueden responder HTTP 400 si no están incluidos en `ALLOWED_HOSTS`; usa el
dominio de producción permitido.

En Vercel configurar las variables del entorno, `DEBUG=False`, hosts exactos y orígenes
CORS exactos. Ejecuta `python manage.py migrate` contra la misma base de datos de
producción antes de probar los endpoints nuevos.

## Evidencias y uso responsable de IA

El desarrollo incluyó apoyo de IA generativa. El código fue revisado y adaptado al
modelo Django del proyecto. Antes de la entrega se deben agregar capturas propias,
una respuesta JSON exitosa, una respuesta de error, reglas de CORS/permisos, diagrama,
video de 6 a 10 minutos e informe máximo de 3 páginas.
