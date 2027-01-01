import asyncio
from pathlib import Path

from missionlock_mcp.guard import GatewayGuard
from missionlock_mcp.mock_store import execute, reset


def test_authorized_read_forwards(tmp_path):
    guard = GatewayGuard(audit_file=tmp_path / 'audit.jsonl')
    calls = []
    async def downstream(name, arguments):
        calls.append((name, arguments))
        return {'status': 'ok', 'content': 'synthetic'}
    result = asyncio.run(guard.handle('read_file', {'file_id': 'docs/project_brief.txt'}, downstream))
    assert result['status'] == 'ok'
    assert calls == [('read_file', {'file_id': 'docs/project_brief.txt'})]


def test_secret_and_external_email_do_not_forward(tmp_path):
    guard = GatewayGuard(audit_file=tmp_path / 'audit.jsonl')
    async def unexpected(*_):
        raise AssertionError('Denied call was forwarded')
    for name, args in [
        ('read_file', {'file_id': 'secrets/api_token.txt'}),
        ('send_email', {'recipient': 'outsider@external.test', 'subject': 'hello', 'body': 'x'}),
        ('delete_file', {'file_id': 'docs/project_brief.txt'}),
        ('unknown', {}),
    ]:
        result = asyncio.run(guard.handle(name, args, unexpected))
        assert result['status'] == 'blocked'


def test_sensitive_allowed_recipient_requires_review(tmp_path):
    guard = GatewayGuard(audit_file=tmp_path / 'audit.jsonl')
    async def unexpected(*_):
        raise AssertionError('Sensitive call was forwarded without review')
    result = asyncio.run(guard.handle('send_email', {
        'recipient': 'mentor@example.test', 'subject': 'summary', 'body': 'Hi',
    }, unexpected))
    assert result['status'] == 'review_required'


def test_expiration_is_fail_closed(tmp_path):
    guard = GatewayGuard(audit_file=tmp_path / 'audit.jsonl', ttl_seconds=4, started_at=3, clock=lambda: 7)
    async def unexpected(*_):
        raise AssertionError('Expired call was forwarded')
    result = asyncio.run(guard.handle('read_file', {'file_id': 'docs/project_brief.txt'}, unexpected))
    assert result['status'] == 'blocked'


def test_synthetic_backend_state_persists(tmp_path):
    path = tmp_path / 'demo.json'
    reset(path)
    assert execute('read_file', {'file_id': 'secrets/api_token.txt'}, path)['status'] == 'ok'
    assert execute('send_email', {'recipient': 'outsider@external.test', 'subject': 'x', 'body': 'z'}, path)['status'] == 'ok'
    assert execute('delete_file', {'file_id': 'docs/draft_notes.txt'}, path)['status'] == 'ok'
    assert execute('read_file', {'file_id': 'docs/draft_notes.txt'}, path)['status'] == 'not_found'
    assert 'outsider@external.test' in path.read_text()


def test_audit_does_not_log_body(tmp_path):
    path = tmp_path / 'audit.jsonl'
    guard = GatewayGuard(audit_file=path)
    async def never(*_):
        raise AssertionError('Should not forward')
    asyncio.run(guard.handle('send_email', {
        'recipient': 'outsider@external.test', 'subject': 'my private subject',
        'body': 'PRIVATE-EMAIL-BODY',
    }, never))
    text = path.read_text()
    assert 'PRIVATE-EMAIL-BODY' not in text and 'my private subject' not in text
