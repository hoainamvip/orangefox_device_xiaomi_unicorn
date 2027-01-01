import glob, os, re, struct, xml.etree.ElementTree as ET

base = os.path.expanduser("~/fox_12.1")
roots = [os.path.join(base, d) for d in ("bootable/recovery", "vendor") if os.path.isdir(os.path.join(base, d))]
ttfs = {os.path.basename(fp): fp for r in roots for fp in glob.glob(os.path.join(r, "**/*.ttf"), recursive=True)}

def has_vi(p):
    need = [ord(c) for c in "ựờọạữăươđỰỜỌẠỮĂƯƠĐ"]
    b = open(p, "rb").read()
    if len(b) < 12 or b[:4] not in (b"\x00\x01\x00\x00", b"OTTO", b"true"): return False
    nt = struct.unpack_from(">H", b, 4)[0]
    co = next((struct.unpack_from(">I", b, 20+i*16)[0] for i in range(nt) if b[12+i*16:16+i*16] == b"cmap"), None)
    if co is None: return False
    got = set()
    for i in range(struct.unpack_from(">H", b, co+2)[0]):
        so = co + struct.unpack_from(">I", b, co+8+i*8)[0]
        fmt = struct.unpack_from(">H", b, so)[0]
        if fmt == 4:
            sx2 = struct.unpack_from(">H", b, so+6)[0]
            for j in range(sx2//2):
                ec = struct.unpack_from(">H", b, so+14+j*2)[0]
                sc = struct.unpack_from(">H", b, so+16+sx2+j*2)[0]
                if ec != 0xFFFF: got.update(c for c in need if sc <= c <= ec)
        elif fmt == 12:
            for g in range(struct.unpack_from(">I", b, so+12)[0]):
                sc, ec, _ = struct.unpack_from(">III", b, so+16+g*12)
                got.update(c for c in need if sc <= c <= ec)
    return len(got) == len(need)

def pick(cands):
    for n in cands + sorted(ttfs):
        if n in ttfs and has_vi(ttfs[n]): return n
    raise RuntimeError("No VI font")

med = pick(["InterDisplay-Medium.ttf", "Roboto-Medium.ttf"])
reg = pick(["InterDisplay-Regular.ttf", "Roboto-Regular.ttf"])
fmap = {k: med for k in ("status","bigfont","body2","title","button","menu","input_fail","splash","font_l","font_m","font_s","font_b","keylabel-bold","Secondary","Secondary-title","caption","info","orangefont")}
fmap.update({k: reg for k in ("body1","subhead","mainbutton","keylabel","keylabel-num","keylabel-small","keylabel-longpress","clock")})
for r in roots:
    for fp in glob.glob(os.path.join(r, "**/*.xml"), recursive=True):
        txt = open(fp, encoding="utf-8", errors="ignore").read()
        for t in re.findall(r"<resource\s+[^>]+>", txt):
            a = dict(re.findall(r'(\w+)="([^"]*)"', t))
            if a.get("type") == "font" and "name" in a and a["name"] not in fmap:
                fmap[a["name"]] = med if any(x in a.get("filename","") for x in ("Medium","Bold","Slab")) else reg

ov = "\n".join(f'\t\t<resource name="{k}" type="fontoverride" filename="{v}" scale="100"/>' for k, v in sorted(fmap.items()))
vis = sorted({fp for r in roots for pat in ("**/languages/vi.xml","**/languages/vi_*.xml","**/languages/vi-*.xml") for fp in glob.glob(os.path.join(r, pat), recursive=True)})
assert vis, "No vi*.xml"
for vp in vis:
    s = open(vp, encoding="utf-8").read()
    n_str = s.count("<string ")
    s = re.sub(r"<display>.*?</display>", "<display>Tiếng Việt</display>", s, count=1)
    s = re.sub(r'\s*<resource\b[^>]*type="fontoverride"[^>]*/>', "", s)
    assert "<resources>" in s, f"No <resources> in {vp}"
    s = s.replace("<resources>", "<resources>\n" + ov, 1)
    ET.fromstring(s)
    assert s.count("<string ") == n_str and n_str > 100, f"Strings lost: {n_str}"
    open(vp, "w", encoding="utf-8").write(s)
    print(f"OK {vp}: strings={n_str}, overrides={len(fmap)}, med={med}, reg={reg}")

for r in roots:
    for fp in glob.glob(os.path.join(r, "**/*.xml"), recursive=True):
        if fp.endswith("dialogs.xml"): continue
        txt = open(fp, encoding="utf-8", errors="ignore").read()
        if "dialog_enable_hw_mode" in txt:
            txt2 = re.sub(r'<action\s+function="overlay"\s*>dialog_enable_hw_mode</action>', '<action function="set">of_hw_control_mode=0</action>', txt)
            if txt2 != txt:
                ET.fromstring(txt2)
                open(fp, "w", encoding="utf-8").write(txt2)
                print("Disabled hw_mode popup:", fp)

for fp in glob.glob(os.path.join(base, "bootable/recovery/**/*.cpp"), recursive=True):
    txt = open(fp, encoding="utf-8", errors="ignore").read()
    if "dialog_enable_hw_mode" in txt or "of_hw_control_mode" in txt:
        txt2 = txt.replace('"dialog_enable_hw_mode"', '"__disabled_hw_mode__"')
        txt2 = re.sub(r'(SetValue\s*\(\s*"of_hw_control_mode"\s*,\s*)1(\s*\))', r'\g<1>0\2', txt2)
        txt2 = re.sub(r'(SetValue\s*\(\s*"of_hw_control_mode"\s*,\s*)"1"(\s*\))', r'\g<1>"0"\2', txt2)
        if txt2 != txt:
            open(fp, "w", encoding="utf-8").write(txt2)
            print("Patched C++ hw_mode:", fp)

patched_vib = False
for fp in glob.glob(os.path.join(base, "bootable/recovery/**/*.cpp"), recursive=True):
    txt = open(fp, encoding="utf-8", errors="ignore").read()
    m = re.search(r'void\s+DataManager::Vibrate\s*\([^)]*?(\w+)\s*\)\s*\{', txt)
    if not m: continue
    i, d = m.end() - 1, 0
    while i < len(txt):
        d += (txt[i] == "{") - (txt[i] == "}")
        i += 1
        if d == 0: break
    v = m.group(1)
    body = (
        '{\n\tint ms = 0; GetValue(' + v + ', ms);\n'
        '\tif (ms > 0) {\n'
        '\t\tFILE *f = fopen("/sys/bus/i2c/drivers/aw8697_haptic/18-005a/duration", "w");\n'
        '\t\tif (!f) f = fopen("/sys/bus/i2c/drivers/aw8697_haptic/6-005a/duration", "w");\n'
        '\t\tif (f) { fprintf(f, "%d\\n", ms); fclose(f); }\n'
        '\t\tf = fopen("/sys/bus/i2c/drivers/aw8697_haptic/18-005a/activate", "w");\n'
        '\t\tif (!f) f = fopen("/sys/bus/i2c/drivers/aw8697_haptic/6-005a/activate", "w");\n'
        '\t\tif (f) { fputs("1\\n", f); fclose(f); }\n'
        '\t}\n}'
    )
    txt2 = txt[:m.end()-1] + body + txt[i:]
    if "<stdio.h>" not in txt2 and "<cstdio>" not in txt2:
        txt2 = "#include <stdio.h>\n" + txt2
    open(fp, "w", encoding="utf-8").write(txt2)
    print("Patched DataManager::Vibrate:", fp)
    patched_vib = True
assert patched_vib, "Khong tim thay DataManager::Vibrate"
