"""T230-4 / T227-4: local overlap audit of papers/shared_science_130 against the uir_security manuscripts (stage127 targets) and, new
in Task 130, the PBEA preprint sections and the published DLG-GNN preprint. Reuses stage127/overlap_audit.audit unchanged; the extra
targets are added to its TARGETS table at run time. Other repositories are only read. Writes editorial/OVERLAP_AUDIT_130.md (+ .json)."""
from pathlib import Path

from ..stage127 import overlap_audit as OA
from .common130 import PAPERS, ROOT, TASK

GOAT = ROOT.parent
PBEA = GOAT / "pbea/projects/pbea/papers/shared/sections"
EXTRA = {
    "PBEA preprint (sections)": sorted(PBEA.glob("*.tex")) if PBEA.exists() else [PBEA / "introduction.tex"],
    "DLG-GNN preprint (published_v1)": [GOAT / "dlg_gnn/projects/dlg_gnn/papers/published_v1/DLG-GNN_6p.tex"],
}


def rel(p):
    try:
        return p.relative_to(ROOT)
    except ValueError:
        return Path("..") / p.relative_to(GOAT)


def main():
    OA.TARGETS.update(EXTRA)
    orig = Path.relative_to

    def relative_to(self, other, *a):   # files outside the uir repository are shown as ../<repo>/...
        try:
            return orig(self, other, *a)
        except ValueError:
            if other == ROOT and str(self).startswith(str(GOAT)):
                return Path("..") / orig(self, GOAT)
            raise
    Path.relative_to = relative_to
    try:
        out = TASK / "editorial/OVERLAP_AUDIT_130.md"
        OA.audit(PAPERS / "shared_science_130", out)
    finally:
        Path.relative_to = orig
    t = out.read_text(encoding="utf-8").replace("# OVERLAP_AUDIT_127 — uir_base manuscript vs uir_security manuscripts (local, T185)",
                                                "# OVERLAP_AUDIT_130 — uir_base manuscript vs uir_security, PBEA and DLG-GNN manuscripts (local, T230)", 1)
    out.write_text(t, encoding="utf-8")


if __name__ == "__main__":
    main()
