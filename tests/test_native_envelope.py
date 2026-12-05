import json
from pathlib import Path
import pytest
from feeder_agents.native_distribution import NativeDistributionSpec,build,generate_native
from test_native_distribution import config

def enriched():
 return config()|dict(n_buses=16,occupied_load_buses=9,trunk_fraction=.5,source_voltage_pu=1.02,source_mvasc3=20000,line_r1_min=.2,line_r1_max=.3,line_x1_min=.25,line_x1_max=.35,regulator_targets_v=[122.],mean_path_km_min=.5,mean_path_km_max=1.3)

def test_envelope_supported_and_preserved_during_retry(tmp_path):
 s=NativeDistributionSpec(**enriched())
 for attempt in [0,3]:
  p=build(s,tmp_path/str(attempt),attempt)
  data=json.loads((p.parent/'construction.json').read_text())
  assert all(.2<=x['r1_ohm_per_km']<=.3 and .25<=x['x1_ohm_per_km']<=.35 for x in data['equipment'])
  assert all(x['parallel_equivalent']==1 for x in data['equipment'])
  assert 'pu=1.02' in p.read_text() and 'vreg=122' in p.read_text()

def test_envelope_invalid_intervals():
 for change in [{'line_r1_max':.1},{'line_x1_max':None},{'regulator_targets_v':[122,124]},{'mean_path_km_max':.1}]:
  with pytest.raises(ValueError):NativeDistributionSpec(**(enriched()|change))

def test_envelope_direct_native_reload(tmp_path):
 r=generate_native(NativeDistributionSpec(**enriched()),tmp_path)
 assert r['accepted'],r
 assert all(r['audit']['checks'].values())
 for k in ['source_voltage','source_strength','line_impedance','regulator_targets','mean_path']:assert r['audit']['checks'][k]

def test_envelope_original_quantity_guard():
 from feeder_agents.native_language import explicit_native_constraints,NativePlan,SourceBinding,validate_bindings
 request='Source voltage is 1.02 p.u. Source three-phase short-circuit strength is 20000 MVA. Trunk fraction is 0.5. Effective line R1 is between 0.2 and 0.3 ohm/km. Effective line X1 is between 0.25 and 0.35 ohm/km. Mean source path length is between 0.5 and 1.3 km. Regulator target voltages are [122] V.'
 d=explicit_native_constraints(request)
 assert d['line_r1_max']==.3 and d['regulator_targets_v']==[122.]
 s=NativeDistributionSpec(**(enriched()|{'source_voltage_pu':1.0}))
 with pytest.raises(ValueError,match='source requirement'):validate_bindings(request,NativePlan(spec=s))

def test_repeated_envelope_intervals_cannot_override_source():
 from feeder_agents.native_language import explicit_native_constraints
 with pytest.raises(ValueError,match='Conflicting'):
  explicit_native_constraints('Effective line R1 is between 0.2 and 0.3 ohm/km. Effective line R1 is between 0.1 and 0.4 ohm/km.')
