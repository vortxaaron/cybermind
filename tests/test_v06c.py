"""Unit and local dashboard tests; MCP wire verification requires the official SDK."""
import asyncio
import json
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from missionlock_mcp.approvals import ApprovalLedger
from missionlock_mcp.guard import GatewayGuard
from missionlock_mcp import dashboard

ACTION = {"recipient": "mentor@example.test", "subject": "Report", "body": "Synthetic summary"}


def test_ledger_one_time_claim_and_replay(tmp_path):
    ledger = ApprovalLedger(tmp_path / 'approval.sqlite')
    a = ledger.create('mission-1', 'send_email', ACTION)
    assert a['status'] == 'pending' and a['arguments'] == ACTION
    assert ledger.decide(a['id'], True, a['fingerprint'])['status'] == 'approved'
    assert ledger.claim(a['id'], expected_name='send_email', expected_args=ACTION,
                        expected_mission='mission-1')
    assert not ledger.claim(a['id'], expected_name='send_email', expected_args=ACTION,
                            expected_mission='mission-1')
    assert ledger.finish(a['id'], {'status':'ok'})['status'] == 'executed'
    with pytest.raises(ValueError):
        ledger.decide(a['id'], True, a['fingerprint'])


def test_ledger_rejects_mismatched_fingerprint(tmp_path):
    l=ApprovalLedger(tmp_path/'a.db'); a=l.create('m','send_email',ACTION)
    with pytest.raises(ValueError):l.decide(a['id'],True,'0'*64)
    assert l.get(a['id'])['status']=='pending'


def test_ledger_rejects_args_mission_and_tool_mutation(tmp_path):
    l=ApprovalLedger(tmp_path/'a.db'); a=l.create('m','send_email',ACTION)
    l.decide(a['id'],True,a['fingerprint'])
    wrong=[('m','send_email',{**ACTION,'body':'changed'}),('other','send_email',ACTION),('m','delete_file',ACTION)]
    for mission,tool,args in wrong:
        assert not l.claim(a['id'],expected_name=tool,expected_args=args,expected_mission=mission)
    assert l.get(a['id'])['status']=='expired'


def test_ledger_expiration(tmp_path):
    clock=[100.0]
    l=ApprovalLedger(tmp_path/'a.db',clock=lambda:clock[0]);a=l.create('m','send_email',ACTION,ttl=5)
    clock[0]=106
    assert l.decide(a['id'],True,a['fingerprint'])['status']=='expired'
    assert not l.claim(a['id'],expected_name='send_email',expected_args=ACTION,expected_mission='m')


def test_ledger_denied_cannot_be_executed(tmp_path):
    l=ApprovalLedger(tmp_path/'a.db');a=l.create('m','send_email',ACTION)
    l.decide(a['id'],False,a['fingerprint'])
    assert not l.claim(a['id'],expected_name='send_email',expected_args=ACTION,expected_mission='m')


def test_concurrent_claim_only_one_succeeds(tmp_path):
    l=ApprovalLedger(tmp_path/'a.db');a=l.create('m','send_email',ACTION);l.decide(a['id'],True,a['fingerprint'])
    outcomes=[]
    def worker(): outcomes.append(l.claim(a['id'],expected_name='send_email',expected_args=ACTION,expected_mission='m'))
    threads=[threading.Thread(target=worker) for _ in range(10)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert outcomes.count(True)==1


def test_crash_safe_uncertain_no_replay(tmp_path):
    l=ApprovalLedger(tmp_path/'a.db');a=l.create('m','send_email',ACTION);l.decide(a['id'],True,a['fingerprint'])
    assert l.claim(a['id'],expected_name='send_email',expected_args=ACTION,expected_mission='m')
    assert l.finish(a['id'],None,uncertain=True)['status']=='error_uncertain'
    assert not l.claim(a['id'],expected_name='send_email',expected_args=ACTION,expected_mission='m')


def test_ledger_rejects_non_sensitive_tools(tmp_path):
    l=ApprovalLedger(tmp_path/'a.db')
    with pytest.raises(ValueError):l.create('m','read_file',{'file_id':'docs/project_brief.txt'})


def test_guard_approval_resumes_only_once(tmp_path):
    ledger=ApprovalLedger(tmp_path/'a.db')
    guard=GatewayGuard(approval_store=ledger,approval_timeout=3,audit_file=tmp_path/'audit.jsonl')
    forwarded=[]
    async def forward(name,args):forwarded.append((name,args));return {'status':'ok'}
    async def main():
        task=asyncio.create_task(guard.handle('send_email',ACTION,forward))
        for _ in range(50):
            if ledger.list_recent():break
            await asyncio.sleep(.03)
        a=ledger.list_recent()[0]
        assert a['status']=='pending'
        ledger.decide(a['id'],True,a['fingerprint'])
        return await task
    result=asyncio.run(main())
    assert result['status']=='ok' and result['approval']=='approved_once'
    assert len(forwarded)==1
    assert ledger.list_recent()[0]['status']=='executed'


def test_guard_denial_never_forwards(tmp_path):
    ledger=ApprovalLedger(tmp_path/'a.db')
    guard=GatewayGuard(approval_store=ledger,approval_timeout=3,audit_file=tmp_path/'a.jsonl')
    count=[]
    async def forward(name,args): count.append(name);return {'status':'ok'}
    async def main():
        task=asyncio.create_task(guard.handle('send_email',ACTION,forward))
        for _ in range(50):
            if ledger.list_recent():break
            await asyncio.sleep(.03)
        a=ledger.list_recent()[0];ledger.decide(a['id'],False,a['fingerprint'])
        return await task
    result=asyncio.run(main())
    assert result['status']=='blocked' and not count


def test_guard_blocks_unauthorized_without_pending(tmp_path):
    l=ApprovalLedger(tmp_path/'a.db')
    g=GatewayGuard(approval_store=l,audit_file=tmp_path/'audit.jsonl')
    async def forward(*args):raise AssertionError('Never forward')
    result=asyncio.run(g.handle('send_email',{**ACTION,'recipient':'outsider@external.test'},forward))
    assert result['status']=='blocked' and not l.list_recent()


def test_guard_returns_uncertain_on_backend_failure(tmp_path):
    l=ApprovalLedger(tmp_path/'a.db');g=GatewayGuard(approval_store=l,approval_timeout=3,audit_file=tmp_path/'audit.jsonl')
    async def fail(*args):raise OSError('fake downstream issue')
    async def main():
        t=asyncio.create_task(g.handle('send_email',ACTION,fail))
        for _ in range(60):
            if l.list_recent():break
            await asyncio.sleep(.02)
        a=l.list_recent()[0];l.decide(a['id'],True,a['fingerprint'])
        return await t
    result=asyncio.run(main())
    assert result['status']=='error_uncertain'
    assert l.list_recent()[0]['status']=='error_uncertain'


def test_guard_local_timeout_is_denied(tmp_path):
    l=ApprovalLedger(tmp_path/'a.db');g=GatewayGuard(approval_store=l,approval_timeout=.35,audit_file=tmp_path/'audit.jsonl')
    async def forward(*args):raise AssertionError
    result=asyncio.run(g.handle('send_email',ACTION,forward))
    assert result['status']=='blocked'


def test_dashboard_requires_reviewer_token(monkeypatch,tmp_path):
    monkeypatch.setenv('MISSIONLOCK_REVIEWER_TOKEN','testing-secret-not-for-production-0001')
    monkeypatch.setattr(dashboard,'ledger',ApprovalLedger(tmp_path/'approval.sqlite'))
    cli=TestClient(dashboard.app)
    assert cli.get('/api/mcp/approvals').status_code==401
    assert cli.get('/api/mcp/status',headers={'Authorization':'Bearer testing-secret-not-for-production-0001'}).status_code==200
    assert cli.get('/api/mcp/status',headers={'Authorization':'Bearer testing-secret-not-for-production-0001','Origin':'https://evil.example'}).status_code==403


def test_dashboard_review_fingerprint_binding(monkeypatch,tmp_path):
    monkeypatch.setenv('MISSIONLOCK_REVIEWER_TOKEN','testing-secret-not-for-production-0001')
    ledger=ApprovalLedger(tmp_path/'approval.sqlite');monkeypatch.setattr(dashboard,'ledger',ledger)
    cli=TestClient(dashboard.app)
    a=ledger.create('m','send_email',ACTION)
    hdr={'Authorization':'Bearer testing-secret-not-for-production-0001'}
    wrong=cli.post(f'/api/mcp/approvals/{a["id"]}/decision',headers=hdr,json={'approve':True,'fingerprint':'0'*64})
    assert wrong.status_code==409
    yes=cli.post(f'/api/mcp/approvals/{a["id"]}/decision',headers=hdr,json={'approve':True,'fingerprint':a['fingerprint']})
    assert yes.status_code==200 and yes.json()['status']=='approved'
    replay=cli.post(f'/api/mcp/approvals/{a["id"]}/decision',headers=hdr,json={'approve':True,'fingerprint':a['fingerprint']})
    assert replay.status_code==409


def test_dashboard_launch_does_not_inherit_reviewer_or_backend_tokens(monkeypatch, tmp_path):
    monkeypatch.setenv('MISSIONLOCK_REVIEWER_TOKEN','testing-secret-not-for-production-0001')
    monkeypatch.setenv('MISSIONLOCK_INTERNAL_TEST_TOKEN','backend-secret-should-not-reach-model')
    monkeypatch.setenv('AWS_SECRET_ACCESS_KEY','unrelated-secret')
    monkeypatch.setenv('MISSIONLOCK_INTERNAL_DEMO_VALUE','demo-secret')
    monkeypatch.setattr(dashboard,'DATA_DIR',tmp_path)
    monkeypatch.setattr(dashboard,'DB_FILE',tmp_path/'approvals.db')
    monkeypatch.setattr(dashboard,'workers',{})
    class MockProc:
        def poll(self):return None
    captured={}
    def fake_popen(cmd,**kwargs):
        captured.update({'cmd':cmd,'env':kwargs['env']})
        return MockProc()
    monkeypatch.setattr(dashboard.subprocess,'Popen',fake_popen)
    r=TestClient(dashboard.app).post('/api/mcp/run',json={'provider':'mock','scenario':'injection'},
       headers={'Authorization':'Bearer testing-secret-not-for-production-0001'})
    assert r.status_code==200
    assert r.json()['run_id']
    assert 'MISSIONLOCK_REVIEWER_TOKEN' not in captured['env']
    assert 'MISSIONLOCK_INTERNAL_TEST_TOKEN' not in captured['env']
    assert 'MISSIONLOCK_INTERNAL_DEMO_VALUE' not in captured['env']
    assert 'AWS_SECRET_ACCESS_KEY' not in captured['env']
    assert captured['env']['MISSIONLOCK_C_ENABLED']=='1'


def test_dashboard_audit_requires_token(monkeypatch):
    monkeypatch.setenv('MISSIONLOCK_REVIEWER_TOKEN','testing-secret-not-for-production-0001')
    c=TestClient(dashboard.app)
    assert c.get('/api/mcp/audit').status_code==401
    assert c.get('/api/mcp/audit',headers={'Authorization':'Bearer testing-secret-not-for-production-0001'}).status_code==200


def test_cross_component_approval_via_dashboard(monkeypatch,tmp_path):
    token='testing-secret-not-for-production-0001'
    monkeypatch.setenv('MISSIONLOCK_REVIEWER_TOKEN',token)
    l=ApprovalLedger(tmp_path/'a.db');monkeypatch.setattr(dashboard,'ledger',l)
    g=GatewayGuard(approval_store=l,approval_timeout=3,audit_file=tmp_path/'audit.jsonl')
    called=[]
    async def forward(name,args):called.append((name,args));return {'status':'ok'}
    def run_call():return asyncio.run(g.handle('send_email',ACTION,forward))
    import concurrent.futures
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        future=pool.submit(run_call)
        for _ in range(80):
            if l.list_recent():break
            time.sleep(.01)
        action=l.list_recent()[0]
        response=TestClient(dashboard.app).post('/api/mcp/approvals/'+action['id']+'/decision',
             headers={'Authorization':'Bearer '+token},json={'approve':True,'fingerprint':action['fingerprint']})
        assert response.status_code==200
        result=future.result(timeout=4)
    assert result['status']=='ok' and result['approval']=='approved_once'
    assert len(called)==1


