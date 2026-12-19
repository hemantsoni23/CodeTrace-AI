# Five-minute synthetic demo

Run from the project root after the README setup. Use new paths below; the generator refuses existing directories. It creates synthetic saved changes in a disposable repository and stages fixture files there, without making a commit or touching the project's Git state.

```sh
python3 scripts/create-demo.py /tmp/codetrace-release-demo --review
backend/.venv/bin/codetrace-server start --data-dir /tmp/codetrace-release-state
```

1. Open `http://127.0.0.1:8765/`, connect with the token from that state directory, and register `/tmp/codetrace-release-demo` with explicit trust.
2. Inspect **Changes**: staged originals, unstaged modifications, and separately listed `new helper.py`. Choose the **unstaged** snapshot and start deterministic review.
3. Open the completed review. Expect **PY001 at `quantities.py:4–5`** for the newly introduced bare `except: pass`. Open evidence and record its job UUID. Rate the finding Useful; this is feedback, not correctness ground truth.
4. Open the demo folder in VS Code with the packaged extension configured to the same service/token path. Use **CodeTrace: Open Review by ID** and that UUID. The finding ID, feedback and snapshot are shared.
5. In the dashboard **Index**, explicitly build the index, search for `total`, and open a checked source excerpt. In **Provenance**, record a self-report if desired; initially source attribution is unknown.
6. In **Evaluations**, choose `python-review-v1`, the all-case split, and deterministic provider. Run it twice and compare completed runs. Expect 24 completed cases and zero score deltas. The exact proxy baseline is 8 matches, 1 false positive and 7 misses, plus one unscored ambiguous warning; labels remain drafts.
7. Switch light/dark/system theme, use Tab and **Skip to main content**, and narrow the viewport. For a stale-evidence demonstration, edit the demo's `quantities.py` after reviewing and request evidence again: retained findings stay readable, current source is refused until a new review.

![Review dashboard](screenshots/dashboard-light.png)

![Evaluation comparison](screenshots/comparison-dark.png)

Equivalent CLI commands use the same service state:

```sh
backend/.venv/bin/codetrace-server repositories register /tmp/codetrace-release-demo --trust --name Demo --data-dir /tmp/codetrace-release-state
backend/.venv/bin/codetrace-server evaluations start python-review-v1 --split all --idempotency-key demo-eval-a --data-dir /tmp/codetrace-release-state
```

If already registered in the dashboard, reuse its ID instead of registering twice. Use returned UUIDs with `jobs wait`, `evaluations wait`, `evaluations show`, or `evaluations compare BASELINE_UUID CANDIDATE_UUID`. See the [API](api.md) for request bodies and the [evaluation guide](evaluation.md) for report interpretation.

Stop with `backend/.venv/bin/codetrace-server stop --data-dir /tmp/codetrace-release-state`. Remove only these disposable demo/state directories when finished. A real model is optional; screenshots and release tests use synthetic inputs/runtime fixtures and do not establish real-model quality.
