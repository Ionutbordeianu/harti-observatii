"""Verifică exclusiv programarea GitHub Actions pentru actualizare.yml."""
import json
import os
import urllib.request
from urllib.error import HTTPError

def api(path, patch=None):
    key = os.environ.get("CRONJOB_KEY", "").strip()
    if not key:
        raise SystemExit("CRONJOB_KEY lipsește")
    req = urllib.request.Request("https://api.cron-job.org/jobs"+path,
        headers={"Authorization":"Bearer "+key, "Content-Type":"application/json"},
        data=json.dumps({"job":patch}).encode() if patch else None,
        method="PATCH" if patch else "GET")
    with urllib.request.urlopen(req,timeout=12) as res:
        return json.loads(res.read() or b"{}")

def main():
    url = "https://api.github.com/repos/"+os.environ["GITHUB_REPOSITORY"]+"/actions/workflows/actualizare.yml/dispatches"
    matches = [j for j in api("")["jobs"] if j["url"].lower()==url.lower()]
    if len(matches)!=1:
        raise SystemExit(f"Programări cu adresa exactă: {len(matches)}. Nicio schimbare.")
    j = matches[0]
    path = "/"+str(int(j["jobId"]))
    hist = sorted(api(path+"/history")["history"],key=lambda h:h["date"],reverse=True)
    print("Activ, ultima și următoarea execuție",j["enabled"],j.get("lastExecution"),j.get("nextExecution"))
    print("Minute",j["schedule"]["minutes"])
    print("Istoric UTC (epoch, stare, HTTP)",[(h["date"],h["status"],h.get("httpStatus")) for h in hist[:8]])
    if not hist or hist[0].get("httpStatus") in (401,403,404,422):
        raise SystemExit("Verifică autorizarea sau cererea de pornire GitHub.")
    schedule = dict(j["schedule"],minutes=list(range(0,60,5)),hours=[-1],mdays=[-1],wdays=[-1],months=[-1],expiresAt=0)
    if not j["enabled"] or j["schedule"]!=schedule:
        api(path,{"enabled":True,"schedule":schedule})
        print("Programare reactivată la cinci minute")
    else:
        print("Programare deja activă la cinci minute")

if __name__ == "__main__":
    try:
        main()
    except HTTPError as e:
        raise SystemExit(f"API cron-job.org HTTP {e.code}")
