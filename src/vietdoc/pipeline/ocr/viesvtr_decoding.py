"""Bounded visual-only CTC diagnostics; not enabled in a serving profile."""
import math
from numbers import Real
import time
from collections.abc import Sequence

from PIL import Image, ImageChops


_ZERO = -math.inf


def _add(left: float, right: float) -> float:
    if left == _ZERO:
        return right
    if right == _ZERO:
        return left
    return max(left, right) + math.log1p(math.exp(-abs(left - right)))


def _log_probabilities(logits: Sequence[Sequence[float]], blank: int):
    if not 1 <= len(logits) <= 450:
        raise ValueError('CTC input must contain 1..450 timesteps')
    classes = len(logits[0])
    if not 2 <= classes <= 256 or type(blank) is not int or not 0 <= blank < classes:
        raise ValueError('Invalid CTC alphabet or blank index')
    rows = []
    for frame in logits:
        if len(frame) != classes or any(isinstance(v, bool) or not isinstance(v, Real)
                                        or not math.isfinite(v) for v in frame):
            raise ValueError('CTC logits must be finite, numeric and rectangular')
        maximum = max(frame)
        shifted = [float(value) - maximum for value in frame]
        denominator = math.log(math.fsum(math.exp(value) for value in shifted))
        rows.append([value - denominator for value in shifted])
    return rows


def _check_deadline(deadline: float | None) -> None:
    if deadline is not None:
        if not math.isfinite(deadline):
            raise ValueError('CTC deadline must be finite')
        if time.monotonic() >= deadline:
            raise TimeoutError('CTC decoding deadline expired')


def prefix_beam_ids(logits: Sequence[Sequence[float]], *, blank: int = 0,
                    beam_width: int = 16, deadline: float | None = None) -> tuple[int, ...]:
    """Sum CTC alignments in log space, without a lexicon or length preference.

    Beam pruning is approximate; the retained mass is not calibrated confidence.
    All classes participate, including low-probability repeated labels and blank.
    """
    if type(beam_width) is not int or not 1 <= beam_width <= 128:
        raise ValueError('CTC beam width must be an integer in 1..128')
    _check_deadline(deadline)
    frames = _log_probabilities(logits, blank)
    beams = {(): (0., _ZERO)}
    for frame in frames:
        _check_deadline(deadline)
        next_beams = {}
        for prefix, (pb, pnb) in beams.items():
            total = _add(pb, pnb)
            current = next_beams.setdefault(prefix, [_ZERO, _ZERO])
            current[0] = _add(current[0], total + frame[blank])
            for label, probability in enumerate(frame):
                if label == blank:
                    continue
                repeated = bool(prefix) and prefix[-1] == label
                if repeated:
                    current[1] = _add(current[1], pnb + probability)
                extended = next_beams.setdefault(prefix + (label,), [_ZERO, _ZERO])
                extended[1] = _add(extended[1], (pb if repeated else total) + probability)
        ordered = sorted(next_beams, key=lambda p: (-_add(*next_beams[p]), p))
        beams = {prefix: next_beams[prefix] for prefix in ordered[:beam_width]}
    _check_deadline(deadline)
    return min(beams, key=lambda p: (-_add(*beams[p]), p))


def ctc_log_probability(logits: Sequence[Sequence[float]], labels: Sequence[int], *,
                        blank: int = 0, deadline: float | None = None) -> float:
    """Exact forward probability of one supplied observation, not a correction."""
    _check_deadline(deadline)
    frames = _log_probabilities(logits, blank)
    if len(labels) > 450 or any(type(v) is not int or v == blank
                                or not 0 <= v < len(frames[0]) for v in labels):
        raise ValueError('Invalid CTC observation labels')
    states = [blank]
    for value in labels:
        states.extend((value, blank))
    prior = [0.] + [_ZERO] * (len(states) - 1)
    for frame in frames:
        _check_deadline(deadline)
        current = [_ZERO] * len(states)
        for index, label in enumerate(states):
            total = prior[index]
            if index:
                total = _add(total, prior[index - 1])
            if index >= 2 and label != blank and label != states[index - 2]:
                total = _add(total, prior[index - 2])
            current[index] = total + frame[label]
        prior = current
    _check_deadline(deadline)
    return _add(prior[-1], prior[-2]) if labels else prior[0]


def nontext_reason(image: Image.Image) -> str | None:
    """Abstain on uniform pixels or a clearly isolated long horizontal bar.

    Keep every differing source pixel, including faint detached marks. A bar can
    also be a printed separator; this is geometric abstention, not transcription.
    """
    if image.mode != 'RGB' or min(image.size) <= 0 or image.width * image.height > 4_000_000:
        raise ValueError('Bounded nonempty RGB ROI required')
    colors = image.getcolors(maxcolors=4096)
    if colors is None:
        return None
    if len(colors) == 1:
        return 'uniform'
    background_count, background = max(colors)
    if background_count < .7 * image.width * image.height:
        return None
    with Image.new('RGB', image.size, background) as fill, ImageChops.difference(image, fill) as difference:
        left, top, right, bottom = difference.getbbox()
    width, height = right - left, bottom - top
    ink = image.width * image.height - background_count
    # shortcut: noisy/angled bars remain undecided; never threshold away weak text.
    if height <= 2 and width >= .8 * image.width and width >= 40 * height and ink >= .95 * width * height:
        return 'horizontal_rule'
    return None


def contrast_probe(image: Image.Image) -> Image.Image:
    """One offline full-ROI contrast ablation; never trim or correct text.

    The shared LUT uses the full observed luminance range without percentile
    removal. RGB channels can saturate; this is a diagnostic, not a serving preset.
    """
    if image.mode != 'RGB' or min(image.size) <= 0 or image.width * image.height > 4_000_000:
        raise ValueError('Bounded nonempty RGB ROI required')
    pixels = image.tobytes()
    low, high = math.inf, -math.inf
    for index in range(0, len(pixels), 3):
        value = .299 * pixels[index] + .587 * pixels[index + 1] + .114 * pixels[index + 2]
        low, high = min(low, value), max(high, value)
    if high == low:
        return image.copy()
    lut = [max(0, min(255, math.floor(255 * (value - low) / (high - low) + .5)))
           for value in range(256)]
    return image.point(lut * 3)
