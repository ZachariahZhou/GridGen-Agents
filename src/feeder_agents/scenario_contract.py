"""Typed requirements and explicit editing permissions for daily research cases."""
from typing import Literal
from pydantic import Field, model_validator
from .schemas import StrictModel
from .timeseries_schema import DailyScenarioPlan

Metric = Literal['load_energy_kwh','pv_energy_kwh','peak_load_kw','peak_load_hour',
    'max_load_ramp_kw','load_pv_correlation','source_power_kw','reverse_flow_hours',
    'bus_voltage_pu','line_loading','transformer_loading']


class ScenarioGoal(StrictModel):
    id: str = Field(min_length=1)
    metric: Metric
    lower: float | None = None
    upper: float | None = None
    start_hour: float = Field(default=0,ge=0,lt=24)
    end_hour: float = Field(default=24,gt=0,le=24)
    aggregation: Literal['min','max','mean'] = 'max'
    element_id: str | None = None
    phase: Literal[1,2,3] | None = None

    @model_validator(mode='after')
    def consistent(self):
        if self.lower is None and self.upper is None:raise ValueError('A goal needs at least one bound')
        if self.lower is not None and self.upper is not None and self.lower>self.upper:
            raise ValueError('Goal lower bound exceeds upper bound')
        if self.end_hour<=self.start_hour:raise ValueError('Windows must not cross midnight')
        if any(abs(x*4-round(x*4))>1e-8 for x in (self.start_hour,self.end_hour)):
            raise ValueError('Windows must align with 15-minute intervals')
        if self.metric=='bus_voltage_pu' and not self.element_id:raise ValueError('A voltage goal needs a bus identifier')
        if self.phase is not None and self.metric!='bus_voltage_pu':raise ValueError('Phase selector applies to bus voltage only')
        if self.element_id and self.metric not in ('bus_voltage_pu','line_loading','transformer_loading'):
            raise ValueError('This metric is feeder-wide and does not accept an element selector')
        if self.metric in ('peak_load_hour','reverse_flow_hours'):
            if any(v is not None and not 0<=v<=24 for v in (self.lower,self.upper)):
                raise ValueError('Hour bounds must be between zero and 24')
        if self.metric=='load_pv_correlation' and any(v is not None and not -1<=v<=1 for v in (self.lower,self.upper)):
            raise ValueError('Correlation bounds must lie in [-1,1]')
        return self


class CurveControl(StrictModel):
    id: str = Field(min_length=1)
    kind: Literal['load_window','pv_window']
    start_hour: float = Field(ge=0,lt=24)
    end_hour: float = Field(gt=0,le=24)
    lower: float = Field(default=-1,ge=-1,le=0)
    upper: float = Field(default=1,ge=0,le=1)
    transition_hours: float = Field(default=.5,ge=0,le=3)
    load_ids: list[str] = Field(default_factory=list)

    @model_validator(mode='after')
    def consistent(self):
        if self.end_hour<=self.start_hour:raise ValueError('Control end must follow start')
        if self.lower>=self.upper:raise ValueError('Control bounds must have nonzero width and include zero')
        if any(abs(x*4-round(x*4))>1e-8 for x in (self.start_hour,self.end_hour)):
            raise ValueError('Controls must align with 15-minute intervals')
        return self


class ScenarioDesignPlan(StrictModel):
    baseline: DailyScenarioPlan
    goals: list[ScenarioGoal] = Field(min_length=1,max_length=12)
    controls: list[CurveControl] = Field(min_length=1,max_length=6)
    preserve_load_energy: bool = True
    load_peak_limit_ratio: float = Field(default=1,ge=1,le=3)
    max_evaluations: int = Field(default=24,ge=2,le=100)
    search_seed: int = Field(default=1,ge=0)

    @model_validator(mode='after')
    def coherent(self):
        if self.baseline.reactive_mode!='fixed_base_ratio':
            raise ValueError('Research edits currently require fixed_base_ratio reactive power')
        for items in (self.goals,self.controls):
            if len({x.id for x in items})!=len(items):raise ValueError('Identifiers must be unique')
        groups={}
        for g in self.goals:
            key=(g.metric,g.start_hour,g.end_hour,g.aggregation,g.element_id,g.phase)
            lo,hi=groups.get(key,(-float('inf'),float('inf')))
            lo=max(lo,g.lower if g.lower is not None else -float('inf'))
            hi=min(hi,g.upper if g.upper is not None else float('inf'))
            if lo>hi:raise ValueError('Conflicting goals: interval constraints conflict')
            groups[key]=(lo,hi)
        return self
