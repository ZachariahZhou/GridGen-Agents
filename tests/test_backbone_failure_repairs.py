import pytest
from feeder_agents.adaptive_planning import AdaptiveProposal
from feeder_agents.transmission_requirements import VALIDATION_CONTRACT,planned_observations,validation_observations
from feeder_agents.planning_diagnostics import failure_bundle,PlanningValidationError
from feeder_agents.structured_planning import StructuredPlanningError
from feeder_agents.transmission import TransmissionSpec

def test_full_proposal_audit_notes_are_not_execution_authority():
 p=AdaptiveProposal(status='ready',family='transmission',transmission_spec=TransmissionSpec(),patch_notes=['Explain correction'])
 assert p.patch_notes==['Explain correction'] and p.assumptions==[] and p.edits is None

def test_patch_notes_cannot_authorize_unhashed_patch():
 with pytest.raises(ValueError):AdaptiveProposal(status='ready',family='transmission',edits=[{'path':'transmission_spec.n_buses','operation':'set','value':50}],patch_notes=['I authorize it'])

def test_finite_and_parameter_contract_needs_real_observations():
 assert 'validation.finite' in VALIDATION_CONTRACT['boolean_requirements']
 assert 'validation.parameter_consistency' in VALIDATION_CONTRACT['boolean_requirements']
 assert planned_observations({})['validation.parameter_consistency'] is True
 assert 'validation.parameter_consistency' not in validation_observations({'converged':True,'finite':True})
 checks=dict(converged=True,finite=True,**{k:True for k in ['line_unit_consistency','transformer_consistency','shunt_consistency','nominal_voltage_consistency','parameter_catalogue_consistency']})
 assert validation_observations(checks)['validation.parameter_consistency'] is True
 checks['line_unit_consistency']=False
 assert validation_observations(checks)['validation.parameter_consistency'] is False

@pytest.mark.parametrize('field,bad',[('generator_weights',[.5,.3,.2]),('generator_types',['thermal','hydro'])])
def test_root_transmission_array_errors_have_scoped_repair(field,bad):
 raw={'status':'ready','family':'transmission','transmission_spec':dict(n_buses=37,n_generators=4,**{field:bad}),'ledger':{'network_kind':'transmission','model_family':'transmission','summary':'Keep count','requirements':[dict(id='g',evidence='4 generators',meaning='Count',priority='hard',disposition='supported',target_field='transmission.n_generators',expected_value=4)]}}
 try:AdaptiveProposal.model_validate(raw)
 except ValueError as error:
  bundle=failure_bundle(StructuredPlanningError(str(error),error),'schema','4 generators',raw)
 else:pytest.fail('Expected an invalid length')
 repair=next(a for a in bundle['allowed_actions'] if a['id']=='repair_representation')
 assert repair['paths']==['transmission_spec.'+field]

def test_array_repair_does_not_change_generator_count_or_bindings():
 import copy
 from feeder_agents.planning_diagnostics import check_adjustment
 before={'status':'ready','family':'transmission','transmission_spec':dict(n_buses=37,n_generators=4,generator_weights=[.5,.3,.2]),'ledger':{'network_kind':'transmission','model_family':'transmission','summary':'Fixed generator count','requirements':[dict(id='g',evidence='4 generators',meaning='Count',priority='hard',disposition='supported',target_field='transmission.n_generators',expected_value=4)]}}
 after=copy.deepcopy(before);after['transmission_spec']['generator_weights']=[1]*4
 action=dict(id='repair_representation',paths=['transmission_spec.generator_weights'])
 check_adjustment(before,after,action)
 after['transmission_spec']['n_generators']=5;after['transmission_spec']['generator_weights']=[1]*5
 with pytest.raises(ValueError):check_adjustment(before,after,action)
 after=copy.deepcopy(before);after['transmission_spec']['generator_weights']=[1]*4;after['ledger']['requirements'][0]['priority']='permission'
 with pytest.raises(ValueError):check_adjustment(before,after,action)

def test_radial_operating_requirement_is_not_a_style_enum():
 from feeder_agents.requirements import RequirementLedger
 from feeder_agents.requirement_normalization import normalize_ledger
 def make(value):return RequirementLedger(network_kind='distribution',model_family='single_voltage',summary='Topology',requirements=[dict(id='r',evidence='balanced radial distribution feeder',meaning='Radial network',priority='hard',disposition='supported',target_field='scenario.topology.family',expected_value=value)])
 ledger=make('radial');normalize_ledger(ledger,'single_voltage','Generate a balanced radial distribution feeder')
 assert ledger.requirements[0].target_field=='operating_topology'
 assert ledger.requirements[0].expected_value=='radial'
 other=make('multi_open_ring');normalize_ledger(other,'single_voltage','Generate a balanced radial distribution feeder')
 assert other.requirements[0].target_field=='scenario.topology.family'

def test_unbound_structured_geometry_and_load_counts_are_jointly_repairable():
 from feeder_agents.planning_representation import representation_repairs
 from feeder_agents.schemas import ExperimentSpec
 raw={'family':'single_voltage','single_voltage_spec':{'n_buses':37,'n_loads_min':20,'n_loads_max':30,'scenario':{'layout':'structured_radial','topology':{'family':'multi_branch'},'aspect_ratio':1.6}},'ledger':{'requirements':[{'id':'n','priority':'hard','target_field':'n_buses','expected_value':37}]}}
 options=representation_repairs(raw)
 assert options
 edits={e['path']:e['value'] for e in options[0]['edits']}
 assert edits['single_voltage_spec.scenario.aspect_ratio'] is None
 assert edits['single_voltage_spec.n_loads_min']==36 and edits['single_voltage_spec.n_loads_max']==36
 raw['ledger']['requirements'].append({'id':'a','priority':'hard','target_field':'scenario.aspect_ratio','expected_value':1.6})
 assert representation_repairs(raw)==[]

def test_correction_protocol_offers_executable_verified_patch_not_just_notes():
 from feeder_agents.adaptive_planning import _correction_protocol
 candidate={'family':'single_voltage','single_voltage_spec':{'total_kw_min':1000}}
 edit={'path':'single_voltage_spec.total_kw_min','operation':'set','value':210}
 action={'id':'align_spec','paths':[edit['path']],'validated_repairs':[{'edits':[edit],'schema_validated':True}]}
 protocol=_correction_protocol(action,candidate)
 assert protocol['format']['edits']==[edit]
 assert candidate['single_voltage_spec']['total_kw_min']==1000
 action['validated_repairs'][0]['edits']=[{'path':'single_voltage_spec.seed','operation':'set','value':99}]
 assert _correction_protocol(action,candidate)['format']['edits'][0]['path']!= 'single_voltage_spec.seed'

def test_actual_provider_schema_preserves_requirement_and_patch_value_types():
 from langchain_core.utils.function_calling import convert_to_openai_tool
 schema=convert_to_openai_tool(AdaptiveProposal)['function']['parameters']['properties']
 expected=schema['ledger']['anyOf'][0]['properties']['requirements']['items']['properties']['expected_value']
 patch=schema['edits']['anyOf'][0]['items']['properties']['value']
 for field in [expected,patch]:
  assert {v['type'] for v in field['anyOf']}=={'null','boolean','integer','number','string','array','object'}

def test_tool_json_value_retains_json_runtime_validation():
 from feeder_agents.planning_patches import ProposalEdit
 data={'layers':[{'kv':110,'buses':37}], 'flag':True,'unset':None}
 assert ProposalEdit(path='transmission_spec.voltage_layers',value=data).value==data
 with pytest.raises(ValueError):ProposalEdit(path='transmission_spec.voltage_layers',value=object())
