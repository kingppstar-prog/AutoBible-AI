/* Verifies the actual AutoBibleAPI request path calls the PyWebView bridge. */
"use strict";
const calls = [];
global.window = {
  location: { protocol: "file:", href: "file:///AutoBible/frontend/index.html" },
  fetch: global.fetch,
  pywebview: { api: { request: async (path, method, body) => {
    calls.push({path, method, body});
    if (path === "/api/health") return {success:true, app:"AutoBible AI", version:"test"};
    return {success:true, echoed:body};
  }}},
  addEventListener() {}, removeEventListener() {}
};
require("../../frontend/js/api.js");
(async () => {
  const health = await window.AutoBibleAPI.health();
  if (!health.success || health.app !== "AutoBible AI") throw new Error("GET health bridge test failed");
  const data = {probe:"explicit-frontend-to-native"};
  const posted = await window.AutoBibleAPI.post("/api/probe", data);
  if (!posted.success || posted.echoed.probe !== data.probe) throw new Error("POST bridge test failed");
  if (calls.length !== 2 || calls[0].path !== "/api/health" || calls[1].method !== "POST") throw new Error("Unexpected bridge call sequence");
  console.log("PASS: AutoBibleAPI explicitly called the PyWebView bridge for GET and POST.");
})().catch(e => { console.error(e); process.exitCode = 1; });
