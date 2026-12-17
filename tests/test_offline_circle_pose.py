import numpy as np
import pytest

from sanvic.offline_circle_pose import CirclePose, axial_support, circle_poses, common_axial_support


def cone(center, normal, radius):
    d = normal @ center
    return (
        d * d * np.eye(3)
        - d * (np.outer(normal, center) + np.outer(center, normal))
        + (center @ center - radius * radius) * np.outer(normal, normal)
    )


@pytest.mark.parametrize("scale", [1.0, -3.0, 1e-100, 1e100])
def test_inverse_random_tilted_sections_and_axial_witness(scale):
    rng = np.random.default_rng(180)
    for _ in range(100):
        center = np.array([rng.uniform(-180, 180), rng.uniform(-180, 180), 1000.0])
        axis = np.array([rng.uniform(-0.6, 0.6), rng.uniform(-0.6, 0.6), -1.0])
        axis /= np.linalg.norm(axis)
        radius = 40.0
        poses = circle_poses(scale * cone(center, axis, radius), radius)
        assert len(poses) == 2
        for candidate in poses:
            reconstructed = cone(np.array(candidate.center_mm), np.array(candidate.normal), radius)
            original = cone(center, axis, radius)
            assert np.allclose(reconstructed / np.linalg.norm(reconstructed),
                               original / np.linalg.norm(original), atol=1e-11)
        pose = min(poses, key=lambda p: np.linalg.norm(np.array(p.center_mm) - center))
        assert np.allclose(pose.center_mm, center, atol=1e-7)
        assert abs(np.array(pose.normal) @ axis) == pytest.approx(1.0)
        perpendicular = np.cross(axis, [1.0, 0.0, 0.0])
        perpendicular /= np.linalg.norm(perpendicular)
        p = rng.uniform(1, 254)
        material = center + p * axis + 35 * perpendicular
        intervals = axial_support(pose, tuple(material), length_mm=255, radius_mm=40)
        assert any(i is not None and i[0] <= p <= i[1] for i in intervals)


def test_centered_circle_and_axial_ray():
    center, axis = np.array([0., 0., 1000.]), np.array([0., 0., 1.])
    poses = circle_poses(cone(center, axis, 40), 40)
    assert len(poses) == 1
    assert poses[0].center_mm == pytest.approx(tuple(center))
    assert axial_support(poses[0], (0., 0., 1.), length_mm=255, radius_mm=40) == ((0, 255), (0, 255))


def test_ray_no_hit_and_constant_axial_coordinate():
    pose = CirclePose((0., 0., 1000.), (1., 0., 0.))
    assert axial_support(pose, (0., 1., 1.), length_mm=255, radius_mm=40) == (None, None)
    assert axial_support(pose, (0., 0., 1.), length_mm=255, radius_mm=40) == ((0, 0), (0, 0))


@pytest.mark.parametrize("q", [np.eye(3), np.zeros((3, 3)), np.diag([1., 0., -1.]),
                                 np.diag([1., 1., -1e-16]), np.ones((2, 2)),
                                 np.array([[1., 0.1, 0.], [0., 1., 0.], [0., 0., -1.]])])
def test_invalid_cones(q):
    with pytest.raises(ValueError):
        circle_poses(q, 40)


@pytest.mark.parametrize("ray", [(0., 0., -1.), (0., 0., 0.), (float("nan"), 0., 1.)])
def test_invalid_ray(ray):
    with pytest.raises(ValueError):
        axial_support(CirclePose((0., 0., 1000.), (0., 0., 1.)), ray,
                      length_mm=255, radius_mm=40)


def test_image_conic_from_projected_samples():
    c = np.array([80., -30., 980.])
    n = np.array([0.3, 0.4, -np.sqrt(0.75)])
    u = np.cross(n, [1., 0., 0.])
    u /= np.linalg.norm(u)
    v = np.cross(n, u)
    k = np.array([[910., 0., 540.], [0., 890., 332.], [0., 0., 1.]])
    angles = np.linspace(0, 2 * np.pi, 24, endpoint=False)
    points = c + 40 * (np.cos(angles)[:, None] * u + np.sin(angles)[:, None] * v)
    image = points @ k.T
    x, y = (image[:, :2] / image[:, 2:]).T
    # Fit the exact image conic from projected samples, independent of cone().
    x, y = (x - 540) / 910, (y - 332) / 890
    design = np.column_stack((x*x, 2*x*y, y*y, 2*x, 2*y, np.ones_like(x)))
    a, b, d, e, f, g = np.linalg.svd(design)[2][-1]
    q = np.array([[a, b, e], [b, d, f], [e, f, g]])
    poses = circle_poses(q, 40)
    assert min(np.linalg.norm(np.array(p.center_mm) - c) for p in poses) < 1e-6


def test_common_axial_support_preserves_disconnected_alternatives_and_touch():
    frames = [[(0, 20), (10, 30), (100, 140)], [(30, 40), (110, 125)]]
    assert common_axial_support(frames, length_mm=255) == ((30, 30), (110, 125))
    assert common_axial_support([[(0, 2)], [(4, 6)]], length_mm=255) == ()
    assert common_axial_support([[], None], length_mm=255) is None
    assert common_axial_support([], length_mm=255) is None
    with pytest.raises(ValueError):
        common_axial_support([[(10, 9)]], length_mm=255)
