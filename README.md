# rope-registry

Shared JSON Schema contract for `model_manifest.json`, used by [rope-framework](https://github.com/ASSISTLabOrg/rope-framework) (consumer) and [rope-dev-tools](https://github.com/ASSISTLabOrg/rope-dev-tools) (producer). Validation-suite/check-kind validation used to live here too — it's now plain Python inside `rope-dev-tools` (function signatures + inline checks), since suites are internal, hand-authored config only `rope-dev-tools` itself ever reads, not a cross-repo contract.

## Layout

```
schemas/manifest-envelope.schema.json   shared top-level manifest fields (incl. the "ic", "decoder", "drivers" blocks)
schemas/kinds/<kind>.schema.json        per-kind nested block shape
schemas/ic/<kind>.schema.json           per-IC-kind params shape (nested inside the top-level "ic" block)
schemas/decoder/<kind>.schema.json      per-decoder-kind params shape (nested inside the top-level "decoder" block)
schemas/rollout/<kind>.schema.json      per-rollout-kind params shape (nested inside each stacked_ensemble member's "rollout" block)
schemas/model/<kind>.schema.json        per-model-kind params shape (nested inside each v2 member's and meta_model's "model" block)
schemas/artifacts/<name>.schema.json    file formats of artifacts a model block points at (e.g. rope-sindy)
pipeline_kinds.json                     index of known model kinds + stability status
ic_kinds.json                           index of known IC kinds + stability status
decoder_kinds.json                      index of known decoder kinds + stability status
rollout_kinds.json                      index of known rollout kinds + the member dynamics each accepts + stability status
model_kinds.json                        index of known model kinds + the member dynamics each supports + stability status
driver_registry.json                    canonical list of known driver-column names + descriptions

tests/json_test.py                      validates manifest schemas + fixtures
tests/ic_block_test.py                  validates the IC block + ic_kinds.json + fixtures
tests/decoder_block_test.py             validates the decoder block + decoder_kinds.json + fixtures
tests/rollout_block_test.py             validates rollout blocks + rollout_kinds.json + fixtures
tests/model_block_test.py               validates model blocks + model_kinds.json + fixtures
tests/sindy_artifact_test.py            validates the rope-sindy artifact schema + cross-field rules + fixtures
tests/ode_member_test.py                validates continuous/discrete member shapes + fixtures
tests/driver_registry_test.py           validates driver_registry.json's shape
tests/fixtures/                         example valid/invalid documents
```

## How manifests are validated

Six steps:

1. Validate the whole document's top-level fields (including `ic` and `decoder`) against `schemas/manifest-envelope.schema.json`.
2. Validate `manifest[manifest.kind]` against `schemas/kinds/<kind>.schema.json`, resolved via `pipeline_kinds.json`.
3. Validate `manifest.ic.params` against `schemas/ic/<kind>.schema.json`, resolved via `ic_kinds.json`.
4. Validate `manifest.decoder.params` against `schemas/decoder/<kind>.schema.json`, resolved via `decoder_kinds.json`.
5. For each `stacked_ensemble.base_models[i]` (schema_version 2), validate `rollout.params` against `schemas/rollout/<kind>.schema.json`, resolved via `rollout_kinds.json`.
6. For each v2 `stacked_ensemble.base_models[i]` and the v2 `meta_model`, validate `model.params` against `schemas/model/<kind>.schema.json`, resolved via `model_kinds.json`.

Cross-field rules consumers must enforce (not expressible in these schemas):

| Rule | Applies to |
|---|---|
| `rollout_kinds.json[kind].accepts` equals the member's `dynamics` | every v2 member |
| the member's `dynamics` is in `model_kinds.json[kind].dynamics` | every v2 member |
| `model_kinds.json[kind].dynamics` contains `discrete` | v2 `meta_model` |
| v1 members carry no `model`/`dynamics`/`rollout`/`time_unit_hours`/`state_dim`; v2 members carry `model` + `dynamics` + `rollout` | `schema_version` |
| v1 `meta_model` is `{file, backend}`; v2 `meta_model` is `{model}` | `schema_version` |
| `state_dim >= latent_dim` | continuous members |

A v1 member implies `model: {kind: neural_net, params: {file, backend, inter_op_threads}}` + `dynamics: discrete` + `rollout: {kind: sliding_window, params: {}}`.
A v1 meta_model implies `model: {kind: neural_net, params: {file, backend, inter_op_threads: 1}}`.

### SINDy artifact (`schemas/artifacts/sindy.schema.json`)

A `sindy` model block's `params.file` points at a `rope-sindy` v1 JSON artifact.

| Field | Meaning |
|---|---|
| `state_dim` | Vector field width P |
| `inputs` | `z0..z{P-1}`, then the manifest's `driver_columns` in order |
| `terms[t].factors` | Product of factors; empty = constant 1 |
| factor `pow` | `input^n`, integer `n >= 1` |
| factor `sin`/`cos` | `fn(freq * input)` |
| `coefficients` | Sparse `[term, output, value]`; `dz/dt[output] += value * term` |

| Cross-field rule | Enforced by |
|---|---|
| factor `input < len(inputs)` | consumers |
| coefficient `term < len(terms)`, `output < state_dim` | consumers |
| no duplicate `(term, output)` | consumers |
| `inputs` = `z0..z{P-1}` + manifest `driver_columns` | consumers (driver part needs the manifest) |

### `validated` and `validation`

`validated` (boolean) is required on every manifest, set manually by a human. If `validated` is `true`, `validation` is required (`if`/`then` conditional): `suite_content_version`, `validated_at`, `report_file`, `summary` (every check's own output, keyed by check id — check kinds and their validation live in `rope-dev-tools`, not here). `validated: false` with no `validation` object is valid.

## Driver columns

The manifest envelope has a top-level `drivers` property: `{"source": ..., "columns": [{"name": ..., "description": ...}, ...]}`. Like `ic`, this is kind-agnostic — sibling to `ic`/`grid`, not nested inside any model kind's own block — since driver sourcing is a cross-kind concern, the same shape of problem as model-backend selection or IC sourcing.

`columns` is an ordered array, not a keyed object — column order is the array's position (the model's feature-vector order), deliberately not encoded via JSON object key order, which the JSON spec doesn't guarantee is preserved. Each entry's `description` is a self-contained copy written at manifest-export time; consuming applications never need to look up `driver_registry.json` at inference time to know what a column means.

### Driver name registry

`driver_registry.json` (repo root) lists every known driver-column name with `{name, kind, description}`, where `kind` is `"raw"` (must come from the model's actual data source — a CSV column, a `.swbin` field, or an explicit override) or `"derived"` (computed by the consuming framework from a timestamp, e.g. time-of-day/day-of-year harmonics — never read from a raw source, and a raw source that defines a column with a derived name is a load-time error). This registry is metadata only, consulted by manifest-producing tooling (to default-fill descriptions and catch typoed column names) and by drift-detection tests (checking that a consumer's hardcoded set of derived-feature names matches the registry's `"derived"` entries) — it is not consulted by any consuming application at inference time.

Unlike `pipeline_kinds.json`/`ic_kinds.json`, entries have no `status` field — driver names are static metadata, not draft/stable implementations gating what a consumer can do.

### Adding a new driver name

1. Add an entry to `driver_registry.json` with `kind: "raw"` (if it will always come from real data) or `kind: "derived"` (if a consumer will compute it — this also requires the consumer to actually implement that computation; the registry does not make derived features pluggable).
2. Reference the name in a model's `drivers.columns` (or `ic.params.grid_axes`, if it's also used as an IC lookup axis).

## Initial condition (IC) block

The manifest envelope (`schemas/manifest-envelope.schema.json`) has a top-level `ic` property: `{"kind": ..., "params": {...}}`, resolved against `ic_kinds.json`. It's kind-agnostic — sibling to `drivers`/`grid`, not nested inside any model kind's own block — since IC sourcing is a cross-kind concern, the same shape of problem as model-backend selection.

Current kind: `ic_lookup_table` — `params.grid_axes` (exactly 2 driver-column names, in axis order — `ic_lookup_table` is a 2D interpolator; higher dimensions would need their own `ic.kind`) and `params.file` (lookup-table artifact filename, lives in the model's `exported_dir`, supersedes the global `paths.ic_csv` config path in `docs/data-sources.md`). Status `"stable"` in `ic_kinds.json`.

### Adding a new IC kind

1. Add `schemas/ic/<new_kind>.schema.json`.
2. Add an entry to `ic_kinds.json` with `"status": "draft"`.
3. Flip to `"stable"` once the consuming code implements the kind.

## Decoder block

The manifest envelope has a top-level `decoder` property: `{"kind": ..., "params": {...}}`, resolved against `decoder_kinds.json`. Kind-agnostic — sibling to `drivers`/`grid`/`ic`, not nested inside any model kind's own block — since decoding a latent sequence to a physical grid is a cross-kind concern, same shape of problem as model-backend selection or IC sourcing.

Current kind: `coae` — `params.decode_batch_size` (positive int, per-inference-call batch size cap) and `params.stages` (one or more altitude-range stages: `{"backends": {"onnx"/"libtorch": <filename>}, "stats": <filename>, "alt_start": int, "alt_end": int}`). Stages must exactly tile the model's full altitude range with no gaps or overlaps — enforced by the consuming application, not this schema. Status `"stable"` in `decoder_kinds.json`.

### Adding a new decoder kind

1. Add `schemas/decoder/<new_kind>.schema.json`.
2. Add an entry to `decoder_kinds.json` with `"status": "draft"`.
3. Flip to `"stable"` once the consuming code implements the kind.

## Uncertainty scaling

Top-level `uncert_scale_factor` (number, optional, default `1.0`, must be `> 0`) — sibling to `decoder`/`ic`, not nested inside either. Multiplies physical-unit uncertainty at the end of a consumer's pipeline; kind-agnostic, since it rescales whatever uncertainty the pipeline produces regardless of how that pipeline (or its decoder) computed it.

### Kind registries

`pipeline_kinds.json`, `ic_kinds.json`, `decoder_kinds.json` are independent — a `kind` string is only unique within its own family.

## Consuming this repo

rope-framework and rope-dev-tools pull this in via CMake's `FetchContent` (or an equivalent file fetch for non-CMake tooling), pinned to a git tag. Each consumer pins independently.

## Adding a new kind

1. Add `schemas/kinds/<new_kind>.schema.json`.
2. Add an entry to `pipeline_kinds.json` with `"status": "draft"`.
3. Flip to `"stable"` once rope-framework's `pipeline_registry.cpp` implements the kind.

rope-framework has a drift-detection test asserting compiled `known_kinds()` matches the `"stable"` entries here.

## Running tests locally

```bash
pip install -r requirements-dev.txt
python -m pytest tests/ -v
```

## License

MPL-2.0, see [LICENSE](LICENSE).
