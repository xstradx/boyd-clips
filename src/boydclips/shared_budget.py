"""One aggregate reservation across SDK callers and the existing research runner.

No credentials, ledger initialization, independent allowance or network here.
All callers reuse the original runner's lock, ledger and authorization. A lost
response/accounting write remains charged at its reservation and halts reuse.
"""
from __future__ import annotations
import hashlib,importlib.util,json,re,uuid
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

CANONICAL_RUNNER=Path(r'C:\Users\natha\Documents\Codex\2026-10-14\task\opus-batch-20261016\bounded_opus.py')
# First-party standard/global rates verified 2026-10-16:
# https://platform.claude.com/docs/en/about-claude/pricing
PRICES={'claude-opus-5-5':(Decimal('4'),Decimal('20')),
        'claude-sonnet-5-5':(Decimal('2'),Decimal('10')),
        'claude-haiku-5-5':(Decimal('.10'),Decimal('.50'))}

class SharedBudgetError(RuntimeError):
    pass

def load_runner():
    if not CANONICAL_RUNNER.is_file():
        raise SharedBudgetError('Canonical shared budget runner unavailable; never create another ledger')
    spec=importlib.util.spec_from_file_location('ttt_canonical_budget_runtime',CANONICAL_RUNNER)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    if module.LEDGER.resolve().parent!=CANONICAL_RUNNER.parent.resolve() or module.LOCK.resolve().parent!=CANONICAL_RUNNER.parent.resolve():
        raise SharedBudgetError('Shared accounting locations changed')
    return module

def _plain(value):
    if hasattr(value,'model_dump'):return value.model_dump(mode='json')
    if isinstance(value,dict):return {k:_plain(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [_plain(v) for v in value]
    if isinstance(value,SimpleNamespace):return {k:_plain(v) for k,v in vars(value).items()}
    if value is None or isinstance(value,(str,int,float,bool)):return value
    raise SharedBudgetError('Response cannot be persisted for accounting')

def _usage(data,model,max_tokens):
    if data.get('model')!=model or model not in PRICES:
        raise SharedBudgetError('Unexpected served model; reservation retained')
    usage=data.get('usage')
    if not isinstance(usage,dict):raise SharedBudgetError('Missing response usage')
    for key in ('input_tokens','output_tokens'):
        if type(usage.get(key)) is not int or usage[key]<0:
            raise SharedBudgetError('Missing or invalid usage counts')
    if usage['input_tokens']>1_000_000 or usage['output_tokens']>max_tokens:
        raise SharedBudgetError('Usage exceeds reserved model/request capacity')
    if (usage.get('cache_creation_input_tokens') or usage.get('cache_read_input_tokens')
            or any((usage.get('server_tool_use') or {}).values())
            or usage.get('service_tier') not in (None,'standard')
            or usage.get('inference_geo') not in (None,'global')
            or usage.get('speed') not in (None,'standard')):
        raise SharedBudgetError('Unexpected paid feature/routing; reservation retained')
    rates=PRICES[model]
    # Haiku's >100k prompt tier applies to the entire request, not the excess.
    if model=='claude-haiku-5-5' and usage['input_tokens']>100_000:
        rates=(Decimal('.50'),Decimal('2.50'))
    amount=(Decimal(usage['input_tokens'])*rates[0]+Decimal(usage['output_tokens'])*rates[1])/1_000_000
    return usage,amount

class SharedBudget:
    def __init__(self,project='ttt'):
        if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,40}',project):
            raise ValueError('Invalid shared-budget project label')
        self.project=project
        self.last_receipt={}

    def execute(self,model,max_tokens,label,payload,call,*,prepare=None):
        if model not in PRICES or type(max_tokens) is not int or not 0<max_tokens<=32_000:
            raise SharedBudgetError('Unverified model or output capacity; no paid request')
        runner=load_runner()
        request_sha=hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True,allow_nan=False).encode()).hexdigest()
        call_label=self.project+'-sdk-'+re.sub(r'[^a-z0-9_-]','-',str(label).lower())[:55]+'-'+uuid.uuid4().hex
        try:
            with runner.exclusive_lock(runner.LOCK):
                ledger=runner.read_ledger(runner.LEDGER)
                row=runner.reserve(ledger,call_label,request_sha)
                row.update(model=model,project=self.project,caller='SdkBackend')
                # Allow only local client/argument preparation here, never HTTP.
                # A known unsent configuration error must not halt all projects.
                # Nothing is persisted unless this preflight succeeds.
                if prepare is not None:prepare()
                runner.write_json(runner.LEDGER,ledger)
                try:
                    message=call()  # The sole network call is after persisted reservation.
                    data=_plain(message)
                    out=runner.LEDGER.parent/(call_label+'.response.json')
                    runner.write_json(out,data)
                    usage,usd=_usage(data,model,max_tokens)
                    if usd>Decimal(row['reserved_usd']):raise SharedBudgetError('Actual cost exceeds reservation')
                    row.update(finished=runner.now(),response_sha256=hashlib.sha256(out.read_bytes()).hexdigest(),
                        usage=usage,served_model=model,stop_reason=data.get('stop_reason'),actual_usd=str(usd),status='settled')
                    runner.write_json(runner.LEDGER,ledger)
                    self.last_receipt={'label':call_label,'ledger':str(runner.LEDGER),'response':str(out),
                        'actual_usd':str(usd),'aggregate_committed_usd':str(runner.committed(ledger))}
                    return message
                except BaseException as exc:
                    row.update(status='unknown_reservation_retained',error_type=type(exc).__name__,finished=runner.now())
                    # Do not let a partial settlement make uncertain spend reusable.
                    row.pop('actual_usd',None);ledger['halted']=True
                    runner.write_json(runner.LEDGER,ledger)
                    raise
        except FileExistsError as exc:
            raise SharedBudgetError('Shared paid call owns accounting lock; no parallel paid request') from exc
