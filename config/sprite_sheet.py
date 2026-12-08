"""精灵图切帧：把一张网格排布的 PNG 裁成独立 PNG 序列。"""

import math
import os

from PIL import Image


def sheet_size(source):
    with Image.open(source) as image:
        return image.size


def compute_frame_size(
    sheet_width,
    sheet_height,
    columns,
    rows,
    margin=0,
    spacing=0,
):
    """根据网格参数计算单帧尺寸；不整除时向下取整。"""
    if columns <= 0 or rows <= 0:
        raise ValueError("columns and rows must be positive.")

    available_width = (
        sheet_width - 2 * margin - (columns - 1) * spacing
    )
    available_height = (
        sheet_height - 2 * margin - (rows - 1) * spacing
    )

    frame_width = int(math.floor(available_width / columns))
    frame_height = int(math.floor(available_height / rows))

    if frame_width <= 0 or frame_height <= 0:
        raise ValueError("grid parameters do not fit the sheet.")

    return frame_width, frame_height


def slice_sheet(
    source,
    output_dir,
    frame_width,
    frame_height,
    columns,
    rows,
    count=None,
    margin=0,
    spacing=0,
    order="row",
    prefix="frame",
):
    """裁剪并保存帧，返回保存后的绝对路径列表。"""
    frame_width = int(frame_width)
    frame_height = int(frame_height)
    columns = int(columns)
    rows = int(rows)
    margin = int(margin)
    spacing = int(spacing)

    if frame_width <= 0 or frame_height <= 0:
        raise ValueError("frame size must be positive.")
    if columns <= 0 or rows <= 0:
        raise ValueError("columns and rows must be positive.")
    if count is None:
        count = columns * rows
    count = int(count)
    if count <= 0 or count > columns * rows:
        raise ValueError("count must be between 1 and columns * rows.")
    if order not in ("row", "column"):
        raise ValueError("order must be row or column.")

    cells = []

    for index in range(count):
        if order == "column":
            row = index % rows
            column = index // rows
        else:
            row = index // columns
            column = index % columns
        cells.append((row, column))

    return slice_cells(
        source,
        output_dir,
        cells,
        frame_width,
        frame_height,
        margin=margin,
        spacing=spacing,
        prefix=prefix,
    )


def crop_cell(
    image,
    row,
    column,
    frame_width,
    frame_height,
    margin=0,
    spacing=0,
):
    left = int(margin) + int(column) * (
        int(frame_width) + int(spacing)
    )
    top = int(margin) + int(row) * (
        int(frame_height) + int(spacing)
    )
    right = left + int(frame_width)
    bottom = top + int(frame_height)

    if (
        left < 0
        or top < 0
        or right > image.width
        or bottom > image.height
    ):
        raise ValueError("cell exceeds the sheet bounds.")

    return image.crop((left, top, right, bottom))


def slice_cells(
    source,
    output_dir,
    cells,
    frame_width,
    frame_height,
    margin=0,
    spacing=0,
    prefix="frame",
):
    """按 (row, column) 列表裁剪并保存，返回路径列表。"""
    frame_width = int(frame_width)
    frame_height = int(frame_height)
    margin = int(margin)
    spacing = int(spacing)

    if frame_width <= 0 or frame_height <= 0:
        raise ValueError("frame size must be positive.")
    if not isinstance(cells, (list, tuple)) or not cells:
        raise ValueError("cells cannot be empty.")

    os.makedirs(output_dir, exist_ok=True)

    targets = []

    with Image.open(source) as image:
        image = image.convert("RGBA")

        for index, cell in enumerate(cells):
            if (
                not isinstance(cell, (list, tuple))
                or len(cell) != 2
            ):
                raise ValueError(f"cell {index} is invalid.")

            row, column = cell
            frame = crop_cell(
                image,
                row,
                column,
                frame_width,
                frame_height,
                margin=margin,
                spacing=spacing,
            )
            target = os.path.join(
                output_dir,
                f"{prefix}_{index:04d}.png",
            )
            frame.save(target, "PNG")
            targets.append(target)

    return targets
