"""Script-only image comparer (no LLM): reference vs current with masks and tolerance."""

import numpy as np
from PIL import Image

# Same machine class produces both images, so noise is expected to be ~0; the budget absorbs sub-pixel text jitter only.
TOLERANCE = {'channel': 8, 'pixels': 30, 'tile': 16}  # per-channel delta, changed px per image, changed px per 32x32 tile
TILE = 32


def mask_array(shape: tuple, masks: list[list[int]]) -> np.ndarray:
    covered = np.zeros(shape[:2], bool)
    for x0, y0, x1, y1 in masks:
        covered[max(y0, 0):y1, max(x0, 0):x1] = True
    return covered


def metrics(reference: np.ndarray, current: np.ndarray, masks: list[list[int]], tolerance: dict = TOLERANCE) -> dict:
    """Both arrays are uint8 HxWx3. Counts changed pixels outside the masks."""
    if reference.shape != current.shape:
        return {'ok': False, 'why': f'tamanho diferente (size differs): referência {reference.shape[1]}x{reference.shape[0]}, atual {current.shape[1]}x{current.shape[0]}',
                'changed': -1, 'tile': -1, 'maxdelta': -1}
    covered = mask_array(reference.shape, masks)
    delta = np.abs(reference.astype(int) - current.astype(int)).max(axis=2)
    changed = (delta > tolerance['channel']) & ~covered
    height, width = changed.shape
    padded = np.pad(changed, ((0, -height % TILE), (0, -width % TILE)))
    tiles = padded.reshape(padded.shape[0] // TILE, TILE, padded.shape[1] // TILE, TILE).sum(axis=(1, 3))
    count, worst = int(changed.sum()), int(tiles.max())
    ok = count <= tolerance['pixels'] and worst <= tolerance['tile']
    visible = delta[~covered]
    return {'ok': ok, 'why': '' if ok else f'{count} px diferentes (limite {tolerance["pixels"]}), pior bloco {worst} (limite {tolerance["tile"]})',
            'changed': count, 'tile': worst, 'maxdelta': int(visible.max()) if visible.size else 0, '_changed': changed}


def diff_image(current: np.ndarray, changed: np.ndarray, masks: list[list[int]]) -> Image.Image:
    """Faded current image; masked areas blue; changed pixels red with a halo so 1 px diffs show."""
    out = (current * 0.35 + 255 * 0.65).astype(np.uint8)
    out[mask_array(current.shape, masks)] = (120, 160, 255)
    for y, x in zip(*np.nonzero(changed)):
        out[max(0, y - 1):y + 2, max(0, x - 1):x + 2] = (230, 0, 0)
    return Image.fromarray(out)


def compare_files(reference_path, current_path, masks: list[list[int]], diff_path=None, tolerance: dict = TOLERANCE) -> dict:
    """Result dict (no arrays). `identical` is true on equal bytes; the diff image is written only when pixels differ."""
    if not reference_path.is_file():
        return {'ok': False, 'why': 'sem imagem de referência: aceite uma com o comando accept e revise no PR', 'identical': False,
                'changed': -1, 'tile': -1, 'maxdelta': -1}
    if reference_path.read_bytes() == current_path.read_bytes():
        return {'ok': True, 'why': '', 'identical': True, 'changed': 0, 'tile': 0, 'maxdelta': 0}
    reference = np.asarray(Image.open(reference_path).convert('RGB'))
    current = np.asarray(Image.open(current_path).convert('RGB'))
    result = metrics(reference, current, masks, tolerance)
    changed = result.pop('_changed', None)
    if diff_path is not None and changed is not None:
        diff_image(current, changed, masks).save(diff_path)
    return {**result, 'identical': False}
