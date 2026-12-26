# -*- coding: utf-8 -*-
"""RC8 诊断：跟踪 UV4 创建配置属性表时写入 OK/Cancel/Help 等标题的调用来源。"""
import frida, sys, time
pid = int(sys.argv[1]) if len(sys.argv) > 1 else 25188
seconds = int(sys.argv[2]) if len(sys.argv) > 2 else 35
JS = r'''
const user32 = Process.getModuleByName("user32.dll");
const targets = new Set(["OK", "&OK", "Cancel", "&Cancel", "Help", "&Help", "Apply", "&Apply", "More...", "Opaque", "Default"]);
function dbg(api, hwnd, text) {
    if (!text || !targets.has(text)) return;
    const bt = Thread.backtrace(this.context, Backtester.Style.FULL);
    const fmt = bt.map(a => { try { const s = DebugSymbol.fromAddress(a); return s.moduleName + "!" + s.name + "+" + s.offset.toString(16); } catch(e) { return a.toString(); } });
    send({api: api, hwnd: hwnd.toString(), text: text, stack: fmt});
    console.log("HIT " + api + " " + text + " " + fmt.slice(0, 14).join(" <- "));
}
const sw = user32.getExportByName("SetWindowTextW");
Interceptor.attach(sw, { onEnter(args) { try { const h = args[0].toInt32() >>> 0; const s = args[1].isNull() ? null : args[1].readUtf16String(); dbg("SetWindowTextW", h, s); } catch(e) { console.log("errW " + e); } } });
const sa = user32.getExportByName("SetWindowTextA");
Interceptor.attach(sa, { onEnter(args) { try { const h = args[0].toInt32() >>> 0; const s = args[1].isNull() ? null : args[1].readAnsiString(); dbg("SetWindowTextA", h, s); } catch(e) { console.log("errA " + e); } } });
for (const [name, wide] of [["SendMessageW", true], ["SendMessageA", false]]) {
  Interceptor.attach(user32.getExportByName(name), { onEnter(args) { try { const msg = args[1].toInt32(); if (msg !== 0xC) return; const h = args[0].toInt32() >>> 0; const s = args[2].isNull() ? null : (wide ? args[2].readUtf16String() : args[2].readAnsiString()); dbg(name + ":WM_SETTEXT", h, s); } catch(e) {} } });
}
for (const [name, wide] of [["CreateWindowExW", true], ["CreateWindowExA", false]]) {
  Interceptor.attach(user32.getExportByName(name), { onEnter(args) { try {
    const h = args[0].toInt32() >>> 0; const s = args[2].isNull() ? null : (wide ? args[2].readUtf16String() : args[2].readAnsiString());
    let cl = ""; try { cl = args[1].isNull() ? "" : (wide ? args[1].readUtf16String() : args[1].readAnsiString()); } catch(e) { cl = "<atom>"; }
    if (s && targets.has(s)) dbg(name + ":" + cl, h, s);
  } catch(e) {} } });
}
for (const [name, wide] of [["SetDlgItemTextW", true], ["SetDlgItemTextA", false]]) {
  Interceptor.attach(user32.getExportByName(name), { onEnter(args) { try {
    const h = args[0].toInt32() >>> 0; const s = args[2].isNull() ? null : (wide ? args[2].readUtf16String() : args[2].readAnsiString()); dbg(name, h, s);
  } catch(e) {} } });
}
send({ready: true});
'''
try:
    session = frida.attach(pid)
except Exception as e:
    print("ATTACH_ERROR", repr(e)); sys.exit(1)
script = session.create_script(JS)
def on_message(msg, data):
    if msg.get("type") == "send":
        p = msg["payload"]
        if p.get("ready"):
            print("HOOKS_READY", flush=True)
        else:
            print("TRACE", p["api"], p["text"], p["hwnd"], " | ".join(p["stack"][:12]), flush=True)
    elif msg.get("type") == "error":
        print("SCRIPT_ERROR", msg, flush=True)
script.on("message", on_message)
script.load()
end = time.time() + seconds
try:
    while time.time() < end:
        time.sleep(0.2)
except KeyboardInterrupt:
    pass
try:
    session.detach()
except Exception:
    pass
print("TRACE_DONE", flush=True)
