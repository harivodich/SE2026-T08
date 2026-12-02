"""Build-time source fetch cannot accept substituted or oversized executable code."""
from hashlib import sha1, sha256
from io import BytesIO
from unittest.mock import patch

import pytest

from scripts import provision_vietocr_runtime as provision


def fixture_manifest(raw):
    blob = b'blob '+str(len(raw)).encode()+b'\0'+raw
    return dict(commit=provision.UPSTREAM_COMMIT,
        files={'LICENSE': dict(bytes=len(raw), sha256=sha256(raw).hexdigest(), git_blob=sha1(blob).hexdigest())})


def test_source_fetch_uses_fixed_commit_and_verifies_both_hashes(tmp_path):
    raw = b'fictional source fixture'
    with patch.object(provision, 'upstream_manifest', return_value=fixture_manifest(raw)), \
         patch.object(provision, 'urlopen', return_value=BytesIO(raw)) as fetch:
        provision.download_sources(tmp_path/'source')
    assert (tmp_path/'source/LICENSE').read_bytes() == raw
    assert fetch.call_args.args[0] == f'https://raw.githubusercontent.com/pbcquoc/vietocr/{provision.UPSTREAM_COMMIT}/LICENSE'
    assert fetch.call_args.kwargs['timeout'] == 30


@pytest.mark.parametrize('received', [b'altered code', b'correct code but unexpected extra bytes'])
def test_wrong_or_oversized_source_is_not_written(tmp_path, received):
    expected = b'correct code'
    with patch.object(provision, 'upstream_manifest', return_value=fixture_manifest(expected)), \
         patch.object(provision, 'urlopen', return_value=BytesIO(received)):
        with pytest.raises(ValueError, match='source'):
            provision.download_sources(tmp_path/'source')
    assert not (tmp_path/'source/LICENSE').exists()


def test_existing_output_is_never_overwritten(tmp_path):
    source = tmp_path/'source'
    source.mkdir()
    marker = source/'keep.txt'
    marker.write_text('unrelated input')
    with pytest.raises(FileExistsError):
        provision.download_sources(source)
    assert marker.read_text() == 'unrelated input'
