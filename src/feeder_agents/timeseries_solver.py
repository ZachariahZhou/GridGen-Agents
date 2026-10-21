"""Worker-only daily AC execution; native objects never leave this process."""
import json
from pathlib import Path

from .artifacts import atomic_json
from .simulation import _extract_engine_result


def run_daily_with_engine(request,engine,before_step):
    directory=Path(request['directory'])
    profiles=json.loads(Path(request['profiles']).read_text())
    if len(profiles['timestamps'])!=96:
        raise ValueError('Daily solver requires exactly 96 interval-start timestamps')
    engine.Basic.AllowChangeDir(False)
    engine.Text.Command(f'Compile "{Path(request["master"]).resolve()}"')
    with (directory/'measurements.jsonl').open('w') as stream:
        for i,stamp in enumerate(profiles['timestamps']):
            before_step(i)
            atomic_json(directory/'progress.json',dict(status='running',attempted_steps=i+1,completed_steps=i,current_timestamp=stamp))
            try:
                engine.Solution.Solve()
                if not engine.Solution.Converged():
                    result=dict(converged=False,error='AC power flow did not converge',iterations=engine.Solution.Iterations())
                else:
                    result=_extract_engine_result(engine)
                    result['scenario']='fixed_control_daily_qsts'
                result['solver_hour']=engine.Solution.DblHour()
            except Exception as exc:
                result=dict(converged=False,error_type=type(exc).__name__,error=str(exc))
                # Reassert the clock for the next interval, even if a native
                # exception occurred before the current solve advanced it.
                engine.Solution.DblHour((i+1)*.25)
            result.update(index=i,timestamp=stamp)
            stream.write(json.dumps(result,allow_nan=False)+'\n');stream.flush()
            atomic_json(directory/'progress.json',dict(status='running',attempted_steps=i+1,completed_steps=i+1,current_timestamp=stamp))
    atomic_json(directory/'progress.json',dict(status='completed',attempted_steps=96,completed_steps=96))
    return dict(attempted_steps=96,completed_steps=96)
