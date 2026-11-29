"""Geometry measurements for displayed Cartesian coordinates in angstrom."""
import numpy as np


def measure(points):
    points = np.asarray(points, dtype=float)
    if points.ndim != 2 or points.shape[1] != 3 or not 1 <= len(points) <= 4 or not np.isfinite(points).all():
        raise ValueError('Select one to four atoms with finite Cartesian coordinates')
    result = {}
    if len(points) >= 2:
        result['distance'] = float(np.linalg.norm(points[1]-points[0]))
    if len(points) >= 3:
        left, right = points[0]-points[1], points[2]-points[1]
        scale = np.linalg.norm(left)*np.linalg.norm(right)
        result['angle'] = (float(np.degrees(np.arccos(np.clip(np.dot(left, right)/scale, -1, 1))))
                           if scale > 1e-14 else None)
    if len(points) == 4:
        axis = points[2]-points[1]
        length = np.linalg.norm(axis)
        result['dihedral'] = None
        if length > 1e-14:
            axis = axis/length
            first, last = points[0]-points[1], points[3]-points[2]
            first = first-np.dot(first, axis)*axis
            last = last-np.dot(last, axis)*axis
            if np.linalg.norm(first)*np.linalg.norm(last) > 1e-14:
                result['dihedral'] = float(np.degrees(np.arctan2(np.dot(np.cross(axis, first), last), np.dot(first, last))))
    return result
