"""CTC decoding is checked against path enumeration, not a spelling dictionary."""
import itertools
import math
import time
import unittest
from unittest.mock import patch
from collections import defaultdict

from PIL import Image, ImageDraw

from vietdoc.pipeline.ocr.viesvtr_decoding import (
    contrast_probe, ctc_log_probability, nontext_reason, prefix_beam_ids,
)


def collapsed(path, blank=0):
    return tuple(value for index, value in enumerate(path)
                 if value != blank and (index == 0 or value != path[index - 1]))


def exhaustive_best(probabilities, blank=0):
    totals = defaultdict(float)
    for path in itertools.product(range(len(probabilities[0])), repeat=len(probabilities)):
        totals[collapsed(path, blank)] += math.prod(
            row[value] for row, value in zip(probabilities, path))
    return max(totals, key=lambda value: (totals[value], tuple(-i for i in value)))


def logits(probabilities):
    return [[math.log(value) for value in row] for row in probabilities]


class PrefixBeamTest(unittest.TestCase):
    def test_sums_alignments_instead_of_selecting_best_path(self):
        probabilities = [[.4, .35, .25], [.4, .35, .25]]
        self.assertEqual(collapsed([0, 0]), ())
        self.assertEqual(exhaustive_best(probabilities), (1,))
        self.assertEqual(prefix_beam_ids(logits(probabilities)), (1,))

    def test_matches_exhaustive_small_alphabet(self):
        cases = [
            [[.1, .8, .1], [.8, .1, .1], [.1, .8, .1]],
            [[.2, .6, .2], [.2, .6, .2], [.2, .1, .7]],
            [[.8, .1, .1], [.7, .2, .1], [.1, .3, .6], [.2, .5, .3]],
        ]
        for probabilities in cases:
            with self.subTest(probabilities=probabilities):
                self.assertEqual(prefix_beam_ids(logits(probabilities), beam_width=128),
                                 exhaustive_best(probabilities))

    def test_repeated_label_requires_separating_blank(self):
        probabilities = [[.001, .998, .001], [.998, .001, .001], [.001, .998, .001]]
        self.assertEqual(prefix_beam_ids(logits(probabilities)), (1, 1))

    def test_nonzero_blank_and_constant_logit_shift(self):
        probabilities = [[.7, .2, .1], [.1, .2, .7], [.8, .1, .1]]
        expected = exhaustive_best(probabilities, blank=2)
        self.assertEqual(prefix_beam_ids(logits(probabilities), blank=2), expected)
        shifted = [[value + 10000 for value in row] for row in logits(probabilities)]
        self.assertEqual(prefix_beam_ids(shifted, blank=2), expected)

    def test_invalid_or_unbounded_input_rejected(self):
        for value in ([], [[1]], [[0., 1.], [0.]], [[math.nan, 0.]],
                      [[math.inf, 0.]], [[True, 0.]], [[0.] * 257], [[0., 0.]] * 451):
            with self.subTest(value=str(value)[:50]):
                with self.assertRaises(ValueError):
                    prefix_beam_ids(value)
        for width in (0, 129, True):
            with self.assertRaises(ValueError):
                prefix_beam_ids([[0., 1.]], beam_width=width)
        with self.assertRaises(ValueError):
            prefix_beam_ids([[0., 1.]], blank=2)

    def test_expired_deadline_aborts(self):
        with self.assertRaises(TimeoutError):
            prefix_beam_ids([[0., 1.]], deadline=time.monotonic() - 1)

    def test_forward_probability_matches_all_alignment_paths(self):
        probabilities = [[.2, .5, .3], [.6, .1, .3], [.1, .4, .5], [.7, .2, .1]]
        totals = defaultdict(float)
        for path in itertools.product(range(3), repeat=4):
            totals[collapsed(path)] += math.prod(row[value] for row, value in zip(probabilities, path))
        for labels, probability in totals.items():
            with self.subTest(labels=labels):
                self.assertAlmostEqual(ctc_log_probability(logits(probabilities), labels),
                                       math.log(probability), places=11)

    def test_forward_rejects_invalid_labels_and_keeps_impossible_score(self):
        self.assertEqual(ctc_log_probability([[0., 1.]], (1, 1)), -math.inf)
        for labels in ((0,), (2,), (True,)):
            with self.assertRaises(ValueError):
                ctc_log_probability([[0., 1.]], labels)
        with self.assertRaises(TimeoutError):
            ctc_log_probability([[0., 1.]], (), deadline=time.monotonic() - 1)

    def test_forward_checks_deadline_after_final_frame(self):
        with patch('vietdoc.pipeline.ocr.viesvtr_decoding.time.monotonic',
                   side_effect=[0., 0., 2.]):
            with self.assertRaises(TimeoutError):
                ctc_log_probability([[0., 1.]], (1,), deadline=1.)


class NontextGuardTest(unittest.TestCase):
    def test_uniform_rois_abstain(self):
        for value in (0, 235, 255):
            with self.subTest(value=value):
                self.assertEqual(nontext_reason(Image.new('RGB', (256, 32), (value,) * 3)),
                                 'uniform')

    def test_uninterrupted_horizontal_rule_abstains_without_mutation(self):
        image = Image.new('RGB', (256, 32), 'white')
        ImageDraw.Draw(image).line((0, 16, 255, 16), fill='black', width=2)
        before = image.tobytes()
        self.assertEqual(nontext_reason(image), 'horizontal_rule')
        self.assertEqual(image.tobytes(), before)

    def test_single_vertical_letter_digit_and_punctuation_are_retained(self):
        for kind in ('vertical', 'digit', 'dot', 'hyphen'):
            image = Image.new('RGB', (64, 32), 'white')
            draw = ImageDraw.Draw(image)
            if kind == 'vertical':
                draw.line((32, 5, 32, 25), fill='black', width=2)
            elif kind == 'digit':
                draw.line((28, 9, 32, 5, 32, 25), fill='black', width=2)
            elif kind == 'dot':
                draw.rectangle((30, 23, 32, 25), fill='black')
            else:
                draw.line((25, 16, 38, 16), fill='black', width=2)
            with self.subTest(kind=kind):
                self.assertIsNone(nontext_reason(image))

    def test_rule_with_even_faint_detached_mark_is_retained(self):
        image = Image.new('RGB', (256, 32), (245,) * 3)
        draw = ImageDraw.Draw(image)
        draw.line((0, 24, 255, 24), fill='black', width=2)
        draw.rectangle((30, 7, 33, 8), fill=(244,) * 3)
        self.assertIsNone(nontext_reason(image))

    def test_underlined_text_is_not_rejected(self):
        image = Image.new('RGB', (256, 32), 'white')
        draw = ImageDraw.Draw(image)
        draw.text((8, 2), 'AB 12', fill='black')
        draw.line((0, 24, 255, 24), fill='black', width=2)
        self.assertIsNone(nontext_reason(image))

    def test_invalid_image_rejected(self):
        with self.assertRaises(ValueError):
            nontext_reason(Image.new('L', (32, 32), 255))


class ContrastProbeTest(unittest.TestCase):
    def test_full_crop_and_faint_mark_preserved_without_source_mutation(self):
        image = Image.new('RGB', (20, 16), (245,) * 3)
        image.putpixel((7, 3), (244,) * 3)
        before = image.tobytes()
        with contrast_probe(image) as result:
            self.assertEqual(result.mode, 'RGB')
            self.assertEqual(result.size, image.size)
            self.assertEqual(result.getpixel((7, 3)), (0, 0, 0))
            self.assertEqual(result.getpixel((0, 0)), (255, 255, 255))
        self.assertEqual(image.tobytes(), before)

    def test_shared_luminance_range_and_explicit_rounding(self):
        image = Image.frombytes('RGB', (2, 1), bytes([10, 30, 50, 100, 90, 80]))
        with contrast_probe(image) as result:
            self.assertEqual(result.tobytes(), bytes([0, 14, 92, 255, 248, 209]))

    def test_uniform_color_returns_owned_unchanged_image(self):
        image = Image.new('RGB', (20, 16), (170, 60, 20))
        with contrast_probe(image) as result:
            self.assertIsNot(result, image)
            self.assertEqual(result.tobytes(), image.tobytes())

    def test_invalid_mode_rejected(self):
        with self.assertRaises(ValueError):
            contrast_probe(Image.new('L', (20, 16), 255))


if __name__ == '__main__':
    unittest.main()
