"""Typed search filters shared by search and export, and their SQL builder."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from .crystal import CRYSTAL_SYSTEMS

ELEMENT_SYMBOLS = frozenset("""
H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn
Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La
Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po
At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf Db Sg Bh Hs Mt Ds Rg
Cn Nh Fl Mc Lv Ts Og""".split())
GRADES = ("A", "B", "C", "Not usable")
SORTS = {
    # Evidence coverage: most usable observations first, then most observations.
    "relevance": "usable_count DESC, measurement_count DESC, formula ASC, composition_id ASC",
    "formula": "formula ASC, composition_id ASC",
    "measurements": "measurement_count DESC, formula ASC, composition_id ASC",
    "k1_desc": "(k1 IS NULL) ASC, k1 DESC, formula ASC, composition_id ASC",
}
MAX_PAGE_SIZE = 100


class SearchFilters(BaseModel):
    q: str = Field("", max_length=100)
    elements: list[str] = Field(default_factory=list, max_length=10)
    element_mode: Literal["contains", "exact"] = "contains"
    crystal_system: Literal[CRYSTAL_SYSTEMS] | None = None
    space_group: int | None = Field(None, ge=1, le=230)
    grade: Literal[GRADES] | None = None
    # K1 thresholds in J/m^3, compared with the representative observation's
    # normalized K1 (the same value shown in search results and used by k1_desc).
    k1_min: float | None = Field(None, allow_inf_nan=False)
    k1_max: float | None = Field(None, allow_inf_nan=False)
    record_kind: Literal["measured", "structure_only", "parameters_only"] | None = None
    source: Literal["SYNTHETIC"] = "SYNTHETIC"
    usable: bool = False
    has_structure: bool = False
    sort: Literal[tuple(SORTS)] = "relevance"
    page: int = Field(1, ge=1, le=10000)
    page_size: int = Field(12, ge=1, le=MAX_PAGE_SIZE)

    @field_validator("elements", mode="before")
    @classmethod
    def split_elements(cls, value):
        if value is None:
            return []
        if isinstance(value, str):
            value = value.split(",")
        symbols = []
        for raw in value:
            for part in str(raw).split(","):
                part = part.strip()
                if part and part not in symbols:
                    symbols.append(part)
        unknown = [s for s in symbols if s not in ELEMENT_SYMBOLS]
        if unknown:
            raise ValueError(f"Unknown element symbol: {', '.join(unknown)}")
        return symbols

    @field_validator("q", mode="before")
    @classmethod
    def strip_query(cls, value):
        return (value or "").strip()

    @field_validator("crystal_system", "space_group", "grade", "record_kind", "k1_min", "k1_max",
                     mode="before")
    @classmethod
    def blank_is_none(cls, value):
        return None if value == "" else value

    @model_validator(mode="after")
    def k1_range_is_ordered(self):
        if self.k1_min is not None and self.k1_max is not None and self.k1_min > self.k1_max:
            raise ValueError("k1_min must not be greater than k1_max")
        return self


def escape_like(value):
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def where_clause(filters):
    """Return (sql, params) applied to the per-composition summary query.

    Every value is bound; only fixed, allowlisted SQL fragments are joined.
    """
    clauses = []
    params = {}
    if filters.q:
        clauses.append("(formula LIKE :q_like ESCAPE '\\\\' OR material_id = :q_exact)")
        params["q_like"] = f"%{escape_like(filters.q)}%"
        params["q_exact"] = filters.q
    if filters.elements:
        names = []
        for index, symbol in enumerate(filters.elements):
            names.append(f":el{index}")
            params[f"el{index}"] = symbol
        params["el_count"] = len(filters.elements)
        clauses.append(
            "composition_id IN (SELECT ce.composition_id FROM Composition_Element ce "
            f"WHERE ce.element_symbol IN ({', '.join(names)}) "
            "GROUP BY ce.composition_id HAVING COUNT(*) = :el_count)")
        if filters.element_mode == "exact":
            clauses.append(
                "composition_id IN (SELECT ce.composition_id FROM Composition_Element ce "
                "GROUP BY ce.composition_id HAVING COUNT(*) = :el_count)")
    if filters.crystal_system:
        clauses.append("crystal_system = :crystal_system")
        params["crystal_system"] = filters.crystal_system
    if filters.space_group is not None:
        clauses.append("space_group_number = :space_group")
        params["space_group"] = filters.space_group
    # Materials with no representative K1 never match a threshold.
    if filters.k1_min is not None:
        clauses.append("k1 >= :k1_min")
        params["k1_min"] = filters.k1_min
    if filters.k1_max is not None:
        clauses.append("k1 <= :k1_max")
        params["k1_max"] = filters.k1_max
    if filters.grade:
        clauses.append(
            "composition_id IN (SELECT s.composition_id FROM Measurement m "
            "JOIN Structure s ON s.structure_id = m.structure_id "
            "WHERE m.review_status = 'approved' AND m.grade = :grade)")
        params["grade"] = filters.grade
    if filters.record_kind == "measured":
        clauses.append("measurement_count > 0")
    elif filters.record_kind == "structure_only":
        clauses.append("measurement_count = 0 AND structure_count > 0")
    elif filters.record_kind == "parameters_only":
        clauses.append("measurement_count = 0 AND parameter_count > 0")
    if filters.usable:
        clauses.append("usable_count > 0")
    if filters.has_structure:
        clauses.append("structure_count > 0")
    clauses.append("source_database = :source")
    params["source"] = filters.source
    return " AND ".join(clauses), params
