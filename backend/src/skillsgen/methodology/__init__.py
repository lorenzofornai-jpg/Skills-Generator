"""Versioned methodology registry (see docs/adr/0003).

At runtime the active `MethodologyVersion` row is authoritative; the YAML in `methodology/` is the seed.
"""

from skillsgen.methodology.registry import (
    Methodology,
    SectionSpec,
    default_methodology,
    load_methodology,
)

__all__ = ["Methodology", "SectionSpec", "default_methodology", "load_methodology"]
