"""Build the parity driver against the sibling C++ repository (requires its libraries)."""
import os
from pathlib import Path
import shlex
import subprocess
import sys

tests = Path(__file__).resolve().parent
source = Path(os.environ.get("GPVIEW_CPP_SOURCE", tests.parents[1]/"gpview-cpp"/"src"))
output = Path(sys.argv[1] if len(sys.argv)>1 else "/tmp/gpview-cpp-reference/reference")
output.parent.mkdir(parents=True, exist_ok=True)
flags = shlex.split(os.environ.get("CXXFLAGS", ""))
link = shlex.split(os.environ.get("LDFLAGS", "-larmadillo"))
files = [tests/"cpp_reference.cpp"] + [source/(name+".cpp") for name in
         ("ReadG09fchk","ReadG09wfx","ReadG09log","GenFunc","AnaDensityMatrix","ReadG09rwf")]
objects=[]
for file in files:
    obj=output.parent/(file.stem+".o")
    subprocess.run([os.environ.get("CXX","g++"),"-std=c++17","-O1","-ffunction-sections",
                    "-fdata-sections",*flags,"-I",str(source),"-c",str(file),"-o",str(obj)],check=True)
    objects.append(str(obj))
subprocess.run([os.environ.get("CXX","g++"),*objects,"-Wl,--gc-sections",*link,"-o",str(output)],check=True)
print(output)
