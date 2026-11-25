"""C7: el consumidor no debe destruir el segmento. Prueba la solucion por version sin tocar el repo."""
import subprocess
import sys
from multiprocessing.shared_memory import SharedMemory

owner = SharedMemory(create=True, size=64)
consumer = f"""
import os, sys
from multiprocessing.shared_memory import SharedMemory
if sys.version_info >= (3, 13):
    s = SharedMemory(name={owner.name!r}, create=False, track=False)
else:
    from multiprocessing import resource_tracker
    s = SharedMemory(name={owner.name!r}, create=False)
    if os.name == "posix":
        resource_tracker.unregister("/" + s.name, "shared_memory")
s.buf[0] = 42
s.close()
"""
r = subprocess.run([sys.executable, "-c", consumer], capture_output=True, text=True)
try:
    again = SharedMemory(name=owner.name)
    alive, val = True, again.buf[0]
    again.close()
except FileNotFoundError:
    alive, val = False, None
print(f"[C7 {sys.version.split()[0]}] PRED: segmento vivo y buf[0]=42 | "
      f"OBS: alive={alive} val={val} rc={r.returncode} warn={'leaked' in r.stderr}")
owner.close()
owner.unlink()
