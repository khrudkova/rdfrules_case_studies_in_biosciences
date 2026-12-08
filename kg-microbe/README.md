# KG-Microbe evaluation

## Reproduce the reported scores

From the repository root, use Python 3.12 and fetch the Git LFS data before running the evaluation.

```sh
git lfs pull
python -m pip install -r kg-microbe/notebooks/requirements_40_classes.txt -c kg-microbe/reproduction/constraints.txt
python kg-microbe/reproduction/reproduce.py
python kg-microbe/reproduction/reproduce.py --models
```

The first command that runs `reproduce.py` recomputes the scores from the two tabular prediction files and the two RDFRules task exports. It reports per-medium metrics, the paired organism-bootstrap interval, and rule-support counts from the compressed rule attribution export. The second also checks the two fitted tabular models against all 407 saved top-1 predictions.

The expected fixed-reference counts are 272 for CatBoost, 219 for CART, 257 for noisy-OR RDFRules, and 235 for maximum-confidence RDFRules. Graph-valid scoring accepts 262 and 239 predictions for noisy-OR and maximum confidence, respectively. All four models or aggregation variants use the same 407 reference cases. The CatBoost–RDFRules bootstrap interval is approximately −1.23 to 8.60 percentage points.

## Inputs and recorded model selection

- `data/` contains the frozen classification graphs, node and edge tables, and the original tabular TSVs used to recover the cohort and feature schema. `data/original_val.ttl` preserves the separate RDF validation partition. The tabular notebooks use the frozen validation TSV.
- `notebooks/` contains the 40-output CatBoost and CART notebooks and their shared loader. Open the notebooks from this checkout to refit models on the frozen inputs. The selected CatBoost model is from the CPU run `20261030T093110_767844Z`. The two CatBoost trial tables capture the CPU and GPU validation searches. CART comes from run `full_validation_20261030T093210Z_4b25cef0`, with its validation search in `reproduction/models/cart/`.
- The tabular loader failed to decode GC-content identifiers present in the training graph, leaving all four columns zero during fitting. Validation and test tables retained their original GC-content values. The reported scores use the fitted models and feature preparation documented here.
- `reproduction/constraints.txt` records the core package versions from the selected runs, which used Python 3.12.10. [`reproduction/SHA256SUMS`](reproduction/SHA256SUMS) identifies the frozen inputs, fitted models, and prediction exports.

## RDFRules pipelines

For the reported benchmark, expose `data/original_train.ttl`, `data/original_test_true.ttl`, and `reproduction/ruleset_obo_pruned.ndjson` under the RDFRules server's virtual `/kg-microbe/` directory using their original basenames. Run [`evaluation.json`](pipelines/evaluation.json) for noisy-OR or [`evaluation_maximum.json`](pipelines/evaluation_maximum.json) for maximum confidence. Both configurations require training support of at least five and merge the training and test graphs for prediction. The exact deployed RDFRules build and the full historical lineage of the saved pruned rules are unverified.

### Inspection and historical examples

- [`display_rules.json`](pipelines/display_rules.json) loads the released training graph and saved pruned rules through the same virtual paths. It recomputes support with a minimum of five and returns rules for inspection.
- [`prediction.json`](pipelines/prediction.json) is a single-organism noisy-OR example. It uses the saved pruned rules and the historical `kg_mic.ttl` graph, which is outside this release. It filters stored support strictly above five and displays up to ten supporting rules per prediction.
- [`pruning.json`](pipelines/pruning.json) records an earlier workflow using `kgm_train.ttl` and the unpruned `ruleset_new_try2.ndjson`, both outside this release. It computes PCA confidence with a minimum of 0.01, sorts by PCA confidence, prunes by coverage of existing triples, computes lift, and exports `ruleset_new_try_2_pruned.ndjson`.

The current benchmark and the earlier 10-class work use different fitted models. See [legacy notebooks](legacy/README.md) for historical provenance.
