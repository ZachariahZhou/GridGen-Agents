"""Observe hierarchical model fields independently of declared user requirements."""

def observed_requirements(feeder):
    buses={b.id:b for b in feeder.buses}
    installation_by_region={}
    names={r['id']:r['name'] for r in feeder.design_evidence.get('lv_equipment',{}).get('regions',[])}
    installations=set()
    for line in feeder.lines:
        b=buses[line.bus1]
        if b.voltage_kv>=1:continue
        code=feeder.equipment_catalog[line.conductor]
        installation=code.get('installation','legacy_equivalent')
        installations.add(installation)
        if b.region_id is not None:
            installation_by_region.setdefault(names.get(b.region_id,b.region_id),set()).add(installation)
    total=sum(l.kw for l in feeder.loads)
    return dict(n_buses=len(feeder.buses),mv_buses=sum(b.voltage_kv>1 for b in feeder.buses),users=len(feeder.loads),transformers=len(feeder.transformers),
        lv_branches=sorted({sum(b.role=='lv_branch' and b.transformer_id==t.id for b in feeder.buses) for t in feeder.transformers}),
        total_kw=total,pv_ratio=sum(l.pv_kw for l in feeder.loads)/total if total else None,
        mv_voltage_kv=sorted({b.voltage_kv for b in feeder.buses if b.voltage_kv>=1}),
        lv_voltage_kv=sorted({b.voltage_kv for b in feeder.buses if b.voltage_kv<1}),
        lv_installations=sorted(installations),region_installation={k:sorted(v) for k,v in installation_by_region.items()})
