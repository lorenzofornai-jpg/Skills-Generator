"""Emergent taxonomy: bootstrap, top-down placement, parking area, health checks, restructuring.

M1 ships only `bootstrap_taxonomy`; the full algorithm arrives in M4.
"""

from skillsgen.taxonomy.bootstrap import NodeDraft, TaxonomyProposal, bootstrap_taxonomy

__all__ = ["NodeDraft", "TaxonomyProposal", "bootstrap_taxonomy"]
