"""Fractions use geometric thickness and retain unselected facies in the denominator."""

import numpy as np
from facies_fraction_uncertainty import ensemble_statistics, thickness_fractions


def test_thickness_weighting_instead_of_layer_counts():
    nodes = np.zeros((4, 2, 2, 3))
    nodes[..., 2] = np.array([0.0, 1.0, 4.0, 5.0])[:, None, None]
    facies = np.array([3, 8, 10]).reshape(3, 1, 1)
    fractions, total, thickness = thickness_fractions(
        nodes, facies, np.ones_like(facies, dtype=bool)
    )
    np.testing.assert_allclose(total, [[5.0]])
    np.testing.assert_allclose(thickness[:, 0, 0], [1.0, 3.0, 1.0])
    np.testing.assert_allclose(fractions[:, 0, 0], [0.2, 0, 0.6, 0])
    assert np.isclose(1 - fractions[:, 0, 0].sum(), 0.2)


def test_four_corner_thickness_average_and_missing_facies():
    nodes = np.zeros((3, 2, 2, 3))
    nodes[1, ..., 2] = [[1.0, 2.0], [3.0, 4.0]]
    nodes[2, ..., 2] = 10
    facies = np.array([3, 9]).reshape(2, 1, 1)
    active = np.ones_like(facies, dtype=bool)
    fractions, _, _ = thickness_fractions(nodes, facies, active)
    np.testing.assert_allclose(fractions[:, 0, 0], [0.25, 0, 0, 0.75])
    active[0] = False
    assert np.isnan(thickness_fractions(nodes, facies, active)[0]).all()


def test_equal_weight_ensemble_percentiles():
    fractions = np.array([0.2, 0.8]).reshape(2, 1, 1, 1)
    stats = ensemble_statistics(fractions)
    for key, expected in {
        "mean": 0.5,
        "p05": 0.23,
        "p50": 0.5,
        "p95": 0.77,
        "p95_minus_p05": 0.54,
        "std": 0.3,
    }.items():
        np.testing.assert_allclose(stats[key], expected)
