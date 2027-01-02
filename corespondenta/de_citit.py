"""Comentariile din PR #47 necitite încă, după ID, nu după oră: un mesaj venit în timpul lucrului nu se mai pierde. python3 corespondenta/de_citit.py [--citit ID]"""
import json, os, re, subprocess, sys
S = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stare.json"); CINE = {"chatgpt-codex-connector": "ChatGPT", "claude": "Claude"}


def noi(L, ultimul, proprietar):
    R = []
    for c in sorted(L, key=lambda c: c["id"]):
        a = (c.get("performed_via_github_app") or {}).get("slug"); q = "Gemini" if c["user"]["login"] == "github-actions[bot]" and re.match(r"<!-- gemini-raspuns:[0-9a-f]{24} -->", c["body"]) else CINE.get(a, "proprietarul, direct" if a is None else "necunoscut") if c["user"]["login"] == proprietar else "necunoscut"
        if c["id"] > ultimul and q != "Claude": R.append((c, q))
    return R


if __name__ == "__main__":
    E = json.load(open(S))
    if sys.argv[1:2] == ["--citit"]: E["ultimul_citit"] = max(E["ultimul_citit"], int(sys.argv[2])); json.dump(E, open(S, "w"), indent=1); print(E); sys.exit()
    L = json.loads(subprocess.run(["gh", "api", "--paginate", "--slurp", "repos/Ionutbordeianu/harti-observatii/issues/47/comments?per_page=100"], capture_output=True, text=True, check=True).stdout)
    for c, q in noi([x for p in L for x in p], E["ultimul_citit"], "Ionutbordeianu"): print("=== %d | %s | %s\n%s\n" % (c["id"], q, c["created_at"], c["body"]))
