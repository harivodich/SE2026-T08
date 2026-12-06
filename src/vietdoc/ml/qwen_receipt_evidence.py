"""Bounded receipt layout checks; observed text never establishes a role alone."""
import re
from statistics import median

from vietdoc.pipeline.extraction.baseline import _normalize
from vietdoc.pipeline.extraction.ocr_input import horizontally_separate, norm, same_visual_row
from vietdoc.pipeline.extraction.table import HEADERS, NUMBER, Header, TableLayout

TIMESTAMP = re.compile(r"(\d{1,2}[/.-]\d{1,2}[/.-]\d{4}|\d{4}-\d{2}-\d{2})\s+(?:-\s*)?(\d{1,2}:\d{2}(?::\d{2})?)")
OTHER_TIME = re.compile(r"hạn|giao hàng|dự kiến|ngày in|in lúc|bắt đầu|kết thúc", re.IGNORECASE)
DOCUMENT_HEADINGS = {'hóa đơn bán hàng', 'hóa đơn thanh toán', 'phiếu thanh toán',
                     'phiếu tính tiền', 'biên lai'}
ADDRESS = re.compile(r"^(?:số\s+\d|tổ\b|khu\b|thôn\b|đường\b|phường\b|p[. ]|tp[. ]|"
                     r"thành phố\b|quận\b|q[. ]|huyện\b|tỉnh\b|xã\b)", re.IGNORECASE)
PHONE = re.compile(r"(?:đt|điện thoại|tel|hotline)\s*[:.]?\s*\+?[\d .()\-]{8,25}"
                   r"(?:\s*-\s*fax\s*[:.]?\s*\+?[\d .()\-]{8,25})?", re.IGNORECASE)
OTHER_PARTY = re.compile(r"khách hàng|người mua|bên mua|giao hàng|giao đến|chi nhánh", re.IGNORECASE)
DOCUMENT_ID = re.compile(r"^(?:số|mã)\s*:?\s*\S*\d", re.IGNORECASE)
LABELLED_TIMESTAMP = re.compile(r"(?:thời gian|thời gian giao dịch)\s*:\s*"
    r"(\d{1,2}[:.]\d{2}(?:[:.]\d{2})?)\s*-\s*(\d{1,2}[/.-]\d{1,2}[/.-]\d{4})", re.IGNORECASE)


def receipt_role(text, base):
    name, separator, value = text.partition(':')
    key = {'đc': 'merchant_address', 'tổng số thanh toán': 'total_amount',
           'chiết khấu bán hàng': 'discount_amount', 'tiền khách đưa': 'tender',
           'khách đưa': 'tender', 'tiền thừa': 'change', 'tiền trả lại': 'change'}.get(norm(name))
    return (key, value.strip() if separator else None) if key else base(text)


def receipt_merchant_header(source, role):
    """Return a complete uniquely anchored header, never an arbitrary top line."""
    headings = [b for b in source.blocks if norm(b.text).strip(' :.-') in DOCUMENT_HEADINGS]
    headers = [b for b in source.blocks if norm(b.text) in HEADERS]
    if len(headings) != 1 or len(headers) < 3 or any(b.quad is None for b in [*headings, *headers]):
        return None
    heading = headings[0]
    table_top = min(min(p[1] for p in b.quad) for b in headers)
    if max(p[1] for p in heading.quad) >= table_top:
        return None
    if any(b.quad is None for b in source.blocks):
        return None
    buyer_labels = []
    for block in source.blocks:
        label = role(block.text)
        if not label or label[0] not in ('merchant_name', 'merchant_address'):
            continue
        owners = [b for b in source.blocks if (role(b.text) or (None,))[0] == 'buyer_name'
                  and heading.y < b.y < block.y < table_top
                  and block.y - b.y <= 4 * max(b.height, block.height)
                  and max(p[0] for p in b.quad) >= block.x
                  and max(p[0] for p in block.quad) >= b.x]
        if label[0] == 'merchant_address' and not label[1] and len(owners) == 1:
            buyer_labels.extend((owners[0], block))
        else:
            return None
    before = sorted((b for b in source.blocks if b.y < heading.y), key=lambda b: b.y)
    if (not 3 <= len(before) <= 6 or not PHONE.fullmatch(before[-1].text.strip())
            or any(OTHER_PARTY.search(b.text) for b in before)):
        return None
    title, addresses = before[0], before[1:-1]
    if (not addresses or ADDRESS.match(title.text.strip()) or role(title.text)
            or not any(c.isalpha() for c in title.text)
            or any(not ADDRESS.match(b.text.strip()) for b in addresses)):
        return None
    chain = [*before, heading]
    for a, b in zip(chain, chain[1:]):
        if (same_visual_row(a, b) or b.y - a.y > 3 * max(a.height, b.height)
                or max(p[0] for p in a.quad) < b.x or max(p[0] for p in b.quad) < a.x):
            return None
    metadata = [b for b in source.blocks if max(p[1] for p in heading.quad) <= b.y < table_top
                and (DOCUMENT_ID.match(b.text.strip()) or TIMESTAMP.fullmatch(b.text.strip()))]
    if not metadata:
        return None
    if any(r.quad is None or min(p[1] for p in r.quad) < max(p[1] for p in heading.quad)
           for r in source.unreadable_regions):
        return None
    fields = {'merchant_name': (title,), 'merchant_address': tuple(addresses)}
    if any(len(' '.join(b.text for b in blocks)) > 500 for blocks in fields.values()):
        return None
    return fields, (before[-1], heading, *metadata, *buyer_labels), {b.block_id for b in buyer_labels}


def receipt_timestamp(source, payload, role):
    from vietdoc.ml.qwen_receipt_layout import header_role
    labelled = [(b, LABELLED_TIMESTAMP.fullmatch(b.text.strip())) for b in source.blocks]
    labelled = [(b, m) for b, m in labelled if m]
    if labelled:
        headers = [b for b in source.blocks if header_role(b.text) and b.quad is not None]
        if len(labelled) != 1 or not headers:
            return {}
        block, match = labelled[0]
        if (block.quad is None or max(p[1] for p in block.quad) >= min(b.y for b in headers)
                or any(OTHER_TIME.search(b.text) or
                       ((role(b.text) or (None,))[0] in ('transaction_date', 'transaction_time'))
                       for b in source.blocks)):
            return {}
        values = dict(transaction_time=match[1].replace('.', ':'), transaction_date=match[2])
        if any(_normalize(k, raw)[1] != 'present' or _normalize(k, raw)[0] != payload.get(k)
               for k, raw in values.items()):
            return {}
        return {k: (raw, block) for k, raw in values.items()}
    headers = [b for b in source.blocks if norm(b.text) in HEADERS and b.quad is not None]
    if not headers or any((role(b.text) or (None,))[0] in ('transaction_date', 'transaction_time')
                          for b in source.blocks):
        return {}
    top = min(min(p[1] for p in b.quad) for b in headers)
    candidates = [(b, TIMESTAMP.fullmatch(b.text.strip())) for b in source.blocks
                  if b.quad is not None and max(p[1] for p in b.quad) < top]
    candidates = [(b, match) for b, match in candidates if match]
    if len(candidates) != 1:
        return {}
    block, match = candidates[0]
    if any(OTHER_TIME.search(b.text) and b.quad is not None
           and abs(b.y - block.y) <= 3 * max(b.height, block.height) for b in source.blocks):
        return {}
    values = dict(zip(('transaction_date', 'transaction_time'), match.groups()))
    for key, raw in values.items():
        value, state, _ = _normalize(key, raw)
        if state != 'present' or value != payload.get(key):
            return {}
    return {key: (raw, block) for key, raw in values.items()}


def receipt_model_header(source, payload, layout, timestamps, role):
    """A model title needs explicit address/phone/time/table corroboration."""
    if layout is None or not timestamps or payload.get('merchant_name') is None:
        return None
    top = min(b.y for h in layout.headers for _, b in h.parts)
    before = [b for b in source.blocks if b.quad is not None and b.y < top]
    if (any(b.quad is None for b in source.blocks)
            or any(OTHER_PARTY.search(b.text) or (role(b.text) or (None,))[0] == 'buyer_name' for b in before)
            or any(r.quad is None or min(p[1] for p in r.quad) < top for r in source.unreadable_regions)):
        return None
    titles = [b for b in before if norm(b.text) == norm(payload['merchant_name']) and not role(b.text)]
    addresses = [b for b in before if (role(b.text) or (None,))[0] == 'merchant_address']
    phones = [b for b in before if PHONE.fullmatch(b.text.strip())]
    if len(titles) != 1 or len(addresses) != 1 or len(phones) != 1:
        return None
    title, address, phone = titles[0], addresses[0], phones[0]
    if (not role(address.text)[1] or title.y >= address.y or address.y >= phone.y
            or address.y-title.y > 3*max(title.height, address.height)
            or phone.y-address.y > 3*max(phone.height, address.height)
            or max(p[0] for p in title.quad) < address.x
            or max(p[0] for p in address.quad) < title.x):
        return None
    return {'merchant_name': (title,)}, (address, phone, *{b.block_id: b for _, b in timestamps.values()}.values()), set()


def receipt_summary(source, layout, role):
    """Pair bare total labels only with the declared amount column, not CK/quantity."""
    if layout is None or any(b.quad is None for b in source.blocks):
        return None
    headers = sorted(((h.role, b) for h in layout.headers for _, b in h.parts), key=lambda p: p[1].x)
    total = next((b for key, b in headers if key == 'line_total'), None)
    if total is None:
        return None
    center = sum(p[0] for p in total.quad)/4
    from vietdoc.ml.qwen_receipt_layout import header_role
    excluded = [b for b in source.blocks if header_role(b.text) == 'discount' and same_visual_row(b, total)]
    if len(excluded) > 1:
        return None
    neighbors = [sum(p[0] for p in b.quad)/4 for key, b in headers if key != 'line_total']
    neighbors.extend(sum(p[0] for p in b.quad)/4 for b in excluded)
    left = max((x for x in neighbors if x < center), default=None)
    right = min((x for x in neighbors if x > center), default=None)
    lower = (left+center)/2 if left is not None else min(p[0] for p in total.quad)-.04
    upper = (right+center)/2 if right is not None else max(p[0] for p in total.quad)+.04
    labels = [b for b in source.blocks if b.y > total.y and (role(b.text) or (None,))[0] == 'total_amount']
    if not labels or any(role(b.text)[1] for b in labels):
        return None
    pairs = []
    summaries = [b for b in source.blocks if b.y > total.y and role(b.text)]

    def owned_by(amount, label):
        distances = sorted((abs(amount.y-b.y), b.block_id) for b in summaries)
        return (distances and distances[0][1] == label.block_id
                and (len(distances) == 1 or distances[1][0]-distances[0][0] > .25*min(amount.height, label.height)))

    for label in labels:
        choices = [b for b in source.blocks if b.block_id != label.block_id
                   and lower < sum(p[0] for p in b.quad)/4 < upper
                   and b.x > max(p[0] for p in label.quad)
                   and abs(b.y-label.y) <= .75*min(b.height, label.height)
                   and NUMBER.fullmatch(b.text.strip()) and owned_by(b, label)]
        if len(choices) != 1:
            return None
        amount = choices[0]
        value, state, _ = _normalize('total_amount', amount.text)
        if state != 'present':
            return None
        pairs.append((value, amount, label))
    if len({value for value, _, _ in pairs}) != 1 or len({b.block_id for _, b, _ in pairs}) != len(pairs):
        return None
    # Keep every corroborating occurrence; never pick one duplicate box arbitrarily.
    return pairs


def stacked_receipt_layout(source, role):
    headers = [(i, b) for i, b in enumerate(source.blocks) if norm(b.text) in HEADERS]
    roles = {'unit_price', 'quantity', 'line_total'}
    if (len(headers) != 3 or {HEADERS[norm(b.text)] for _, b in headers} != roles
            or any(b.quad is None for b in source.blocks)):
        return None
    ordered = sorted(headers, key=lambda pair: pair[1].x)
    if any(not same_visual_row(a, b) or not horizontally_separate(a, b)
           for i, (_, a) in enumerate(ordered) for _, b in ordered[i + 1:]):
        return None
    bottom = max(p[1] for _, b in headers for p in b.quad)
    footer = min((min(p[1] for p in b.quad) for b in source.blocks
                  if min(p[1] for p in b.quad) >= bottom and role(b.text)), default=1)
    left = ordered[0][1].x
    right = max(p[0] for _, b in ordered for p in b.quad)
    cells = [b for b in source.blocks if b.y >= bottom
             and max(p[1] for p in b.quad) < footer and left - .01 <= b.x <= right]
    if not cells or len(cells) > 150:
        return None
    numbers = sorted((b for b in cells if NUMBER.fullmatch(b.text.strip())), key=lambda b: b.y)
    bands = []
    for block in numbers:
        if bands and all(same_visual_row(block, b) for b in bands[-1]):
            bands[-1].append(block)
        else:
            bands.append([block])
    if not bands or len(bands) > 30:
        return None
    descriptions = [b for b in cells if not NUMBER.fullmatch(b.text.strip())]
    rows, used = [], set()
    for band in bands:
        if len(band) != 3 or any(not horizontally_separate(a, b)
                                for i, a in enumerate(band) for b in band[i + 1:]):
            return None
        row = {}
        for block in band:
            distances = sorted((abs(block.x - h.x), HEADERS[norm(h.text)]) for _, h in headers)
            if (distances[0][0] > .12 or abs(distances[0][0] - distances[1][0]) < 1e-12
                    or distances[0][1] in row):
                return None
            row[distances[0][1]] = [block]
        top = min(p[1] for b in band for p in b.quad)
        height = median(b.height for b in band)
        preceding = [b for b in descriptions if max(p[1] for p in b.quad) <= top
                     and top - max(p[1] for p in b.quad) <= 1.5 * max(height, b.height)
                     and abs(b.x - left) <= .12 and b.block_id not in used]
        if len(preceding) != 1:
            return None
        description = preceding[0]
        # A description belongs to the immediately following number band only.
        if any(description.y < b.y < top and b not in band for b in cells):
            return None
        used.add(description.block_id)
        row['description'] = [description]
        rows.append(row)
    return TableLayout(rows, tuple(Header(HEADERS[norm(b.text)], ((i, b),)) for i, b in headers), True)
