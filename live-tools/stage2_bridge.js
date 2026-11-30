// Root JS shell for the TX-55EXW584.
//
// Delivered inside a packaged app and executed via
// mozIJSSubScriptLoader.loadSubScript('app://<appid>/x.js') from the injected chrome
// frame script. It installs a polling bridge on the frame's content window:
//   content sets  window.__rq = "<js>"; window.__rc++ ;
//   chrome evaluates __rq with full Components and writes window.__rs, window.__rr.
// The driver talks to it over the already-approved debugger (getAppActor console),
// i.e. no new TCP port is opened on the TV or on the workstation.
//
// Helpers available to each request: rd, wr, ap, ls, rm, spawn, info0, C, Ci, S.
(function () {
  var G = this;
  var C = Components;
  var Ci = C.interfaces;
  var S = String.fromCharCode(47);
  function mk(cid, iface) { return C.classes[cid].createInstance(Ci[iface]); }
  function rd(p) {
    var f = mk('@mozilla.org/file/local;1', 'nsILocalFile');
    f.initWithPath(p);
    var s = mk('@mozilla.org/network/file-input-stream;1', 'nsIFileInputStream');
    s.init(f, -1, 1, 0);
    var d = '';
    try {
      var N = C.utils.import('resource://gre/modules/NetUtil.jsm').NetUtil;
      d = N.readInputStreamToString(s, 1048576);
    } catch (e) {
      try {
        var si = mk('@mozilla.org/scriptableinputstream;1', 'nsIScriptableInputStream');
        si.init(s);
        d = si.read(4096);
        si.close();
      } catch (e2) {}
    }
    try { s.close(); } catch (e) {}
    return d;
  }
  function openOut(p, mode) {
    var f = mk('@mozilla.org/file/local;1', 'nsILocalFile');
    f.initWithPath(p);
    var o = mk('@mozilla.org/network/file-output-stream;1', 'nsIFileOutputStream');
    o.init(f, mode, 0644, 0);
    return o;
  }
  function wr(p, d) { var o = openOut(p, 0x2A); o.write(d, d.length); o.close(); return true; }
  function ap(p, d) { var o = openOut(p, 0x12); o.write(d, d.length); o.close(); return true; }
  function ls(p) {
    var f = mk('@mozilla.org/file/local;1', 'nsILocalFile');
    f.initWithPath(p);
    var it = f.directoryEntries, a = [];
    while (it.hasMoreElements()) a.push(it.getNext().QueryInterface(Ci.nsIFile).leafName);
    return a.join('\n');
  }
  function rm(p) {
    var f = mk('@mozilla.org/file/local;1', 'nsILocalFile');
    f.initWithPath(p); f.remove(false); return true;
  }
  function spawn(path, args) {
    var f = mk('@mozilla.org/file/local;1', 'nsILocalFile');
    f.initWithPath(path);
    var p = mk('@mozilla.org/process/util;1', 'nsIProcess');
    p.init(f);
    var a = args || [];
    p.run(false, a, a.length);
    return 'spawned ' + path;
  }
  function info0() { return rd(S + 'proc' + S + 'self' + S + 'status').split('\n').slice(0, 7).join('\n'); }

  var out = {};
  try {
    var win = (typeof content !== 'undefined') ? content : G.content;
    var w = win.wrappedJSObject;
    if (!w) throw new Error('no content window');
    var last = w.__rc || 0;
    function poll() {
      try {
        var rc = w.__rc || 0;
        if (rc !== last && typeof w.__rq === 'string') {
          last = rc;
          var r;
          try { r = String(eval(w.__rq)); }
          catch (e) { r = 'ERR ' + e; }
          w.__rs = r;
          w.__rr = rc;
        }
      } catch (e) {}
    }
    var tm = mk('@mozilla.org/timer;1', 'nsITimer');
    tm.initWithCallback({ notify: poll }, 150, Ci.nsITimer.TYPE_REPEATING_SLACK);
    G.__rootBridgeTimer = tm;
    out.ok = true;
  } catch (e) {
    out.err = String(e);
  }
  try { wr(S + 'tmp' + S + 'stage2_ok', JSON.stringify(out)); } catch (e) {}
})();
