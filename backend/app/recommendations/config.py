import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RankingConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    selected_base: float = Field(default=0.65, ge=0, le=1)
    other_base: float = Field(default=0.35, ge=0, le=1)
    adaptation_max: float = Field(default=0.5, gt=0, le=1)
    adaptation_inertia: float = Field(default=10, gt=0)
    freshness_weight: float = Field(default=0.6, ge=0, le=1)
    preference_weight: float = Field(default=0.4, ge=0, le=1)
    score_scale: Literal[100] = 100
    max_category_run: int = Field(default=3, ge=1, le=3)
    exploration_first_window: int = Field(default=10, ge=1, le=100)
    exploration_first_minimum: int = Field(default=1, ge=0, le=3)
    exploration_window: int = Field(default=20, ge=1, le=100)
    exploration_minimum: int = Field(default=2, ge=0, le=3)

    @model_validator(mode="after")
    def consistent(self):
        if not math.isclose(self.freshness_weight + self.preference_weight, 1, abs_tol=1e-12):
            raise ValueError("Ranking weights must sum to one")
        if self.selected_base < self.other_base:
            raise ValueError("Inconsistent ranking bounds")
        if not (
            self.exploration_first_window < self.exploration_window
            and self.exploration_first_minimum <= self.exploration_minimum
            and self.exploration_first_minimum <= self.exploration_first_window
            and self.exploration_minimum <= self.exploration_window
        ):
            raise ValueError("Inconsistent exploration windows or quotas")
        return self
