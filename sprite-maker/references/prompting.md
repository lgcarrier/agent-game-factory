# Prompting

Write prompts manually. Scripts should not create creative prompts.

## Global Sprite Rules

Include these constraints for sprites, sheets, and props:

- Background is one perfectly flat solid chroma-key color, usually `#FF00FF`.
- No gradients, shadows, texture, floor plane, or lighting variation in the background.
- No text, labels, UI, watermark, speech bubbles, numbers, arrows, borders, or grid lines.
- The subject is fully visible and centered with generous margin.
- No body part, weapon, tail, wing, glow, smoke, spark, or fragment touches a cell edge.
- For sheets, every frame uses the same identity, same approximate bounding box, and same visual scale.

## Sprite Sheet Pattern

```text
Create an exact <ROWS>x<COLS> 2D game animation sprite sheet.
Subject: <subject>.
Style: <style>.
Frame plan in row-major order: <frame descriptions>.
Every cell is the same size. There are no borders or grid lines.
The same subject appears in every cell with the same silhouette scale and same proportions.
Only the pose, action phase, or effect intensity changes.
The entire subject and all effects fit inside each cell with generous flat magenta margin.
Background is 100% solid flat #FF00FF in every cell.
No text, labels, UI, watermark, numbers, arrows, shadows, floor plane, or frame borders.
```

For four-direction walk sheets:

```text
Rows are facing directions: row 1 down, row 2 left, row 3 right, row 4 up.
Columns are walk frames: neutral, left foot forward, neutral, right foot forward.
The character keeps the same outfit, proportions, palette, and pixel scale in all 16 cells.
```

## Style Selection

Choose style from the user request or project context.

- `clean_hd`: clean hand-painted 2D game asset, crisp silhouette, smooth surfaces, low texture noise, no chunky pixels.
- `pixel_inspired`: modern pixel-adjacent game art without heavy dithering or retro chunkiness.
- `retro_pixel`: classic 16-bit or retro JRPG pixel art, only when requested.
- `project_native`: match the existing game's visible art style.

For clean HD map props, explicitly say `Do not make pixel art`.

## Reference Images

When the user provides a reference or asks for consistency with an earlier generated image:

1. Make the image visible in conversation context first. Use `view_image` for local files.
2. Say `use the image just shown as the visual reference`.
3. State what must stay fixed: silhouette family, palette, facial features, costume marks, accessories, materials, and art style.
4. State what may change: pose, direction, animation phase, prop variation, evolution details, or effect intensity.
5. Keep normal grid, margin, no-text, and chroma-key rules.

## Prop Pack Pattern

```text
Create exactly one <ROWS>x<COLS> prop sheet for a top-down 2D game map.
Each cell contains one separate static environmental prop from this row-major list:
1. <prop>
2. <prop>
...
All props share the same biome, palette, camera angle, selected map art style, and approximate scale.
Use clean hand-painted HD 2D game asset style unless another project style is required. Do not make pixel art unless requested.
Each prop is fully visible, centered, and contained within the central 50% to 60% of its cell.
Background is 100% solid flat #FF00FF in every cell.
No text, labels, UI, watermark, numbers, arrows, borders, grid lines, shadows, or floor plane.
```

If a cell should be blank, say `empty magenta cell`.

## Layered Map Base Pattern

```text
Create a top-down 2D game map base.
This is a ground-only base for a layered exploration scene.
Include terrain, paths, water, floors, road markings, ground patterns, and flat anchor pads.
Do not include tall collidable objects, buildings, gates, fences, signs, barrels, trees, NPCs, creatures, UI, text, labels, or watermark.
Leave clear spaces where separate props will be placed later.
Make walkable paths, exits, and zone boundaries easy to trace.
Style: <selected style>.
```

Generate tall objects separately as props so collision, y-sort, and interaction remain editable.
