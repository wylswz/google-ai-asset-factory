# Prompt catalog

Nano Banana prompts are data, not hard-coded strings. `catalog.json` defines:

- `styleId` / `styleName` / `styleDoc`: the style lock used by the pipeline.
- `presentationSuffix`: framing and studio-lighting rules appended to every prompt.
- `negativePrompt`: constraints to paste as the negative block.
- `categoryDefaults`: per-category height, triangle and texture budgets.
- `assets`: one entry per asset (`id`, `suite`, `category`, `name`, `outputName`, `prompt`, `notes`).

The bundled catalog contains four neutral sample entries so the pipeline works out of the box. Replace them with your own production catalog.

## Usage

```bash
# List asset ids
python3 prompts/prompts.py list

# Build the final positive prompt and negative block for Nano Banana
python3 prompts/prompts.py prompt sample_stone_lantern

# Machine-readable metadata used by the Blender pipeline
python3 prompts/prompts.py catalog sample_stone_lantern

# Print the style suffix and negative block
python3 prompts/prompts.py style
```

Use a different catalog file without editing this repository:

```bash
ASSET_FACTORY_CATALOG=/path/to/my-catalog.json python3 prompts/prompts.py list
```

Unregistered ids still work with the pipeline: they fall back to the `prop` defaults and the `custom` suite. Multi-seed Colab outputs are named `<asset-id>_s<seed>.glb`; single-seed outputs are `<asset-id>.glb`.
