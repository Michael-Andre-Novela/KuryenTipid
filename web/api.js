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
    async function request(path, payload, {signal, timeout = timeoutMs, method = payload === undefined ? 'GET' : 'POST', preserveText = false} = {}) {
      const controller = new AbortController();
      let timedOut = false;
      const abort = () => controller.abort();
      if (signal?.aborted) abort();
      signal?.addEventListener('abort', abort, {once: true});
      const timer = setTimeout(() => { timedOut = true; controller.abort(); }, timeout);
      try {
        const response = await fetchImpl(path, {
          method,
          headers: method === 'GET' ? {Accept: 'application/json'} : {Accept: 'application/json', 'Content-Type': 'application/json'},
          body: payload === undefined ? undefined : JSON.stringify(payload),
          signal: controller.signal,
          cache: 'no-store',
          credentials: 'same-origin'
        });
        let body, originalText;
        try {
          if (preserveText) {
            originalText = await response.text();
            body = JSON.parse(originalText);
          } else body = await response.json();
        } catch (error) {
          if (controller.signal.aborted) throw error;
          throw new ApiError('The Python API did not return a valid response. Open the app through python app.py.', 'INVALID_RESPONSE', [], response.status);
        }
        if (!response.ok) {
          const error = body?.error;
          throw new ApiError(error?.message || 'The request could not be completed.', error?.code || 'HTTP_ERROR', Array.isArray(error?.fields) ? error.fields : [], response.status);
        }
        if (!body || typeof body !== 'object' || Array.isArray(body)) throw new ApiError('The server returned an unexpected response.', 'INVALID_RESPONSE');
        return preserveText ? {body, originalText} : body;
      } catch (error) {
        if (error instanceof ApiError) throw error;
        if (timedOut) throw new ApiError('The request timed out. Your inputs are still here; check the Python app and try again.', 'TIMEOUT');
        if (signal?.aborted) throw new ApiError('This request was cancelled because a newer action replaced it.', 'CANCELLED');
        throw new ApiError('Could not reach the Python app. Keep python app.py running and try again.', 'NETWORK_ERROR');
      } finally {
        clearTimeout(timer);
        signal?.removeEventListener('abort', abort);
      }
    }

    const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
    const text = value => typeof value === 'string' && value.length > 0;
    const nullableText = value => value === null || text(value);
    const positiveInteger = value => Number.isInteger(value) && value > 0;

    function calculatedResult(result) {
      if (!object(result) || !['FEASIBLE', 'ESSENTIAL_SHORTFALL'].includes(result.status) || !object(result.input) || !object(result.profile) || !object(result.plan) || !object(result.provenance) || !Array.isArray(result.profile.activities)) {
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

    async function calculate(path, payload, options) {
      return calculatedResult(await request(path, payload, {...options, method: 'POST'}));
    }

    function invalidSavedResponse() {
      throw new ApiError('The saved-work response is incomplete. No saved work has been opened.', 'INVALID_RESPONSE');
    }

    function householdSummary(item) {
      return object(item) && text(item.id) && text(item.name) && positiveInteger(item.version)
        && text(item.createdAt) && text(item.updatedAt) && Number.isFinite(item.budget)
        && Number.isFinite(item.rate) && positiveInteger(item.activityCount);
    }

    function household(item) {
      const config = item?.configuration;
      if (!object(item) || !text(item.id) || !text(item.name) || !positiveInteger(item.version)
          || !text(item.createdAt) || !text(item.updatedAt) || !object(config)
          || !['budget', 'incurred', 'rate', 'fixedEnergy'].every(key => Number.isFinite(config[key]))
          || !positiveInteger(config.days) || !positiveInteger(config.billingDays)
          || !Number.isInteger(config.seed) || !text(config.householdId) || !text(config.householdName)
          || !Array.isArray(config.activities) || config.activities.length === 0
          || !config.activities.every(activity => object(activity) && text(activity.id) && text(activity.name)
            && ['watts', 'minHours', 'targetHours', 'maxHours'].every(key => Number.isFinite(activity[key])))) {
        invalidSavedResponse();
      }
      return item;
    }

    function recordMetadata(item) {
      return object(item) && text(item.id) && ['plan', 'recalculate'].includes(item.kind)
        && text(item.createdAt) && nullableText(item.savedHouseholdId) && nullableText(item.householdName)
        && (item.householdVersion === null || positiveInteger(item.householdVersion))
        && nullableText(item.previousRecordId) && typeof item.resultSha256 === 'string'
        && /^[a-f0-9]{64}$/.test(item.resultSha256);
    }

    function recordSummary(item) {
      return recordMetadata(item) && ['FEASIBLE', 'ESSENTIAL_SHORTFALL'].includes(item.status)
        && ['budget', 'shortfall', 'incurred', 'rate'].every(key => Number.isFinite(item[key]))
        && positiveInteger(item.days) && Number.isInteger(item.seed) && positiveInteger(item.activityCount)
        && (item.status === 'FEASIBLE' ? Number.isFinite(item.cost) && Number.isFinite(item.hafi) : item.cost === null && item.hafi === null);
    }

    function collection(body, validItem) {
      if (!Array.isArray(body.items) || !Number.isInteger(body.total) || body.total < 0
          || !positiveInteger(body.limit) || body.limit > 100 || !Number.isInteger(body.offset) || body.offset < 0
          || body.items.length > body.limit || body.items.length > body.total || !body.items.every(validItem)) {
        invalidSavedResponse();
      }
      return body;
    }

    function resourcePath(collectionPath, id) {
      if (!text(id)) throw new ApiError('Choose a saved item before opening it.', 'INVALID_INPUT');
      return `${collectionPath}/${encodeURIComponent(id)}`;
    }

    function collectionPath(path, {limit = 50, offset = 0, householdId} = {}) {
      const query = new URLSearchParams({limit: String(limit), offset: String(offset)});
      if (householdId !== undefined && householdId !== null && householdId !== '') query.set('household_id', String(householdId));
      return `${path}?${query}`;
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
      recalculate: (payload, options) => calculate('/api/recalculate', payload, options),
      async listHouseholds(pagination = {}, options = {}) {
        return collection(await request(collectionPath('/api/households', pagination), undefined, {...options, method: 'GET'}), householdSummary);
      },
      async getHousehold(id, options) {
        return household(await request(resourcePath('/api/households', id), undefined, {...options, method: 'GET'}));
      },
      async saveHousehold(payload, options) {
        return household(await request('/api/households', payload, {...options, method: 'POST'}));
      },
      async updateHousehold(id, payload, options) {
        return household(await request(resourcePath('/api/households', id), payload, {...options, method: 'PUT'}));
      },
      async listRecords(pagination = {}, options = {}) {
        return collection(await request(collectionPath('/api/records', pagination), undefined, {...options, method: 'GET'}), recordSummary);
      },
      async getRecord(id, options) {
        const body = await request(resourcePath('/api/records', id), undefined, {...options, method: 'GET'});
        if (!recordMetadata(body.record)) invalidSavedResponse();
        calculatedResult(body.result);
        return body;
      },
      async exportRecord(id, options) {
        const {body, originalText} = await request(`${resourcePath('/api/records', id)}/export`, undefined, {...options, method: 'GET', preserveText: true});
        if (!recordMetadata(body.record)) invalidSavedResponse();
        calculatedResult(body);
        // Keep the server's number spelling and Unicode encoding for checksum audits.
        return originalText;
      }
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
