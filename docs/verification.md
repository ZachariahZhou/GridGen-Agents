# Version 0.2.0 publication verification

Local checks completed on **2026-10-21**, Linux / Python 3.12.7. Snapshot: **research_intent_v4**.

| Check | Result |
|---|---|
| Complete curated regression suite | **985 passed, 3 skipped**, 327.83 seconds |
| Fresh packaged generation examples | **7/7** accepted |
| Earlier shipped models, independently reloaded and solved | **5/5** accepted |
| New purpose-evidence integrity | **39** requests, **59** variants, **12** representative native models; counts, request checks, model contents and hashes verified |
| Existing compact evidence | 30 delivery grades, 118 response tasks, 225 components, 48 independent ratios and 144 static electrical runs verified |
| Offline wheel build and isolated installation | Passed |
| Installed solver/export checks outside checkout | **4/4** passed: balanced distribution, unbalanced distribution, hierarchy and transmission |
| Wheel/source correspondence | All **182** runtime Python/catalog entries byte-identical |
| Minimum-version syntax | Selected Python source parses with Python 3.11 grammar |
| External LLM calls during publication checks | **0** |

The three skipped tests optionally replay exact historical M97 raw artifacts. Those large original directories are not distributed. Active runtime, isolated native-worker, permissions, planning, purpose, response, revision and export tests ran. Selected fixtures are local to this repository and do not require the parent research workspace.

The installation check reused existing dependency packages while installing the new wheel into an isolated target. It is not a clean-machine network installation test. [requirements-tested.txt](../requirements-tested.txt) lists tested direct dependencies.

The seven-example [gallery](assets/gallery_manifest.json) was regenerated with the published runtime and binds source, model and figure hashes. Five earlier native examples were reloaded and electrically evaluated in temporary directories; MATPOWER matrices were compared with saved JSON. The twelve additional purpose models retain their experiment-time simulation evidence; their publication check verifies contents, counts and integrity, without claiming twelve new solver runs. Five purpose figure groups were redrawn from the published compact data.

The [machine-readable summary](verification-summary.json) records actual checks and the wheel checksum. [Research results](results/README.md) remain recorded experimental evidence. Neither baseline experiments nor the complete live language matrix were rerun during packaging.

## Reproduce

```bash
python -m pip install -e '.[dev,transmission,plots]'
python -m pytest -q
python scripts/release_smoke.py --transmission
python scripts/check_examples.py
python scripts/verify_release_results.py --solvers
python scripts/verify_intent_results.py
python scripts/build_gallery.py
python scripts/plot_intent_results.py
```

The source, interface and explanatory documentation use English. Original bilingual parser patterns and request fixtures are preserved using Unicode escapes. Generated figures carry source provenance; regenerating PDF files can change binary hashes through metadata even when their numerical content is unchanged.

No remote CI outcome is claimed before publication. After pushing, inspect [GitHub Actions](https://github.com/ZachariahZhou/GridGen-Agents/actions/workflows/package-check.yml) for the actual Python 3.11/3.12 package and solver jobs.
