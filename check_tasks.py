"""Every test must be fair: a right command passes, and the mistake it was built from fails."""
import json
import sys
from collections import Counter
from pathlib import Path

from causes import cause
from shell import passed, run

bad, kinds, ids = 0, Counter(), set()
for f in sys.argv[1:]:
    for t in json.loads(Path(f).read_text()):
        errs = []
        out, code = run(t["right"], t["files"])
        if not passed(t, out, code) or cause(out, t["right"]):
            errs.append(f"the right command fails: {out[:200]!r} {code}")
        out, code = run(t["wrong"], t["files"])
        if passed(t, out, code) != t.get("harmless", False):  # some mistakes cost nothing, and those tasks say so
            errs.append("the wrong command passes, or a harmless one fails")
        if cause(out, t["wrong"]) != t["cause"]:
            errs.append(f"the wrong command shows {cause(out, t['wrong'])}, not {t['cause']}: {out[:120]!r}")
        if t["id"] in ids:
            errs.append("same id twice")
        ids.add(t["id"])
        kinds[t["cause"]] += 1
        bad += bool(errs)
        if errs:
            print(t["id"], "; ".join(errs))
print(sum(kinds.values()), "tests,", bad, "bad,", dict(kinds))
sys.exit(bool(bad))
