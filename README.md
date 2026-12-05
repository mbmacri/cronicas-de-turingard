# Crónicas de Turingard

Aventura medieval de fantasía para un solo jugador, en un mundo infinito generado proceduralmente, donde un LLM convierte el mundo en historias: personajes, misiones y una cadena de eras. El héroe vive una sola vida: envejece, acumula heridas y gloria, y su historia termina cuando muere de viejo o decide retirarse.

> Estado: **en desarrollo temprano**. Todavía no es jugable.

## Cómo está hecho

- **Cerebro en Python** (`brain/`): generación del mundo, reglas, estado del juego e IA narrativa. Es la única fuente de verdad y funciona sin gráficos.
- **Cliente en Godot 4** (`client/`): render en tercera persona, controles y acción en tiempo real.
- **Tu propio LLM:** el jugador configura su clave de Anthropic u OpenAI, o usa un modelo local compatible con la API de OpenAI.

Diseño y arquitectura (en español) en [`docs/`](docs/).

## Desarrollo

Requiere [uv](https://docs.astral.sh/uv/) y Python 3.13 o superior.

```
cd brain
uv sync
uv run pytest
```

Las reglas para contribuir (personas y agentes de IA) están en [`AGENTS.md`](AGENTS.md).

## Licencia

[MIT](LICENSE).
