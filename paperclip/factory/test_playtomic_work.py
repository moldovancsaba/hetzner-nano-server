import tempfile
from pathlib import Path
from unittest.mock import patch

import playtomic_work as job

url = "https://playtomic.com/clubs/example"
pending = {"url": url, "source_state": "pending"}
collected = {**pending, "source_state": "collected",
             "evidence": {"name": "Example Padel", "street": "27 Example Street", "city": "Boston",
                          "postcode": "02116", "country": "US", "website": "https://example.org"}}
with tempfile.TemporaryDirectory() as directory:
    path = Path(directory) / "state.sqlite3"

    def send(*rows, cursor=0):
        return job.exchange(path, {"job": job.JOB, "cursor": cursor, "batches": [list(rows)]})

    assert send(pending)["counts"] == {"waiting": 1}
    assert job.work(path, 1)["processed"] == 0
    assert send(collected)["counts"] == {"ready": 1}
    with patch.object(job, "research", return_value={"official": "not-checked"}):
        assert job.work(path, 1)["processed"] == 1
        assert job.work(path, 1)["processed"] == 0
    receipt = send(collected)
    assert receipt["counts"] == {"done": 1} and len(receipt["outcomes"]) == 1
    assert send(collected, cursor=receipt["cursor"])["outcomes"] == []
    replacement = {**collected, "evidence": {**collected["evidence"], "name": "Replacement Padel"}}
    assert send(replacement)["counts"] == {"ready": 1}
    assert job.claim(path, 100)
    assert job.claim(path, 120) is None
    assert job.claim(path, 341)
    with patch.object(job, "PublicWeb") as web:
        report = job.research({"evidence": '{"website":"https://playtomic.com/clubs/example","name":"Example","street":"27 Example Street"}'}, [])
        assert report["official"] == "not-checked"
        web.assert_not_called()

print("Shared Playtomic queue: pending to ready, durable results, idempotency and lease recovery passed")

from types import SimpleNamespace
import json
with patch.object(job, "PublicWeb") as web:
    web.return_value.page.return_value = {"url": "https://club.org", "sha256": "a" * 64,
        "text": "Example Padel 27 Example Street info@club.org +36 1 234 5678"}
    result = job.research({"evidence": json.dumps(collected["evidence"])}, [])
    assert result["official"] == "name-and-street-corroborated"
    assert result["field_candidates"]["emails"] == ["info@club.org"]
    assert result["write_authority"] == "none"
    assert "description" in result["requested_checks"]
    assert job.research({"evidence": json.dumps(collected["evidence"])}, [url])["official"] == "not-checked"
print("Research returns source-grounded field candidates without destination write authority")
