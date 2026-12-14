# AquaLensAI Water Quality Prediction Agent — Build Specification

## Objective

Build a Python agent that accepts sensor readings in JSON plus one or more JPG images of a water body, then returns a single JSON object with a Water Quality Index (WQI) from 0–100, a status, evidence-based reasoning, and visible-material observations.

This is a screening and decision-support tool. It must not claim that water is potable or safe based on these inputs. Photos cannot confirm chemical identity or concentration. The three sensors also do not measure microbiological hazards or many regulated contaminants.

## Input contract

### Sensor JSON

Required numeric sensor values:

| Field | Unit |
| --- | --- |
| `turbidity_ntu` | NTU |
| `ph` | pH units |
| `tds_mg_l` | mg/L (ppm may be supported if explicitly identified) |

Optional metadata: `sample_id`, `captured_at` (ISO 8601), `location`, `sensor_ids`, `calibration_date`, `temperature_c`, and `notes`.

Example:

```json
{
  "sample_id": "sample-001",
  "captured_at": "2026-11-27T10:30:00+05:30",
  "sensors": {
    "turbidity_ntu": 4.2,
    "ph": 7.1,
    "tds_mg_l": 280
  }
}
```

Reject absent, non-numeric, non-finite, or out-of-configured-range values with a clear input error. Do not silently guess units. Sensor range validation is not a safety determination.

### Images

- Accept one or more local `.jpg` / `.jpeg` files.
- Check existence, file type, size, and configured count limit before calling the model.
- Label each image in the request so visual observations can cite it.
- Use the OpenAI Responses API image input content format; local CLI images can be sent as base64 data URLs.
- Treat image analysis as description of visible cues only: e.g. cloudy appearance, suspended sediment, algae-like material, floating debris, foam, or an oil-like sheen.

## Output JSON contract

Successful assessment:

```json
{
  "sample_id": "sample-001",
  "assessment_status": "screening_only",
  "water_quality_index": 72,
  "water_quality_status": "Good",
  "reasoning": [
    "The submitted readings fall within the configured screening rubric's favorable bands.",
    "The image shows no clear visible concern, but appearance cannot establish chemical or microbiological safety."
  ],
  "observations": [
    {
      "item": "suspended sediment",
      "kind": "visual_observation",
      "evidence": "Cloudy appearance in image 1"
    }
  ],
  "sensor_summary": {
    "turbidity_ntu": 4.2,
    "ph": 7.1,
    "tds_mg_l": 280
  },
  "limitations": [
    "This screening result is not a drinking-water safety determination.",
    "Visual inspection cannot confirm chemical identity or concentration."
  ]
}
```

`water_quality_index` is an integer from 0 (worst) to 100 (best). `water_quality_status` must be one of `Excellent`, `Good`, `Fair`, `Poor`, `Very Poor`. Configure non-overlapping WQI ranges in the rubric and test every boundary. Proposed initial display bands (requiring domain review before use): Excellent 90–100, Good 70–89, Fair 50–69, Poor 25–49, Very Poor 0–24.

If the evidence is insufficient, return `water_quality_index: null`, `water_quality_status: "Insufficient Data"`, and explain the missing or conflicting evidence. This status is an additional error/uncertainty state, not one of the five scored water-quality categories.

Observations must distinguish evidence type: `visual_observation` or `sensor_indication`. Do not list a chemical as confirmed based on a photo. When the identity is uncertain, describe the visible appearance or say `unknown`. Do not emit model confidence percentages. The UI may use consistent color-coded attention labels for observation cards, clearly distinguished from water-safety ratings.

## WQI methodology

The prompt does not define a formula for combining turbidity, pH, TDS, or image observations into a WQI. Before implementation, select and document a domain-approved index method and applicable jurisdiction, intended water use, sensor calibration assumptions, units, thresholds, component weights, image contribution (if any), and version/review date.

Implement the numeric WQI computation deterministically in Python using that reviewed rubric. Do not ask the language model to invent thresholds or calculate an authoritative index from general knowledge. Use the model for image-grounded observations and concise synthesis; keep sensor-to-score math in versioned code. If no approved formula exists, label the value a **provisional screening score**, document its assumptions, and do not call it a regulatory or scientifically validated WQI. Do not silently treat a visual judgment as chemical measurement.

For samples outside the rubric's validated range, with unreliable/calibration-expired readings, or with material sensor conflicts, return insufficient data according to the reviewed policy.

## Processing flow

1. Parse JSON and validate required fields, units, ranges, metadata, and images before an API call.
2. Apply deterministic, versioned sensor rubric calculations in Python.
3. Send sensor context and labeled images to a vision-capable model for visible observations only.
4. Combine the deterministic result and image observations. Explain which evidence affected the score and note conflicts and limitations.
5. Request structured JSON output; parse it and validate application rules locally, including status/index alignment and allowed observation kinds.
6. Emit one JSON object to stdout. Send diagnostics to stderr. On failure, return a parseable JSON error envelope and nonzero exit code; never invent an assessment to mask a failure.

Reasoning should be a brief explanation grounded in the supplied readings, rubric, and visible cues. Do not expose hidden chain-of-thought.

## OpenAI API and Python design

- Use the official `openai` Python SDK with the Responses API for multimodal input.
- Read credentials from `OPENAI_API_KEY`; never commit or log secrets.
- Read the model ID from `OPENAI_MODEL`. Select a currently supported model that accepts image input and structured outputs; validate availability in the deployment project.
- Use `client.responses.parse(...)` and a Pydantic output model (or JSON Schema structured output). Handle refusal, incomplete output, absent parsed output, API errors, and local business-rule validation explicitly.
- Put the JSON sensor record and task instructions in text content and each JPG in an `input_image` content item.
- Configure response storage to match product privacy requirements; use `store=False` if stored response retrieval is not needed and deployment requirements permit.
- Set timeouts, bounded retries for transient failures, and image count/size limits. Do not retry invalid input or schema/business-rule errors as transient failures.

Illustrative SDK shape (confirm exact arguments against the pinned SDK version):

```python
from openai import OpenAI

client = OpenAI()
response = client.responses.parse(
    model=settings.model,
    input=[
        {"role": "system", "content": SYSTEM_INSTRUCTIONS},
        {"role": "user", "content": [
            {"type": "input_text", "text": serialized_sensor_and_rubric_context},
            *image_content_items,
        ]},
    ],
    text_format=WaterQualityAssessment,
    store=False,
)
assessment = response.output_parsed
```

Suggested Pydantic model fields: `sample_id`, `assessment_status`, `water_quality_index`, `water_quality_status`, `reasoning`, `observations`, `sensor_summary`, and `limitations`. Use validators for bounds and category/index consistency. Keep the deterministic score authoritative; model output must not overwrite it.

## Suggested project layout

```text
aqualens/
  __init__.py
  cli.py                 # arguments and JSON I/O
  config.py              # environment and limits
  schemas.py             # Pydantic input/output models
  validation.py          # sensor/image validation and output invariants
  wqi.py                 # reviewed, versioned deterministic rubric
  assessment.py          # Responses API integration
  prompts.py             # versioned vision instructions
  errors.py
  history.py             # persist and retrieve timestamped assessments
  ui.py                  # Streamlit dashboard
examples/
  sample.json
  sample.jpg
  history/                # optional local development data
pyproject.toml
.env.example             # names only; no secrets
README.md
```

## Streamlit user interface

Provide a polished Streamlit application as the main user experience, while retaining the CLI for batch and integration use. The UI should make the current status easy to understand at a glance and keep the underlying evidence and limitations accessible.

### Main dashboard

- Provide a sidebar or top section for uploading a sensor JSON file and one or more JPG/JPEG images. Show parsed sensor values and image thumbnails before assessment, with clear validation errors.
- Add an explicit **Analyze sample** action. Show progress while validating, calculating the deterministic WQI, and requesting image observations.
- Display the WQI prominently as a 0–100 metric or gauge, with the status shown in a large, color-coded badge/card. Use accessible status colors consistently: Excellent green, Good teal/blue-green, Fair amber, Poor orange, and Very Poor red. Include text labels and sufficient contrast so color is never the only signal.
- Show short reasoning, sensor readings, image observations with image references, assessment timestamp, rubric version, and limitations in clearly separated sections.
- Preserve the exact JSON response in an expandable section and offer a download button for the result.
- Show errors as actionable messages; never display a stale prior result as if it belonged to the newly uploaded sample.

### Trends and history

- Add a history page/tab with a date range filter and optional sample/location filters (location filtering only when location metadata is provided).
- Plot WQI over time with a line chart, timestamp on the x-axis and 0–100 score on the y-axis. Include the configured status-band boundaries and status-colored markers; show gaps for missing observations rather than interpolating them as measurements.
- Provide separate time-series charts for turbidity, pH, and TDS, with units and sensible axes. Do not place sensors with different units on a shared axis.
- Include status counts and summary statistics for the selected period. Make charts interactive where practical, with hover details for sample ID, timestamp, WQI/status, and sensor readings.
- Allow users to select a historical sample and view its full assessment and submitted images, subject to the application's retention policy.
- Explain that trends describe the stored samples and do not imply causation or fill missing data.

### History storage

Trend graphs require multiple timestamped assessments. Define a storage adapter so development can use SQLite and deployments can configure an appropriate database. Persist only the information needed for the history feature: sample ID, timestamp, sensor readings and units, WQI, status, rubric/prompt/model versions, reasoning/observations, and optionally image references. Avoid storing raw images by default; if image retention is enabled, make it explicit, access-controlled, and governed by a retention policy. Handle duplicate sample IDs and timestamps deterministically.

When there is no stored history, show an informative empty state and explain that trend charts become available after additional samples are assessed. Do not fabricate historical points. A single sample may appear as one point but should not be presented as a trend.

### UI implementation and behavior

- Use Streamlit with charting components available in the pinned environment (for example, Plotly or Altair); keep data transformation and WQI logic in the shared application modules rather than embedding them in UI callbacks.
- Cache only safe, repeatable operations. Never cache or persist API credentials, and avoid caching private image bytes or user-specific assessments across sessions.
- Keep uploaded files within configured size/type limits and avoid writing them to public/static paths. Apply the same validation and privacy rules as the CLI.
- Make the layout responsive and accessible: descriptive headings, units on axes, readable contrast, status labels, and helpful empty/loading/error states.
- Provide a clear configuration mechanism for local development and deployment, including model, storage location, rubric version, and upload limits.

CLI proposal:

```text
python -m aqualens.cli --sensors sample.json --image pond.jpg [--image pond-detail.jpg]
```

Exit codes: `0` success, `2` invalid input, `3` model/service failure, `4` invalid model output. Return an error JSON object on stdout on failure, with detail on stderr.

## Dependencies and configuration

- Python 3.11 or newer.
- `openai`, `pydantic`, `streamlit`, and a charting library such as `plotly` or `altair`; pin compatible versions in project metadata. Add `pytest` for automated acceptance/unit tests if the project adopts a test suite.
- `OPENAI_API_KEY`, `OPENAI_MODEL`, configurable image count/size limits, rubric ID/version, and reviewed status bands.
- No threshold or component weight should be embedded without a named source, jurisdiction, version, and review date.

## Privacy and operations

- Treat photos and location metadata as sensitive. Obtain appropriate consent and disclose that image content is sent to the configured API provider.
- Do not log image bytes, API keys, or unnecessary location data. Redact inputs from exception logs.
- Accept local input paths only; do not fetch arbitrary remote URLs from the sensor JSON.
- Record rubric and prompt versions, selected model, timestamp, and request ID when appropriate, without retaining raw media unless explicitly required and disclosed.
- Surface service failures as errors rather than guessed scores.

## Acceptance criteria

- Valid JSON plus one or multiple JPGs produces exactly one schema-valid JSON assessment.
- The Streamlit dashboard accepts supported uploads, previews inputs, triggers an assessment, and displays a color-coded WQI/status, reasoning, observations, limitations, and downloadable JSON.
- The dashboard uses the same validation and deterministic WQI implementation as the CLI.
- History is persisted with timestamps and displayed in honest, filterable WQI and per-sensor trend charts; empty and single-sample states are clear and no points are fabricated.
- Missing/invalid readings, unsupported images, unreadable files, and oversized input fail clearly before the API call where detectable locally.
- WQI is in 0–100, or null for insufficient data; the status matches reviewed, non-overlapping bands.
- Deterministic WQI calculations are testable and versioned; the model cannot invent or replace sensor math.
- Every material is labeled as visual observation or sensor indication. Photos alone never establish chemical identity.
- Refusals, incomplete outputs, timeouts, rate limits, and API errors never result in fabricated scores.
- Documentation states that the result is not a drinking-water safety certification and explains sensor limitations.
- Before production use, domain experts approve the rubric and it is evaluated on representative held-out samples, including calibration and error analysis.

## OpenAI documentation

- [Images and vision](https://developers.openai.com/api/docs/guides/images-vision) — image inputs and multimodal analysis.
- [Structured model outputs](https://developers.openai.com/api/docs/guides/structured-outputs) — Pydantic parsing and handling refusals, incomplete outputs, API errors, and business rules.
- [Text generation with the Responses API](https://developers.openai.com/api/docs/guides/text?api-mode=responses) — Python Responses API usage.
