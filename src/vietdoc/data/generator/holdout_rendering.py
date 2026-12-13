"""Independent sidebar/footer layouts for a separately frozen holdout source.

Rendering does not establish final custody or permission to inspect final data.
"""
import math

from PIL import Image, ImageDraw, ImageFont

from .rendering import raw
from .templates import LABELS, MONEY, PAGE_SIZE, TITLES
from .templates.families import CELL_LABELS

VERSION = 'holdout-layouts-v1'
_COLUMNS = ('description', 'quantity', 'unit', 'unit_price', 'line_total')


def catalog(*, layout_revision=1):
    if type(layout_revision) is not int or layout_revision not in (1, 2, 3, 4, 5):
        raise ValueError('unknown holdout layout revision')
    if layout_revision == 5:
        return [dict(family_id=f'{kind}-h{i:02}', document_type=kind, index=i,
                     source_group=f'holdout-{kind}-h{i:02}', split='final',
                     header='metadata grid below table' if i == 9 else 'left aligned header card',
                     totals='four-part top rail' if i == 9 else 'right aligned totals below table',
                     columns=list(('unit', 'quantity', 'description', 'unit_price', 'line_total') if i == 9
                                  else ('description', 'unit_price', 'unit', 'quantity', 'line_total')),
                     vocabulary='standard')
                for kind in ('receipt', 'invoice') for i in (9, 10)]
    if layout_revision == 4:
        return [dict(family_id=f'{kind}-h{i:02}',document_type=kind,index=i,
                     source_group=f'holdout-{kind}-h{i:02}',split='final',
                     header='centered single metadata panel' if i==7 else 'three-column metadata footer',
                     totals='two-column totals footer' if i==7 else 'left totals rail with upper-right table',
                     columns=list(('unit','description','line_total','unit_price','quantity') if i==7
                                  else ('unit_price','description','quantity','line_total','unit')),
                     vocabulary='standard')
                for kind in ('receipt','invoice') for i in (7,8)]
    if layout_revision == 3:
        return [dict(family_id=f'{kind}-h{i:02}',document_type=kind,index=i,
                     source_group=f'holdout-{kind}-h{i:02}',split='final',
                     header='two-column metadata grid' if i==5 else 'full-width metadata banner',
                     totals='three-column footer grid' if i==5 else 'left amount rail',
                     columns=list(('description','unit','quantity','line_total','unit_price') if i==5
                                  else ('quantity','line_total','description','unit_price','unit')),
                     vocabulary='standard')
                for kind in ('receipt','invoice') for i in (5,6)]
    if layout_revision == 2:
        return [dict(family_id=f'{kind}-h{i:02}', document_type=kind, index=i,
                     source_group=f'holdout-{kind}-h{i:02}', split='final',
                     header='right metadata rail' if i == 3 else 'paired upper metadata panels',
                     totals='lower right panel' if i == 3 else 'upper right panel',
                     columns=list(('quantity', 'description', 'unit_price', 'line_total', 'unit') if i == 3
                                  else ('unit_price', 'quantity', 'description', 'unit', 'line_total')),
                     vocabulary='standard')
                for kind in ('receipt', 'invoice') for i in (3, 4)]
    return [dict(family_id=f'{kind}-h{i:02}', document_type=kind, index=i,
                 source_group=f'holdout-{kind}-h{i:02}', split='final',
                 header='left sidebar' if i == 1 else 'metadata footer',
                 totals='side panel' if i == 1 else
                        'footer' if kind == 'receipt' else 'top banner',
                 columns=list(_COLUMNS), vocabulary='standard')
            for kind in ('receipt', 'invoice') for i in (1, 2)]


def layout_version(layout_revision):
    catalog(layout_revision=layout_revision)
    return {1:VERSION,2:'holdout-layouts-v2',3:'holdout-layouts-v3',4:'holdout-layouts-v4',
            5:'holdout-layouts-v5'}[layout_revision]


def render_family(payload, family, font_path, *, layout_revision=1):
    if family not in catalog(layout_revision=layout_revision):
        raise ValueError('unknown holdout physical layout')
    if not isinstance(payload.get('items'), list) or len(payload['items']) > 30:
        raise ValueError('holdout layout supports zero to thirty rows')
    image = Image.new('RGB', PAGE_SIZE, 'white')
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(str(font_path), 18)
    width, height = image.size
    regions = []

    def text(value, x, y, available, bottom, pointer=None):
        words = value.split()
        if not words:
            raise ValueError('empty rendered text')
        lines, line = [], ''
        for word in words:
            if draw.textlength(word, font=font) > available:
                raise ValueError('word exceeds holdout panel')
            candidate = (line + ' ' + word).strip()
            if draw.textlength(candidate, font=font) > available:
                lines.append(line)
                line = word
            else:
                line = candidate
        lines.append(line)
        if y + len(lines) * 26 > bottom:
            raise ValueError('holdout panel overflow')
        for i, fragment in enumerate(lines):
            top = y + i * 26
            box = list(draw.textbbox((x, top), fragment, font=font))
            if not (0 <= box[0] < box[2] < width and
                    0 <= box[1] < box[3] < height and box[3] <= bottom):
                raise ValueError('holdout text clipping')
            draw.text((x, top), fragment, font=font, fill='black')
            regions.append(dict(text=fragment, pointer=pointer, page=0, bbox_px=box))
        return len(lines) * 26

    def fields(keys, x, y, available, bottom):
        for key in keys:
            value = payload[key]
            if value is not None:
                y += text(LABELS[key] + ': ' + raw(key, value), x, y,
                          available, bottom, '/' + key) + 10
        return y

    kind, index = family['document_type'], family['index']
    text(TITLES[kind], 45, 25, 1400, 70)
    text('DỮ LIỆU HƯ CẤU — KHÔNG CÓ GIÁ TRỊ GIAO DỊCH', 45, 65, 1400, 110)
    scalars = [k for k in payload if k != 'items' and k not in MONEY]
    totals = [k for k in payload if k in MONEY]
    if index == 1:
        fields(scalars, 45, 155, 410, 1400)
        fields(totals, 45, 1550, 410, 2490)
        draw.line((475, 130, 475, 2490), fill='#bbbbbb')
        x, y, bottom = 500, 155, 2490
        sizes = (310, 90, 80, 230, 240)
    elif index == 2:
        fields(scalars, 45, 1850, 900, 2490)
        if kind == 'receipt':
            fields(totals, 1000, 1850, 450, 2490)
            y = 155
        else:
            y = fields(totals, 900, 130, 550, 360) + 20
        draw.line((45, 1800, 1450, 1800), fill='#bbbbbb')
        x, bottom = 45, 1740
        sizes = (570, 140, 150, 270, 270)
    elif index == 3:
        fields(scalars, 1045, 155, 405, 1400)
        fields(totals, 1045, 1550, 405, 2490)
        draw.line((1015, 130, 1015, 2490), fill='#bbbbbb')
        x, y, bottom = 45, 155, 2490
        sizes = (90, 330, 210, 240, 80)
    elif index == 4:
        fields(scalars, 45, 130, 780, 500)
        fields(totals, 900, 130, 550, 500)
        draw.line((850, 120, 850, 510), fill='#bbbbbb')
        x, y, bottom = 45, 560, 2490
        sizes = (270, 140, 570, 150, 270)
    elif index == 5:
        y = 130
        for offset in range(0,len(scalars),2):
            y = max(fields([key],45+column*710,y,680,380)
                    for column,key in enumerate(scalars[offset:offset+2]))
        y = 2400
        for offset in range(0,len(totals),3):
            y = max(fields([key],45+column*470,y,450,2490)
                    for column,key in enumerate(totals[offset:offset+3]))
        draw.line((45,2360,1450,2360),fill='#bbbbbb')
        x,y,bottom = 45,420,2350
        sizes = (540,120,140,300,300)
    elif index == 6:
        fields(scalars,45,130,1400,450)
        fields(totals,45,550,400,2490)
        draw.line((455,520,455,2490),fill='#bbbbbb')
        x,y,bottom = 480,550,2490
        sizes = (90,230,350,220,80)
    elif index == 7:
        fields(scalars,400,130,700,650)
        y=2350
        for offset in range(0,len(totals),2):
            y=max(fields([key],45+column*710,y,680,2490)
                  for column,key in enumerate(totals[offset:offset+2]))
        draw.line((45,2310,1450,2310),fill='#bbbbbb')
        x,y,bottom=45,700,2300
        sizes=(120,540,300,300,140)
    elif index == 8:
        y=2150
        for offset in range(0,len(scalars),3):
            y=max(fields([key],45+column*470,y,450,2490)
                  for column,key in enumerate(scalars[offset:offset+3]))
        fields(totals,45,155,350,2050)
        draw.line((420,130,420,2100),fill='#bbbbbb')
        draw.line((45,2120,1450,2120),fill='#bbbbbb')
        x,y,bottom=450,155,2100
        sizes=(220,390,90,230,70)
        # Preserve existing geometry unless this font needs more unit-column room.
        words = CELL_LABELS['unit'].split() + [word for row in payload['items']
                                              for word in (row['unit'] or '').split()]
        unit_size = max(sizes[-1], 16 + math.ceil(max(draw.textlength(word, font=font) for word in words)))
        description_words = CELL_LABELS['description'].split() + [word for row in payload['items']
                                                                for word in (row['description'] or '').split()]
        description_size = sizes[1] - (unit_size - sizes[-1])
        if max(draw.textlength(word, font=font) for word in description_words) > description_size - 16:
            raise ValueError('insufficient holdout column capacity')
        sizes = (sizes[0], description_size, sizes[2], sizes[3], unit_size)
    elif index == 9:
        for i, key in enumerate(totals):
            fields([key], 45 + i * 355, 145, 335, 340)
        for i, key in enumerate(scalars):
            fields([key], 45 + (i % 2) * 710, 2160 + (i // 2) * 160, 680, 2490)
        draw.line((45, 350, 1450, 350), fill='#bbbbbb')
        draw.line((45, 2120, 1450, 2120), fill='#bbbbbb')
        x, y, bottom = 45, 385, 2100
        sizes = (140, 140, 540, 290, 290)
    else:
        fields(scalars, 45, 135, 910, 450)
        fields(totals, 650, 2170, 800, 2490)
        draw.line((45, 465, 965, 465), fill='#bbbbbb')
        draw.line((650, 2140, 1450, 2140), fill='#bbbbbb')
        x, y, bottom = 45, 495, 2120
        sizes = (540, 290, 140, 140, 290)
    columns = []
    for key, size in zip(family['columns'], sizes):
        columns.append((key, x, size - 16))
        x += size
    table_right = 1450 if index <= 2 else x
    header = max(text(CELL_LABELS[k], x, y, size, bottom)
                 for k, x, size in columns)
    y += header + 12
    for row_index, row in enumerate(payload['items']):
        used = 26
        for key, x, size in columns:
            if row[key] is not None:
                used = max(used, text(raw(key, row[key]), x, y, size, bottom,
                                     f'/items/{row_index}/{key}'))
        y += used + 10
        draw.line((columns[0][1], y - 4, table_right, y - 4), fill='#dddddd')
    return image, dict(convention='renderer-local-v1; not approved shared geometry',
                       page=0, width=width, height=height, origin='top-left',
                       units='pixels', transform='identity; PNG is canonical',
                       regions=regions)
