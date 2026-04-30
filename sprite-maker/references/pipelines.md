# Pipeline Selection

Use the smallest pipeline that produces useful game assets without overbuilding an engine exporter.

## Sprites and Animation Sheets

- Use a single generated image for static props, pickups, icons, and one-frame creatures.
- Use `1x4` for loopable projectiles or simple FX pulses.
- Use `2x2` for idle, attack, hurt, impact, and compact walk cycles.
- Use `2x3` for casting, death, or richer action sequences.
- Use `3x3` for large creature idles or showcase loops where extra motion helps.
- Use `4x4` for top-down four-direction walk sheets. Default row order: down, left, right, up.

For multi-frame actors, process with `--shared-scale` and `--align bottom` unless the asset floats. Use `--align center` for projectiles, explosions, aura loops, and non-grounded effects.

## Bundles

Build bundles as folders of independent processed assets, not one oversized mixed sheet.

- Character bundle: idle, walk or run, attack, hurt.
- Spell bundle: caster cast sheet, projectile loop, impact burst.
- Creature bundle: idle, combat, optional walk or death.
- Map dressing bundle: prop pack for small repeated props, one-by-one props for large or important objects.

## Prop Packs

Use prop packs for small static environmental props that share scale, style, biome, and camera angle. Good candidates include rocks, shrubs, flowers, mushrooms, logs, crates, barrels, sacks, pots, signs, lamps, posts, floor ornaments, and small debris.

Avoid prop packs for buildings, wide gates, wide bridges, trees with broad canopies, hero artifacts, readable statues, animated props, or objects that need exact collision alignment. Generate those one by one.

Default pack sizes:

- `2x2`: safest for four medium props.
- `3x3`: best default for nine small or medium props.
- `4x4`: only for very simple tiny props with large margins.

## Layered Raster Maps

Use layered raster maps for top-down exploration scenes where props need collision, y-sort, interaction, or later replacement.

Recommended deliverables:

- `assets/maps/<name>-base.png`: ground-only generated terrain.
- `assets/props/<label>/prop.png`: transparent generated props.
- `data/<name>-props.json`: prop placements using center-bottom anchors.
- `data/<name>-collision.json`: explicit blockers and walk bounds.
- `data/<name>-zones.json`: encounter, exit, dialogue, rest, or trigger zones.
- `assets/maps/<name>-preview.png`: flattened preview for QA.

Render order:

```text
base map
ground effects or zone hints
y-sorted props and actors
foreground overlays
debug collision
HUD
```

Do not ship only a fully baked map when gameplay needs actors to walk behind props, collide with prop bases, or interact with objects.

## Engine Integration

For v1, produce reusable PNG and JSON artifacts that project code can load. Preserve the target game's existing schema when one exists.

Do not claim a complete Godot, Tiled, LDtk, Unity, or Phaser exporter unless the implementation actually writes that engine's files and verifies them in the target project.
