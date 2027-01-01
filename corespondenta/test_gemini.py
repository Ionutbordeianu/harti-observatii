import os, sys; sys.path.insert(0, os.path.dirname(__file__)); import gemini as g
N = lambda *a: [{"name": "models/" + x, "supportedGenerationMethods": ["generateContent"]} for x in a]
assert g.modele(N("gemini-2.5-flash", "gemini-3.8-flash", "gemini-4-hydrogen", "gemini-2.5-flash-lite", "gemini-3.1-pro-preview", "gemini-3-flash-image", "gemini-3-flash-preview")) == ["models/gemini-4-hydrogen", "models/gemini-3.8-flash", "models/gemini-2.5-flash", "models/gemini-2.5-flash-lite"]
t = g.curat("cheia XYZ, @codex, AIza" + "a" * 30 + " ghp_" + "b" * 36, ("XYZ",)); assert "XYZ" not in t and "@codex" not in t and "AIza" not in t and "ghp_" not in t; assert g.curat("a" * 40000).endswith("[taiat]"); print("OK")
