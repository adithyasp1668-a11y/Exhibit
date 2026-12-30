import csv
import json
import subprocess
import sys


def test_review(tmp_path):
    def run(*args, ok=True):
        result = subprocess.run([sys.executable, "-m", "eval.claim_review", *args],
                                capture_output=True, text=True)
        assert (result.returncode == 0) == ok, result.stderr
        return result.stdout + result.stderr

    case = tmp_path / "case.json"
    sheet = tmp_path / "review.csv"
    empty = tmp_path / "empty.csv"
    run(empty)
    assert "No claims" in run(empty, "--score", ok=False)
    case.write_text(json.dumps({
        "id": "test", "tool_log": [{"summary": "ok", "exhibits": ["A"]}],
        "causes": [{"rank": 1, "claims": [{"text": "=test", "exhibits": [key]}
                                         for key in ["A", "B"]]}],
    }))
    run(sheet, case)
    assert "verdict and reason" in run(sheet, "--score", ok=False)
    with sheet.open() as stream:
        rows = list(csv.reader(stream))
    assert rows[1][3] == "'=test"
    for row in rows[1:]:
        row[-2:] = ["supported", "test"]
    with sheet.open("w") as stream:
        csv.writer(stream).writerows(rows)
    assert "needs evidence" in run(sheet, "--score", ok=False)
    rows[-1][-2] = "insufficient"
    with sheet.open("w") as stream:
        csv.writer(stream).writerows(rows)
    assert "1/2 = 50.00%" in run(sheet, "--score")

def test_safe_blocks_spreadsheet_formulas():
    from eval.claim_review import safe

    assert safe("=SUM(A1:A2)") == "'=SUM(A1:A2)"
    assert safe("+1+1") == "'+1+1"
    assert safe("-1+1") == "'-1+1"
    assert safe("@SUM(A1)") == "'@SUM(A1)"
    assert safe("Normal text") == "Normal text"
