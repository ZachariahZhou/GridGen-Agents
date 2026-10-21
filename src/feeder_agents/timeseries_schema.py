"""Explicit contracts for fixed-control, 96-interval distribution QSTS."""
from datetime import date, datetime, time, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import Field, model_validator

from .schemas import StrictModel


class DailyScenarioPlan(StrictModel):
    date: date
    timezone: str
    interval_minutes: Literal[15] = 15
    steps: Literal[96] = 96
    profile_source: Literal['simbench', 'research_prior']
    load_reference: Literal['individual_peak', 'base_multiplier']
    pv_reference: Literal['saved_kw_as_nameplate', 'no_pv']
    source_day: Literal['2016-01-15', '2016-07-15'] = '2016-07-15'
    reactive_mode: Literal['fixed_base_ratio', 'source_shape'] = 'fixed_base_ratio'
    condition: Literal['clear', 'cloudy'] = 'clear'
    seed: int = Field(default=1, ge=0)
    load_scale: float = Field(default=1, gt=0, le=3)
    pv_scale: float = Field(default=1, ge=0, le=1)
    diversity: float = Field(default=.08, ge=0, le=.3)
    sunrise_hour: float = Field(default=6, ge=0, lt=24)
    sunset_hour: float = Field(default=18, gt=0, le=24)
    voltage_min_pu: float = Field(default=.95, gt=0, lt=1)
    voltage_max_pu: float = Field(default=1.05, gt=1, lt=1.5)
    loading_limit: float = Field(default=1, gt=0, le=2)
    purpose: Literal['normal_operation', 'stress_test'] = 'normal_operation'

    @model_validator(mode='after')
    def coherent_day(self):
        tz=ZoneInfo(self.timezone)
        start=datetime.combine(self.date,time(),tzinfo=tz)
        end=datetime.combine(self.date+timedelta(days=1),time(),tzinfo=tz)
        if (end.astimezone(timezone.utc)-start.astimezone(timezone.utc)).total_seconds()!=86400:
            raise ValueError('A 96-point day must contain exactly 24 elapsed hours; DST transition days are unsupported')
        if self.sunset_hour<=self.sunrise_hour:
            raise ValueError('Sunset must follow sunrise')
        if self.profile_source=='research_prior' and self.reactive_mode=='source_shape':
            raise ValueError('source_shape reactive power requires a sourced P/Q pair')
        return self

    def timestamps(self):
        start=datetime.combine(self.date,time(),tzinfo=ZoneInfo(self.timezone))
        return [(start+timedelta(minutes=15*i)).isoformat() for i in range(96)]
