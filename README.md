# AquaLensAI

Streamlit application for screening water samples from turbidity, pH, and TDS readings plus JPG/PNG images. The application includes a local SQLite history for WQI and sensor trends.

## Important limitation

The bundled WQI rubric is a **provisional demo heuristic**, not a validated or regulatory WQI. Its sensor bands and equal weighting require review by water-quality domain experts before any consequential use. The app cannot certify drinking-water safety. Images can describe visible appearance but cannot identify dissolved chemicals or pathogens.

## Run locally

Requires Python 3.11+ and an OpenAI API key for image analysis.

## Initial Setup
```bash
python -m venv venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\venv\Scripts\Activate.ps1
pip install -e .
```
## Run
```bash
.\venv\Scripts\Activate.ps1
python -m streamlit run streamlit_app.py 


Set `OPENAI_API_KEY` in the project-root `.env` (loaded automatically at startup; shell variables take precedence), your shell, or `.streamlit/secrets.toml`. Optionally set `OPENAI_MODEL` and `AQUALENS_DB`. Then start the UI:

```bash
python -m streamlit run streamlit_app.py
python -m streamlit run streamlit_app.py --server.port 8866
```

The UI lists today's water-body entries (seeded with four demo lakes). Use **＋ Add entry** to enter the water body, reading time, turbidity, pH, TDS, the visual cues you see and a JPG/JPEG/PNG photo (up to 8 MB). Each row shows the photo thumbnail (click to enlarge), sensor widgets and cues; **Open assessment** runs the analysis for that entry. Entries (readings, cues and the photo as a BLOB) are stored in the SQLite `entries` table; the four demo lakes are seeded once. The list auto-refreshes every 10 s. The demo lake photos in `examples/images/lakes/` are openly licensed Wikimedia Commons photos (closest matches, mostly from other water bodies); see `examples/images/lakes/CREDITS.md` for attribution. The history database defaults to `data/aqualens.db`; assessments do not retain raw images, but entries do. The **History & trends** page is a dashboard of about 10 years of weekly readings per demo water body (synthetic data from `aqualens/trends.py`, deterministic) with WQI, sensor and visual-indicator trends; assessments you run for the same water bodies are added to the charts. The CLI still accepts sensor JSON files.

CLI:

```bash
python -m aqualens.cli --sensors examples/sample.json --image examples/sample.jpg
```

## Sensor ingestion API

The API starts automatically with the Streamlit app (default `0.0.0.0:8000`; set `AQUALENS_API_PORT`/`AQUALENS_API_HOST`, or `AQUALENS_API_ENABLED=0` to disable). To run it standalone: `uvicorn aqualens.api:app --port 8000`.

```bash
curl -X POST localhost:8000/api/readings -H 'Content-Type: application/json' -d '{"sensor_data": {"turbidity": 3.42, "ph": 7.18, "tds": 215.6, "samples": 1, "source": "simulated", "water_source": "Local Container Water", "timestamp": "2026-12-10T10:15:30+05:30", "image_path": "/shared/captures/20261210_101530.jpg"}}'
```

`image_path` is read only if it lies under `AQUALENS_IMAGE_ROOT` (shared filesystem). Otherwise send `image_base64` in `sensor_data` or use multipart `POST /api/readings` as multipart (`sensor_data` JSON string + `image` file). Set `AQUALENS_API_KEY` to require an `X-API-Key` header. Posted entries appear in the home list newest first. `turbidity`, `ph` and `tds` are optional; missing values show as `-`. Such entries can still be assessed from the image alone; the WQI and any sensor-dependent section show "Not Known" (and the result is not added to the trend history).

## Theme

The dashboard uses a "poster" theme (pale aqua background, navy and teal, wave accents) from `aqualens/theme.py` and `.streamlit/config.toml`. To go back to the original look, set `AQUALENS_THEME=classic`, delete `.streamlit/config.toml`, and restart Streamlit.

The History & trends page uses a compare-board layout (a card per water body, yearly average grid, latest-reading bars). Set `AQUALENS_HISTORY_LAYOUT=classic` to get the earlier chart-heavy layout back.

## Configuration

- `OPENAI_API_KEY`: required for visual analysis. Never commit it.
- `OPENAI_MODEL`: defaults to `gpt-4.1-mini`; choose a model enabled for your API project with image-input and structured-output support.
- `AQUALENS_DB`: optional SQLite path, defaults to `data/aqualens.db`.

For Streamlit secrets, create `.streamlit/secrets.toml` with `OPENAI_API_KEY = "..."`; this file is excluded from version control.

Image files and sensor readings are sent to the configured OpenAI API for analysis. Assessments and readings are stored locally in SQLite; raw image files are not stored by the app. Review applicable privacy requirements before deployment.
