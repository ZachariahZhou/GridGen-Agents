"""Portable daily LoadShapes and canonical per-element operating values."""
import csv
from pathlib import Path


def export_daily(feeder, profiles, directory):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    if hasattr(feeder,'transformers'):
        from .hierarchy import export_hierarchy
        master=export_hierarchy(feeder,directory)
    else:
        from .simulation import export_dss
        master=export_dss(feeder,directory)
    # Base export remains callable as a snapshot. The daily circuit initializes
    # its voltage bases, but does not perform an unaccounted operating solve.
    (directory/'BaseNoSolve.dss').write_text('\n'.join(line for line in master.read_text().splitlines()
        if line.strip().lower()!='solve')+'\n')
    shapes=[];edits=[]
    for j,c in enumerate(profiles['channels']):
        values=lambda field: ' '.join(f'{x:.12g}' for x in c[field])
        name=f'load_day_{j}'
        shapes.append(f'New LoadShape.{name} npts=96 minterval=15 useactual=yes mult=({values("p_load_kw")}) qmult=({values("q_load_kvar")})')
        edits.append(f'Edit Load.{c["element_id"]} daily={name} status=variable')
        if c['pv_capacity_kw']>0:
            name=f'pv_day_{j}'
            shapes.append(f'New LoadShape.{name} npts=96 minterval=15 useactual=yes mult=({values("p_pv_kw")}) qmult=('+ ' '.join(['0']*96)+')')
            edits.append(f'Edit Generator.pv_{c["element_id"]} daily={name} status=variable')
    (directory/'LoadShapes.dss').write_text('\n'.join(shapes)+'\n')
    (directory/'DailyMaster.dss').write_text('\n'.join([
        '! Fixed-control 96-interval QSTS. Interval 0 is [00:00,00:15).',
        '! OpenDSS solves its first daily point at hour 0.25; this represents interval 0.',
        '! UseActual changes runtime element ratings. Original model ratings remain in feeder.json.',
        'Redirect BaseNoSolve.dss','Redirect LoadShapes.dss',*edits,
        'Set mode=daily controlmode=off stepsize=15m number=1 hour=0 sec=0',
        'Set loadmult=1 genmult=1 maxiterations=100 tolerance=1e-8','']))
    (directory/'RunDaily.dss').write_text('Compile DailyMaster.dss\nSet number=96\nSolve\n')
    return directory/'DailyMaster.dss'


def write_profiles_csv(profiles,path):
    with Path(path).open('w',newline='') as stream:
        writer=csv.writer(stream)
        writer.writerow(['interval','timestamp','element_id','bus_id','phases','p_load_kw','q_load_kvar','p_pv_kw'])
        for i,timestamp in enumerate(profiles['timestamps']):
            for c in profiles['channels']:
                writer.writerow([i,timestamp,c['element_id'],c['bus_id'],'.'.join(map(str,c['phases'])),
                    c['p_load_kw'][i],c['q_load_kvar'][i],c['p_pv_kw'][i]])
