"""Pure Workbench extension. Keep scientific dependencies off the validation endpoint."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Indicator = Literal["cpi", "food", "fx", "world"]
MONTH = r"^20[0-9]{2}-(0[1-9]|1[0-2])$"


def ordinal(month: str) -> int:
    return int(month[:4]) * 12 + int(month[-2:])


class Dataset(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: Literal[1]
    release: Literal["ac992af3b73508e1"]
    commodity: Literal["Rice (imported)", "Maize"]
    start: str = Field(pattern=MONTH)
    end: str = Field(pattern=MONTH)
    series: list[str] = Field(default_factory=list, max_length=3500)
    unit: str = ""
    currency: str = ""
    flag: Literal["", "actual", "aggregate", "actual,aggregate"] = ""
    balanced: bool = False
    indicators: list[Indicator]
    exposure: Indicator
    lags: list[int] = Field(min_length=1, max_length=13)
    cutoff: str = Field(default="", pattern=r"^(20[0-9]{2}-(0[1-9]|1[0-2]))?$")
    delay: int = Field(default=2, ge=0, le=6)

    @field_validator("series", "indicators", "lags")
    @classmethod
    def unique(cls, v):
        if len(set(v)) != len(v):
            raise ValueError("Duplicate selections or collinear lags")
        return v

    def problems(self, kind: str) -> list[str]:
        if not "2017-01" <= self.start <= self.end <= "2026-11":
            return ["Select ordered calendar months in the 2017-01 to 2026-11 edition"]
        if min(self.lags) < 0 or max(self.lags) > 12:
            return ["Exposure lags must be 0–12 months, never leads"]
        if self.exposure not in self.indicators:
            return ["Select the exposure as an indicator"]
        if kind == "predictive":
            if self.cutoff < "2026-12":
                return ["Revised edition unavailable before December 2026. No historical real-time reconstruction."]
            if self.indicators and self.delay < 2:
                return ["Context requires at least two months of assumed delay"]
            if ordinal(self.end) + self.delay > ordinal(self.cutoff):
                return ["Features cross the information cutoff after delay"]
        elif self.cutoff:
            return ["A cutoff requires predictive mode"]
        return []
