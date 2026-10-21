#!/usr/bin/env python3
"""Re-audit existing correct electrical models after requirement-observation fixes."""
import hashlib
import json
from pathlib import Path
import shutil
import time
from feeder_agents.agent_results import design_output, read_grid_result
from feeder_agents.research_intent import audit_research_delivery

root=Path('experiments/core_intent_matrix_20261021').resolve()
for name in ['phase_balancing_1','phase_balancing_2','phase_balancing_3','topology_analysis_1','topology_analysis_2']:
    source=root/'batch'/name;folder=root/'audit_refresh'/name
    if (folder/'evaluation.json').exists() and json.loads((folder/'evaluation.json').read_text()).get('acceptance_only_refresh'):raise ValueError('Refusing to replace a completed audit record')
    before={str(p.relative_to(source)):hashlib.sha256(p.read_bytes()).hexdigest() for p in source.rglob('feeder.json')}
    if not folder.exists():shutil.copytree(source,folder)
    row=json.loads((folder/'evaluation.json').read_text());started=time.monotonic()
    result=json.loads((folder/'designs/design/result.json').read_text())
    brief=json.loads((folder/'designs/design/brief.json').read_text())
    audit=audit_research_delivery(brief,read_grid_result(folder,'design','experiment'))
    result['research_design_acceptance']=audit
    result['status']='completed' if audit['accepted'] else 'completed_unaccepted'
    result['design_directory']=str(folder/'designs/design')
    result['outcome']['directory']=str(folder/'experiments/design')
    result['verified_report']='Existing exported model reloaded and assessed with corrected requirement observations.\nResearch design acceptance: '+str(audit['accepted'])
    for filename,data in [('result.json',result),('research_design_acceptance.json',audit)]:
        (folder/'designs/design'/filename).write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
    (folder/'designs/design/report.md').write_text(result['verified_report']+'\n')
    handoff=design_output(folder,result)
    after={str(p.relative_to(folder)):hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.rglob('feeder.json')}
    assert before==after,'A model changed during acceptance-only refresh'
    row.update(status=result['status'],acceptance=audit,checks=dict(verified_delivery=handoff.get('delivery',{}).get('ready',False),
        reloaded_acceptance=audit['accepted'],intended_purposes=set(row['purposes']) <= {p['family'] for p in brief['research_design']['purpose_analysis']},
        traceable_decisions=bool(brief['research_design']['decision_trace']),no_invented_response=brief['research_design']['response_target'] is None),
        model_directory=result['outcome']['directory'],audit_refresh_seconds=time.monotonic()-started,
        acceptance_only_refresh=True,model_hashes_unchanged=True,original_evidence=str(source.relative_to(root)))
    row['passed']=all(row['checks'].values())
    for file,data in [('evaluation.json',row),('handoff.json',handoff),('artifact_recheck.json',audit)]:
        (folder/file).write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps(dict(id=name,status=row['status'],passed=row['passed'],model_hashes_unchanged=True)),flush=True)
