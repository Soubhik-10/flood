from __future__ import annotations

import typing

import toolcli

import flood


help_message = """benchmark Engine API payload bodies by range

Compares legacy JSON-RPC against the REST+SSZ Engine API v2 endpoint on
the same execution node.
"""


def get_command_spec() -> toolcli.CommandSpec:
    return {
        'f': engine_bodies_range_command,
        'help': help_message,
        'args': [
            {
                'name': 'node',
                'help': 'engine/auth endpoint, e.g. [metavar]http://127.0.0.1:8551[/metavar]',  # noqa: E501
            },
            {
                'name': ['--fork'],
                'required': True,
                'help': 'REST+SSZ fork path segment, e.g. [metavar]prague[/metavar] or [metavar]amsterdam[/metavar]',  # noqa: E501
            },
            {
                'name': ['--from'],
                'dest': 'from_block',
                'type': int,
                'required': True,
                'help': 'first block number to request',
            },
            {
                'name': ['--count'],
                'type': int,
                'default': 32,
                'help': 'number of bodies per request',
            },
            {
                'name': ['--json-version'],
                'choices': ['1', '2'],
                'default': '1',
                'help': 'JSON-RPC engine_getPayloadBodiesByRange version',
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
            'http://127.0.0.1:8551 --fork prague --from 1 --count 32 --jwt-secret jwt.hex',  # noqa: E501
        ],
    }


def engine_bodies_range_command(
    node: str,
    fork: str,
    from_block: int,
    count: int,
    json_version: str,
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
    use_headers = _parse_headers(headers)
    if jwt_secret is not None:
        use_headers['Authorization'] = _create_bearer_header(jwt_secret)
    elif auth_header is not None:
        use_headers['Authorization'] = auth_header

    results = run_engine_bodies_range_benchmark(
        base_url=base_url,
        fork=fork,
        from_block=from_block,
        count=count,
        json_version=json_version,
        rates=rates,
        duration=duration,
        headers=use_headers,
        vegeta_args=vegeta_args,
        verbose=not quiet,
    )

    if output_dir is not None:
        _save_output(
            output_dir=output_dir,
            node=parsed_node,
            fork=fork,
            from_block=from_block,
            count=count,
            json_version=json_version,
            rates=rates,
            duration=duration,
            results=results,
        )

    if not quiet:
        flood.user_io.print_header('Engine bodies range benchmark')
        flood.user_io.print_metric_tables(
            results=results,
            metrics=['success', 'throughput', 'p50', 'p90', 'p99'],
            indent=4,
            comparison=True,
        )


def run_engine_bodies_range_benchmark(
    *,
    base_url: str,
    fork: str,
    from_block: int,
    count: int,
    json_version: str,
    rates: typing.Sequence[int],
    duration: int,
    headers: typing.Mapping[str, str],
    vegeta_args: str | None = None,
    verbose: bool = True,
) -> typing.Mapping[str, flood.LoadTestOutput]:
    workloads = {
        'json_rpc': _create_json_requests(
            base_url=base_url,
            version=json_version,
            from_block=from_block,
            count=count,
            headers=headers,
        ),
        'rest_ssz': _create_rest_requests(
            base_url=base_url,
            fork=fork,
            from_block=from_block,
            count=count,
            headers=headers,
        ),
    }

    results = {}
    for name, requests in workloads.items():
        if verbose:
            flood.user_io.print_timestamped(
                'Running ' + name + ' bodies-range benchmark'
            )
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
        results[name] = _list_of_maps_to_map_of_lists(sample_results)

    return results


def _create_json_requests(
    *,
    base_url: str,
    version: str,
    from_block: int,
    count: int,
    headers: typing.Mapping[str, str],
) -> typing.Sequence[flood.tests.load_tests.HttpRequest]:
    import json

    request_headers = dict(headers)
    request_headers['Content-Type'] = 'application/json'
    body = {
        'jsonrpc': '2.0',
        'id': 1,
        'method': 'engine_getPayloadBodiesByRangeV' + version,
        'params': [hex(from_block), hex(count)],
    }
    return [
        {
            'method': 'POST',
            'url': base_url + '/',
            'headers': request_headers,
            'body': json.dumps(body),
        }
    ]


def _create_rest_requests(
    *,
    base_url: str,
    fork: str,
    from_block: int,
    count: int,
    headers: typing.Mapping[str, str],
) -> typing.Sequence[flood.tests.load_tests.HttpRequest]:
    request_headers = dict(headers)
    request_headers['Accept'] = 'application/octet-stream'
    url = (
        base_url
        + '/engine/v2/'
        + fork
        + '/bodies?from='
        + str(from_block)
        + '&count='
        + str(count)
    )
    return [
        {
            'method': 'GET',
            'url': url,
            'headers': request_headers,
        }
    ]


def _parse_headers(
    headers: typing.Sequence[str] | None,
) -> dict[str, str]:
    parsed = {}
    if headers is None:
        return parsed
    for header in headers:
        if ':' not in header:
            raise Exception('invalid header, expected "Name: value"')
        name, value = header.split(':', 1)
        parsed[name.strip()] = value.strip()
    return parsed


def _create_bearer_header(jwt_secret_path: str) -> str:
    return 'Bearer ' + _create_jwt(jwt_secret_path)


def _create_jwt(jwt_secret_path: str) -> str:
    import hashlib
    import hmac
    import time

    with open(jwt_secret_path, 'r') as f:
        secret_hex = f.read().strip()
    if secret_hex.startswith('0x'):
        secret_hex = secret_hex[2:]
    secret = bytes.fromhex(secret_hex)

    header = {'alg': 'HS256', 'typ': 'JWT'}
    payload = {'iat': int(time.time())}
    signing_input = (
        _base64url_json(header) + '.' + _base64url_json(payload)
    )
    signature = hmac.new(
        secret,
        signing_input.encode(),
        hashlib.sha256,
    ).digest()
    return signing_input + '.' + _base64url(signature)


def _base64url_json(value: typing.Mapping[str, typing.Any]) -> str:
    import json

    return _base64url(
        json.dumps(value, separators=(',', ':')).encode('utf-8')
    )


def _base64url(value: bytes) -> str:
    import base64

    return base64.urlsafe_b64encode(value).rstrip(b'=').decode('ascii')


def _list_of_maps_to_map_of_lists(
    list_of_maps: typing.Sequence[typing.Mapping[typing.Any, typing.Any]]
) -> typing.Mapping[typing.Any, typing.Sequence[typing.Any]]:
    keys = list_of_maps[0].keys()
    return {key: [m[key] for m in list_of_maps] for key in keys}


def _save_output(
    *,
    output_dir: str,
    node: flood.Node,
    fork: str,
    from_block: int,
    count: int,
    json_version: str,
    rates: typing.Sequence[int],
    duration: int,
    results: typing.Mapping[str, flood.LoadTestOutput],
) -> None:
    import os
    import orjson

    os.makedirs(output_dir, exist_ok=True)
    payload = {
        'type': 'engine_bodies_range_benchmark',
        'flood_version': flood.__version__,
        'node': node,
        'fork': fork,
        'from_block': from_block,
        'count': count,
        'json_version': json_version,
        'rates': rates,
        'duration': duration,
        'results': results,
    }
    with open(os.path.join(output_dir, 'results.json'), 'wb') as f:
        f.write(orjson.dumps(payload))
