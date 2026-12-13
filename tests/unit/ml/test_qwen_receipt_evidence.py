"""Fictional layouts: no weights, real receipt text or expected real values."""
from dataclasses import replace
import pytest
from test_qwen_evidence import page, run
from test_compute_extractor import payload


def stacked(*extra):
    return page(('Đơn giá', .10, .10), ('SL', .48, .10), ('Thành tiền', .75, .10),
                ('Trà mẫu', .10, .20), ('15.000', .10, .25), ('2', .48, .25), ('30.000', .75, .25),
                ('Bánh mẫu', .10, .34), ('9.000', .10, .39), ('1', .48, .39), ('9.000', .75, .39),
                ('Tổng cộng', .48, .48), ('39.000', .75, .48), *extra)


def rows():
    return [dict(description='Trà mẫu', quantity='2', unit='kg', unit_price='15000', line_total='30000'),
            dict(description='Bánh mẫu', quantity='1', unit='kg', unit_price='9000', line_total='9000')]


def test_observed_stacked_receipt_rows_keep_cells_but_not_hallucinated_unit():
    data=dict(payload(), items=rows())
    result=run(data, stacked())
    assert result.payload['items']==[dict(row,unit=None) for row in rows()]
    assert result.raw_candidates['model_output']==data
    assert any(i['code']=='COLUMN_ROLES_INFERRED' for i in result.issues)
    for metadata in result.field_metadata:
        if metadata['path'].startswith('/items/') and not metadata['path'].endswith('/unit'):
            assert metadata['source_regions']
            assert metadata['confidence'] is None


@pytest.mark.parametrize('text', ['07/09/2024 18:32', '07/09/2024 - 18:32'])
def test_combined_receipt_timestamp_keeps_only_observed_canonical_values(text):
    data=dict(payload(), transaction_date='2024-09-07',transaction_time='18:32')
    source=page((text,.10,.02),('Đơn giá',.1,.2),('SL',.48,.2),('Thành tiền',.75,.2))
    result=run(data,source)
    assert result.payload['transaction_date']=='2024-09-07'
    assert result.payload['transaction_time']=='18:32'
    for key in ('transaction_date','transaction_time'):
        meta=next(m for m in result.field_metadata if m['path']=='/'+key)
        assert meta['source_regions'][0]['ocr_block_ids']==['b0']
        assert meta['source_regions'][0]['quad']==[list(p) for p in source.blocks[0].quad]
        assert 'SOURCE_REGION_FULL_BLOCK' in meta['review_flags']


@pytest.mark.parametrize('texts', [
    ['31/02/2024 18:32'], ['07/09/2024 25:61'],
    ['Giao hàng: 07/09/2024 18:32'],
    ['07/09/2024 18:32', '08/09/2024 18:32'],
    ['07/09/2024 18:32', '07/09/2024 18:32'],
])
def test_combined_timestamp_invalid_or_competing_sources_abstain(texts):
    source=page(*[(t,.1,.02+i*.06) for i,t in enumerate(texts)],
                ('Đơn giá',.1,.3),('SL',.48,.3),('Thành tiền',.75,.3))
    result=run(dict(payload(),transaction_date='2024-09-07',transaction_time='18:32'),source)
    assert result.payload['transaction_date'] is None
    assert result.payload['transaction_time'] is None


def test_stacked_rows_stop_at_footer_and_do_not_reuse_source():
    row=rows()[0]
    assert run(dict(payload(),items=[row,row]),stacked()).payload['items']==[]
    extra=dict(description='Khuyến mại mẫu',quantity='1',unit=None,unit_price='1000',line_total='1000')
    source=stacked(('Khuyến mại mẫu',.1,.6),('1.000',.1,.65),('1',.48,.65),('1.000',.75,.65))
    assert run(dict(payload(),items=[extra]),source).payload['items']==[]


def test_stacked_rows_require_unique_headers_geometry_and_nearby_description():
    source=stacked()
    variants=[stacked(('SL',.48,.1)),
              replace(source,blocks=tuple(replace(b,quad=None,geometry_reason='unavailable') if b.block_id=='b4' else b for b in source.blocks)),
              replace(source,blocks=tuple(b for b in source.blocks if b.block_id not in {'b3','b7'})),
              stacked(('Món khác',.1,.20))]
    for bad in variants:
        assert run(dict(payload(),items=rows()),bad).payload['items']==[]


def test_wrong_numeric_model_cells_are_removed_without_calculating_replacements():
    row=dict(rows()[0],quantity='3',unit_price='16000',line_total='48000')
    result=run(dict(payload(),items=[row]),stacked())
    assert result.payload['items']==[dict(row,quantity=None,unit=None,unit_price=None,line_total=None)]


def test_address_as_merchant_name_stays_rejected_even_when_it_occurs_in_ocr():
    result=run(dict(payload(),merchant_name='12 đường Mẫu',merchant_address='Quận Mẫu'),
               page(('12 đường Mẫu',.1,.02),('Quận Mẫu',.1,.08)))
    assert result.payload['merchant_name'] is None
    assert result.payload['merchant_address'] is None


def test_description_edge_can_overlap_header_bottom_without_sharing_header_row():
    source=stacked()
    source=replace(source,blocks=tuple(
        replace(b,quad=tuple((x,y-(.065 if b.block_id=='b3' else .025)) for x,y in b.quad))
        if b.block_id in {'b3','b4','b5','b6'} else b
        for b in source.blocks))
    assert len(run(dict(payload(),items=rows()),source).payload['items'])==2


@pytest.mark.parametrize('context', ['Hạn sử dụng', 'Giao hàng', 'Ngày: 07/09/2024'])
def test_unlabeled_timestamp_does_not_override_another_date_context(context):
    source=page((context,.1,.01),('07/09/2024 18:32',.1,.07),
                ('Đơn giá',.1,.3),('SL',.48,.3),('Thành tiền',.75,.3))
    result=run(dict(payload(),transaction_date='2024-09-07',transaction_time='18:32'),source)
    assert result.payload['transaction_time'] is None


def test_receipt_extension_is_opt_in_and_never_applies_to_invoice_fields():
    from vietdoc.contracts.compute import ComputeContracts
    from vietdoc.contracts.ocr import ImageInfo, PreparedPage
    from vietdoc.ml.qwen_evidence import verify
    fields,_=ComputeContracts().business_fields('invoice')
    data={key:None for key in fields}
    data['items']=rows()
    image=ImageInfo(100,100,'RGB','uint8')
    prepared=PreparedPage(0,image,image,'fixture.v1','available',((1,0,0),(0,1,0),(0,0,1)),None)
    assert verify(data,stacked(),prepared,document_type='invoice')[0]['items']==[]
    assert verify(dict(payload(),items=rows()),stacked(),prepared)[0]['items']==[]


def test_unlabeled_timestamp_never_fills_a_null_or_conflicting_model_pair():
    source=page(('07/09/2024 18:32',.1,.02),('Đơn giá',.1,.2),('SL',.48,.2),('Thành tiền',.75,.2))
    for value in (None,'2024-09-08'):
        result=run(dict(payload(),transaction_date=value,transaction_time='18:32'),source)
        assert result.payload['transaction_date'] is None
        assert result.payload['transaction_time'] is None


def test_stacked_columns_and_ocr_order_do_not_define_item_identity():
    source=stacked()
    shifts={'b0':.38,'b1':-.38,'b4':.38,'b5':-.38,'b8':.38,'b9':-.38}
    source=replace(source,blocks=tuple(replace(b,quad=tuple((x+shifts.get(b.block_id,0),y) for x,y in b.quad))
                                       for b in reversed(source.blocks)))
    assert len(run(dict(payload(),items=list(reversed(rows()))),source).payload['items'])==2


def merchant_header(*extra):
    source=page(('QUÁN THỬ NGHIỆM',.4,.03),('Số 12 đường Mẫu',.1,.10),
                ('TP. Hư Cấu',.2,.17),('ĐT: 0900000000',.3,.24),
                ('HÓA ĐƠN BÁN HÀNG',.3,.31),('Số: HD-001',.3,.38),
                ('Đơn giá',.1,.50),('SL',.48,.50),('Thành tiền',.75,.50),*extra)
    widths={'b0':.2,'b1':.7,'b2':.5,'b3':.35,'b4':.45}
    return replace(source,blocks=tuple(replace(b,quad=((b.quad[0][0],b.quad[0][1]),
        (b.quad[0][0]+widths[b.block_id],b.quad[1][1]),
        (b.quad[0][0]+widths[b.block_id],b.quad[2][1]),b.quad[3]))
        if b.block_id in widths else b for b in source.blocks))


@pytest.mark.parametrize('model_name,model_address',[
    ('Số 12 đường Mẫu','TP. Hư Cấu'),(None,None),
    ('QUÁN THỬ NGHIỆM','Số 12 đường Mẫu TP. Hư Cấu'),
])
def test_unique_receipt_header_recovers_merchant_roles_and_full_multiline_source(model_name,model_address):
    source=merchant_header()
    data=dict(payload(),merchant_name=model_name,merchant_address=model_address)
    result=run(data,source)
    assert result.payload['merchant_name']=='QUÁN THỬ NGHIỆM'
    assert result.payload['merchant_address']=='Số 12 đường Mẫu TP. Hư Cấu'
    assert result.raw_candidates['model_output']==data
    for key,ids in [('merchant_name',{'b0'}),('merchant_address',{'b1','b2'})]:
        meta=next(m for m in result.field_metadata if m['path']=='/'+key)
        assert {bid for r in meta['source_regions'] for bid in r['ocr_block_ids']}==ids
        assert meta['confidence'] is None
        assert 'MERCHANT_ROLE_INFERRED' in meta['review_flags']
        assert meta['evidence_text']==result.payload[key]


@pytest.mark.parametrize('extra',[
    ('QUÁN KHÁC',.4,.01),('Khách hàng',.1,.01),('Địa chỉ giao hàng',.1,.01),
    ('Chi nhánh 2',.2,.14),('Ghi chú khác',.2,.21),
])
def test_competing_or_buyer_header_never_becomes_merchant(extra):
    result=run(dict(payload(),merchant_name=None,merchant_address=None),merchant_header(extra))
    assert result.payload['merchant_name'] is None
    assert result.payload['merchant_address'] is None


@pytest.mark.parametrize('missing',['b0','b3','b4','b5'])
def test_incomplete_header_does_not_guess_merchant_identity(missing):
    source=merchant_header();source=replace(source,blocks=tuple(b for b in source.blocks if b.block_id!=missing))
    result=run(dict(payload(),merchant_name=None,merchant_address=None),source)
    assert result.payload['merchant_name'] is None
    assert result.payload['merchant_address'] is None


def test_header_layout_uses_geometry_and_preserves_observed_spelling():
    source=merchant_header();source=replace(source,blocks=tuple(replace(b,text='QUÁN LỖI CHỮ') if b.block_id=='b0' else b for b in reversed(source.blocks)))
    result=run(dict(payload(),merchant_name='QUÁN ĐÚNG CHỮ',merchant_address=None),source)
    assert result.payload['merchant_name']=='QUÁN LỖI CHỮ'
    assert result.payload['merchant_address']=='Số 12 đường Mẫu TP. Hư Cấu'


def test_explicit_merchant_labels_are_not_overridden_by_header_inference():
    result=run(dict(payload(),merchant_name='QUÁN NHÃN',merchant_address=None),
               merchant_header(('Cửa hàng: QUÁN NHÃN',.1,.43)))
    assert result.payload['merchant_name']=='QUÁN NHÃN'
    assert result.payload['merchant_address'] is None


def test_header_missing_geometry_abstains():
    source=merchant_header();source=replace(source,blocks=tuple(replace(b,quad=None,geometry_reason='unavailable') if b.block_id=='b1' else b for b in source.blocks))
    result=run(dict(payload(),merchant_name=None,merchant_address=None),source)
    assert result.payload['merchant_address'] is None


def test_empty_buyer_address_does_not_override_complete_merchant_header():
    source=merchant_header(('Khách hàng',.1,.38),('Địa chỉ:',.1,.44))
    result=run(dict(payload(),merchant_name=None,merchant_address=None),source)
    assert result.payload['merchant_name']=='QUÁN THỬ NGHIỆM'
    assert result.payload['merchant_address']=='Số 12 đường Mẫu TP. Hư Cấu'


def test_unscoped_address_label_still_blocks_header_inference():
    result=run(dict(payload(),merchant_name=None,merchant_address=None),merchant_header(('Địa chỉ:',.1,.44)))
    assert result.payload['merchant_address'] is None


def test_partial_multiline_binding_never_recovers_the_full_address(monkeypatch):
    from vietdoc.ml import qwen_evidence as module
    original=module.BoundEvidence.__call__
    def partial(self,path,raw,ids):
        match=original(self,path,raw,ids)
        if path=='/merchant_address' and 'b2' in ids:match['source_regions']=[]
        return match
    monkeypatch.setattr(module.BoundEvidence,'__call__',partial)
    result=run(dict(payload(),merchant_name=None,merchant_address=None),merchant_header())
    assert result.payload['merchant_address'] is None
