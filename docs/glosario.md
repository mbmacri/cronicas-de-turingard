# Glosario técnico de Crónicas de Turingard

Documento de referencia con los **términos técnicos** del proyecto: los que se usan en el desarrollo, en el código, en el catálogo, en el protocolo y en las conversaciones con los agentes. Estado: **borrador v0.7** (7 de diciembre de 2026), para iterar. Cuando se apruebe, pasa a `docs/glosario.md` y el resto de los documentos usa estos términos.

- **Término técnico:** en inglés, igual que en el código (arquitectura §15). Es el que se usa siempre en el desarrollo, también al conversar en español ("el `SpeciesDef` del lobo").
- **Coloquial:** cómo se nombra en español dentro del juego y en los textos para el jugador. Es secundario; los nombres de época se definen después, con la dinámica conversacional y los textos del juego. Un guion (—) indica que el término no aparece ante el jugador.

## 1. Principio: `Def` e instancia (decidido el 6 de diciembre de 2026)

Casi todo existe en dos niveles:

- **`Def`:** la definición en el catálogo. Un dato fijo que dice cómo es algo en general: la especie lobo, el perfil herrero, el tipo de objeto espada larga, el modelo de iglesia de aldea.
- **Instancia:** la cosa concreta en el mundo, con id propio y estado: este lobo herido, Herminia la herrera de Robledal, la espada de tu abuelo, la iglesia quemada de Robledal.

El catálogo solo tiene `Def`. El mundo, el canon y el guardado tienen instancias. Cada clase de `Def` produce una clase de instancia:

| `Def` | Instancia |
|---|---|
| `SpeciesDef` | `Beast` |
| `ProfileDef` | `Npc` |
| `ItemDef` | `Item` |
| `SiteDef` | `Site` |
| `BuildingDef` | `Building` |
| `OpenSpaceDef` | `OpenSpace` |
| `FactionDef` | `Faction` |
| `BiomeDef` | (se aplica al terreno; no tiene instancia propia) |
| `BodyPlanDef`, `TraitDef`, vocabularios | (se usan desde otros `Def`) |

## 2. Jerarquía general

```
Content (catálogo, solo Def)
└─ Pack
   └─ Def ............... SpeciesDef, ProfileDef, ItemDef, SiteDef,
      │                    BuildingDef, OpenSpaceDef, FactionDef,
      │                    BiomeDef,
      │                    BodyPlanDef, TraitDef, …
      └─ Facet ........... rules, spawn, combat, behavior,
                           narrative, model, locales, code

World = Turingard (instancias generadas desde la Seed)
└─ Region ................ 16 × 16 chunks (~1 km)
   └─ Chunk .............. 64 × 64 m
      ├─ Terrain / Biome
      ├─ Site ............ settlement, stronghold, ruin, lair, works, sanctum
      │  └─ Layout ....... composición recursiva:
      │     ├─ Building .. simple o compuesto (Layout propio)
      │     └─ OpenSpace . calles, plazas, patios, jardines…
      └─ Scenery

Entity (todo lo que tiene id y estado en el mundo)
├─ Being
│  ├─ Character .......... humano, el único que habla
│  │  ├─ Hero
│  │  └─ Npc ............. tier: background / functional / narrative
│  │     └─ (rol) Companion
│  └─ Beast .............. no humano, sin habla
│     ├─ origin: animal / creature
│     ├─ (rol) Domestic, Mount
│     └─ (rareza) Legendary
├─ Item .................. category: weapon, shield, armor, garment,
│                           tool, material, consumable, relic, currency
├─ Site
├─ Building
└─ OpenSpace

Society
└─ Faction ............... house, realm, church, order, guild, company, band
   ├─ Membership ......... Npc ↔ Faction (el Hero no se une)
   ├─ FactionRelation .... alianza, vasallaje, rivalidad, guerra, parte de
   └─ Domain ............. Region y Site que domina un realm (mapa político)

Story
├─ Era
│  └─ Arc (main) ......... con Milestone, Anchor, Fragment
├─ Arc (personal / local)
├─ Quest
└─ Canon, Chronicle, Journal, NpcMemory

System
├─ Brain ↔ Protocol ↔ Client
├─ Engine (decide) / LLM (narra)
└─ Provider, Classifier, Guard, Director
```

## 3. Contenido

| Término técnico | Coloquial | Definición |
|---|---|---|
| `Catalog` | — | Todo el contenido del juego como `Def`. En disco son los `Pack`; en memoria, el `Registry`. |
| `Pack` | paquete | Conjunto de `Def` con nombre, versión, dependencias y licencia. El juego base es el `Pack` `core`. |
| `Def` | — | Definición completa de una cosa del juego, en su propio directorio con formato fijo: todo lo que el juego necesita saber de ella. Reemplaza a "pieza" y a "entrada". |
| `DefKind` | — | La clase del `Def` (`species`, `profile`, `item`, `site`, `building`, `faction`, `biome`, `body_plan`, `trait`…). Fija sus `Facet` obligatorias. |
| `Facet` | — | Un archivo del `Def` que lee un subsistema: `rules`, `spawn`, `combat`, `behavior`, `narrative`, `model`, `locales`, `code`. |
| `DefId` | — | Id único y estable de un `Def`: `pack:kind.name` (por ejemplo, `core:species.wolf`). Nunca cambia ni se reutiliza; los renombres van como `aliases`. |
| `Registry` | — | El `Catalog` validado que arma el `Brain` al iniciar, con índices directos e inversos. |
| `Patch` | — | Archivo con el que un `Pack` agrega valores a un `Def` ajeno, sin borrar ni cambiar nada. |
| `Param` | — | Valor ajustable de la configuración: probabilidades, tasas, rangos. Vive en `config/`, no en el código ni en los `Def`. |
| `Preset` | modo de juego | Conjunto de `Param` con nombre (por ejemplo, "crónica dura"). |
| `ContentFingerprint` | — | Hash de los `Pack` presentes y sus versiones, que se guarda con cada mundo. |

## 4. Mundo

| Término técnico | Coloquial | Definición |
|---|---|---|
| `World` | Turingard | Todo lo que genera una `Seed`. **Turingard es el nombre de todo el mundo** (decidido el 6 de diciembre de 2026). |
| `Seed` | — | Número del que sale todo el mundo de forma determinista. |
| `Region` | comarca | Bloque de 16 × 16 `Chunk` (~1 km). Unidad de lo que cruza chunks: ríos, caminos, asentamientos. |
| `Chunk` | — | Cuadrado de 64 × 64 m. Unidad de carga y de detalle. |
| `GenStage` | — | Cada etapa ordenada de la generación de un `Chunk`: clima, relieve, hidrografía, superficie, estructuras, caminos, decoración, hechos, narrativa. |
| `Terrain` | — | Relieve, agua y superficie. No es editable. |
| `Biome` | bioma | Tipo de terreno y clima, definido por un `BiomeDef`. Decide superficie, vegetación y qué bestias viven ahí. |
| `Site` | lugar | Instancia ubicada con nombre y función, definida por un `SiteDef`. Está hecho de `Building` y `OpenSpace` (sección 4.1). `category`: `settlement` (aldea, ciudad), `stronghold` (castillo), `ruin`, `lair` (guarida), `works` (mina, molino), `sanctum` (monasterio, torre de hechicero). |
| `Road`, `River` | camino, río | Líneas generadas por `Region`. |
| `Scenery` | — | Elementos sin nombre que visten el `Chunk`: árboles, arbustos, rocas. Su posición sale de una subsemilla. Si se pueden destruir está pendiente (sistema de destrucción y caídas). |
| `WorldFacts` | — | Atributos simples de un `Site` (tamaño, recursos, escasez, vecinos) que la IA usa para narrar. |

### 4.1 Lugares, edificios y espacios abiertos (decidido el 6 de diciembre de 2026)

**Decisiones:**

- Las construcciones tienen su propio `Def`, para poder definir modelos de casas, puentes, iglesias y demás.
- Un `Site` se define como un **conjunto de edificios y de espacios abiertos** (calles, plazas, parques).
- **Composición recursiva:** un edificio puede ser simple o estar compuesto por otros edificios y espacios abiertos. Un castillo es un `Building` compuesto de torres, murallas, puerta y patio; puede ser un `Site` propio (`stronghold`) o estar dentro de una ciudad. Esto permite generalizar y le da al `Engine` margen para generar estructuras complejas.

| Término técnico | Coloquial | Definición |
|---|---|---|
| `BuildingDef` | — | `Def` de un modelo de construcción: forma, tamaño, materiales, variantes (estilizada y realista), estados, puntos de interés interiores y qué `ProfileDef` lo ocupan. Si es compuesto, tiene su propio `Layout`. |
| `Building` | edificio | Instancia de un `BuildingDef`, con estado propio (por ejemplo, quemado por el dragón). Puede contener otros `Building` y `OpenSpace`. |
| `BuildingCategory` | — | Rama de la jerarquía de edificios (abajo). |
| `OpenSpaceDef` | — | `Def` de un espacio abierto: forma, superficie, mobiliario (fuente, picota, puestos de mercado), qué actividades y `ProfileDef` aparecen ahí. |
| `OpenSpace` | — | Instancia de un `OpenSpaceDef` dentro de un `Site` o de un `Building` compuesto. |
| `OpenSpaceCategory` | — | `street` (calle, callejón), `plaza` (plaza, plaza de mercado), `courtyard` (patio, patio de armas, claustro), `garden` (jardín, huerta), `park` (parque, prado comunal), `cemetery` (cementerio, camposanto), `field` (campo de cultivo, era). Aprobada el 6 de diciembre de 2026. |
| `Layout` | — | Composición de un `SiteDef` o de un `BuildingDef` compuesto: qué `Building` y `OpenSpace` lleva (obligatorios, opcionales, cuántos según el tamaño) y cómo se ubican. Es recursivo: un hijo puede tener su propio `Layout`. La profundidad y el tamaño máximos son `Param`. Reemplaza a `SiteLayout`. |
| `BuildingState` | — | `intact`, `damaged`, `burned`, `ruined`. Lo cambia la historia o la destrucción, y se guarda: el terreno se regenera desde la semilla, los cambios de estado no. |

**Jerarquía de `BuildingCategory`** (aprobada el 6 de diciembre de 2026):

```
Building
├─ dwelling ............. vivienda: choza, casa, casa de piedra, palacio
├─ religious ............ capilla, iglesia, catedral, monasterio, ermita
├─ military ............. torre, muralla, puerta, empalizada, torre de vigía, cuartel, castillo
├─ civic ................ salón del señor, tribunal, cárcel, picota
├─ commerce ............. posada, taberna, mercado cubierto, almacén
├─ craft ................ herrería, molino, curtiembre, panadería, taller
├─ agricultural ......... granero, establo, corral, colmenar
└─ infrastructure ....... puente, pozo, muelle, cruce, calzada
```

**Ejemplo de composición:**

```
Site: Robledal (settlement)
├─ OpenSpace: plaza (plaza)
├─ OpenSpace: calle mayor (street)
├─ Building: iglesia (religious)
├─ Building: herrería (craft)
├─ Building: casa ×12 (dwelling)
└─ Building: casa fuerte del barón (military, compuesto)
   ├─ Building: torre del homenaje
   ├─ Building: muralla ×4
   ├─ Building: puerta
   └─ OpenSpace: patio de armas (courtyard)
```

## 5. Entidades y seres

| Término técnico | Coloquial | Definición |
|---|---|---|
| `Entity` | — | Toda instancia con id y estado en el mundo: `Being`, `Item`, `Site`, `Building` y `OpenSpace`. |
| `Being` | — | `Entity` que vive y actúa: `Character` o `Beast`. |
| `BodyPlan` | — | Esqueleto estándar con sus animaciones, compartido por varios seres (`humanoid`, `quadruped`, `winged`…). Lo define un `BodyPlanDef`. |
| `BodyPart` | parte del cuerpo | Zona de un `Being` que el combate distingue (cabeza, brazo, ala). Puede tener salud propia y romperse. |
| `Socket` | — | Punto del `BodyPlan` donde se lleva un `Item` (`grip_r`, `back`…). |

### 5.1 Personajes

| Término técnico | Coloquial | Definición |
|---|---|---|
| `Character` | personaje | `Being` humano con identidad. Solo los `Character` hablan. |
| `Hero` | héroe | El `Character` del jugador, el mismo toda la vida. |
| `Npc` | PNJ | `Character` no jugador, instancia de un `ProfileDef`. |
| `NpcTier` | — | `background` (líneas breves), `functional` (conversación acotada a su oficio), `narrative` (personaje clave del arco). Depende del papel en la historia, no del rango. |
| `Companion` | compañero | Rol de un `Npc` que viaja con el `Hero` (1 o 2 a la vez). No es otra clase de ser. |
| `Archmage` | maestro hechicero | El único `Npc` con magia activa. |
| `ProfileDef` | oficio, rol | `Def` de un rol social (herrero, barón, mendigo): rango, acciones, temas que sabe, vestuario. 115 en el humanario. **El oficio es parte del perfil; no hay un concepto aparte** (decidido el 6 de diciembre de 2026). |
| `NpcSheet` | — | Lo que define a un `Npc` para la conversación: identidad, rol y objetivo, conocimiento cerrado, `Fragment`, acciones permitidas, actitud. |
| `Rank` | — | Posición social de 0 a 10. Decide vestuario, trato y acceso. |
| `Appearance` | — | Receta con la que el `Client` arma el aspecto de un `Character`. La decide el `Engine` con su semilla. |

### 5.2 Bestias

| Término técnico | Coloquial | Definición |
|---|---|---|
| `Beast` | bestia, animal, criatura | `Being` no humano, instancia de un `SpeciesDef`. Ninguna habla ni razona. No hace falta otro término para el individuo (decidido el 6 de diciembre de 2026). |
| `SpeciesDef` | especie | `Def` de una bestia: plan corporal, rareza, temperamento, dieta, biomas, debilidades, materiales. **Reemplaza a la clase `creature`** de los ids actuales (`creature.wolf` → `species.wolf`), con la migración a `content/` (T87; decidido el 6 de diciembre de 2026). |
| `BeastOrigin` | — | `animal` (fauna real: lobo, oso) o `creature` (fantástica: huargo, grifo, dragón). |
| `Domestic`, `Mount` | doméstico, montura | Roles de un animal criado o montado. Las criaturas no se doman. |
| `Rarity` | — | `common`, `uncommon`, `legendary`. |
| `Legendary` | legendaria | `Beast` única en el mundo, con nombre e historia en el `Canon`. Candidata a `Anchor`. |
| `LegendarySpecimen` | — | Individuo excepcional de una especie común (el huargo blanco patriarca). Sostiene arcos locales. |
| `Temperament` | — | `predator`, `territorial`, `peaceful`. |
| `Trait` | — | Una de las cinco capacidades sobrenaturales permitidas a las bestias. Lista cerrada, definida por `TraitDef`. |
| `Weakness` | debilidad | Algo que sirve contra una especie, con su `KnowledgeLevel`: `common`, `hunter`, `veteran`. |

## 6. Objetos

| Término técnico | Coloquial | Definición |
|---|---|---|
| `Item` | objeto | `Entity` que se lleva, se usa, se comercia o se pierde. Instancia de un `ItemDef`, con desgaste, dueño e historia. |
| `ItemDef` | — | `Def` de un tipo de objeto (espada larga, escudo redondo, hierba de sanar). |
| `ItemCategory` | — | `weapon`, `shield`, `armor`, `garment`, `tool`, `material`, `consumable`, `relic`, `currency`. |
| `Gear` | equipo | `Item` que se lleva puesto o en la mano: `weapon`, `shield`, `armor`, `garment`, `tool`. |
| `Material` | material | Lo que sirve para fabricar o curar: partes de bestias (colmillos, sangre de troll) y recursos (madera, hierro). Reemplaza a "partes aprovechables". |
| `Consumable` | — | Se gasta al usarlo: remedios, comida, antídotos. |
| `Relic` | reliquia | **Todo** `Item` mágico, con historia propia, efectos con matices y un precio. Es la única vía del `Hero` a la magia (decidido el 6 de diciembre de 2026). |
| `Prosthesis` | prótesis | `Gear` que reemplaza parte de la función de un miembro perdido. Puede ser una `Relic`. |
| `Currency` | moneda | Dinero del mundo. |
| `AttachPoint` | — | Punto propio de un `Item` que se une a un `Socket` (el pomo de la espada). |
| `LootTable` | — | Qué `Item` puede dejar caer algo al destruirse, con probabilidad, cantidad y condiciones, por `DefId`. |
| `Drop` | botín | Lo que efectivamente cayó, según la tirada del `Engine`. |

## 7. Historia

| Término técnico | Coloquial | Definición |
|---|---|---|
| `Era` | era | Período de la vida del `Hero` entre dos `TimeSkip`. Tiene un `Arc` principal. |
| `TimeSkip` | — | Meses o años que pasan entre eras. |
| `Arc` | historia | Historia con principio y fin. `kind`: `main` (el hilo conductor de la era), `personal` (de un compañero o del héroe), `local` (un conflicto de aldea, un ejemplar legendario). |
| `ArcType` | — | `external_threat`, `political_intrigue`, `mystery`, `war`, `catastrophe`. El `Director` exige variar. El mapa político alimenta los de intriga y guerra. |
| `Milestone` | — | Paso clave de un `Arc`. |
| `Anchor` | — | `Site`, `Being`, `Item` o `Faction` que un `Arc` compromete en el mundo, ubicado por el `Engine` en una franja de distancia. |
| `Quest` | misión | Encargo con objetivo verificable por el `Engine` y recompensa. Siempre apunta a entidades reales. |
| `Fragment` | — | Información de un `Arc` que tiene un `Npc` y solo cuenta si le preguntan exactamente. Tiene `topic` (sujeto + aspecto), `source` (`seen`, `heard`, `rumor`), veracidad y `signals`. `kind`: `fact`, `clue` (lleva a otro `Npc`), `rumor` (el único que puede ser falso). |
| `Director` | — | Sistema (reglas + IA) que regula el ritmo, elige el próximo `Arc` y reparte `Fragment`. |
| `Canon` | — | Todo lo que la IA inventó y quedó fijado como verdad, incluida la verdad de los rumores falsos. |
| `Chronicle` | crónica | Resumen jerárquico de las eras: detalle de la actual, resúmenes y leyendas de las viejas. |
| `Journal` | diario | Lo que el `Hero` descubrió, con su fuente. Lo único de la historia que ve el jugador. |
| `NpcMemory` | — | Lo que un `Npc` recuerda de sus conversaciones con el `Hero`. |
| `Legend` | leyenda | Lo que queda de un héroe o suceso viejo en la `Chronicle` (modo legado). |

## 8. Sociedad (decidido el 6 de diciembre de 2026)

| Término técnico | Coloquial | Definición |
|---|---|---|
| `Faction` | — | Grupo de personajes con identidad, intereses, heráldica y relaciones propias. Instancia generada y guardada en el `Canon` (la Casa de Valcárcel, la Orden de la Llama Blanca, el Reino de…). Término común para todos los grupos. |
| `FactionDef` | — | `Def` de una clase de grupo: qué es, cómo se organiza, qué quiere, qué perfiles la integran, qué heráldica usa. Por ejemplo, "orden de cazadores de brujas" o "gremio de herreros". |
| `FactionKind` | — | `house` (linaje noble), `realm` (poder territorial: reino, condado, baronía), `church` (la iglesia de la fe única), `order` (orden religiosa o militar), `guild` (gremio de una ciudad), `company` (compañía de mercenarios), `band` (bandoleros, contrabandistas). |
| `Membership` | — | Pertenencia de un `Npc` a una `Faction`, con su rol (miembro, líder). Un `Npc` puede pertenecer a varias. **El `Hero` no se une a facciones.** |
| `FactionRelation` | — | Relación entre dos `Faction`: `alliance`, `vassalage`, `rivalry`, `war`, `part_of` (una orden dentro de la iglesia, una baronía dentro de un reino). La usa el `Director` para los arcos de intriga y guerra. |
| `Domain` | dominio, señorío | Conjunto de `Region` y `Site` que domina una `Faction` de tipo `realm`. Todos los dominios juntos forman el **mapa político** de Turingard. Puede cambiar con la historia (una guerra, una sucesión) y ese cambio se guarda. |
| `Faith` | la fe de Perceptruns | La única religión del mundo, que adora al gran dios **Perceptruns**, amo y señor del orden y la clasificación (lore). No tiene `Def`: es una sola. Su organización es la `Faction` de tipo `church`, y las órdenes religiosas son `order` con relación `part_of` con ella. |

## 9. El héroe y su vida

| Término técnico | Coloquial | Definición |
|---|---|---|
| `Attributes` | atributos | `strength`, `agility` y `endurance` de todo `Being`, enteros de 0 a 100. **No se guardan: se calculan** a partir de la edad del cuerpo, las heridas y el equipo (en las bestias, desde su `SpeciesDef` más una variación individual). Sistema 1 (decidido el 7 de diciembre de 2026). |
| `Skill` | pericia | Lo que el `Character` sabe hacer, de 0 a 100 por familia (armas, escudo, montar…). Crece con el uso (sistema 7) y es lo único de sus capacidades que se guarda. La edad del cuerpo le pone tope. |
| `Stamina` | aguante | Reserva de corto plazo que se gasta al golpear, esquivar, bloquear y correr, y vuelve en segundos. Su máximo sale de `endurance` y baja con la sobrecarga. |
| `LifeStage` | — | `youth`, `maturity`, `old_age`. |
| `Wound` | herida | Daño duradero por una derrota, con `severity`: `minor`, `grave`, `permanent`. |
| `Cure` | cura | `Item` o servicio que repara una `Wound`, de a una por vez. |
| `Reputation` | fama | Lo que el mundo piensa del `Hero`. **Es una sola**, no hay reputación por facción (decidido el 6 de diciembre de 2026). |
| `Attitude` | — | Lo que un `Npc` concreto piensa del `Hero` (−3 a 3 en la PoC). |
| `HeroProfile` | — | Cómo resuelve conflictos el `Hero`, según lo que hizo. Lo usa la IA para ponerlo a prueba. |
| `Origin` | origen | El pasado del `Hero`, generado al empezar. |
| `Deed` | proeza | Hazaña del `Hero` que el `Engine` registra en el `Canon`: matar una bestia legendaria, salvar una aldea, recuperar una reliquia. |
| `Honor` | honor | Reconocimiento que el `Hero` gana **por sus proezas**, independiente de cualquier reino o facción. Reemplaza a los títulos y las tierras como progresión (decidido el 6 de diciembre de 2026). **Lo asigna y lo nombra la IA**, con algo de sarcasmo y humor (por ejemplo, "el que discutió con un dragón y salió ganando por cansancio"). No tiene `Def`: no hay lista cerrada. **Solo cambia el trato de los `Npc` y alimenta la narrativa; no afecta ninguna dinámica del juego** (decidido el 7 de diciembre de 2026). Validación del `Engine`: el honor tiene que referirse a un `Deed` real del `Canon` y pasa por las mismas guardas que el resto del texto del LLM. |
| `Ending` | final | Muerte por vejez o retiro. |

## 10. Sistema

| Término técnico | Coloquial | Definición |
|---|---|---|
| `Brain` | — | El proceso en Python (paquete `turingard`): única fuente de verdad del mundo, las reglas y la IA. |
| `Client` | — | Quien muestra el juego y toma la entrada del jugador: Godot, la CLI o el jugador simulado. |
| `Protocol` | — | Los mensajes entre `Brain` y `Client` por WebSocket: `Event`, `Request`, `Command`, `Stream`. |
| `Engine` | — | La parte del `Brain` que decide: reglas, tiradas con semilla, validaciones. "El motor decide, el LLM narra." |
| `Provider` | — | Adaptador a un proveedor de LLM (Anthropic, OpenAI, local, simulado). |
| `ModelTier` | — | Nivel de modelo por tarea: chico (clasificador, resúmenes), grande (PNJ narrativos, director). |
| `Classifier` | — | Llamada al LLM que decide si una pregunta habilita un `Fragment`. Solo ve el tema, nunca el contenido. |
| `Guard` | — | Validación del `Engine` sobre una salida del LLM (filtraciones, entidades, precios, mercancías, fuera del mundo, voseo). |
| `Fallback` | — | Línea neutra en personaje cuando una respuesta falla dos veces la validación. |
| `Look` | — | Versión visual de un modelo: `stylized` o `realistic`. |
| `VisualContract` | — | Lo que todas las versiones visuales de un mismo ser comparten: esqueleto, animaciones, `Socket`, variantes, morphs de edad. |

## 11. Cambios respecto de los documentos actuales

| Hoy | Problema | Cambio |
|---|---|---|
| Pieza / entrada (`entry`) | Ambiguo, poco claro. | **`Def`**, con su `DefKind`. El directorio pasaría de `entry.yaml` a `def.yaml`. |
| Tipo de pieza | Se confunde con tipo de objeto. | **`DefKind`.** |
| `creature.wolf` (clase para toda bestia) | Mezcla animales reales y fantásticos. | **`SpeciesDef`** (`species.wolf`); la instancia es `Beast`, con `origin: animal | creature`. Se migra con T87. |
| Partes aprovechables | Se confunde con partes del cuerpo. | **`Material`.** |
| Objeto mágico | Genérico. | **`Relic`**, para todo objeto mágico. |
| Estructuras de un lugar | Sin definición propia. | **`BuildingDef` / `Building`**, con jerarquía de categorías. |
| Casa noble, orden, gremio | Sin término común. | **`Faction`** con su `FactionKind`. |
| Títulos y tierras del héroe (dinámica §6) | Contradice que el héroe no se une a facciones. | Se descarta; en su lugar, **`Honor`** ganados por **`Deed`**. |
| Pieza enganchable | Genérico. | **`Gear`** con su **`AttachPoint`**. |
| Hilo conductor / arco | Se usan como sinónimos. | **`Arc`** con `kind: main` para el hilo conductor. |
| NPC / PNJ | Se mezclan. | **`Npc`** como término técnico; "PNJ" queda como coloquial. |

## 12. Decisiones y preguntas abiertas

### Tomadas (6 de diciembre de 2026)

1. **`Def`** es la unidad de contenido; cada `Def` produce una instancia.
2. La clase `creature` de los ids pasa a **`species`**, con la migración a `content/` (T87).
3. **`Beast`** es la instancia de un `SpeciesDef`; no hace falta otro término para el individuo.
4. **`Relic`** abarca todo objeto mágico.
5. Las construcciones tienen su propio **`BuildingDef`**, con una jerarquía de categorías.
6. **`Faction`** es el término común para todos los grupos, con su `FactionKind`.
7. La **reputación del héroe es una sola**.
8. **El héroe no se une a facciones.**
9. **Turingard es todo el mundo**, y tiene **mapa político** (`Domain` de cada `realm`), que puede formar parte del hilo conductor.
10. Hay **una única religión**, la de **Perceptruns**, amo y señor del orden y la clasificación.
11. **El oficio es parte del `ProfileDef`**; no hay un concepto aparte.
12. Se aprueban las **ocho categorías de edificios**.
13. Un `Site` es un **conjunto de edificios y espacios abiertos** (`OpenSpace`).
14. **Composición recursiva:** un `Building` puede estar compuesto de otros `Building` y `OpenSpace`, con su propio `Layout`.
15. **Se descarta la progresión por títulos y tierras.** El `Hero` recibe **`Honor`** por sus proezas (`Deed`), sin depender de ningún reino.

### Tomadas (7 de diciembre de 2026)

16. Se aprueban las **siete categorías de espacios abiertos**.
17. **Los honores los asigna y los nombra la IA**, con sarcasmo y humor, siempre a partir de un `Deed` real. No hay `HonorDef`.
18. **Los honores solo afectan el trato y la narrativa**, no las dinámicas. Por eso pueden quedar en manos de la IA sin romper la regla de que el motor decide: no hay ninguna consecuencia de juego que decidir.

19. **Sistema 1:** los `Attributes` se calculan, no se guardan; se agregan `Skill` y `Stamina`.

### Abiertas

Ninguna por ahora. Cuando lo apruebes, el glosario pasa a `docs/glosario.md` y se va actualizando a medida que avance el diseño de sistemas.
