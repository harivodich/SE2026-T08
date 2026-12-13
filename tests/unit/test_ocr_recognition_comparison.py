"""Paired OCR comparisons count failures and resample documents, not words."""
import pytest

from vietdoc.evaluation.ocr_recognition import compare_recognizers


def test_missing_prediction_is_an_error_not_a_dropped_sample():
    gold = [{'id': 'a', 'document': 'd1', 'text': 'mẹ'},
            {'id': 'b', 'document': 'd2', 'text': 'con'}]
    result = compare_recognizers(gold, {'a': 'mẹ', 'b': 'con'}, {'a': 'mẹ'})
    assert result['candidate']['characters'] == 5
    assert result['candidate']['errors'] == 3
    assert result['candidate']['missing'] == 1
    assert result['candidate']['exact'] == 1
    assert result['candidate']['words'] == 2


def test_nfc_equivalence_preserves_case_and_vietnamese_marks():
    gold = [{'id': 'a', 'document': 'd1', 'text': 'mẹ'}]
    result = compare_recognizers(gold, {'a': 'me'}, {'a': 'me\u0323'})
    assert result['baseline']['errors'] == 1
    assert result['candidate']['errors'] == 0
    assert result['candidate']['exact'] == 1
    assert compare_recognizers(gold, {'a': 'mẹ'}, {'a': 'MẸ'})['candidate']['errors'] == 2


def test_micro_and_document_macro_have_different_denominators():
    gold = [{'id': 'a', 'document': 'd1', 'text': 'abcd'},
            {'id': 'b', 'document': 'd2', 'text': 'x'}]
    result = compare_recognizers(gold, {'a': 'abcd', 'b': 'x'}, {'a': 'abcd', 'b': ''})
    assert result['candidate']['cer'] == .2
    assert result['candidate']['document_macro_cer'] == .5
    assert result['document_count'] == 2
    assert result['paired_cer_delta_ci95'][0] <= .2 <= result['paired_cer_delta_ci95'][1]


def test_duplicate_ids_empty_gold_and_unknown_prediction_ids_are_rejected():
    one = {'id': 'a', 'document': 'd', 'text': 'a'}
    for gold, prediction in [([one, one], {}), ([dict(one, text='')], {}), ([one], {'unknown': 'a'})]:
        with pytest.raises(ValueError):
            compare_recognizers(gold, {}, prediction)
