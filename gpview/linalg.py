"""LAPACK-backed matrix operations with the Armadillo return conventions."""
import numpy as np
from scipy import linalg


def matrix(values):
    result = np.asarray(values, dtype=float)
    if result.ndim != 2 or not result.size or not np.isfinite(result).all():
        raise ValueError("expected a nonempty finite matrix")
    return result


def transpose(values):
    return matrix(values).T.tolist()


def matmul(left, right):
    return (matrix(left) @ matrix(right)).tolist()


def eig_sym(values):
    a = matrix(values)
    if a.shape[0] != a.shape[1] or not np.allclose(a, a.T, atol=1e-10):
        raise ValueError("expected a symmetric square matrix")
    w, v = linalg.eigh(a, lower=False, driver="ev")  # Armadillo "std": dsyev, UPLO='U'
    return w.tolist(), v.tolist()


def symmetric_sqrt(values):
    w, v = eig_sym(values)
    w, v = np.asarray(w), np.asarray(v)
    if w.min() < 0:
        raise ValueError("overlap must be positive semidefinite")
    return ((v * np.sqrt(w)) @ v.T).tolist()

def svd_std(values):
    u, s, vh = linalg.svd(matrix(values), full_matrices=True, lapack_driver="gesvd")
    return u.tolist(), s.tolist(), vh.T.tolist()
