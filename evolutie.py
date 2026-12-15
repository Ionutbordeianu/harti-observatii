"""Evoluția ecourilor în mișcare. Toate intrările au ora <= ora emiterii."""
import numpy as np
from scipy.ndimage import map_coordinates, uniform_filter


def sample(field, pos, edge=False):
    return map_coordinates(field, pos, order=1, mode="nearest" if edge else "constant", cval=np.nan)


def roots(rate):
    # Intensitatea în spațiul rădăcinii reduce influența maximelor izolate.
    valid = np.isfinite(rate) & (rate >= 0)
    root = np.sqrt(np.where(valid, rate, 0).astype("f"))
    for size in (17, 51, 101):
        coverage = uniform_filter(valid.astype("f"), size)
        mean = uniform_filter(root, size) / np.maximum(coverage, .01)
        yield np.where(valid & (coverage >= .6), mean.clip(0, np.sqrt(2.)).astype("f"), np.nan)


def prepare(rate, source, flow, previous, reference):
    """Compară aceeași masă de precipitații la 10, 30 și 60 min în urmă.
    Se compară compozite omogene înaintea corecției cu pluviometrele.
    """
    if reference is None or reference.shape != rate.shape:
        return None
    samples = [(m, previous.get(m)) for m in (10,30,60)]
    samples = [(m, a) for m, a in samples if a is not None and a.shape == rate.shape]
    if len(samples) < 2:
        return None
    grid = np.indices(rate.shape, dtype="f")
    current = list(roots(reference))
    delta = np.zeros((3, *rate.shape), dtype="f")
    n = np.zeros_like(delta, dtype="u1")
    for minutes, old in samples:
        pos = grid + flow*(minutes/5)
        for k, field in enumerate(roots(old)):
            prior = sample(field, pos)
            valid = np.isfinite(prior) & np.isfinite(current[k])
            delta[k] += np.where(valid, current[k]-prior, 0)
            n[k] += valid
    # Fără două comparații nu extrapolăm creștere sau disipare.
    delta = np.where(n >= 2, delta/np.maximum(n,1), 0)
    small = np.sqrt(np.clip(source, 0, 2))
    b, c, d = roots(rate)
    b = np.where(np.isfinite(b), b, small)
    c = np.where(np.isfinite(c), c, b)
    d = np.where(np.isfinite(d), d, c)
    local = .28*small + .42*b + .30*c
    broad = (c+d)/2
    trend = .15*delta[0]+.5*delta[1]+.35*delta[2]
    # Nucleul, suportul regional, apropierea de destinație și coridorul.
    src = .15*small + .85*(.94/.82)*(.15*local+.35*broad)
    dest = .85*.06*(.3*b+.35*c+.35*d)
    return src, trend, dest, delta[1], broad


def corridor(broad, points, displacement):
    # Suport pe linia dintre origine și destinație. Un gol nu înseamnă uscat.
    return .85*(.94/.82)*.32*sum(sample(broad, points + w*displacement) for w in (1/3, .5, 2/3))/3


def vote(fields, pos, path, destination, base):
    src, trend, _, _, _ = fields
    near, growth, wet = destination
    # Limită fixă pentru a evita multiplicarea creșterii pe parcursul a 6 ore.
    change = np.clip(.7*sample(trend, pos)+.3*growth, -.08, .08)
    signal = sample(src, pos) + near + path + .925*change
    # Persistența locală cere suport mai puternic. Praguri empirice, nu mm/h.
    return np.where(np.isfinite(signal), signal >= np.where(wet, .36, .30), base)
