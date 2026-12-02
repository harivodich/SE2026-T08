"""Physical table bounds outrank an OCR engine's declared reading order."""
from vietdoc.pipeline.extraction.baseline import _table_scalar
from vietdoc.pipeline.extraction.ocr_input import snapshot_page
from vietdoc.pipeline.extraction.table import table_layout, table_rows


def test_upper_note_is_not_a_body_row_even_when_ocr_lists_it_after_headers():
    from test_qwen_evidence import page
    source=snapshot_page(page(('Tên hàng',.1,.4),('SL',.4,.4),('Thành tiền',.7,.4),
        ('Ghi chú cũ',.1,.2),('2',.4,.2),('80000',.7,.2),
        ('Phở',.1,.6),('1',.4,.6),('40000',.7,.6)))
    layout=table_layout(source,_table_scalar)
    assert layout.located and layout.geometric
    assert len(layout.rows)==1
    assert layout.rows[0]['description'][0].text=='Phở'
    assert table_rows(source,_table_scalar)==(layout.rows,True)


def test_table_body_can_precede_headers_in_ocr_order_if_physically_below():
    from test_qwen_evidence import page
    source=snapshot_page(page(('Phở',.1,.6),('1',.4,.6),('40000',.7,.6),
        ('Tên hàng',.1,.4),('SL',.4,.4),('Thành tiền',.7,.4)))
    rows,located=table_rows(source,_table_scalar)
    assert located and len(rows)==1
    assert rows[0]['description'][0].text=='Phở'
