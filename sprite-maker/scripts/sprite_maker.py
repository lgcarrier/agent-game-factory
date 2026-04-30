#!/usr/bin/env python3
"""Deterministic post-processing tools for the sprite-maker skill."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import tempfile
from collections import deque
from pathlib import Path
from typing import Any


def _ensure_pillow() -> None:
    try:
        import PIL  # noqa: F401

        return
    except ModuleNotFoundError as exc:
        if exc.name != "PIL":
            raise

    bundled = (
        Path.home()
        / ".cache"
        / "codex-runtimes"
        / "codex-primary-runtime"
        / "dependencies"
        / "python"
        / "bin"
        / "python3"
    )
    if (
        bundled.exists()
        and not os.environ.get("SPRITE_MAKER_BOOTSTRAPPED")
        and bundled.resolve() != Path(sys.executable).resolve()
    ):
        os.environ["SPRITE_MAKER_BOOTSTRAPPED"] = "1"
        os.execv(str(bundled), [str(bundled)] + sys.argv)

    print(
        "ERROR: sprite_maker.py needs Pillow. Install it with `python -m pip install Pillow`, "
        "or run this script with Codex's bundled Python runtime.",
        file=sys.stderr,
    )
    sys.exit(2)


_ensure_pillow()

from PIL import Image, ImageDraw  # noqa: E402


try:
    RESAMPLE_LANCZOS = Image.Resampling.LANCZOS
except AttributeError:  # pragma: no cover - old Pillow compatibility
    RESAMPLE_LANCZOS = Image.LANCZOS


MAGENTA = (255, 0, 255)
EMPTY_LABELS = {"", "-", "empty", "skip", "none", "blank"}


def parse_color(value: str) -> tuple[int, int, int]:
    raw = value.strip()
    if raw.startswith("#"):
        raw = raw[1:]
    if len(raw) != 6:
        raise ValueError(f"Expected a 6-digit hex color, got {value!r}")
    try:
        return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)
    except ValueError as exc:
        raise ValueError(f"Invalid hex color {value!r}") from exc


def color_distance(rgb: tuple[int, int, int], key: tuple[int, int, int]) -> float:
    return math.sqrt(
        (rgb[0] - key[0]) ** 2 + (rgb[1] - key[1]) ** 2 + (rgb[2] - key[2]) ** 2
    )


def clean_slug(value: str, fallback: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return slug or fallback


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def remove_chroma_key(
    image: Image.Image,
    key: tuple[int, int, int],
    transparent_threshold: int,
    opaque_threshold: int,
    soft_matte: bool,
    despill: bool,
    edge_contract: int,
) -> Image.Image:
    if opaque_threshold <= transparent_threshold:
        opaque_threshold = transparent_threshold + 1

    img = image.convert("RGBA")
    pixels = img.load()
    width, height = img.size
    key_channels = [index for index, channel in enumerate(key) if channel >= 192]
    other_channels = [index for index in range(3) if index not in key_channels]

    for y in range(height):
        for x in range(width):
            r, g, b, a = pixels[x, y]
            if a == 0:
                continue
            rgb = (r, g, b)
            dist = color_distance(rgb, key)
            if dist <= transparent_threshold:
                pixels[x, y] = (r, g, b, 0)
                continue
            if soft_matte and dist < opaque_threshold:
                alpha_scale = (dist - transparent_threshold) / (opaque_threshold - transparent_threshold)
                a = max(0, min(255, round(a * alpha_scale)))
            if despill and key_channels and dist < opaque_threshold * 1.25:
                channels = [r, g, b]
                base = max([channels[i] for i in other_channels] or [min(channels)])
                for idx in key_channels:
                    if channels[idx] > base:
                        channels[idx] = round(base + (channels[idx] - base) * 0.35)
                r, g, b = channels
            pixels[x, y] = (r, g, b, a)

    if edge_contract > 0:
        img = contract_alpha_edges(img, edge_contract)
    return img


def contract_alpha_edges(image: Image.Image, passes: int) -> Image.Image:
    img = image.convert("RGBA")
    for _ in range(passes):
        alpha = img.getchannel("A")
        src = alpha.load()
        remove: list[tuple[int, int]] = []
        width, height = img.size
        for y in range(height):
            for x in range(width):
                if src[x, y] == 0:
                    continue
                for nx, ny in neighbor4(x, y):
                    if nx < 0 or ny < 0 or nx >= width or ny >= height or src[nx, ny] == 0:
                        remove.append((x, y))
                        break
        if not remove:
            break
        pixels = img.load()
        for x, y in remove:
            r, g, b, _a = pixels[x, y]
            pixels[x, y] = (r, g, b, 0)
    return img


def neighbor4(x: int, y: int) -> tuple[tuple[int, int], ...]:
    return ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))


def trim_border(image: Image.Image, amount: int) -> Image.Image:
    if amount <= 0:
        return image
    width, height = image.size
    if width <= amount * 2 or height <= amount * 2:
        return image
    return image.crop((amount, amount, width - amount, height - amount))


def alpha_bbox(image: Image.Image, alpha_threshold: int = 0) -> tuple[int, int, int, int] | None:
    alpha = image.getchannel("A")
    if alpha_threshold <= 0:
        return alpha.getbbox()
    mask = alpha.point(lambda value: 255 if value > alpha_threshold else 0)
    return mask.getbbox()


def bbox_touches_edge(
    bbox: tuple[int, int, int, int] | None,
    width: int,
    height: int,
    margin: int,
) -> bool:
    if bbox is None:
        return False
    left, top, right, bottom = bbox
    return left <= margin or top <= margin or right >= width - margin or bottom >= height - margin


def pad_bbox(
    bbox: tuple[int, int, int, int],
    padding: int,
    width: int,
    height: int,
) -> tuple[int, int, int, int]:
    left, top, right, bottom = bbox
    return (
        max(0, left - padding),
        max(0, top - padding),
        min(width, right + padding),
        min(height, bottom + padding),
    )


def find_components(
    image: Image.Image,
    min_area: int,
    alpha_threshold: int,
) -> list[dict[str, Any]]:
    alpha = image.getchannel("A")
    pixels = alpha.load()
    width, height = image.size
    seen = [[False for _ in range(width)] for _ in range(height)]
    components: list[dict[str, Any]] = []

    for y in range(height):
        for x in range(width):
            if seen[y][x] or pixels[x, y] <= alpha_threshold:
                continue
            queue: deque[tuple[int, int]] = deque([(x, y)])
            seen[y][x] = True
            coords: list[tuple[int, int]] = []
            left = right = x
            top = bottom = y

            while queue:
                cx, cy = queue.popleft()
                coords.append((cx, cy))
                left = min(left, cx)
                right = max(right, cx)
                top = min(top, cy)
                bottom = max(bottom, cy)
                for nx, ny in neighbor4(cx, cy):
                    if (
                        0 <= nx < width
                        and 0 <= ny < height
                        and not seen[ny][nx]
                        and pixels[nx, ny] > alpha_threshold
                    ):
                        seen[ny][nx] = True
                        queue.append((nx, ny))

            if len(coords) >= min_area:
                components.append(
                    {
                        "area": len(coords),
                        "bbox": (left, top, right + 1, bottom + 1),
                        "pixels": coords,
                    }
                )

    components.sort(key=lambda item: item["area"], reverse=True)
    return components


def isolate_component(image: Image.Image, component: dict[str, Any]) -> Image.Image:
    src = image.convert("RGBA")
    out = Image.new("RGBA", src.size, (0, 0, 0, 0))
    src_pixels = src.load()
    out_pixels = out.load()
    for x, y in component["pixels"]:
        out_pixels[x, y] = src_pixels[x, y]
    return out


def iter_grid_cells(
    image: Image.Image,
    rows: int,
    cols: int,
    allow_uneven: bool,
) -> tuple[list[tuple[int, int, tuple[int, int, int, int], Image.Image]], list[str]]:
    width, height = image.size
    warnings: list[str] = []
    if rows <= 0 or cols <= 0:
        raise ValueError("Rows and columns must be positive.")
    if (width % cols or height % rows) and not allow_uneven:
        raise ValueError(
            f"Image size {width}x{height} is not evenly divisible by grid {rows}x{cols}. "
            "Regenerate the sheet or pass --allow-uneven-grid."
        )
    if width % cols or height % rows:
        warnings.append(f"Grid {rows}x{cols} does not evenly divide image size {width}x{height}.")

    cells: list[tuple[int, int, tuple[int, int, int, int], Image.Image]] = []
    for row in range(rows):
        top = round(row * height / rows)
        bottom = round((row + 1) * height / rows)
        for col in range(cols):
            left = round(col * width / cols)
            right = round((col + 1) * width / cols)
            box = (left, top, right, bottom)
            cells.append((row, col, box, image.crop(box)))
    return cells, warnings


def parse_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def frame_labels(rows: int, cols: int, args: argparse.Namespace) -> list[str]:
    explicit = parse_csv(args.labels)
    expected = rows * cols
    if explicit:
        if len(explicit) != expected:
            raise ValueError(f"Expected {expected} labels, got {len(explicit)}.")
        return [clean_slug(label, f"frame-{idx + 1:03d}") for idx, label in enumerate(explicit)]

    direction_rows = parse_csv(args.direction_rows)
    if direction_rows:
        if len(direction_rows) != rows:
            raise ValueError(f"--direction-rows must contain exactly {rows} row names.")
        return [
            f"{clean_slug(direction, f'direction-{row + 1}')}-{col + 1}"
            for row, direction in enumerate(direction_rows)
            for col in range(cols)
        ]

    prefix = clean_slug(args.label_prefix or "frame", "frame")
    return [f"{prefix}-{idx + 1:03d}" for idx in range(expected)]


def scale_into_canvas(
    source: Image.Image,
    cell_size: int,
    scale: float,
    align: str,
) -> tuple[Image.Image, dict[str, Any]]:
    canvas = Image.new("RGBA", (cell_size, cell_size), (0, 0, 0, 0))
    if source.width <= 0 or source.height <= 0 or source.getbbox() is None:
        return canvas, {"output_size": [0, 0], "paste_position": [0, 0]}

    out_w = max(1, min(cell_size, round(source.width * scale)))
    out_h = max(1, min(cell_size, round(source.height * scale)))
    resized = source.resize((out_w, out_h), RESAMPLE_LANCZOS)
    paste_x = (cell_size - out_w) // 2
    if align == "bottom":
        paste_y = cell_size - out_h
    elif align == "feet":
        paste_y = cell_size - out_h - max(0, round(cell_size * 0.04))
    else:
        paste_y = (cell_size - out_h) // 2
    paste_y = max(0, min(cell_size - out_h, paste_y))
    canvas.alpha_composite(resized, (paste_x, paste_y))
    return canvas, {"output_size": [out_w, out_h], "paste_position": [paste_x, paste_y]}


def compose_sheet(frames: list[Image.Image], rows: int, cols: int, cell_size: int) -> Image.Image:
    sheet = Image.new("RGBA", (cols * cell_size, rows * cell_size), (0, 0, 0, 0))
    for index, frame in enumerate(frames):
        row, col = divmod(index, cols)
        sheet.alpha_composite(frame, (col * cell_size, row * cell_size))
    return sheet


def save_gif(frames: list[Image.Image], path: Path, duration: int) -> None:
    if not frames:
        raise ValueError("Cannot save GIF with no frames.")
    path.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        path,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=duration,
        loop=0,
        disposal=2,
    )


def selected_crop(
    cell: Image.Image,
    component_mode: str,
    component_padding: int,
    min_component_area: int,
    alpha_threshold: int,
) -> tuple[Image.Image | None, dict[str, Any]]:
    components = find_components(cell, min_component_area, alpha_threshold)
    selected = components[0] if component_mode == "largest" and components else None
    working = isolate_component(cell, selected) if selected else cell
    bbox = tuple(selected["bbox"]) if selected else alpha_bbox(working, alpha_threshold)
    padded = pad_bbox(bbox, component_padding, working.width, working.height) if bbox else None
    crop = working.crop(padded) if padded else None
    return crop, {
        "component_count": len(components),
        "selected_component_area": selected["area"] if selected else None,
        "selected_component_bbox": list(selected["bbox"]) if selected else None,
        "crop_bbox": list(bbox) if bbox else None,
        "padded_crop_bbox": list(padded) if padded else None,
    }


def process_sprite(args: argparse.Namespace) -> dict[str, Any]:
    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    raw = Image.open(args.input).convert("RGBA")
    key = parse_color(args.key_color)
    cleaned = remove_chroma_key(
        raw,
        key,
        args.threshold,
        args.opaque_threshold,
        args.soft_matte,
        args.despill,
        args.edge_contract,
    )

    rows = args.rows
    cols = args.cols
    if rows is None or cols is None:
        raise ValueError("process-sprite requires --rows and --cols.")

    cell_size = args.cell_size or (96 if rows == 4 and cols == 4 else 128)
    raw.save(output_dir / "raw.png")
    cleaned.save(output_dir / "cleaned.png")

    cells, warnings = iter_grid_cells(cleaned, rows, cols, args.allow_uneven_grid)
    labels = frame_labels(rows, cols, args)
    frame_records: list[dict[str, Any]] = []
    crops: list[Image.Image | None] = []
    frames_dir = output_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    for index, (row, col, source_box, cell) in enumerate(cells):
        trimmed = trim_border(cell, args.trim_cell_border)
        crop, info = selected_crop(
            trimmed,
            args.component_mode,
            args.component_padding,
            args.min_component_area,
            args.alpha_threshold,
        )
        bbox = tuple(info["crop_bbox"]) if info["crop_bbox"] else None
        edge_touch = bbox_touches_edge(bbox, trimmed.width, trimmed.height, args.edge_touch_margin)
        record = {
            "index": index,
            "label": labels[index],
            "grid": [row, col],
            "source_box": list(source_box),
            "trim_cell_border": args.trim_cell_border,
            "component_mode": args.component_mode,
            "edge_touch": edge_touch,
            "status": "accepted" if crop else "empty",
        }
        record.update(info)
        frame_records.append(record)
        crops.append(crop)

    non_empty = [crop for crop in crops if crop is not None and crop.getbbox() is not None]
    if args.shared_scale and non_empty:
        max_w = max(crop.width for crop in non_empty)
        max_h = max(crop.height for crop in non_empty)
        common_scale = min(cell_size / max_w, cell_size / max_h) * args.fit_scale
    else:
        common_scale = None

    frames: list[Image.Image] = []
    for index, crop in enumerate(crops):
        if crop is None:
            frame = Image.new("RGBA", (cell_size, cell_size), (0, 0, 0, 0))
            frame_records[index]["output_size"] = [0, 0]
            frame_records[index]["paste_position"] = [0, 0]
        else:
            if common_scale is None:
                scale = min(cell_size / max(1, crop.width), cell_size / max(1, crop.height)) * args.fit_scale
            else:
                scale = common_scale
            frame, placement = scale_into_canvas(crop, cell_size, scale, args.align)
            frame_records[index].update(placement)
        out_path = frames_dir / f"{labels[index]}.png"
        frame.save(out_path)
        frame_records[index]["image"] = str(out_path)
        frames.append(frame)

    sheet = compose_sheet(frames, rows, cols, cell_size)
    sheet_path = output_dir / "sheet-transparent.png"
    sheet.save(sheet_path)
    gif_path = output_dir / "animation.gif"
    save_gif(frames, gif_path, args.gif_duration)

    direction_rows = parse_csv(args.direction_rows)
    direction_outputs: list[dict[str, str]] = []
    if direction_rows:
        for row_index, direction in enumerate(direction_rows):
            slug = clean_slug(direction, f"row-{row_index + 1}")
            row_frames = frames[row_index * cols : (row_index + 1) * cols]
            strip = compose_sheet(row_frames, 1, cols, cell_size)
            strip_path = output_dir / f"{slug}-strip.png"
            row_gif_path = output_dir / f"{slug}.gif"
            strip.save(strip_path)
            save_gif(row_frames, row_gif_path, args.gif_duration)
            direction_outputs.append({"name": slug, "strip": str(strip_path), "gif": str(row_gif_path)})

    edge_touch_frames = [record["label"] for record in frame_records if record["edge_touch"]]
    manifest = {
        "command": "process-sprite",
        "input": str(args.input),
        "output_dir": str(output_dir),
        "rows": rows,
        "cols": cols,
        "cell_size": cell_size,
        "key_color": args.key_color,
        "threshold": args.threshold,
        "opaque_threshold": args.opaque_threshold,
        "soft_matte": args.soft_matte,
        "despill": args.despill,
        "fit_scale": args.fit_scale,
        "align": args.align,
        "shared_scale": args.shared_scale,
        "component_mode": args.component_mode,
        "component_padding": args.component_padding,
        "min_component_area": args.min_component_area,
        "edge_touch_margin": args.edge_touch_margin,
        "warnings": warnings,
        "edge_touch_frames": edge_touch_frames,
        "sheet": str(sheet_path),
        "gif": str(gif_path),
        "direction_outputs": direction_outputs,
        "frames": frame_records,
    }
    write_json(output_dir / "manifest.json", manifest)
    if args.reject_edge_touch and edge_touch_frames:
        raise ValueError(f"Frames touch a cell edge: {', '.join(edge_touch_frames)}")
    return manifest


def prop_labels(args: argparse.Namespace, expected: int) -> list[str]:
    labels = parse_csv(args.labels)
    if args.labels_file:
        labels = [
            line.strip()
            for line in args.labels_file.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
    if len(labels) > expected:
        raise ValueError(f"Expected at most {expected} labels, got {len(labels)}.")
    labels.extend(f"prop-{index + 1}" for index in range(len(labels), expected))
    result: list[str] = []
    for index, label in enumerate(labels):
        if label.strip().lower() in EMPTY_LABELS:
            result.append("")
        else:
            result.append(clean_slug(label, f"prop-{index + 1}"))
    return result


def extract_prop_pack(args: argparse.Namespace) -> dict[str, Any]:
    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    raw = Image.open(args.input).convert("RGBA")
    key = parse_color(args.key_color)
    cleaned = remove_chroma_key(
        raw,
        key,
        args.threshold,
        args.opaque_threshold,
        args.soft_matte,
        args.despill,
        args.edge_contract,
    )

    cells, warnings = iter_grid_cells(cleaned, args.rows, args.cols, args.allow_uneven_grid)
    labels = prop_labels(args, args.rows * args.cols)
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []

    for index, (row, col, source_box, cell) in enumerate(cells):
        label = labels[index]
        record: dict[str, Any] = {
            "index": index,
            "label": label,
            "grid": [row, col],
            "source_box": list(source_box),
        }
        if not label:
            record["status"] = "skipped-label"
            rejected.append(record)
            continue

        trimmed = trim_border(cell, args.trim_cell_border)
        crop, info = selected_crop(
            trimmed,
            args.component_mode,
            args.component_padding,
            args.min_component_area,
            args.alpha_threshold,
        )
        bbox = tuple(info["crop_bbox"]) if info["crop_bbox"] else None
        edge_touch = bbox_touches_edge(bbox, trimmed.width, trimmed.height, args.edge_touch_margin)
        record.update(info)
        record["component_mode"] = args.component_mode
        record["edge_touch"] = edge_touch

        if crop is None:
            record["status"] = "empty"
            if not args.keep_empty:
                rejected.append(record)
                continue
            crop = Image.new("RGBA", (1, 1), (0, 0, 0, 0))

        prop_dir = output_dir / label
        prop_dir.mkdir(parents=True, exist_ok=True)
        prop_path = prop_dir / "prop.png"
        crop.save(prop_path)
        record["status"] = "accepted"
        record["image"] = str(prop_path)
        record["output_size"] = [crop.width, crop.height]
        accepted.append(record)

    edge_touch_props = [record["label"] for record in accepted if record.get("edge_touch")]
    manifest_path = args.manifest or (output_dir / "prop-pack-manifest.json")
    manifest = {
        "command": "extract-prop-pack",
        "input": str(args.input),
        "output_dir": str(output_dir),
        "rows": args.rows,
        "cols": args.cols,
        "key_color": args.key_color,
        "threshold": args.threshold,
        "opaque_threshold": args.opaque_threshold,
        "soft_matte": args.soft_matte,
        "despill": args.despill,
        "component_mode": args.component_mode,
        "component_padding": args.component_padding,
        "min_component_area": args.min_component_area,
        "edge_touch_margin": args.edge_touch_margin,
        "warnings": warnings,
        "edge_touch_props": edge_touch_props,
        "accepted": accepted,
        "rejected": rejected,
    }
    write_json(manifest_path, manifest)
    if args.reject_edge_touch and edge_touch_props:
        raise ValueError(f"Accepted props touch a cell edge: {', '.join(edge_touch_props)}")
    return manifest


def resolve_asset_path(value: str, roots: list[Path]) -> Path:
    candidate = Path(value)
    if candidate.is_absolute():
        return candidate
    for root in roots:
        path = root / candidate
        if path.exists():
            return path
    return roots[0] / candidate


def placement_position(item: dict[str, Any], width: int, height: int) -> tuple[int, int]:
    anchor = str(item.get("anchor", "center-bottom"))
    x = float(item.get("x", 0))
    y = float(item.get("y", 0))
    if anchor == "top-left":
        left, top = x, y
    elif anchor == "center":
        left, top = x - width / 2, y - height / 2
    elif anchor == "bottom-left":
        left, top = x, y - height
    else:
        left, top = x - width / 2, y - height
    return round(left), round(top)


def load_placements(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        props = []
        for key in ("props", "objects", "foreground"):
            value = data.get(key)
            if isinstance(value, list):
                for item in value:
                    if isinstance(item, dict):
                        merged = dict(item)
                        if key == "foreground" and "layer" not in merged:
                            merged["layer"] = "foreground"
                        props.append(merged)
        if props:
            return props
    raise ValueError("Placement JSON must be a list or an object with props, objects, or foreground arrays.")


def alpha_composite_clipped(canvas: Image.Image, overlay: Image.Image, left: int, top: int) -> bool:
    right = left + overlay.width
    bottom = top + overlay.height
    crop_left = max(0, left)
    crop_top = max(0, top)
    crop_right = min(canvas.width, right)
    crop_bottom = min(canvas.height, bottom)
    if crop_left >= crop_right or crop_top >= crop_bottom:
        return False
    source_box = (crop_left - left, crop_top - top, crop_right - left, crop_bottom - top)
    canvas.alpha_composite(overlay.crop(source_box), (crop_left, crop_top))
    return source_box != (0, 0, overlay.width, overlay.height)


def compose_preview(args: argparse.Namespace) -> dict[str, Any]:
    base = Image.open(args.base).convert("RGBA")
    data = read_json(args.placements)
    placements = load_placements(data)
    roots = [args.placements.parent, args.base.parent, args.project_root]

    props = [item for item in placements if str(item.get("layer", "props")) != "foreground"]
    foreground = [item for item in placements if str(item.get("layer", "props")) == "foreground"]
    props.sort(key=lambda item: float(item.get("sortY", item.get("y", 0))))
    foreground.sort(key=lambda item: float(item.get("sortY", item.get("y", 0))))

    pasted: list[dict[str, Any]] = []
    warnings: list[str] = []
    for item in props + foreground:
        image_value = item.get("image") or item.get("path")
        if not image_value:
            raise ValueError(f"Placement is missing image/path: {item}")
        image_path = resolve_asset_path(str(image_value), roots)
        if not image_path.exists():
            raise FileNotFoundError(f"Prop image not found: {image_path}")
        prop = Image.open(image_path).convert("RGBA")
        width = int(item.get("w", item.get("width", prop.width)))
        height = int(item.get("h", item.get("height", prop.height)))
        if width <= 0 or height <= 0:
            raise ValueError(f"Invalid prop size for {image_path}: {width}x{height}")
        if (width, height) != prop.size:
            prop = prop.resize((width, height), RESAMPLE_LANCZOS)
        opacity = float(item.get("opacity", 1.0))
        if opacity < 1:
            opacity = max(0.0, min(1.0, opacity))
            alpha = prop.getchannel("A").point(lambda value: round(value * opacity))
            prop.putalpha(alpha)

        left, top = placement_position(item, width, height)
        clipped = alpha_composite_clipped(base, prop, left, top)
        if left + width <= 0 or top + height <= 0 or left >= base.width or top >= base.height:
            warnings.append(f"Placement {item.get('id', image_path.stem)} is outside the base image.")
        elif clipped:
            warnings.append(f"Placement {item.get('id', image_path.stem)} was clipped by the base image bounds.")
        pasted.append(
            {
                "id": item.get("id", image_path.stem),
                "image": str(image_path),
                "left": left,
                "top": top,
                "w": width,
                "h": height,
                "sortY": item.get("sortY", item.get("y", top + height)),
                "layer": item.get("layer", "props"),
                "clipped": clipped,
            }
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    base.save(args.output)
    report = {
        "command": "compose-preview",
        "base": str(args.base),
        "placements": str(args.placements),
        "output": str(args.output),
        "base_size": [base.width, base.height],
        "warnings": warnings,
        "pasted": pasted,
    }
    if args.report:
        write_json(args.report, report)
    return report


def image_report(path: Path, alpha_threshold: int) -> dict[str, Any]:
    img = Image.open(path)
    rgba = img.convert("RGBA")
    alpha = rgba.getchannel("A")
    bbox = alpha_bbox(rgba, alpha_threshold)
    corners = [
        alpha.getpixel((0, 0)),
        alpha.getpixel((rgba.width - 1, 0)),
        alpha.getpixel((0, rgba.height - 1)),
        alpha.getpixel((rgba.width - 1, rgba.height - 1)),
    ]
    nontransparent = sum(1 for value in alpha.tobytes() if value > alpha_threshold)
    return {
        "input": str(path),
        "mode": img.mode,
        "size": [rgba.width, rgba.height],
        "has_alpha": img.mode in {"RGBA", "LA"} or "transparency" in img.info,
        "alpha_bbox": list(bbox) if bbox else None,
        "nontransparent_pixels": nontransparent,
        "transparent_corners": all(value <= alpha_threshold for value in corners),
        "corner_alpha": corners,
    }


def inspect_image(args: argparse.Namespace) -> dict[str, Any]:
    report = image_report(args.input, args.alpha_threshold)
    width, height = report["size"]
    bbox = tuple(report["alpha_bbox"]) if report["alpha_bbox"] else None
    report["edge_touch"] = bbox_touches_edge(bbox, width, height, args.edge_touch_margin)
    errors: list[str] = []
    if args.width is not None and width != args.width:
        errors.append(f"Expected width {args.width}, got {width}.")
    if args.height is not None and height != args.height:
        errors.append(f"Expected height {args.height}, got {height}.")
    if args.expect_alpha and not report["has_alpha"]:
        errors.append("Expected an alpha-capable image.")
    if args.transparent_corners and not report["transparent_corners"]:
        errors.append("Expected all four corners to be transparent.")
    if args.reject_edge_touch and report["edge_touch"]:
        errors.append("Nontransparent pixels touch the configured image edge margin.")
    report["ok"] = not errors
    report["errors"] = errors
    if args.json_out:
        write_json(args.json_out, report)
    print(json.dumps(report, indent=2))
    if errors:
        raise SystemExit(1)
    return report


def namespace_for_process(
    input_path: Path,
    output_dir: Path,
    rows: int,
    cols: int,
    **overrides: Any,
) -> argparse.Namespace:
    defaults = {
        "input": input_path,
        "output_dir": output_dir,
        "rows": rows,
        "cols": cols,
        "labels": None,
        "label_prefix": "frame",
        "direction_rows": None,
        "key_color": "#ff00ff",
        "threshold": 60,
        "opaque_threshold": 180,
        "soft_matte": True,
        "despill": True,
        "edge_contract": 0,
        "cell_size": None,
        "fit_scale": 0.86,
        "trim_cell_border": 0,
        "align": "center",
        "shared_scale": True,
        "component_mode": "largest",
        "component_padding": 2,
        "min_component_area": 4,
        "alpha_threshold": 0,
        "edge_touch_margin": 0,
        "reject_edge_touch": True,
        "gif_duration": 160,
        "allow_uneven_grid": False,
    }
    defaults.update(overrides)
    return argparse.Namespace(**defaults)


def namespace_for_props(
    input_path: Path,
    output_dir: Path,
    rows: int,
    cols: int,
    **overrides: Any,
) -> argparse.Namespace:
    defaults = {
        "input": input_path,
        "output_dir": output_dir,
        "rows": rows,
        "cols": cols,
        "labels": None,
        "labels_file": None,
        "manifest": None,
        "key_color": "#ff00ff",
        "threshold": 60,
        "opaque_threshold": 180,
        "soft_matte": True,
        "despill": True,
        "edge_contract": 0,
        "trim_cell_border": 0,
        "component_mode": "largest",
        "component_padding": 4,
        "min_component_area": 16,
        "alpha_threshold": 0,
        "edge_touch_margin": 0,
        "reject_edge_touch": True,
        "keep_empty": False,
        "allow_uneven_grid": False,
    }
    defaults.update(overrides)
    return argparse.Namespace(**defaults)


def make_smoke_assets(root: Path) -> dict[str, Path]:
    root.mkdir(parents=True, exist_ok=True)

    sheet_2x2 = Image.new("RGBA", (128, 128), MAGENTA + (255,))
    draw = ImageDraw.Draw(sheet_2x2)
    colors = [(40, 90, 190), (55, 110, 205), (70, 130, 220), (85, 150, 235)]
    for index, color in enumerate(colors):
        row, col = divmod(index, 2)
        x = col * 64
        y = row * 64
        draw.ellipse((x + 18, y + 12, x + 46, y + 48), fill=color + (255,))
        draw.rectangle((x + 28, y + 42, x + 36, y + 56), fill=(30, 50, 120, 255))
    sheet_2x2.save(root / "idle-2x2.png")

    sheet_4x4 = Image.new("RGBA", (256, 256), MAGENTA + (255,))
    draw = ImageDraw.Draw(sheet_4x4)
    for row in range(4):
        for col in range(4):
            x = col * 64
            y = row * 64
            draw.rectangle((x + 25, y + 14, x + 39, y + 43), fill=(170, 70 + row * 20, 70, 255))
            draw.ellipse((x + 23, y + 6, x + 41, y + 24), fill=(235, 196, 145, 255))
            step = -4 if col == 1 else 4 if col == 3 else 0
            draw.line((x + 29, y + 43, x + 25 + step, y + 56), fill=(40, 40, 60, 255), width=3)
            draw.line((x + 35, y + 43, x + 39 - step, y + 56), fill=(40, 40, 60, 255), width=3)
    sheet_4x4.save(root / "walk-4x4.png")

    prop_pack = Image.new("RGBA", (192, 192), MAGENTA + (255,))
    draw = ImageDraw.Draw(prop_pack)
    for index in range(8):
        row, col = divmod(index, 3)
        x = col * 64
        y = row * 64
        draw.rectangle((x + 20, y + 22, x + 44, y + 48), fill=(60 + index * 12, 120, 65, 255))
        draw.ellipse((x + 25, y + 14, x + 39, y + 28), fill=(90 + index * 10, 150, 80, 255))
    prop_pack.save(root / "props-3x3.png")

    edge_pack = Image.new("RGBA", (64, 64), MAGENTA + (255,))
    draw = ImageDraw.Draw(edge_pack)
    draw.rectangle((0, 12, 42, 52), fill=(160, 80, 60, 255))
    edge_pack.save(root / "edge-prop.png")

    base = Image.new("RGBA", (256, 160), (70, 120, 80, 255))
    draw = ImageDraw.Draw(base)
    draw.rectangle((0, 100, 256, 160), fill=(110, 85, 52, 255))
    draw.ellipse((85, 35, 175, 125), fill=(95, 145, 95, 255))
    base.save(root / "base.png")

    return {
        "sheet_2x2": root / "idle-2x2.png",
        "sheet_4x4": root / "walk-4x4.png",
        "prop_pack": root / "props-3x3.png",
        "edge_pack": root / "edge-prop.png",
        "base": root / "base.png",
    }


def smoke_test(args: argparse.Namespace) -> dict[str, Any]:
    root = (args.output_dir or Path(tempfile.mkdtemp(prefix="sprite-maker-smoke-"))).resolve()
    assets = make_smoke_assets(root / "raw")

    idle_manifest = process_sprite(
        namespace_for_process(assets["sheet_2x2"], root / "idle-out", 2, 2, align="bottom")
    )
    if idle_manifest["edge_touch_frames"]:
        raise RuntimeError("2x2 smoke sheet unexpectedly touched an edge.")

    walk_manifest = process_sprite(
        namespace_for_process(
            assets["sheet_4x4"],
            root / "walk-out",
            4,
            4,
            cell_size=64,
            direction_rows="down,left,right,up",
            align="bottom",
            component_padding=1,
        )
    )
    for direction in ("down", "left", "right", "up"):
        if not (root / "walk-out" / f"{direction}.gif").exists():
            raise RuntimeError(f"Missing direction GIF for {direction}.")

    props_manifest = extract_prop_pack(
        namespace_for_props(
            assets["prop_pack"],
            root / "props-out",
            3,
            3,
            labels="rock,shrub,log,sign,lantern,flowers,stump,crate,empty",
        )
    )
    if len(props_manifest["accepted"]) != 8:
        raise RuntimeError("Prop pack smoke test should accept eight props.")

    edge_rejected = False
    try:
        extract_prop_pack(
            namespace_for_props(
                assets["edge_pack"],
                root / "edge-out",
                1,
                1,
                labels="bad-edge",
                component_padding=0,
            )
        )
    except ValueError:
        edge_rejected = True
    if not edge_rejected:
        raise RuntimeError("Edge-touch prop smoke test did not reject the bad cell.")

    placements_path = root / "placements.json"
    placements = {
        "props": [
            {
                "id": "rock",
                "image": str(root / "props-out" / "rock" / "prop.png"),
                "x": 80,
                "y": 112,
                "w": 42,
                "h": 42,
            }
        ],
        "foreground": [
            {
                "id": "lantern",
                "image": str(root / "props-out" / "lantern" / "prop.png"),
                "x": 162,
                "y": 116,
                "w": 40,
                "h": 40,
            }
        ],
    }
    write_json(placements_path, placements)
    preview_report = compose_preview(
        argparse.Namespace(
            base=assets["base"],
            placements=placements_path,
            output=root / "preview.png",
            report=root / "preview-report.json",
            project_root=root,
        )
    )

    inspect_image(
        argparse.Namespace(
            input=root / "walk-out" / "sheet-transparent.png",
            width=256,
            height=256,
            expect_alpha=True,
            transparent_corners=True,
            edge_touch_margin=0,
            reject_edge_touch=False,
            alpha_threshold=0,
            json_out=root / "inspect-report.json",
        )
    )

    summary = {
        "ok": True,
        "root": str(root),
        "idle_manifest": str(root / "idle-out" / "manifest.json"),
        "walk_manifest": str(root / "walk-out" / "manifest.json"),
        "prop_manifest": str(root / "props-out" / "prop-pack-manifest.json"),
        "preview": preview_report["output"],
        "edge_rejection_checked": edge_rejected,
        "walk_direction_outputs": walk_manifest["direction_outputs"],
    }
    print(json.dumps(summary, indent=2))
    return summary


def add_chroma_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--key-color", default="#ff00ff")
    parser.add_argument("--threshold", type=int, default=60)
    parser.add_argument("--opaque-threshold", type=int, default=180)
    parser.add_argument("--soft-matte", action="store_true")
    parser.add_argument("--despill", action="store_true")
    parser.add_argument("--edge-contract", type=int, default=0)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    process = subparsers.add_parser("process-sprite", help="Clean and split a generated sprite sheet.")
    process.add_argument("--input", required=True, type=Path)
    process.add_argument("--output-dir", required=True, type=Path)
    process.add_argument("--rows", required=True, type=int)
    process.add_argument("--cols", required=True, type=int)
    process.add_argument("--labels")
    process.add_argument("--label-prefix")
    process.add_argument("--direction-rows", help="Comma-separated row names, such as down,left,right,up.")
    add_chroma_args(process)
    process.add_argument("--cell-size", type=int)
    process.add_argument("--fit-scale", type=float, default=0.86)
    process.add_argument("--trim-cell-border", type=int, default=0)
    process.add_argument("--align", choices=["center", "bottom", "feet"], default="center")
    process.add_argument("--shared-scale", action="store_true")
    process.add_argument("--component-mode", choices=["all", "largest"], default="all")
    process.add_argument("--component-padding", type=int, default=0)
    process.add_argument("--min-component-area", type=int, default=1)
    process.add_argument("--alpha-threshold", type=int, default=0)
    process.add_argument("--edge-touch-margin", type=int, default=0)
    process.add_argument("--reject-edge-touch", action="store_true")
    process.add_argument("--gif-duration", type=int, default=160)
    process.add_argument("--allow-uneven-grid", action="store_true")

    props = subparsers.add_parser("extract-prop-pack", help="Extract transparent props from a generated prop pack.")
    props.add_argument("--input", required=True, type=Path)
    props.add_argument("--output-dir", required=True, type=Path)
    props.add_argument("--rows", required=True, type=int)
    props.add_argument("--cols", required=True, type=int)
    props.add_argument("--labels")
    props.add_argument("--labels-file", type=Path)
    props.add_argument("--manifest", type=Path)
    add_chroma_args(props)
    props.add_argument("--trim-cell-border", type=int, default=0)
    props.add_argument("--component-mode", choices=["all", "largest"], default="largest")
    props.add_argument("--component-padding", type=int, default=4)
    props.add_argument("--min-component-area", type=int, default=16)
    props.add_argument("--alpha-threshold", type=int, default=0)
    props.add_argument("--edge-touch-margin", type=int, default=0)
    props.add_argument("--reject-edge-touch", action="store_true")
    props.add_argument("--keep-empty", action="store_true")
    props.add_argument("--allow-uneven-grid", action="store_true")

    compose = subparsers.add_parser("compose-preview", help="Compose a layered raster map preview.")
    compose.add_argument("--base", required=True, type=Path)
    compose.add_argument("--placements", required=True, type=Path)
    compose.add_argument("--output", required=True, type=Path)
    compose.add_argument("--report", type=Path)
    compose.add_argument("--project-root", type=Path, default=Path.cwd())

    inspect = subparsers.add_parser("inspect-image", help="Inspect alpha, dimensions, and edge contact.")
    inspect.add_argument("--input", required=True, type=Path)
    inspect.add_argument("--width", type=int)
    inspect.add_argument("--height", type=int)
    inspect.add_argument("--expect-alpha", action="store_true")
    inspect.add_argument("--transparent-corners", action="store_true")
    inspect.add_argument("--edge-touch-margin", type=int, default=0)
    inspect.add_argument("--reject-edge-touch", action="store_true")
    inspect.add_argument("--alpha-threshold", type=int, default=0)
    inspect.add_argument("--json-out", type=Path)

    smoke = subparsers.add_parser("smoke-test", help="Run synthetic end-to-end checks.")
    smoke.add_argument("--output-dir", type=Path)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    try:
        if args.command == "process-sprite":
            report = process_sprite(args)
            print(str(Path(report["output_dir"]).resolve()))
        elif args.command == "extract-prop-pack":
            report = extract_prop_pack(args)
            print(str((args.manifest or (args.output_dir / "prop-pack-manifest.json")).resolve()))
        elif args.command == "compose-preview":
            report = compose_preview(args)
            print(str(Path(report["output"]).resolve()))
        elif args.command == "inspect-image":
            inspect_image(args)
        elif args.command == "smoke-test":
            smoke_test(args)
        else:  # pragma: no cover
            parser.error(f"Unknown command {args.command}")
    except SystemExit:
        raise
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
