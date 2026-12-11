"""Local Flask API and static interface for the preserved KuryenTipid GA.

Run ``python app.py`` and open http://127.0.0.1:8000. The server does not
rewrite experiment archives or persist household data. Public hosting is
outside this development step.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_from_directory
from werkzeug.exceptions import BadRequest, HTTPException

import run_ga_study_v2 as engine
from kuryentipid import planner


ROOT = Path(__file__).resolve().parent
WEB_ROOT = ROOT / "web"
MAX_REQUEST_BYTES = 64 * 1024
STATIC_ASSETS = frozenset({"index.html", "styles.css", "app.js", "api.js", "demo-data.js"})


def create_app(testing: bool = False) -> Flask:
    """Create a same-origin app without enabling Flask's generic static route."""
    app = Flask(__name__, static_folder=None)
    app.config.update(
        TESTING=testing,
        MAX_CONTENT_LENGTH=MAX_REQUEST_BYTES,
        DEBUG=False,
    )
    app.json.sort_keys = False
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

    @app.get("/api/health")
    def health():
        return jsonify(
            service="kuryentipid",
            apiVersion=1,
            status="ok",
            engineFile="run_ga_study_v2.py",
            engineSha256=engine_hash,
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

    def calculate_response(*, recalculate: bool):
        # Reject a declared oversized payload before trying to parse its content.
        if request.content_length is not None and request.content_length > MAX_REQUEST_BYTES:
            abort(413)
        if request.mimetype != "application/json":
            abort(415)
        try:
            payload = request.get_json()
        except (BadRequest, RecursionError):
            return error_response("INVALID_JSON", "The request body must contain valid JSON within parser limits.", 400)
        if not isinstance(payload, dict):
            return error_response(
                "INVALID_INPUT", "The JSON body must be an object.", 422,
                [{"field": "$", "message": "Expected a JSON object."}],
            )
        try:
            result = planner.calculate(payload, recalculate=recalculate)
        except planner.InputError as error:
            return error_response("INVALID_INPUT", "Please correct the highlighted inputs.", 422, error.errors)
        except planner.SolverError:
            app.logger.error("GA calculation failed its result validation.")
            return error_response(
                "SOLVER_ERROR", "A valid result could not be produced. No plan was accepted.", 500,
            )
        except Exception as error:
            # Log only the error class; household financial inputs stay out of logs.
            app.logger.error("Unexpected calculation failure (%s).", type(error).__name__)
            return error_response("INTERNAL_ERROR", "The calculation could not be completed.", 500)
        return jsonify(result)

    @app.post("/api/plan")
    def make_plan():
        return calculate_response(recalculate=False)

    @app.post("/api/recalculate")
    def recalculate_plan():
        return calculate_response(recalculate=True)

    @app.get("/")
    def index():
        return send_from_directory(WEB_ROOT, "index.html", max_age=0)

    def static_asset(asset: str):
        return send_from_directory(WEB_ROOT, asset, max_age=0)

    # Literal routes preserve correct 405 responses for API endpoints; a broad
    # GET catch-all would otherwise turn GET /api/plan into a misleading 404.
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
