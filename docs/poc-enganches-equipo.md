# PoC: puntos de enganche y equipo separado del personaje

Rama `poc/equipment-sockets`. Sigue a `docs/poc-personaje-final.md` y a la sección 17 de
`docs/arquitectura-tecnica.md` (estilizado ahora, realista después).

## Problema

La espada estaba modelada dentro de cada héroe, como una pieza más colgada del hueso de la
mano. Con dos versiones del mismo personaje eso no escala:

- el héroe realista tiene otras proporciones (manos más grandes, otra pose de los dedos), así
  que la misma espada queda metida dentro de la mano o flotando;
- cada arma nueva habría que agregarla a cada versión de cada personaje.

## Solución

**Puntos de enganche por modelo y punto de agarre por objeto.** Es el "offset por objeto
respecto del esqueleto" que propusiste, pero puesto del lado del modelo: el objeto se modela
una sola vez y cada versión del personaje dice dónde lo sostiene.

1. **Cada modelo declara sus puntos de enganche** (`sockets`) en el YAML: hueso, posición y
   rotación en pose de reposo, en coordenadas del modelo.

   ```yaml
   sockets:
     grip_r:   {bone: hand_r,    position: [-0.79, 1.442, 0.021]}
     grip_l:   {bone: hand_l,    position: [0.79, 1.442, 0.021]}
     shield_l: {bone: forearm_l, position: [0.6, 1.51, 0.021], rotation: [-90, 0, 0]}
     back:     {bone: chest,     position: [-0.13, 1.48, -0.16], rotation: [90, 30, 0]}
   ```

   El estilizado y el realista usan los mismos nombres y huesos (un test lo exige), pero cada
   uno con sus propios valores.

2. **Cada objeto vive en `catalog/items/`**, modelado con el punto de agarre en el origen,
   la hoja hacia +Z y +Y arriba. Declara:
   - su id de jugabilidad (`item: sword`);
   - su versión (`look: stylized` o `realistic`);
   - dónde puede ir (`slots: [grip_r, back, grip_l]`).

   Hay cuatro: `sword`, `sword_hd`, `shield` y `shield_hd`. Las versiones realistas usan las
   texturas del almacén (acero, cuero y madera de ambientCG).

3. **El generador** exporta cada punto de enganche como un nodo `socket_<nombre>` colgado
   del hueso, y cada objeto como un `.glb` estático en `assets/models/items/`. La metadata
   del modelo lista sus puntos de enganche; la del objeto, su id, su versión y sus `slots`.

4. **Equipar** es agregar el objeto como hijo del punto de enganche. El cerebro solo dice
   "espada en `grip_r`"; el cliente carga la versión del objeto que corresponde a la versión
   del personaje.

## Resultados

En el visor, la misma espada y el mismo escudo en los dos héroes; a la derecha, la espada
colgada en la espalda del realista:

![Equipo en el visor](img/visor-equipo.jpg)

Detalle del agarre: el mismo objeto queda bien empuñado en manos de tamaños distintos.

![Agarre en el visor](img/visor-equipo-agarre.jpg)

En Godot 4.7, los puntos de enganche se importan como `BoneAttachment3D` y siguen la
animación. Se muestran en reposo y en el ataque:

![Equipo en Godot](img/godot-equipo.jpg)

- **Visor:** nueva sección "Equipo" con un botón por objeto y punto de enganche. Al
  equipar un objeto en un punto, se saca de cualquier otro. Por defecto, la espada va en la
  mano derecha.
- **Godot:** `TuringardModel.equip(root, escena, "grip_r")` y `unequip`.
  - `check_import.gd` verifica que cada punto de enganche cuelgue del hueso declarado y que
    los objetos sean estáticos y tengan metadata.
  - `render_shots.gd` acepta `equip=grip_r:res://...sword.glb,...`.
- **Tests:**
  - los puntos de enganche del `.glb` están, en reposo, exactamente donde dice el YAML;
  - todas las versiones de un personaje comparten nombres y huesos de enganche;
  - los objetos son estáticos, tienen el agarre sobre la pieza, existe una versión de cada
    objeto por estilo y es reproducible byte a byte.
- **Cambios en los modelos:** la espada y su variante `sword` salieron de `hero`, `hero_real`
  y `hero_hd`.

## Qué falta / próximos pasos

- **Ajuste fino visual de los puntos.** Hoy los valores se calibran mirando el visor. Se
  podría sumar al visor un modo "editar punto de enganche" con controles de posición y
  rotación que copie el YAML resultante. Encaja con la iteración desde el celular.
- **Poses de mano por objeto.** La mano realista se cierra igual para la espada que para
  nada. Un objeto podría pedir una pose de dedos (`grip: fist | open | shield`), que el
  cliente aplica sobre los huesos de la mano.
- **Más puntos de enganche:** cintura (vaina), cabeza (yelmo), espalda para el escudo.
  También el huargo podría tener uno en el lomo para monturas o alforjas.
- **Armaduras.** Lo que cubre el cuerpo (yelmo, cota) no se resuelve con puntos de enganche:
  sigue el camino de las prendas (`garments`) o de mallas con el mismo esqueleto. Es otra PoC.
