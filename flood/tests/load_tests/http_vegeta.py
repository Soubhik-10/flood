from __future__ import annotations

import typing

from ... import spec
from . import vegeta


class HttpRequest(typing.TypedDict, total=False):
    method: str
    url: str
    headers: typing.Mapping[str, str]
    body: bytes | str | None


def run_http_vegeta_attack(
    *,
    requests: typing.Sequence[HttpRequest],
    rate: int,
    duration: int,
    vegeta_args: str | None = None,
    verbose: bool = False,
) -> spec.LoadTestOutputDatum:
    attack = construct_http_vegeta_attack(
        requests=requests,
        verbose=verbose,
    )
    attack_output = vegeta._vegeta_attack(
        schedule_dir=attack['schedule_dir'],
        duration=duration,
        rate=rate,
        vegeta_args=vegeta_args,
        verbose=verbose,
    )
    return vegeta._create_vegeta_report(
        attack_output=attack_output,
        target_rate=rate,
        target_duration=duration,
        include_deep_output=None,
        calls=[],
    )


def construct_http_vegeta_attack(
    *,
    requests: typing.Sequence[HttpRequest],
    schedule_dir: str | None = None,
    verbose: bool = False,
) -> typing.Mapping[str, str]:
    """Create a vegeta targets file for arbitrary HTTP requests."""
    import os
    import tempfile

    if schedule_dir is None:
        schedule_dir = tempfile.mkdtemp()

    body_paths: list[str] = []
    targets_path = os.path.join(schedule_dir, 'vegeta_targets')
    with open(targets_path, 'w') as targets_file:
        for r, request in enumerate(requests):
            method = request.get('method', 'GET')
            url = request['url']
            targets_file.write(method + ' ' + url + '\n')

            for key, value in request.get('headers', {}).items():
                targets_file.write(key + ': ' + value + '\n')

            body = request.get('body')
            if body is not None:
                body_path = os.path.join(
                    schedule_dir, 'vegeta_body_' + str(r)
                )
                body_paths.append(body_path)
                mode = 'wb' if isinstance(body, bytes) else 'w'
                with open(body_path, mode) as body_file:
                    body_file.write(body)
                targets_file.write('@' + body_path + '\n')

            targets_file.write('\n')

    if verbose:
        print('running vegeta attack...')
        print('- targets:', targets_path)
        if len(body_paths) > 0:
            print('- bodies:', len(body_paths))

    return {
        'schedule_dir': schedule_dir,
        'vegeta_targets_path': targets_path,
    }
