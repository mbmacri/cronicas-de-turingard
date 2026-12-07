# Sistema 1 — Atributos, salud y estado

Documento de diseño de sistemas de **Crónicas de Turingard** (etapa 1 del plan, tarea **T95**). Estado: **borrador para aprobar** (7 de diciembre de 2026). Usa los términos de `docs/glosario.md` (PR #15).

## 1. Propósito

Que el cuerpo del héroe cuente su vida: fuerte y rápido de joven, más lento pero más sabio de viejo, marcado por sus heridas. Que dos héroes de la misma edad se distingan por lo que hicieron (su pericia), no por una tirada inicial. Y que todo eso se pueda calcular igual con Godot o sin él.

## 2. Reglas

### 2.1 Atributos calculados, no guardados

- Todo `Being` tiene tres `Attributes`: `strength` (fuerza), `agility` (agilidad) y `endurance` (aguante). Son **enteros de 0 a 100**.
- **No se guardan ni se tiran al crear el personaje.** Se calculan cada vez a partir de:
  - **`Character` (héroe y PNJ):** la curva humana según la **edad del cuerpo** (sección 2.2), igual para todos los humanos.
  - **`Beast`:** los valores base de su `SpeciesDef` más una **variación individual** que el `Engine` tira con semilla al aparecer la bestia (un lobo algo más fuerte, otro más lento). Las bestias no envejecen.
  - **Ajustes con causa**, que se suman al valor: heridas (sistema 4), prótesis, peso del equipo (sección 2.5) y `Relic` (sistemas 3 y 6). Cada ajuste guarda su causa para mostrarla y narrarla.
- El resultado se recorta a 0–100.
- La escala no mide el tamaño: un dragón y un lobo pueden tener la misma `strength`. El tamaño pesa a través de la salud base (2.4) y del daño de sus ataques (sistema 2).

### 2.2 Edad

- Cada `Character` tiene una fecha de nacimiento en el calendario del mundo (sistema 9) y un contador `extra_years`.
- **Edad del cuerpo** = edad según el calendario + `extra_years`.
- `extra_years` crece cuando el héroe **paga años de vida** a una `Relic` o a un `Archmage` (dinámica §11 y §12). El héroe envejece de golpe: pierde fuerza y se ve más viejo, aunque el calendario no haya cambiado.
- La curva de atributos es **continua, año a año**. No hay escalones.
- `LifeStage` (`youth`, `maturity`, `old_age`) se deriva de la edad del cuerpo con umbrales que son `Param`. Sirve para la narrativa, los arcos (dinámica §8) y para nombrar los topes de pericia. No cambia los atributos por sí solo.
- La edad avanza sobre todo con los `TimeSkip` entre eras, pero la regla vale para cualquier paso del tiempo.

### 2.3 Pericia (`Skill`)

- Lo único que crece y se guarda es la **pericia**: un valor de 0 a 100 por familia (familias de armas, escudo, montar y las que definan los sistemas 3 y 7).
- **Cómo crece** se define en el sistema 7 (progresión).
- **Ventajas de la vejez:** las paradas más amplias, los críticos en puntos débiles, la mejor puntería y la "lectura" de los ataques **salen de la pericia** (sistema 2). La **edad del cuerpo pone un tope**: la pericia efectiva es `min(pericia, tope(edad))`. Un joven que pelea mucho no "lee" como un veterano.
- Supuesto, a confirmar en el sistema 7: la pericia acumulada se guarda aunque pase el tope, y queda disponible cuando la edad sube el tope.

### 2.4 Salud

- Todo `Being` con combate tiene **`health`** (salud general) y **daño acumulado por `BodyPart`**.
- `health` máxima = salud base × factor de `endurance`. La salud base es un `Param` para los humanos y un campo del `SpeciesDef` para las bestias.
- Un golpe resta `health` y suma daño a la parte del cuerpo alcanzada.
- **`health` en 0 = derrota.** El héroe nunca muere en combate (dinámica §9). El daño por parte decide dónde cae la herida y qué tan grave es (sistema 4). Si una bestia o un PNJ en 0 mueren, se definirá en el sistema 2.
- Las partes con salud propia de las bestias (la cabeza del dragón, contenido modular §5) usan el mismo campo: una parte puede romperse antes de que la `health` general llegue a 0.
- Supuesto: el daño por parte se acumula durante un combate. Al terminar, el sistema 4 lo convierte en heridas y se pone en cero.
- Fuera del combate, la `health` se recupera con el tiempo y el descanso, a una tasa `Param`. Las heridas no se curan así (sistema 4).

### 2.5 Aguante de combate (`Stamina`)

- **Por ahora solo hay `stamina` de combate** (decidido el 7 de diciembre de 2026): se gasta al golpear, esquivar, bloquear y correr, y vuelve en segundos.
- Su máximo y su recuperación salen de `endurance`, y bajan si el héroe va sobrecargado.
- No hay cansancio de largo plazo, hambre ni sed. Se puede revisar con el sistema 9 (tiempo y viaje).
- La `stamina` no se guarda: fuera del combate se considera llena.

### 2.6 Peso del equipo

- La carga es la suma del peso del `Gear` que lleva puesto o en la mano. El inventario se define en el sistema 6.
- La capacidad de carga sale de `strength`. Por encima de esa capacidad, la carga resta `agility` y baja el máximo de `stamina`, en proporción al exceso.
- El peso de cada objeto se define en el sistema 3.

### 2.7 Casos borde

- **Niños:** los `Npc` niños no tienen `health` de combate. Ningún sistema puede tomarlos como objetivo (humanario, regla 7). Un test lo verifica.
- **Atributo en 0:** es posible, por ejemplo con edad muy avanzada y heridas graves. No significa muerte: el héroe apenas puede pelear, y eso empuja al retiro (dinámica §17).
- **Muerte por vejez:** la regla y el momento quedan pendientes (sección 9).
- **Ajustes que se contradicen** (una herida baja la fuerza y una `Relic` la sube): se suman todos y después se recorta a 0–100.

## 3. Modelo de datos

### 3.1 `Def`

**`SpeciesDef`**, en la faceta `combat`:

```yaml
# content/core/species/wolf/combat.yaml (fragmento)
attributes: { strength: 45, agility: 70, endurance: 55 }   # base de la especie, 0–100
variation: 0.15        # opcional; si falta, usa el Param beast.variation
health_base: 60
stamina_base: 80
parts:                 # el detalle de las partes se define en el sistema 2
  - { id: head, bone: head }
```

**`ProfileDef`:** no agrega atributos, porque los PNJ usan la curva humana. La pericia inicial de cada perfil (un soldado sabe usar la lanza; un escriba, no) se define en el sistema 7. Los perfiles de niños se marcan para no recibir `health` de combate.

### 3.2 Estado de cada instancia

```yaml
# Hero (también Npc, salvo extra_years, que casi siempre es 0)
born_on: "0412-04-12"        # calendario del mundo (sistema 9)
extra_years: 3               # años de vida pagados
health: 82
part_damage: { arm_r: 12, torso: 5 }
skills: { sword: 34, shield: 20, riding: 10 }
# Los atributos no se guardan: se calculan.
```

```yaml
# Beast
species: core:species.wolf
variation: { strength: 4, agility: -2, endurance: 0 }   # tirada con semilla al aparecer
health: 60
part_damage: {}
```

- Los **ajustes con causa** no se guardan aparte: se derivan de su fuente (heridas, equipo puesto, reliquias), que ya está en el estado. Así no pueden quedar desincronizados.
- La variación de una bestia se puede regenerar desde la semilla (`derive_seed(world, beast_id, "attributes")`). Se guarda solo si la bestia persiste, como una `Legendary`.

## 4. Fórmula abstracta

Todo en enteros, para que dé igual en macOS y Windows (arquitectura §13.8). Las curvas son tablas de puntos con interpolación lineal entera.

```
body_age        = calendar_age(born_on, now) + extra_years

base(a)         = human_curve[a](body_age)                    # Character
                | species.attributes[a] + variation[a]        # Beast

attribute(a)    = clamp(base(a) + Σ adjustments[a], 0, 100)

load_excess     = max(0, load - carry_capacity(strength))
agility        -= load_penalty_agility(load_excess)           # antes del clamp

max_health      = health_base × endurance_factor(endurance) / 100
max_stamina     = (stamina_base × endurance_factor(endurance) / 100) - load_penalty_stamina(load_excess)

skill_eff(f)    = min(skills[f], skill_cap(body_age))
```

`calculate(being, now) -> Vitals` devuelve todo esto. Es la entrada del combate abstracto (sistema 2) y de lo que se le manda a Godot.

## 5. Tiempo real

- **Cerebro → Godot:** `hero.update` (y el mensaje que hace aparecer a cada ser) lleva los valores ya calculados: atributos, `max_health`, `health`, `max_stamina`, recuperación de `stamina`, pericia efectiva, carga y el valor de edad para los morphs (`age_value`, el mismo de `simulation/appearance.py`). Godot no calcula reglas.
- **Godot resuelve** el gasto y la recuperación de `stamina` y la `health` golpe a golpe durante el combate.
- **Godot → cerebro:** al terminar, `combat.result` informa la `health` final y el daño por parte (el formato completo, en el sistema 2). El cerebro vuelve a ser la fuente de verdad.
- Los mensajes nuevos se definen primero en `brain/protocol/`, cuando se implemente.

## 6. Parámetros

Valores iniciales solo ilustrativos.

| `Param` | Significado | Ejemplo |
|---|---|---|
| `human.attribute_curve.<a>` | Tabla edad del cuerpo → valor base de cada atributo humano | fuerza: 16→60, 25→80, 40→70, 60→45, 75→30 |
| `life_stage.thresholds` | Edades del cuerpo donde empiezan `maturity` y `old_age` | 30, 55 |
| `skill.cap_curve` | Tabla edad del cuerpo → tope de pericia | 16→40, 30→75, 50→100 |
| `human.health_base` | Salud base de un humano | 100 |
| `human.stamina_base` | Aguante base de un humano | 100 |
| `vitals.endurance_factor` | Tabla `endurance` → % de salud y aguante máximos | 0→50, 50→100, 100→150 |
| `stamina.regen` | Recuperación de `stamina` por segundo, según `endurance` | 10–25 |
| `health.rest_recovery` | Salud recuperada por hora de descanso | 5 |
| `load.capacity_curve` | Tabla `strength` → carga en kg sin penalización | 50→25 kg |
| `load.penalty_agility`, `load.penalty_stamina` | Penalización por cada kg de exceso | 1 por kg |
| `beast.variation` | Variación individual máxima de las bestias (±) | 0,10 |
| `attribute.word_bands` | Umbrales para describir un atributo en palabras | 20, 40, 60, 80 |

## 7. Relación con otros sistemas

| Sistema | Lee de él | Le entrega |
|---|---|---|
| 2. Combate | — | Atributos, `health`, `stamina`, pericia efectiva; recibe el daño por parte |
| 3. Armas y equipo | Peso y ajustes del `Gear` | Capacidad de carga |
| 4. Heridas | Ajustes y bloqueos de cada herida | Daño por parte al terminar un combate |
| 6. Objetos | Ajustes de las `Relic` y de los consumibles | — |
| 7. Progresión | Crecimiento de la pericia; pericia inicial por perfil | Tope de pericia por edad |
| 9. Tiempo y viaje | Calendario, descanso | Edad del cuerpo |
| Apariencia (`appearance.py`) | — | Edad para los morphs y las canas |
| Finales (dinámica §17) | — | Señales para sugerir el retiro |

## 8. Qué ve el jugador y qué recibe la IA

**Jugador** (decidido el 7 de diciembre de 2026):

- Barras de `health` y `stamina`, sin números.
- En la hoja del héroe, los atributos **en palabras**, según `attribute.word_bands` ("fuerte", "ya no tan ágil"). Los textos van en `locales/`.
- Cada penalización con su causa ("costillas mal soldadas", "cota de malla pesada").
- La pericia también en palabras. El detalle se define en el sistema 7.

**IA:** recibe la edad en años, la `LifeStage`, los atributos en palabras (nunca números, para que no los repita), las heridas y prótesis visibles y los cambios desde la última era ("perdió fuerza, ganó lectura del combate"). Con eso narra el paso del tiempo y los PNJ comentan lo que ven (dinámica §9).

## 9. Decisiones y pendientes

### Decisiones (7 de diciembre de 2026)

1. **No hay atributos guardados.** `strength`, `agility` y `endurance` se calculan a partir de la edad del cuerpo, las heridas y el equipo. Solo la pericia (`Skill`) crece y se guarda.
2. **Las ventajas de la vejez salen de la pericia, y la edad les pone tope.**
3. **Escala: enteros de 0 a 100.**
4. **Salud mixta:** `health` general (en 0 hay derrota) más daño acumulado por `BodyPart`.
5. **Por ahora solo `stamina` de combate.** Nada de cansancio de largo plazo, hambre ni sed.
6. **El jugador ve** barras sin números, los atributos en palabras y la causa de cada penalización.
7. **Bestias y PNJ usan el mismo modelo que el héroe.** Las bestias parten de los valores de su especie más una variación individual tirada con semilla.
8. **Edad continua** año a año. `LifeStage` solo marca etapas y nombra los topes.
9. **Pagar años de vida** a una `Relic` o a un hechicero suma años a la edad del cuerpo.
10. **El peso del equipo** se compara con `strength`. El exceso baja `agility` y el máximo de `stamina`.
11. **Los niños no tienen salud de combate** y no se los puede atacar.
12. **Términos nuevos en el glosario:** `Skill` y `Stamina`. `Attributes` pasa a ser un valor calculado.

### Pendientes

1. **Muerte por vejez:** cómo y cuándo llega (por ejemplo, una tirada anual desde cierta edad del cuerpo). No está asignada a ningún sistema de la lista.
2. **Nombre técnico de los ajustes con causa:** `Modifier` no entró al glosario. Confirmar si se usa igual en el código o se elige otro.
3. **Estados temporales** (sangrado, aturdimiento, veneno, la parálisis del basilisco): no entró `Condition`. Se proponen para el sistema 2.
4. **Pericia guardada por encima del tope** (supuesto de 2.3): se confirma en el sistema 7.
5. **¿Las bestias envejecen?** Supuesto: no. Un `LegendarySpecimen` viejo se expresaría con su variación.
6. **¿Los humanos tienen variación individual?** Hoy no: dos humanos de la misma edad solo se distinguen por pericia, heridas y equipo.
7. **Cansancio de largo plazo:** revisar con el sistema 9.
8. **Daño por parte que se pone en cero al terminar el combate** (supuesto de 2.4): se confirma en los sistemas 2 y 4.

### Dependencias

Sistemas 2 (partes del cuerpo, derrota, estados temporales), 3 (peso, ajustes del equipo), 4 (qué herida sale y qué ajusta), 7 (crecimiento de la pericia) y 9 (calendario y descanso).
