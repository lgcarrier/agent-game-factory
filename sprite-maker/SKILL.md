---
name: sprite-maker
description: Generate and postprocess 2D game sprites, animation sheets, transparent PNG frames, GIF previews, map props, prop packs, layered raster map previews, and collision or zone metadata. Use when Codex should create game-ready 2D visual assets with built-in image_gen, then run local deterministic cleanup for chroma-key removal, grid slicing, frame alignment, prop extraction, alpha validation, manifests, or preview composition.
---

# Sprite Maker

Sprite Maker is an image-generation-first workflow for practical 2D game assets. Use built-in `image_gen` for creative art, then use the bundled script only for deterministic post-processing and validation.

## Workflow

1. Decide the smallest useful asset bundle.
   - Single sprite or prop: one generated image on a flat chroma-key background.
   - Animation sheet: one generated grid sheet, then split into transparent frames and GIFs.
   - Prop pack: one generated grid of small static props, then extract each cell.
   - Layered map: generated base map plus separate props, placement JSON, collision/zones JSON, and a flattened preview.

2. Write the image prompt manually.
   - Read `references/prompting.md` for prompt patterns, reference-image rules, grid wording, and map prop wording.
   - Require a perfectly flat solid chroma-key background for sprites and props, usually `#FF00FF`.
   - Require exact grid shape, no grid lines, no text, consistent scale, and generous margins.

3. Generate visual art with built-in `image_gen`.
   - If a local reference image must be preserved, make it visible in context first with `view_image`.
   - For project-bound assets, copy the selected generated image into the workspace before processing.

4. Run deterministic processing.
   - Use `scripts/sprite_maker.py process-sprite` for sheets and single sprites.
   - Use `scripts/sprite_maker.py extract-prop-pack` for prop packs.
   - Use `scripts/sprite_maker.py compose-preview` for layered map previews.
   - Use `scripts/sprite_maker.py inspect-image` for quick alpha, size, and edge checks.

5. Validate and iterate.
   - Read `references/qc.md` for acceptance checks and regeneration triggers.
   - Regenerate when the creative output is wrong. Reprocess only when cleanup, scale, crop, or alignment settings are wrong.

## Script Usage

Prefer Codex's bundled Python runtime when available:

```bash
/Users/lgcarrier/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 \
  /path/to/sprite-maker/scripts/sprite_maker.py smoke-test
```

The script will also try to relaunch itself with that bundled Python if the current interpreter is missing Pillow.

Process a 2x2 sheet:

```bash
python /path/to/sprite-maker/scripts/sprite_maker.py process-sprite \
  --input assets/raw/hero-idle.png \
  --output-dir assets/sprites/hero-idle \
  --rows 2 \
  --cols 2 \
  --shared-scale \
  --align bottom \
  --reject-edge-touch
```

Process a 4-direction walk sheet:

```bash
python /path/to/sprite-maker/scripts/sprite_maker.py process-sprite \
  --input assets/raw/hero-walk.png \
  --output-dir assets/sprites/hero-walk \
  --rows 4 \
  --cols 4 \
  --direction-rows down,left,right,up \
  --cell-size 96 \
  --shared-scale \
  --align bottom \
  --reject-edge-touch
```

Extract a prop pack:

```bash
python /path/to/sprite-maker/scripts/sprite_maker.py extract-prop-pack \
  --input assets/raw/forest-props.png \
  --output-dir assets/props \
  --rows 3 \
  --cols 3 \
  --labels rock,shrub,log,sign,lantern,flowers,stump,crate,grass \
  --reject-edge-touch
```

Compose a layered preview:

```bash
python /path/to/sprite-maker/scripts/sprite_maker.py compose-preview \
  --base assets/maps/shrine-base.png \
  --placements data/shrine-props.json \
  --output assets/maps/shrine-preview.png \
  --report data/shrine-preview-report.json
```

## Output Conventions

For sprite processing, expect `raw.png`, `cleaned.png`, `sheet-transparent.png`, `frames/*.png`, `animation.gif`, and `manifest.json`. When `--direction-rows` is used, expect one strip and one GIF per named row.

For prop packs, expect `assets/props/<label>/prop.png` outputs plus a manifest with accepted cells, rejected cells, crop boxes, edge-touch flags, and warnings.

For layered maps, keep collision and zones as explicit JSON metadata. Do not infer collision from prop image bounds; model blockers around prop bases and walkable routes.

## References

- `references/pipelines.md`: choose sprite, prop, map, and metadata workflows.
- `references/prompting.md`: prompt patterns for image generation.
- `references/qc.md`: quality gates, script settings, and retry rules.
- `scripts/sprite_maker.py`: deterministic local processing CLI.
