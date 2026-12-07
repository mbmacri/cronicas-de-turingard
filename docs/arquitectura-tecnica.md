# Arquitectura técnica — decisiones

Documento de referencia con las decisiones técnicas de **Crónicas de Turingard**. Complementa `docs/dinamica-del-juego.md`. Estado: **en definición** (sesión iniciada el 5 de diciembre de 2026).

## Contexto del desarrollo

- Desarrollador único, apoyado 100 % en agentes de IA.
- Desarrollo en macOS, y **buena parte del trabajo desde el celular** (diseño, revisión de assets, conversación con agentes).
- Preferencia por Python y por herramientas que los agentes de IA puedan leer y editar como texto.
- **Proyecto de código abierto** con **licencia MIT**, en un repositorio público (`github.com/mbmacri/cronicas-de-turingard`).

## Decisiones tomadas

### 1. Plataforma: standalone de escritorio (no web)

- El juego es una aplicación de escritorio para **Windows y macOS** (Linux es posible sin costo extra).
- Se descarta la versión web: los límites de memoria del navegador, la descarga de recursos por red y la falta de exportación web en los motores fuertes no compensan.
- Reemplaza el punto "Motor 3D web para gráficos realistas" de la lista de pendientes del documento de dinámica.

### 2. Gráficos: estilizados durante el desarrollo, realistas como objetivo final (decidido el 5 de diciembre de 2026)

- **Desarrollo en estilo estilizado** (low-poly), en tercera persona y con temática medieval. Mientras se construye y se prueba el juego se prioriza **jugabilidad, portabilidad y facilidad de programación**.
- **Objetivo final: realista.** Cuando el juego funcione y la jugabilidad esté probada, los modelos se refinan hacia el realismo sin tocar la lógica (ver sección 17). El realismo no es una mejora opcional: es el destino del arte del juego.
- **Las PoC de assets cubren las dos versiones** (`hero` estilizado, `hero_real` y `hero_hd` realistas) para conocer desde el principio los límites del enfoque.
- **Consecuencia para el contenido:** todo personaje o criatura que entre al juego tiene que tener un camino viable hacia su versión realista. Para las criaturas, eso significa que exista un modelo externo realista aceptable (ver `docs/bestiario.md`, sección 1).
- Ventajas del estilizado durante el desarrollo: modelos que se generan y se iteran rápido por código, requisitos de hardware más bajos (deja GPU y memoria libres para modelos locales) y envejecimiento o cicatrices resueltos con accesorios y variantes de modelo.

### 3. Motor: Godot 4 (GDScript) + "cerebro" en Python — **confirmado**

- **Godot 4** (licencia MIT, gratuito y sin regalías), editor nativo en macOS, exporta a Windows, macOS y Linux.
- Escenas y scripts en archivos de texto: aptos para trabajar con agentes de IA.
- Python no se usa dentro del motor: las extensiones de Python para Godot son experimentales.
- Se evaluó un motor 100 % Python (Panda3D, Ursina) y se descartó: habría que construir animación, física, navegación, interfaz y audio, que Godot ya resuelve.
- **Comunicación:** WebSocket en localhost entre Godot y el cerebro (ver sección 12).

### 4. Principio rector: simulación en Python, presentación en Godot

- **Python es la única fuente de verdad** del mundo y del estado del juego. Godot no decide reglas: muestra, recibe la entrada del jugador y resuelve lo que ocurre en tiempo real.
- **Python (simulación):**
  - Generación procedural completa: alturas, biomas, ríos, estructuras, hechos del mundo, anclas narrativas.
  - Estado persistente: héroe (edad, heridas, atributos, experiencia), inventario, reputación, compañeros, NPC, quests, fragmentos, diario.
  - Reglas: envejecimiento, heridas por derrota, curación, lealtad, actitud de los NPC, saltos de tiempo y eras.
  - Toda la IA narrativa: proveedores de LLM, canon, crónica, memoria de NPC, director, clasificador de fragmentos.
  - Parámetros, presets y tiradas con semilla.
- **Godot (presentación y tiempo real):**
  - Construye geometría, vegetación y estructuras a partir de los datos de cada chunk que envía Python.
  - Héroe en tercera persona, cámara, animación, física, combate momento a momento, comportamiento de criaturas, audio, interfaz.
  - Informa **eventos** al cerebro (combate ganado o perdido, daño recibido, objeto recogido, entrada a un lugar, frase dicha a un NPC) y aplica los **comandos** que recibe (cargar chunk, mostrar diálogo, cambiar equipo, actualizar modelo del héroe).
- **Generación de chunks:** Python calcula los datos (mapa de alturas, biomas, ríos, ubicaciones) con numpy y pre-genera en segundo plano los chunks cercanos. Godot solo los convierte en mallas. El ruido procedural no se programa dos veces y los hechos del mundo siempre coinciden con el terreno.
- **Detalle puramente visual** (posición exacta de cada árbol o piedra) puede generarlo Godot a partir de una sub-semilla que envía Python, siempre que no afecte reglas del juego.

### 5. Modo headless como herramienta central de desarrollo

- El cerebro funciona completo **sin Godot**: la generación y prácticamente toda la dinámica del juego se pueden ejecutar y testear sin render.
- El protocolo de mensajes es la API del juego. Cualquier cliente puede reemplazar a Godot:
  - **Cliente de texto (CLI)** para jugar y depurar sin gráficos.
  - **Jugador simulado** (bot con reglas o agente LLM) que recorre el mundo, conversa con NPC y avanza eras para detectar errores y problemas de ritmo.
- **Tipos de test:**
  - **Determinismo:** misma semilla y misma versión de configuración producen el mismo mundo (hash por chunk).
  - **Propiedades:** las anclas caen en su franja de distancia, los rumores falsos respetan la probabilidad configurada, los quests solo apuntan a objetivos reales.
  - **Snapshots:** salida de referencia para regiones de muestra, para detectar cambios no intencionales.
  - **Simulación larga:** varias eras completas con un proveedor de LLM simulado o con respuestas grabadas, para validar la cadena de eras sin costo ni azar del LLM.
- Godot también puede ejecutarse en modo headless para testear su propia lógica (por ejemplo, con GUT).
- Esto acelera el desarrollo con agentes: pueden ejecutar, verificar y corregir sin intervención humana ni pantalla.

### 6. Sin servidor propio: cada jugador usa su propia clave de API

- El jugador configura la clave de su proveedor de LLM. Sin clave (y sin modelo local) el juego no funciona.
- El cerebro llama directamente a la API del proveedor desde la máquina del jugador.
- La clave se guarda en el llavero del sistema operativo (Keychain en macOS, Credential Manager en Windows) mediante la librería `keyring`, nunca en texto plano.

### 7. Capa de proveedores de LLM

- Interfaz propia de **proveedor** con adaptadores intercambiables:
  - Anthropic.
  - OpenAI.
  - Genérico compatible con la API de OpenAI (cubre modelos locales como Ollama, LM Studio o llama.cpp, y otros servicios).
  - Simulado (para tests): respuestas fijas o grabadas.
- Extensible: agregar un proveedor es escribir un adaptador nuevo.
- **Modelo por tarea**, definido en la configuración: NPC narrativos y director con modelos grandes; NPC de fondo, clasificador de fragmentos y resúmenes con modelos chicos.
- **Modelos locales opcionales:** si la máquina lo permite y hay un servidor local disponible, las tareas livianas lo usan; si no, van al modelo chico del proveedor configurado.
- **Salida estructurada:** cada respuesta del LLM se valida con esquemas (Pydantic) antes de llegar al motor. El adaptador unifica las diferencias entre las APIs.
- **Clasificadores externos: Jev descartado (6 de diciembre de 2026).** Se evaluó Jev (TypeSafe), un modelo clasificador no generativo, para el clasificador de fragmentos y otras decisiones cerradas. Se descarta: es propietario y está en acceso anticipado, no tiene versión local (obligaría al jugador a conseguir una segunda clave, en contra de la sección 6) y su soporte de español no está documentado. El clasificador de fragmentos sigue con el modelo chico del proveedor configurado.

### 8. Determinismo

- Todo el azar del juego sale de generadores con semilla explícita, derivada de la semilla del mundo y de un identificador estable (por ejemplo, coordenadas del chunk y capa).
- No se usa el `hash()` nativo de Python (cambia entre ejecuciones): se usa un hash estable.
- Cada partida guarda la semilla, la versión del generador y la versión de configuración.
- El LLM no es determinista: sus resultados se guardan en el canon una vez generados y no se regeneran.

### 9. Guardado ironman local

- El guardado es local y automático. Sin servidor no se puede impedir que el jugador copie el archivo; para un juego de un solo jugador se acepta.

### 10. Distribución

- **Por ahora no se distribuyen binarios.** El proyecto es de código abierto y se ejecuta desde el código fuente.
- A futuro, si se distribuyen binarios: el cerebro en Python se empaquetaría junto al juego (PyInstaller o Nuitka), los builds de Windows se generarían en CI (no se pueden empaquetar desde macOS) y en macOS convendría firmar y notarizar la app.

### 11. Combate: tiempo real en Godot, consecuencias en Python

- **Godot** resuelve la pelea momento a momento (movimiento, golpes, esquives, comportamiento de la criatura) y al terminar informa el resultado al cerebro: ganó, perdió o huyó, daño recibido, partes del cuerpo afectadas, criatura y equipo usado.
- **Python** decide las consecuencias: nivel y tipo de herida, botín, cambios de reputación, experiencia y conocimiento de criaturas, y qué narra la IA después de una derrota.
- **Combate abstracto en modo headless:** sin Godot, Python resuelve el combate con una tirada basada en atributos, edad, heridas, equipo y criatura. Permite que el jugador simulado avance eras completas sin render.
- La misma fórmula abstracta sirve como referencia para balancear el combate real.
- **Validación pendiente:** se hará una prueba de concepto (PoC) para confirmar el enfoque.

### 12. Protocolo de mensajes

- **Transporte:** WebSocket en localhost. Mensajes de control en JSON; datos pesados de chunk (alturas, biomas) en frames binarios.
- **Sobre común:** `type`, `id`, `version`, `data`. El `id` empareja pedidos con respuestas.
- **Esquemas únicos:** se definen en Python con Pydantic y se exportan a JSON Schema. A partir de ellos se generan las clases de GDScript y el cliente de texto.
- **Clases de mensaje:**
  - **Evento** (cliente → cerebro): algo que ya ocurrió (por ejemplo, `combat.result`, `item.picked_up`, `place.entered`).
  - **Solicitud** (cliente → cerebro): pedido que espera respuesta (`chunk.request`, `dialogue.start`, `dialogue.say`).
  - **Comando** (cerebro → cliente): cambio a aplicar (`hero.update`, `journal.add`, `era.time_skip`).
  - **Flujo** (cerebro → cliente): texto del NPC enviado por partes mientras el LLM lo genera.
- **Reglas:**
  - Todo es asíncrono: Godot nunca se bloquea esperando al LLM (el NPC muestra una animación de "pensar").
  - La posición del héroe se envía al cambiar de chunk o cada pocos segundos, para pre-generación y eventos.
  - Protocolo versionado desde el inicio: cliente y cerebro detectan incompatibilidades.
- **Datos de un chunk:** grilla de alturas con bordes compartidos, grilla de biomas, ríos y caminos como líneas, lista de ubicaciones (tipo, id, posición, rotación) y sub-semilla de vegetación.
- **Tamaño de chunk:** **64 × 64 metros**. Los chunks lejanos se envían en baja resolución para mostrar el horizonte.

### 13. Generación del mundo: buenas prácticas de Minecraft adaptadas

Minecraft es la referencia principal para la generación. Se adoptan sus prácticas probadas y se corrigen sus limitaciones conocidas. Diferencia de base: el terreno es un **mapa de alturas** (no vóxeles) y **no es editable** por el jugador.

#### 13.1 Jerarquía espacial

- **Mundo → región → chunk.**
  - **Chunk:** 64 × 64 m. Unidad de carga y de detalle (relieve fino, superficie, decoración).
  - **Región:** bloque de 16 × 16 chunks (aproximadamente 1 × 1 km). Unidad de las decisiones de gran escala que cruzan chunks: ríos, caminos, asentamientos.
- Las regiones se calculan bajo demanda y se cachean, igual que los chunks.

#### 13.2 Clima por múltiples ruidos (como Minecraft 1.18 en adelante)

- El terreno y los biomas salen de varios **parámetros climáticos** independientes, cada uno con su propio ruido de baja frecuencia:
  - **Continentalidad:** océano, costa, tierra adentro.
  - **Erosión:** terreno plano o accidentado.
  - **Picos y valles:** crestas montañosas y fondos de valle.
  - **Temperatura** y **humedad.**
  - **Rareza:** selecciona variantes poco comunes de un bioma.
- **Altura:** se obtiene combinando continentalidad, erosión y picos y valles mediante **curvas (splines) configurables**, más ruido de detalle.
- **Bioma:** cada bioma del catálogo declara su rango de parámetros; en cada punto se elige el bioma más cercano en ese espacio de parámetros. Agregar un bioma es editar el catálogo, no el código.
- Los biomas se muestrean a resolución gruesa (por ejemplo, cada 4 m) y se suavizan las transiciones.

#### 13.3 Generación por etapas

- Como los "estados de chunk" de Minecraft, cada chunk avanza por etapas ordenadas:
  1. Clima.
  2. Relieve (alturas).
  3. Hidrografía (ríos y lagos, desde la región).
  4. Superficie (material del suelo según bioma, altura y pendiente).
  5. Estructuras (asentamientos, ruinas, castillos, minas).
  6. Caminos (desde la región).
  7. Decoración (vegetación, rocas, sub-semillas visuales).
  8. Hechos del mundo (atributos simples: tamaño, recursos, escasez, vecinos).
  9. Narrativa (LLM, asíncrona, en segundo plano).
- Una etapa puede necesitar que los chunks vecinos hayan completado etapas anteriores. Las dependencias se declaran explícitamente.
- Lección de Minecraft: la decoración que cruza bordes genera problemas. Regla: ningún elemento de decoración cruza el borde de su chunk; lo que deba cruzar (estructuras, ríos, caminos) se decide a nivel de región.

#### 13.4 Ubicación de estructuras sin generar terreno

- Como el sistema de "conjuntos de estructuras" de Minecraft, cada tipo de estructura se ubica con una **grilla con espaciado y separación** y una **sal** propia: en cada celda de la grilla hay como máximo un candidato, con posición derivada de la semilla.
- Luego se valida el candidato contra el clima y el relieve del lugar (bioma permitido, pendiente máxima, distancia al agua).
- Ventaja clave: se puede saber **dónde hay una aldea o una ruina sin generar los chunks**. Esto habilita:
  - Las **anclas narrativas** del hilo conductor.
  - Las indicaciones de los NPC hacia lugares lejanos.
  - Un comando de depuración para localizar estructuras (como `/locate`).
- **Anillos concéntricos:** así como Minecraft ubica las fortalezas en anillos alrededor del origen, las anclas narrativas se ubican en **franjas de distancia** alrededor de la posición del héroe al iniciar el arco, con prioridad sobre la aleatoriedad normal.

#### 13.5 Azar posicional

- Cada decisión usa un generador inicializado con `(semilla del mundo, coordenadas, sal de la etapa)` mediante un hash estable (por ejemplo, SplitMix64 o xxHash).
- El orden de generación no altera el resultado: un chunk sale igual sin importar desde dónde llegó el jugador.

#### 13.6 Generación guiada por datos

- Biomas, estructuras, curvas de relieve, reglas de superficie y bestiario por bioma se definen en archivos del **catálogo** (equivalente a los datapacks de Minecraft), no en el código.
- Es el mismo catálogo que usa la IA para generar el hilo conductor.

#### 13.7 Mejoras sobre Minecraft

- **Ríos reales:** en Minecraft los ríos son franjas de bioma y no fluyen. Acá importan para la narrativa (aldeas, puentes, molinos), así que se calculan a nivel de región siguiendo la pendiente de un relieve de baja frecuencia definido globalmente, para que continúen sin cortes entre regiones. Es el punto técnico más difícil de la generación y requiere una PoC.
- **Caminos con sentido:** conectan asentamientos vecinos mediante un grafo a nivel de región y buscan pendientes suaves.
- **Asentamientos coherentes:** ubicados donde tiene sentido (agua cerca, terreno plano, recursos), no solo por azar.

#### 13.8 Persistencia y versiones

- Como el terreno no es editable, **no se guardan chunks**: se regeneran desde la semilla. Solo se guarda lo que cambia (estado de NPC, objetos movidos, estructuras destruidas por la historia) y el canon.
- Lección de Minecraft: cambiar el generador rompe los mundos existentes (cortes visibles entre terreno viejo y nuevo). Regla: cada mundo guarda la **versión del generador** y el juego conserva las versiones anteriores, o se mezclan bordes al migrar.
- **Riesgo de plataforma:** las funciones matemáticas de punto flotante pueden dar resultados levemente distintos entre macOS y Windows. Se priorizan operaciones básicas y hashes enteros en las etapas que deciden hechos discretos (biomas, estructuras), y los tests de snapshot del relieve usan tolerancia.

#### 13.9 Herramienta de visualización

- Un comando headless que dibuja un **mapa PNG** de una zona a partir de la semilla (biomas, relieve, ríos, caminos, estructuras, anclas), al estilo de Chunkbase o Amidst.
- Permite a los agentes de IA revisar visualmente la generación sin abrir Godot.

### 14. Repositorio y herramientas

- **Nombre del proyecto:** **Crónicas de Turingard**. Repositorio: `cronicas-de-turingard`. Paquete de Python: `turingard` (el cerebro se ubica en `brain/` dentro del repositorio).
- **Monorepo público** en GitHub: cerebro, cliente Godot, catálogo, configuración, esquemas y documentación en un solo repositorio.
- **Estructura:**

```
brain/          cerebro en Python (paquete principal)
  world/          generación procedural
  simulation/     reglas (heridas, edad, eras, combate abstracto)
  narrative/      director, canon, NPC, fragmentos
  llm/            proveedores
  protocol/       esquemas y servidor WebSocket
  tools/          CLI, mapa PNG, generador de assets
  tests/
client/         proyecto Godot
catalog/        biomas, estructuras, bestiario, definiciones de personajes y criaturas (YAML)
config/         parámetros y presets (YAML)
schemas/        JSON Schema generado desde Pydantic
locales/        traducciones
assets/         modelos generados (.glb), texturas, sonidos
docs/           diseño y arquitectura (fuente de verdad)
```

  Todos los nombres de carpetas y módulos van en inglés (ver sección 15).
- **Herramientas de Python:** uv (entorno y dependencias), ruff (lint y formato), pyright en modo estricto (tipos), pytest + hypothesis (tests y tests de propiedades).
- **Catálogo y configuración en YAML**, validados con Pydantic al cargarse.
- **Instrucciones para agentes:** un `AGENTS.md` en la raíz y uno breve por carpeta principal. Reglas base:
  - Nunca usar azar sin semilla.
  - Todo mensaje nuevo se define primero en `brain/protocol/`.
  - Cada regla del juego lleva su test headless.
  - Ningún texto visible para el jugador va escrito en el código (ver sección 15).
  - Los documentos de `docs/` son la fuente de verdad del diseño.
- **CI (GitHub Actions):** en cada cambio, lint, tipos, tests y tests de determinismo en macOS y Windows. Sin builds de distribución por ahora.
- **Sin Git LFS al inicio:** los modelos low-poly pesan poco y, sin LFS, el visor de assets puede leerlos directamente desde el repositorio público (ver sección 16). Se revisa si el peso crece.

### 15. Idioma del código e internacionalización

- **Código en inglés:** nombres de variables, funciones, clases, módulos, mensajes del protocolo, claves del catálogo, comentarios y mensajes de commit.
- **Idioma inicial del juego: español latinoamericano** (`es-419`). Luego se agregan traducciones, por lo que todo debe estar preparado para cambiar de idioma con facilidad.
- **Registro de los diálogos (decidido el 5 de diciembre de 2026): tuteo neutro con trato según el rango social.**
  - **Base:** tuteo neutro latinoamericano, entendible en toda la región, sin modismos regionales (ni voseo) ni términos modernos.
  - **Trato jerárquico:** quien le habla a alguien de rango claramente superior usa fórmulas de respeto con el verbo en tercera persona ("¿Qué desea vuestra merced?", "mi señor", "su excelencia"). Entre iguales y hacia abajo, tuteo. No se usan el *vos* ni el *vosotros* arcaicos, para no confundirlos con el voseo ni complicar la conjugación.
  - **El motor decide el trato, el LLM lo aplica:** la diferencia de rango sale de la escala 0–10 del humanario y el motor la pasa al prompt como instrucción. El trato hacia el héroe cambia con sus títulos y su fama: el mismo posadero que lo tuteaba de joven le dice "vuestra merced" cuando es barón.
  - **Vocabulario de época** (posada, legua, jornal, maravedí) en lugar de términos modernos.
  - **Narrador, crónica y diario:** tuteo neutro con tono de crónica. **Interfaz:** tuteo neutro.
  - Es un parámetro por mundo en `config/`, con este registro como valor por defecto. Los prompts lo aplican con ejemplos.
- **Textos fijos de interfaz:** archivos gettext (`.po`) en `locales/`, que Godot lee de forma nativa y Python puede leer con Babel. El código solo referencia claves o textos fuente, nunca frases sueltas.
- **Catálogo:** los identificadores son claves en inglés (por ejemplo, `biome.pine_forest`); los nombres y descripciones visibles van en los archivos de traducción.
- **Contenido generado por el LLM:**
  - Los prompts se escriben en inglés y piden explícitamente responder en el idioma del mundo, con instrucciones de registro y estilo por idioma.
  - Cada mundo fija su **idioma narrativo** al crearse: el canon, la crónica, los diálogos y el diario se generan y guardan en ese idioma. Cambiarlo a mitad de partida requeriría traducir el canon.
  - La interfaz sí puede cambiar de idioma en cualquier momento.
  - El clasificador de fragmentos compara significado, no palabras, para funcionar en cualquier idioma.
- **Interfaz preparada para textos más largos** (otros idiomas pueden ocupar hasta un tercio más que el español) y con formatos de fecha y número según el idioma.

### 16. Assets: diseño y revisión desde el celular

- **Requisito:** el diseño de personajes y criaturas se hace en buena parte desde el celular, por lo que todo asset debe poder visualizarse en un artifact de Claude.
- **Formato estándar: glTF binario (`.glb`).** Godot lo importa de forma nativa y three.js lo muestra en una página web, incluido un artifact abierto en el celular. **Confirmado** con Godot 4.7.1 en modo headless (ver `docs/poc-assets-parametricos.md`).
- **Fuentes de assets:**
  - **Generación paramétrica por código (principal para personajes y criaturas) — confirmada por la PoC:** cada personaje o criatura se define en un archivo YAML del catálogo (plan corporal, partes, materiales, morphs de edad y variantes), validado con Pydantic. Un generador en Python (`turingard.tools.assets`) produce el `.glb`, de forma determinista. Todo es texto: los agentes lo editan y lo versionan.
    - Piezas: lofts (anillos a lo largo de una cadena de huesos), elipsoides y cajas, con espejado y ruido con semilla.
    - Geometría, skinning automático y muestreo de animaciones en NumPy puro, testeables sin Blender.
    - Ensamblado y export con **Blender como módulo de Python (`bpy`)**, en el grupo opcional de dependencias `assets` (no lo instalan `uv sync` ni la CI). También renderiza previews PNG para que un agente revise su trabajo.
  - **Cuerpos base públicos (prueba hecha, ver `docs/poc-base-mpfb.md`):** un humano realista de MakeHuman/MPFB (assets CC0) se extrae una vez a `assets/bases/` y el generador lo usa como cuerpo, con nuestro esqueleto, animaciones y variantes. **Adoptado para la versión realista de los humanos** (secciones 2 y 17); durante el desarrollo se usan los modelos estilizados.
  - **Kits CC0 estilizados** (por ejemplo, Quaternius y Kenney) como base para estructuras, vegetación y objetos. Los humanos estilizados usan el generador propio (decidido el 5 de diciembre de 2026, `docs/humanario.md`, sección 6.2).
  - **Generadores 3D por IA externos:** opción a evaluar más adelante, revisando licencia y compatibilidad con el esqueleto y las animaciones.
- **Esqueletos compartidos por plan corporal** en `catalog/rigs/` (hoy humanoide y cuadrúpedo; el esquema ya admite alado y serpentino). Las animaciones de cada plan están en `catalog/animations/` y sirven para todos sus modelos. Un modelo puede mover articulaciones, pero nunca renombrar ni re-emparentar huesos.
- **Variantes en un solo `.glb` por personaje:**
  - **Edad:** dos morph targets (`age_mature`, `age_old`) controlados por un valor continuo de 0 a 1. Canas y tono de piel van como tintes por material que mezcla el cliente.
  - **Heridas, prótesis y accesorios:** nodos con nombre que se muestran u ocultan. Los grupos son excluyentes (por ejemplo, brazo amputado o mano de hierro).
  - **Metadatos** en JSON en los *extras* del glTF: en la escena para three.js y en el nodo del rig para Godot, que solo importa extras de nodos.
  - Los nombres de nodo no pueden repetir nombres de hueso.
  - La lógica de visibilidad y edad está en el visor y en `tools/assets/godot/turingard_model.gd`.
- **Archivos grandes fuera de git (decidido):** un almacén por contenido. En git va `assets/manifest.json` (nombre lógico → sha256) y los bytes van a un almacén con claves `sha256/<2>/<hash>`: hoy una carpeta local, en desarrollo un bucket de **Amazon S3** con las mismas claves, servido por CDN. Sin Git LFS. Ver `docs/poc-personaje-final.md`.
- **Peso:** 200–320 KiB por modelo (unos 50–60 KiB comprimidos en git). Se mantiene **sin Git LFS**; un test limita cada modelo a 512 KiB.
- **Flujo desde el celular:**
  1. El usuario describe o corrige una criatura o un personaje en la conversación.
  2. Un agente edita su definición YAML, genera el `.glb` y revisa la hoja de previews.
  3. Se publica un artifact visor (three.js, plantilla en `tools/assets/viewer/`) con los `.glb` embebidos en base64. Permite rotar, hacer zoom, ver animaciones y mover controles de variantes.
  4. El usuario itera comentando sobre el artifact.
- **Galería:** la plantilla tiene un modo que lee `assets/models/index.json` y los `.glb` del repositorio público vía jsDelivr, fijado a un hash de commit. **Cambio:** el CSP de los artifacts bloquea esas descargas, así que funciona en un navegador normal o en GitHub Pages, no dentro de un artifact. Dentro de un artifact, la galería es el modo revisión con todos los modelos embebidos.
- **Riesgo principal (rigging y animación sin editor 3D): mitigado.** La PoC generó esqueleto, skinning y animaciones (reposo, caminar, atacar) con calidad aceptable para low-poly. Lo que queda más trabajoso es escribir poses complejas a mano. Próximo paso: definir poses por direcciones objetivo en lugar de ángulos.

### 17. Dirección de arte: estilizado ahora, realista después, con la visual separada

- **Decisión:** el juego y el motor se desarrollan en **estilo estilizado** (low-poly, liviano). La versión realista de los personajes se trabaja después sin tocar la lógica ni la jugabilidad.
- **La separación ya existe en la arquitectura:** el cerebro en Python maneja **estado** (edad, heridas, equipo) y nunca referencia mallas. Godot traduce ese estado a lo visual con `TuringardModel.apply_age` y `apply_variants`.
- **Contrato visual por personaje.** Cada modelo declara `character` (la entidad del juego) y `look` (`stylized` o `realistic`). Todas las versiones de un personaje deben compartir:
  - el plan corporal: mismo esqueleto estándar, mismas animaciones;
  - los mismos **puntos de enganche** (nombre y hueso), aunque cada versión los ubique distinto;
  - los mismos identificadores de variantes y grupos (heridas, prótesis, accesorios);
  - los morphs de edad (`age_mature`, `age_old`) y el formato de metadatos.

  Un test lo verifica. El héroe ya tiene ambas versiones: `hero` (estilizado) y `hero_real` / `hero_hd` (realista).
- **Reglas para que el cambio de versión no toque la jugabilidad:**
  - colisiones, cajas de impacto y alturas de cámara salen del **esqueleto estándar** (articulaciones del plan corporal), no de la malla;
  - el cliente elige la versión con una opción de configuración y carga el modelo por personaje y versión;
  - el equipo del catálogo tiene un id de jugabilidad y una representación visual por versión.
- **Equipo: puntos de enganche por modelo y punto de agarre por objeto** (PoC en `docs/poc-enganches-equipo.md`):
  - cada modelo declara `sockets` en su YAML: nombre (`grip_r`, `grip_l`, `shield_l`, `back`), hueso, posición y rotación en pose de reposo. Así el héroe realista, con manos más grandes, ubica la espada distinto que el estilizado sin tocar el objeto;
  - el generador los exporta como nodos `socket_<nombre>` colgados del hueso. Godot los importa como `BoneAttachment3D` y siguen la animación;
  - cada objeto vive en `catalog/items/` y se modela con el punto de agarre en el origen (+Z hacia adelante, +Y arriba). Declara su id lógico (`item: sword`), su versión (`look`) y los puntos donde puede ir (`slots`);
  - equipar es agregar el objeto como hijo del punto de enganche (`TuringardModel.equip`). El cerebro solo dice "espada en `grip_r`"; el cliente elige la versión del objeto que corresponde a la versión del personaje.
- **PNJ: receta de apariencia más assets compartidos** (PoC en `docs/poc-multitud-pnj.md`, 5 de diciembre de 2026):
  - el motor genera la receta (`simulation/appearance.py`) y el cliente la compone. No hay modelo por PNJ;
  - cada versión tiene un cuerpo con 19 formas de mezcla comunes (`NPC_MORPHS`: sexo, edad, peso, musculatura y 12 de rostro) y una biblioteca de prendas, peinados y barbas con los mismos ids;
  - las prendas ceñidas son capas desde el cuerpo y heredan sus formas de mezcla;
  - color, desgaste y suciedad son parámetros del shader por instancia. En el renderizador de compatibilidad de Godot hay un límite de unas 256 mallas con uniforms por instancia; `TuringardNPC` usa materiales propios por malla en ese caso.
- **Riesgos a vigilar:**
  - las proporciones distintas entre versiones (el estilizado tiene la cabeza grande) pueden hacer que la jugabilidad dependa de medidas de la malla; por eso todo se mide sobre el esqueleto;
  - los escenarios y la iluminación también tendrán su versión realista, con su propio presupuesto de rendimiento.

### 18. Contenido modular: paquetes y piezas (decidido el 6 de diciembre de 2026)

- **Requisito:** cada criatura, humano, objeto o arma se encapsula en un directorio con formato fijo y todo lo necesario. Agregar contenido nuevo (por ejemplo, un dragón de tres cabezas) no requiere cambiar la lógica del juego: el generador lo ubica con la probabilidad adecuada y la IA lo incluye en la historia cuando corresponde.
- **Modelo adoptado:** cada cosa del juego es una **pieza** (un directorio con una **faceta** por subsistema: reglas, aparición, combate, comportamiento, narrativa, modelo, textos) y las piezas se agrupan en **paquetes**. El juego base es el paquete `core`. Al iniciar, el cerebro arma un **registro** validado con todos los paquetes presentes.
- **Decisiones:**
  - cada elemento tiene un **id único** (`paquete:tipo.id`) y los elementos se referencian por id;
  - **un solo tipo de pieza:** el código (Python en el cerebro, GDScript en el cliente) es opcional y no cambia cómo se trata la pieza;
  - **sin permisos ni activación:** si una pieza está presente, se suma al juego;
  - **dinámicas cerradas:** los paquetes solo definen piezas dentro de las dinámicas predefinidas; no agregan mecánicas, tipos de pieza ni rasgos sobrenaturales;
  - las **piezas enganchables** definen sus propios puntos de enganche y a qué puntos del portador se asocian.
- Reemplaza la organización por tipo de archivo de `catalog/` (sección 14) por `content/<paquete>/<tipo>/<id>/`. T13 se redefine como el registro de contenido y la configuración, implementado en etapas.
- Detalle, ejemplo y pendientes en `docs/contenido-modular.md`.

## Pendientes

- Contenido modular: pendientes de `docs/contenido-modular.md` (sección 13), PoC con un huargo de dos cabezas y migración de `catalog/` (sección 18).
- Detalle de los mensajes del protocolo (lista completa de eventos, solicitudes, comandos y sus campos).
- PoC de combate: validar el intercambio de eventos entre Godot y Python y el combate abstracto en modo headless.
- PoC de ríos continuos entre regiones.
- Assets paramétricos, después de la PoC (hecha, ver `docs/poc-assets-parametricos.md`): poses por objetivos, más animaciones, esqueletos alado y serpentino, galería en GitHub Pages.
- Almacén S3 para assets grandes (decidido el esquema de claves, ver sección 16).
- Versión realista de los personajes, después del desarrollo en estilizado (sección 17).
- Modelo de datos del canon, la crónica jerárquica, la memoria por NPC y el diario (SQLite).
- Clasificador de preguntas para revelar fragmentos ocultos.
- Validación de acciones de la IA contra fichas y catálogo.
- Formato detallado del catálogo y la configuración, presets y recarga en caliente.
- Persistencia de mundos para el modo legado.
- Control de costo para el jugador (presupuesto de tokens, indicador de consumo).
