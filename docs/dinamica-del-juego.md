# Dinámica del juego — decisiones de diseño

Documento de referencia con las decisiones de dinámica del juego. Estado: **dinámica cerrada** (5 de diciembre de 2026). La arquitectura técnica se trabaja en una sesión aparte.

## Resumen

Aventura medieval de fantasía, para un solo jugador, en un mundo infinito generado proceduralmente. La IA convierte ese mundo en historias: crea personajes, misiones y una cadena de hilos conductores encadenados. El jugador vive **una sola vida** con un héroe humano que envejece, acumula heridas y gloria, y cuya historia termina cuando muere de viejo o decide retirarse. Las criaturas fantásticas son parte normal del mundo; la magia activa es rara y cosa de maestros. Se conversa con los NPC en texto libre, dentro de los límites de su rol, y la trama se descubre haciendo las preguntas correctas a las personas correctas. Todo el comportamiento general del juego se controla con parámetros configurables.

## 1. Generación del mundo

- El mundo se genera de forma procedural, por chunks y a partir de una semilla (seed), al estilo Minecraft. El resultado es determinista.
- El LLM no genera geometría: interpreta lo que generó el algoritmo y le da sentido narrativo.
- Capas:
  1. **Geografía (procedural):** biomas, ríos, montañas, bosques.
  2. **Hechos del mundo (procedural):** aldeas, castillos, ruinas, minas, caminos, con atributos simples (tamaño, recursos, escasez, vecinos).
  3. **Narrativa (IA):** nombres, historia, gobernantes, conflictos, personajes y quests construidos a partir de esos hechos.
  4. **Director (IA + reglas):** regula el ritmo y decide qué tipo de arco o evento conviene en cada momento.

## 2. Reglas de consistencia

- **Quests anclados:** la IA solo puede pedir objetivos que el motor pueda cumplir (lugares, personajes u objetos reales o comprometidos como anclas).
- **Memoria del mundo (canon):** todo lo que la IA inventa se guarda y se le vuelve a pasar como contexto para que no se contradiga.
- **Pre-generación:** la narrativa de los chunks cercanos se prepara mientras el jugador avanza, para evitar esperas por la latencia del LLM.

## 3. Hilo conductor generado por IA

- Cada partida tiene un hilo conductor que genera la IA a partir del **catálogo de reglas** del mundo (biomas, estructuras, bestiario, facciones, oficios). No hace falta que los chunks ya existan.
- Los elementos clave del hilo se convierten en **anclas narrativas**: pedidos al generador con condiciones (tipo de bioma, franja de distancia, etc.) que tienen prioridad sobre la aleatoriedad normal.
- El hilo **tiñe el mundo** alrededor de sus anclas (por ejemplo, aldeas quemadas cerca de la zona del dragón).
- Las anclas se ubican en una franja de distancia controlada y los NPC dan pistas para que sean alcanzables en un mundo infinito.
- La IA define los hitos del arco y deja huecos a propósito, que se completan según lo que hace el jugador.

## 4. Cadena de eras

- Al cerrarse un hilo conductor se genera otro. Cada era nace de las **consecuencias** de cómo se resolvió la anterior.
- Las anclas de cada nuevo arco se ubican en zonas no exploradas, para empujar la exploración.
- **Crónica del mundo:** resumen jerárquico (detalle del arco actual, resúmenes de los anteriores, leyendas de los más viejos) para mantener acotado el contexto del LLM.
- **Control de variedad:** el director registra los tipos de arco usados (amenaza externa, intriga política, misterio, guerra, catástrofe) y exige variar.
- **Solapamiento:** el próximo arco se siembra antes de que termine el actual. Algunos hilos secundarios pueden quedar abiertos y volver eras después.
- Entre eras hay **saltos de tiempo** (meses o años) que justifican los cambios del mundo.
- **Duración de una vida configurable:** la cantidad de eras y el ritmo de envejecimiento por era son parámetros (ver sección 16).

## 5. Modo de juego e inicio de la partida

- **Un solo jugador.** Una vida, un mundo, una historia personal. Sin multijugador.
- **Origen generado por la IA:** al iniciar, la IA crea el pasado del héroe a partir de la semilla del mundo (familia, lugar de nacimiento, oficio inicial, primeros vínculos). Ese origen define habilidades iniciales, relaciones y cómo lo trata la gente, y puede alimentar los primeros arcos.
- **Guardado único automático (estilo "ironman"):** hay una sola partida que se guarda sola. No se puede recargar para deshacer una derrota o una decisión. Esto es coherente con las heridas permanentes y las consecuencias acumuladas.

## 6. El protagonista

- El personaje es **siempre el mismo** durante toda la partida.
- El héroe es **estrictamente humano**: no lanza hechizos ni aprende magia. Solo puede usar objetos y armas mágicas.
- **Progresión horizontal:** honores, aliados, reputación, conocimientos, objetos; no solo fuerza.
- **Honores en lugar de títulos (decidido el 6 de diciembre de 2026):** el héroe no se une a facciones ni recibe títulos ni tierras de ningún reino. Gana **honores** por sus proezas (matar una bestia legendaria, salvar una aldea, recuperar una reliquia), que no dependen de ningún reino. **Los asigna y los nombra la IA**, con algo de sarcasmo y humor, siempre a partir de una proeza real registrada en el canon. **Solo cambian cómo lo tratan los PNJ y alimentan la narrativa; no afectan ninguna dinámica del juego** (decidido el 7 de diciembre de 2026). Términos técnicos `Deed` y `Honor` en el glosario.
- Las amenazas cambian de naturaleza según las capacidades del héroe, no solo de escala.
- La fama tiene doble filo: abre puertas y atrae enemigos.
- Pérdidas reales entre eras: aliados que mueren o cambian de bando, equipo que se pierde.
- La IA mantiene un **perfil narrativo** del héroe (cómo resuelve conflictos, lealtades, moral) para que los arcos lo pongan a prueba en lo personal.

## 7. Compañeros

- El héroe puede viajar con **pocos compañeros a la vez (1 o 2)**: escudero, mercenario, amigo, aprendiz.
- Cada compañero tiene **personalidad, lealtad e historia propias**, generadas por la IA y guardadas en el canon.
- Tienen **destino propio**: pueden morir, envejecer, irse, traicionar o pedir ayuda con sus propios problemas (arcos personales).
- La lealtad cambia según las decisiones del héroe y cómo los trata.
- Conversan con el héroe en texto libre con las mismas reglas de los NPC (rol, conocimiento, fragmentos).
- En la vejez, el héroe puede apoyarse más en sus compañeros: guiarlos, entrenarlos y compensar con ellos la pérdida física.

## 8. Envejecimiento

- El héroe envejece con los saltos de tiempo.
- Con la edad pierde fuerza, velocidad y resistencia, y gana experiencia y precisión.
  - **Juventud:** combate ágil (combos, esquives, armas pesadas, escalar).
  - **Madurez:** equilibrio entre fuerza y técnica.
  - **Vejez:** ventanas de parada más amplias, críticos en puntos débiles, mejor puntería, "lectura" anticipada de los ataques enemigos, guía y entrenamiento de sus compañeros.
- La experiencia depende de lo que hizo el jugador: cada héroe envejece distinto.
- La experiencia incluye **conocimiento de criaturas**: un héroe veterano conoce debilidades y comportamientos que uno joven ignora.
- El modelo 3D refleja la edad y las cicatrices de heridas reales.
- Los arcos se adaptan a la etapa de vida: aventura → responsabilidad → legado.

## 9. Derrotas y heridas

- **El héroe nunca muere en combate.** Una derrota no es "game over": tiene consecuencias que se acumulan.
- La derrota es parte de la historia: la IA genera qué pasó después (abandonado por muerto, rescatado por monjes, capturado, robado).
- **Niveles de herida:**
  - **Leve:** cicatrices, dolor temporal. Se cura con descanso o remedios comunes.
  - **Grave:** cojera, mano débil, costillas mal soldadas. Penalizaciones duraderas.
  - **Permanente:** pérdida de un ojo, sordera, amputación de un brazo o una pierna, ceguera.
- **Cada herida se traduce en jugabilidad:**
  - Ojo perdido: campo de visión reducido de un lado, peor puntería a distancia.
  - Sordera: audio apagado, sin pistas sonoras de enemigos que se acercan por la espalda.
  - Brazo amputado: sin armas a dos manos ni escudo con espada.
  - Pierna dañada o amputada: sin correr ni escalar, montar se vuelve difícil.
- Las heridas se suman al envejecimiento: un héroe viejo y herido queda muy limitado.
- El mundo reacciona a las heridas: los NPC lo ven, lo comentan y cambian lo que esperan de él.

## 10. Curación y recuperación

- Existen objetos y servicios que permiten recuperar habilidades o miembros perdidos, **de a una herida por vez**.
- La rareza y el costo crecen con la gravedad de la herida:
  - Leves: remedios, hierbas, curanderos de aldea.
  - Graves: médicos, alquimistas, reposo prolongado (consume tiempo de vida).
  - Permanentes: solo con magia (maestros hechiceros) o reliquias. Son escasos y siempre tienen un precio (deuda, años de vida, un favor peligroso).
- Algunas curas mayores pueden requerir **partes de criaturas raras** como ingrediente, lo que conecta la curación con la caza y la exploración.
- Las curas mayores son **ganchos de quest**: recuperar un brazo puede convertirse en un arco personal generado por la IA.
- Alternativa intermedia: **prótesis** artesanales (mano de hierro, pata de palo, parche) que recuperan parte de la función sin curar la herida. Una prótesis encantada puede ser un objeto mágico en sí.
- Balance: la curación no debe alcanzar el ritmo de un jugador imprudente. Las heridas siguen siendo una amenaza real.

## 11. Magia

- La **magia activa** (lanzar hechizos) es **escasa**: cosa de expertos y maestros hechiceros, no algo cotidiano ni al alcance de todos.
- **Pocos y lejos:** los maestros hechiceros son contados, viven en lugares remotos (torres, monasterios, bosques antiguos) y cada uno tiene personalidad, agenda e intereses propios.
- **Toda magia tiene un precio:** años de vida, cordura, deudas, favores. Nada es gratis.
- **Percepción social:** la gente común teme, venera o persigue a los hechiceros. Eso genera facciones y conflictos (por ejemplo, una orden religiosa que caza brujas).
- **Restricción para la IA:** las reglas de rareza de los hechiceros van en el contexto del LLM y se validan en el motor, para evitar que la IA llene el mundo de magos.

## 12. Objetos y armas mágicas

- Son la única vía de acceso del héroe a la magia. Se consiguen con el tiempo: botín, recompensas de quests, herencias, pactos.
- **Cada objeto tiene historia:** la IA genera su origen, quién lo forjó, a quién perteneció, y lo registra en el canon. Puede vincularse con leyendas de la crónica del mundo.
- **Poderes con matices:** pueden tener efectos secundarios, condiciones de uso o un precio (una espada que da fuerza pero atrae criaturas, un amuleto que exige algo a cambio).
- **Otros los quieren:** un objeto famoso atrae ladrones, coleccionistas, facciones o a su antiguo dueño. Es un generador natural de conflictos.
- **Compensan la edad y las heridas:** un objeto puede suplir la fuerza perdida o una prótesis encantada puede reemplazar un miembro. Así el equipo mágico se vuelve parte de la estrategia para prolongar la vida de héroe.
- Se pueden perder, robar o romper, igual que el resto del equipo.

## 13. Criaturas y monturas

- Las **criaturas fantásticas del imaginario medieval son parte normal del mundo**, conviviendo con la fauna real (lobos, osos, jabalíes, ciervos).
- **Todas son bestias, ninguna es inteligente.** No hablan, no negocian ni tienen sociedades. Los únicos interlocutores del héroe son humanos.
- **Temperamentos variados:** no todas son agresivas.
  - **Depredadoras:** cazan activamente (por ejemplo, huargos, arañas gigantes, wyverns).
  - **Territoriales:** atacan si se invade su espacio (por ejemplo, trolls, basiliscos, grifos en época de cría).
  - **Pacíficas:** huyen o ignoran al jugador (por ejemplo, ciervos blancos, unicornios, hipogrifos salvajes, grandes herbívoros).
- **Ecosistema por bioma:** el bestiario del catálogo define, para cada criatura, el bioma, la rareza, el temperamento, la dieta, los hábitos (diurna, nocturna, migratoria) y sus debilidades. Los depredadores siguen a sus presas, y matar demasiadas presas puede alterar una zona.
- **Escala de rareza:**
  - **Comunes:** parte del paisaje cotidiano.
  - **Poco comunes:** amenazas serias o hallazgos valiosos para una región.
  - **Legendarias:** pocas en el mundo, capaces de sostener un arco entero (por ejemplo, dragones).
- **Las pacíficas también generan historias:** cazadores furtivos que persiguen un unicornio, aldeas que dependen de una manada, un animal sagrado para una orden religiosa. Proteger o cazar se vuelve un dilema moral.
- **Impacto en la sociedad:** aldeas con empalizadas y vigías, oficios ligados a las criaturas (cazadores de monstruos, tramperos, comerciantes de partes), supersticiones y rutas peligrosas.
- **Base del hilo conductor:** las criaturas legendarias son candidatas naturales para anclas narrativas.
- **Monturas y animales domésticos: solo animales reales** (caballos, mulas, perros). Las criaturas fantásticas no se doman ni se montan.
- **Implementación:** el comportamiento de las criaturas lo maneja la IA clásica del motor (árboles de comportamiento, máquinas de estados), no el LLM. El LLM solo interviene en lo narrativo: rumores, quests, leyendas. Esto reduce costo y latencia.

## 14. Diálogo con los NPC

- **Texto libre:** el jugador escribe lo que quiere decir.
- **Rol prefijado:** cuando la IA crea un NPC, le asigna un rol y un objetivo que delimitan de qué puede hablar, qué sabe y qué puede hacer. El NPC siempre lleva la conversación hacia lo que le corresponde.
  - Ejemplo: un herrero que puede venderle un escudo al héroe. Si el jugador le pregunta dónde encontrar un unicornio, responde algo como "La verdad no lo sé, estuve toda la semana trabajando en este hermoso escudo".
- **Ficha del NPC** (generada una vez por la IA y guardada en el canon):
  - Identidad: nombre, oficio, edad, personalidad, forma de hablar.
  - Rol y objetivo en la conversación (vender, informar, pedir ayuda, engañar, dar un quest).
  - **Conocimiento de su rol:** lista cerrada de hechos que el NPC sabe y comparte con naturalidad (rumores locales, datos de su oficio).
  - **Fragmentos ocultos:** ver sección 15.
  - **Acciones permitidas:** lo que puede ofrecer o hacer (vender ciertos objetos, dar un quest, indicar un camino).
  - Actitud hacia el héroe (confianza, miedo, admiración), que cambia con la reputación y la historia compartida.
- **Desvío natural:** cuando el jugador pregunta algo fuera del rol, el NPC responde en personaje y vuelve a su tema. Puede derivar a otro NPC ("preguntale al cazador de la taberna"), lo que empuja la exploración.
- **Salida estructurada:** en cada turno el LLM devuelve el texto de la respuesta y una acción para el motor (por ejemplo, ofrecer venta del escudo, revelar el fragmento X, terminar la conversación). El motor valida la acción contra la ficha: el LLM no puede inventar objetos, precios ni información que el NPC no tenga.
- **Robustez:** el NPC se mantiene en personaje ante intentos de romper el juego (pedirle que olvide sus instrucciones, preguntas fuera de la época).
- **Memoria por NPC:** cada NPC recuerda las conversaciones anteriores con el héroe y lo trata en consecuencia.
- **Niveles de NPC (costo):**
  - **De fondo:** líneas breves, sin conversación libre o con un modelo pequeño.
  - **Funcionales:** comerciantes, posaderos, guardias. Conversación libre acotada a su oficio.
  - **Narrativos:** personajes clave del hilo conductor. Conversación más rica, modelo más capaz.

## 15. Fragmentos ocultos de la trama

- Los NPC pueden tener **fragmentos de información del hilo conductor ajenos a su rol**: algo que saben, que escucharon o que se rumorea.
- **Nunca los revelan por iniciativa propia.** Solo los cuentan si el jugador pregunta **exactamente sobre ese tema**.
  - Ejemplo: un mendigo de la plaza sabe cómo matar al dragón. Si el jugador le pregunta "¿sabés algo del dragón?", no lo revela. Si le pregunta "¿sabés cómo matar al dragón?", cuenta lo que sabe.
- Genera aleatoriedad y sorpresa: cualquier NPC, por humilde que sea, puede tener una pieza clave.
- **Estructura de un fragmento:**
  - Arco al que pertenece.
  - **Tema preciso:** sujeto + aspecto (por ejemplo, dragón + cómo matarlo; traidor + identidad; reliquia + ubicación).
  - Contenido.
  - **Fuente:** lo vio, lo escuchó de alguien concreto, o es un rumor ("dicen que…").
  - **Veracidad:** verdadero o falso (solo los rumores pueden ser falsos).
- **Implementación clave:** el fragmento **no se incluye en el contexto del LLM** hasta que el jugador hace la pregunta correcta. En cada turno, un paso previo (clasificador o LLM juez) compara la pregunta con el tema del fragmento; solo si coinciden, el fragmento se inyecta y el NPC puede contarlo. Así el NPC no puede filtrarlo por accidente, porque literalmente no lo "sabe" hasta ese momento.
- **Descubrible, no solo por fuerza bruta:** el director reparte pistas sobre quién podría saber qué ("el viejo mendigo dice que peleó en la última guerra contra la bestia"). Así preguntar bien es una deducción y no solo probar suerte con cada NPC.
- **Diario del héroe:** los fragmentos descubiertos se registran automáticamente en un diario, indicando la fuente (visto, escuchado, rumor), para que el jugador pueda reconstruir la trama y sopesar qué creer.
- **Distribución:** el director reparte los fragmentos de cada arco entre NPC de distintos lugares, priorizando zonas cercanas a las anclas y caminos que el jugador probablemente recorra.

### Rumores falsos

- **Solo los rumores ("dicen que…") pueden ser falsos.** Lo que un NPC vio con sus ojos o escuchó de una fuente concreta es siempre verdadero.
- La probabilidad de que un rumor sea falso es un **parámetro configurable** (ver sección 16).
- **La falsedad la decide el motor, no el LLM:** al crear el fragmento, el motor tira el dado (con la semilla de la partida) y marca el fragmento como falso. Luego la IA genera un contenido plausible pero equivocado. Los LLM son malos generando azar, y así el resultado es reproducible y controlable.
- Un rumor falso debe ser **contradecible**: otros fragmentos verdaderos del mismo tema permiten detectarlo contrastando fuentes.
- El canon guarda la verdad completa, para que la IA nunca confunda un rumor falso con un hecho del mundo.

### Campos nuevos de la ficha y del fragmento (aprobado el 6 de diciembre de 2026, PoC T82)

Surgen de la PoC conversacional (`docs/poc-conversacional.md`). No cambian lo anterior: agregan a la ficha y al fragmento los campos que la PoC necesitó.

- **Ficha del NPC (sección 14), campos nuevos:**
  - descripción de apariencia generada desde la receta (humanario 5.6), que el LLM no puede contradecir;
  - líneas de respaldo neutras en personaje, para cuando una respuesta falla dos veces la validación;
  - derivaciones con condición: un NPC puede derivar a otro solo después de que se habilitó cierto fragmento (por ejemplo, el barón deriva al mendigo solo después de contar la pista);
  - el trato según el rango y la actitud los calcula el motor; el LLM solo sugiere un cambio de −1, 0 o +1.
- **Fragmento (esta sección), campos nuevos:**
  - **señales:** entidades y palabras clave de su contenido. Si una respuesta de un NPC que no tiene el fragmento habilitado contiene una señal, el motor la rechaza;
  - **texto para el diario;**
  - **exentos:** NPC para los que el fragmento no es secreto (por ejemplo, el propio mendigo sabe que peleó en la guerra);
  - **tipo:** hecho o pista del director. Una pista indica a qué NPC lleva;
  - **variante falsa** de los rumores: el motor tira al crear el fragmento y la IA escribe solo la versión que salió.
- **Clasificador:** recibe solo sujeto y aspecto de los fragmentos del NPC que aún no se habilitaron, nunca su contenido.

### Decidido el 6 de diciembre de 2026 (PoC T82)

- **Los fragmentos de cada NPC no cambian durante la partida.** Qué fragmentos tiene, su contenido y si un rumor es verdadero o falso se deciden una sola vez. Si cambiaran, se podría sacarle toda la información a un mismo NPC. Un fragmento que ya se habilitó sigue habilitado en las conversaciones siguientes con ese NPC (memoria por NPC, sección 14).
- **Una pregunta por un método para matar cuenta como preguntar por el aspecto "cómo matarlo"**, aunque el método sea anacrónico (por ejemplo, "¿por qué no le disparan con un rifle?").
- **Límite de insistencia:** en una conversación, un NPC no puede repetir la misma acción de ofrecer venta, dar quest o derivar en más de la mitad de sus respuestas. El motor quita la acción de las permitidas en ese turno. Es un parámetro de ajuste (`insistence.max_share`, 0,5 por defecto).
- **Fragmento preguntado pero no contado:** si el jugador hizo la pregunta exacta pero la respuesta falló (salió la línea de respaldo), el fragmento queda habilitado. Fuera de ese turno no está en el contexto del NPC, que lo cuenta cuando el jugador vuelve al sujeto, sin repetir el aspecto ("¿y lo del dragón?").
- **Pistas del director:** una pista puede ser falsa solo si existe otra pista verdadera que lleve al mismo NPC. Si la tirada la hace falsa y no hay otra, el motor la mantiene verdadera, para que la cadena de deducción no se corte.
- **Texto en vivo:** la respuesta se muestra oración por oración, después de pasar los controles de texto. Si la acción resulta inválida al final, el texto se reemplaza por el reintento o la línea de respaldo.
- **Trato según el rango:** el NPC usa el trato formal ("vuestra merced") cuando el héroe lo supera por **2 o más puntos** en la escala 0–10 del humanario. Es un parámetro (`register.formal_rank_gap`). El registro está en `docs/arquitectura-tecnica.md`, sección 15.

## 16. Parámetros configurables

- **Principio general:** todos los aspectos generales de comportamiento del juego se definen como **parámetros** (probabilidades, frecuencias, tasas, rangos) en un archivo de configuración, no en el código. Así las dinámicas se afinan tocando valores, sin reprogramar.
- **Lo que decide el motor vs. lo que decide la IA:** los parámetros los aplica siempre el motor, con tiradas basadas en la semilla. La IA recibe el resultado ya decidido y lo narra. Nunca se le pide al LLM que "decida con un 30 % de probabilidad".
- **Ejemplos de parámetros** (valores iniciales ilustrativos, a ajustar con pruebas):
  - **Mundo:** densidad de aldeas por km², frecuencia de ruinas, densidad de lugares de poder.
  - **Criaturas:** frecuencia por rareza (común / poco común / legendaria), proporción por temperamento, por bioma.
  - **Magia:** cantidad de maestros hechiceros por región, probabilidad de objeto mágico en botín.
  - **Narrativa:** fragmentos por arco, probabilidad de que un NPC tenga un fragmento, **probabilidad de que un rumor sea falso** (por ejemplo, 0,3), pesos de cada tipo de arco, duración del salto de tiempo entre eras.
  - **Duración de la vida:** edad inicial, años por era, cantidad esperada de eras, ritmo de envejecimiento.
  - **NPC:** proporción de NPC de fondo / funcionales / narrativos, ritmo de cambio de actitud hacia el héroe.
  - **Compañeros:** máximo simultáneo, ritmo de cambio de lealtad, probabilidad de arco personal.
  - **Héroe:** curva de envejecimiento (pérdida física y ganancia de experiencia por año), probabilidad y gravedad de heridas por derrota.
  - **Curación:** disponibilidad de curas por nivel, costos, tiempo de reposo.
- **Ventajas:**
  - **Ajuste fino** del balance sin tocar código.
  - **Presets** (modos de juego o dificultad) como conjuntos de parámetros: por ejemplo, un modo "crónica dura" con más rumores falsos y heridas más graves.
  - **Reproducibilidad:** cada partida guarda la semilla y la versión de configuración con la que se creó.
  - **Iteración rápida** durante el desarrollo: recarga de parámetros en caliente para probar cambios.

## 17. Finales y legado

- **Muerte por vejez:** final natural de una vida completa.
- **Retiro:** cuando las heridas acumuladas impiden seguir siendo un héroe, el jugador decide retirarse. La decisión es del jugador; el juego puede sugerirla a través del mundo (menos pedidos de ayuda, NPC que dudan de él).
- En ambos casos, la IA escribe la **crónica de su vida**: qué hizo, a quién salvó, qué dejó roto y cómo lo recuerda el reino.
- El mundo es infinito, pero la historia es finita como la vida del personaje.
- **Nueva partida, opcional en el mismo mundo:** al terminar una vida, el jugador elige entre un mundo nuevo o el mismo mundo **siglos después**. En ese caso, el héroe anterior es una leyenda: los NPC lo mencionan, sus hazañas aparecen en la crónica y sus objetos pueden ser reliquias por encontrar.

## Pendiente para la sesión de arquitectura

Puntos técnicos que surgieron del diseño y que la arquitectura debe resolver:

- Motor 3D web para gráficos realistas en tercera persona, con generación procedural por chunks.
- Infraestructura del LLM: modelos por nivel de NPC, salida estructurada, latencia y costo, pre-generación.
- Almacenamiento del canon, la crónica jerárquica, la memoria por NPC y el diario del héroe.
- Sistema de anclas narrativas integrado al generador procedural.
- Clasificador de preguntas para revelar fragmentos ocultos.
- Validación de las acciones de la IA contra las fichas y el catálogo.
- Archivo de parámetros configurables, presets y recarga en caliente.
- Guardado único automático (ironman) y persistencia de mundos para el modo legado.
