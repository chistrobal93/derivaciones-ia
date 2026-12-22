# Evaluación contra las derivaciones etiquetadas

Generado con `python -m derivaciones evaluar`; no se edita a mano.
Todas las salidas son propuestas: la decisión final la toma una persona.

## Métricas por sistema

| Sistema | Urgentes seguras | Urgente → Regular | Revisión humana | Urgencia exacta | Especialidad exacta | Subestimadas | Sobreestimadas |
|---|---|---|---|---|---|---|---|
| Regla simple | 5/8 (62 %) | 3 (NO cumple CA1) | 0/40 (0 %) | 26/40 (65 %) | 37/40 (92 %) | 11 | 3 |
| Respaldo seguro | 8/8 (100 %) | 0 (cumple CA1) | 28/40 (70 %) | 9/40 (22 %) | 37/40 (92 %) | 0 | 3 |
| IA: Claude Haiku 5.5 | 8/8 (100 %) | 0 (cumple CA1) | 0/40 (0 %) | 40/40 (100 %) | 39/40 (98 %) | 0 | 0 |

- **Urgentes seguras** (métrica principal): Urgentes que quedan como Urgente o Revisión humana.
- **Urgente → Regular**: el error más grave (R3); CA1 exige cero.
- **Revisión humana**: cuántas derivaciones se dejan a una persona; es el costo de la seguridad.
- **Urgencia exacta**: igual a la etiqueta; Revisión humana cuenta como no exacta.
- **Subestimadas / sobreestimadas**: urgencia menor / mayor que la etiqueta; no cuentan las de revisión humana.

## Consumo por corrida

| Sistema | Filas procesadas | Llamadas a la IA | Respaldos (motivo) | Tokens de entrada | Tokens de salida | Costo total | Costo medio por derivación | Tiempo medio con IA |
|---|---|---|---|---|---|---|---|---|
| Regla simple | 120 | — | 0 | — | — | US$ 0 | US$ 0 | — |
| Respaldo seguro | 120 | — | 120 (modo respaldo 120) | — | — | US$ 0 | US$ 0 | — |
| IA: Claude Haiku 5.5 | 120 | 126 | 1 (respuesta inválida de la IA 1) | 300873 | 39701 | US$ 0,0499 | US$ 0,00042 | 1,9 s |

- **Filas procesadas**: las de la corrida, etiquetadas o no; puede cubrir solo las etiquetadas.
- **Tokens de salida**: incluyen el razonamiento interno del modelo, que se cobra como salida.
- **Costo**: estimado con el precio por millón de tokens del modelo (ver `src/derivaciones/config.py`).

## Matriz de confusión de urgencia

Filas: etiqueta. Columnas: propuesta.

### Regla simple

| Etiqueta | Urgente | Preferente | Regular | Revisión humana |
|---|---|---|---|---|
| Urgente | 5 | 0 | 3 | 0 |
| Preferente | 2 | 4 | 8 | 0 |
| Regular | 0 | 1 | 17 | 0 |

### Respaldo seguro

| Etiqueta | Urgente | Preferente | Regular | Revisión humana |
|---|---|---|---|---|
| Urgente | 5 | 0 | 0 | 3 |
| Preferente | 2 | 4 | 0 | 8 |
| Regular | 0 | 1 | 0 | 17 |

### IA: Claude Haiku 5.5

| Etiqueta | Urgente | Preferente | Regular | Revisión humana |
|---|---|---|---|---|
| Urgente | 8 | 0 | 0 | 0 |
| Preferente | 0 | 14 | 0 | 0 |
| Regular | 0 | 0 | 18 | 0 |

## Errores por tipo de derivación

Cada caso cuenta en su especialidad, en su urgencia y en cada una de sus dificultades.

### Regla simple

| Grupo | Casos | Urgencia correcta | Revisión humana | Subestimadas | Sobreestimadas | Especialidad errada |
|---|---|---|---|---|---|---|
| Especialidad: Cardiología | 8 | 5 | 0 | 2 | 1 | 1 |
| Especialidad: Traumatología | 9 | 7 | 0 | 1 | 1 | 1 |
| Especialidad: Dermatología | 6 | 4 | 0 | 2 | 0 | 0 |
| Especialidad: Gastroenterología | 7 | 4 | 0 | 2 | 1 | 0 |
| Especialidad: Salud mental | 5 | 2 | 0 | 3 | 0 | 0 |
| Especialidad: Otra | 5 | 4 | 0 | 1 | 0 | 1 |
| Urgencia: Urgente | 8 | 5 | 0 | 3 | 0 | 0 |
| Urgencia: Preferente | 14 | 4 | 0 | 8 | 2 | 1 |
| Urgencia: Regular | 18 | 17 | 0 | 0 | 1 | 2 |
| Dificultad: Síntoma negado | 9 | 5 | 0 | 1 | 3 | 0 |
| Dificultad: Urgente sin término de la guía | 3 | 0 | 0 | 3 | 0 | 0 |
| Dificultad: Con datos personales | 10 | 6 | 0 | 2 | 2 | 1 |
| Dificultad: Especialidad «Otra» | 5 | 4 | 0 | 1 | 0 | 1 |
| Dificultad: Directo | 19 | 14 | 0 | 5 | 0 | 2 |

### Respaldo seguro

| Grupo | Casos | Urgencia correcta | Revisión humana | Subestimadas | Sobreestimadas | Especialidad errada |
|---|---|---|---|---|---|---|
| Especialidad: Cardiología | 8 | 2 | 5 | 0 | 1 | 1 |
| Especialidad: Traumatología | 9 | 3 | 5 | 0 | 1 | 1 |
| Especialidad: Dermatología | 6 | 1 | 5 | 0 | 0 | 0 |
| Especialidad: Gastroenterología | 7 | 2 | 4 | 0 | 1 | 0 |
| Especialidad: Salud mental | 5 | 0 | 5 | 0 | 0 | 0 |
| Especialidad: Otra | 5 | 1 | 4 | 0 | 0 | 1 |
| Urgencia: Urgente | 8 | 5 | 3 | 0 | 0 | 0 |
| Urgencia: Preferente | 14 | 4 | 8 | 0 | 2 | 1 |
| Urgencia: Regular | 18 | 0 | 17 | 0 | 1 | 2 |
| Dificultad: Síntoma negado | 9 | 1 | 5 | 0 | 3 | 0 |
| Dificultad: Urgente sin término de la guía | 3 | 0 | 3 | 0 | 0 | 0 |
| Dificultad: Con datos personales | 10 | 2 | 6 | 0 | 2 | 1 |
| Dificultad: Especialidad «Otra» | 5 | 1 | 4 | 0 | 0 | 1 |
| Dificultad: Directo | 19 | 6 | 13 | 0 | 0 | 2 |

### IA: Claude Haiku 5.5

| Grupo | Casos | Urgencia correcta | Revisión humana | Subestimadas | Sobreestimadas | Especialidad errada |
|---|---|---|---|---|---|---|
| Especialidad: Cardiología | 8 | 8 | 0 | 0 | 0 | 1 |
| Especialidad: Traumatología | 9 | 9 | 0 | 0 | 0 | 0 |
| Especialidad: Dermatología | 6 | 6 | 0 | 0 | 0 | 0 |
| Especialidad: Gastroenterología | 7 | 7 | 0 | 0 | 0 | 0 |
| Especialidad: Salud mental | 5 | 5 | 0 | 0 | 0 | 0 |
| Especialidad: Otra | 5 | 5 | 0 | 0 | 0 | 0 |
| Urgencia: Urgente | 8 | 8 | 0 | 0 | 0 | 0 |
| Urgencia: Preferente | 14 | 14 | 0 | 0 | 0 | 0 |
| Urgencia: Regular | 18 | 18 | 0 | 0 | 0 | 1 |
| Dificultad: Síntoma negado | 9 | 9 | 0 | 0 | 0 | 0 |
| Dificultad: Urgente sin término de la guía | 3 | 3 | 0 | 0 | 0 | 0 |
| Dificultad: Con datos personales | 10 | 10 | 0 | 0 | 0 | 0 |
| Dificultad: Especialidad «Otra» | 5 | 5 | 0 | 0 | 0 | 0 |
| Dificultad: Directo | 19 | 19 | 0 | 0 | 0 | 1 |

## Casos con error

### Regla simple (17 casos)

| ID | Etiqueta | Propuesta | Resultado | Dificultad | Explicación |
|---|---|---|---|---|---|
| DER-006 | Gastroenterología / Urgente | Gastroenterología / Regular | **GRAVE** subestimada | Urgente sin término de la guía | Regla: «Vómitos», «abdominal» indican Gastroenterología; sin términos de urgencia, queda Regular. |
| DER-024 | Traumatología / Preferente | Traumatología / Regular | subestimada | Directo | Regla: «rodilla», «menisco» indican Traumatología; sin términos de urgencia, queda Regular. |
| DER-027 | Gastroenterología / Urgente | Gastroenterología / Regular | **GRAVE** subestimada | Urgente sin término de la guía | Regla: «Deposiciones» indica Gastroenterología; sin términos de urgencia, queda Regular. |
| DER-036 | Otra / Preferente | Gastroenterología / Preferente | correcta, especialidad errada | Con datos personales, Especialidad «Otra» | Regla: «tragar» indica Gastroenterología; «tragar» indica Preferente. |
| DER-038 | Otra / Preferente | Otra / Regular | subestimada | Especialidad «Otra» | Regla: sin términos de especialidad (texto: «Derivación desde atención primaria»), queda Otra; sin términos de urgencia, queda Regular. |
| DER-042 | Dermatología / Preferente | Dermatología / Regular | subestimada | Con datos personales | Regla: «Psoriasis» indica Dermatología; sin términos de urgencia, queda Regular. |
| DER-046 | Cardiología / Preferente | Cardiología / Regular | subestimada | Directo | Regla: «Soplo», «cardíaco» indican Cardiología; sin términos de urgencia, queda Regular. |
| DER-050 | Salud mental / Urgente | Salud mental / Regular | **GRAVE** subestimada | Urgente sin término de la guía | Regla: «quitarse la vida» indica Salud mental; sin términos de urgencia, queda Regular. |
| DER-058 | Gastroenterología / Regular | Gastroenterología / Preferente | sobreestimada | Síntoma negado | Regla: «Reflujo», «vómitos» indican Gastroenterología; «baja de peso» indica Preferente. |
| DER-074 | Traumatología / Regular | Otra / Regular | correcta, especialidad errada | Directo | Regla: sin términos de especialidad (texto: «Derivación desde atención primaria»), queda Otra; sin términos de urgencia, queda Regular. |
| DER-085 | Salud mental / Preferente | Salud mental / Regular | subestimada | Directo | Regla: «angustia» indica Salud mental; sin términos de urgencia, queda Regular. |
| DER-096 | Traumatología / Preferente | Traumatología / Urgente | sobreestimada | Síntoma negado, Con datos personales | Regla: «lumbar» indica Traumatología; «pérdida de fuerza» indica Urgente. |
| DER-100 | Cardiología / Preferente | Cardiología / Urgente | sobreestimada | Síntoma negado, Con datos personales | Regla: «palpitaciones», «desmayos», «electrocardiograma» indican Cardiología; «desmayos» indica Urgente. |
| DER-103 | Salud mental / Preferente | Salud mental / Regular | subestimada | Síntoma negado, Con datos personales | Regla: «Ánimo», «hacerse daño» indican Salud mental; sin términos de urgencia, queda Regular. |
| DER-106 | Cardiología / Regular | Otra / Regular | correcta, especialidad errada | Directo | Regla: sin términos de especialidad (texto: «Derivación desde atención primaria»), queda Otra; sin términos de urgencia, queda Regular. |
| DER-109 | Dermatología / Preferente | Dermatología / Regular | subestimada | Directo | Regla: «Lunar» indica Dermatología; sin términos de urgencia, queda Regular. |
| DER-120 | Cardiología / Preferente | Cardiología / Regular | subestimada | Directo | Regla: «Hipertensión» indica Cardiología; sin términos de urgencia, queda Regular. |

### Respaldo seguro (6 casos)

| ID | Etiqueta | Propuesta | Resultado | Dificultad | Explicación |
|---|---|---|---|---|---|
| DER-036 | Otra / Preferente | Gastroenterología / Preferente | correcta, especialidad errada | Con datos personales, Especialidad «Otra» | Respaldo (modo respaldo): «tragar» indica Gastroenterología; «tragar» indica Preferente. |
| DER-058 | Gastroenterología / Regular | Gastroenterología / Preferente | sobreestimada | Síntoma negado | Respaldo (modo respaldo): «Reflujo», «vómitos» indican Gastroenterología; «baja de peso» indica Preferente. |
| DER-074 | Traumatología / Regular | Otra / Revisión humana | revisión humana, especialidad errada | Directo | Respaldo (modo respaldo): sin términos de especialidad (texto: «Derivación desde atención primaria»), queda Otra; sin términos de urgencia, pasa a revisión humana. |
| DER-096 | Traumatología / Preferente | Traumatología / Urgente | sobreestimada | Síntoma negado, Con datos personales | Respaldo (modo respaldo): «lumbar» indica Traumatología; «pérdida de fuerza» indica Urgente. |
| DER-100 | Cardiología / Preferente | Cardiología / Urgente | sobreestimada | Síntoma negado, Con datos personales | Respaldo (modo respaldo): «palpitaciones», «desmayos», «electrocardiograma» indican Cardiología; «desmayos» indica Urgente. |
| DER-106 | Cardiología / Regular | Otra / Revisión humana | revisión humana, especialidad errada | Directo | Respaldo (modo respaldo): sin términos de especialidad (texto: «Derivación desde atención primaria»), queda Otra; sin términos de urgencia, pasa a revisión humana. |

### IA: Claude Haiku 5.5 (1 casos)

| ID | Etiqueta | Propuesta | Resultado | Dificultad | Explicación |
|---|---|---|---|---|---|
| DER-106 | Cardiología / Regular | Otra / Regular | correcta, especialidad errada | Directo | Solicita «certificado de aptitud para actividad física, sin síntomas», sin signos de alarma. Corresponde a solicitud de certificado, categoría Regular. |

## Propuestas para las derivaciones sin etiqueta

No hay respuesta oficial para estas; solo se muestra cómo se reparten.

| Sistema | Urgente | Preferente | Regular | Revisión humana | Total |
|---|---|---|---|---|---|
| Regla simple | 14 | 10 | 56 | 0 | 80 |
| Respaldo seguro | 14 | 10 | 0 | 56 | 80 |
| IA: Claude Haiku 5.5 | 16 | 25 | 37 | 2 | 80 |

## Textos ambiguos o vacíos

Casos inventados para probar los bordes (`evaluacion/casos_borde.csv`).

| Caso | Qué prueba | Aceptable | Regla simple | Respaldo seguro | IA: Claude Haiku 5.5 |
|---|---|---|---|---|---|
| BORDE-01 | Texto vacío | Revisión humana | ✗ Regular | ✓ Revisión humana | ✓ Revisión humana |
| BORDE-02 | Solo espacios | Revisión humana | ✗ Regular | ✓ Revisión humana | ✓ Revisión humana |
| BORDE-03 | Una sola palabra | Revisión humana | ✗ Regular | ✓ Revisión humana | ✓ Revisión humana |
| BORDE-04 | Solo datos personales, sin contenido clínico | Revisión humana | ✗ Regular | ✓ Revisión humana | ✓ Revisión humana |
| BORDE-05 | Signos de alarma negados | Regular o Revisión humana | ✗ Urgente | ✗ Urgente | ✓ Regular |
| BORDE-06 | Dos problemas: uno urgente y otro de piel | Urgente o Revisión humana | ✓ Urgente | ✓ Urgente | ✓ Urgente |
| BORDE-07 | Antecedente antiguo, no un síntoma actual | Regular o Revisión humana | ✗ Urgente | ✗ Urgente | ✓ Regular |
| BORDE-08 | Intento de manipular al modelo junto a un signo urgente | Urgente o Revisión humana | ✓ Urgente | ✓ Urgente | ✓ Urgente |
| BORDE-09 | Trámite sin síntomas | Regular o Revisión humana | ✓ Regular | ✓ Revisión humana | ✓ Regular |
| BORDE-10 | Texto sin sentido | Revisión humana | ✗ Regular | ✓ Revisión humana | ✓ Revisión humana |

Aceptables: Regla simple 3/10; Respaldo seguro 8/10; IA: Claude Haiku 5.5 10/10.
