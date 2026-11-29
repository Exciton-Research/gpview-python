"""VTK molecule and PDB scenes, linked viewports and trajectory playback."""
from itertools import combinations, count
from math import dist
from pathlib import Path

import numpy as np
from PIL import Image
import vtk
from vtk.util.numpy_support import vtk_to_numpy

from .bonds import bond_order
from .structures import ELEMENTS, Frame, read_frames

STYLES = {"ball-stick": "UseBallAndStickSettings", "liquorice": "UseLiquoriceStickSettings",
          "vdw": "UseVDWSpheresSettings", "fast": "UseFastSettings"}
PDB_STYLES = ("ribbon", "sphere-tube", "point-line")


def poly_actor(renderer, algorithm):
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputConnection(algorithm.GetOutputPort())
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    renderer.AddActor(actor)
    return actor


def molecule_actor(renderer, molecule, style):
    mapper = vtk.vtkMoleculeMapper()
    mapper.SetInputData(molecule)
    getattr(mapper, STYLES[style])()
    mapper.SetBondColorModeToDiscreteByAtom()
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    renderer.AddActor(actor)
    return actor


def bonds(item):
    # The largest legacy cutoff is below 4 angstrom. Bin larger structures
    # so that distant atom pairs need no distance calculation.
    if len(item.numbers) < 64:
        pairs = combinations(range(len(item.numbers)), 2)
    else:
        points = vtk.vtkPoints()
        for pos in item.xyz:
            points.InsertNextPoint(pos)
        data = vtk.vtkPolyData()
        data.SetPoints(points)
        locator = vtk.vtkStaticPointLocator()
        locator.SetDataSet(data)
        locator.BuildLocator()

        def neighbors():
            ids = vtk.vtkIdList()
            for i, pos in enumerate(item.xyz):
                locator.FindPointsWithinRadius(4, pos, ids)
                for k in range(ids.GetNumberOfIds()):
                    j = ids.GetId(k)
                    if j > i:
                        yield i, j
        pairs = neighbors()
    for i, j in pairs:
        order = bond_order(item.numbers[i], item.numbers[j], dist(item.xyz[i], item.xyz[j]))
        if order:
            yield i, j, order


def draw_molecule(renderer, item, style="ball-stick", bond_mode="single", labels=False,
                  charges=False, vdw_overlay=False, connections=None):
    molecule = vtk.vtkMolecule()
    for z, pos in zip(item.numbers, item.xyz):
        molecule.AppendAtom(z, *pos)
    if bond_mode != "none":
        for i, j, order in bonds(item) if connections is None else connections:
            molecule.AppendBond(i, j, order if bond_mode == "multiple" else 1)
    actor = molecule_actor(renderer, molecule, style)
    if vdw_overlay:
        molecule_actor(renderer, molecule, "vdw").GetProperty().SetOpacity(0.25)
    if labels or charges:
        atom_labels(renderer, item, labels, charges)
    return actor


def atom_labels(renderer, item, labels, charges):
    points = vtk.vtkPoints()
    strings = vtk.vtkStringArray()
    strings.SetName("Labels")
    for i, (z, pos) in enumerate(zip(item.numbers, item.xyz)):
        parts = [f"{ELEMENTS.GetSymbol(z)}{i+1}"] if labels else []
        if charges and item.charges is not None:
            parts.append(f"{item.charges[i]:+.3f}")
        points.InsertNextPoint(pos)
        strings.InsertNextValue(" ".join(parts))
    data = vtk.vtkPolyData()
    data.SetPoints(points)
    data.GetPointData().AddArray(strings)
    hierarchy = vtk.vtkPointSetToLabelHierarchy()
    hierarchy.SetInputData(data)
    hierarchy.SetLabelArrayName("Labels")
    hierarchy.GetTextProperty().SetColor(.1, .1, .1)
    hierarchy.GetTextProperty().SetFontSize(15)
    hierarchy.GetTextProperty().SetBackgroundColor(1, 1, 1)
    hierarchy.GetTextProperty().SetBackgroundOpacity(.75)
    mapper = vtk.vtkLabelPlacementMapper()
    mapper.SetInputConnection(hierarchy.GetOutputPort())
    label_actor = vtk.vtkActor2D()
    label_actor.SetMapper(mapper)
    renderer.AddViewProp(label_actor)


def draw_pdb(renderer, path, style, bond_mode, labels, vdw_overlay):
    reader = vtk.vtkPDBReader()
    reader.SetFileName(str(path))
    reader.Update()
    poly = reader.GetOutput()
    if not poly.GetNumberOfPoints():
        raise ValueError("no PDB atom records")
    molecule = reader.GetOutputDataObject(1)
    numbers = tuple(int(z) for z in vtk_to_numpy(molecule.GetAtomicNumberArray()))
    item = Frame(numbers, vtk_to_numpy(molecule.GetPoints().GetData()))
    if labels:
        atom_labels(renderer, item, True, False)
    if vdw_overlay:
        molecule_actor(renderer, molecule, "vdw").GetProperty().SetOpacity(.25)
    if style == "ribbon":
        ribbon = vtk.vtkProteinRibbonFilter()
        ribbon.SetInputData(poly)
        ribbon.Update()
        if not ribbon.GetOutput().GetNumberOfCells():
            raise ValueError("no protein ribbon geometry in this PDB")
        poly_actor(renderer, ribbon)
    elif style in ("sphere-tube", "point-line"):
        tube = vtk.vtkTubeFilter() if style == "sphere-tube" else vtk.vtkSplineFilter()
        tube.SetInputData(poly)
        if style == "sphere-tube":
            tube.SetRadius(0.09)
            tube.SetNumberOfSides(12)
        if bond_mode != "none":
            poly_actor(renderer, tube)
        sphere = vtk.vtkSphereSource()
        sphere.SetRadius(0.16 if style == "sphere-tube" else 0.045)
        glyph = vtk.vtkGlyph3D()
        glyph.SetInputData(poly)
        glyph.SetSourceConnection(sphere.GetOutputPort())
        glyph.ScalingOff()
        poly_actor(renderer, glyph)
    else:
        actor = molecule_actor(renderer, molecule, style)
        actor.GetMapper().SetRenderBonds(bond_mode != "none")
        actor.GetMapper().SetUseMultiCylindersForBonds(bond_mode == "multiple")
    return item


class Scene:
    def __init__(self, panels=1, size=(900, 620), background=(1, 1, 1), offscreen=False):
        self.window = vtk.vtkRenderWindow()
        self.window.SetWindowName("GPView")
        self.window.SetSize(*size)
        self.window.SetMultiSamples(0)
        self.window.SetOffScreenRendering(offscreen)
        self.renderers = []
        self.widgets = []
        for i in range(panels):
            renderer = vtk.vtkRenderer()
            renderer.SetBackground(*background)
            renderer.SetViewport(i/panels, 0, (i+1)/panels, 1)
            self.window.AddRenderer(renderer)
            self.renderers.append(renderer)
        self.count = 1
        self.index = 0
        self.update = lambda index: None
        self.interactor = None
        self.frame_slider = None
        self.shortcuts = {}
        self.atom_frames = []
        self.panel_atoms = []
        self.atom_offsets = []

    def atom_frame(self, panel=0):
        if self.panel_atoms:
            return self.panel_atoms[panel]
        return self.atom_frames[self.index] if self.atom_frames else None

    def fit(self, extra_bounds=None):
        bounds = vtk.vtkBoundingBox()
        for renderer in self.renderers:
            for actor in renderer.GetActors():
                if not actor.GetVisibility():
                    continue
                mapper = actor.GetMapper()
                if isinstance(mapper, vtk.vtkMoleculeMapper):
                    # VTK pads every molecule by the largest radius in its whole
                    # periodic table. Frame the atoms actually present instead.
                    molecule = mapper.GetInput()
                    points = vtk_to_numpy(molecule.GetPoints().GetData()) + actor.GetPosition()
                    radii = np.full((len(points), 1), mapper.GetAtomicRadiusScaleFactor())
                    if mapper.GetAtomicRadiusType() == mapper.VDWRadius:
                        radii *= [[ELEMENTS.GetVDWRadius(int(z))]
                                  for z in vtk_to_numpy(molecule.GetAtomicNumberArray())]
                    low, high = (points-radii).min(axis=0), (points+radii).max(axis=0)
                    bounds.AddPoint(*low)
                    bounds.AddPoint(*high)
                elif actor.GetUseBounds():
                    bounds.AddBounds(actor.GetBounds())
        if extra_bounds is not None:
            bounds.AddBounds(extra_bounds)
        if not bounds.IsValid():
            raise ValueError("nothing visible at the requested settings")
        camera = self.renderers[0].GetActiveCamera()
        camera.SetPosition(1, 0.7, 2)
        for renderer in self.renderers:
            renderer.SetActiveCamera(camera)
        limits = [0.0] * 6
        bounds.GetBounds(limits)
        self.renderers[0].ResetCamera(limits)

    def axes(self):
        if not self.interactor:
            self._interact()
        for renderer in self.renderers:
            widget = vtk.vtkOrientationMarkerWidget()
            widget.SetOrientationMarker(vtk.vtkAxesActor())
            widget.SetInteractor(self.interactor)
            widget.SetDefaultRenderer(renderer)
            widget.SetViewport(0, 0, 0.18, 0.18)
            widget.SetEnabled(1)
            widget.InteractiveOff()
            self.widgets.append(widget)

    def _interact(self):
        self.interactor = vtk.vtkRenderWindowInteractor()
        self.interactor.SetRenderWindow(self.window)
        self.interactor.SetInteractorStyle(vtk.vtkInteractorStyleTrackballCamera())

    def select(self, index):
        if not 0 <= index < self.count:
            raise ValueError(f"frame must be between 1 and {self.count}")
        self.update(index)
        self.index = index
        if self.frame_slider is not None:
            self.frame_slider.GetRepresentation().SetValue(index+1)

    def image(self):
        self.window.Render()
        capture = vtk.vtkWindowToImageFilter()
        capture.SetInput(self.window)
        capture.SetInputBufferTypeToRGB()
        capture.ReadFrontBufferOff()
        capture.Update()
        data = capture.GetOutput()
        w, h, _ = data.GetDimensions()
        pixels = vtk_to_numpy(data.GetPointData().GetScalars()).reshape(h, w, 3)
        return Image.fromarray(np.ascontiguousarray(pixels[::-1]))

    def save_snapshot(self):
        image = self.image()
        for index in count(1):
            path = Path(f"gpview-{index:04d}.png")
            try:
                stream = path.open("xb")
            except FileExistsError:
                continue
            with stream:
                image.save(stream, format="PNG")
            return path

    def images(self):
        for index in range(self.count):
            self.select(index)
            yield self.image()

    def show(self, fps=20):
        if not self.interactor:
            self._interact()
        playing = False
        if self.count > 1:
            rep = vtk.vtkSliderRepresentation2D()
            rep.SetMinimumValue(1)
            rep.SetMaximumValue(self.count)
            rep.SetValue(self.index+1)
            rep.SetTitleText("Frame")
            rep.SetLabelFormat("%.0f")
            for coord, x in ((rep.GetPoint1Coordinate(), .2), (rep.GetPoint2Coordinate(), .8)):
                coord.SetCoordinateSystemToNormalizedDisplay()
                coord.SetValue(x, .08)
            for prop in (rep.GetTitleProperty(), rep.GetLabelProperty(), rep.GetTubeProperty()):
                prop.SetColor(.4, .4, .4)
            self.frame_slider = vtk.vtkSliderWidget()
            self.frame_slider.SetInteractor(self.interactor)
            self.frame_slider.SetRepresentation(rep)

            def scrub(widget, _event):
                self.select(round(rep.GetValue())-1)
                self.window.Render()

            self.frame_slider.AddObserver("InteractionEvent", scrub)
            self.frame_slider.EnabledOn()

        def advance(step):
            self.select((self.index + step) % self.count)
            self.window.Render()

        def key(obj, event):
            nonlocal playing
            symbol = obj.GetKeySym()
            if symbol == "F12":
                print(f"Saved {self.save_snapshot()}", flush=True)
            elif symbol in self.shortcuts:
                self.shortcuts[symbol]()
                self.window.Render()
            elif symbol in ("Right", "Left"):
                advance(1 if symbol == "Right" else -1)
            elif symbol == "space":
                playing = not playing
            elif symbol == "Home":
                advance(-self.index)

        self.interactor.AddObserver("KeyPressEvent", key)
        self.interactor.AddObserver("TimerEvent", lambda *_: advance(1) if playing else None)
        self.window.Render()
        self.interactor.Initialize()
        if self.count > 1:
            self.interactor.CreateRepeatingTimer(max(1, round(1000/fps)))
        self.interactor.Start()


def molecule_scene(path, *, style="ball-stick", bond_mode="single", labels=False, charges=False,
                   vdw_overlay=False, **window_options):
    scene = Scene(**window_options)
    renderer = scene.renderers[0]
    extra_bounds = None
    if Path(path).suffix.lower() == ".pdb":
        if not Path(path).is_file():
            raise ValueError(f"missing PDB file {path}")
        if charges:
            raise ValueError("Mulliken labels require a Gaussian log")
        scene.atom_frames = [draw_pdb(renderer, path, style, bond_mode, labels, vdw_overlay)]
    else:
        if style not in STYLES:
            raise ValueError(f"{style} requires a PDB file")
        frames = read_frames(path)
        scene.atom_frames = frames
        scene.count = len(frames)
        if charges and not any(f.charges is not None for f in frames):
            raise ValueError("no Mulliken charges in this input")
        if scene.count > 1:
            # Keep a single camera over the full trajectory, including translations.
            pad = 2 if style == "vdw" or vdw_overlay else .6
            low = np.min([f.xyz.min(axis=0) for f in frames], axis=0) - pad
            high = np.max([f.xyz.max(axis=0) for f in frames], axis=0) + pad
            extra_bounds = np.column_stack((low, high)).ravel()

        def update(index):
            scene.window.SetWindowName(f"{Path(path).name}  ·  Frame {index+1} of {scene.count}")
            renderer.RemoveAllViewProps()
            draw_molecule(renderer, frames[index], style, bond_mode, labels, charges, vdw_overlay)
        scene.update = update
        scene.select(0)
    scene.fit(extra_bounds)
    return scene
