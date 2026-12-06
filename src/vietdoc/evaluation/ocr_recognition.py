"""Recognition-only paired metrics; label quality and pretraining overlap are external."""
from collections import defaultdict
from random import Random
from unicodedata import normalize

from vietdoc.evaluation.scalar_ocr import edits


def compare_recognizers(gold, baseline, candidate):
    """Count every labeled crop and bootstrap paired CER by source document.

    Predictions map crop IDs to whole strings; missing/None outputs count as
    deletions. No case folding, accent removal or spelling correction is applied.
    """
    ids = [row['id'] for row in gold]
    if not gold or len(ids) != len(set(ids)):
        raise ValueError('Nonempty, unique labeled crop IDs are required')
    if set(baseline) - set(ids) or set(candidate) - set(ids):
        raise ValueError('Prediction IDs do not belong to this comparison')
    documents = defaultdict(list)
    for row in gold:
        if not isinstance(row['text'], str) or not row['text'].strip() or not row['document']:
            raise ValueError('Nonempty transcription and source document are required')
        documents[row['document']].append(row)

    scores, paired = {}, defaultdict(dict)
    for name, predictions in [('baseline', baseline), ('candidate', candidate)]:
        totals = dict(errors=0, characters=0, exact=0, words=len(gold), missing=0)
        for document, rows in documents.items():
            errors = characters = 0
            for row in rows:
                reference = normalize('NFC', row['text'].strip())
                predicted = predictions.get(row['id'])
                if predicted is None:
                    totals['missing'] += 1
                    predicted = ''
                if not isinstance(predicted, str):
                    raise ValueError('Prediction must be a string or an explicit failure')
                predicted = normalize('NFC', predicted.strip())
                errors += edits(reference, predicted)
                characters += len(reference)
                totals['exact'] += predicted == reference
            totals['errors'] += errors
            totals['characters'] += characters
            paired[document][name] = (errors, characters)
        totals['cer'] = totals['errors'] / totals['characters']
        totals['exact_rate'] = totals['exact'] / totals['words']
        totals['document_macro_cer'] = sum(
            values[name][0] / values[name][1] for values in paired.values()
        ) / len(documents)
        scores[name] = totals

    interval = None
    if len(documents) >= 2:
        rng, deltas = Random(20261204), []
        units = list(paired.values())
        for _ in range(2000):
            sample = rng.choices(units, k=len(units))
            characters = sum(unit['baseline'][1] for unit in sample)
            deltas.append(sum(unit['candidate'][0] - unit['baseline'][0]
                              for unit in sample) / characters)
        deltas.sort()
        interval = [deltas[49], deltas[1949]]
    return dict(**scores, document_count=len(documents), paired_cer_delta_ci95=interval,
                uncertainty='Paired source-document bootstrap; excludes label and pretraining uncertainty')
