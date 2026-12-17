"""Local Flask API and static interface for the preserved KuryenTipid GA.

Run ``python app.py`` and open http://127.0.0.1:8000. Household settings and
checked calculation snapshots are stored in a local SQLite database. Research
archives remain unchanged; public hosting is outside this development step.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import tempfile
import weakref
from pathlib import Path

from flask import Flask, abort, jsonify, render_template, request, send_from_directory
from werkzeug.exceptions import BadRequest, HTTPException

import run_ga_study_v2 as engine
from kuryentipid import planner
from kuryentipid.storage import ConflictError, NotFoundError, StorageError, Store

from kuryentipid_v3.model import ValidationError as V3InputError, parse_scenario
from kuryentipid_v3.search import run_search as run_v3_search
from kuryentipid_v3.search_cli import _summary as v3_summary

ROOT = Path(__file__).resolve().parent
WEB_ROOT = ROOT / "web"
MAX_REQUEST_BYTES = 64 * 1024
STATIC_ASSETS = frozenset({"index.html", "styles.css", "app.js", "api.js", "demo-data.js", "theme.js",
                           "v3/ui.css", "v3/shell.js",
                           "v3/fonts/inter-400.woff", "v3/fonts/inter-700.woff",
                           "v3/fonts/space-grotesk-400.woff", "v3/fonts/space-grotesk-700.woff"})


class ApiProblem(Exception):
    """A deliberately bounded, safe error response from transport validation."""

    def __init__(self, code: str, message: str, status: int, fields=None):
        self.code, self.message, self.status = code, message, status
        self.fields = fields or []
        super().__init__(message)


def create_app(testing: bool = False, database_path: str | Path | None = None) -> Flask:
    """Create a same-origin app; testing defaults never use the household store."""
    app = Flask(__name__, static_folder=None, template_folder=str(WEB_ROOT / "v3"))
    app.config["TEMPLATES_AUTO_RELOAD"] = True
    temporary_database = None
    if database_path is None:
        if testing:
            temporary_database = tempfile.TemporaryDirectory(prefix="kuryentipid-api-test-")
            database_path = Path(temporary_database.name) / "test.sqlite3"
        else:
            database_path = os.environ.get("KURYENTIPID_DB") or ROOT / "instance" / "kuryentipid.sqlite3"
    app.config.update(
        TESTING=testing,
        MAX_CONTENT_LENGTH=MAX_REQUEST_BYTES,
        DATABASE_PATH=str(database_path),
        DEBUG=False,
    )
    app.json.sort_keys = False
    store = Store(database_path)
    app.extensions["kuryentipid_store"] = store
    if temporary_database is not None:
        # Keep the directory alive for the application, not only this function.
        app.extensions["kuryentipid_temporary_database"] = temporary_database
        weakref.finalize(app, temporary_database.cleanup)
    engine_hash = hashlib.sha256(Path(engine.__file__).read_bytes()).hexdigest()

    def error_response(code: str, message: str, status: int, fields=None):
        return jsonify(error={"code": code, "message": message, "fields": fields or []}), status

    @app.after_request
    def response_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        # No Access-Control-Allow-Origin header: the frontend and API share an origin.
        return response

    @app.errorhandler(ApiProblem)
    def api_problem(error):
        return error_response(error.code, error.message, error.status, error.fields)

    @app.errorhandler(planner.InputError)
    def input_error(error):
        return error_response("INVALID_INPUT", "Please check these inputs.", 422, error.errors)

    @app.errorhandler(planner.SolverError)
    def solver_error(error):
        app.logger.error("GA calculation failed its result validation.")
        return error_response("SOLVER_ERROR", "A valid result could not be produced. No plan was accepted.", 500)

    @app.errorhandler(NotFoundError)
    def missing_record(error):
        return error_response("NOT_FOUND", "The requested saved item does not exist.", 404)

    @app.errorhandler(ConflictError)
    def version_conflict(error):
        return error_response(
            "VERSION_CONFLICT", "This household changed since it was opened. Reopen the latest version before updating it.", 409,
        )

    @app.errorhandler(StorageError)
    def storage_error(error):
        app.logger.error("The local saved-work operation could not be completed.")
        return error_response("STORAGE_ERROR", "Saved work could not be read or written. No successful save was confirmed.", 500)

    @app.errorhandler(HTTPException)
    def http_error(error):
        status = error.code or 500
        errors = {
            400: ("INVALID_REQUEST", "The request could not be read."),
            404: ("NOT_FOUND", "This resource does not exist."),
            405: ("METHOD_NOT_ALLOWED", "This HTTP method is not supported for this resource."),
            413: ("PAYLOAD_TOO_LARGE", "The JSON request must not exceed 64 KiB."),
            415: ("UNSUPPORTED_MEDIA_TYPE", "Send the request with Content-Type: application/json."),
        }
        code, message = errors.get(status, ("HTTP_ERROR", "The request could not be completed."))
        response, status = error_response(code, message, status)
        if status == 405:
            response.headers["Allow"] = ", ".join(error.valid_methods or [])
        return response, status

    @app.errorhandler(Exception)
    def unexpected_error(error):
        # Neither response bodies nor logs include submitted household values.
        app.logger.error("Unexpected API failure (%s).", type(error).__name__)
        return error_response("INTERNAL_ERROR", "The request could not be completed.", 500)

    def json_object() -> dict:
        if request.content_length is not None and request.content_length > MAX_REQUEST_BYTES:
            abort(413)
        if request.mimetype != "application/json":
            abort(415)
        try:
            payload = request.get_json()
        except (BadRequest, RecursionError):
            raise ApiProblem("INVALID_JSON", "The request body must contain valid JSON within parser limits.", 400) from None
        if not isinstance(payload, dict):
            raise planner.InputError([{"field": "$", "message": "Expected a JSON object."}])
        return payload

    def pagination() -> tuple[int, int]:
        values = []
        for field, default, minimum, maximum in (("limit", 50, 1, 100), ("offset", 0, 0, 2**63 - 1)):
            supplied = request.args.getlist(field)
            raw = supplied[0] if supplied else str(default)
            if len(supplied) > 1 or not re.fullmatch(r"[0-9]{1,19}", raw):
                raise planner.InputError([{"field": field, "message": "Enter one nonnegative whole-number query value."}])
            number = int(raw)
            if not minimum <= number <= maximum:
                raise planner.InputError([{"field": field, "message": f"Use a whole number from {minimum} to {maximum}."}])
            values.append(number)
        return values[0], values[1]

    def optional_reference(value, field: str) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str) or not value or len(value) > 64 or value != value.strip():
            raise planner.InputError([{"field": field, "message": "Use a saved item ID of 1–64 characters, or omit it."}])
        return value

    def household_payload(payload: dict) -> tuple[str, dict]:
        name = payload.get("name")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            raise planner.InputError([{"field": "name", "message": "Enter a household name of 1–80 characters."}])
        try:
            configuration = planner.validate_configuration(payload.get("configuration"))
        except planner.InputError as error:
            errors = [{"field": item["field"] if item["field"].startswith("configuration.") else "configuration." + item["field"],
                       "message": item["message"]} for item in error.errors]
            raise planner.InputError(errors) from None
        return name.strip(), configuration

    @app.get("/api/health")
    def health():
        return jsonify(
            service="kuryentipid",
            apiVersion=1,
            status="ok",
            engineFile="run_ga_study_v2.py",
            engineSha256=engine_hash,
            persistence={"enabled": True, "kind": "sqlite", "schemaVersion": 1},
            gaSettings={
                "populationSize": engine.POP_SIZE,
                "generations": engine.GENERATIONS,
                "tournamentSize": engine.TOURNAMENT,
                "elites": engine.ELITES,
                "mutationProbability": engine.MUT_P,
                "mutationSteps": list(engine.MUT_STEPS),
                "crossover": "uniform",
                "crossoverParentProbability": 0.5,
                "fitnessDecimals": engine.FITNESS_DECIMALS,
            },
        )

    @app.get("/api/households")
    def households():
        limit, offset = pagination()
        return jsonify(store.list_households(limit=limit, offset=offset))

    @app.post("/api/households")
    def save_household():
        name, configuration = household_payload(json_object())
        saved = store.create_household(name, configuration)
        response = jsonify(saved)
        response.status_code = 201
        response.headers["Location"] = f"/api/households/{saved['id']}"
        return response

    @app.get("/api/households/<household_id>")
    def open_household(household_id):
        return jsonify(store.get_household(household_id))

    @app.put("/api/households/<household_id>")
    def update_household(household_id):
        payload = json_object()
        name, configuration = household_payload(payload)
        version = payload.get("expectedVersion")
        if type(version) is not int or not 1 <= version <= 2**63 - 1:
            raise planner.InputError([{"field": "expectedVersion", "message": "Provide the positive integer version that was opened."}])
        return jsonify(store.update_household(household_id, name, configuration, version))

    @app.get("/api/records")
    def records():
        limit, offset = pagination()
        if len(request.args.getlist("household_id")) > 1:
            raise planner.InputError([{"field": "household_id", "message": "Use at most one household filter."}])
        household_id = optional_reference(request.args.get("household_id"), "household_id")
        if household_id is not None:
            store.get_household(household_id)
        return jsonify(store.list_records(limit=limit, offset=offset, saved_household_id=household_id))

    @app.get("/api/records/<record_id>")
    def open_record(record_id):
        # Stored input/result snapshots are returned as recorded; no GA rerun.
        return jsonify(store.get_record(record_id))

    @app.get("/api/records/<record_id>/export")
    def export_record(record_id):
        # Export the server representation directly. Browser JSON.stringify
        # would turn floats such as 12.0 into integers and break reconstruction
        # of the stored Python-canonical result checksum despite equal values.
        saved = store.get_record(record_id)
        response = jsonify({**saved["result"], "record": saved["record"]})
        response.headers["Content-Disposition"] = (
            f"attachment; filename=kuryentipid-{saved['record']['kind']}-{saved['record']['id']}.json"
        )
        return response

    def calculation_references(payload: dict, normalized: dict, *, recalculate: bool):
        household_id = optional_reference(payload.get("savedHouseholdId"), "savedHouseholdId")
        previous_id = optional_reference(payload.get("previousRecordId"), "previousRecordId")
        if household_id is not None:
            store.get_household(household_id)
        if previous_id is None:
            return household_id, None
        if not recalculate:
            raise planner.InputError([{"field": "previousRecordId", "message": "A previous record can only be linked to a recalculation."}])
        old = store.get_record(previous_id)
        result = old["result"]
        if result["status"] != "FEASIBLE":
            raise planner.InputError([{"field": "previousRecordId", "message": "The previous record must contain a feasible allocation."}])
        physical = lambda value: (
            value["fixedEnergy"], value["billingDays"],
            [(a["id"], a["watts"], a["minHours"], a["targetHours"], a["maxHours"]) for a in value["activities"]],
        )
        if physical(normalized) != physical(result["input"]):
            raise planner.InputError([{"field": "previousRecordId", "message": "The previous record must use the same activities, physical assumptions, and billing-cycle length."}])
        if normalized["previousAllocationHours"] != result["plan"]["allocationHours"]:
            raise planner.InputError([{"field": "previousAllocationHours", "message": "These hours do not match the linked previous record."}])
        old_household = old["record"]["savedHouseholdId"]
        if household_id is not None and old_household is not None and household_id != old_household:
            raise planner.InputError([{"field": "savedHouseholdId", "message": "The linked previous record belongs to a different saved household."}])
        return household_id, previous_id

    def calculate_response(*, recalculate: bool):
        payload = json_object()
        normalized = planner.normalize_request(payload, recalculate=recalculate)
        household_id, previous_id = calculation_references(payload, normalized, recalculate=recalculate)
        result = planner.calculate(payload, recalculate=recalculate)
        record = store.record_calculation(
            result, kind="recalculate" if recalculate else "plan",
            saved_household_id=household_id, previous_record_id=previous_id,
        )
        return jsonify({**result, "record": record})

    @app.post("/api/plan")
    def make_plan():
        return calculate_response(recalculate=False)

    @app.post("/api/recalculate")
    def recalculate_plan():
        return calculate_response(recalculate=True)

    navigation = (
        ("overview", "Overview", "/"),
        ("setup", "Household setup", "/v3"),
        ("plan", "Budget plan", "/v3/plan"),
        ("recovery", "Adaptive recovery", "/v3/recovery"),
        ("saved", "Saved work", "/v3/saved"),
        ("research", "Research notes", "/v3/research"),
    )
    templates = {
        "overview": "dashboard.html", "setup": "planner.html",
        "plan": "records.html", "recovery": "planner.html",
        "saved": "records.html", "research": "research.html",
    }

    versioned_assets = {"ui.css", "shell.js", "planner.js", "results.js"}

    def v3_asset(filename: str) -> str:
        revision = hashlib.sha256((WEB_ROOT / "v3" / filename).read_bytes()).hexdigest()[:16]
        return f"/v3/{revision}-{filename}"

    @app.get("/v3/<revision>-<filename>")
    def versioned_v3_asset(revision: str, filename: str):
        if filename not in versioned_assets or not re.fullmatch(r"[a-f0-9]{16}", revision):
            abort(404)
        return send_from_directory(WEB_ROOT / "v3", filename, max_age=0)

    def v3_page(page: str):
        title = next(label for key, label, _ in navigation if key == page)
        html = render_template(
            templates[page], title=title, page=page, navigation=navigation, v3_asset=v3_asset,
            source="https://github.com/Michael-Andre-Novela/KuryenTipid/blob/main/docs/v3",
        )

        return html, 200, {"Cache-Control": "no-cache"}

    for page, _, path in navigation:
        app.add_url_rule(path, endpoint=f"v3_page_{page}", view_func=v3_page,
                         defaults={"page": page}, methods=["GET"])

    @app.get("/v3/planner.js")
    def v3_planner_asset():
        return send_from_directory(WEB_ROOT / "v3", "planner.js", max_age=0)

    @app.get("/v3/results.js")
    def v3_results_asset():
        return send_from_directory(WEB_ROOT / "v3", "results.js", max_age=0)

    @app.get("/api/v3/example")
    def v3_example():
        return send_from_directory(ROOT / "inputs" / "v3", "catalog_household.json", max_age=0)

    @app.post("/api/v3/plan")
    def v3_plan():
        payload = json_object()
        try:
            scenario = parse_scenario(payload)
        except V3InputError as error:
            return error_response("INVALID_INPUT", str(error), 422)
        result = run_v3_search(scenario, seed=0)
        if result.status == "COMPUTATION_FAILURE":
            return error_response("SOLVER_ERROR", "The planner could not verify a result.", 500)
        return jsonify(status=result.status, summary=v3_summary(scenario, result))

    @app.get("/legacy")
    def legacy_index():
        return send_from_directory(WEB_ROOT, "index.html", max_age=0)

    def static_asset(asset: str):
        return send_from_directory(WEB_ROOT, asset, max_age=0)

    # Literal routes preserve correct 405 responses for API endpoints.
    for asset in STATIC_ASSETS:
        app.add_url_rule(
            f"/{asset}", endpoint=f"asset_{asset}", view_func=static_asset,
            defaults={"asset": asset}, methods=["GET"],
        )

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000, help="Local listening port (default: 8000)")
    parser.add_argument("--host", default="127.0.0.1", help="Listening address (default: loopback only)")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    # One request at a time keeps this local research demo's workload bounded.
    create_app().run(host=args.host, port=args.port, debug=False, use_reloader=False, threaded=False)


if __name__ == "__main__":
    main()
