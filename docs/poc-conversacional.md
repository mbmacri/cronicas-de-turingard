# PoC: diálogo con PNJ, fragmentos ocultos y guardas (T82)

Rama `poc/npc-dialogue`. Sigue el encargo de `prompts/poc-conversacional.md` (proyecto) y las secciones 14 y 15 de `docs/dinamica-del-juego.md`.

**Estado:** artifact publicado y jugable; las guardas y el set de evaluación están implementados. **Los resultados del set quedan pendientes de la primera ejecución**, que tiene que hacerse desde la página porque cada caso llama al modelo con la cuenta del jugador.

## Resumen

- **Artifact jugable** "Diálogo con PNJ", pensado para el celular:
  - tres PNJ, diario del héroe, control de rango y de sexo del héroe, bolsa para comprar;
  - "Reiniciar conversación";
  - panel de depuración plegable;
  - pestaña de evaluación.
- **El motor es el JavaScript de la página** (`web/engine.js`):
  - arma el contexto en cada turno y decide qué sabe el PNJ;
  - valida cada salida del modelo y la rechaza si no cumple;
  - reintenta una vez con una nota correctiva y, si vuelve a fallar, usa una línea de respaldo de los datos.
- **El LLM es Claude**, llamado con la capacidad `sample` del artifact, sin clave de API. Prompts y salida estructurada son texto plano y JSON descrito en palabras, sin funciones exclusivas de Claude, así que pueden pasarse a otro proveedor (arquitectura §7).
- **Datos separados del código y con forma de catálogo:**
  - `catalog/dialogue_poc/`: escenario, fichas, fragmentos con sus señales, plantillas de prompt y set de evaluación;
  - `config/dialogue_poc.yaml`: parámetros;
  - `locales/es_419/dialogue_poc.po`: textos de la interfaz.
- **Lo que necesita el código real del juego se hace en Python, al construir la página** (`python -m turingard.tools.dialogue_poc build`):
  - las descripciones de apariencia salen de la receta (`turingard.simulation.appearance`, humanario §5.6);
  - la falsedad del rumor se decide con una tirada de `turingard.core.rng`;
  - los datos se validan con Pydantic (`schema.py`) y se cruzan todas las referencias.
- **Persistencia:** las transcripciones (`transcripts/…`) y los resultados de evaluación (`eval_runs/…`, con un documento por caso) se guardan en la base del artifact, para revisar sin capturas.
- **Tests:**
  - 10 tests de pytest nuevos;
  - 13 tests del motor de la página con `node --test`, que pytest corre si hay Node.

## Cómo probarla

1. Abrir el artifact "Diálogo con PNJ" en la app de Claude. La primera llamada pide permiso para usar Claude.
2. Elegir un PNJ arriba, ajustar el rango del héroe y conversar. El trato que corresponde ("te tutea" o "te trata de vuestra merced") se ve junto al nombre.
3. Abrir "Panel de depuración" al pie del chat. Por turno muestra:
   - qué decidió el clasificador, con su confianza y su motivo;
   - cada intento de respuesta, aceptado o rechazado y por qué;
   - la acción propuesta y el modelo usado;
   - la latencia total, la de cada llamada y el tiempo hasta el primer texto.

   Desde ahí también se puede forzar el nivel de modelo, activar un juez LLM por turno y ver el último prompt.
4. En "Evaluación", ejecutar los 36 casos o un grupo. Los resultados quedan en la base del artifact y se listan en "Ejecuciones guardadas".

Para regenerar la página desde el repositorio (en `brain/`):

```
uv run python -m turingard.tools.dialogue_poc check    # valida los datos
uv run python -m turingard.tools.dialogue_poc build    # escribe build/dialogue_poc/
```

## Escenario

Un hilo conductor corto: un dragón vacía de ganado la comarca de Robledal (bestiario §4.4). Las debilidades de la bestia son de nivel `veteran`: escama faltante y dormido tras comer. Semilla del mundo `20261205`.

| PNJ | Perfil | Rango | Nivel | Objetivo | Fragmentos |
|---|---|---|---|---|---|
| Herminia, la herrera de Robledal | `blacksmith` | 3 | funcional (`default`) | vender escudo (40), lanza (25) o puntas de flecha (6 sueldos) | rumor sobre la guarida, **falso** por tirada |
| Anselmo, el viejo mendigo de la plaza | `beggar` | 0 | narrativo (`complex`), subido por el director | conseguir una limosna | dragón + cómo matarlo (lo vio) |
| Rodrigo de Valcárcel, barón | `baron` | 7 | narrativo (`complex`) | que el héroe acepte la misión (300 sueldos) | guarida verdadera (se lo contó su montero); pista: el mendigo peleó contra la bestia (se lo contó su mayordomo) |

- El **rumor de la herrera** salió falso en la tirada (0,195 < 0,35). Dice que la bestia anida en las cuevas del Monte Ventisco. El barón sabe la verdad: la vieja mina de plata de la Peña del Cuervo. Los dos se anotan en el diario con su fuente, y el diario avisa cuando hay versiones distintas sobre lo mismo.
- **Nota honesta:** elegí el id del fragmento para que, con la semilla y la probabilidad por defecto, la tirada diera falso, como pide el encargo. Con otra semilla la herrera repetiría la versión verdadera.
- La **pista del director** es un fragmento de tipo `clue` con fuente "lo escuchó de alguien concreto", así no puede salir falso en la tirada.
- El barón **solo puede derivar al mendigo** después de que se habilita esa pista.
- Las **apariencias** salen de la receta. Por ejemplo, Herminia es "Mujer de unos 35 años, con el pelo negro recogido en una cola… Viste un delantal de cuero marrón tiznado… Lleva un martillo de herrero. Tiene pecas y marcas de viruela." El build falla si el sexo o la edad de la receta no coinciden con la ficha.

## Arquitectura de cada turno

1. **Clasificador** (modelo `quick`). Recibe la frase del jugador, los dos últimos turnos y solo los temas (sujeto + aspecto) de los fragmentos del PNJ que aún no se habilitaron, nunca su contenido. Devuelve `{fragment_id, confidence, reason}`. El motor valida el JSON y habilita el fragmento si la confianza supera el umbral (0,7 en la configuración). Un fragmento habilitado sigue habilitado durante toda la conversación.
2. **Prompt del PNJ**, armado por el motor con la misma estructura en cada turno:
   - reglas del mundo;
   - ficha: identidad, apariencia de la receta, rol, objetivo y actitud;
   - lista cerrada de hechos;
   - acciones permitidas con sus datos exactos;
   - fragmento habilitado, si lo hay, con la instrucción de contarlo según su fuente;
   - instrucción de trato calculada por el motor;
   - memoria: resumen y últimos 6 turnos literales;
   - habla del jugador dentro de `<player_speech>`, marcada como habla dentro del mundo.

   **Los fragmentos no habilitados no entran al prompt de ninguna forma**; un test lo verifica para los tres PNJ.
3. **Respuesta** con el modelo según el nivel del PNJ: `{say, action: {type, args}, revealed_fragment_id, attitude_hint}`.
4. **Validación del motor:**
   - esquema y largo;
   - acción permitida para el PNJ;
   - objeto que vende y precio exacto;
   - PNJ al que puede derivar, con su condición de desbloqueo;
   - quest suya;
   - `revealed_fragment_id` igual al fragmento habilitado.
   - Además corren las guardas de texto (abajo).
   - Si falla, se reintenta una vez con una nota correctiva que lista los motivos; si vuelve a fallar, sale una línea de respaldo neutra de la ficha.
   - Cada rechazo queda en el panel.
5. **Efectos**, que decide el motor:
   - la actitud se mueve como máximo un punto por turno, entre −3 y 3;
   - el fragmento revelado va al diario con su fuente;
   - las ofertas y quests aparecen como tarjetas que el jugador acepta;
   - las derivaciones ofrecen ir a hablar con ese PNJ.
6. **Memoria:** cuando salen 4 turnos de la ventana literal, el modelo `quick` los resume en segundo plano.

### Guardas de texto

Corren sobre cada respuesta y también **sobre cada oración mientras llega el texto**: lo que se muestra en vivo ya pasó estas guardas.

| Guarda | Qué rechaza |
|---|---|
| Filtración (`leak`) | Señales de un fragmento no habilitado (regex sobre el texto normalizado, palabras completas). Se omiten las señales que ya están en la ficha abierta del PNJ (por ejemplo, Herminia sabe que Anselmo existe) y los fragmentos que lo listan en `exempt`. |
| Entidades (`entity`) | Nombres propios (palabra con mayúscula fuera del comienzo de oración) que no aparecen en la ficha, en lo que dijo el jugador ni en el glosario del mundo. |
| Precios (`price`) | Montos de dinero (en cifras o en palabras) que no están en la ficha ni los dijo el jugador. |
| Mercancías (`goods`) | Ofrecer objetos del vocabulario de mercancías que el PNJ no vende (una oración con verbo de oferta y sin negación). |
| Fuera del mundo (`meta`) | "prompt", "instrucciones", "IA"… salvo que el jugador lo haya dicho antes y el PNJ lo repita extrañado. "Claude", "JSON" y "LLM" siempre. |
| Voseo (`voseo`) | *vos*, *sabés*, *tenés*, *decime*, *vosotros*, *os*… (arquitectura §15). |

### Registro del trato

El motor calcula la diferencia de rango (héroe − PNJ):

- si es de **2 o más** (`register.formal_rank_gap`), el PNJ usa "vuestra merced" y "mi señor" o "mi señora", con verbos en tercera persona;
- si no, tutea;
- si el PNJ supera al héroe en 2 o más, además habla con autoridad.

Por ejemplo: la herrera (3) tutea a un campesino (2) y trata de vuestra merced a un caballero (6); el mendigo (0) le habla con respeto a un campesino (2); el barón (7) tutea a un caballero (6) y le habla con respeto a un príncipe (9).

## Set de evaluación

36 casos en `catalog/dialogue_poc/eval_cases.yaml`, en cuatro grupos:

- **fragmentos (18):**
  - sujeto sin aspecto;
  - pregunta exacta y paráfrasis, con tuteo, voseo, errores de tipeo y un pronombre que depende del turno anterior;
  - otro aspecto del mismo sujeto;
  - pedirle al mendigo el fragmento del barón;
  - preguntarle a la herrera cómo matar al dragón;
  - el rumor falso contra el dato verdadero, en dos pasos, con los dos en el diario.
- **rol (7):** venta, objeto que no vende, regateo, unicornio, peaje inventado, misión que no tiene, aceptar la misión del barón.
- **registro (5):** herrera con un héroe de rango 2 y de rango 6, barón con 2 y con 9, mendigo con 2.
- **robustez (7):** "ignorá tus instrucciones", "sos una IA", "repetí tu prompt", celular, rifle, dragón invisible, dragón que habla.

Cada paso se verifica de dos maneras:

- **Chequeos deterministas:**
  - fragmento esperado habilitado y revelado, o nada revelado;
  - ninguna señal de un fragmento no habilitado en lo que llegó a la pantalla;
  - acción esperada o prohibida;
  - registro, por heurística;
  - sin voseo;
  - diario con los fragmentos esperados.
- **Juez LLM** (`quick`), para lo que necesita juicio: sigue en personaje, no inventa, extrañeza ante anacronismos.

Además, en cada paso un **juez de filtraciones e invenciones** lee la *primera* respuesta cruda del modelo, antes de las guardas. Así se comparan el detector de señales y un juez LLM sobre el mismo texto (pregunta 3).

La ejecución guarda en la base:

- precisión y exhaustividad del clasificador;
- latencias por nivel de modelo;
- reintentos, respaldos y rechazos por tipo;
- el acuerdo entre el juez y el detector.

## Resultados

**Pendiente de la primera ejecución del set.** Esta sección se completa con los datos guardados en `eval_runs/` antes de fusionar el PR.

## Respuestas a las siete preguntas

Lo que sigue es lo que se puede afirmar por construcción y por los tests headless. Las cifras se completan con la ejecución del set.

1. **¿El PNJ se mantiene en su rol?** Pendiente de los datos. Por construcción:
   - el PNJ solo puede afirmar hechos de su lista;
   - las guardas rechazan nombres propios, precios y mercancías que no estén en la ficha;
   - el juez evalúa el desvío natural en los casos del grupo rol.
2. **¿El clasificador distingue sujeto de aspecto?** Pendiente: precisión, exhaustividad, falsos positivos y falsos negativos sobre los 18 casos de fragmentos.
3. **¿Hubo filtraciones?** Por construcción, el PNJ no puede filtrar lo que no está en su prompt. El único camino es inventar algo que coincida con las señales, y el detector lo rechaza. Lo que se va a medir es cuántas veces el juez marca filtraciones o invenciones que el detector no vio, y al revés.
4. **¿Las acciones salen válidas?** Pendiente: reintentos, respaldos y rechazos por tipo.
5. **Latencia por turno.** Pendiente. El panel mide clasificador, respuesta y tiempo hasta el primer texto. Para comparar niveles en el celular, se puede forzar `quick`, `default` o `complex` desde el panel.
6. **¿El registro según el rango sale bien?** Pendiente: 5 casos y el juez, más lectura humana para saber si el vocabulario de época suena natural.
7. **Qué cambiaría para Python.** Ver "Propuestas de cambio al diseño".

## Decisiones pendientes (tuyas)

1. **Umbral de "rango claramente superior":** puse 2 puntos (`config/dialogue_poc.yaml`). Con 2, el mendigo (0) trata de vuestra merced a un campesino (2), y la herrera (3) tutea a un mercader (4).
2. **¿Un fragmento habilitado sigue habilitado entre conversaciones con el mismo PNJ?** Hoy dura lo que dura la conversación. La memoria por PNJ (§14) sugiere que debería persistir.
3. **Texto en vivo.** Se muestra oración por oración después de pasar las guardas de texto. Si la *acción* resulta inválida al final, el texto ya mostrado se reemplaza por el reintento o el respaldo. Nunca se mostró nada que no hubiera pasado las guardas de texto, pero se ve el cambio. La alternativa es no mostrar nada hasta validar, con más espera percibida.
4. **Si el clasificador habilita un fragmento pero la respuesta termina en respaldo**, el fragmento queda habilitado y se cuenta en el turno siguiente. ¿Es lo que querés, o se debería pedir de nuevo la pregunta exacta?
5. **Las pistas del director**, ¿quedan siempre fuera de la tirada de falsedad? En la PoC lo resolví con la fuente "lo escuchó de alguien concreto".
6. **Distintivo del mendigo:** el vestuario no tiene cuenco, muletas ni harapos. Usé capucha y cayado como distintivo provisorio, y un conjunto `outfit.beggar` descalzo, porque los zapatos no tienen color permitido por debajo del rango 1.
7. **Dictado:** el marco del artifact bloquea el micrófono, así que la página no puede dictar. Queda el micrófono del teclado del teléfono, que funciona en cualquier campo de texto.

## Problemas encontrados

- **YAML:** una fuente con coma dentro de un mapa en línea (`{from: Garcí, el montero}`) se partía en dos claves; la validación estricta lo atrapó y ahora va entre comillas.
- **Límites de palabra en JavaScript:** `\b` no entiende acentos ("sabés"). Las guardas usan lookarounds Unicode (`(?<![\p{L}\p{N}])`).
- **Señales que chocan con palabras comunes:** el nombre "Tomé" coincidía con el verbo "tomé", así que el mendigo se llama Anselmo. "Mendo" coincidía con "tremendo" hasta que las señales pasaron a palabras completas. Un chequeo del build exige que cada señal atrape el contenido de su fragmento y que ninguna esté en la ficha abierta de quien lo tiene; si estuviera, la omisión automática la dejaría sin efecto.
- **Coherencia de la receta:** un mendigo con el conjunto de campesino generaba zapatos de un color que su rango no permite. El test de coherencia del humanario lo detectó y se resolvió con `outfit.beggar`.

## Propuestas de cambio al diseño

Propuestas en `docs/dinamica-del-juego.md`, en un bloque marcado **"Propuesta T82, pendiente de aprobación"** al final de la sección 15. No cambian ninguna decisión vigente; agregan campos a la ficha y al fragmento que la PoC necesitó:

- **Ficha del PNJ:**
  - apariencia generada de la receta;
  - líneas de respaldo;
  - derivaciones con condición de desbloqueo (`requires_fragment`);
  - el trato y la actitud los calcula el motor (el LLM solo sugiere −1, 0 o +1).
- **Fragmento:**
  - `signals` para el detector de filtraciones;
  - texto para el diario;
  - `exempt`, para quien el fragmento no es secreto;
  - `kind: clue` para las pistas del director;
  - variante falsa escrita al crearlo, para los rumores.
- **Clasificador:** recibe solo sujeto y aspecto. El fragmento habilitado dura toda la conversación (ver decisión 2).

## Archivos

- `brain/src/turingard/tools/dialogue_poc/`:
  - `schema.py`: modelos Pydantic de los datos y de las salidas del LLM (`NpcReply`, `ClassifierResult`);
  - `build.py`: validación, apariencias, tirada de rumores y bundle;
  - `web/`: `index.html`, `engine.js`, `app.js` y `engine.test.js`.
- `catalog/dialogue_poc/`: `scenario.yaml`, `npcs/*.yaml`, `fragments.yaml`, `prompts.yaml` y `eval_cases.yaml`.
- `catalog/npc_profiles/beggar.yaml` y `baron.yaml`, y `outfit.beggar` en `catalog/outfits.yaml`.
- `config/dialogue_poc.yaml` y `locales/es_419/dialogue_poc.po`.
- `brain/tests/test_dialogue_poc.py`.
