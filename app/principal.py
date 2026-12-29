from dataclasses import dataclass,field
@dataclass(frozen=True)
class Principal:
    sub: str
    tenant: str
    groups: list = field(default_factory=list)
