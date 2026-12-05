"""Voltage-scoped research profiles, not certified equipment/design standards."""
from copy import deepcopy

# Bounds below are sampling priors, never statutory supply radii or span limits.
PROFILES = {
    .38: dict(tier='lv', label='\u4f4e\u538b\u4e09\u76f8\u5e73\u8861', defaults=dict(total_kw_min=20, total_kw_max=80,
        segment_km_min=.005, segment_km_max=.03), research_voltage=[.93, 1.07]),
    6: dict(tier='mv', label='6 kV \u4e2d\u538b', defaults=dict(total_kw_min=500, total_kw_max=1500,
        segment_km_min=.03, segment_km_max=.2), research_voltage=[.93, 1.07]),
    10: dict(tier='mv', label='10 kV \u4e2d\u538b', defaults={}, research_voltage=[.93, 1.07]),
    12.47: dict(tier='mv', label='12.47 kV balanced research equivalent', defaults={},
        id='balanced_research_12.47kv_v1', research_voltage=[.93, 1.07],
        nominal_voltage_evidence=dict(
            source='EPRI Feeder J1, Distributed PV Monitoring and Feeder Analysis, 2013',
            source_file='reference_data/epri_dpv/J1/Master.dss',
            source_commit='eaa0c3dcbc607e01c3f98092e3dea18929ae4d60',
            locator='Set voltagebases=[69, 12.47, 7.2, 0.480, 0.416]',
            scope='Evidence for nominal voltage only. Load/length defaults, 50 Hz operation, '
                  'sequence impedances, current ratings and voltage band remain project research assumptions; '
                  'not an EPRI feeder reproduction or equipment/standards certification.')),
    20: dict(tier='mv', label='20 kV \u4e2d\u538b', defaults=dict(total_kw_min=1500, total_kw_max=4000,
        segment_km_min=.05, segment_km_max=.4), research_voltage=[.93, 1.07]),
    35: dict(tier='hv', label='35 kV \u9ad8\u538b\u914d\u7535\u7814\u7a76\u7b49\u503c', defaults=dict(total_kw_min=3000, total_kw_max=10000,
        segment_km_min=.1, segment_km_max=1), research_voltage=[.95, 1.05]),
}


def voltage_profile(voltage_kv=10):
    if voltage_kv not in PROFILES:
        raise ValueError(f'Unsupported voltage {voltage_kv} kV; supported single-voltage research cases: {list(PROFILES)}. '
                         '66/110 kV and transformer-coupled voltage levels are planning-only.')
    p = deepcopy(PROFILES[voltage_kv])
    p.update(id=p.get('id', f'cn_research_{voltage_kv:g}kv_v1'), version=1, voltage_kv=voltage_kv,
             origin='project_assumption', supported=True,
             equipment_basis='Illustrative sequence impedances/current ratings; not certified insulation, thermal or fault ratings.',
             missing_capabilities=['transformers', 'switching', 'protection', 'unbalance', 'neutral', 'time_series'])
    return p


def available_voltage_profiles():
    return [voltage_profile(v) for v in PROFILES] + [
        dict(voltage_kv=v, tier='hv', supported=False, status='planning_only') for v in (66, 110)]
