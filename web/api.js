/* Same-origin transport for the local Python app; contains no optimization. */
(function (root, factory) {
  const exported = factory();
  if (typeof module === 'object' && module.exports) module.exports = exported;
  else root.KuryenTipidApi = exported;
})(typeof globalThis === 'object' ? globalThis : this, function () {
  'use strict';

  class ApiError extends Error {
    constructor(message, code, fields = [], status = 0) {
      super(message);
      this.name = 'ApiError';
      this.code = code;
      this.fields = fields;
      this.status = status;
    }
  }

  function createClient({fetchImpl = globalThis.fetch.bind(globalThis), timeoutMs = 20000} = {}) {
    async function request(path, payload, {signal, timeout = timeoutMs} = {}) {
      const controller = new AbortController();
      let timedOut = false;
      const abort = () => controller.abort();
      if (signal?.aborted) abort();
      signal?.addEventListener('abort', abort, {once: true});
      const timer = setTimeout(() => { timedOut = true; controller.abort(); }, timeout);
      try {
        const response = await fetchImpl(path, {
          method: payload === undefined ? 'GET' : 'POST',
          headers: payload === undefined ? {Accept: 'application/json'} : {Accept: 'application/json', 'Content-Type': 'application/json'},
          body: payload === undefined ? undefined : JSON.stringify(payload),
          signal: controller.signal,
          cache: 'no-store',
          credentials: 'same-origin'
        });
        let body;
        try { body = await response.json(); }
        catch (_) { throw new ApiError('The Python API did not return a valid response. Open the app through python app.py.', 'INVALID_RESPONSE', [], response.status); }
        if (!response.ok) {
          const error = body?.error;
          throw new ApiError(error?.message || 'The calculation could not be completed.', error?.code || 'HTTP_ERROR', Array.isArray(error?.fields) ? error.fields : [], response.status);
        }
        if (!body || typeof body !== 'object' || Array.isArray(body)) throw new ApiError('The server returned an unexpected response.', 'INVALID_RESPONSE');
        return body;
      } catch (error) {
        if (error instanceof ApiError) throw error;
        if (timedOut) throw new ApiError('The calculation timed out. Your inputs are still here; check the Python app and try again.', 'TIMEOUT');
        if (signal?.aborted) throw new ApiError('This request was cancelled because the inputs changed.', 'CANCELLED');
        throw new ApiError('Could not reach the Python app. Keep python app.py running and try again.', 'NETWORK_ERROR');
      } finally {
        clearTimeout(timer);
        signal?.removeEventListener('abort', abort);
      }
    }

    async function calculate(path, payload, options) {
      const result = await request(path, payload, options);
      if (!['FEASIBLE', 'ESSENTIAL_SHORTFALL'].includes(result.status) || !result.input || !result.profile || !result.plan || !result.provenance || !Array.isArray(result.profile.activities)) {
        throw new ApiError('The server result is incomplete. No plan has been displayed.', 'INVALID_RESPONSE');
      }
      if (result.status === 'FEASIBLE' && (!Array.isArray(result.plan.allocationHours) || ![result.plan.hafi, result.plan.energy, result.plan.cost].every(Number.isFinite))) {
        throw new ApiError('The calculated plan is incomplete. No plan has been displayed.', 'INVALID_RESPONSE');
      }
      if (result.status === 'ESSENTIAL_SHORTFALL' && (result.plan.allocationHours !== null || !Number.isFinite(result.plan.shortfall))) {
        throw new ApiError('The shortfall response is incomplete. No plan has been displayed.', 'INVALID_RESPONSE');
      }
      return result;
    }

    return {
      async health(options = {}) {
        const body = await request('/api/health', undefined, {...options, timeout: 4000});
        if (body.service !== 'kuryentipid' || body.apiVersion !== 1 || typeof body.engineSha256 !== 'string') {
          throw new ApiError('This server is not the KuryenTipid Python API.', 'INVALID_RESPONSE');
        }
        return body;
      },
      plan: (payload, options) => calculate('/api/plan', payload, options),
      recalculate: (payload, options) => calculate('/api/recalculate', payload, options)
    };
  }

  // A completed older request must not overwrite a newer draft or profile.
  function createRequestGate() {
    let version = 0;
    let controller = null;
    function invalidate() { version += 1; controller?.abort(); controller = null; }
    return {
      invalidate,
      begin() {
        invalidate();
        controller = new AbortController();
        const requestVersion = version;
        return {signal: controller.signal, isCurrent: () => requestVersion === version};
      }
    };
  }

  return {ApiError, createClient, createRequestGate};
});
