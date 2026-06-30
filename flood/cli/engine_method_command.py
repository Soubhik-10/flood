from __future__ import annotations

import typing

import toolcli

import flood
from flood.cli import engine_bodies_range_command as shared


EngineMethod = typing.Literal[
    'newPayload',
    'forkchoiceUpdated',
    'getPayload',
    'getPayloadBodiesByHash',
    'getPayloadBodiesByRange',
    'getBlobs',
    'getClientVersion',
    'exchangeCapabilities',
]


help_message = """benchmark mapped Engine API JSON-RPC vs REST+SSZ methods

Methods with structured SSZ request bodies require
[metavar]--rest-body[/metavar] fixtures. Their JSON-RPC side can either use
[metavar]--json-body[/metavar] or method-specific generated params when
supported.
"""


def get_command_spec() -> toolcli.CommandSpec:
    return {
        'f': engine_method_command,
        'help': help_message,
        'args': [
            {
                'name': 'method',
                'choices': [
                    'newPayload',
                    'forkchoiceUpdated',
                    'getPayload',
                    'getPayloadBodiesByHash',
                    'getPayloadBodiesByRange',
                    'getBlobs',
                    'getClientVersion',
                    'exchangeCapabilities',
                ],
                'help': 'Engine API method mapping to benchmark',
            },
            {
                'name': 'node',
                'help': 'engine/auth endpoint, e.g. [metavar]http://127.0.0.1:8551[/metavar]',  # noqa: E501
            },
            {
                'name': ['--fork'],
                'help': 'REST+SSZ fork path segment for fork-scoped methods',
            },
            {
                'name': ['--json-version'],
                'help': 'legacy JSON-RPC method version suffix',
            },
            {
                'name': ['--blob-version'],
                'choices': ['1', '2', '3', '4'],
                'default': '1',
                'help': 'blob endpoint version for getBlobs',
            },
            {
                'name': ['--payload-id'],
                'help': 'payload id for getPayload, with or without 0x',
            },
            {
                'name': ['--from'],
                'dest': 'from_block',
                'type': int,
                'help': 'first block number for getPayloadBodiesByRange',
            },
            {
                'name': ['--count'],
                'type': int,
                'default': 32,
                'help': 'body count for getPayloadBodiesByRange',
            },
            {
                'name': ['--json-body'],
                'help': 'path to full JSON-RPC request body fixture',
            },
            {
                'name': ['--rest-body'],
                'help': 'path to REST+SSZ request body fixture',
            },
            {
                'name': ['--client-version'],
                'default': 'flood/v0.0.0',
                'help': 'client version header/value for identity methods',
            },
            {
                'name': ['-r', '--rates'],
                'nargs': '+',
                'type': int,
                'default': [1, 4, 16, 64],
                'help': 'request rates to test',
            },
            {
                'name': ['-d', '--duration'],
                'type': int,
                'default': 30,
                'help': 'seconds to test each rate',
            },
            {
                'name': ['--jwt-secret'],
                'help': 'path to jwt.hex used by the engine auth port',
            },
            {
                'name': ['--auth-header'],
                'help': 'complete Authorization header value, e.g. [metavar]"Bearer <jwt>"[/metavar]',  # noqa: E501
            },
            {
                'name': ['--header'],
                'dest': 'headers',
                'nargs': '+',
                'help': 'extra headers as [metavar]Name: value[/metavar]',
            },
            {
                'name': ['--vegeta-args'],
                'help': 'extra args passed to vegeta attack',
            },
            {
                'name': ['-o', '--output'],
                'dest': 'output_dir',
                'help': 'directory to save benchmark json output',
            },
            {
                'name': ['-q', '--quiet'],
                'action': 'store_true',
                'help': 'do not print summary tables',
            },
        ],
        'examples': [
            'getPayloadBodiesByRange http://127.0.0.1:8551 --fork prague --from 1 --count 32 --jwt-secret jwt.hex',  # noqa: E501
            'newPayload http://127.0.0.1:8551 --fork prague --json-version 4 --json-body new_payload.json --rest-body payload.ssz --jwt-secret jwt.hex',  # noqa: E501
        ],
    }


def engine_method_command(
    method: EngineMethod,
    node: str,
    fork: str | None,
    json_version: str | None,
    blob_version: str,
    payload_id: str | None,
    from_block: int | None,
    count: int,
    json_body: str | None,
    rest_body: str | None,
    client_version: str,
    rates: typing.Sequence[int],
    duration: int,
    jwt_secret: str | None,
    auth_header: str | None,
    headers: typing.Sequence[str] | None,
    vegeta_args: str | None,
    output_dir: str | None,
    quiet: bool,
) -> None:
    if jwt_secret is not None and auth_header is not None:
        raise Exception('specify only one of --jwt-secret or --auth-header')

    parsed_node = flood.user_io.parse_node(node, request_metadata=False)
    base_url = parsed_node['url'].rstrip('/')
    use_headers = shared._parse_headers(headers)
    if jwt_secret is not None:
        use_headers['Authorization'] = shared._create_bearer_header(jwt_secret)
    elif auth_header is not None:
        use_headers['Authorization'] = auth_header

    workloads = create_engine_method_workloads(
        method=method,
        base_url=base_url,
        fork=fork,
        json_version=json_version,
        blob_version=blob_version,
        payload_id=payload_id,
        from_block=from_block,
        count=count,
        json_body_path=json_body,
        rest_body_path=rest_body,
        client_version=client_version,
        headers=use_headers,
    )

    results = run_engine_method_benchmark(
        workloads=workloads,
        rates=rates,
        duration=duration,
        vegeta_args=vegeta_args,
        verbose=not quiet,
    )

    if output_dir is not None:
        _save_output(
            output_dir=output_dir,
            node=parsed_node,
            method=method,
            fork=fork,
            json_version=json_version,
            blob_version=blob_version,
            payload_id=payload_id,
            from_block=from_block,
            count=count,
            rates=rates,
            duration=duration,
            results=results,
        )

    if not quiet:
        flood.user_io.print_header('Engine method benchmark: ' + method)
        flood.user_io.print_metric_tables(
            results=results,
            metrics=['success', 'throughput', 'p50', 'p90', 'p99'],
            indent=4,
            comparison=True,
        )


def create_engine_method_workloads(
    *,
    method: EngineMethod,
    base_url: str,
    fork: str | None,
    json_version: str | None,
    blob_version: str,
    payload_id: str | None,
    from_block: int | None,
    count: int,
    json_body_path: str | None,
    rest_body_path: str | None,
    client_version: str,
    headers: typing.Mapping[str, str],
) -> typing.Mapping[str, typing.Sequence[flood.tests.load_tests.HttpRequest]]:
    if method == 'getPayloadBodiesByRange':
        if fork is None:
            raise Exception('--fork is required')
        if from_block is None:
            raise Exception('--from is required')
        return {
            'json_rpc': shared._create_json_requests(
                base_url=base_url,
                version=json_version or '1',
                from_block=from_block,
                count=count,
                headers=headers,
            ),
            'rest_ssz': shared._create_rest_requests(
                base_url=base_url,
                fork=fork,
                from_block=from_block,
                count=count,
                headers=headers,
            ),
        }

    json_request = _create_json_request(
        method=method,
        base_url=base_url,
        version=json_version,
        blob_version=blob_version,
        payload_id=payload_id,
        json_body_path=json_body_path,
        client_version=client_version,
        headers=headers,
    )
    rest_request = _create_rest_request(
        method=method,
        base_url=base_url,
        fork=fork,
        blob_version=blob_version,
        payload_id=payload_id,
        rest_body_path=rest_body_path,
        client_version=client_version,
        headers=headers,
    )
    return {
        'json_rpc': [json_request],
        'rest_ssz': [rest_request],
    }


def run_engine_method_benchmark(
    *,
    workloads: typing.Mapping[
        str, typing.Sequence[flood.tests.load_tests.HttpRequest]
    ],
    rates: typing.Sequence[int],
    duration: int,
    vegeta_args: str | None = None,
    verbose: bool = True,
) -> typing.Mapping[str, flood.LoadTestOutput]:
    results = {}
    for name, requests in workloads.items():
        if verbose:
            flood.user_io.print_timestamped('Running ' + name + ' benchmark')
        sample_results = []
        for rate in rates:
            if verbose:
                flood.user_io.print_timestamped(
                    name + ': rate = ' + str(rate) + ' rps'
                )
            sample_results.append(
                flood.tests.load_tests.run_http_vegeta_attack(
                    requests=requests,
                    rate=rate,
                    duration=duration,
                    vegeta_args=vegeta_args,
                    verbose=False,
                )
            )
        results[name] = shared._list_of_maps_to_map_of_lists(sample_results)
    return results


def _create_json_request(
    *,
    method: EngineMethod,
    base_url: str,
    version: str | None,
    blob_version: str,
    payload_id: str | None,
    json_body_path: str | None,
    client_version: str,
    headers: typing.Mapping[str, str],
) -> flood.tests.load_tests.HttpRequest:
    import json

    request_headers = dict(headers)
    request_headers['Content-Type'] = 'application/json'

    if json_body_path is not None:
        body = _read_text(json_body_path)
    else:
        rpc_method, params = _create_json_rpc_call(
            method=method,
            version=version,
            blob_version=blob_version,
            payload_id=payload_id,
            client_version=client_version,
        )
        body = json.dumps(
            {
                'jsonrpc': '2.0',
                'id': 1,
                'method': rpc_method,
                'params': params,
            }
        )

    return {
        'method': 'POST',
        'url': base_url + '/',
        'headers': request_headers,
        'body': body,
    }


def _create_rest_request(
    *,
    method: EngineMethod,
    base_url: str,
    fork: str | None,
    blob_version: str,
    payload_id: str | None,
    rest_body_path: str | None,
    client_version: str,
    headers: typing.Mapping[str, str],
) -> flood.tests.load_tests.HttpRequest:
    request_headers = dict(headers)
    request_headers['Accept'] = (
        'application/json'
        if method in ['getClientVersion', 'exchangeCapabilities']
        else 'application/octet-stream'
    )

    http_method, path, needs_body = _create_rest_endpoint(
        method=method,
        fork=fork,
        blob_version=blob_version,
        payload_id=payload_id,
    )
    if method == 'getClientVersion':
        request_headers['X-Engine-Client-Version'] = client_version

    request: flood.tests.load_tests.HttpRequest = {
        'method': http_method,
        'url': base_url + path,
        'headers': request_headers,
    }
    if needs_body:
        if rest_body_path is None:
            raise Exception('--rest-body is required for ' + method)
        request_headers['Content-Type'] = 'application/octet-stream'
        request['body'] = _read_bytes(rest_body_path)
    return request


def _create_json_rpc_call(
    *,
    method: EngineMethod,
    version: str | None,
    blob_version: str,
    payload_id: str | None,
    client_version: str,
) -> tuple[str, typing.Sequence[typing.Any]]:
    if method == 'newPayload':
        raise Exception('--json-body is required for newPayload')
    if method == 'forkchoiceUpdated':
        raise Exception('--json-body is required for forkchoiceUpdated')
    if method == 'getPayloadBodiesByHash':
        raise Exception('--json-body is required for getPayloadBodiesByHash')
    if method == 'getBlobs':
        raise Exception('--json-body is required for getBlobs')
    if method == 'getPayload':
        if payload_id is None:
            raise Exception('--payload-id is required for getPayload')
        return ('engine_getPayloadV' + (version or '1'), [payload_id])
    if method == 'getClientVersion':
        return (
            'engine_getClientVersionV1',
            [
                {
                    'code': 'FL',
                    'name': 'flood',
                    'version': client_version,
                    'commit': '',
                }
            ],
        )
    if method == 'exchangeCapabilities':
        return ('engine_exchangeCapabilities', [[]])
    raise Exception('unsupported method: ' + method)


def _create_rest_endpoint(
    *,
    method: EngineMethod,
    fork: str | None,
    blob_version: str,
    payload_id: str | None,
) -> tuple[str, str, bool]:
    if method in [
        'newPayload',
        'forkchoiceUpdated',
        'getPayload',
        'getPayloadBodiesByHash',
    ] and fork is None:
        raise Exception('--fork is required for ' + method)

    if method == 'newPayload':
        return ('POST', '/engine/v2/' + str(fork) + '/payloads', True)
    if method == 'forkchoiceUpdated':
        return ('POST', '/engine/v2/' + str(fork) + '/forkchoice', True)
    if method == 'getPayload':
        if payload_id is None:
            raise Exception('--payload-id is required for getPayload')
        return (
            'GET',
            '/engine/v2/' + str(fork) + '/payloads/' + _strip_0x(payload_id),
            False,
        )
    if method == 'getPayloadBodiesByHash':
        return ('POST', '/engine/v2/' + str(fork) + '/bodies/hash', True)
    if method == 'getBlobs':
        return ('POST', '/engine/v2/blobs/v' + blob_version, True)
    if method == 'getClientVersion':
        return ('GET', '/engine/v2/identity', False)
    if method == 'exchangeCapabilities':
        return ('GET', '/engine/v2/capabilities', False)
    raise Exception('unsupported method: ' + method)


def _read_text(path: str) -> str:
    with open(path, 'r') as f:
        return f.read()


def _read_bytes(path: str) -> bytes:
    with open(path, 'rb') as f:
        return f.read()


def _strip_0x(value: str) -> str:
    if value.startswith('0x'):
        return value[2:]
    return value


def _save_output(
    *,
    output_dir: str,
    node: flood.Node,
    method: EngineMethod,
    fork: str | None,
    json_version: str | None,
    blob_version: str,
    payload_id: str | None,
    from_block: int | None,
    count: int,
    rates: typing.Sequence[int],
    duration: int,
    results: typing.Mapping[str, flood.LoadTestOutput],
) -> None:
    import os
    import orjson

    os.makedirs(output_dir, exist_ok=True)
    payload = {
        'type': 'engine_method_benchmark',
        'flood_version': flood.__version__,
        'node': node,
        'method': method,
        'fork': fork,
        'json_version': json_version,
        'blob_version': blob_version,
        'payload_id': payload_id,
        'from_block': from_block,
        'count': count,
        'rates': rates,
        'duration': duration,
        'results': results,
    }
    with open(os.path.join(output_dir, 'results.json'), 'wb') as f:
        f.write(orjson.dumps(payload))
