/**
 * Manifest-driven frontend screen loader and zero-regex hash route matcher.
 */

const PERM_RANK = {
  none: 0,
  view: 1,
  edit: 2,
  yes: 3,
};

export function isPositiveIntString(val) {
  if (typeof val !== "string" || val.length === 0) return false;
  for (let i = 0; i < val.length; i += 1) {
    const code = val.charCodeAt(i);
    if (code < 48 || code > 57) return false;
  }
  const num = Number(val);
  return Number.isInteger(num) && num > 0 && String(num) === val;
}

function normalizeHashSegments(hashOrRoute) {
  let raw = String(hashOrRoute || "").trim();
  if (raw.startsWith("#")) raw = raw.slice(1);
  if (raw.startsWith("/")) raw = raw.slice(1);
  if (!raw) return [];
  return raw.split("/").filter((s) => s.length > 0);
}

export function matchRoutePattern(pattern, hash) {
  if (!pattern) return null;
  const patSegs = normalizeHashSegments(pattern);
  const hashSegs = normalizeHashSegments(hash);
  if (patSegs.length === 0 || patSegs.length !== hashSegs.length) return null;

  const params = {};
  for (let i = 0; i < patSegs.length; i += 1) {
    const p = patSegs[i];
    const h = hashSegs[i];
    if (p.startsWith(":")) {
      const key = p.slice(1);
      if (!h) return null;
      if (key === "id" && !isPositiveIntString(h)) return null;
      params[key] = h;
    } else if (p !== h) {
      return null;
    }
  }
  return { params };
}

export function canAccessScreen(me, meta) {
  if (!meta?.permission) return true;
  const actual = me?.permissions?.[meta.permission] || "none";
  return (PERM_RANK[actual] || 0) >= PERM_RANK.view;
}

export function buildScreenRegistry(loadedScreens, placeholderRenderer) {
  const groupRenderers = {};
  const groupRoutes = {};
  const routeEntries = [];

  for (const item of loadedScreens || []) {
    const meta = item?.meta;
    const renderFn = item?.render;
    if (!meta || typeof renderFn !== "function") continue;

    const group = meta.sidebarGroup;
    if (meta.isDefaultForGroup || !groupRenderers[group]) {
      groupRenderers[group] = (container, ctx, params = {}) => renderFn(container, ctx, params);
      if (meta.route && !meta.route.includes(":")) {
        groupRoutes[group] = meta.route;
      }
    }
    if (meta.route) {
      routeEntries.push({
        meta,
        render: renderFn,
        hasParams: String(meta.route).includes(":"),
      });
    }
  }

  // Static routes first, parameterized routes afterwards
  routeEntries.sort((a, b) => Number(a.hasParams) - Number(b.hasParams));

  return {
    groupRenderers,
    groupRoutes,
    routeEntries,
    getGroupRenderer(groupName) {
      return groupRenderers[groupName] || ((container) => placeholderRenderer(container, groupName));
    },
  };
}

export function matchScreenRoute(routeEntries, hash) {
  for (const entry of routeEntries || []) {
    const matched = matchRoutePattern(entry.meta.route, hash);
    if (matched) {
      return {
        meta: entry.meta,
        render: entry.render,
        params: matched.params,
      };
    }
  }
  return null;
}

export async function loadScreensFromManifest(manifestEntries, importer) {
  const results = await Promise.all(
    (manifestEntries || []).map(async (entry) => {
      const mod = await importer(entry.modulePath);
      const meta = mod?.screenMeta || entry;
      const render = typeof mod?.render === "function" ? mod.render : null;
      return { meta, render, modulePath: entry.modulePath };
    })
  );
  return results.filter((x) => x.meta && typeof x.render === "function");
}
