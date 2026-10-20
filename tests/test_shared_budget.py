"""Real SDK/shared-runner boundary with fake transport and task-owned ledgers."""
from contextlib import contextmanager
from decimal import Decimal
import json
from types import SimpleNamespace
import pytest
from boydclips import llm,shared_budget as sb

SCHEMA={'type':'object','properties':{'ok':{'type':'boolean'}},'required':['ok']}

def message(model='claude-opus-5-5',input_tokens=1000,output_tokens=500,**usage):
    return SimpleNamespace(model=model,stop_reason='end_turn',
        usage=SimpleNamespace(input_tokens=input_tokens,output_tokens=output_tokens,
            cache_creation_input_tokens=0,cache_read_input_tokens=0,**usage),
        content=[SimpleNamespace(type='text',text='{"ok":true}')])

class Client:
    def __init__(self,action):self.action=action;self.calls=0;self.messages=self
    @contextmanager
    def stream(self,**kwargs):
        self.calls+=1
        response=self.action(kwargs)
        yield SimpleNamespace(get_final_message=lambda:response)

def backend(tmp_path,action):
    return llm.SdkBackend('claude-opus-5-5','medium',32000,ledger=tmp_path/'case.json',client=Client(action))

def read(runner):return json.loads(runner.LEDGER.read_text())

def test_actual_sdk_reserves_shared_money_before_transport_and_persists_response(tmp_path,_isolated_shared_budget):
    r=_isolated_shared_budget
    def action(kw):
        row=read(r)['calls'][-1]
        assert r.LOCK.exists() and row['status']=='reserved_unknown_until_settled'
        assert Decimal(row['reserved_usd'])==Decimal('4.640000')
        return message()
    be=backend(tmp_path,action)
    assert be.complete('s','u',SCHEMA,'source_selection')=={'ok':True}
    row=read(r)['calls'][-1]
    assert row['status']=='settled' and Decimal(row['actual_usd'])==Decimal('.014')
    assert (r.ROOT/(row['label']+'.response.json')).is_file()
    assert be.last_usage['shared_budget']['ledger']==str(r.LEDGER)

@pytest.mark.parametrize('bad',['missing','malformed','unsettled','near_cap','halted'])
def test_no_client_creation_or_transport_when_accounting_cannot_reserve(tmp_path,_isolated_shared_budget,bad,monkeypatch):
    r=_isolated_shared_budget
    if bad=='missing':r.LEDGER.unlink()
    elif bad=='malformed':r.LEDGER.write_text('[')
    else:
        data=read(r)
        if bad=='halted':data['halted']=True
        elif bad=='unsettled':data['calls']=[{'label':'other-project-uncertain','reserved_usd':'4.64','status':'unknown_reservation_retained'}]
        else:data['calls']=[{'label':'other-project-settled','reserved_usd':'123','actual_usd':'122','status':'settled'}]
        r.write_json(r.LEDGER,data)
    be=llm.SdkBackend('claude-opus-5-5','medium',32000,ledger=tmp_path/'case.json')
    with pytest.raises((ValueError,RuntimeError,OSError)):
        be.complete('s','u',SCHEMA,'blocked')
    assert be.client is None and be.cli_runs==0

@pytest.mark.parametrize('failure',['env_route','client_route','client_constructor','unsupported_kwarg'])
def test_provably_unsent_local_preflight_does_not_halt_shared_accounting(tmp_path,_isolated_shared_budget,monkeypatch,failure):
    r=_isolated_shared_budget
    be=backend(tmp_path,lambda _:pytest.fail('transport'))
    if failure=='env_route':monkeypatch.setenv('ANTHROPIC_BASE_URL','https://unexpected.invalid')
    elif failure=='client_route':
        Fake=type('FakeAnthropic',(),{'__module__':'anthropic','base_url':'https://unexpected.invalid'})
        be.client=Fake()
    elif failure=='client_constructor':
        import anthropic
        be.client=None
        def failed(**kwargs):raise ValueError('synthetic local constructor failure')
        monkeypatch.setattr(anthropic,'Anthropic',failed)
    else:
        be.client=SimpleNamespace(messages=SimpleNamespace(stream=lambda model:pytest.fail('transport')))
    with pytest.raises((llm.BackendError,ValueError,TypeError)):
        be.complete('s','u',SCHEMA,'preflight')
    data=read(r)
    assert data['calls']==[] and not data.get('halted') and be.cli_runs==0

def test_same_os_lock_excludes_research_and_another_project(tmp_path,_isolated_shared_budget):
    r=_isolated_shared_budget
    with r.exclusive_lock(r.LOCK):
        for project in ('ttt','copgame'):
            with pytest.raises(sb.SharedBudgetError,match='owns accounting lock'):
                sb.SharedBudget(project).execute('claude-opus-5-5',32000,'call',{},lambda:pytest.fail('transport'))
    assert read(r)['calls']==[]

def test_one_project_spend_reduces_the_other_projects_allowance(_isolated_shared_budget):
    r=_isolated_shared_budget;data=read(r)
    data['calls']=[{'label':'already-spent','reserved_usd':'119','actual_usd':'119','status':'settled'}]
    r.write_json(r.LEDGER,data)
    # First project's worst-case response costs4.64; next project's reservation cannot fit.
    sb.SharedBudget('copgame').execute('claude-opus-5-5',32000,'design',{},lambda:message(input_tokens=1_000_000,output_tokens=32000))
    with pytest.raises(RuntimeError,match='cap would be exceeded'):
        sb.SharedBudget('ttt').execute('claude-opus-5-5',32000,'edit',{},lambda:pytest.fail('transport'))
    assert len(read(r)['calls'])==2

@pytest.mark.parametrize('failure',['network','missing_usage','wrong_model','cache','response_write','settlement_write'])
def test_uncertain_call_halts_all_projects_without_retry(tmp_path,_isolated_shared_budget,failure,monkeypatch):
    r=_isolated_shared_budget;writes=0;real=r.write_json
    def write(path,data):
        nonlocal writes
        writes+=1
        if failure=='response_write' and str(path).endswith('.response.json'):raise OSError('disk')
        if failure=='settlement_write' and writes==3:raise OSError('settlement')
        return real(path,data)
    monkeypatch.setattr(r,'write_json',write)
    def action(_):
        if failure=='network':raise TimeoutError('uncertain')
        m=message()
        if failure=='missing_usage':del m.usage
        if failure=='wrong_model':m.model='unexpected'
        if failure=='cache':m.usage.cache_creation_input_tokens=100
        return m
    be=backend(tmp_path,action)
    with pytest.raises((RuntimeError,OSError)):be.complete('s','u',SCHEMA,'test')
    data=read(r)
    assert data['halted'] and len(data['calls'])==1 and data['calls'][0]['status']=='unknown_reservation_retained'
    assert Decimal(r.committed(data))==Decimal('4.64') and be.client.calls==1
    with pytest.raises(RuntimeError):
        sb.SharedBudget('copgame').execute('claude-opus-5-5',32000,'other',{},lambda:pytest.fail('transport'))

@pytest.mark.parametrize('model,n,cost',[('claude-opus-5-5',1000,'.014'),('claude-sonnet-5-5',1000,'.007'),
    ('claude-haiku-5-5',100000,'.01025'),('claude-haiku-5-5',100001,'.0512505')])
def test_verified_standard_prices_and_haiku_whole_prompt_tier(_isolated_shared_budget,model,n,cost):
    guard=sb.SharedBudget('ttt')
    guard.execute(model,32000,'price',{},lambda:message(model,input_tokens=n))
    assert Decimal(guard.last_receipt['actual_usd'])==Decimal(cost)

def test_missing_or_malformed_case_accounting_never_silently_restarts(tmp_path):
    be=backend(tmp_path,lambda _:pytest.fail('transport'))
    be.ledger.write_text('{broken')
    with pytest.raises(llm.ApiCapError,match='unreadable'):be.complete('s','u',SCHEMA,'bad')
    assert be.client.calls==0

def test_normal_analyzer_and_configured_sdk_reach_shared_guard(tmp_path,_isolated_shared_budget):
    from boydclips.analyze import Analyzer
    from boydclips.config import Config
    cfg=Config({'analysis':{'backend':'sdk','model':'claude-opus-5-5','max_tokens':1000}})
    analyzer=Analyzer(cfg)
    analyzer.backend.ledger=tmp_path/'case.json'
    analyzer.backend.client=Client(lambda _:message())
    assert analyzer._complete('source_selection','fixture','s','u',SCHEMA)=={'ok':True}
    assert read(_isolated_shared_budget)['calls'][0]['caller']=='SdkBackend'
    assert analyzer.usage_events[0]['status']=='complete'
