from fractions import Fraction as F

import numpy as np
import pytest

from sanvic.offline_axial_outer import _cells, axial_outer_cells


def exhaustive(a, b, c, length, cells):
    hits = []
    step = length/cells
    for i in range(cells):
        lo, hi = i*step, (i+1)*step
        samples = [lo, hi]
        if a:
            v = -b/(2*a)
            if lo <= v <= hi:
                samples.append(v)
        if min(a*p*p+b*p+c for p in samples) <= 0:
            hits.append((lo, hi))
    return (hits[0][0], hits[-1][1]) if hits else None


def test_exact_binary_hull_matches_exhaustive():
    rng = np.random.default_rng(180)
    for _ in range(600):
        a, b, c = (F(int(x), 7) for x in rng.integers(-100, 101, 3))
        length, count = F(int(rng.integers(1, 200)), 9), int(rng.integers(1, 300))
        assert _cells(a, b, c, length, count) == exhaustive(a, b, c, length, count)


def test_tangent_at_cell_boundary_includes_both_cells():
    assert _cells(F(1), F(-4), F(4), F(4), 4) == (F(1), F(3))
    assert _cells(F(-1), F(4), F(-3), F(4), 4) == (F(0), F(4))
    assert _cells(F(0), F(0), F(1), F(4), 4) is None
    assert _cells(F(0), F(0), F(0), F(4), 4) == (F(0), F(4))


def test_axis_sign_and_ray_scaling():
    args = dict(length_mm=255, radius_mm=5, center_error_mm=0,
                axis_chord_error=0, ray_sine_error=0)
    c, n, r = (100.,0.,1000.),(-1.,0.,0.),(0.,0.,1.)
    assert axial_outer_cells(c,n,r,**args) == ((F(94),F(106)),None)
    assert axial_outer_cells(c,(1.,0.,0.),r,**args) == (None,(F(94),F(106)))
    assert axial_outer_cells(c,n,(0.,0.,100.),**args) == axial_outer_cells(c,n,r,**args)


def test_random_three_dimensional_witnesses_and_monotonicity():
    rng = np.random.default_rng(181)
    for _ in range(300):
        center = rng.uniform([-100,-100,800],[100,100,1200])
        n = rng.normal(size=3); n /= np.linalg.norm(n)
        c0 = center+rng.uniform(-2,2,3)
        n0 = n+rng.uniform(-.01,.01,3)
        p = float(rng.uniform(0,255))
        u = np.cross(n,rng.normal(size=3)); u *= rng.uniform(0,40)/np.linalg.norm(u)
        point = center+p*n+u
        ray = point/np.linalg.norm(point)+rng.uniform(-.001,.001,3)
        for sign in (1,-1):
            small = axial_outer_cells(tuple(map(float,c0)),tuple(map(float,sign*n0)),tuple(map(float,ray)),length_mm=255,
                radius_mm=40,center_error_mm=4,axis_chord_error=.018,ray_sine_error=.002)
            large = axial_outer_cells(tuple(map(float,c0)),tuple(map(float,sign*n0)),tuple(map(float,ray)),length_mm=255,
                radius_mm=40,center_error_mm=8,axis_chord_error=.04,ray_sine_error=.004)
            target = small[0 if sign==1 else 1]
            assert target is not None and target[0] <= p <= target[1]
            for s,l in zip(small,large):
                if s is not None:
                    assert l is not None and l[0] <= s[0] <= s[1] <= l[1]


@pytest.mark.parametrize('bad',[
    {'ray':(0.,0.,0.)}, {'axis':(0.,0.,0.)}, {'center_mm':(float('nan'),0.,1.)},
    {'length_mm':0}, {'radius_mm':-1}, {'center_error_mm':-1},
    {'axis_chord_error':2.1}, {'ray_sine_error':1.1}, {'cells':0}, {'cells':True},
    {'cells':1_000_001},
])
def test_invalid_domain(bad):
    args = dict(center_mm=(0.,0.,1000.),axis=(0.,0.,1.),ray=(0.,0.,1.),length_mm=255,
        radius_mm=40,center_error_mm=0,axis_chord_error=0,ray_sine_error=0)
    with pytest.raises(ValueError):
        axial_outer_cells(**(args | bad))
