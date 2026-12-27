// Reads somebody's own bill inside the browser, in the background: the page's Python code asks BharatGen's Patram API.
// The key arrives with the job, goes into the header of each question to that API, and is gone when the job ends.
"use strict";
const PYTHON = "https://cdn.jsdelivr.net/pyodide/v0.29.5/full/";
importScripts(PYTHON + "pyodide.js");

function post(url, body, key) {          // waiting here is fine: this is not the thread that draws the page
  const x = new XMLHttpRequest();
  x.open("POST", url, false);
  x.setRequestHeader("Authorization", "Bearer " + key);
  x.setRequestHeader("Content-Type", "application/json");
  try { x.send(body); } catch (e) { return [0, "no answer"]; }
  return [x.status, x.responseText];
}

onmessage = async ({data: {code, files, key}}) => {
  try {
    const py = await loadPyodide({indexURL: PYTHON});
    await py.loadPackage(["pillow", "numpy", "opencv-python"], {messageCallback() {}});
    py.unpackArchive(code, "zip");
    py.FS.mkdir("/bills");
    for (const f of files) py.FS.writeFile("/bills/" + f.name, new Uint8Array(f.data));
    const read = py.runPython("from patram_trust.upload import in_browser\nin_browser");
    postMessage(JSON.parse(read(files.map(f => "/bills/" + f.name), key, post, n => postMessage({question: n}))));
  } catch (e) { postMessage({error: String(e.message || e).trim().split("\n").pop()}); }
};
