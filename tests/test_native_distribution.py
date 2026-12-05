import importlib,json
from pathlib import Path
import pytest

def api():
 assert Path('src/feeder_agents/native_distribution.py').exists(),'Native aggregate-spec generator missing'
 return importlib.import_module('feeder_agents.native_distribution')

def config(long=False):
 return dict(n_buses=34 if long else 13,voltage_kv=24.9 if long else 4.16,frequency_hz=60,total_kw=1769 if long else 3466,total_kvar=1044 if long else 2102,length_km_min=84.5 if long else 2.25,length_km_max=103.3 if long else 2.75,morphology='long_trunk' if long else 'branched',single_phase_laterals=8 if long else 2,two_phase_laterals=0 if long else 3,regulator_banks=2 if long else 1,capacitor_kvar=750 if long else 700,capacitor_banks=2,secondary_kv=4.16 if long else .48,delta_load_fraction=.5 if long else .2,seed=98301 if long else 98302)

@pytest.mark.parametrize('long',[False,True])
def test_native_exact_resources_and_reload(tmp_path,long):
 m=api();s=m.NativeDistributionSpec(**config(long));r=m.generate_native(s,tmp_path)
 assert r['accepted'],r
 a=r['audit'];assert all(a['checks'].values()),a
 assert a['buses']==s.n_buses and a['frequency_hz']==60
 assert a['regulator_banks']==s.regulator_banks and a['secondary_transformers']==1
 assert abs(a['load_kw']-s.total_kw)<1e-5 and abs(a['load_kvar']-s.total_kvar)<1e-5
 assert s.length_km_min<=a['physical_length_km']<=s.length_km_max
 assert (tmp_path/'accepted'/'Master.dss').is_file()

def test_native_invalid_contract():
 m=api()
 with pytest.raises(ValueError):m.NativeDistributionSpec(**(config()|{'length_km_min':3,'length_km_max':2}))
 with pytest.raises(ValueError):m.NativeDistributionSpec(**(config()|{'n_buses':4}))

def test_native_language_tool_binds_original_source():
 api()
 from feeder_agents.agent_boundary import LANGUAGE_TOOLS
 assert 'design_native_distribution' in LANGUAGE_TOOLS

def test_source_bindings_reject_paraphrase_and_mismatch():
 from feeder_agents.native_language import NativePlan,SourceBinding,validate_bindings
 m=api();s=m.NativeDistributionSpec(**config())
 with pytest.raises(ValueError):validate_bindings('13 buses',NativePlan(spec=s,bindings=[SourceBinding(field='n_buses',value=14,evidence='13 buses')]))
 with pytest.raises(ValueError):validate_bindings('13 buses',NativePlan(spec=s,bindings=[SourceBinding(field='n_buses',value=13,evidence='14 buses')]))

def test_native_reader_rejects_modified_export(tmp_path):
 m=api();r=m.generate_native(m.NativeDistributionSpec(**config()),tmp_path/'native_designs'/'example'/'generation')
 import feeder_agents.native_language as lang
 assert hasattr(lang,'read_native_result'),'Verified native result reader missing'
 folder=tmp_path/'native_designs'/'example';(folder/'result.json').write_text(json.dumps({'status':'completed','delivery':{'ready':True,'verified_report':'checked'}}))
 lang.write_native_manifest(folder)
 from feeder_agents.agent_results import read_grid_result
 assert read_grid_result(tmp_path,'example','native_distribution')['status']=='completed'
 with (folder/'generation'/'accepted'/'Master.dss').open('a') as f:f.write('\nEdit Load.load0_0 kw=999999\n')
 with pytest.raises(ValueError):read_grid_result(tmp_path,'example','native_distribution')

def test_full_quote_cannot_hide_changed_native_requirements():
 from feeder_agents.native_language import NativePlan,SourceBinding,validate_bindings
 request='Generate exactly 16 compiled buses. The primary line-to-line voltage is 4.16 kV and frequency is 60 Hz. Total nominal load must be exactly 3466 kW and 2102 kvar. Total physical line length must be between 2.25 and 2.75 km. Include 1 regulator bank and two fixed capacitor banks totalling 700 kvar.'
 m=api();spec=m.NativeDistributionSpec(**(config()|{'n_buses':17,'regulator_banks':0,'capacitor_banks':0,'capacitor_kvar':0}))
 fields=['n_buses','voltage_kv','frequency_hz','total_kw','total_kvar','length_km_min','length_km_max']
 plan=NativePlan(spec=spec,bindings=[SourceBinding(field=f,evidence=request,value=getattr(spec,f)) for f in fields])
 with pytest.raises(ValueError,match='source|Source'):validate_bindings(request,plan)

def test_candidate_random_streams_do_not_overlap_adjacent_requests(tmp_path):
 m=api();a=m.NativeDistributionSpec(**(config()|{'seed':99101}));b=m.NativeDistributionSpec(**(config()|{'seed':99102}))
 ma=m.build(a,tmp_path/'a',attempt=1);mb=m.build(b,tmp_path/'b',attempt=0)
 lines=lambda p:[s for s in p.read_text().splitlines() if s.startswith('New Line.line')]
 assert lines(ma)!=lines(mb),'Candidate retries reused another request random stream'
