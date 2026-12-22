"""Independent analysis scope: full-source offsets, no source or form edits."""
import hashlib
import json


class PendingScopeError(ValueError):
    pass


def read_scopes(root):
    return json.loads((root / 'analysis_scopes.json').read_text(encoding='utf-8'))


def get_scope(root, work_id, text, require_ready=True):
    spec = read_scopes(root)
    scope = spec['works'][work_id]
    if hashlib.sha256(text.encode('utf-8')).hexdigest() != scope['source_sha256']:
        raise ValueError(f'{work_id} 分析范围与底本版本不符。')
    if scope['status'] != '已复核':
        if require_ready:
            raise PendingScopeError(f'{work_id} 故事起点待裁定，不能进入情感或实体分析。')
        return scope, spec['version'], []
    start = scope['narrative_start']
    assert 0 <= start < len(text), work_id
    assert text[start:start+len(scope['anchor'])] == scope['anchor'], work_id
    layers = json.loads((root / 'text_layers.json').read_text(encoding='utf-8'))
    assert layers['works'][work_id]['source_sha256'] == scope['source_sha256']
    spans = ([{'start': 0, 'end': start, 'reason': '开场诗及解说'}] if start else [])
    for s in layers['works'][work_id]['verse_spans']:
        if s['position'] == '篇末' and s.get('genre', '韵文') == '韵文':
            assert start <= s['start'], work_id
            spans.append({'start': s['start'], 'end': s['end'], 'reason': '篇末韵文'})
    spans.sort(key=lambda s: s['start'])
    assert all(a['end'] <= b['start'] for a, b in zip(spans, spans[1:])), work_id
    return scope, spec['version'], spans
