// The viewer without a server (ADR 0022): a static site carries every answer in one
// snapshot.json, keyed the way server/snapshot.py keys them - the endpoint and its
// parameters sorted by name, unencoded, so Python and the browser agree.

/** @param {string} path */
export function snapshotKey(path) {
  const [endpoint, query = ""] = path.replace(/^\/api\//, "").split("?");
  const params = [...new URLSearchParams(query)].sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
  return params.length ? `${endpoint}?${params.map(([k, v]) => `${k}=${v}`).join("&")}` : endpoint;
}

/**
 * @param {Record<string, unknown>} answers
 * @param {string} path
 */
export function answerFrom(answers, path) {
  const key = snapshotKey(path);
  if (!Object.hasOwn(answers, key)) throw new Error(`${key} is not part of this demo`);
  return answers[key];
}

// A link names a place this demo may not have, such as a view of the project the demo
// showed before; it opens the demo's top rather than an error.
/**
 * @template {{ root: string, package: string | null }} Place
 * @param {Place} place
 * @param {Record<string, unknown>} answers
 * @param {string} project
 * @returns {Place}
 */
export function bakedPlace(place, answers, project) {
  const query = new URLSearchParams({ root: place.root, ...(place.package && { package: place.package }) });
  return Object.hasOwn(answers, snapshotKey(`/api/view?${query}`)) ? place : { ...place, root: project, package: null };
}
