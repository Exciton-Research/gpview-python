"""Numerical comparisons against an executable linked to the untouched C++ sources.

Set GPVIEW_CPP_REFERENCE to the executable built from cpp_reference.cpp.
"""
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest

import numpy as np
from gpview import fchk_wfx as f
from gpview import wfx_eval as w
from gpview.density import bond_orders, transition_matrix
from gpview.rwf import extract_record


def read_cube(path):
    """Read reference cubes directly in bohr, without a visualization dependency."""
    lines=Path(path).read_text().splitlines()
    header=lines[2].split()
    natoms=int(header[0])
    counts=tuple(abs(int(lines[i].split()[0])) for i in (3,4,5))
    start=6+abs(natoms)
    if natoms<0:
        assert lines[start].split()[0]=="1"
        start+=1
    values=np.fromstring(" ".join(lines[start:]),sep=" ").reshape(counts)
    return SimpleNamespace(origin=np.array(header[1:4],dtype=float),values=values)


def packed(path, matrix):
    np.savetxt(path, np.asarray(matrix)[np.tril_indices(len(matrix))], fmt="%.16e")


def fixture(path):
    """Nonidentity MO rotations, nonorthogonal overlap, distinct spin densities."""
    rng = np.random.default_rng(29)
    a = rng.normal(size=(4, 4))
    s = np.eye(4) + .08 * a @ a.T
    vals, vecs = np.linalg.eigh(s)
    q, _ = np.linalg.qr(rng.normal(size=(4, 4)))
    c = q @ (vecs / np.sqrt(vals)) @ vecs.T
    q, _ = np.linalg.qr(rng.normal(size=(4, 4)))
    cb = q @ (vecs / np.sqrt(vals)) @ vecs.T
    ci = c.T @ np.diag([1.8, 1.1, .7, .4]) @ c
    scf = 2 * c[:2].T @ c[:2]
    arrays = {
        "Atomic numbers": [6, 1, 8], "Nuclear charges": [6., 1., 8.],
        "Current cartesian coordinates": [-1., 0., .2, 0., .8, -.3, 1., -.4, .1],
        "Shell types": [0]*4, "Number of primitives per shell": [1]*4,
        "Shell to atom map": [1, 1, 2, 3], "Primitive exponents": [.7, 1.1, .9, 1.3],
        "Contraction coefficients": [.9, .7, .8, .6],
        "Alpha Orbital Energies": [-.8, -.4, .2, .6],
        "Beta Orbital Energies": [-.7, -.3, .3, .7],
        "Alpha MO coefficients": c.ravel(), "Beta MO coefficients": cb.ravel(),
        "Total CI Density": ci[np.tril_indices(4)],
        "Total SCF Density": scf[np.tril_indices(4)],
    }
    lines = ["Parity fixture", "SP RHF test"]
    for key, value in {"Number of atoms": 3, "Charge": 0, "Multiplicity": 1,
                       "Number of electrons": 4, "Number of alpha electrons": 2,
                       "Number of beta electrons": 2, "Number of basis functions": 4}.items():
        lines.append(f"{key} I {value}")
    ints = {"Atomic numbers", "Shell types", "Number of primitives per shell", "Shell to atom map"}
    for key, values in arrays.items():
        lines.append(f"{key} {'I' if key in ints else 'R'} N= {len(values)}")
        lines.append(" ".join(str(x) for x in values))
    path.write_text("\n".join(lines)+"\n")
    return s, c, cb, ci, scf


@unittest.skipUnless(os.environ.get("GPVIEW_CPP_REFERENCE"), "set GPVIEW_CPP_REFERENCE to run original C++")
class CppParity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.cpp = self.root / "cpp"
        self.py = self.root / "python"
        self.cpp.mkdir()
        self.py.mkdir()
        self.source = self.root / "input.fchk"
        self.s, self.c, self.cb, self.ci, self.scf = fixture(self.source)
        self.log = self.root / "input.log"
        self.log.write_text("NAtoms= 3 NBasis= 4 NFC= 0 NFV= 0 NOA= 2 NVA= 2 NOB= 2 NVB= 2\nExcited State 1\n")
        for d in (self.cpp, self.py):
            packed(d / "overlap.txt", self.s)
            packed(d / "pdmAO-1.txt", self.ci / 2)
            packed(d / "pdmaAO-1.txt", self.ci / 2)
            packed(d / "pdmbAO-1.txt", self.ci * .3)
            packed(d / "denscf-alpha.txt", self.scf / 2)
            packed(d / "denscf-beta.txt", self.scf * .3)
            x = np.array([[.6, -.25], [.12, .3]])
            np.savetxt(d / "pxpy-rt1-a.txt", x)
            np.savetxt(d / "pxny-rt1-a.txt", x * .8)
            tdm = self.c[:2].T @ x @ self.c[2:]
            np.savetxt(d / "ptdmaAO-1.txt", tdm)
            # Deliberately different: the reference's beta NTO branch reads alpha's file.
            np.savetxt(d / "ptdmbAO-1.txt", -tdm.T)
            np.savetxt(d / "tdm.txt", tdm)

    def reference(self, job, source=None, arg=None, extra=()):
        result = subprocess.run([os.environ["GPVIEW_CPP_REFERENCE"], job,
                                 str(source or self.source), str(self.cpp),
                                 str(arg or self.log), *extra], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        return result.stdout

    def compare_orbitals(self, kind):
        a = w.Wfx(next(self.cpp.glob(f"*-{kind}-fchk2wfx.wfx")))
        b = w.Wfx(next(self.py.glob(f"*-{kind}-fchk2wfx.wfx")))
        np.testing.assert_allclose(a.occupations, b.occupations, rtol=2e-7, atol=2e-8)
        self.assertEqual(a.spins, b.spins)
        ac = np.array(a.coefficients).reshape(-1, a.nprim)
        bc = np.array(b.coefficients).reshape(-1, b.nprim)
        # Eigenvector signs are arbitrary for NO/NDO; NTO has explicit C++ phase cleanup.
        if kind != "NTO":
            bc *= np.where(np.sum(ac*bc, axis=1) < 0, -1, 1)[:, None]
        np.testing.assert_allclose(ac, bc, rtol=2e-7, atol=2e-8)
        for name in self.cpp.glob(f"*-{kind}-eigvec.txt"):
            pyname = name.name
            if pyname.startswith("state-current-"):
                pyname = f"state-current-{kind}-eigvec.txt"
            expected, actual = np.loadtxt(name), np.loadtxt(self.py/pyname)
            if kind != "NTO":
                actual *= np.where(np.sum(expected*actual, axis=1)<0,-1,1)[:,None]
            np.testing.assert_allclose(actual, expected, rtol=2e-10, atol=2e-10)

    def test_natural_orbitals_and_differences(self):
        for kind, convert in (("NO", f.natural_orbitals), ("NDO", f.natural_difference_orbitals)):
            for mode, suffix in (("ci", ""), ("rho", "-rho"), ("unrestricted", "-u")):
                with self.subTest(kind=kind, mode=mode):
                    for d in (self.cpp,self.py):
                        for path in d.glob(f"*-{kind}-*"):
                            path.unlink()
                    self.reference(kind.lower()+suffix)
                    convert(str(self.source), str(self.py/"overlap.txt"), str(self.py), mode=mode)
                    self.compare_orbitals(kind)

    def test_nto(self):
        for method in ("nto", "nto-tdm", "nto-u"):
            with self.subTest(method=method):
                for d in (self.cpp,self.py):
                    for path in d.glob("*-NTO-*"):
                        path.unlink()
                self.reference(method)
                if method == "nto":
                    f.natural_transition_cis(str(self.source), str(self.py/"pxpy-rt1-a.txt"),
                                             str(self.py/"pxny-rt1-a.txt"), str(self.py))
                else:
                    func = f.natural_transition_tdm if method == "nto-tdm" else f.natural_transition_unrestricted
                    func(str(self.source), str(self.py/"overlap.txt"), str(self.py))
                self.compare_orbitals("NTO")

    def test_atom_transition_matrices(self):
        self.reference("ct")
        for mode, heavy, name in (("charge-transfer",False,"tdm-AT.txt"),
                                  ("charge-transfer",True,"tdm-ATH.txt"),
                                  ("sctnm",True,"tdm-ATH-SQRT.txt"),
                                  ("rms",False,"tdm-m1-S-AT.txt"),
                                  ("absolute",False,"tdm-m2-S-AT.txt")):
            with self.subTest(mode=mode, heavy=heavy):
                actual = transition_matrix(self.source,self.py/"tdm.txt",self.py/"overlap.txt",mode,heavy)
                np.testing.assert_allclose(actual,np.loadtxt(self.cpp/name),rtol=1e-12,atol=1e-12)

    def test_rwf_records(self):
        # Manual pp.19-20: packed matrices, MO coefficients, energies, CI and CIS blocks.
        for record,length in [(r,10) for r in (514,528,530,532,534,536,538,571)]+[
                (522,8),(524,16),(526,16),(633,87),(633,107),(635,42)]:
            with self.subTest(record=record, length=length):
                for d in (self.cpp,self.py):
                    for path in d.glob("*.txt"):
                        path.unlink()
                source=self.root/"record.dump"
                source.write_text(f"record {record} length {length} right):\n"+
                                  " ".join(f"{i+.25:.7e}".replace("e","D") for i in range(length))+"\n")
                self.reference("rwf",source,str(record))
                result=extract_record(str(source),str(self.py),record,4,nstates=2,mseek=2,noa=2,nob=1,nva=2,nvb=3)
                self.assertEqual({p.name for p in self.cpp.glob("*.txt")},
                                 {Path(p).name for p in result["files"]})
                for path in self.cpp.glob("*.txt"):
                    self.assertEqual(path.read_text().split(),(self.py/path.name).read_text().split())

    def test_cartesian_shell_expansion_and_mo_writer(self):
        parsed=f.read_fchk(self.source)
        parsed["scalars"]["number of basis functions"]=24
        arrays=parsed["arrays"]
        arrays.update({"shell types":[0,1,-1,2,3],"number of primitives per shell":[2]*5,
                       "shell to atom map":[1,1,2,3,3],"primitive exponents":np.linspace(.4,1.5,10),
                       "contraction coefficients":np.linspace(.2,.8,10),
                       "p(s=p) contraction coefficients":np.linspace(-.2,.4,10)})
        rng=np.random.default_rng(73)
        for spin in ("alpha","beta"):
            arrays[f"{spin} mo coefficients"]=rng.normal(size=(24,24)).ravel()
            arrays[f"{spin} orbital energies"]=np.linspace(-1.,1.,24)
        # Retain exact FCHK label capitalization for the C++ reader.
        names={line.split(" I ")[0].split(" R ")[0].lower():line.split(" I ")[0].split(" R ")[0]
               for line in self.source.read_text().splitlines() if " I " in line or " R " in line}
        names["p(s=p) contraction coefficients"]="P(S=P) Contraction coefficients"
        lines=["Cartesian fixture","SP UHF test"]
        for key,value in parsed["scalars"].items():
            lines.append(f"{names[key]} I {value}")
        for key,values in arrays.items():
            ints=key in ("atomic numbers","shell types","number of primitives per shell","shell to atom map")
            lines.extend([f"{names[key]} {'I' if ints else 'R'} N= {len(values)}",
                          " ".join(str(int(v)) if ints else str(v) for v in values)])
        self.source.write_text("\n".join(lines)+"\n")
        self.reference("mo-u")
        destination=self.py/"mo.wfx"
        f.fchk_to_wfx(str(self.source),str(destination),unrestricted=True)
        a,b=w.Wfx(next(self.cpp.glob("*.wfx"))),w.Wfx(destination)
        self.assertEqual(a.types,b.types)
        self.assertEqual(a.centers,b.centers)
        np.testing.assert_allclose(a.exponents,b.exponents,rtol=1e-8)
        np.testing.assert_allclose(a.coefficients,b.coefficients,rtol=1e-8,atol=1e-8)
        np.testing.assert_allclose(a.occupations,b.occupations,atol=1e-8)
        self.assertEqual(a.spins,b.spins)

    def test_bond_orders(self):
        for explicit in (False, True):
            if explicit:
                # Trigger the C++ Gaussian alpha rescaling convention.
                for d in (self.cpp,self.py):
                    packed(d/"alpha.txt",self.scf)
                    packed(d/"beta.txt",self.scf/2)
            self.reference("bonds")
            for kind, name in (("mayer","MayerBondOrder.txt"),("wiberg","WibergBondOrder.txt"),
                               ("mulliken","MullikenBondOrder.txt")):
                with self.subTest(kind=kind, explicit=explicit):
                    kw = dict(alpha=self.py/"alpha.txt",beta=self.py/"beta.txt") if explicit else {}
                    actual = bond_orders(self.source,self.py/"overlap.txt",kind,**kw)
                    expected = np.zeros((3,3))
                    for line in (self.cpp/name).read_text().splitlines():
                        a,b,value = line.split()
                        i,j = int(a[1:])-1,int(b[1:])-1
                        expected[i,j]=expected[j,i]=float(value)
                    np.testing.assert_allclose(actual,expected,atol=6e-9)

    def test_grid_kernels(self):
        parsed = f.read_fchk(self.source)
        primitives,repeats,_ = f.expand_shells(parsed)
        cases = [("density","density","SCF"),("density","density","CI"),
                 ("gradient","gradient-norm","SCF"),("laplacian","laplacian","SCF"),
                 ("hole","hole-full","SCF"),("particle","particle-full","SCF"),
                 ("transition","transition-full","SCF"),
                 ("attachment","attachment","SCF"),("detachment","detachment","SCF")]
        for k,channel in enumerate(("alpha","beta","total","spin")):
            for job in ("density","gradient","laplacian"):
                cases.append((job+"-u",job+"-"+channel,str(k)))
            for job in ("hole","particle","transition"):
                cases.append(("ntodensity-u",job+"-full-"+channel,job))
            for job,option in (("attachment","att"),("detachment","det")):
                cases.append(("ndodensity-u",job+"-"+channel,option))
        for cppjob,pyjob,method in cases:
            with self.subTest(job=pyjob, method=method):
                source=self.root/"grid.wfx"
                energies = [-.8,-.2,.3,.7] if pyjob.startswith(("attachment","detachment")) else [.2,.8,.8,.2]
                orbitals=f._orbitals_from_vectors(energies,self.c,repeats,primitives,"NO")
                if cppjob.endswith("-u"):
                    beta_energies=[-.4,-.1,.2,.3] if cppjob=="ndodensity-u" else [.3,.5,.1,.05]
                    orbitals+=f._orbitals_from_vectors(beta_energies,self.cb,repeats,primitives,"NO")
                f.write_wfx_file(parsed,source,orbitals,primitives)
                extra=("CI",) if cppjob=="density-u" else ()
                if cppjob in ("ntodensity-u","ndodensity-u"):
                    extra=(pyjob.rsplit("-",1)[1],)
                self.reference(cppjob,source,method,extra=extra)
                cubes=list(self.cpp.glob("*.cub"))
                self.assertEqual(len(cubes),1)
                cube=read_cube(cubes[0])
                cubes[0].unlink()
                wf=w.Wfx(source)
                geometry=w.grid_geometry(wf,2,self.cpp)
                np.testing.assert_allclose(cube.origin,geometry["origin"],atol=6e-7)
                self.assertEqual(cube.values.shape,tuple(geometry["counts"]))
                # Compare the complete Python grid, not only selected voxels.
                grid_method = "CI" if cppjob == "density-u" else method
                actual = np.array(w.evaluate_grid(wf, pyjob, 2, self.cpp, method=grid_method))
                np.testing.assert_allclose(actual.reshape(cube.values.shape), cube.values,
                                           rtol=6e-6, atol=1e-12)
                for index in ((20,20,20),(19,21,18),(15,22,21),(24,18,23),(10,10,10)):
                    point=np.array(geometry["origin"])+np.array(index)*geometry["step"]
                    amps=w._amplitudes(wf,geometry,*point)
                    grid_method="CI" if cppjob=="density-u" else method
                    if pyjob.startswith(("density","gradient","laplacian")):
                        value=w.density_value(wf,pyjob,amps,grid_method)
                    else:
                        value=w._voxel(wf,pyjob,amps,wf.nprim,2,1,0,grid_method)
                    np.testing.assert_allclose(value,cube.values[index],rtol=6e-6,atol=1e-12)

    def test_s_through_f_grid_derivatives(self):
        parsed=f.read_fchk(self.source)
        primitives=[{"center":i%3+1,"type":i+1,"exponent":.4+i*.03} for i in range(20)]
        rng=np.random.default_rng(11)
        orbitals=[{"occupation":1.,"energy":-.5,"spin":"Alpha and Beta",
                   "coefficients":rng.normal(size=20).tolist()} for _ in range(4)]
        source=self.root/"angular.wfx"
        f.write_wfx_file(parsed,source,orbitals,primitives)
        wf=w.Wfx(source)
        geometry=w.grid_geometry(wf,2,self.cpp)
        for cppjob,pyjob in (("density","density"),("gradient","gradient-norm"),("laplacian","laplacian")):
            with self.subTest(job=cppjob):
                self.reference(cppjob,source,"SCF")
                path=next(self.cpp.glob("*.cub"))
                cube=read_cube(path)
                path.unlink()
                actual = np.array(w.evaluate_grid(wf, pyjob, 2, self.cpp))
                np.testing.assert_allclose(actual.reshape(cube.values.shape), cube.values,
                                           rtol=6e-6, atol=1e-10)
                for index in ((20,20,20),(15,22,24),(26,13,17),(18,19,21)):
                    point=np.array(geometry["origin"])+np.array(index)*geometry["step"]
                    value=w.density_value(wf,pyjob,w._amplitudes(wf,geometry,*point))
                    np.testing.assert_allclose(value,cube.values[index],rtol=6e-6,atol=1e-10)


if __name__ == "__main__":
    unittest.main()
