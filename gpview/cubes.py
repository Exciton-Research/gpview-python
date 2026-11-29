"""Gaussian cube geometry and the single/paired isosurface pipelines."""
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import vtk
from vtk.util.numpy_support import numpy_to_vtk

from .scene import Scene, draw_molecule, poly_actor
from .structures import BOHR, ELEMENTS, Frame, number
from .cubeio import read_cube as read_cube_data


@dataclass
class Cube:
    origin: np.ndarray
    axes: np.ndarray
    atoms: Frame
    values: np.ndarray


def read_cube(path, field=1):
    """Read the selected field with the shared parser and display it in angstrom."""
    raw = read_cube_data(path, field)
    unit = BOHR if raw.units == "bohr" else 1.0
    atoms = Frame(tuple(int(atom[0]) for atom in raw.atoms),
                  np.array([[number(v) for v in atom[2:]] for atom in raw.atoms]).reshape(-1, 3) * unit)
    return Cube(np.array(raw.origin) * unit,
                np.array([vector for _, vector in raw.axes]) * unit,
                atoms, np.array(raw.values).reshape(raw.counts))


@dataclass
class CubeSettings:
    count: int = 3
    opacity: float = 0.3
    iso: tuple = (-0.05, 0.05)
    scalar: tuple = (-0.05, 0.05)
    box: bool = True
    wireframe: bool = False
    plane: tuple | None = None
    bond_scale: float = 30
    hydrogen_scale: float = 30

    def validate(self):
        values = [self.opacity, *self.iso, *self.scalar, self.bond_scale, self.hydrogen_scale]
        if not np.isfinite(values).all() or self.count < 1 or not 0 <= self.opacity <= 1:
            raise ValueError("invalid contour count, opacity or range")
        if self.iso[0] > self.iso[1] or self.scalar[0] >= self.scalar[1]:
            raise ValueError("invalid contour or scalar range")
        if min(self.bond_scale, self.hydrogen_scale) < 0:
            raise ValueError("bond scales must be nonnegative")
        if self.plane and (not np.isfinite(self.plane).all() or not any(self.plane[3:])):
            raise ValueError("cut plane needs finite coordinates and a nonzero normal")

    @classmethod
    def load(cls, path):
        p = Path(path).read_text().split()
        if len(p) == 10:
            box, wire, count, opacity, lo, hi, smin, smax, bond, hydrogen = p
            plane = None
        elif len(p) == 17:
            count, opacity, lo, smin, hi, smax, box, wire, on, *rest = p
            plane = tuple(map(number, rest[:6])) if int(on) else None
            bond, hydrogen = rest[-2:]
        else:
            raise ValueError("expected a legacy single- or paired-cube .par file")
        settings = cls(int(count), number(opacity), (number(lo), number(hi)),
                       (number(smin), number(smax)), bool(int(box)), bool(int(wire)),
                       plane, number(bond), number(hydrogen))
        settings.validate()
        return settings

    def save(self, path, paired=False):
        self.validate()
        lo, hi = self.iso
        smin, smax = self.scalar
        if paired:
            if self.plane:
                raise ValueError("the paired-cube .par format has no cut-plane record")
            if any(not float(v).is_integer() for v in (self.bond_scale, self.hydrogen_scale)):
                raise ValueError("paired-cube .par files require integer bond scales")
            rows = [(int(self.box), int(self.wireframe)), (self.count, self.opacity),
                    (lo,), (hi,), (smin,), (smax,), (int(self.bond_scale), int(self.hydrogen_scale))]
        else:
            plane = self.plane or (0, 0, 0, 1, -1, 0)
            rows = [(self.count, self.opacity), (lo, smin), (hi, smax),
                    (int(self.box), int(self.wireframe)), (int(bool(self.plane)),),
                    plane[:3], plane[3:], (self.bond_scale,), (self.hydrogen_scale,)]
        Path(path).write_text("".join(" ".join(map(str, row)) + "\n" for row in rows))


def cube_bonds(cube, settings):
    # vtkGaussianCubeReader perceives bonds after mapping atoms to voxel indices.
    # Match vtkMoleculeReaderBase's squared-distance BScale and HBScale controls.
    atoms = cube.atoms
    coords = np.linalg.solve(cube.axes.T, (atoms.xyz - cube.origin).T).T
    numbers = np.array(atoms.numbers)
    radii = np.array([ELEMENTS.GetCovalentRadius(z) for z in atoms.numbers])
    for j in range(1, len(coords)):
        delta = coords[:j] - coords[j]
        distance2 = np.einsum("ij,ij->i", delta, delta)
        hydrogen = (numbers[:j] == 1) | (numbers[j] == 1)
        scale = np.where(hydrogen, settings.hydrogen_scale, settings.bond_scale)
        cutoff2 = (radii[:j] + radii[j] + .56)**2 * scale
        search_radius = (radii[j] + 2.56) * max(settings.bond_scale, settings.hydrogen_scale)
        allowed = (distance2 <= cutoff2) & (distance2 <= search_radius**2)
        allowed &= ~((numbers[:j] == 1) & (numbers[j] == 1))
        for i in np.flatnonzero(allowed):
            yield int(i), j, 1


def draw_cube(renderer, cube, settings, center=False):
    settings.validate()
    grid = vtk.vtkImageData()
    grid.SetDimensions(*cube.values.shape)
    # Gaussian stores z fastest. VTK point IDs increment along x first.
    grid.GetPointData().SetScalars(numpy_to_vtk(cube.values.ravel(order="F"), deep=True))
    transform = vtk.vtkTransform()
    matrix = np.eye(4)
    matrix[:3, :3] = cube.axes.T
    matrix[:3, 3] = cube.origin
    transform.SetMatrix(matrix.ravel())

    def world_geometry(source):
        geometry = vtk.vtkTransformFilter()
        geometry.SetTransform(transform)
        geometry.SetInputConnection(source.GetOutputPort())
        return geometry

    contour = vtk.vtkContourFilter()
    contour.SetInputData(grid)
    for i, value in enumerate(np.linspace(*settings.iso, num=settings.count)):
        contour.SetValue(i, value)
    surface = world_geometry(contour)
    actor = poly_actor(renderer, surface)
    actor.GetMapper().SetScalarRange(*settings.scalar)
    actor.GetProperty().SetOpacity(settings.opacity)
    if settings.wireframe:
        actor.GetProperty().SetRepresentationToWireframe()
    outline = vtk.vtkOutlineFilter()
    outline.SetInputData(grid)
    box = poly_actor(renderer, world_geometry(outline))
    box.GetProperty().SetColor(0.3, 0.3, 0.3)
    box.SetVisibility(settings.box)
    if settings.plane:
        plane = vtk.vtkPlane()
        plane.SetOrigin(*settings.plane[:3])
        plane.SetNormal(*settings.plane[3:])
        cut = vtk.vtkCutter()
        cut.SetInputConnection(surface.GetOutputPort())
        cut.SetCutFunction(plane)
        lines = poly_actor(renderer, cut)
        lines.GetMapper().ScalarVisibilityOff()
        lines.GetProperty().SetColor(0.1, 0.1, 0.1)
        lines.GetProperty().SetLineWidth(2)
    atoms = cube.atoms
    if atoms.numbers:
        draw_molecule(renderer, atoms, connections=cube_bonds(cube, settings))
    if center:
        midpoint = (atoms.xyz.min(axis=0) + atoms.xyz.max(axis=0))/2 if atoms.numbers else (
            cube.origin + (np.array(cube.values.shape) - 1) @ cube.axes / 2)
        for prop in renderer.GetActors():
            prop.SetPosition(*-midpoint)
    return actor, box


def cube_scene(path, other=None, *, settings=None, field=1, other_field=1, **window_options):
    settings = settings or CubeSettings()
    files = [(path, field)]
    if other:
        files.append((other, other_field))
    scene = Scene(len(files), **window_options)
    actors = []
    for renderer, (source, index) in zip(scene.renderers, files):
        cube = read_cube(source, index)
        scene.panel_atoms.append(cube.atoms)
        midpoint = (cube.atoms.xyz.min(axis=0)+cube.atoms.xyz.max(axis=0))/2 if cube.atoms.numbers else np.zeros(3)
        scene.atom_offsets.append(-midpoint if other else np.zeros(3))
        actors.append(draw_cube(renderer, cube, settings, center=bool(other)))
    scene.surface_actors = [surface for surface, _ in actors]

    def toggle_box():
        for _, box in actors:
            box.SetVisibility(not box.GetVisibility())

    def toggle_wireframe():
        for surface, _ in actors:
            prop = surface.GetProperty()
            if prop.GetRepresentation() == vtk.VTK_WIREFRAME:
                prop.SetRepresentationToSurface()
            else:
                prop.SetRepresentationToWireframe()

    def change_opacity(delta):
        for surface, _ in actors:
            prop = surface.GetProperty()
            prop.SetOpacity(np.clip(prop.GetOpacity()+delta, 0, 1))

    scene.shortcuts.update(b=toggle_box, v=toggle_wireframe,
                           plus=lambda: change_opacity(.1), equal=lambda: change_opacity(.1),
                           minus=lambda: change_opacity(-.1))
    scene.fit()
    return scene
