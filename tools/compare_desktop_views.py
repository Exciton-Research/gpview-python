"""Capture C++/Python views of identical inputs with explicit display settings.

Run on an X11/OpenGL desktop. This records appearance differences, not pixel parity.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image
import vtk
from gpview.cubes import CubeSettings, cube_scene
from gpview.scene import molecule_scene


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cpp',type=Path,required=True)
    parser.add_argument('--cpp-library-dir',type=Path)
    parser.add_argument('--examples',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    env=os.environ.copy()
    if args.cpp_library_dir:
        env['LD_LIBRARY_PATH']=str(args.cpp_library_dir)+':'+env.get('LD_LIBRARY_PATH','')
    report={'cpp_version':subprocess.check_output([args.cpp,'--version'],env=env,text=True).strip(),
            'cpp_sha256':hashlib.sha256(args.cpp.read_bytes()).hexdigest(),
            'python_vtk':vtk.vtkVersion.GetVTKVersion(),
            'shared_settings':{'size':[800,600],'background':[.9,.95,1.],
                               'cube':{'count':3,'iso':[-.05,.05],'scalar':[-.05,.05],
                                       'opacity':.3,'bounds':True,'bond_scale':30,'hydrogen_scale':30},
                               'camera':'Front perspective, 30 degree view angle; fit each renderer visible bounds.'},
            'limits':['C++ uses internal actor scaling; camera distances are fitted in each renderer, not asserted numerically equal.',
                      'Lighting, atom glyph construction, orientation markers and VTK versions differ. No pixel-equality claim.'],
            'cases':[]}
    for name,filename in [('water','water.xyz'),('cube','synthetic-orbital.cube')]:
        source=args.examples/filename
        actual=args.output/f'{name}-cpp.png';expected=args.output/f'{name}-python.png'
        subprocess.run([args.cpp,'--open',source,'--screenshot',actual],env=env,check=True,timeout=60,stdout=subprocess.DEVNULL)
        scene=(cube_scene(source,settings=CubeSettings(),size=(800,600),background=(.9,.95,1),offscreen=True)
               if name=='cube' else molecule_scene(source,size=(800,600),background=(.9,.95,1),offscreen=True))
        try:
            renderer=scene.renderers[0];camera=renderer.GetActiveCamera()
            camera.SetPosition(0,0,1);camera.SetFocalPoint(0,0,0);camera.SetViewUp(0,1,0)
            camera.SetParallelProjection(False);camera.SetViewAngle(30)
            if name=='cube':
                scene.fit()
                focus=camera.GetFocalPoint();distance=camera.GetDistance()
                camera.SetPosition(focus[0],focus[1],focus[2]+distance);camera.SetViewUp(0,1,0)
                renderer.ResetCameraClippingRange()
            else:
                renderer.ResetCamera()
            scene.window.SetMultiSamples(8);scene.axes()
            scene.image().save(expected)
        finally:
            for widget in scene.widgets:widget.SetEnabled(0)
            scene.window.Finalize()
        images=[]
        for path in (actual,expected):
            with Image.open(path) as image:
                assert image.size==(800,600)
                images.append(np.asarray(image.convert('RGB')).astype(float))
        # Exclude the corner orientation markers from the foreground comparison.
        masks=[np.max(np.abs(image[:500,150:]-image[0,0]),axis=2)>20 for image in images]
        intersection=np.count_nonzero(masks[0]&masks[1]);union=np.count_nonzero(masks[0]|masks[1])
        assert min(np.count_nonzero(mask) for mask in masks)>100
        report['cases'].append({'input':filename,'input_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
                                'images':[actual.name,expected.name],
                                'foreground_iou':intersection/union,
                                'mean_absolute_rgb_difference':float(np.mean(np.abs(images[0]-images[1]))),
                                'image_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (actual,expected)}})
    report['status']='captured'
    (args.output/'comparison.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
