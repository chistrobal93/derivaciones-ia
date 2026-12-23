# Derivaciones

Propone especialidad y urgencia para derivaciones médicas ficticias. Antes de enviar el texto a la IA oculta teléfonos, correos, RUT y nombres, y nunca deja como Regular algo que podría ser urgente. Todo es una propuesta: la decisión final la toma una persona.

- **Demo:** https://derivaciones.eltobal.com
- **Resultados de la evaluación:** [`resultados/evaluacion.md`](resultados/evaluacion.md)

## Requisitos

- Python 3.12 o superior.
- Una API key del proveedor de IA. Es opcional: sin key, el sistema responde con una regla de palabras clave, marcada como respaldo.

## Instalación

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev,web]"
cp .env.example .env               # Windows: copy .env.example .env
```

Completa `.env` según la sección siguiente.

## Variables de entorno

| Variable | Para qué sirve | Por defecto |
|---|---|---|
| `LLM_PROVIDER` | Empresa del modelo: `anthropic`, `openai`, `gemini`, `ollama` o `compatible` | `anthropic` |
| `LLM_API_KEY` | Key de esa empresa. Vacía, se usa el respaldo sin IA | vacía |
| `LLM_MODEL` | Modelo. Obligatorio con cualquier proveedor que no sea `anthropic` | `claude-haiku-5-5` |
| `LLM_BASE_URL` | URL del servicio. Obligatoria solo con `compatible` | la del proveedor |
| `LLM_PRICE_INPUT_USD_MTOK`, `LLM_PRICE_OUTPUT_USD_MTOK` | Precio por millón de tokens, para estimar el costo | conocidos para `claude-haiku-5-5` y `claude-opus-5-5` |
| `LLM_TIMEOUT_S` | Segundos de espera por llamada | `60` |
| `LLM_MAX_TOKENS` | Tope de tokens de salida por llamada | `8000` |

Ejemplos:

```bash
# Anthropic (por defecto)
LLM_PROVIDER=anthropic
LLM_API_KEY=sk-ant-...

# OpenAI (el precio es opcional y solo sirve para estimar el costo)
LLM_PROVIDER=openai
LLM_API_KEY=sk-...
LLM_MODEL=<nombre del modelo>
LLM_PRICE_INPUT_USD_MTOK=<US$ por millón de tokens de entrada>
LLM_PRICE_OUTPUT_USD_MTOK=<US$ por millón de tokens de salida>

# Modelo local con Ollama, sin key
LLM_PROVIDER=ollama
LLM_MODEL=<modelo descargado en Ollama>
```

Si la key es de Anthropic y `LLM_PROVIDER` apunta a otra empresa, el programa se detiene para no enviarla al servicio equivocado.

## Uso

```bash
# Ocultar datos personales: escribe resultados/derivaciones_oculto.csv
python -m derivaciones ocultar datos/derivaciones.csv

# Clasificar: escribe resultados/salida.csv y resultados/salida_detallada.jsonl
python -m derivaciones clasificar datos/derivaciones.csv
python -m derivaciones clasificar datos/derivaciones.csv --limite 5     # prueba corta
python -m derivaciones clasificar datos/derivaciones.csv --motor regla  # sin IA

# Reproducir la evaluación sin costo, con la corrida de IA ya guardada
python evaluacion/reproducir.py
```

`clasificar` acepta `--motor ia` (por defecto), `regla` (la regla simple de comparación) o `respaldo` (la regla con resguardo: lo que quedaría Regular pasa a revisión humana).

## Demo web local

```bash
uvicorn derivaciones.servir:app --port 3002
```

Abre http://127.0.0.1:3002, sube un CSV con la columna `texto` (hasta 10 filas) o pega un texto, y descarga las propuestas.

## Pruebas

```bash
pytest
```

## Licencia

MIT
