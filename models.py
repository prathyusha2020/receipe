from typing import Literal

from pydantic import BaseModel, Field


class Recipe(BaseModel):
    source: str
    url: str
    title: str
    ingredients: list[str]
    steps: list[str]
    servings: str | None = None
    total_time_min: int | None = None
    rating: float | None = None
    rating_count: int | None = None
    date_published: str | None = None  # ISO date; dedup audit uses it to tell who published first
    tweaks: list[str] = Field(default_factory=list)

    def __str__(self) -> str:
        rating = f"{self.rating:.2f} ({self.rating_count} ratings)" if self.rating is not None else "unrated"
        time = f"{self.total_time_min} min" if self.total_time_min is not None else "time n/a"
        published = self.date_published or "date n/a"
        return (
            f"{self.title} [{self.source}]\n"
            f"  {len(self.ingredients)} ingredients, {len(self.steps)} steps"
            f" | {self.servings or 'servings n/a'} | {time}\n"
            f"  {rating} | published {published} | {len(self.tweaks)} tweaks\n"
            f"  {self.url}"
        )


class Modification(BaseModel):
    kind: Literal[
        "ingredient_add",
        "ingredient_remove",
        "ingredient_change",
        "technique",
        "time_or_temp",
        "equipment",
        "other",
    ]
    target: str
    change: str
    rationale: str | None
    source_indices: list[int]
    confidence: float


class TweakAnalysis(BaseModel):
    modifications: list[Modification]


class EnhancedRecipe(BaseModel):
    title: str
    ingredients: list[str]
    steps: list[str]
    changelog: list[str]


class Difference(BaseModel):
    dimension: Literal[
        "ingredient", "ratio", "technique", "time", "temperature", "equipment"
    ]
    a_value: str
    b_value: str
    significance: Literal["cosmetic", "moderate", "meaningful"]
    why_it_matters: str


class Comparison(BaseModel):
    differences: list[Difference]
    summary: str


class DuplicateVerdict(BaseModel):
    verdict: Literal["independent", "derivative", "near_duplicate"]
    reasoning: str
    shared_signals: list[str]
    earlier_source: str | None
