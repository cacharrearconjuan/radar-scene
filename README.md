# Radar de la scene de PS5

Bot de Telegram que avisa de las novedades de la scene de PS5 **que ya están publicadas**: exploits, HEN, payloads, homebrew y firmwares de Sony. No avisa de teasers, rumores ni de cosas que «podrían salir».

## Qué vigila

| Fuente | Qué detecta |
|---|---|
| Repos clave de GitHub (`fuentes.txt`, secciones `[A]` y `[B]`) | Releases nuevas, commits y cambios de firmware en el README |
| Lista oficial de PS5 Payload Manager y otras listas (`[listas]`) | Payloads nuevos y sus releases; los repos se añaden solos |
| Búsqueda en GitHub | Repos de PS5 recién creados («ps5», «PlayStation 5» o «Prospero») que superan 25, 50, 200 o 1.000 estrellas (y tienen código) |
| Autores clave | Repos nuevos **de PS5** de los autores de [A] y [B] (Gezine, EchoStretch, itsPLK…), desde la primera estrella, si tienen código. Los repos marcados `sin_autor` no arrastran a su autor. Si uno saca 3 o más a la vez, sale una sola línea |
| Web oficial de Sony | Firmwares nuevos de PS5 (apagado desde el 25-nov: `vigilar_sony`) |
| Prensa (`[prensa]`) | Solo artículos de cosas ya publicadas y con enlace a la descarga |
| YouTube (`[youtube]`) | Si la competencia ya lo ha sacado |

Nunca avisa de descargas de juegos ni de volcados. Las herramientas **para PS5 que no necesitan jailbreak** (p. ej. Save Garage) sí entran (5-dic); lo que no es de PS5, no.

## Niveles

- 🔥 **Urgente (9-10):** llega al momento, también de madrugada. Por ejemplo, un exploit para un firmware más alto de lo conocido, una versión nueva de un repo clave o un firmware nuevo de Sony.
- ⭐ **Interesante (6-8)** y 📋 **Menor (3-5):** van al **resumen** de las 09:00 y a las **actualizaciones** de las 15:00 y las 21:00 (hora de Madrid), con lo nuevo desde el anterior. Si no ha salido nada, llega igual un «Sin novedades» (`resumen_aunque_vacio`). Los ⭐ salen con detalle: idea de vídeo, qué es, para qué sirve, firmware, competencia y pasos.
- Por debajo de 3 (solo traducciones, builds automáticas…), nada.

Si la IA responde (primero **FreeLLMAPI** por la pasarela super-ia; si falla, Groq directo y OpenRouter), cada aviso lleva:
- **Qué es** y **para qué sirve**, en castellano.
- **Idea de vídeo**: título y gancho.
- **Paso a paso**: sacado del README del repo y de las notas de la versión. Si no hay datos, no se inventa nada.

Si la IA no responde, el aviso sale igual, marcado «(sin IA)», y en las rondas siguientes se completa con el cupo que sobre.

**Solo castellano (5-dic):** si una IA contesta en inglés se descarta y se pide a la siguiente; las notas, pasos o títulos en inglés no se copian (si todas las notas están en inglés, lo dice y remite al enlace).

**Avisos de salud:** si la IA falla 3 rondas seguidas, o si la pasarela responde pero **rechaza la clave** (401/403), el bot avisa una vez en Telegram y otra cuando se arregla.

## Puesta en marcha

### 1. Bot y grupo de Telegram
1. En Telegram, abre **@BotFather** → `/newbot` → nombre y usuario (tiene que acabar en `bot`). Guarda el **token**.
2. Crea un grupo, añade el bot y escribe en el grupo `/start@usuario_del_bot`.
3. Para saber el **chat_id**: abre en el navegador `https://api.telegram.org/bot<TOKEN>/getUpdates` (con tu token en lugar de `<TOKEN>`). Busca `"chat":{"id":-100…`: ese número, con el signo menos, es el chat_id. Si sale vacío, vuelve a escribir `/start@usuario_del_bot` en el grupo y recarga.

### 2. Secretos del repo
**Settings → Secrets and variables → Actions → New repository secret**:

| Nombre | Valor |
|---|---|
| `TELEGRAM_TOKEN` | el token de @BotFather |
| `TELEGRAM_CHAT_ID` | el chat_id del grupo (con el `-`) |
| `SUPER_IA_URL` | la Base URL de la pasarela de IA, terminada en `/v1` (opcional) |
| `SUPER_IA_KEY` | la clave de la pasarela pensada para GitHub: la `GH_ACTIONS_KEY` del `.env` de la LXC, **no** la de OpenHands (opcional) |
| `OPENROUTER_API_KEY` | clave de OpenRouter (openrouter.ai, gratis: 50 peticiones/día con modelos `:free`): respaldo si fallan Groq, Gemini y la pasarela (opcional) |
| `GROQ_API_KEY` | clave de Groq (console.groq.com, gratis): la IA va directa a Groq sin depender de la pasarela (opcional) |
| `GEMINI_API_KEY` | clave de Google AI Studio (opcional): respaldos `gemini-3.5-flash-lite` y `gemini-3.1-flash-lite` detrás de Groq y delante de OpenRouter |

### 3. Primera prueba
**Actions → radar → Run workflow**:
1. `diagnostico`: manda al grupo qué fuentes responden.
2. `prueba`: manda un aviso de ejemplo.
3. `ronda`: la primera ronda apunta todo lo que ya existe sin avisar y manda «📡 Radar de la scene activado». Desde la segunda, avisa solo de lo nuevo.

### 4. Que se ejecute cada 5 minutos (cron-job.org)
El `schedule` de GitHub va como respaldo cada 15 minutos, pero no es fiable. Lo bueno es cron-job.org:
1. GitHub → avatar → **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**. En **Repository access**, **Only select repositories** → este repo. En **Permissions → Actions**: **Read and write**. Genéralo y cópialo.
2. cron-job.org → **Create cronjob**:
   - URL: `https://api.github.com/repos/cacharrearconjuan/radar-scene/actions/workflows/radar.yml/dispatches`
   - Cada 5 minutos.
   - Pestaña **Advanced**:
     - Método: **POST**.
     - Cabeceras: `Authorization: Bearer <token>`, `Accept: application/vnd.github+json` y `Content-Type: application/json`.
     - Cuerpo: `{"ref":"main","inputs":{"modo":"ronda"}}`.
3. Guarda. Una respuesta **204** es que va bien.

## Ajustes

- **`fuentes.txt`**: añadir o quitar repos, listas, canales de YouTube o prensa (una línea cada uno).
- **`config.json`**:
  - `horas_resumen` (09:00, 15:00 y 21:00), `resumen_aunque_vacio` y `silencio`: horarios.
  - `vigilar_sony`: mirar la página de firmwares de Sony (apagado desde el 25-nov).
  - `fuego_rompe_silencio`: si los 🔥 llegan de madrugada.
  - `umbral_fuego`: nota mínima para avisar al momento.
  - `umbrales_estrellas`: estrellas que tiene que alcanzar un repo nuevo.
  - `ia.proveedores`: lista ordenada de IAs OpenAI-compatibles; se prueba una tras otra hasta que una responde. Cada una con `nombre`, `url` (o `url_env`), `key_env` (secreto con la clave), `modelo`, `timeout`, `max_tokens`, `parametros`, `separacion` (segundos entre llamadas que comparten `cupo`), `pasarela` (va por super-ia) y `omitir_si` (no usarla si otra está configurada). Las que no tienen su secreto se saltan. Orden: `freellm` (FreeLLMAPI por super-ia) → `groq-directo` (15 s de separación y reintento corto ante 429) → `groq` de super-ia (solo si no hay Groq directo) → `gemini-3.5-flash-lite` → `gemini-3.1-flash-lite` → `openrouter` (`openrouter/free`). Para probar una sola: Run workflow con `ia` = `freellm`, `groq-directo` u `openrouter`.
  - `ia.nota_minima` (3) y `ia.max_llamadas` (4): desde qué nota pasa una novedad por la IA y cuántas como mucho por ronda (primero las de más nota).
  - `ia.segundos_ronda` (420): tiempo máximo de IA por ronda, esperas incluidas (el paso tiene 11 min). `ia.pista_caida`: texto opcional del aviso cuando la pasarela no responde.
- **Estado:** ambos radares usan el script compartido `herramientas/estado.sh` con cabecera HTTP efímera para guardar su estado JSON en ramas huérfanas de un solo commit (`estado` y `estado-informatica`). Para empezar de cero, borra la rama correspondiente.

## Pruebas

```
python3 -m unittest discover -s tests -t .
```

## Otras carpetas

- **`chat/`** (1-dic, sin instalar): chat con FreeLLMAPI en el grupo de Telegram. **Usa un bot distinto del radar** (otro `/newbot` en @BotFather): si compartieran bot, el radar podría tomar las respuestas del chat por suyas al comprobar un envío y repetir un aviso. Se instala en la LXC 118 con `chat/instalar.sh` (pide el token del bot y detecta el grupo). Uso: `/ia pregunta`, responder a un aviso del radar o escribir al bot por privado; `/nuevo` borra la memoria.
- **`herramientas/rotar-clave-openhands.sh`** (5-dic): cambia la clave de la pasarela que usaba OpenHands (`UNI_API_KEY`), comprueba que las de admin y GitHub siguen igual y, si algo falla, deja todo como estaba.


## 💻 Radar de informática (unificado en `main`)

Resumen diario a las **16:00** (Madrid), al mismo grupo, con repos de informática interesantes para vídeos de técnico informático.

- **Código:** `radar/informatica.py` en la rama única `main`. El flujo `.github/workflows/informatica.yml` ejecuta directamente desde `main` con jobs separados de solo lectura (`prueba`, `diagnostico`) y escritura (`resumen`).
- **Categorías:** Windows y utilidades, Descargas y multimedia, Tele/Fire TV/Kodi/Android, **Homelab, NAS y servidores**, Redes/privacidad/seguridad, IA gratis y agentes, Emulación y retro, y Discos/copias/hardware.
- **Fuentes:** `github.com/trending` (diario, semanal y mensual; también entran picos fuertes ≥150★ hoy / ≥400★ semana o si aparecen en búsqueda), búsquedas temáticas de GitHub (incluyendo homelab, Proxmox, OpenMediaVault, Immich, Portainer, Jellyfin, Stremio, Tailscale, WireGuard y Ventoy), **Hacker News (`Show HN`)** vía Algolia (≥100 puntos, últimos 48 h) y vigilancia con `ETag` de **releases estables de herramientas clave** (`yt-dlp`, `scrcpy`, `rufus`, `Ventoy`, `winutil`, `Win11Debloat`, `tailscale`, `jellyfin`, `immich`, `localsend`, `rustdesk`).
- **Filtro:** fuera cripto, malware, cracks, activadores, trampas y PS5.
- **IA:** una llamada con hasta **28 candidatos** (14 plazas reservadas a búsquedas temáticas / HN) y los mismos proveedores que la scene; devuelve los útiles con nota 6 o más (categoría, para qué sirve, idea de vídeo y dificultad). Si falla o deja menos de 3, plan B con los que más suben. Segunda llamada para los pasos usando hasta 1.200 caracteres de cada README. Sin IA no se copian descripciones en inglés.
- **Mensaje:** como mucho **8 repos**, agrupados por categoría, más el bloque compacto `🆕 Versiones nuevas de herramientas clave` si hay lanzamientos nuevos. Envío idempotente con congelado previo de `trozos_pendientes` y recuperación `en_curso` (sin duplicados). Un repo enviado no se repite en 120 días (estado en la rama `estado-informatica`).
- **Lanzamiento:** cron-job.org a las 16:00 (POST a `/actions/workflows/informatica.yml/dispatches` con `{"ref":"main","inputs":{"modo":"resumen"}}`), con `schedule` de respaldo.
