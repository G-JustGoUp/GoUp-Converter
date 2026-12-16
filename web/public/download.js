// Picks the download for this computer from the latest GitHub release; the other systems stay listed below.
(function () {
  var ua = navigator.userAgent, plat = (navigator.userAgentData && navigator.userAgentData.platform) || navigator.platform || "";
  var mobile = /iPhone|iPad|Android/i.test(ua) || (/Mac/.test(plat) && navigator.maxTouchPoints > 1);
  var os = mobile ? null : /Win/i.test(plat) ? "windows" : /Mac/i.test(plat) ? "mac" : null;
  if (os === "mac") {
    // Apple silicon or Intel: the graphics chip's name tells, where the browser shares it; Apple silicon by default.
    os = "mac-arm64";
    try {
      var gl = document.createElement("canvas").getContext("webgl"), ext = gl && gl.getExtension("WEBGL_debug_renderer_info");
      if (ext && /Intel/i.test(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL))) os = "mac-intel";
    } catch (e) {}
  }
  var LATEST = "https://github.com/G-JustGoUp/GoUp-Converter/releases/latest/download/";
  var names = { "mac-arm64": "Mac with Apple silicon", "mac-intel": "Mac with Intel", "windows": "Windows" };
  var main = document.getElementById("dl-main"), links = document.querySelectorAll("#dl-others a[data-asset]");
  function show(urls, version) {
    links.forEach(function (a) { if (urls[a.dataset.asset]) a.href = urls[a.dataset.asset]; });
    if (os && urls[os]) {
      main.href = urls[os];
      main.textContent = "Download for " + names[os];
    } else {
      main.textContent = "Download for Mac or Windows";
      main.href = "#dl-others";
    }
    if (version) document.getElementById("dl-version").textContent = "Version " + version.replace(/^v/, "");
  }
  fetch("https://api.github.com/repos/G-JustGoUp/GoUp-Converter/releases/latest")
    .then(function (r) { return r.ok ? r.json() : Promise.reject(); })
    .then(function (rel) {
      var urls = {};
      (rel.assets || []).forEach(function (a) {
        Object.keys(names).forEach(function (k) { if (a.name.endsWith("-" + k + ".zip")) urls[k] = a.browser_download_url; });
      });
      show(urls, rel.tag_name);
    })
    .catch(function () {                       // GitHub's API unreachable: the fixed latest-release links
      var urls = {};
      Object.keys(names).forEach(function (k) { urls[k] = LATEST + "JustDashboards-" + k + ".zip"; });
      show(urls);
    });
})();
