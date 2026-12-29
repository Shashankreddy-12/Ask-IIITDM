param([switch]$Resume,[switch]$PlanOnly)
$ErrorActionPreference="Stop"
$out="data/processed/v2-final.jsonl"
$ledger="data/processed/v2-final-attempts.txt"
if(!$Resume -and ((Test-Path $out) -or (Test-Path $ledger))){throw "Already started. Do not repeat."}
if((Get-FileHash eval/datasets/v2-final/cases.tsv).Hash -ne '42ad9b13ef71b3a28448c8a6cbc5fcdb0c1f4871f83067b1f03374a1488068de'){throw "Cases changed"}
$cases=Import-Csv eval/datasets/v2-final/cases.tsv -Encoding UTF8 -Delimiter "`t" | Select-Object id,question
if($cases.Count -ne 30){throw 'Expected 30 cases'}
$budget=19
if($Resume){
    $done=@(Get-Content $out -Encoding UTF8 | ForEach-Object { ConvertFrom-Json -InputObject $_ })
    $attempts=@(Get-Content $ledger -Encoding UTF8)
    $online=@($done | Where-Object { $null -ne $_.quota } | Select-Object -ExpandProperty id)
    if($done.Count -lt 27 -or ($online -join ',') -ne ($attempts -join ',') -or
       @($done.id | Sort-Object -Unique).Count -ne $done.Count){throw 'Review incomplete or duplicate attempts first'}
    $cases=@($cases | Where-Object { $_.id -notin $done.id })
    if(!$cases.Count){Write-Output 'All cases finished'; return}
    if(@($cases | Where-Object { $_.id -notin @('T22','T23','T24') }).Count){throw 'Unexpected pending case'}
    $budget=[Math]::Min($cases.Count+1,19-$attempts.Count)
}
if($PlanOnly){Write-Output ($cases.id -join ', '); return}
if ((docker image inspect ask-iiitdm-beta-api:sections-v2-candidate --format '{{.Id}}') -ne 'sha256:eec5a53aebfd0b1e282d076eb99fbd01bfe3ff8daa25a1546dcbb8d0357a4a2d') {throw "Candidate changed"}
$old=ConvertTo-Json -InputObject @($cases)
$code="import json;budget=$budget;cases=json.loads(r'''$old''')`n"+@'
from deploy.beta.app import app,answer_service
from apps.api.app.answering.contracts import AnswerRequest
from apps.api.app.answering.grounded import GroundedTrace
from apps.api.app.answering import generation as gen
while not hasattr(app,'dependency_overrides'):app=app.app
svc=app.dependency_overrides[answer_service]()
assert type(svc).__name__=='SectionAnswerService'
import httpx,groq,time
gen.MAX_ATTEMPTS=1
assert not svc.generator.retry_transient
remaining=budget
headers={}
calls=0
next_at=0
def before(req):
    global calls
    assert calls<budget and remaining>1
    time.sleep(max(0,next_at-time.monotonic()))
    calls+=1
    print("ATTEMPT"+r["id"],flush=True)
def after(resp):
    global remaining,next_at
    remaining=min(budget-calls,int(resp.headers.get("x-ratelimit-remaining-requests",0)))
    available=int(resp.headers.get("x-ratelimit-remaining-tokens",0))
    cap=int(resp.headers.get("x-ratelimit-limit-tokens",8000))
    next_at=time.monotonic()+max(15,(min(cap,6550)-available)*60/cap+2)
    headers.update(provider_remaining=resp.headers.get("x-ratelimit-remaining-requests"),http=resp.status_code,requests=remaining,tokens=available,token_limit=cap,retry_after=resp.headers.get('retry-after'))
    print(calls,headers,flush=True)
    if resp.status_code in (401,403,429) or resp.status_code>=500: remaining=0
def factory(**kw):
    return groq.Groq(**kw,http_client=httpx.Client(event_hooks={"request":[before],"response":[after]}))
svc.generator.client_factory=factory
assert svc.generator.model=="openai/gpt-oss-20b"
class Pending(Exception):pass
generate=svc.generator.generate
def gate(*args):
    if not online:raise Pending
    return generate(*args)
svc.generator.generate=gate
queue=[]
for online in (False,True):
    for r in (queue if online else cases):
        if online and (remaining<=1 or calls>=budget):break
        t=GroundedTrace()
        try:
            a=svc.answer(AnswerRequest(query=r['question']),trace=t)
            data=dict(result=a.model_dump(mode="json"))
        except Pending:
            print(r["id"],"admitted",len(t.selected),flush=True)
            queue.append(r)
            continue
        except gen.GenerationError as e:
            data=dict(error=e.code)
        print(r["id"],data.get('error') or a.status,t.decision_reason,flush=True)
        print("ROW"+json.dumps(dict(id=r["id"],**data,quota=headers.copy() if online else None,checks=t.checks,reason=t.decision_reason,selected=t.selected,remaining=remaining if online else None)),flush=True)
        if data.get('error'):break
    if not online:print('Need Groq:',len(queue),flush=True)
'@
$enc=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($code))
$enc | docker compose -f compose.v2.yml -f eval/datasets/v2-multipart/candidate.yml run --no-deps --pull never --rm -T sections python -c "import base64,sys;exec(base64.b64decode(sys.stdin.read()))" | ForEach-Object { if($_.StartsWith("ATTEMPT")){Add-Content -Encoding UTF8 $ledger $_.Substring(7)}elseif($_.StartsWith('ROW')) {Add-Content -Encoding UTF8 $out $_.Substring(3)}else{Write-Output $_} }
if($LASTEXITCODE){throw "Stopped. Check partial results before further work."}
