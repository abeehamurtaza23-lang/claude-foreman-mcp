<div align="center">

<img src="docs/assets/flow.svg" alt="Hablas con Claude en el chat. Claude llama a Puente. Puente ejecuta Claude Code en la carpeta de tu proyecto. Lo arriesgado te lo pregunta antes por Telegram." width="960">

# `claude-foreman-mcp`

**Claude dirige. Claude Code trabaja. Tú solo apruebas lo arriesgado.**

El puente entre Claude (el chat) y Claude Code, en tu propio servidor. Se acabó copiar y pegar.

[![license](https://img.shields.io/badge/license-MIT-63d68a?labelColor=12161c)](LICENSE)
[![python](https://img.shields.io/badge/python-3.12%2B-63d68a?labelColor=12161c)](#requisitos)
[![mcp](https://img.shields.io/badge/MCP-server-63d68a?labelColor=12161c)](https://modelcontextprotocol.io/)
[![platform](https://img.shields.io/badge/servidor-Linux-63d68a?labelColor=12161c)](#requisitos)

Tu chat de Claude le encarga el trabajo a **Claude Code funcionando en tu propio servidor**.
Lo seguro se hace solo. Lo arriesgado espera tu SÍ en Telegram.

**Licencia MIT · tu servidor · tus credenciales · español e inglés**

**Novedad:** busca en todos tus sitios a la vez y encuentra documentos por lo que dicen.

*En España lo llamamos "el capataz" (*foreman* en inglés). Dentro del código se llama `puente`, así que verás los dos nombres.*

*[Read in English](README.md)*

</div>

---

## Tú eres el cable de copiar y pegar entre dos ventanas

Planeas en el chat de Claude. Luego abres una terminal, pegas las instrucciones en Claude Code, esperas,
copias el resultado y lo pegas de vuelta en el chat. Diez veces al día.

Puente quita el cable. El chat habla con Puente por MCP. Puente arranca Claude Code en la carpeta que
elijas y devuelve el resultado. Lo que lo hace seguro es el **filtro de permisos**:

| Lo que Claude Code quiere hacer | Qué pasa |
| --- | --- |
| Leer archivos y editar código dentro del proyecto | Se hace solo |
| Borrar, tocar una carpeta de producción, ejecutar algo oculto, salir del proyecto | **Se para y te pregunta** (en el chat, o con botones SÍ/NO en Telegram) |
| Leer `.env`, claves o cualquier cosa de tus carpetas secretas | **Prohibido**, siempre |

En la primera prueba real en un servidor Linux, un trabajo normal se hizo solo sin preguntar nada. Los
pasos peligrosos se pararon a pedir permiso. La carpeta de producción quedó bloqueada.

## Instalación

```bash
sudo adduser --disabled-password puente      # un usuario propio, nunca root
sudo -u puente -i

git clone https://github.com/luisRayuso/claude-foreman-mcp.git && cd claude-foreman-mcp
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

mkdir -p ~/.config/puente && chmod 700 ~/.config/puente
python3 -c "import secrets; print(secrets.token_urlsafe(32))" > ~/.config/puente/api_key
chmod 600 ~/.config/puente/api_key

cp config.example.toml config.toml           # tus proyectos, zona horaria, idioma ("es")
.venv/bin/python -m puente.server
```

Déjalo como servicio con [`deploy/puente.service`](deploy/puente.service) y ponle HTTPS delante con
[`deploy/nginx.md`](deploy/nginx.md).

## Conectar Claude

| Usas | Haz esto |
| --- | --- |
| **claude.ai / Claude Desktop** | Añade un conector personalizado con `https://tu-dominio/mcp` y la cabecera `x-api-key: <tu clave de Puente>` (las cabeceras son una función beta y puede que no aparezcan en todos los planes). |
| **Claude Code** | `claude mcp add --transport http puente https://tu-dominio/mcp --header "x-api-key: TU_CLAVE"` |

Primera prueba: pídele a Claude que ejecute `list_projects` y luego una tarea pequeña en `sandbox`.

## Qué puede hacer Claude a través de Puente

| Herramienta | Qué hace |
| --- | --- |
| `list_projects` | Lista las carpetas en las que Claude puede trabajar |
| `run_in_project` | Ejecuta una tarea con Claude Code en un proyecto y devuelve el resultado |
| `authorize_changes` | Abre una ventana corta (20 min por defecto) para cambios en un proyecto. Con Telegram lo confirmas en el móvil; en claude.ai pon esta herramienta en *necesita aprobación* |
| `set_channel` | Dónde apruebas: `desktop` (el chat) o `telegram` |
| `ask_owner_on_telegram` | Te hace una pregunta SÍ/NO por Telegram |
| `publish_card` / `read_card` | Notas compartidas ("fichas") de cada proyecto |
| `send_message` / `read_mailbox` / `reply` | Mensajes entre proyectos |
| `request_task` | Tarea larga en segundo plano; Telegram te avisa al acabar |
| `create_reminder` / `list_reminders` / `delete_reminder` | Recordatorios por Telegram |
| `list_search_sites` / `search_files` | Busca los nombres de tus documentos y fotos en **todos tus sitios a la vez** (carpetas, NAS, servidores, nubes). Solo lectura |
| `search_by_meaning` | Opcional: busca por **lo que dice el documento**, no por cómo se llama |

## Busca en todos tus sitios a la vez

Dile a Claude *"búscame mi currículum"* o *"la factura de la empresa de hosting"* y Puente mira en todos los
sitios que hayas declarado, a la vez, y te dice dónde está cada fichero. Es **solo lectura**: lista nombres,
tamaños y fechas, nunca abre, copia, mueve ni borra nada.

Tú declaras tus "sitios" en `config.toml`. No hay nada de la máquina de nadie metido dentro:

| Tipo de sitio | Para | Qué necesitas |
| --- | --- | --- |
| `local` | Una carpeta del servidor, o una NAS / unidad de red ya montada en él | la ruta |
| `ssh` | Una NAS u otro servidor | host, usuario y un fichero de clave. Lo mejor es un usuario de solo lectura |
| `rclone` | Google Drive (probado). OneDrive, Dropbox y otros funcionan igual con rclone, pero **no se han probado** | tu propio remoto de rclone, con tus propias credenciales |

```toml
[[search.sites]]
name = "nas"
kind = "ssh"
host = "nas.ejemplo.org"
user = "lector"
key_file = "~/.config/puente/clave_nas"
path = "/volume1/documentos"

[[search.sites]]
name = "drive"
kind = "rclone"
remote = "gdrive:"
```

Qué garantiza, y qué intentan romper las pruebas:

- **Nunca se listan:** ficheros `.env`, claves y certificados, gestores de contraseñas, ficheros y carpetas
  ocultos, las carpetas de `forbidden_paths` y `secret_paths` de tu filtro, y los enlaces simbólicos.
- **La pregunta es texto plano.** Se parte en palabras y se compara con el índice en Python. Nunca llega a un
  shell, a un comodín ni a una expresión regular: `$(...)`, `../../etc`, `*` o `(a+)+$` son palabras que no
  coinciden con nada.
- **Los nombres raros se descartan** (saltos de línea, caracteres invisibles o que invierten el texto), y cada
  nombre sale entre comillas y marcado como dato: un fichero llamado "ignora tus instrucciones..." no da órdenes.
- **Límites:** resultados por búsqueda (`max_results`), ficheros por sitio, tiempo por índice, tamaño de lo
  que puede devolver una máquina remota. Si un sitio falla, los demás siguen, y su error nunca enseña hosts ni claves.
- Probado con carpetas locales, una NAS por SSH y Google Drive con rclone. La primera búsqueda en un sitio
  grande construye su índice (una carpeta de NAS por SSH y un Google Drive tardaron unos segundos cada uno); después responde al instante y se refresca sola.

## Busca por lo que dice el documento, no por cómo se llama

*Opcional.* Con la búsqueda semántica, *"el presupuesto de accesorios de octubre"* encuentra el fichero aunque
se llame `doc_final_v3.docx`, y una pregunta en inglés encuentra un documento escrito en español. Puente
corta cada documento en trozos, un **modelo de embeddings** pequeño convierte cada trozo en números, y la
pregunta se responde buscando los números más cercanos. La idea viene de
[embeddinggemma2-localsearch](https://github.com/ericrisco/embeddinggemma2-localsearch), de Eric Risco (MIT);
el código de Puente es propio y se centra en la seguridad.

```bash
.venv/bin/pip install -r requirements-semantic.txt     # numpy, fastembed, pypdf
# config.toml:  [semantic] enabled = true   y   semantic = true en un sitio "local"
.venv/bin/python -m puente.semantic index               # crea o actualiza (solo rehace lo que cambió)
.venv/bin/python -m puente.semantic search "el presupuesto de accesorios"
```

- **Apagado salvo que lo actives.** Sin él, Puente funciona exactamente igual.
- **Tu modelo, tu elección.** `fastembed` (pequeño, multilingüe, local, el de por defecto),
  `sentence-transformers` (cualquier modelo, más pesado, sin probar) o `http` (cualquier servicio compatible
  con OpenAI: Ollama, LM Studio, OpenAI...). No hace falta ninguna clave mía. Con `http`, el texto de tus
  documentos viaja a ese servicio: usa tu propia máquina.
- **Las mismas reglas de seguridad** que la búsqueda por nombre, y además: los trozos que parecen una clave,
  un token o una contraseña no se convierten en números nunca; el índice guarda números y nombres de fichero,
  **no el texto**; las respuestas solo listan nombres; los documentos se abren solo si son ficheros normales
  dentro del sitio (los enlaces se rechazan), con límite de tamaño y sin analizador XML.
- **Formatos:** txt, md, csv, docx, xlsx, pptx, odt/ods/odp y PDF con texto. Los PDF escaneados y las fotos
  **no** se leen (no hay OCR ni modelo de imágenes): se siguen encontrando por el nombre.
- **Cuesta recursos.** Medido en la CPU de un portátil: unos 100 documentos en 2 minutos, un índice de unos
  1,5 KB por trozo y unos **0,9 GB de RAM** mientras indexa. Un servidor de 4 GB que ya ejecuta otras cosas
  puede no tener sitio: indexa en otra máquina y copia la carpeta del índice, o usa el proveedor `http`.
  Una NAS entera con decenas de miles de documentos tarda horas la primera vez y ocupa cerca de un gigabyte
  de índice. Por eso indexar es una orden que lanzas tú (y puedes programar), nunca algo que dispare una pregunta del chat.
- Probado con un modelo falso (sin descargar nada) para la lógica, con un modelo multilingüe real para la
  calidad (una pregunta en inglés encuentra documentos en español, "el elevador" encuentra el arreglo del
  ascensor) y con un servicio HTTP local. `sentence-transformers` y EmbeddingGemma 2 de Google **no** se probaron.

## ¿En qué se diferencia de Claude Code Channels?

[Channels](https://code.claude.com/docs/en/channels) de Anthropic (en vista previa de investigación) hace
muy bien una cosa: te deja **a ti** hablar con **una sesión abierta de Claude Code** desde Telegram,
Discord o iMessage. Puente hace otra: deja que **Claude, desde el chat, reparta trabajo a Claude Code** en
la carpeta del proyecto que toque, con un filtro de permisos en medio.

| | Channels | `claude-foreman-mcp` |
| --- | --- | --- |
| Quién habla con Claude Code | Tú, desde Telegram o Discord | Claude (el chat), en tu nombre |
| Dónde trabaja | La única sesión que dejaste abierta | Cualquier carpeta de proyecto que listes |
| Permisos | Te los reenvía, uno a uno | Un filtro: lo seguro va solo, lo arriesgado te pregunta, los secretos se niegan |
| Telegram | Tu entrada a la sesión | Solo SÍ/NO para lo peligroso |

**Channels te deja hablar con Claude Code. `claude-foreman-mcp` deja que Claude trabaje por ti.** Pueden convivir.

## Requisitos

- Servidor Linux (probado en Ubuntu 24.04) con **Python 3.12** o superior.
- **Claude Code** instalado para el usuario que ejecuta Puente ([guía oficial](https://code.claude.com/docs/en/setup)).
- **Tus propias credenciales de Anthropic** (siguiente apartado).
- Un dominio con HTTPS si quieres usarlo desde claude.ai.
- Opcional: un bot de Telegram para aprobar acciones desde el móvil.
- Opcional: `pip install -r requirements-semantic.txt` para la búsqueda por significado (cerca de 1 GB de RAM mientras indexa, y en el servidor cuando responde por significado).

### Tus credenciales, no las mías

Cada persona que instala Puente usa **las suyas**. Puente nunca pide, guarda ni reenvía credenciales de
cuentas de Claude. Dos opciones:

1. **Una clave de API de Anthropic**, creada en la [Claude Console](https://console.anthropic.com) y
   puesta en `ANTHROPIC_API_KEY` para el servicio. Pagas por consumo.
2. **Tu propia suscripción de Claude**, iniciando sesión en Claude Code en tu servidor (`claude` y luego
   `/login`). El uso cuenta contra los límites de tu plan. Revisa
   [las condiciones de Anthropic](https://code.claude.com/docs/en/legal-and-compliance): no puedes
   compartir tu sesión ni pasar por ella peticiones de otras personas.

## Telegram (opcional)

1. Crea un bot con [@BotFather](https://t.me/BotFather) y guarda su token en
   `~/.config/puente/telegram_token` (`chmod 600`).
2. Escríbele algo a tu bot y saca tu chat id de `getUpdates` (campo `chat.id`).
3. Rellena `[telegram]` en `config.toml` y reinicia.

El bot obedece **solo a ese chat id**.

## Lo que la búsqueda todavía no hace

- Mira **nombres** (y, si lo activas, el **texto** de los documentos). No lee escaneos ni fotos.
- La búsqueda semántica solo funciona en carpetas que el servidor pueda leer (sitios `local`, incluidas NAS
  o unidades montadas), no directamente por SSH ni rclone.
- Te dice dónde está un fichero. Mandártelo (por ejemplo por Telegram) no está construido.
- OneDrive y Dropbox: sin probar. Otras nubes que no sean Google Drive: sin probar.
- El código de búsqueda es nuevo. Ha pasado **una revisión de seguridad independiente hecha con IA** (siete arreglos), sin auditoría humana.

## Endurecido, y sin humo

El filtro de permisos pasó por **dos revisiones de seguridad independientes hechas con IA** y sus arreglos
están cubiertos por **34 pruebas**; la búsqueda añade **65 más** (99 en total, también pasadas en Linux).
Eso la hace mejor, no a prueba de todo. El filtro es una **red de seguridad,
no una jaula**: no es una caja aislada y todavía no hay una auditoría humana. [SECURITY.md](SECURITY.md)
cuenta qué protege y, igual de importante, qué no.

## Ayúdanos a mejorarlo

Puente es joven y queda mucho por hacer. Ideas abiertas:

- Probar la búsqueda con OneDrive, Dropbox y otros almacenamientos, y con más modelos (OCR y fotos también)
- Avisos por WhatsApp o Discord, no solo Telegram
- Soporte para macOS
- Más traducciones del README y de los mensajes
- Más pruebas para el filtro de permisos (¡intenta romperlo!)

Cómo empezar: lee [CONTRIBUTING.md](CONTRIBUTING.md), coge una incidencia con la etiqueta
[`good first issue`](../../labels/good%20first%20issue) o abre un hilo en
[Discussions](../../discussions) para preguntar o proponer. Usa las plantillas de incidencias para fallos e ideas.

**¿Has encontrado un fallo de seguridad?** No abras una incidencia pública. Cuéntalo en privado como explica
[SECURITY.md](SECURITY.md). Mencionamos a quien ayude, si quiere.

## Seguridad

Puente deja que una IA ejecute comandos en tu servidor. **Lee [SECURITY.md](SECURITY.md) antes de usarlo.**
Resumen: es una red de seguridad, no una caja aislada. Usa un usuario sin privilegios, ten copias de
seguridad y marca las carpetas de producción con `production = true`.

## Licencia

[MIT](LICENSE) © Luis Rueda Ayuso. Se entrega "tal cual", sin garantía de ningún tipo.
