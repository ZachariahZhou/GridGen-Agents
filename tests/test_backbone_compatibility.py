import pytest
from feeder_agents.schemas import PhaseDesign
from feeder_agents.adaptive_planning import AdaptiveProposal
from feeder_agents.requirements import Requirement, RequirementLedger
from feeder_agents.requirement_contract import audit_ledger
from feeder_agents.requirement_normalization import normalize_ledger
from feeder_agents.native_language import NativePlan, validate_bindings

@pytest.mark.parametrize('weights', [[1/3]*3,[.3333,.3333,.3334],None])
def test_balanced_representation(weights):
 p=PhaseDesign(mode='balanced',load_phase_weights=weights)
 assert p.load_phase_weights==pytest.approx([1/3]*3)

def test_mode_defaults_and_legacy():
 assert PhaseDesign().load_phase_weights==pytest.approx([1/3]*3)
 assert PhaseDesign(mode='unbalanced').load_phase_weights==[.5,.3,.2]
 assert PhaseDesign(mode='balanced',load_phase_weights=[.5,.3,.2]).mode=='balanced'

@pytest.mark.parametrize('kw',[{'load_phase_weights':[.4,.3,.3]},{'pv_phase_weights':[.5,.3,.2]},{'single_phase_laterals':1}])
def test_balanced_still_rejects_real_asymmetry(kw):
 with pytest.raises(ValueError):PhaseDesign(mode='balanced',**kw)

def patch(**kw):
 return dict(status='ready',family='single_voltage',base_candidate_hash='a'*64,edits=[dict(path='single_voltage_spec.phase_design.load_phase_weights',operation='set',value=None)],**kw)

def test_patch_notes_are_not_executable_assumptions():
 p=AdaptiveProposal.model_validate(patch(assumptions=['Explain equal phase weights']))
 assert p.assumptions==[]
 assert p.patch_notes==['Explain equal phase weights']

@pytest.mark.parametrize('kw',[{'issues':['Unresolved']},{'uncertainties':['User permission unclear']}])
def test_patch_cannot_hide_blockers(kw):
 with pytest.raises(ValueError):AdaptiveProposal.model_validate(patch(**kw))

CLAUSE='must preserve the explicit requirements'
def ledger(quote=CLAUSE):
 return RequirementLedger(network_kind='distribution',model_family='single_voltage',summary='Source-bound requirements',requirements=[
 Requirement(id='count',evidence='23 buses',meaning='Exact bus count',priority='hard',disposition='supported',target_field='n_buses',expected_value=23),
 Requirement(id='preserve',evidence=quote,meaning='Keep explicit requirements',priority='hard',disposition='supported',target_field='requirement_preservation',expected_value=True)])

@pytest.mark.parametrize('stage',['plan','model'])
def test_preservation_is_derived_and_cannot_mask_mismatch(stage):
 l=ledger();normalize_ledger(l,'single_voltage','23 buses; '+CLAUSE)
 assert l.requirements[1].target_field=='workflow.requirement_preservation'
 assert audit_ledger(l,{'n_buses':23},stage=stage)['all_satisfied']
 bad=audit_ledger(l,{'n_buses':24},stage=stage)
 assert not bad['all_satisfied']
 assert next(c for c in bad['checks'] if c['id']=='preserve')['status']=='failed'
 assert not audit_ledger(l,{},stage=stage)['all_satisfied']

def test_preservation_must_not_swallow_numeric_constraints():
 l=ledger(CLAUSE+' and use 30 buses');normalize_ledger(l,'single_voltage','23 buses; '+l.requirements[1].evidence)
 assert l.requirements[1].target_field=='requirement_preservation'
 assert not audit_ledger(l,{'n_buses':23})['all_satisfied']

def test_bare_preservation_cannot_pass():
 l=ledger();l.requirements=l.requirements[1:];normalize_ledger(l,'single_voltage',CLAUSE)
 assert not audit_ledger(l,{})['all_satisfied']

def test_ungrounded_refusal_is_repairable_error():
 with pytest.raises(ValueError,match='source|evidence|ground'):
  validate_bindings('Generate a static feeder',NativePlan(unsupported=['Dynamics not requested']))

def test_genuine_unsupported_requirement_is_preserved():
 raw=dict(unsupported=['Dynamic protection is not supported'],unsupported_evidence=[dict(reason='Dynamic protection is not supported',evidence='dynamic protection')])
 plan=NativePlan.model_validate(raw);validate_bindings('Include dynamic protection',plan)
 assert plan.unsupported==raw['unsupported']

def test_export_alternative_is_not_an_unsupported_requirement():
 raw=dict(unsupported=['MATPOWER export is unavailable'],unsupported_evidence=[dict(reason='MATPOWER export is unavailable',evidence='OpenDSS or MATPOWER')])
 with pytest.raises(ValueError,match='alternative|OpenDSS'):
  validate_bindings('Export OpenDSS or MATPOWER',NativePlan.model_validate(raw))

def test_english_source_sentences_preserve_decimals_and_legacy_refs():
 from feeder_agents.source_bindings import source_catalog
 from feeder_agents.artifacts import digest
 request='Rated at 12.47 kV. Use 0.95 p.u. voltage. Preserve the explicit requirements. Use random seed 123.'
 rows=source_catalog(request);sentences=[r for r in rows if 'e' in r['ref'].rsplit(':',1)[1]]
 assert [r['text'] for r in sentences]==['Rated at 12.47 kV.','Use 0.95 p.u. voltage.','Preserve the explicit requirements.','Use random seed 123.']
 assert any(r['ref']==f'@source:{digest(request)[:16]}:s0' and r['text']==request for r in rows)
 for row in rows:assert request[row['start']:row['end']]==row['text']

@pytest.mark.parametrize('weights',[[.3333]*3,[.333333]*3])
def test_balanced_rounded_sum_and_strict_unbalanced(weights):
 assert PhaseDesign(mode='balanced',load_phase_weights=weights).load_phase_weights==pytest.approx([1/3]*3)
 with pytest.raises(ValueError):PhaseDesign(mode='unbalanced',load_phase_weights=weights)

def test_partial_quote_cannot_hide_export_alternative():
 plan=NativePlan.model_validate(dict(unsupported=['MATPOWER export is unavailable'],unsupported_evidence=[dict(reason='MATPOWER export is unavailable',evidence='MATPOWER')]))
 with pytest.raises(ValueError,match='alternative'):
  validate_bindings('Export OpenDSS or MATPOWER',plan)
 # An additional mandatory MATPOWER clause really is unsupported by this route.
 validate_bindings('Export OpenDSS or MATPOWER. Also supply MATPOWER for my solver.',plan)

def test_explicit_source_phase_vector_is_not_silently_relaxed():
 vector=[.3333,.3333,.3334]
 p=PhaseDesign(mode='balanced',load_phase_weights=vector)
 l=RequirementLedger(network_kind='distribution',model_family='single_voltage',summary='Explicit vector',requirements=[Requirement(id='weights',evidence='Explicit phase weights',meaning='Exact weights',priority='hard',disposition='supported',target_field='phase_design.load_phase_weights',expected_value=vector)])
 assert not audit_ledger(l,{'phase_design.load_phase_weights':p.load_phase_weights})['all_satisfied']
