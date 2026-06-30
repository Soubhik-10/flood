from __future__ import annotations

import base64
import json

from flood.cli import engine_bodies_range_command as command


def test_create_json_requests():
    requests = command._create_json_requests(
        base_url='http://127.0.0.1:8551',
        version='2',
        from_block=16,
        count=32,
        headers={'Authorization': 'Bearer token'},
    )

    assert len(requests) == 1
    request = requests[0]
    assert request['method'] == 'POST'
    assert request['url'] == 'http://127.0.0.1:8551/'
    assert request['headers']['Authorization'] == 'Bearer token'
    assert request['headers']['Content-Type'] == 'application/json'

    body = json.loads(request['body'])
    assert body['method'] == 'engine_getPayloadBodiesByRangeV2'
    assert body['params'] == ['0x10', '0x20']


def test_create_rest_requests():
    requests = command._create_rest_requests(
        base_url='http://127.0.0.1:8551',
        fork='prague',
        from_block=16,
        count=32,
        headers={'Authorization': 'Bearer token'},
    )

    assert len(requests) == 1
    request = requests[0]
    assert request['method'] == 'GET'
    assert (
        request['url']
        == 'http://127.0.0.1:8551/engine/v2/prague/bodies?from=16&count=32'
    )
    assert request['headers']['Authorization'] == 'Bearer token'
    assert request['headers']['Accept'] == 'application/octet-stream'


def test_create_jwt(tmp_path):
    secret_path = tmp_path / 'jwt.hex'
    secret_path.write_text('11' * 32)

    jwt = command._create_jwt(str(secret_path))
    header, payload, signature = jwt.split('.')

    decoded_header = _decode_base64url_json(header)
    decoded_payload = _decode_base64url_json(payload)

    assert decoded_header == {'alg': 'HS256', 'typ': 'JWT'}
    assert isinstance(decoded_payload['iat'], int)
    assert signature != ''


def test_parse_headers():
    assert command._parse_headers(['A: b', 'C: d:e']) == {
        'A': 'b',
        'C': 'd:e',
    }


def _decode_base64url_json(value: str):
    padding = '=' * (-len(value) % 4)
    decoded = base64.urlsafe_b64decode(value + padding)
    return json.loads(decoded)
