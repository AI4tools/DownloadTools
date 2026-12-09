// Sketchfab archive-url fetcher.
// Paste this file's body into tools.browse.eval({ tab, expression }) while a
// Sketchfab tab is open and the browser is logged in.
//
// 1. Edit IDS below (batches of 3-5 models).
// 2. Run; it returns [{name, uid, status, url, error}].
// 3. For each url, call tools.browse.navigate({ url, group: "sf-downloads",
//    waitUntil: "commit" }). ERR_ABORTED is expected: that is the download.
// 4. 429 -> wait 60s. 400 -> retry 2048/1024, then archiveType=usdz.
//
// The endpoint is same-origin and needs the session cookies + X-CsrfToken.
(async () => {
  const IDS = [
    // { name: "itkol_factory_yard", uid: "78e9663e53bb4e4b817f195c0682b62b" },
  ];
  const RES = 4096;
  const DELAY_MS = 9000;

  const csrf = (document.cookie.match(/sb_csrftoken=([^;]+)/) || [])[1] || "";
  const out = [];

  for (const item of IDS) {
    const name = item.name;
    const uid = item.uid;
    const endpoint =
      "https://sketchfab.com/i/archives/latest?archiveType=glb&model=" +
      encodeURIComponent(uid) +
      "&textureMaxResolution=" +
      RES;

    let status = 0;
    let body = null;
    try {
      const res = await fetch(endpoint, {
        credentials: "include",
        headers: {
          "X-CsrfToken": csrf,
          "X-Requested-With": "XMLHttpRequest",
          Accept: "application/json",
        },
      });
      status = res.status;
      try { body = await res.json(); } catch (e) { body = null; }
    } catch (e) {
      out.push({ name, uid, status: 0, url: null, error: String(e) });
      continue;
    }

    out.push({
      name,
      uid,
      status,
      url: (body && body.url) || null,
      error: (body && body.detail) || null,
    });

    // Respect the ~10 req/min limit.
    await new Promise((r) => setTimeout(r, status === 429 ? 60000 : DELAY_MS));
  }

  return out;
})()
