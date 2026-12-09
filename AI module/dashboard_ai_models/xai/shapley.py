"""Exact SHAP values, without the `shap` library.

* exact_shapley : interventional Shapley values of any model output by enumerating ALL 2^M coalitions
  against a background set (what `shap.Explainer(f, Independent(background), algorithm="exact")` computes).
  Used for the seizure HistGradientBoosting (M = 8 -> 256 coalitions), on the probability scale like the study.
* linear_logit  : closed form for a logistic regression in logit units, after the pipeline's own
  impute / scale / select steps: phi_j = coef_j * (z_j - reference_j).
"""
from math import factorial

import numpy as np


def coalition_masks(m):
    """(2^m, m) booleans: row c holds feature j when bit j of c is set. Row 0 = empty, last row = all."""
    c = np.arange(1 << m)
    return ((c[:, None] >> np.arange(m)) & 1).astype(bool)


def exact_shapley(f, x, background):
    """f: (n, M) array -> (n,) model output. Returns (phi[M], base, output).

    v(S) = mean over the background of f(x_S, background_rest). base = v(empty), output = v(all) = f(x),
    and base + sum(phi) = output up to rounding (efficiency of Shapley values)."""
    x = np.asarray(x, float)
    bg = np.asarray(background, float)
    m = x.shape[0]
    masks = coalition_masks(m)
    z = np.where(masks[:, None, :], x[None, None, :], bg[None, :, :]).reshape(-1, m)
    v = np.asarray(f(z), float).reshape(len(masks), len(bg)).mean(axis=1)
    size = masks.sum(axis=1)
    w = np.array([factorial(s) * factorial(m - s - 1) / factorial(m) if s < m else 0.0 for s in size])
    phi = np.zeros(m)
    idx = np.arange(len(masks))
    for j in range(m):
        without = idx[~masks[:, j]]
        phi[j] = np.sum(w[without] * (v[without | (1 << j)] - v[without]))
    return phi, float(v[0]), float(v[-1])


def linear_logit(coef, intercept, z, reference=None):
    """Exact SHAP of a linear logit: phi = coef * (z - reference). Returns (phi, base, output) in logit units.

    With reference = the training mean of z (0 after a StandardScaler fitted on the training data),
    base = intercept and base + sum(phi) = the model's logit."""
    coef = np.asarray(coef, float).ravel()
    z = np.asarray(z, float).ravel()
    ref = np.zeros_like(z) if reference is None else np.asarray(reference, float).ravel()
    phi = coef * (z - ref)
    base = float(intercept + coef @ ref)
    return phi, base, float(base + phi.sum())


def sigmoid(z):
    return 1.0 / (1.0 + np.exp(-z))
