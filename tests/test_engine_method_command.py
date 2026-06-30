from __future__ import annotations

import json

from flood.cli import engine_method_command as command


def test_get_payload_workloads():
    workloads = command.create_engine_method_workloads(
        method='getPayload',
        base_url='http://127.0.0.1:8551',
        fork='prague',
        json_version='4',
        blob_version='1',
        payload_id='0x0102030405060708',
        from_block=None,
        count=32,
        json_body_path=None,
        rest_body_path=None,
        client_version='flood/test',
        headers={'Authorization': 'Bearer token'},
    )

    json_request = workloads['json_rpc'][0]
    rest_request = workloads['rest_ssz'][0]

    assert json_request['method'] == 'POST'
    assert json_request['url'] == 'http://127.0.0.1:8551/'
    body = json.loads(json_request['body'])
    assert body['method'] == 'engine_getPayloadV4'
    assert body['params'] == ['0x0102030405060708']

    assert rest_request['method'] == 'GET'
    assert (
        rest_request['url']
        == 'http://127.0.0.1:8551/engine/v2/prague/payloads/0102030405060708'
    )
    assert rest_request['headers']['Accept'] == 'application/octet-stream'


def test_capabilities_workloads():
    workloads = command.create_engine_method_workloads(
        method='exchangeCapabilities',
        base_url='http://127.0.0.1:8551',
        fork=None,
        json_version=None,
        blob_version='1',
        payload_id=None,
        from_block=None,
        count=32,
        json_body_path=None,
        rest_body_path=None,
        client_version='flood/test',
        headers={},
    )

    json_request = workloads['json_rpc'][0]
    rest_request = workloads['rest_ssz'][0]

    assert json.loads(json_request['body'])['method'] == (
        'engine_exchangeCapabilities'
    )
    assert rest_request['method'] == 'GET'
    assert rest_request['url'] == 'http://127.0.0.1:8551/engine/v2/capabilities'
    assert rest_request['headers']['Accept'] == 'application/json'


def test_identity_workloads():
    workloads = command.create_engine_method_workloads(
        method='getClientVersion',
        base_url='http://127.0.0.1:8551',
        fork=None,
        json_version=None,
        blob_version='1',
        payload_id=None,
        from_block=None,
        count=32,
        json_body_path=None,
        rest_body_path=None,
        client_version='flood/test',
        headers={},
    )

    rest_request = workloads['rest_ssz'][0]

    assert rest_request['method'] == 'GET'
    assert rest_request['url'] == 'http://127.0.0.1:8551/engine/v2/identity'
    assert rest_request['headers']['X-Engine-Client-Version'] == 'flood/test'


def test_fixture_backed_payload_workloads(tmp_path):
    json_body = tmp_path / 'new_payload.json'
    rest_body = tmp_path / 'new_payload.ssz'
    json_body.write_text('{"jsonrpc":"2.0","id":1}')
    rest_body.write_bytes(b'\x01\x02')

    workloads = command.create_engine_method_workloads(
        method='newPayload',
        base_url='http://127.0.0.1:8551',
        fork='prague',
        json_version='4',
        blob_version='1',
        payload_id=None,
        from_block=None,
        count=32,
        json_body_path=str(json_body),
        rest_body_path=str(rest_body),
        client_version='flood/test',
        headers={},
    )

    json_request = workloads['json_rpc'][0]
    rest_request = workloads['rest_ssz'][0]

    assert json_request['body'] == '{"jsonrpc":"2.0","id":1}'
    assert rest_request['method'] == 'POST'
    assert rest_request['url'] == (
        'http://127.0.0.1:8551/engine/v2/prague/payloads'
    )
    assert rest_request['headers']['Content-Type'] == 'application/octet-stream'
    assert rest_request['body'] == b'\x01\x02'


def test_missing_fixture_rejected():
    try:
        command.create_engine_method_workloads(
            method='forkchoiceUpdated',
            base_url='http://127.0.0.1:8551',
            fork='prague',
            json_version='3',
            blob_version='1',
            payload_id=None,
            from_block=None,
            count=32,
            json_body_path=None,
            rest_body_path=None,
            client_version='flood/test',
            headers={},
        )
    except Exception as exc:
        assert '--json-body is required' in str(exc)
    else:
        raise AssertionError('expected missing fixture error')
