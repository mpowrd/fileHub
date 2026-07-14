# FileHub

Gestor de archivos local con agentes de IA que clasifica, organiza y busca archivos
usando modelos de lenguaje locales. **Todo el procesamiento ocurre en tu máquina.**
Cero telemetría. Privacidad total.

## Filosofía

En lugar de clasificar archivos manualmente y perder tiempo buscando, delegamos esa
tarea a un conjunto de agentes de IA que trabajan sobre un directorio controlado.
El sistema aprende de tus correcciones y mejora con el tiempo.

### Principios

- **Local first**: nada sale de tu ordenador. Modelos, embeddings, base de datos:
  todo local.
- **Control humano**: el sistema propone, tú decides. Solo se mueven automáticamente
  los archivos con una confianza superior a 0.9.
- **Aprendizaje continuo**: cada corrección manual alimenta al modelo para futuras
  decisiones.
- **Transparencia**: cada decisión queda registrada en logs e informes.

---

## Arquitectura

### Zonas del sistema

```
┌─────────────────────────────────────────────────────────┐
│                   TU SISTEMA DE ARCHIVOS                │
│                                                         │
│  /ia/inbox/          ← Zona de ingestión                │
│  │  Solo el agente tiene permisos aquí                  │
│  │  El usuario deposita archivos nuevos                 │
│  │                                                     │
│  /ia/quarantine/     ← Archivos con baja confianza      │
│  │                                                     │
│  /ia/logs/           ← Registro de todas las decisiones │
│  │                                                     │
│  /ia/index/          ← SQLite + ChromaDB                │
│  │                                                     │
│  /ia/reports/        ← Informes de cuarentena           │
│                                                         │
│  /Documentos/Facturas/              ← Directorios      │
│  /Documentos/Estudio/                  gestionados con   │
│  /Documentos/Documentacion/            .foldermeta.json  │
│  /Multimedia/Fotos/                                      │
│  /Codigo/Proyectos/                                      │
└─────────────────────────────────────────────────────────┘
```

### Agentes del sistema

Cada agente es un módulo independiente con una única responsabilidad:

| Agente | Responsabilidad | Entrada | Salida |
|--------|----------------|---------|--------|
| **Extractor** | Lee PDFs, DOCX, imágenes (OCR). Extrae texto y metadatos. | Archivo (path) | Texto plano + metadatos |
| **Clasificador** | Decide a qué carpeta pertenece un archivo usando el LLM. | Texto + carpetas disponibles | `{folder, confidence, reason}` |
| **Validador** | Compara la confianza con el umbral (0.9). Decide si mover, poner en cuarentena o pedir revisión. | Decisión del clasificador | `AUTO_MOVE`, `QUARANTINE`, `NEEDS_REVIEW` |
| **Movedor** | Ejecuta el movimiento físico del archivo (copia + verifica hash + borra origen). | Archivo + carpeta destino | Éxito / Error |
| **Buscador** | Responde consultas en lenguaje natural usando embeddings semánticos. | Consulta del usuario | Resultados ordenados por relevancia |
| **Aprendiz** | Registra las correcciones manuales del usuario para mejorar futuras clasificaciones. | Movimiento manual | Actualización del histórico |

### Flujo de datos completo

```
Usuario copia archivo a /ia/inbox/
              │
              ▼
    ┌─────────────────┐
    │  WATCHER         │  ← watchdog detecta nuevo archivo
    │  (monitor)       │
    └────────┬────────┘
             │
             ▼
    ┌─────────────────┐
    │  INGESTOR        │  ← calcula SHA-256 del archivo
    │  (pipeline)      │     inserta en tabla files (SQLite)
    └────────┬────────┘
             │
             ▼
    ┌─────────────────┐
    │  EXTRACTOR       │  ← extrae texto de PDF/DOCX/imagen
    │  (agente)        │     divide en chunks
    └────────┬────────┘
             │
             ▼
    ┌─────────────────┐
    │  EMBEDDINGS      │  ← genera vectores con
    │  (index)         │     multilingual-e5-small
    └────────┬────────┘
             │
             ▼
    ┌─────────────────┐
    │  VECTOR STORE    │  ← almacena en ChromaDB
    │  (index)         │     (colección: file_content)
    └────────┬────────┘
             │
             ▼
    ┌─────────────────┐
    │  CLASSIFIER      │  ← prompt a Qwen2.5 7B con:
    │  (agente)        │     - descripciones de carpetas
    └────────┬────────┘       - tags de cada carpeta
             │                - contenido del archivo
             ▼                → {folder, confidence, reason}
    ┌─────────────────┐
    │  VALIDATOR       │  ← ¿confidence > 0.9?
    │  (agente)        │
    └────────┬────────┘
             │
       ┌─────┴─────┐
       ▼             ▼
   ≥ 0.9          < 0.9
       │             │
       ▼             ▼
  ┌─────────┐  ┌──────────────┐
  │ MOVER   │  │ QUARANTINE   │
  │ mueve   │  │ + REPORTE    │
  │ archivo │  │ para usuario │
  └─────────┘  └──────────────┘
                     │
                     ▼
              Usuario decide
              mover manualmente
                     │
                     ▼
              ┌──────────────┐
              │ LEARNER      │
              │ registra     │
              │ corrección   │
              └──────────────┘
```

---

## Stack tecnológico

| Componente | Tecnología | Rol |
|-----------|-----------|-----|
| **Python** | 3.12+ | Lenguaje principal |
| **Ollama** | Servidor local de LLMs | Ejecuta Qwen2.5 7B para clasificación y búsqueda |
| **Qwen2.5 7B** | Modelo de lenguaje | Clasifica archivos, entiende consultas en español |
| **multilingual-e5-small** | Modelo de embeddings | Genera vectores de 384 dimensiones, soporta español |
| **ChromaDB** | Base de datos vectorial | Almacena y busca embeddings (contenido + nombres) |
| **SQLite** | Base de datos relacional | Metadatos de archivos, carpetas, decisiones, correcciones |
| **PyMuPDF** | Lector de PDFs | Extrae texto de PDFs |
| **python-docx** | Lector de DOCX | Extrae texto de documentos Word |
| **Pillow + pytesseract** | OCR | Extrae texto de imágenes (opcional) |
| **Watchdog** | Monitor de archivos | Detecta cambios en /ia/inbox en tiempo real |
| **Click + Rich** | CLI | Interfaz de terminal con formato |
| **FastAPI + Jinja2** | Web | Panel web para búsqueda e informes |
| **PyYAML** | Configuración | Archivos folders.yaml y settings.yaml |
| **Pydantic** | Validación | Modelos de datos tipados |

### ¿Por qué Ollama?

Ollama es la forma más sencilla de ejecutar modelos de lenguaje localmente:

```bash
ollama pull qwen2.5:7b
```

Expone una API REST en `http://localhost:11434` compatible con el formato de chat
de OpenAI. Nuestro clasificador envía prompts y recibe JSON estructurado.

### ¿Por qué ChromaDB en vez de sqlite-vss?

`sqlite-vss` tiene problemas de compatibilidad en Windows y ya no recibe
mantenimiento activo. ChromaDB es una alternativa madura que:

- Usa SQLite como backend de metadatos por defecto
- Soporta múltiples colecciones de vectores
- Tiene API Python limpia y bien documentada
- Funciona perfectamente en Windows

---

## Base de datos

### SQLite — Esquema

```sql
-- Archivos indexados
CREATE TABLE files (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    path        TEXT NOT NULL,                  -- ruta original en inbox
    hash        TEXT NOT NULL UNIQUE,           -- SHA-256
    mime        TEXT,                           -- application/pdf, image/png, ...
    size_bytes  INTEGER,
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    indexed_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Carpetas gestionadas (cargadas desde folders.yaml)
CREATE TABLE folders (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    path        TEXT NOT NULL UNIQUE,           -- ruta relativa
    root        TEXT NOT NULL,                  -- raíz absoluta
    description TEXT,                           -- descripción para el clasificador
    tags        TEXT,                           -- JSON array de tags
    priority    INTEGER DEFAULT 0
);

-- Chunks de texto extraído (para embeddings)
CREATE TABLE chunks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id     INTEGER NOT NULL REFERENCES files(id),
    chunk_index INTEGER,                        -- orden del chunk
    text        TEXT NOT NULL,                  -- texto plano extraído
    embedding_id TEXT,                          -- referencia al embedding en ChromaDB
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Decisiones de clasificación
CREATE TABLE decisions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id     INTEGER NOT NULL REFERENCES files(id),
    folder_id   INTEGER REFERENCES folders(id),
    confidence  REAL,                           -- 0.0 a 1.0
    reason      TEXT,                           -- explicación del LLM
    status      TEXT,                           -- AUTO_MOVE, QUARANTINE, NEEDS_REVIEW
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Correcciones manuales del usuario (aprendizaje)
CREATE TABLE corrections (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id     INTEGER NOT NULL REFERENCES files(id),
    from_folder_id INTEGER REFERENCES folders(id),
    to_folder_id   INTEGER NOT NULL REFERENCES folders(id),
    corrected_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### ChromaDB — Colecciones

| Colección | Propósito | Dimensionalidad |
|-----------|----------|----------------|
| `file_content` | Texto extraído de los archivos | 384 |
| `file_name` | Nombres de archivo | 384 |
| `folder_descriptions` | Descripciones de carpetas (para matching) | 384 |

Los metadatos de cada documento en ChromaDB incluyen: `file_id`, `hash`, `mime`,
`chunk_index`, `folder_id` (si ya está clasificado).

---

## Configuración

### config/settings.yaml

```yaml
# ── Modelo de lenguaje ──
llm:
  model: "qwen2.5:7b"
  provider: "ollama"                # único soportado actualmente
  host: "http://localhost:11434"

# ── Embeddings ──
embeddings:
  model: "intfloat/multilingual-e5-small"
  dimension: 384
  device: "cpu"                     # "cpu" o "cuda"

# ── Indexación ──
index:
  db_path: "./ia/index/filehub.db"   # SQLite
  vector_store_path: "./ia/index/chroma"

# ── Pipeline de clasificación ──
pipeline:
  confidence_threshold: 0.9
  dry_run: true                      # false = mover realmente
  scan_interval_seconds: 30

# ── Zonas del sistema ──
paths:
  inbox: "./ia/inbox"
  quarantine: "./ia/quarantine"
  logs: "./ia/logs"
  reports: "./ia/reports"
```

### config/folders.yaml

```yaml
# ── Raíces gestionadas ──
managed_roots:
  - path: "%USERPROFILE%/Documents"
    description: "Documentos"
  - path: "%USERPROFILE%/Media"
    description: "Fotos y vídeos"
  - path: "%USERPROFILE%/Code"
    description: "Repositorios y proyectos"

  - path: "%USERPROFILE%/Docs"
    description: "Documentación y manuales"

# ── Carpetas concretas ──
folders:
  - path: "Documents/Invoices"
    root: "%USERPROFILE%/Documents"
    description: "Facturas y recibos de servicios, compras y suscripciones"
    tags: ["factura", "recibo", "banco", "pago", "luz", "agua", "internet"]
    priority: 10

  - path: "Documents/Study"
    root: "%USERPROFILE%/Documents"
    description: "Apuntes, trabajos prácticos, exámenes y material de estudio"
    tags: ["estudio", "apuntes", "examen", "trabajo"]
    priority: 8

  - path: "Documents/Contracts"
    root: "%USERPROFILE%/Documents"
    description: "Contratos laborales, de alquiler y documentos legales firmados"
    tags: ["contrato", "legal", "firma", "alquiler", "trabajo"]
    priority: 9

  - path: "Media/Photos"
    root: "%USERPROFILE%/Media"
    description: "Fotografías, capturas de pantalla e imágenes"
    tags: ["foto", "imagen", "captura", "screenshot", "selfie"]
    priority: 5

  - path: "Code/Projects"
    root: "%USERPROFILE%/Code"
    description: "Repositorios de código, proyectos de programación y scripts"
    tags: ["codigo", "proyecto", "repositorio", "script", "programacion"]
    priority: 7

  - path: "Docs/Reference"
    root: "%USERPROFILE%/Docs"
    description: "Documentación, manuales, guías de referencia y notas"
    tags: ["documentacion", "manual", "referencia"]
    priority: 6
```

Cada carpeta puede tener además un archivo `.foldermeta.json` _in situ_:

```json
{
  "description": "Facturas y recibos",
  "tags": ["factura", "recibo", "banco"],
  "priority": 10
}
```

Esto permite que las carpetas se auto-documenten sin depender exclusivamente de
`folders.yaml`.

---

## Motor de búsqueda

La búsqueda no es solo por nombre de archivo. Combina tres capas:

1. **Búsqueda textual**: SQLite `LIKE` sobre nombres de archivo y texto extraído
2. **Búsqueda por metadatos**: filtros por tipo MIME, fecha, carpeta, tags
3. **Búsqueda semántica**: embedding de la consulta → similitud coseno contra ChromaDB

### Ejemplos de consultas que debería entender

| Consulta | Qué busca realmente |
|----------|-------------------|
| `"factura del agua de marzo"` | Contenido que mencione agua + fecha marzo + tipo factura |
| `"apuntes de bases de datos"` | Texto sobre bases de datos en PDFs/DOCX de la carpeta Universidad |
| `"foto de la playa del verano pasado"` | Imágenes con metadatos de verano + contenido visual playa |
| `"contrato de alquiler 2024"` | Documentos en Contratos que mencionen alquiler + fecha 2024 |

---

## Comandos CLI

```
filehub scan                  Escanea /ia/inbox e indexa archivos nuevos
filehub index --path DIR      Indexa un directorio completo (bulk import)
filehub search "consulta"     Búsqueda semántica en lenguaje natural
filehub classify              Clasifica archivos en inbox (dry-run)
filehub classify --auto       Clasifica + mueve si confidence > 0.9
filehub report                Genera informe de archivos en cuarentena
filehub move FILE FOLDER      Mueve un archivo manualmente (alimenta al learner)
filehub watch                 Inicia el monitor en segundo plano
filehub web                   Inicia el panel web en http://localhost:8000
filehub folders list          Lista carpetas gestionadas
filehub folders add PATH      Añade una nueva carpeta gestionada
filehub status                Estado del sistema (archivos pendientes, indexados, etc.)
```

---

## Panel web

En la Fase 5 se implementa un panel web con FastAPI + Jinja2:

- **Dashboard**: archivos en inbox, en cuarentena, clasificados hoy
- **Búsqueda**: interfaz visual para consultas semánticas con preview de resultados
- **Informes**: visualización de archivos en cuarentena con opción de mover manualmente
- **Logs**: historial de decisiones del clasificador

---

## Hoja de ruta

### Fase 1 — Core & Index (actual)

> Escanear, hashear, indexar. Sin IA todavía.

- [ ] `core/config.py` — carga y validación de YAMLs
- [ ] `core/models.py` — dataclasses del dominio
- [ ] `core/settings.py` — configuración global tipada (Pydantic)
- [ ] `index/database.py` — esquema SQLite y operaciones CRUD
- [ ] `index/embeddings.py` — wrapper de sentence-transformers
- [ ] `index/vector_store.py` — wrapper de ChromaDB
- [ ] `pipeline/ingest.py` — escanea inbox → hash → inserta en DB
- [ ] `cli/commands.py` — comando `scan`, `index`, `status`, `folders`

### Fase 2 — Extractores

> Leer PDFs, DOCX, imágenes.

- [ ] `agents/extractor.py` — extracción de texto y metadatos
- [ ] Ampliar `pipeline/ingest.py` para generar chunks + embeddings

### Fase 3 — Búsqueda semántica

> "factura del agua de marzo"

- [ ] `agents/searcher.py` — busca por contenido, metadatos y embeddings
- [ ] `cli/commands.py` — comando `search`

### Fase 4 — Clasificación

> El LLM decide dónde va cada archivo.

- [ ] `agents/classifier.py` — prompt engineering para Qwen2.5
- [ ] `agents/validator.py` — umbral de confianza
- [ ] `pipeline/classify.py` — orquestación de clasificación
- [ ] `pipeline/report.py` — informes de cuarentena
- [ ] `cli/commands.py` — comandos `classify`, `report`, `move`

### Fase 5 — Agente autónomo + Web

> Monitor continuo, movimientos automáticos, aprendizaje, panel web.

- [ ] `agents/mover.py` — movimiento seguro con verificación
- [ ] `agents/learner.py` — aprendizaje de correcciones
- [ ] `monitor/watcher.py` — watchdog sobre inbox
- [ ] `web/` — FastAPI + Jinja2 + templates
- [ ] `cli/commands.py` — comandos `watch`, `web`

---

## Estructura de directorios del proyecto

```
fileHub/
├── .gitignore
├── .python-version
├── pyproject.toml
├── README.md
├── opencode.json
│
├── config/
│   ├── folders.yaml          ← Definición de directorios gestionados
│   └── settings.yaml         ← Config global (modelo, umbrales, rutas)
│
├── ia/                       ← Datos de runtime (NO se commitea)
│   ├── inbox/                ← Zona de ingestión
│   ├── quarantine/           ← Archivos con baja confianza
│   ├── logs/                 ← Registro de decisiones
│   ├── index/                ← SQLite + ChromaDB
│   └── reports/              ← Informes de cuarentena
│
├── src/
│   └── filehub/
│       ├── __init__.py
│       ├── main.py                        ← Punto de entrada CLI
│       │
│       ├── core/
│       │   ├── __init__.py
│       │   ├── config.py                  ← Carga y validación de YAMLs
│       │   ├── models.py                  ← Dataclasses del dominio
│       │   └── settings.py                ← Config global tipada (Pydantic)
│       │
│       ├── agents/
│       │   ├── __init__.py
│       │   ├── extractor.py               ← Extrae texto de PDF/DOCX/imagen
│       │   ├── classifier.py              ← Clasifica con LLM
│       │   ├── validator.py               ← Valida confianza
│       │   ├── mover.py                   ← Mueve archivos
│       │   ├── searcher.py                ← Búsqueda semántica
│       │   └── learner.py                 ← Aprende correcciones
│       │
│       ├── index/
│       │   ├── __init__.py
│       │   ├── database.py               ← SQLite (esquema + CRUD)
│       │   ├── embeddings.py             ← Generación de embeddings
│       │   └── vector_store.py           ← ChromaDB wrapper
│       │
│       ├── monitor/
│       │   ├── __init__.py
│       │   └── watcher.py                ← Watchdog sobre inbox
│       │
│       ├── pipeline/
│       │   ├── __init__.py
│       │   ├── ingest.py                 ← Escaneo → hash → insert
│       │   ├── classify.py               ← Clasificación → validación
│       │   └── report.py                 ← Informes de cuarentena
│       │
│       ├── web/
│       │   ├── __init__.py
│       │   ├── app.py                    ← FastAPI
│       │   ├── templates/                ← Jinja2 HTML
│       │   └── static/                   ← CSS, JS
│       │
│       └── cli/
│           ├── __init__.py
│           └── commands.py               ← Click/Typer commands
│
└── tests/
    ├── __init__.py
    ├── test_extractor.py
    ├── test_classifier.py
    ├── test_database.py
    ├── test_searcher.py
    └── test_pipeline.py
```

---

## Instalación

### Requisitos previos

1. **Python 3.12+** y **uv**:
   ```bash
   pip install uv
   ```

2. **Ollama** con Qwen2.5 7B:
   ```bash
   ollama pull qwen2.5:7b
   ```

3. **Tesseract OCR** (opcional, solo para OCR de imágenes):
   ```bash
   winget install tesseract-ocr
   ```

### Instalación del proyecto

```bash
git clone <repo>
cd fileHub
uv sync
```

### Configuración inicial

1. Copia y edita `config/settings.yaml` con tus rutas
2. Define tus carpetas en `config/folders.yaml`
3. Crea los directorios de runtime:
   ```bash
   mkdir -p ia/inbox ia/quarantine ia/logs ia/index ia/reports
   ```

---

## Modo de desarrollo

Para ejecutar el proyecto en modo desarrollo:

```bash
uv run filehub --help
```

Para ejecutar tests:

```bash
uv run pytest
```

Para linting:

```bash
uv run ruff check src/
```

---

## Notas de diseño

### ¿Por qué no usamos LangChain o CrewAI?

Estos frameworks añaden una capa de abstracción que oscurece lo que realmente
está pasando. Para un proyecto educativo y de control total, es mejor implementar
los pipelines directamente con las librerías base (ollama, sentence-transformers,
chromadb). Así entiendes cada paso del proceso.

### ¿Por qué ChromaDB y no FAISS?

FAISS es más rápido en datasets enormes (millones de vectores), pero para un
gestor de archivos local con miles de documentos, ChromaDB es más que suficiente
y mucho más fácil de usar (persistencia automática, API simple, sin compilación).

### ¿Por qué Qwen2.5 y no Llama 3.1?

Qwen2.5 tiene mejor rendimiento en español y es más ligero (7B vs 8B). Como
nuestro caso de uso es clasificación de texto en español y consultas en lenguaje
natural, el soporte multilingüe es crítico.
