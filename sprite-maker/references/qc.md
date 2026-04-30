# Quality Control

Use processing results as evidence. Do not use script success as proof that the art is good.

## Accept Sprite Sheets When

- The sheet has the requested row and column count.
- The background was removed cleanly and transparent corners are actually transparent.
- All frames belong to the same character, prop, projectile, or effect.
- Frame scale is consistent enough for gameplay.
- No accepted frame has `edge_touch: true`.
- The GIF loops without obvious jumps, missing limbs, scale pops, or background flashes.

## Regenerate When

- The prompt was misunderstood.
- The asset has text, labels, watermarks, UI, borders, or grid lines.
- The subject changes identity between frames.
- A frame is cropped, merged with another cell, or touches a cell edge.
- A prop pack cell contains the wrong prop.
- A map base bakes in tall props that need collision or y-sort.

## Reprocess When

- Chroma-key fringe remains but the art is otherwise good.
- Crops are too tight or too loose.
- Frames are aligned incorrectly.
- Detached debris was kept or removed incorrectly.
- Scale differs because `--shared-scale` was omitted.

Useful adjustments:

- Add `--shared-scale` for animation consistency.
- Use `--align bottom` for grounded actors and props.
- Use `--align center` for projectiles, impacts, and floating FX.
- Use `--component-mode largest` for debris, sparkles, or unwanted edge fragments.
- Use `--component-mode all` for intentional multi-part effects.
- Increase `--component-padding` when crops are too tight.
- Increase `--threshold` or use `--soft-matte --despill` for chroma fringe.

## Layered Map Checks

- Base map dimensions match the game camera or target map size.
- Prop placement JSON parses and every referenced image exists.
- Props use explicit render size and center-bottom anchors unless another anchor is stated.
- Walkable entrances remain open.
- Blockers cover prop bases, not full image silhouettes.
- Encounter, exit, rest, and dialogue zones are reachable.
- Foreground overlays draw after y-sorted props and actors.
- The flattened preview matches the intended in-game render order.

## Inspect Commands

Check a processed transparent sheet:

```bash
python /path/to/sprite-maker/scripts/sprite_maker.py inspect-image \
  --input assets/sprites/hero-walk/sheet-transparent.png \
  --expect-alpha \
  --transparent-corners
```

Check a generated base map size:

```bash
python /path/to/sprite-maker/scripts/sprite_maker.py inspect-image \
  --input assets/maps/shrine-base.png \
  --width 1280 \
  --height 720
```
