# -*- coding: utf-8 -*-
import os
import re
import shutil
import string
import subprocess
import sys
import webbrowser

SKIP_DIRS = {
    "windows", "program files", "program files (x86)", "programdata",
    "appdata", "$recycle.bin", "system volume information",
    "node_modules", ".git", "__pycache__", "venv", ".venv",
}

def find_harti_observatii():
    scored = []
    seen = set()
    def scan(root_dir, max_depth=6):
        root_dir = os.path.abspath(root_dir)
        if not os.path.isdir(root_dir):
            return
        base_depth = root_dir.rstrip(os.sep).count(os.sep)
        for cur, dirs, files in os.walk(root_dir, topdown=True):
            dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS]
            if cur.rstrip(os.sep).count(os.sep) - base_depth >= max_depth:
                dirs[:] = []
            fset = {f.lower() for f in files}
            score = 0
            if os.path.basename(cur).lower() == "harti-observatii":
                score += 10
            if "radar.html" in fset or "satelit.html" in fset:
                score += 10
            if "portal.html" in fset or "portal.html.original_initial" in fset:
                score += 5
            if "drumuri.py" in fset:
                score += 5
            if score >= 15:
                norm = os.path.normcase(cur)
                if norm not in seen:
                    seen.add(norm)
                    scored.append((score, cur))
    scan(os.path.expanduser("~"), max_depth=6)
    if not scored:
        for letter in string.ascii_uppercase:
            drive = f"{letter}:\\"
            if os.path.exists(drive):
                scan(drive, max_depth=5)
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored[0][1] if scored else None

def patch_drumuri_py(drumuri_path):
    if not os.path.exists(drumuri_path):
        return False, "drumuri.py nu exista in folder."
    with open(drumuri_path, "r", encoding="utf-8") as f:
        src = f.read()
    if "render_all_leaflet_frames" in src:
        return True, "drumuri.py este deja conectat."
    lines = src.splitlines(keepends=True)
    last_import_idx = -1
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith(("def ", "class ")):
            break
        if stripped.startswith(("import ", "from ")):
            last_import_idx = i
    import_stmt = "from render_leaflet_frames import render_all_leaflet_frames\n"
    lines.insert(last_import_idx + 1 if last_import_idx >= 0 else 0, import_stmt)
    pub_idx = next((i for i, l in enumerate(lines) if re.match(r"^\s*def\s+publish_outputs\s*\(", l)), None)
    if pub_idx is None:
        return False, "Nu s-a gasit publish_outputs in drumuri.py."
    manifest_idx = None
    manifest_indent = "    "
    for i in range(pub_idx + 1, len(lines)):
        m = re.match(r"^(\s*)manifest\s*=\s*\{", lines[i])
        if m:
            manifest_idx = i
            manifest_indent = m.group(1)
            break
        if re.match(r"^def\s+", lines[i]):
            break
    if manifest_idx is None:
        return False, "Nu s-a gasit manifest in publish_outputs."
    pub_body = "".join(lines[pub_idx:manifest_idx])
    hook_lines = [
        f"{manifest_indent}bounds_info = render_all_leaflet_frames(\n",
        f"{manifest_indent}    res_3v=res_3v,\n",
        f"{manifest_indent}    road_500m=road_500m,\n",
        f"{manifest_indent}    lat_wide=GL,\n",
        f"{manifest_indent}    lon_wide=GO,\n",
        f"{manifest_indent}    g500_info=_load_g500(),\n",
        f"{manifest_indent}    frames_dir=os.path.join(out_dir, \"frames\"),\n",
        f"{manifest_indent}    replace_fn=put,\n",
        f"{manifest_indent})\n",
        f"{manifest_indent}if bounds_info[\"g500_bounds\"] is not None:\n",
        f"{manifest_indent}    grid_500m_meta[\"bounds\"] = bounds_info[\"g500_bounds\"]\n",
    ]
    if "export_map_points(" not in pub_body:
        hook_lines.append(f"{manifest_indent}export_map_points(H, a_curr, road_500m, out_dir)\n")
    lines[manifest_idx:manifest_idx] = hook_lines
    for i in range(manifest_idx + len(hook_lines), min(len(lines), manifest_idx + len(hook_lines) + 80)):
        if re.match(r'^\s*["\']bounds["\']\s*:', lines[i]):
            indent_b = re.match(r"^(\s*)", lines[i]).group(1)
            lines[i] = f'{indent_b}"bounds": bounds_info["wide_bounds"],\n'
            break
        if lines[i].strip() == "}":
            break
    new_src = "".join(lines)
    try:
        compile(new_src, drumuri_path, "exec")
    except SyntaxError as e:
        return False, f"Eroare sintaxa: {e}"
    with open(drumuri_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(new_src)
    return True, "drumuri.py conectat cu succes."

def main():
    print("============================================================")
    print("  INSTALARE AUTOMATA - PORTAL METEO & NOWCAST GALATI")
    print("============================================================\n")
    src_dir = os.path.dirname(os.path.abspath(__file__))
    target_dir = find_harti_observatii()
    if not target_dir:
        target_dir = input("Lipeste calea folderului harti-observatii: ").strip().strip('"')
    if not target_dir or not os.path.isdir(target_dir):
        print("[!] Folder negasit.")
        return
    print(f"[OK] Folder gasit: {target_dir}")

    # Salveaza backup curat intr-un subfolder
    backup_dir = os.path.join(target_dir, "_backup_vechi")
    os.makedirs(backup_dir, exist_ok=True)
    for old_f in ("portal.html", "portal.html.bak", "portal.html.bak_tiles", "portal.html.original_initial", "drumuri.py"):
        op = os.path.join(target_dir, old_f)
        if os.path.exists(op):
            shutil.copy2(op, os.path.join(backup_dir, old_f))
            if old_f.endswith((".bak", ".bak_tiles", ".original_initial")):
                os.remove(op)

    # Copiaza fisierele gata facute
    for fname in ("portal.html", "nowcast_galati.html", "render_leaflet_frames.py", "github_sync.py"):
        sp = os.path.join(src_dir, fname)
        if os.path.exists(sp):
            shutil.copy2(sp, os.path.join(target_dir, fname))
            print(f"[OK] Instalare {fname}")

    ok, msg = patch_drumuri_py(os.path.join(target_dir, "drumuri.py"))
    print(f"[INFO] {msg}")

    drumuri_py = os.path.join(target_dir, "drumuri.py")
    if os.path.exists(drumuri_py):
        print("\n[1/2] Se ruleaza drumuri.py pentru a genera cadrele PNG si JSON...")
        subprocess.run([sys.executable, drumuri_py], cwd=target_dir)

    print("\n[2/2] Se incearca urcarea automata pe GitHub...")
    sys.path.insert(0, target_dir)
    try:
        from github_sync import push_to_github
        pushed = push_to_github(target_dir)
    except Exception:
        pushed = False

    if pushed:
        print("\n[SUCCES TOTAL] Totul a fost instalat, generat si urcat pe GitHub!")
    else:
        print("\n[GATA LOCAL] Fisierele sunt pregatite in folderul deschis.")
        print("Daca folosesti urcarea manuala pe GitHub, trage acolo: portal.html, nowcast_galati.html si folderul drumuri.")
        try:
            webbrowser.open("https://github.com/ionutbordeianu/harti-observatii/upload/main")
        except Exception:
            pass

    try:
        os.startfile(target_dir)
    except Exception:
        pass

if __name__ == "__main__":
    main()
