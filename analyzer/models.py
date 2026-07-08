from dataclasses import dataclass
from datetime import date
from typing import List


@dataclass
class LineItem:
    description: str
    amount: float


@dataclass
class Invoice:
    vendor_name: str
    due_date: date
    listed_total: float
    line_items: List[LineItem]
    source_file: str

    @property
    def calculated_total(self) -> float:
        """Returns the sum of all line item amounts."""
        return sum(item.amount for item in self.line_items)

    @property
    def is_math_valid(self) -> bool:
        """Checks if the calculated total matches the listed total within a 0.01 tolerance."""
        return abs(self.calculated_total - self.listed_total) <= 0.01
