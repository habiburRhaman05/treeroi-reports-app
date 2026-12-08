"""Cross-checks model.py against Chris's own JavaScript compute() (run in Node) on the same input. python tests/test_model.py [data.json]"""
import json, math, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import model

JS = Path(sys.argv[2]) if len(sys.argv) > 2 else None


def close(a, b):
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)


def check(data_file: Path, js_file: Path) -> None:
    S = json.loads(data_file.read_text(encoding="utf-8"))
    py = model.compute(S)
    js = json.loads(subprocess.run(["node", str(js_file), str(data_file)], capture_output=True, text=True, check=True).stdout)
    assert [o["id"] for o in py["opps"]] == [o["id"] for o in js["opps"]], ([o["id"] for o in py["opps"]], [o["id"] for o in js["opps"]])
    for a, b in zip(py["opps"], js["opps"]):
        for k in ("title", "saw", "when"):
            assert a[k] == b[k], (a["id"], k, a[k], b[k])
        for k in ("lo", "hi", "jobsLo", "jobsHi", "revLo", "revHi", "gpLo", "gpHi"):
            assert close(a[k], b[k]), (a["id"], k, a[k], b[k])
    for k in js["T"]:
        assert close(py["T"][k], js["T"][k]), (k, py["T"][k], js["T"][k])
    assert py["wins"] == js["wins"] and py["asks"] == js["asks"] and py["notChecked"] == js["notChecked"], "wins, questions or not-checked lists differ"
    assert py["tier"]["name"] == js["tier"]["name"] and close(py["be"]["cons"], js["be"]["cons"]) and close(py["be"]["bench"], js["be"]["bench"])
    print(f"ok: {data_file.name}: {len(py['opps'])} opportunities, revenue {model.money(py['T']['revLo'])} to {model.money(py['T']['revHi'])} a month, all equal to Chris's page")


if __name__ == "__main__":
    data = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "arbor-services.json"
    check(data, JS or Path(sys.argv[2]))
