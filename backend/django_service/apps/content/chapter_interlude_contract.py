"""Validate private CASE-001 interlude drafts; never authorize publication."""
import csv
import hashlib
import json
import re
from pathlib import Path

ROUTES = {
    'EP01': ('CH00', 'CH01', 1, 3),
    'EP02': ('CH01', 'CH02', 4, 6),
    'EP03': ('CH01', 'CH03', 7, 9),
    'EP04': ('CH02', 'CH03', 10, 13),
    'EP05': ('CH03', 'CH02', 14, 17),
    'EP06': ('CH02', 'CH04', 18, 21),
    'EP07': ('CH03', 'CH04', 22, 25),
}
SPEAKERS = {'내레이션', '동료 형사', '탐정'}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_hash(value) -> str:
    return digest(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(',', ':')).encode('utf-8'))


def read_file(root: Path, relative: str, limit: int) -> bytes:
    path = root / relative
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError(f'Invalid package path: {relative}')
    with path.open('rb') as stream:
        data = stream.read(limit + 1)
    if not 0 < len(data) <= limit:
        raise ValueError(f'Invalid file size: {relative}')
    return data


def require(condition, message):
    if not condition:
        raise ValueError(message)


def valid_text(value, limit):
    return isinstance(value, str) and 0 < len(value.strip()) <= limit and len(value) <= limit


def unique_map(items, key, expected):
    require(isinstance(items, list) and len(items) == len(expected), f'Invalid {key} count')
    result = {}
    for item in items:
        require(isinstance(item, dict), f'Invalid {key} row')
        identity = item.get(key)
        require(isinstance(identity, str) and identity in expected and identity not in result,
                f'Invalid or duplicate {key}')
        result[identity] = item
    return result


def load_interlude_drafts(package: Path) -> list[dict]:
    root = package.resolve(strict=True)
    require(root.is_dir(), 'Package directory required')
    raw = read_file(root, 'scenario/chapter_interludes.json', 1_000_000)
    data = json.loads(raw.decode('utf-8-sig'))
    require(isinstance(data, dict) and data.get('schema_version') == 1
            and data.get('case_id') == 'CASE-001'
            and data.get('content_version') == 'case001_1120'
            and data.get('status') == 'DRAFT_NOT_APPROVED', 'Invalid draft package header')
    scene_ids = {f'TR-{i:04d}' for i in range(1, 26)}
    episodes = unique_map(data.get('episodes'), 'episode_id', set(ROUTES))
    scenes = unique_map(data.get('scenes'), 'scene_id', scene_ids)
    raw_csv = read_file(root, 'scenario/image_checksums.csv', 100_000)
    reader = csv.DictReader(raw_csv.decode('utf-8-sig').splitlines())
    require({'scene_id', 'path', 'sha256', 'bytes'}.issubset(reader.fieldnames or []), 'Invalid checksum columns')
    checksums = unique_map(list(reader), 'scene_id', scene_ids)
    actual_files = {p.name for p in (root / 'images').iterdir() if p.is_file()}
    require(actual_files == {f'{sid}.webp' for sid in scene_ids}, 'Invalid image file coverage')
    rows = []
    for episode_id, (source, target, first, last) in ROUTES.items():
        episode = episodes[episode_id]
        expected_ids = [f'TR-{i:04d}' for i in range(first, last + 1)]
        require(episode.get('from_chapter') == source and episode.get('to_chapter') == target
                and episode.get('scene_ids') == expected_ids
                and episode.get('trigger') == 'SERVER_CONFIRMED_FIRST_ENTRY'
                and episode.get('review_status') == 'DRAFT'
                and valid_text(episode.get('title'), 120)
                and valid_text(episode.get('complete_label'), 120), f'Invalid episode: {episode_id}')
        for order, sid in enumerate(expected_ids, 1):
            scene = scenes[sid]
            name = f'{sid}.webp'
            relative = f'images/{name}'
            require(scene.get('episode_id') == episode_id and scene.get('target_filename') == name
                    and scene.get('image_path') == relative and scene.get('image_status') == 'REVIEW_CANDIDATE'
                    and valid_text(scene.get('title'), 120), f'Invalid scene: {sid}')
            lines = scene.get('lines')
            require(isinstance(lines, list) and 1 <= len(lines) <= 30, f'Invalid lines: {sid}')
            for line in lines:
                require(isinstance(line, dict) and set(line) == {'speaker', 'text'}
                        and isinstance(line['speaker'], str) and line['speaker'] in SPEAKERS
                        and valid_text(line['text'], 2000), f'Invalid dialogue: {sid}')
            text = '\n\n'.join(f"{line['speaker']}: {line['text']}" for line in lines)
            require(len(text) <= 5000, f'Scene text too long: {sid}')
            check = checksums[sid]
            image = read_file(root, relative, 10 * 1024**2)
            sha = digest(image)
            require(check.get('path') == relative and check.get('sha256') == sha
                    and check.get('bytes') == str(len(image)) and len(image) > 12
                    and image[:4] == b'RIFF' and image[8:12] == b'WEBP'
                    and int.from_bytes(image[4:8], 'little') + 8 == len(image), f'Image mismatch: {sid}')
            number = 200 + int(sid[-4:])
            key = f'EVT-{target}-{number:03d}'
            conditions = {'episodeId': episode_id, 'fromChapter': source, 'toChapter': target,
                          'firstEntry': True, 'sceneOrder': order, 'sceneCount': len(expected_ids)}
            payload = {'title': scene['title'], 'text': text}
            contract = {'case_id': 'CASE-001', 'content_version': 'case001_1120',
                        'source_story_id': f'STORY_{number:03d}', 'event_key': key,
                        'trigger_type': 'CHAPTER_STARTED', 'conditions': conditions,
                        'payload': payload, 'image_sha256': sha,
                        'episode_title': episode['title'], 'complete_label': episode['complete_label']}
            rows.append({**contract, 'scene_id': sid, 'image_filename': name,
                         'contract_sha256': canonical_hash(contract)})
    return rows


def approved_interlude_response(event):
    """Return only reviewed, exact-contract CHAPTER_STARTED data, or None."""
    metadata = event.metadata
    conditions = event.conditions
    payload = event.payload
    if (event.chapter.case.case_id != 'CASE-001'
        or event.trigger_type != 'CHAPTER_STARTED'
        or not all(isinstance(value, dict) for value in (metadata, conditions, payload))
        or metadata.get('review_status') != 'REVIEWED'
        or any(metadata.get(key) is not True for key in (
            'runtime_enabled', 'backend_contract_approved', 'canon_approved'))):
        return None
    sid = metadata.get('source_story_id')
    for ep, (source, target, first, last) in ROUTES.items():
        for order, number in enumerate(range(first, last + 1), 1):
            if sid != f'STORY_{200 + number:03d}':
                continue
            key = f'EVT-{target}-{200 + number:03d}'
            expected_conditions = {'episodeId': ep, 'fromChapter': source, 'toChapter': target,
                                   'firstEntry': True, 'sceneOrder': order, 'sceneCount': last - first + 1}
            if (event.event_key != key or event.chapter.code != target
                or conditions != expected_conditions
                or type(conditions.get('firstEntry')) is not bool
                or type(conditions.get('sceneOrder')) is not int
                or type(conditions.get('sceneCount')) is not int
                or metadata.get('source_scene_id') != f'TR-{number:04d}'
                or metadata.get('image_filename') != f'TR-{number:04d}.webp'
                or metadata.get('content_version') != 'case001_1120'
                or set(payload) != {'title', 'text'}
                or not valid_text(payload.get('title'), 120)
                or not valid_text(payload.get('text'), 5000)
                or not valid_text(metadata.get('episode_title'), 120)
                or not valid_text(metadata.get('complete_label'), 120)
                or not isinstance(metadata.get('image_sha256'), str)
                or not re.fullmatch(r'[0-9a-f]{64}', metadata['image_sha256'])):
                return None
            contract = {'case_id': 'CASE-001', 'content_version': 'case001_1120',
                        'source_story_id': sid, 'event_key': key, 'trigger_type': 'CHAPTER_STARTED',
                        'conditions': conditions, 'payload': payload,
                        'image_sha256': metadata['image_sha256'],
                        'episode_title': metadata['episode_title'], 'complete_label': metadata['complete_label']}
            if canonical_hash(contract) != metadata.get('contract_sha256'):
                return None
            return {'event_key': key, 'chapter': target, 'trigger_type': 'CHAPTER_STARTED',
                    'required_evidence_ids': [], **payload}
    return None
